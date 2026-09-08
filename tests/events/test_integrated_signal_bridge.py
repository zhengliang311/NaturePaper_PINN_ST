from __future__ import annotations

import json
from dataclasses import replace
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.events import (
    LocalSupplyLossSignalPlanBinding as PublicBinding,
)
from cascade_pinn.events import (
    bind_local_supply_loss_to_signal_plan as public_bind,
)
from cascade_pinn.events import verify_binding_record as public_verify
from cascade_pinn.events.generator import (
    LocalSupplyLossDesign,
    LocalSupplyLossGenerator,
    sha256_json,
)
from cascade_pinn.events.integrated_signal_bridge import (
    LocalSupplyLossSignalPlanBinding,
    bind_local_supply_loss_to_signal_plan,
    verify_binding_record,
)
from cascade_pinn.events.model import AssignmentRole, PairingContext, SegmentTopology
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.integrated_signal_network import (
    NetworkSignalPlan,
    run_integrated_signal_network,
)
from cascade_pinn.physics.network import NetworkJunction, NetworkLink, SynchronousNetworkCTM
from cascade_pinn.physics.signals import SignalConfiguration, SignalMovement, SignalPhase


def _fd() -> TriangularFundamentalDiagram:
    return TriangularFundamentalDiagram(1.0, 1.0, 200.0)


def _link(link_id: str, upstream: str | None, downstream: str | None) -> NetworkLink:
    return NetworkLink(link_id, _fd(), 4.0, 4, upstream, downstream)


def _exclusive_intervals(incoming_count: int) -> np.ndarray:
    values = np.zeros((incoming_count, 2, 2, 2), dtype=np.float64)
    values[:, 0, 0] = (0.0, 1.0)
    values[:, 1, 1] = (0.0, 1.0)
    return values


def _network() -> SynchronousNetworkCTM:
    return SynchronousNetworkCTM(
        links=(
            _link("i", None, "x"),
            _link("o0", "x", None),
            _link("o1", "x", None),
        ),
        junctions=(
            NetworkJunction(
                node_id="x",
                node_type="mutual_restriction_partial_fifo",
                incoming_links=("i",),
                outgoing_links=("o0", "o1"),
                turning_ratios=((0.5, 0.5),),
                priorities=(1.0,),
                mutual_restriction_intervals=_exclusive_intervals(1),
            ),
        ),
        dt=1.0,
        source_demands={"i": 0.0},
        sink_supplies={"o0": 100.0, "o1": 100.0},
    )


def _plan(*, incident: float = 1.0, steps: int = 10) -> NetworkSignalPlan:
    movements = (SignalMovement("i", "o0"), SignalMovement("i", "o1"))
    configuration = SignalConfiguration(
        movements=movements,
        phases=(SignalPhase("all", movements),),
        conflicts=(),
        dt=1.0,
        minimum_green=1.0,
        yellow=1.0,
        all_red=1.0,
    )
    row = {movement: incident for movement in movements}
    return NetworkSignalPlan("x", configuration, "all", (None,) * steps, (row,) * steps)


def _switching_plan(*, steps: int = 10) -> NetworkSignalPlan:
    movements = (SignalMovement("i", "o0"), SignalMovement("i", "o1"))
    configuration = SignalConfiguration(
        movements=movements,
        phases=(
            SignalPhase("left", (movements[0],)),
            SignalPhase("right", (movements[1],)),
        ),
        conflicts=((movements[0], movements[1]),),
        dt=1.0,
        minimum_green=1.0,
        yellow=1.0,
        all_red=1.0,
    )
    row = {movement: 1.0 for movement in movements}
    return NetworkSignalPlan("x", configuration, "left", (None,) * steps, (row,) * steps)


def _context() -> PairingContext:
    return PairingContext("demand", "state", "control", "behaviour", 73)


def _topology() -> SegmentTopology:
    return SegmentTopology(("s0", "s1"), (), "event-targets-v1")


