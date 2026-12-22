"""Strict development bridge from one local supply loss to one signal plan.

The bridge is deliberately narrow.  It accepts only a generator-replayable
``GeneratedEventBundle``, one event segment mapped to one exact directed
``SignalMovement``, and event boundaries on the integrated model's exact
integer-step grid.  It creates an identity reference plan and an event plan;
it does not infer road-element semantics, clip an event to the horizon, attach
physical time units, or turn this software-model input into causal evidence.
Audit-record self-hashes detect accidental corruption only; they do not attest
external authenticity, empirical validity, or causal validity.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

import numpy as np

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.integrated_signal_network import NetworkSignalPlan
from cascade_pinn.physics.network import (
    DAGNetworkCTM,
    NetworkJunction,
    NetworkLink,
    SynchronousNetworkCTM,
)
from cascade_pinn.physics.signals import (
    SignalConfiguration,
    SignalMovement,
    SignalPhase,
)

from .generator import (
    GeneratedEventBundle,
    LocalSupplyLossDesign,
    LocalSupplyLossGenerator,
    sha256_json,
)
from .model import AssignmentRole, PairingContext, SegmentTopology, SupplyLossAssignment

_SCHEMA_VERSION = "0.2.0"
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)


def _create_binding_provenance_guard():
    capability = object()

    class _Witness:
        __slots__ = ("_owner", "_seal")

        def __init__(self, key: object, owner: object, seal: str) -> None:
            if key is not capability:
                raise TypeError("binding witness was not issued by the module guard")
            object.__setattr__(self, "_owner", owner)
            object.__setattr__(self, "_seal", seal)

        def __setattr__(self, _name: str, _value: object) -> None:
            raise AttributeError("binding witnesses are immutable")

    def issue(owner: object, seal: str) -> object:
        return _Witness(capability, owner, seal)

    def verifies(witness: object, owner: object, seal: str) -> bool:
        return type(witness) is _Witness and witness._owner is owner and witness._seal == seal

    return issue, verifies


_issue_binding_witness, _binding_witness_verifies = _create_binding_provenance_guard()


def _movement_row(movement: SignalMovement) -> dict[str, str]:
    return {
        "incoming_link_id": movement.incoming_link_id,
        "outgoing_link_id": movement.outgoing_link_id,
    }


def _assignment_for_role(
    bundle: GeneratedEventBundle, role: AssignmentRole
) -> SupplyLossAssignment:
    if type(role) is not AssignmentRole:
        raise TypeError("role must be an exact AssignmentRole")
    if role is AssignmentRole.PRIMARY:
        return bundle.primary
    try:
        return bundle.control(role)
    except KeyError as exc:
        raise ValueError(f"bundle does not contain requested role {role.value!r}") from exc


def _revalidate_bundle(bundle: object) -> GeneratedEventBundle:
    if type(bundle) is not GeneratedEventBundle:
        raise TypeError("bundle must be an exact GeneratedEventBundle")
    if type(bundle.topology) is not SegmentTopology:
        raise TypeError("bundle.topology must be an exact SegmentTopology")
    SegmentTopology.__post_init__(bundle.topology)
    if type(bundle.design) is not LocalSupplyLossDesign:
        raise TypeError("bundle.design must be an exact LocalSupplyLossDesign")
    LocalSupplyLossDesign.__post_init__(bundle.design)
    if type(bundle.assignments) is not tuple:
        raise TypeError("bundle.assignments must be an exact tuple")
    for index, assignment in enumerate(bundle.assignments):
        if type(assignment) is not SupplyLossAssignment:
            raise TypeError(f"bundle.assignments[{index}] must be exact")
        if type(assignment.pairing_context) is not PairingContext:
            raise TypeError("assignment pairing context must be exact")
        PairingContext.__post_init__(assignment.pairing_context)
        SupplyLossAssignment.__post_init__(assignment)
    GeneratedEventBundle.__post_init__(bundle)

    controls = tuple(
        assignment.role
        for assignment in bundle.assignments
        if assignment.role is not AssignmentRole.PRIMARY
    )
    replayed = LocalSupplyLossGenerator(bundle.topology, bundle.design).generate(
        seed=bundle.generator_seed,
        draw_index=bundle.draw_index,
        pairing_context=bundle.primary.pairing_context,
        negative_controls=controls,
    )
    if replayed != bundle:
        raise ValueError("bundle is not an exact deterministic generator replay")
    return bundle


def _revalidate_network(
    network: object,
) -> SynchronousNetworkCTM:
    if type(network) not in (SynchronousNetworkCTM, DAGNetworkCTM):
        raise TypeError("network must be an exact SynchronousNetworkCTM or DAGNetworkCTM")
    if type(network.links) is not tuple or type(network.junctions) is not tuple:
        raise TypeError("network topology collections must be exact tuples")
    for index, link in enumerate(network.links):
        if type(link) is not NetworkLink:
            raise TypeError(f"network.links[{index}] must be an exact NetworkLink")
        NetworkLink.__post_init__(link)
    for index, node in enumerate(network.junctions):
        if type(node) is not NetworkJunction:
            raise TypeError(f"network.junctions[{index}] must be an exact NetworkJunction")
        NetworkJunction.__post_init__(node)
    SynchronousNetworkCTM.__post_init__(network)
    return network


def _positive_movements(node: NetworkJunction) -> tuple[SignalMovement, ...]:
    incoming = node.incoming_links
    outgoing = node.outgoing_links
    if node.node_type == "one_to_one":
        return (SignalMovement(incoming[0], outgoing[0]),)
    if node.node_type == "priority_merge":
        return tuple(SignalMovement(item, outgoing[0]) for item in incoming)
    ratios = np.asarray(node.turning_ratios, dtype=np.float64)
    if ratios.ndim == 1:
        return tuple(
            SignalMovement(incoming[0], target)
            for target, ratio in zip(outgoing, ratios, strict=True)
            if ratio > 0.0
        )
    return tuple(
        SignalMovement(source, target)
        for i, source in enumerate(incoming)
        for j, target in enumerate(outgoing)
        if ratios[i, j] > 0.0
    )


def _network_graph_edges(
    network: SynchronousNetworkCTM,
) -> frozenset[tuple[str, str]]:
    return frozenset(
        (movement.incoming_link_id, movement.outgoing_link_id)
        for node in network.junctions
        for movement in _positive_movements(node)
    )


def _has_path(edges: frozenset[tuple[str, str]], start: str, target: str) -> bool:
    successors: dict[str, set[str]] = {}
    for left, right in edges:
        successors.setdefault(left, set()).add(right)
    pending = [start]
    visited: set[str] = set()
    while pending:
        current = pending.pop()
        if current == target:
            return True
        if current in visited:
            continue
        visited.add(current)
        pending.extend(successors.get(current, set()) - visited)
    return False


def _has_directed_cycle(edges: frozenset[tuple[str, str]]) -> bool:
    return any(_has_path(edges - {(left, right)}, right, left) for left, right in edges)


def _network_topology_body(network: SynchronousNetworkCTM) -> dict[str, object]:
    junction_rows: list[dict[str, object]] = []
    for node in network.junctions:
        if any(callable(value) for value in node.movement_capacity_factors):
            raise ValueError(
                "audit-replayable bridge networks require static junction capacity factors"
            )
        junction_rows.append(
            {
                "node_id": node.node_id,
                "node_type": node.node_type,
                "incoming_links": list(node.incoming_links),
                "outgoing_links": list(node.outgoing_links),
                "turning_ratios": (
                    None
                    if node.turning_ratios is None
                    else np.asarray(node.turning_ratios, dtype=np.float64).tolist()
                ),
                "priorities": (None if node.priorities is None else list(node.priorities)),
                "movement_capacity_factors": [
                    float(value) for value in node.movement_capacity_factors
                ],
                "fifo_mode": node.fifo_mode,
                "mutual_restriction_intervals": (
                    None
                    if node.mutual_restriction_intervals is None
                    else np.asarray(node.mutual_restriction_intervals, dtype=np.float64).tolist()
                ),
                "positive_movements": [
                    _movement_row(movement) for movement in _positive_movements(node)
                ],
            }
        )
    return {
        "network_class": type(network).__name__,
        "dt": network.dt,
        "mass_balance_tolerance": network.mass_balance_tolerance,
        "require_acyclic": network.require_acyclic,
        "links": [
            {
                "link_id": link.link_id,
                "upstream_node": link.upstream_node,
                "downstream_node": link.downstream_node,
                "length": link.length,
                "n_cells": link.n_cells,
                "fundamental_diagram": {
                    "model": "triangular",
                    "free_flow_speed": link.fd.free_flow_speed,
                    "congestion_wave_speed": link.fd.congestion_wave_speed,
                    "jam_density": link.fd.jam_density,
                },
            }
            for link in network.links
        ],
        "junctions": junction_rows,
    }


def _plan_static_body(plan: NetworkSignalPlan) -> dict[str, object]:
    configuration = plan.configuration
    return {
        "node_id": plan.node_id,
        "initial_phase_id": plan.initial_phase_id,
        "request_by_step": list(plan.request_by_step),
        "configuration": {
            "movements": [_movement_row(item) for item in configuration.movements],
            "phases": [
                {
                    "phase_id": phase.phase_id,
                    "movements": [_movement_row(item) for item in phase.movements],
                }
                for phase in configuration.phases
            ],
            "conflicts": [
                [_movement_row(left), _movement_row(right)]
                for left, right in configuration.conflicts
            ],
            "dt": configuration.dt,
            "minimum_green": configuration.minimum_green,
            "yellow": configuration.yellow,
            "all_red": configuration.all_red,
            "yellow_factor": configuration.yellow_factor,
        },
    }


def _exact_step_grid(plan: NetworkSignalPlan) -> tuple[float, ...]:
    grid = tuple(
        float(value)
        for value in plan.configuration.dt * np.arange(plan.steps + 1, dtype=np.float64)
    )
    if not all(np.isfinite(value) for value in grid):
        raise ValueError("plan step grid must remain finite through the horizon")
    if any(right <= left for left, right in zip(grid, grid[1:], strict=False)):
        raise ValueError("plan step grid must be strictly increasing")
    return grid


def _boundary_step(value: float, *, name: str, grid: tuple[float, ...]) -> int:
    matches = tuple(index for index, candidate in enumerate(grid) if candidate == value)
    if len(matches) != 1:
        raise ValueError(
            f"{name} must equal one exact integer CTM-step boundary; sub-step "
            "rounding and horizon clipping are forbidden"
        )
    return matches[0]


def _incident_value(
    assignment: SupplyLossAssignment,
    *,
    step: int,
    onset_step: int,
    impairment_end_step: int,
    recovery_end_step: int,
) -> float:
    if not assignment.supply_loss_assigned or step < onset_step:
        return 1.0
    reduced = assignment.reduced_capacity_multiplier
    if step < impairment_end_step:
        return reduced
    if step < recovery_end_step:
        recovery_steps = recovery_end_step - impairment_end_step
        if recovery_steps == 0:  # pragma: no cover - guarded by branch bounds
            return 1.0
        return (
            reduced
            + ((step - impairment_end_step) / recovery_steps) * assignment.capacity_loss_fraction
        )
    return 1.0


def _signal_opportunity(plan: NetworkSignalPlan) -> tuple[tuple[float, ...], ...]:
    state = plan.configuration.initial_state(plan.initial_phase_id)
    rows: list[tuple[float, ...]] = []
    for request in plan.request_by_step:
        result = state.step(request)
        rows.append(tuple(float(value) for value in result.movement_factors))
        state = result.next_state
    return tuple(rows)


@dataclass(frozen=True, slots=True, init=False)
class LocalSupplyLossSignalPlanBinding:
    """Immutable reference/event pair plus mechanically derived diagnostics."""

    bound_network: SynchronousNetworkCTM
    bundle: GeneratedEventBundle
    role: AssignmentRole
    reference_plan: NetworkSignalPlan
    event_plan: NetworkSignalPlan
    segment_to_movement: tuple[tuple[str, SignalMovement], ...]
    onset_step: int
    impairment_end_step: int
    recovery_end_step: int
    raw_incident_loss_by_step: tuple[tuple[float, ...], ...]
    signal_opportunity_by_step: tuple[tuple[float, ...], ...]
    signal_opportunity_weighted_loss_by_step: tuple[tuple[float, ...], ...]
    canonical_raw_incident_dose: float
    mechanically_computed_peak_raw_loss: float
    signal_opportunity_weighted_dose: float | None
    event_topology_sha256: str
    network_topology_sha256: str
    plan_static_sha256: str
    movement_binding_sha256: str
    activity_set_switch: bool
    cycle_breaking_edge_removal: bool
    all_baseline_cycles_eliminated: bool
    _construction_witness: object = field(repr=False, compare=False)

    def __new__(cls, *_args: object, **_kwargs: object) -> LocalSupplyLossSignalPlanBinding:
        raise TypeError(
            "LocalSupplyLossSignalPlanBinding values are issued only by "
            "bind_local_supply_loss_to_signal_plan"
        )

    def __copy__(self) -> LocalSupplyLossSignalPlanBinding:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> LocalSupplyLossSignalPlanBinding:
        memo[id(self)] = self
        return self

    @property
    def assignment(self) -> SupplyLossAssignment:
        return _assignment_for_role(self.bundle, self.role)

    def audit_record(self) -> dict[str, object]:
        _assert_binding_provenance(self)
        assignment = self.assignment
        movement_order = self.reference_plan.configuration.movements
        negative_control_roles = [
            item.role.value
            for item in self.bundle.assignments
            if item.role is not AssignmentRole.PRIMARY
        ]
        source_manifest = self.bundle.manifest()
        body: dict[str, object] = {
            "schema_version": _SCHEMA_VERSION,
            "purpose": "development_software_model_event_to_signal_plan_bridge",
            "scientific_evidence": False,
            "empirical_evidence": False,
            "causal_claim": False,
            "integrity": {
                "record_self_hash_role": "accidental_corruption_detection_only",
                "external_authenticity_provided": False,
            },
            "source_bundle": {
                "generator": source_manifest["generator"],
                "negative_control_roles": negative_control_roles,
                "design": self.bundle.design.as_dict(),
            },
            "bundle_manifest_sha256": self.bundle.manifest_sha256,
            "assignment": assignment.as_dict(),
            "pairing_context_sha256": sha256_json(assignment.pairing_context.as_dict()),
            "event_topology": self.bundle.topology.as_dict(),
            "event_topology_sha256": self.event_topology_sha256,
            "road_network": _network_topology_body(self.bound_network),
            "network_topology_sha256": self.network_topology_sha256,
            "signal_plan_static": _plan_static_body(self.reference_plan),
            "plan_static_sha256": self.plan_static_sha256,
            "movement_binding_sha256": self.movement_binding_sha256,
            "segment_to_movement": [
                {"segment_id": segment, **_movement_row(movement)}
                for segment, movement in self.segment_to_movement
            ],
            "time_grid": {
                "dt": self.reference_plan.configuration.dt,
                "steps": self.reference_plan.steps,
                "onset_step": self.onset_step,
                "impairment_end_step": self.impairment_end_step,
                "recovery_end_step": self.recovery_end_step,
                "interval_semantics": "left_closed_right_open_step_intervals",
                "profile_evaluation": "integer_step_interval_start",
                "physical_time_unit_claim": None,
                "clipping_or_substep_rounding": False,
            },
            "movement_order": [_movement_row(item) for item in movement_order],
            "reference_incident_factor_by_step": [
                [row[movement] for movement in movement_order]
                for row in self.reference_plan.incident_factor_by_step
            ],
            "event_incident_factor_by_step": [
                [row[movement] for movement in movement_order]
                for row in self.event_plan.incident_factor_by_step
            ],
            "raw_incident_loss_by_step": [list(row) for row in self.raw_incident_loss_by_step],
            "signal_opportunity_by_step": [list(row) for row in self.signal_opportunity_by_step],
            "signal_opportunity_weighted_loss_by_step": [
                list(row) for row in self.signal_opportunity_weighted_loss_by_step
            ],
            "dose": {
                "primary_estimand": "full_horizon_movement_mean_raw_incident_loss",
                "canonical_raw_incident_dose": self.canonical_raw_incident_dose,
                "mechanically_computed_peak_raw_loss": (self.mechanically_computed_peak_raw_loss),
                "caller_supplied_epsilon": False,
                "diagnostic_estimand": (
                    "signal_opportunity_weighted_raw_loss_over_total_signal_opportunity"
                ),
                "signal_opportunity_weighted_dose": (self.signal_opportunity_weighted_dose),
            },
            "perturbation": {
                "pre_event_incident_schedule_strictly_identity": True,
                "activity_set_switch": self.activity_set_switch,
                "cycle_breaking_edge_removal": self.cycle_breaking_edge_removal,
                "all_baseline_cycles_eliminated": self.all_baseline_cycles_eliminated,
                "smooth_differential_interpretation_permitted": (
                    False if self.activity_set_switch else None
                ),
            },
            "scope": {
                "target_cardinality": "exactly_one_event_segment_and_one_directed_movement",
                "network_binding": "exact_positive_movement_support_at_one_integrated_node",
                "road_element_semantics": "explicit_mapping_only_not_inferred_from_labels",
                "real_event_or_causal_validation": False,
            },
        }
        body["record_sha256"] = sha256_json(body)
        record = copy.deepcopy(body)
        _validate_binding_record(record)
        return record


def _binding_seal_body(binding: LocalSupplyLossSignalPlanBinding) -> dict[str, object]:
    movements = binding.reference_plan.configuration.movements
    return {
        "bound_network_process_identity": id(binding.bound_network),
        "bundle_process_identity": id(binding.bundle),
        "reference_plan_process_identity": id(binding.reference_plan),
        "role": binding.role.value,
        "bundle_manifest_sha256": binding.bundle.manifest_sha256,
        "observed_event_topology_sha256": sha256_json(binding.bundle.topology.as_dict()),
        "observed_network_topology_sha256": sha256_json(
            _network_topology_body(binding.bound_network)
        ),
        "reference_plan_static": _plan_static_body(binding.reference_plan),
        "reference_incident": [
            [row[movement] for movement in movements]
            for row in binding.reference_plan.incident_factor_by_step
        ],
        "event_plan_static": _plan_static_body(binding.event_plan),
        "event_incident": [
            [row[movement] for movement in movements]
            for row in binding.event_plan.incident_factor_by_step
        ],
        "segment_to_movement": [
            {"segment_id": segment, **_movement_row(movement)}
            for segment, movement in binding.segment_to_movement
        ],
        "boundary_steps": [
            binding.onset_step,
            binding.impairment_end_step,
            binding.recovery_end_step,
        ],
        "raw_incident_loss_by_step": binding.raw_incident_loss_by_step,
        "signal_opportunity_by_step": binding.signal_opportunity_by_step,
        "signal_opportunity_weighted_loss_by_step": (
            binding.signal_opportunity_weighted_loss_by_step
        ),
        "canonical_raw_incident_dose": binding.canonical_raw_incident_dose,
        "mechanically_computed_peak_raw_loss": (binding.mechanically_computed_peak_raw_loss),
        "signal_opportunity_weighted_dose": binding.signal_opportunity_weighted_dose,
        "event_topology_sha256": binding.event_topology_sha256,
        "network_topology_sha256": binding.network_topology_sha256,
        "plan_static_sha256": binding.plan_static_sha256,
        "movement_binding_sha256": binding.movement_binding_sha256,
        "activity_set_switch": binding.activity_set_switch,
        "cycle_breaking_edge_removal": binding.cycle_breaking_edge_removal,
        "all_baseline_cycles_eliminated": binding.all_baseline_cycles_eliminated,
    }


def _assert_binding_provenance(binding: object) -> None:
    if type(binding) is not LocalSupplyLossSignalPlanBinding:
        raise TypeError("binding must be an exact LocalSupplyLossSignalPlanBinding")
    try:
        seal = sha256_json(_binding_seal_body(binding))
        mapping_body = [
            {"segment_id": segment, **_movement_row(movement)}
            for segment, movement in binding.segment_to_movement
        ]
        identities_match = (
            binding.event_topology_sha256 == sha256_json(binding.bundle.topology.as_dict())
            and binding.network_topology_sha256
            == sha256_json(_network_topology_body(binding.bound_network))
            and binding.plan_static_sha256 == sha256_json(_plan_static_body(binding.reference_plan))
            and binding.plan_static_sha256 == sha256_json(_plan_static_body(binding.event_plan))
            and binding.movement_binding_sha256 == sha256_json(mapping_body)
        )
        verified = _binding_witness_verifies(
            binding._construction_witness,
            binding,
            seal,
        )
    except Exception as exc:
        raise ValueError("binding provenance or sealed fields are invalid") from exc
    if not verified or not identities_match:
        raise ValueError("binding was not issued intact by the module factory")


def _issue_binding(**values: object) -> LocalSupplyLossSignalPlanBinding:
    expected_fields = {
        name
        for name in LocalSupplyLossSignalPlanBinding.__dataclass_fields__
        if name != "_construction_witness"
    }
    if set(values) != expected_fields:
        raise RuntimeError("internal binding factory field registry drifted")
    binding = object.__new__(LocalSupplyLossSignalPlanBinding)
    for name, value in values.items():
        object.__setattr__(binding, name, value)
    seal = sha256_json(_binding_seal_body(binding))
    object.__setattr__(
        binding,
        "_construction_witness",
        _issue_binding_witness(binding, seal),
    )
    _assert_binding_provenance(binding)
    return binding


def _record_dict(value: object, *, keys: frozenset[str]) -> dict[str, object]:
    if type(value) is not dict or set(value) != keys:
        raise ValueError("record object has a non-exact schema")
    return value


def _record_sha256(value: object) -> str:
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError("record digest is not lowercase SHA-256")
    return value


def _record_scalar(value: object, *, lower: float, upper: float) -> float:
    if type(value) not in (int, float):
        raise TypeError("record scalar must be an exact JSON number")
    result = float(value)
    if not np.isfinite(result) or result < lower or result > upper:
        raise ValueError("record scalar is non-finite or outside its range")
    return result


def _record_integer(value: object, *, lower: int, upper: int) -> int:
    if type(value) is not int or value < lower or value > upper:
        raise ValueError("record integer is outside its exact range")
    return value


def _record_text(value: object) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise ValueError("record text must be a non-empty canonical string")
    return value


def _record_optional_text(value: object) -> str | None:
    if value is None:
        return None
    return _record_text(value)


def _record_numeric_tree(value: object) -> float | tuple[object, ...]:
    if type(value) is list:
        return tuple(_record_numeric_tree(item) for item in value)
    return _record_scalar(value, lower=0.0, upper=float("inf"))


def _record_topology(value: object) -> SegmentTopology:
    row = _record_dict(
        value,
        keys=frozenset({"topology_id", "segment_ids", "connections"}),
    )
    topology_id = _record_text(row["topology_id"])
    segment_values = row["segment_ids"]
    if type(segment_values) is not list:
        raise TypeError("record topology segment_ids must be an exact list")
    segments = tuple(_record_text(item) for item in segment_values)
    connection_values = row["connections"]
    if type(connection_values) is not list:
        raise TypeError("record topology connections must be an exact list")
    connections: list[tuple[str, str]] = []
    for edge in connection_values:
        if type(edge) is not list or len(edge) != 2:
            raise ValueError("record topology connection must be an exact pair")
        connections.append((_record_text(edge[0]), _record_text(edge[1])))
    topology = SegmentTopology(segments, tuple(connections), topology_id)
    if topology.as_dict() != row:
        raise ValueError("record event topology is not in canonical form")
    return topology


def _record_design(value: object) -> LocalSupplyLossDesign:
    row = _record_dict(
        value,
        keys=frozenset(
            {
                "design_id",
                "onset_range",
                "impairment_duration_range",
                "recovery_duration_range",
                "capacity_loss_fractions",
                "corridor_min_segments",
                "corridor_max_segments",
                "eligible_segments",
                "location_control_requires_disjoint",
                "time_control_offsets",
                "time_control_requires_nonoverlap",
            }
        ),
    )

    def pair(name: str) -> tuple[float, float]:
        values = row[name]
        if type(values) is not list or len(values) != 2:
            raise ValueError(f"record design {name} must be an exact pair")
        return tuple(_record_scalar(item, lower=0.0, upper=float("inf")) for item in values)  # type: ignore[return-value]

    losses_value = row["capacity_loss_fractions"]
    offsets_value = row["time_control_offsets"]
    if type(losses_value) is not list or type(offsets_value) is not list:
        raise TypeError("record design choices must be exact lists")
    eligible_value = row["eligible_segments"]
    if eligible_value is not None and type(eligible_value) is not list:
        raise TypeError("record design eligible_segments must be a list or null")
    for name in (
        "location_control_requires_disjoint",
        "time_control_requires_nonoverlap",
    ):
        if type(row[name]) is not bool:
            raise TypeError("record design control rules must be exact booleans")
    design = LocalSupplyLossDesign(
        onset_range=pair("onset_range"),
        impairment_duration_range=pair("impairment_duration_range"),
        recovery_duration_range=pair("recovery_duration_range"),
        capacity_loss_fractions=tuple(
            _record_scalar(item, lower=0.0, upper=1.0) for item in losses_value
        ),
        corridor_min_segments=_record_integer(
            row["corridor_min_segments"], lower=1, upper=2**31 - 1
        ),
        corridor_max_segments=_record_integer(
            row["corridor_max_segments"], lower=1, upper=2**31 - 1
        ),
        eligible_segments=(
            None if eligible_value is None else tuple(_record_text(item) for item in eligible_value)
        ),
        location_control_requires_disjoint=row["location_control_requires_disjoint"],
        time_control_offsets=tuple(
            _record_scalar(item, lower=-float("inf"), upper=float("inf")) for item in offsets_value
        ),
        time_control_requires_nonoverlap=row["time_control_requires_nonoverlap"],
        design_id=_record_text(row["design_id"]),
    )
    if design.as_dict() != row:
        raise ValueError("record source design is not in canonical form")
    return design


def _record_road_network(value: object) -> SynchronousNetworkCTM:
    row = _record_dict(
        value,
        keys=frozenset(
            {
                "network_class",
                "dt",
                "mass_balance_tolerance",
                "require_acyclic",
                "links",
                "junctions",
            }
        ),
    )
    network_class = row["network_class"]
    if network_class not in {"SynchronousNetworkCTM", "DAGNetworkCTM"}:
        raise ValueError("record network class is outside the bridge contract")
    if type(row["require_acyclic"]) is not bool:
        raise TypeError("record require_acyclic must be an exact boolean")
    dt = _record_scalar(row["dt"], lower=0.0, upper=float("inf"))
    tolerance = _record_scalar(row["mass_balance_tolerance"], lower=0.0, upper=float("inf"))
    if dt == 0.0 or tolerance == 0.0:
        raise ValueError("record network scalars must be strictly positive")
    link_values = row["links"]
    if type(link_values) is not list or not link_values:
        raise ValueError("record network links must be a non-empty exact list")
    links: list[NetworkLink] = []
    for value_row in link_values:
        link = _record_dict(
            value_row,
            keys=frozenset(
                {
                    "link_id",
                    "upstream_node",
                    "downstream_node",
                    "length",
                    "n_cells",
                    "fundamental_diagram",
                }
            ),
        )
        fd_row = _record_dict(
            link["fundamental_diagram"],
            keys=frozenset(
                {
                    "model",
                    "free_flow_speed",
                    "congestion_wave_speed",
                    "jam_density",
                }
            ),
        )
        if fd_row["model"] != "triangular":
            raise ValueError("record fundamental diagram model is unsupported")
        fd = TriangularFundamentalDiagram(
            _record_scalar(fd_row["free_flow_speed"], lower=0.0, upper=float("inf")),
            _record_scalar(fd_row["congestion_wave_speed"], lower=0.0, upper=float("inf")),
            _record_scalar(fd_row["jam_density"], lower=0.0, upper=float("inf")),
        )
        links.append(
            NetworkLink(
                _record_text(link["link_id"]),
                fd,
                _record_scalar(link["length"], lower=0.0, upper=float("inf")),
                _record_integer(link["n_cells"], lower=2, upper=2**31 - 1),
                _record_optional_text(link["upstream_node"]),
                _record_optional_text(link["downstream_node"]),
            )
        )
    junction_values = row["junctions"]
    if type(junction_values) is not list or not junction_values:
        raise ValueError("record network junctions must be a non-empty exact list")
    junctions: list[NetworkJunction] = []
    for value_row in junction_values:
        node = _record_dict(
            value_row,
            keys=frozenset(
                {
                    "node_id",
                    "node_type",
                    "incoming_links",
                    "outgoing_links",
                    "turning_ratios",
                    "priorities",
                    "movement_capacity_factors",
                    "fifo_mode",
                    "mutual_restriction_intervals",
                    "positive_movements",
                }
            ),
        )
        incoming_value = node["incoming_links"]
        outgoing_value = node["outgoing_links"]
        factor_value = node["movement_capacity_factors"]
        movement_value = node["positive_movements"]
        if any(
            type(item) is not list
            for item in (incoming_value, outgoing_value, factor_value, movement_value)
        ):
            raise TypeError("record junction collections must be exact lists")
        ratios_value = node["turning_ratios"]
        priorities_value = node["priorities"]
        intervals_value = node["mutual_restriction_intervals"]
        ratios = None if ratios_value is None else _record_numeric_tree(ratios_value)
        priorities = (
            None
            if priorities_value is None
            else tuple(
                _record_scalar(item, lower=0.0, upper=float("inf")) for item in priorities_value
            )
        )
        intervals = None if intervals_value is None else _record_numeric_tree(intervals_value)
        positive_movements = tuple(_record_movement(item) for item in movement_value)
        junction = NetworkJunction(
            node_id=_record_text(node["node_id"]),
            node_type=_record_text(node["node_type"]),
            incoming_links=tuple(_record_text(item) for item in incoming_value),
            outgoing_links=tuple(_record_text(item) for item in outgoing_value),
            turning_ratios=ratios,  # type: ignore[arg-type]
            priorities=priorities,
            movement_capacity_factors=tuple(
                _record_scalar(item, lower=0.0, upper=1.0) for item in factor_value
            ),
            fifo_mode=_record_text(node["fifo_mode"]),
            mutual_restriction_intervals=intervals,
        )
        if positive_movements != tuple(
            (item.incoming_link_id, item.outgoing_link_id) for item in _positive_movements(junction)
        ):
            raise ValueError("record positive movement support is not junction-derived")
        junctions.append(junction)
    source_demands = {link.link_id: 0.0 for link in links if link.upstream_node is None}
    sink_supplies = {link.link_id: 0.0 for link in links if link.downstream_node is None}
    if network_class == "DAGNetworkCTM":
        if row["require_acyclic"] is not True:
            raise ValueError("record DAG network must require acyclicity")
        network: SynchronousNetworkCTM = DAGNetworkCTM(
            tuple(links),
            tuple(junctions),
            dt,
            source_demands,
            sink_supplies,
            mass_balance_tolerance=tolerance,
        )
    else:
        network = SynchronousNetworkCTM(
            tuple(links),
            tuple(junctions),
            dt,
            source_demands,
            sink_supplies,
            mass_balance_tolerance=tolerance,
            require_acyclic=row["require_acyclic"],
        )
    if _network_topology_body(network) != row:
        raise ValueError("record road network is not in canonical form")
    return network


def _record_signal_plan_static(value: object) -> NetworkSignalPlan:
    row = _record_dict(
        value,
        keys=frozenset({"node_id", "initial_phase_id", "request_by_step", "configuration"}),
    )
    configuration_row = _record_dict(
        row["configuration"],
        keys=frozenset(
            {
                "movements",
                "phases",
                "conflicts",
                "dt",
                "minimum_green",
                "yellow",
                "all_red",
                "yellow_factor",
            }
        ),
    )
    movement_values = configuration_row["movements"]
    phase_values = configuration_row["phases"]
    conflict_values = configuration_row["conflicts"]
    request_values = row["request_by_step"]
    if any(
        type(item) is not list
        for item in (movement_values, phase_values, conflict_values, request_values)
    ):
        raise TypeError("record signal-plan collections must be exact lists")
    movements = tuple(SignalMovement(*_record_movement(item)) for item in movement_values)
    phases: list[SignalPhase] = []
    for value_row in phase_values:
        phase = _record_dict(value_row, keys=frozenset({"phase_id", "movements"}))
        phase_movements = phase["movements"]
        if type(phase_movements) is not list:
            raise TypeError("record phase movements must be an exact list")
        phases.append(
            SignalPhase(
                _record_text(phase["phase_id"]),
                tuple(SignalMovement(*_record_movement(item)) for item in phase_movements),
            )
        )
    conflicts: list[tuple[SignalMovement, SignalMovement]] = []
    for pair in conflict_values:
        if type(pair) is not list or len(pair) != 2:
            raise ValueError("record signal conflict must be an exact pair")
        conflicts.append(
            (
                SignalMovement(*_record_movement(pair[0])),
                SignalMovement(*_record_movement(pair[1])),
            )
        )
    requests = tuple(None if item is None else _record_text(item) for item in request_values)
    configuration = SignalConfiguration(
        movements,
        tuple(phases),
        tuple(conflicts),
        _record_scalar(configuration_row["dt"], lower=0.0, upper=float("inf")),
        _record_scalar(configuration_row["minimum_green"], lower=0.0, upper=float("inf")),
        _record_scalar(configuration_row["yellow"], lower=0.0, upper=float("inf")),
        _record_scalar(configuration_row["all_red"], lower=0.0, upper=float("inf")),
        _record_scalar(configuration_row["yellow_factor"], lower=0.0, upper=1.0),
    )
    identity = {movement: 1.0 for movement in configuration.movements}
    plan = NetworkSignalPlan(
        _record_text(row["node_id"]),
        configuration,
        _record_text(row["initial_phase_id"]),
        requests,
        tuple(identity for _ in requests),
    )
    if _plan_static_body(plan) != row:
        raise ValueError("record signal-plan static input is not in canonical form")
    return plan


def _record_movement(value: object) -> tuple[str, str]:
    row = _record_dict(
        value,
        keys=frozenset({"incoming_link_id", "outgoing_link_id"}),
    )
    incoming = row["incoming_link_id"]
    outgoing = row["outgoing_link_id"]
    if (
        type(incoming) is not str
        or type(outgoing) is not str
        or not incoming
        or not outgoing
        or incoming != incoming.strip()
        or outgoing != outgoing.strip()
        or incoming == outgoing
    ):
        raise ValueError("record movement is not an exact directed movement")
    return incoming, outgoing


def _record_matrix(
    value: object,
    *,
    steps: int,
    width: int,
) -> tuple[tuple[float, ...], ...]:
    if type(value) is not list or len(value) != steps:
        raise ValueError("record matrix has the wrong step count")
    rows: list[tuple[float, ...]] = []
    for row in value:
        if type(row) is not list or len(row) != width:
            raise ValueError("record matrix has the wrong movement width")
        rows.append(tuple(_record_scalar(item, lower=0.0, upper=1.0) for item in row))
    return tuple(rows)


def _validate_binding_record(record: object) -> None:
    root_keys = frozenset(
        {
            "schema_version",
            "purpose",
            "scientific_evidence",
            "empirical_evidence",
            "causal_claim",
            "integrity",
            "source_bundle",
            "bundle_manifest_sha256",
            "assignment",
            "pairing_context_sha256",
            "event_topology",
            "event_topology_sha256",
            "road_network",
            "network_topology_sha256",
            "signal_plan_static",
            "plan_static_sha256",
            "movement_binding_sha256",
            "segment_to_movement",
            "time_grid",
            "movement_order",
            "reference_incident_factor_by_step",
            "event_incident_factor_by_step",
            "raw_incident_loss_by_step",
            "signal_opportunity_by_step",
            "signal_opportunity_weighted_loss_by_step",
            "dose",
            "perturbation",
            "scope",
            "record_sha256",
        }
    )
    root = _record_dict(record, keys=root_keys)
    if (
        root["schema_version"] != _SCHEMA_VERSION
        or root["purpose"] != "development_software_model_event_to_signal_plan_bridge"
        or root["scientific_evidence"] is not False
        or root["empirical_evidence"] is not False
        or root["causal_claim"] is not False
    ):
        raise ValueError("record authority and scientific-scope literals drifted")
    integrity = _record_dict(
        root["integrity"],
        keys=frozenset({"record_self_hash_role", "external_authenticity_provided"}),
    )
    if integrity != {
        "record_self_hash_role": "accidental_corruption_detection_only",
        "external_authenticity_provided": False,
    }:
        raise ValueError("record self-hash or external-authenticity scope drifted")
    for name in (
        "bundle_manifest_sha256",
        "pairing_context_sha256",
        "event_topology_sha256",
        "network_topology_sha256",
        "plan_static_sha256",
        "movement_binding_sha256",
        "record_sha256",
    ):
        _record_sha256(root[name])

    source_bundle = _record_dict(
        root["source_bundle"],
        keys=frozenset({"generator", "negative_control_roles", "design"}),
    )
    generator = _record_dict(
        source_bundle["generator"],
        keys=frozenset({"name", "version", "sampling_algorithm", "seed", "draw_index"}),
    )
    if (
        generator["name"] != "topology_aware_local_supply_loss"
        or generator["version"] != "1.0.0"
        or generator["sampling_algorithm"] != "sha256_labelled_53bit_v1"
    ):
        raise ValueError("record source generator identity drifted")
    generator_seed = _record_integer(generator["seed"], lower=0, upper=2**64 - 1)
    draw_index = _record_integer(generator["draw_index"], lower=0, upper=2**63 - 1)
    negative_role_values = source_bundle["negative_control_roles"]
    if type(negative_role_values) is not list:
        raise TypeError("record negative-control roles must be an exact list")
    negative_roles: list[AssignmentRole] = []
    for value in negative_role_values:
        if type(value) is not str:
            raise TypeError("record negative-control role must be an exact string")
        try:
            role = AssignmentRole(value)
        except ValueError as exc:
            raise ValueError("record negative-control role is unknown") from exc
        if role is AssignmentRole.PRIMARY:
            raise ValueError("record primary role cannot be a negative control")
        negative_roles.append(role)
    if len(set(negative_roles)) != len(negative_roles) or negative_roles != sorted(
        negative_roles, key=lambda item: item.value
    ):
        raise ValueError("record negative-control roles are not unique and canonical")
    topology = _record_topology(root["event_topology"])
    design = _record_design(source_bundle["design"])
    if sha256_json(topology.as_dict()) != root["event_topology_sha256"]:
        raise ValueError("record event-topology digest disagrees")

    assignment = _record_dict(
        root["assignment"],
        keys=frozenset(
            {
                "assignment_id",
                "pair_id",
                "role",
                "supply_loss_assigned",
                "corridor",
                "capacity_loss_fraction",
                "reduced_capacity_multiplier",
                "onset",
                "impairment_end",
                "recovery_end",
                "impairment_duration",
                "recovery_duration",
                "pairing_context",
            }
        ),
    )
    role_values = {role.value for role in AssignmentRole}
    if assignment["role"] not in role_values:
        raise ValueError("record assignment role is unknown")
    supply_assigned = assignment["role"] != AssignmentRole.NO_EVENT.value
    if assignment["supply_loss_assigned"] is not supply_assigned:
        raise ValueError("record assignment role and supply-loss state disagree")
    for name in ("assignment_id", "pair_id"):
        value = assignment[name]
        if type(value) is not str or not value or value != value.strip():
            raise ValueError("record assignment identity is invalid")
    corridor = assignment["corridor"]
    if (
        type(corridor) is not list
        or len(corridor) != 1
        or type(corridor[0]) is not str
        or not corridor[0]
        or corridor[0] != corridor[0].strip()
    ):
        raise ValueError("record corridor must contain one exact segment id")
    loss = _record_scalar(assignment["capacity_loss_fraction"], lower=0.0, upper=1.0)
    if loss == 0.0:
        raise ValueError("record capacity loss must be strictly positive")
    reduced = _record_scalar(assignment["reduced_capacity_multiplier"], lower=0.0, upper=1.0)
    if reduced != 1.0 - loss:
        raise ValueError("record reduced multiplier is not one minus loss")
    onset = _record_scalar(assignment["onset"], lower=0.0, upper=float("inf"))
    impairment_end = _record_scalar(assignment["impairment_end"], lower=0.0, upper=float("inf"))
    recovery_end = _record_scalar(assignment["recovery_end"], lower=0.0, upper=float("inf"))
    if not onset < impairment_end <= recovery_end:
        raise ValueError("record event chronology is invalid")
    impairment_duration = _record_scalar(
        assignment["impairment_duration"], lower=0.0, upper=float("inf")
    )
    recovery_duration = _record_scalar(
        assignment["recovery_duration"], lower=0.0, upper=float("inf")
    )
    if (
        impairment_duration == 0.0
        or impairment_duration != impairment_end - onset
        or recovery_duration != recovery_end - impairment_end
    ):
        raise ValueError("record event durations disagree with boundaries")

    context = _record_dict(
        assignment["pairing_context"],
        keys=frozenset(
            {
                "demand_scenario_id",
                "initial_state_id",
                "control_context_id",
                "behavior_version",
                "simulation_seed",
            }
        ),
    )
    for name in (
        "demand_scenario_id",
        "initial_state_id",
        "control_context_id",
        "behavior_version",
    ):
        value = context[name]
        if type(value) is not str or not value or value != value.strip():
            raise ValueError("record pairing context string is invalid")
    seed = context["simulation_seed"]
    if type(seed) is not int or seed < 0 or seed > 2**64 - 1:
        raise ValueError("record pairing simulation seed is invalid")
    if sha256_json(context) != root["pairing_context_sha256"]:
        raise ValueError("record pairing-context digest disagrees")

    pairing_context = PairingContext(
        context["demand_scenario_id"],
        context["initial_state_id"],
        context["control_context_id"],
        context["behavior_version"],
        seed,
    )
    replayed_bundle = LocalSupplyLossGenerator(topology, design).generate(
        seed=generator_seed,
        draw_index=draw_index,
        pairing_context=pairing_context,
        negative_controls=tuple(negative_roles),
    )
    selected_role = AssignmentRole(assignment["role"])
    replayed_assignment = _assignment_for_role(replayed_bundle, selected_role)
    if replayed_assignment.as_dict() != assignment:
        raise ValueError("record assignment is not the deterministic source-bundle replay")
    if replayed_bundle.manifest_sha256 != root["bundle_manifest_sha256"]:
        raise ValueError("record bundle-manifest digest disagrees with source replay")

    road_network = _record_road_network(root["road_network"])
    if sha256_json(_network_topology_body(road_network)) != root["network_topology_sha256"]:
        raise ValueError("record road-network digest disagrees")
    static_plan = _record_signal_plan_static(root["signal_plan_static"])
    if sha256_json(_plan_static_body(static_plan)) != root["plan_static_sha256"]:
        raise ValueError("record signal-plan-static digest disagrees")
    if static_plan.configuration.dt != road_network.dt:
        raise ValueError("record signal plan and road network dt disagree")
    node_by_id = {node.node_id: node for node in road_network.junctions}
    bound_node = node_by_id.get(static_plan.node_id)
    if bound_node is None or bound_node.node_type != "mutual_restriction_partial_fifo":
        raise ValueError("record signal plan is not bound to the required road junction")
    if any(value != 1.0 for value in bound_node.movement_capacity_factors):
        raise ValueError("record bound junction base capacity factors are not identity")
    positive_movements = tuple(
        (item.incoming_link_id, item.outgoing_link_id) for item in _positive_movements(bound_node)
    )
    plan_movements = tuple(
        (item.incoming_link_id, item.outgoing_link_id)
        for item in static_plan.configuration.movements
    )
    if len(positive_movements) != len(plan_movements) or set(positive_movements) != set(
        plan_movements
    ):
        raise ValueError("record plan movement support differs from the road junction")

    movement_order_value = root["movement_order"]
    if type(movement_order_value) is not list or not movement_order_value:
        raise ValueError("record movement order must be a non-empty exact list")
    movement_order = tuple(_record_movement(item) for item in movement_order_value)
    if len(set(movement_order)) != len(movement_order):
        raise ValueError("record movement order contains duplicates")
    if movement_order != plan_movements:
        raise ValueError("record movement order differs from signal-plan configuration")
    binding_value = root["segment_to_movement"]
    if type(binding_value) is not list or not binding_value:
        raise ValueError("record movement binding must be a non-empty exact list")
    binding_rows: list[tuple[str, tuple[str, str]]] = []
    for value in binding_value:
        row = _record_dict(
            value,
            keys=frozenset({"segment_id", "incoming_link_id", "outgoing_link_id"}),
        )
        segment = row["segment_id"]
        if type(segment) is not str or not segment or segment != segment.strip():
            raise ValueError("record segment id is invalid")
        movement = _record_movement(
            {
                "incoming_link_id": row["incoming_link_id"],
                "outgoing_link_id": row["outgoing_link_id"],
            }
        )
        binding_rows.append((segment, movement))
    if len({row[0] for row in binding_rows}) != len(binding_rows) or len(
        {row[1] for row in binding_rows}
    ) != len(binding_rows):
        raise ValueError("record movement binding is not injective")
    if tuple(segment for segment, _ in binding_rows) != topology.segment_ids:
        raise ValueError("record movement binding differs from canonical event topology")
    if any(movement not in movement_order for _, movement in binding_rows):
        raise ValueError("record movement binding references an unknown movement")
    if corridor[0] not in {segment for segment, _ in binding_rows}:
        raise ValueError("record corridor is absent from the movement binding")
    if sha256_json(binding_value) != root["movement_binding_sha256"]:
        raise ValueError("record movement-binding digest disagrees")
    target_movement = dict(binding_rows)[corridor[0]]
    if sum(movement[1] == target_movement[1] for movement in movement_order) != 1:
        raise ValueError("record target movement output is not singly representable")

    grid = _record_dict(
        root["time_grid"],
        keys=frozenset(
            {
                "dt",
                "steps",
                "onset_step",
                "impairment_end_step",
                "recovery_end_step",
                "interval_semantics",
                "profile_evaluation",
                "physical_time_unit_claim",
                "clipping_or_substep_rounding",
            }
        ),
    )
    dt = _record_scalar(grid["dt"], lower=0.0, upper=float("inf"))
    if dt == 0.0 or type(grid["steps"]) is not int or grid["steps"] < 1:
        raise ValueError("record integer time grid is invalid")
    steps = grid["steps"]
    if dt != static_plan.configuration.dt or steps != static_plan.steps:
        raise ValueError("record time grid differs from the signal-plan static input")
    step_names = ("onset_step", "impairment_end_step", "recovery_end_step")
    if any(type(grid[name]) is not int for name in step_names):
        raise TypeError("record boundary steps must be exact integers")
    onset_step, impairment_step, recovery_step = (grid[name] for name in step_names)
    if not 0 <= onset_step < impairment_step <= recovery_step <= steps:
        raise ValueError("record boundary steps are outside the exact horizon")
    exact_grid = tuple(float(value) for value in dt * np.arange(steps + 1, dtype=np.float64))
    if (
        onset != exact_grid[onset_step]
        or impairment_end != exact_grid[impairment_step]
        or recovery_end != exact_grid[recovery_step]
        or grid["interval_semantics"] != "left_closed_right_open_step_intervals"
        or grid["profile_evaluation"] != "integer_step_interval_start"
        or grid["physical_time_unit_claim"] is not None
        or grid["clipping_or_substep_rounding"] is not False
    ):
        raise ValueError("record exact-grid semantics drifted")

    width = len(movement_order)
    reference = _record_matrix(root["reference_incident_factor_by_step"], steps=steps, width=width)
    event = _record_matrix(root["event_incident_factor_by_step"], steps=steps, width=width)
    raw = _record_matrix(root["raw_incident_loss_by_step"], steps=steps, width=width)
    opportunity = _record_matrix(root["signal_opportunity_by_step"], steps=steps, width=width)
    weighted = _record_matrix(
        root["signal_opportunity_weighted_loss_by_step"],
        steps=steps,
        width=width,
    )
    if any(value != 1.0 for row in reference for value in row):
        raise ValueError("record reference incident schedule is not identity")
    expected_opportunity = _signal_opportunity(static_plan)
    if opportunity != expected_opportunity:
        raise ValueError("record signal opportunity is not request/configuration replay-derived")
    target_index = movement_order.index(target_movement)
    for step in range(steps):
        if not supply_assigned or step < onset_step or step >= recovery_step:
            expected_target = 1.0
        elif step < impairment_step:
            expected_target = reduced
        else:
            recovery_steps = recovery_step - impairment_step
            expected_target = reduced + ((step - impairment_step) / recovery_steps) * loss
        for index in range(width):
            expected_event = expected_target if index == target_index else 1.0
            if event[step][index] != expected_event:
                raise ValueError("record event schedule differs from the event contract")
            expected_raw = reference[step][index] - event[step][index]
            if raw[step][index] != expected_raw:
                raise ValueError("record raw loss is not reference minus event")
            if weighted[step][index] != opportunity[step][index] * expected_raw:
                raise ValueError("record opportunity-weighted loss is inconsistent")
    if any(value != 0.0 for row in raw[:onset_step] for value in row):
        raise ValueError("record pre-event schedule is not strictly identity")

    dose = _record_dict(
        root["dose"],
        keys=frozenset(
            {
                "primary_estimand",
                "canonical_raw_incident_dose",
                "mechanically_computed_peak_raw_loss",
                "caller_supplied_epsilon",
                "diagnostic_estimand",
                "signal_opportunity_weighted_dose",
            }
        ),
    )
    if (
        dose["primary_estimand"] != "full_horizon_movement_mean_raw_incident_loss"
        or dose["caller_supplied_epsilon"] is not False
        or dose["diagnostic_estimand"]
        != "signal_opportunity_weighted_raw_loss_over_total_signal_opportunity"
    ):
        raise ValueError("record dose estimands or caller authority drifted")
    expected_raw_dose = sum(sum(row) for row in raw) / (steps * width)
    expected_peak = max(value for row in raw for value in row)
    if (
        dose["canonical_raw_incident_dose"] != expected_raw_dose
        or dose["mechanically_computed_peak_raw_loss"] != expected_peak
    ):
        raise ValueError("record raw dose is not mechanically schedule-derived")
    opportunity_total = sum(sum(row) for row in opportunity)
    expected_weighted_dose = (
        None if opportunity_total == 0.0 else sum(sum(row) for row in weighted) / opportunity_total
    )
    if dose["signal_opportunity_weighted_dose"] != expected_weighted_dose:
        raise ValueError("record opportunity-weighted dose is inconsistent")

    perturbation = _record_dict(
        root["perturbation"],
        keys=frozenset(
            {
                "pre_event_incident_schedule_strictly_identity",
                "activity_set_switch",
                "cycle_breaking_edge_removal",
                "all_baseline_cycles_eliminated",
                "smooth_differential_interpretation_permitted",
            }
        ),
    )
    if perturbation["pre_event_incident_schedule_strictly_identity"] is not True:
        raise ValueError("record pre-event identity assertion drifted")
    for name in (
        "activity_set_switch",
        "cycle_breaking_edge_removal",
        "all_baseline_cycles_eliminated",
    ):
        if type(perturbation[name]) is not bool:
            raise TypeError("record perturbation flags must be exact booleans")
    removed_edges = frozenset(
        movement
        for index, movement in enumerate(movement_order)
        if any(row[index] == 1.0 for row in raw)
    )
    graph_edges = _network_graph_edges(road_network)
    if not removed_edges.issubset(graph_edges):
        raise ValueError("record full-closure edge is outside road-network support")
    activity_switch = bool(removed_edges)
    cycle_breaking = any(
        _has_path(graph_edges - {edge}, edge[1], edge[0]) for edge in removed_edges
    )
    baseline_cyclic = _has_directed_cycle(graph_edges)
    event_cyclic = _has_directed_cycle(graph_edges - removed_edges)
    all_cycles_eliminated = baseline_cyclic and not event_cyclic
    if perturbation["activity_set_switch"] is not activity_switch:
        raise ValueError("record activity-set switch is not schedule-derived")
    if perturbation["cycle_breaking_edge_removal"] is not cycle_breaking:
        raise ValueError("record cycle-breaking flag is not road-graph-derived")
    if perturbation["all_baseline_cycles_eliminated"] is not all_cycles_eliminated:
        raise ValueError("record cycle-elimination flag is not road-graph-derived")
    expected_smooth = False if activity_switch else None
    if perturbation["smooth_differential_interpretation_permitted"] is not expected_smooth:
        raise ValueError("record smooth-differential interpretation drifted")

    scope = _record_dict(
        root["scope"],
        keys=frozenset(
            {
                "target_cardinality",
                "network_binding",
                "road_element_semantics",
                "real_event_or_causal_validation",
            }
        ),
    )
    if scope != {
        "target_cardinality": "exactly_one_event_segment_and_one_directed_movement",
        "network_binding": "exact_positive_movement_support_at_one_integrated_node",
        "road_element_semantics": "explicit_mapping_only_not_inferred_from_labels",
        "real_event_or_causal_validation": False,
    }:
        raise ValueError("record scope or authority literals drifted")
    body = dict(root)
    expected_record_sha256 = body.pop("record_sha256")
    if sha256_json(body) != expected_record_sha256:
        raise ValueError("record SHA-256 mismatch")


def verify_binding_record(record: Mapping[str, object]) -> bool:
    """Validate exact schema, replayed semantics, derivations, and corruption hash.

    A true result is not an authenticity attestation and does not make this
    development-only synthetic record empirical or causal evidence.
    """

    try:
        _validate_binding_record(record)
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    return True


def bind_local_supply_loss_to_signal_plan(
    *,
    bundle: GeneratedEventBundle,
    role: AssignmentRole,
    network: SynchronousNetworkCTM,
    reference_plan: NetworkSignalPlan,
    segment_to_movement: Mapping[str, SignalMovement],
) -> LocalSupplyLossSignalPlanBinding:
    """Bind one generated assignment to an exact integrated signal-plan grid."""

    bundle = _revalidate_bundle(bundle)
    assignment = _assignment_for_role(bundle, role)
    network = _revalidate_network(network)
    if type(reference_plan) is not NetworkSignalPlan:
        raise TypeError("reference_plan must be an exact NetworkSignalPlan")
    NetworkSignalPlan.__post_init__(reference_plan)
    if reference_plan.configuration.dt != network.dt:
        raise ValueError("reference plan dt must exactly equal bound network dt")

    node_by_id = {node.node_id: node for node in network.junctions}
    node = node_by_id.get(reference_plan.node_id)
    if node is None:
        raise ValueError("reference plan node is absent from the bound network")
    if node.node_type != "mutual_restriction_partial_fifo":
        raise ValueError("integrated bridge requires a mutual_restriction_partial_fifo node")
    if any(callable(value) or float(value) != 1.0 for value in node.movement_capacity_factors):
        raise ValueError("bound network node must have exact identity base capacity factors")
    positive_movements = _positive_movements(node)
    configuration_movements = reference_plan.configuration.movements
    if len(positive_movements) != len(configuration_movements) or set(positive_movements) != set(
        configuration_movements
    ):
        raise ValueError(
            "reference plan movements must exactly match positive network movement support"
        )

    if type(segment_to_movement) not in _EXACT_MAPPING_TYPES:
        raise TypeError("segment_to_movement must be an exact dict or mappingproxy")
    mapping = dict(segment_to_movement)
    if any(type(segment) is not str for segment in mapping):
        raise TypeError("segment_to_movement keys must be exact strings")
    expected_segments = set(bundle.topology.segment_ids)
    if set(mapping) != expected_segments:
        raise ValueError("segment_to_movement keys must exactly match event topology segments")
    canonical_by_value = {movement: movement for movement in configuration_movements}
    canonical_pairs: list[tuple[str, SignalMovement]] = []
    for segment in bundle.topology.segment_ids:
        movement = mapping[segment]
        if type(movement) is not SignalMovement:
            raise TypeError("every mapped target must be an exact SignalMovement")
        SignalMovement.__post_init__(movement)
        if movement not in canonical_by_value:
            raise ValueError(f"segment {segment!r} maps to an unknown plan movement")
        canonical_pairs.append((segment, canonical_by_value[movement]))
    mapped_movements = tuple(movement for _, movement in canonical_pairs)
    if len(set(mapped_movements)) != len(mapped_movements):
        raise ValueError("event topology segments must map to distinct directed movements")
    if len(assignment.corridor) != 1:
        raise ValueError("development bridge supports exactly one target segment")
    target = dict(canonical_pairs)[assignment.corridor[0]]
    if (
        sum(
            movement.outgoing_link_id == target.outgoing_link_id
            for movement in configuration_movements
        )
        != 1
    ):
        raise ValueError(
            "single target is not representable because its output is shared by "
            "another positive movement"
        )

    for row in reference_plan.incident_factor_by_step:
        if any(row[movement] != 1.0 for movement in configuration_movements):
            raise ValueError("reference incident schedule must be strictly identity")

    grid = _exact_step_grid(reference_plan)
    onset_step = _boundary_step(assignment.onset, name="onset", grid=grid)
    impairment_end_step = _boundary_step(
        assignment.impairment_end, name="impairment_end", grid=grid
    )
    recovery_end_step = _boundary_step(assignment.recovery_end, name="recovery_end", grid=grid)
    if not onset_step < impairment_end_step <= recovery_end_step:
        raise ValueError("integer event steps must satisfy onset < impairment_end <= recovery_end")

    event_rows: list[dict[SignalMovement, float]] = []
    for step in range(reference_plan.steps):
        target_value = _incident_value(
            assignment,
            step=step,
            onset_step=onset_step,
            impairment_end_step=impairment_end_step,
            recovery_end_step=recovery_end_step,
        )
        event_rows.append(
            {
                movement: target_value if movement == target else 1.0
                for movement in configuration_movements
            }
        )
    event_plan = NetworkSignalPlan(
        node_id=reference_plan.node_id,
        configuration=reference_plan.configuration,
        initial_phase_id=reference_plan.initial_phase_id,
        request_by_step=reference_plan.request_by_step,
        incident_factor_by_step=tuple(event_rows),
    )

    raw_loss = tuple(
        tuple(
            reference_plan.incident_factor_by_step[step][movement]
            - event_plan.incident_factor_by_step[step][movement]
            for movement in configuration_movements
        )
        for step in range(reference_plan.steps)
    )
    if any(value != 0.0 for row in raw_loss[:onset_step] for value in row):
        raise RuntimeError("pre-event incident factors are not strict identity")
    opportunity = _signal_opportunity(reference_plan)
    weighted_loss = tuple(
        tuple(signal * loss for signal, loss in zip(signal_row, loss_row, strict=True))
        for signal_row, loss_row in zip(opportunity, raw_loss, strict=True)
    )
    raw_dose = float(
        sum(sum(row) for row in raw_loss) / (reference_plan.steps * len(configuration_movements))
    )
    peak_raw_loss = max(value for row in raw_loss for value in row)
    opportunity_total = float(sum(sum(row) for row in opportunity))
    weighted_dose = (
        None
        if opportunity_total == 0.0
        else float(sum(sum(row) for row in weighted_loss) / opportunity_total)
    )

    removed_edges = frozenset(
        (movement.incoming_link_id, movement.outgoing_link_id)
        for movement_index, movement in enumerate(configuration_movements)
        if any(row[movement_index] == 1.0 for row in raw_loss)
    )
    graph_edges = _network_graph_edges(network)
    activity_switch = bool(removed_edges)
    cycle_breaking = any(
        _has_path(graph_edges - {edge}, edge[1], edge[0]) for edge in removed_edges
    )
    baseline_cyclic = _has_directed_cycle(graph_edges)
    event_cyclic = _has_directed_cycle(graph_edges - removed_edges)

    mapping_body = [
        {"segment_id": segment, **_movement_row(movement)} for segment, movement in canonical_pairs
    ]
    return _issue_binding(
        bound_network=network,
        bundle=bundle,
        role=role,
        reference_plan=reference_plan,
        event_plan=event_plan,
        segment_to_movement=tuple(canonical_pairs),
        onset_step=onset_step,
        impairment_end_step=impairment_end_step,
        recovery_end_step=recovery_end_step,
        raw_incident_loss_by_step=raw_loss,
        signal_opportunity_by_step=opportunity,
        signal_opportunity_weighted_loss_by_step=weighted_loss,
        canonical_raw_incident_dose=raw_dose,
        mechanically_computed_peak_raw_loss=peak_raw_loss,
        signal_opportunity_weighted_dose=weighted_dose,
        event_topology_sha256=sha256_json(bundle.topology.as_dict()),
        network_topology_sha256=sha256_json(_network_topology_body(network)),
        plan_static_sha256=sha256_json(_plan_static_body(reference_plan)),
        movement_binding_sha256=sha256_json(mapping_body),
        activity_set_switch=activity_switch,
        cycle_breaking_edge_removal=cycle_breaking,
        all_baseline_cycles_eliminated=baseline_cyclic and not event_cyclic,
    )