def _bundle(
    *,
    topology: SegmentTopology | None = None,
    onset: float = 1.0,
    impairment: float = 2.0,
    recovery: float = 2.0,
    loss: float = 0.5,
    controls: tuple[AssignmentRole, ...] = (
        AssignmentRole.NO_EVENT,
        AssignmentRole.LOCATION_PERMUTATION,
        AssignmentRole.TIME_PERMUTATION,
    ),
):
    selected_topology = topology or _topology()
    design = LocalSupplyLossDesign(
        onset_range=(onset, onset),
        impairment_duration_range=(impairment, impairment),
        recovery_duration_range=(recovery, recovery),
        capacity_loss_fractions=(loss,),
        corridor_min_segments=1,
        corridor_max_segments=1,
        eligible_segments=selected_topology.segment_ids,
        time_control_offsets=(5.0,),
        design_id="fixed-grid-event-v1",
    )
    return LocalSupplyLossGenerator(selected_topology, design).generate(
        seed=11,
        pairing_context=_context(),
        negative_controls=controls,
    )


def _mapping(plan: NetworkSignalPlan) -> dict[str, SignalMovement]:
    return {
        "s0": plan.configuration.movements[0],
        "s1": plan.configuration.movements[1],
    }


def _bind(role: AssignmentRole = AssignmentRole.PRIMARY):
    plan = _plan()
    bundle = _bundle()
    return bind_local_supply_loss_to_signal_plan(
        bundle=bundle,
        role=role,
        network=_network(),
        reference_plan=plan,
        segment_to_movement=_mapping(plan),
    )


def test_primary_bridge_uses_exact_left_closed_integer_step_profile_and_raw_dose() -> None:
    binding = _bind()
    movement_order = binding.reference_plan.configuration.movements
    target = dict(binding.segment_to_movement)[binding.assignment.corridor[0]]
    other = next(movement for movement in movement_order if movement != target)

    assert (binding.onset_step, binding.impairment_end_step, binding.recovery_end_step) == (
        1,
        3,
        5,
    )
    assert [row[target] for row in binding.event_plan.incident_factor_by_step] == [
        1.0,
        0.5,
        0.5,
        0.5,
        0.75,
        1.0,
        1.0,
        1.0,
        1.0,
        1.0,
    ]
    assert all(row[other] == 1.0 for row in binding.event_plan.incident_factor_by_step)
    assert all(
        factor == 1.0
        for row in binding.reference_plan.incident_factor_by_step
        for factor in row.values()
    )
    assert binding.raw_incident_loss_by_step[0] == (0.0, 0.0)
    assert binding.canonical_raw_incident_dose == pytest.approx(1.75 / 20.0)
    assert binding.mechanically_computed_peak_raw_loss == 0.5
    assert binding.signal_opportunity_weighted_dose == pytest.approx(1.75 / 20.0)

    record = binding.audit_record()
    assert verify_binding_record(record)
    assert record["scientific_evidence"] is False
    assert record["empirical_evidence"] is False
    assert record["causal_claim"] is False
    assert record["time_grid"]["interval_semantics"] == (  # type: ignore[index]
        "left_closed_right_open_step_intervals"
    )
    assert record["dose"]["caller_supplied_epsilon"] is False  # type: ignore[index]


def test_recovery_end_boundary_is_identity_but_last_executed_recovery_interval_has_loss() -> None:
    binding = _bind()
    target = dict(binding.segment_to_movement)[binding.assignment.corridor[0]]

    # Factors are evaluated at interval left endpoints.  The recovery_end=5
    # boundary itself is identity, while the final executed recovery interval
    # [4, 5) still carries the factor evaluated at t=4.
    assert binding.event_plan.incident_factor_by_step[4][target] == 0.75
    assert binding.event_plan.incident_factor_by_step[binding.recovery_end_step][target] == 1.0


def test_public_events_api_exports_bridge_factory_type_and_record_verifier() -> None:
    assert PublicBinding is LocalSupplyLossSignalPlanBinding
    assert public_bind is bind_local_supply_loss_to_signal_plan
    assert public_verify is verify_binding_record


def test_event_plan_executes_in_integrated_model_with_exact_movement_identity() -> None:
    binding = _bind()
    state = {link_id: np.zeros(4) for link_id in ("i", "o0", "o1")}
    result = run_integrated_signal_network(
        binding.bound_network,
        state,
        (binding.event_plan,),
    )
    np.testing.assert_array_equal(
        result.incident_factor_by_step["x"], binding.event_plan.incident_matrix
    )


def test_matched_controls_preserve_pairing_and_static_binding_metadata() -> None:
    bindings = {role: _bind(role) for role in AssignmentRole}
    common_hash_fields = (
        "event_topology_sha256",
        "network_topology_sha256",
        "plan_static_sha256",
        "movement_binding_sha256",
    )
    for field in common_hash_fields:
        assert len({getattr(value, field) for value in bindings.values()}) == 1
    assert len({value.assignment.pair_id for value in bindings.values()}) == 1
    assert len({value.assignment.pairing_context for value in bindings.values()}) == 1

    no_event = bindings[AssignmentRole.NO_EVENT]
    assert no_event.canonical_raw_incident_dose == 0.0
    assert no_event.mechanically_computed_peak_raw_loss == 0.0
    assert all(
        factor == 1.0
        for row in no_event.event_plan.incident_factor_by_step
        for factor in row.values()
    )
    primary = bindings[AssignmentRole.PRIMARY]
    location = bindings[AssignmentRole.LOCATION_PERMUTATION]
    time = bindings[AssignmentRole.TIME_PERMUTATION]
    assert primary.assignment.corridor != location.assignment.corridor
    assert primary.onset_step == location.onset_step == 1
    assert primary.assignment.corridor == time.assignment.corridor
    assert time.onset_step == 6


@pytest.mark.parametrize("kind", ["missing", "extra", "duplicate", "unknown", "nonmovement"])
def test_mapping_is_exact_injective_and_rejects_unknown_targets(kind: str) -> None:
    plan = _plan()
    mapping: object = _mapping(plan)
    if kind == "missing":
        mapping = {"s0": plan.configuration.movements[0]}
    elif kind == "extra":
        mapping = {**_mapping(plan), "s2": SignalMovement("i", "o2")}
    elif kind == "duplicate":
        mapping = {"s0": plan.configuration.movements[0], "s1": plan.configuration.movements[0]}
    elif kind == "unknown":
        mapping = {"s0": plan.configuration.movements[0], "s1": SignalMovement("i", "o2")}
    else:
        mapping = {"s0": plan.configuration.movements[0], "s1": ("i", "o1")}

    with pytest.raises((TypeError, ValueError)):
        bind_local_supply_loss_to_signal_plan(
            bundle=_bundle(),
            role=AssignmentRole.PRIMARY,
            network=_network(),
            reference_plan=plan,
            segment_to_movement=mapping,  # type: ignore[arg-type]
        )


def test_mappingproxy_is_snapshotted_and_caller_mutation_cannot_retarget() -> None:
    plan = _plan()
    mutable = _mapping(plan)
    binding = bind_local_supply_loss_to_signal_plan(
        bundle=_bundle(),
        role=AssignmentRole.PRIMARY,
        network=_network(),
        reference_plan=plan,
        segment_to_movement=MappingProxyType(mutable),
    )
    before = binding.segment_to_movement
    mutable["s0"] = plan.configuration.movements[1]
    assert binding.segment_to_movement == before


@pytest.mark.parametrize(
    ("onset", "impairment", "recovery", "message"),
    [
        (0.5, 2.0, 2.0, "onset"),
        (1.0, 2.5, 2.0, "impairment_end"),
        (8.0, 2.0, 1.0, "recovery_end"),
    ],
)
def test_substep_and_out_of_horizon_boundaries_are_rejected_without_clipping(
    onset: float, impairment: float, recovery: float, message: str
) -> None:
    plan = _plan()
    with pytest.raises(ValueError, match=message):
        bind_local_supply_loss_to_signal_plan(
            bundle=_bundle(
                onset=onset,
                impairment=impairment,
                recovery=recovery,
                controls=(),
            ),
            role=AssignmentRole.PRIMARY,
            network=_network(),
            reference_plan=plan,
            segment_to_movement=_mapping(plan),
        )


def test_nonidentity_reference_is_rejected_instead_of_composed_or_overwritten() -> None:
    plan = _plan(incident=0.9)
    with pytest.raises(ValueError, match="strictly identity"):
        bind_local_supply_loss_to_signal_plan(
            bundle=_bundle(),
            role=AssignmentRole.PRIMARY,
            network=_network(),
            reference_plan=plan,
            segment_to_movement=_mapping(plan),
        )


def test_multi_segment_corridor_remains_blocked_in_narrow_v01_contract() -> None:
    topology = SegmentTopology(("s0", "s1"), (("s0", "s1"),), "two-target-chain")
    design = LocalSupplyLossDesign(
        onset_range=(1.0, 1.0),
        impairment_duration_range=(2.0, 2.0),
        recovery_duration_range=(2.0, 2.0),
        capacity_loss_fractions=(0.5,),
        corridor_min_segments=2,
        corridor_max_segments=2,
        design_id="two-target-chain-event",
    )
    bundle = LocalSupplyLossGenerator(topology, design).generate(
        seed=1, pairing_context=_context(), negative_controls=()
    )
    plan = _plan()
    with pytest.raises(ValueError, match="exactly one target segment"):
        bind_local_supply_loss_to_signal_plan(
            bundle=bundle,
            role=AssignmentRole.PRIMARY,
            network=_network(),
            reference_plan=plan,
            segment_to_movement=_mapping(plan),
        )


def _cycle_network_and_plan() -> tuple[SynchronousNetworkCTM, NetworkSignalPlan]:
    network = SynchronousNetworkCTM(
        links=(
            _link("source", None, "a"),
            _link("ab", "a", "b"),
            _link("ba", "b", "a"),
            _link("sink", "b", None),
        ),
        junctions=(
            NetworkJunction(
                "a", "priority_merge", ("source", "ba"), ("ab",), priorities=(1.0, 1.0)
            ),
            NetworkJunction(
                "b",
                "mutual_restriction_partial_fifo",
                ("ab",),
                ("ba", "sink"),
                turning_ratios=((0.5, 0.5),),
                priorities=(1.0,),
                mutual_restriction_intervals=_exclusive_intervals(1),
            ),
        ),
        dt=1.0,
        source_demands={"source": 0.0},
        sink_supplies={"sink": 100.0},
    )
    movements = (SignalMovement("ab", "ba"), SignalMovement("ab", "sink"))
    configuration = SignalConfiguration(
        movements,
        (SignalPhase("all", movements),),
        (),
        1.0,
        1.0,
        1.0,
        1.0,
    )
    row = {movement: 1.0 for movement in movements}
    plan = NetworkSignalPlan("b", configuration, "all", (None,) * 5, (row,) * 5)
    return network, plan


def test_full_closure_marks_activity_set_switch_and_cycle_breaking_not_smooth() -> None:
    network, plan = _cycle_network_and_plan()
    topology = SegmentTopology(("cycle_turn",), (), "cycle-turn-v1")
    bundle = _bundle(
        topology=topology,
        onset=1.0,
        impairment=2.0,
        recovery=0.0,
        loss=1.0,
        controls=(),
    )
    binding = bind_local_supply_loss_to_signal_plan(
        bundle=bundle,
        role=AssignmentRole.PRIMARY,
        network=network,
        reference_plan=plan,
        segment_to_movement={"cycle_turn": SignalMovement("ab", "ba")},
    )

    assert binding.activity_set_switch is True
    assert binding.cycle_breaking_edge_removal is True
    assert binding.all_baseline_cycles_eliminated is True
    perturbation = binding.audit_record()["perturbation"]
    assert perturbation["smooth_differential_interpretation_permitted"] is False  # type: ignore[index]


def test_missing_control_role_and_invalid_record_hash_fail_closed() -> None:
    plan = _plan()
    with pytest.raises(ValueError, match="does not contain requested role"):
        bind_local_supply_loss_to_signal_plan(
            bundle=_bundle(controls=()),
            role=AssignmentRole.NO_EVENT,
            network=_network(),
            reference_plan=plan,
            segment_to_movement=_mapping(plan),
        )
    record = _bind().audit_record()
    record["scientific_evidence"] = True
    assert not verify_binding_record(record)


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        (None, "scientific_evidence", True),
        (None, "empirical_evidence", True),
        (None, "causal_claim", True),
        ("scope", "real_event_or_causal_validation", True),
        ("dose", "caller_supplied_epsilon", True),
    ],
)
def test_reself_hashed_authority_mutations_are_rejected(
    section: str | None, key: str, value: object
) -> None:
    record = _bind().audit_record()
    if section is None:
        record[key] = value
    else:
        record[section][key] = value  # type: ignore[index]
    body = dict(record)
    del body["record_sha256"]
    record["record_sha256"] = sha256_json(body)
    assert not verify_binding_record(record)


def test_binding_is_factory_issued_and_sealed_against_constructor_or_field_bypass() -> None:
    with pytest.raises(TypeError, match="issued only"):
        LocalSupplyLossSignalPlanBinding()

    issued = _bind()
    with pytest.raises(TypeError, match="issued only"):
        replace(issued, canonical_raw_incident_dose=0.0)

    unsigned = object.__new__(LocalSupplyLossSignalPlanBinding)
    with pytest.raises(ValueError, match="provenance|sealed"):
        unsigned.audit_record()

    object.__setattr__(issued, "canonical_raw_incident_dose", 0.0)
    with pytest.raises(ValueError, match="issued intact"):
        issued.audit_record()


def _reself_hash(record: dict[str, object]) -> None:
    body = dict(record)
    del body["record_sha256"]
    record["record_sha256"] = sha256_json(body)


def test_record_contains_canonical_replay_inputs_and_limits_self_hash_authority() -> None:
    binding = _bind()
    record = binding.audit_record()

    assert record["event_topology"] == binding.bundle.topology.as_dict()
    assert record["source_bundle"]["generator"] == binding.bundle.manifest()["generator"]  # type: ignore[index]
    assert record["source_bundle"]["design"] == binding.bundle.design.as_dict()  # type: ignore[index]
    assert record["road_network"]["links"][0]["fundamental_diagram"] == {  # type: ignore[index]
        "model": "triangular",
        "free_flow_speed": 1.0,
        "congestion_wave_speed": 1.0,
        "jam_density": 200.0,
    }
    assert record["signal_plan_static"]["request_by_step"] == [None] * 10  # type: ignore[index]
    assert record["integrity"] == {
        "record_self_hash_role": "accidental_corruption_detection_only",
        "external_authenticity_provided": False,
    }
    assert verify_binding_record(json.loads(json.dumps(record)))


@pytest.mark.parametrize(
    "digest_name",
    [
        "bundle_manifest_sha256",
        "event_topology_sha256",
        "network_topology_sha256",
        "plan_static_sha256",
        "movement_binding_sha256",
    ],
)
def test_reself_hashed_digest_substitution_is_rejected(digest_name: str) -> None:
    record = _bind().audit_record()
    record[digest_name] = "0" * 64
    _reself_hash(record)
    assert not verify_binding_record(record)


@pytest.mark.parametrize("mutation", ["road_geometry", "plan_request", "plan_static"])
def test_reself_hashed_static_traffic_input_mutations_are_rejected(mutation: str) -> None:
    record = _bind().audit_record()
    if mutation == "road_geometry":
        record["road_network"]["links"][0]["length"] = 8.0  # type: ignore[index]
    elif mutation == "plan_request":
        record["signal_plan_static"]["request_by_step"][0] = "unknown_phase"  # type: ignore[index]
    else:
        record["signal_plan_static"]["configuration"]["minimum_green"] = 2.0  # type: ignore[index]
    _reself_hash(record)
    assert not verify_binding_record(record)


@pytest.mark.parametrize("mutation", ["request_stream", "initial_phase"])
def test_coordinated_plan_digest_update_still_replays_controller_derived_fields(
    mutation: str,
) -> None:
    plan = _switching_plan()
    binding = bind_local_supply_loss_to_signal_plan(
        bundle=_bundle(),
        role=AssignmentRole.PRIMARY,
        network=_network(),
        reference_plan=plan,
        segment_to_movement=_mapping(plan),
    )
    record = binding.audit_record()
    if mutation == "request_stream":
        record["signal_plan_static"]["request_by_step"][0] = "right"  # type: ignore[index]
    else:
        record["signal_plan_static"]["initial_phase_id"] = "right"  # type: ignore[index]
    record["plan_static_sha256"] = sha256_json(record["signal_plan_static"])
    _reself_hash(record)

    assert not verify_binding_record(record)


def test_reself_hashed_source_design_mutation_is_not_a_generator_replay() -> None:
    record = _bind().audit_record()
    record["source_bundle"]["design"]["design_id"] = "substituted-design"  # type: ignore[index]
    _reself_hash(record)
    assert not verify_binding_record(record)


def test_coordinated_road_digest_update_still_recomputes_movement_support() -> None:
    network, plan = _cycle_network_and_plan()
    topology = SegmentTopology(("cycle_turn",), (), "cycle-turn-v1")
    binding = bind_local_supply_loss_to_signal_plan(
        bundle=_bundle(
            topology=topology,
            onset=1.0,
            impairment=2.0,
            recovery=0.0,
            loss=1.0,
            controls=(),
        ),
        role=AssignmentRole.PRIMARY,
        network=network,
        reference_plan=plan,
        segment_to_movement={"cycle_turn": SignalMovement("ab", "ba")},
    )
    record = binding.audit_record()
    road = record["road_network"]
    node_b = next(node for node in road["junctions"] if node["node_id"] == "b")  # type: ignore[index]
    node_b["turning_ratios"] = [[0.0, 1.0]]
    node_b["positive_movements"] = [{"incoming_link_id": "ab", "outgoing_link_id": "sink"}]
    record["network_topology_sha256"] = sha256_json(road)
    _reself_hash(record)

    assert not verify_binding_record(record)


@pytest.mark.parametrize(
    "flag",
    [
        "activity_set_switch",
        "cycle_breaking_edge_removal",
        "all_baseline_cycles_eliminated",
    ],
)
def test_reself_hashed_cycle_and_activity_flags_are_recomputed_from_road_graph(
    flag: str,
) -> None:
    network, plan = _cycle_network_and_plan()
    topology = SegmentTopology(("cycle_turn",), (), "cycle-turn-v1")
    binding = bind_local_supply_loss_to_signal_plan(
        bundle=_bundle(
            topology=topology,
            onset=1.0,
            impairment=2.0,
            recovery=0.0,
            loss=1.0,
            controls=(),
        ),
        role=AssignmentRole.PRIMARY,
        network=network,
        reference_plan=plan,
        segment_to_movement={"cycle_turn": SignalMovement("ab", "ba")},
    )
    record = binding.audit_record()
    record["perturbation"][flag] = False  # type: ignore[index]
    _reself_hash(record)
    assert not verify_binding_record(record)


def test_exact_schema_rejects_reself_hashed_nested_extension() -> None:
    record = _bind().audit_record()
    record["road_network"]["links"][0]["unregistered_geometry"] = 1.0  # type: ignore[index]
    _reself_hash(record)
    assert not verify_binding_record(record)
