"""M-Core finite-amplitude development campaign for a road traffic network.

The campaign reuses the public T1 integrated signal-control model and the
finite-amplitude diagnostic.  It is an uncalibrated software-model
falsification exercise: model steps have no asserted mapping to physical time,
and results do not establish empirical, causal, field-control, or publication
claims.  ``DAG`` and ``CYCLE`` are topology contexts, not an identified cycle
effect, because their source models differ in more than one structural field.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.events.generator import LocalSupplyLossDesign, LocalSupplyLossGenerator
from cascade_pinn.events.integrated_signal_bridge import (
    LocalSupplyLossSignalPlanBinding,
    bind_local_supply_loss_to_signal_plan,
    verify_binding_record,
)
from cascade_pinn.events.model import AssignmentRole, PairingContext, SegmentTopology
from cascade_pinn.mechanisms.amplification import (
    AmplificationResult,
    finite_amplitude_amplification,
)
from cascade_pinn.physics.integrated_signal_network import (
    IntegratedSignalNetworkResult,
    NetworkSignalPlan,
    run_integrated_signal_network,
)
from cascade_pinn.verification.t1_integrated_v8 import (
    FROZEN_V8_ANALYSIS_CONTRACT_SHA256,
    FROZEN_V8_SPEC_SHA256,
    FrozenArmDefinition,
    build_frozen_v8_arms,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V01_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_finite_amplitude_development_v0.1.json"
)
M_CORE_V01_CONFIG_SHA256 = "cd136a1cbead73a7607f0e9f907aede6991397b78abc0bb663a12223cea0e30f"
_TOPOLOGIES = ("DAG", "CYCLE")
_ALLOWED_NORM_TOKENS = ("1", "2", "positive_infinity")
_INVARIANT_KEYS = (
    "road_link_and_junction_topology_within_topology_level",
    "fundamental_diagram_and_cell_geometry",
    "initial_link_cell_density",
    "external_source_demand_and_sink_supply",
    "turning_ratios_and_partial_fifo_parameters",
    "signal_phase_conflicts_timing_and_request_stream",
    "all_non_target_incident_capacity_factors_including_branch_movement",
    "model_step_count_and_model_step_size",
    "deterministic_solver_and_absence_of_random_draws",
)


class MCoreConfigurationError(ValueError):
    """The source-bound v0.1 development configuration is invalid."""


class MCoreReportError(ValueError):
    """A v0.1 report is incomplete or internally inconsistent."""


@dataclass(frozen=True, slots=True)
class MCoreV01Configuration:
    """Validated JSON configuration and its exact source-tree byte identity."""

    path: Path
    sha256: str
    document: Mapping[str, Any]


def _canonical_sha256(value: Mapping[str, Any]) -> str:
    raw = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _mapping(value: Any, name: str) -> Mapping[str, Any]:
    if type(value) is not dict:
        raise MCoreConfigurationError(f"{name} must be an exact JSON object")
    return value


def _validate_configuration(document: Mapping[str, Any]) -> None:
    if document.get("schema_version") != "0.1.0":
        raise MCoreConfigurationError("schema_version drifted")
    if document.get("document_id") != "M-CORE-FINITE-AMPLITUDE-DEVELOPMENT-v0.1":
        raise MCoreConfigurationError("document_id drifted")
    if document.get("status") != "DEVELOPMENT_NOT_FROZEN_UNCALIBRATED":
        raise MCoreConfigurationError("status must remain uncalibrated development")

    scope = _mapping(document.get("scientific_scope"), "scientific_scope")
    if scope.get("domain") != "urban_road_traffic_network_signal_control":
        raise MCoreConfigurationError("domain is not the urban road traffic network")
    if scope.get("purpose") != "uncalibrated_software_model_falsification_only":
        raise MCoreConfigurationError("purpose exceeds software-model falsification")
    forbidden_claims = (
        "physical_time_mapping_available",
        "empirical_evidence_claimed",
        "causal_effect_claimed",
        "field_control_effectiveness_claimed",
        "publication_readiness_claimed",
    )
    if any(scope.get(key) is not False for key in forbidden_claims):
        raise MCoreConfigurationError("all scientific claim flags must remain false")

    source = _mapping(document.get("source_binding"), "source_binding")
    if source.get("t1_integrated_specification_sha256") != FROZEN_V8_SPEC_SHA256:
        raise MCoreConfigurationError("T1 integrated specification binding drifted")
    if source.get("t1_integrated_analysis_contract_sha256") != FROZEN_V8_ANALYSIS_CONTRACT_SHA256:
        raise MCoreConfigurationError("T1 integrated analysis binding drifted")
    if source.get("source_case_id") != ("CF3_CYCLE_FEEDBACK_REVERSES_DAG_POLICY_CONCLUSION"):
        raise MCoreConfigurationError("source case drifted")
    if source.get("source_scenario_id") != "primary_beta_080_h40":
        raise MCoreConfigurationError("source scenario drifted")
    if source.get("reference_policy_id") != "candidate_branch_open":
        raise MCoreConfigurationError("reference must retain the branch road movement")

    design = _mapping(document.get("road_traffic_network_design"), "network design")
    if tuple(design.get("topology_order", ())) != _TOPOLOGIES:
        raise MCoreConfigurationError("topology order must be DAG then CYCLE")
    if design.get("topology_contrast_identifies_cycle_effect") is not False:
        raise MCoreConfigurationError("topology contexts cannot identify a cycle effect")
    if design.get("computer_network_interpretation_allowed") is not False:
        raise MCoreConfigurationError("computer-network interpretation must be forbidden")

    perturbation = _mapping(document.get("input_perturbation"), "input perturbation")
    if (
        perturbation.get("target_incoming_link_id") != "trunk"
        or perturbation.get("target_outgoing_link_id") != "primary_sink"
        or perturbation.get("reference_capacity_factor") != 1.0
        or perturbation.get("input_scale") != 1.0
    ):
        raise MCoreConfigurationError("primary-sink loss definition drifted")
    ladder = perturbation.get("epsilon_ladder")
    if type(ladder) is not list or ladder != [0.0, 0.125, 0.25, 0.5, 1.0]:
        raise MCoreConfigurationError("epsilon ladder drifted")
    segments = _mapping(perturbation.get("model_step_segments"), "segments")
    if (
        segments.get("warm_up") != [0, 10]
        or segments.get("impairment") != [10, 30]
        or segments.get("recovery") != [30, 40]
        or segments.get("post_recovery") != [40, 50]
    ):
        raise MCoreConfigurationError("warm-up/impairment/recovery segments drifted")
    if perturbation.get("denominator_is_mechanically_computed_from_paired_schedules") is not True:
        raise MCoreConfigurationError("input denominator must be schedule-derived")
    if perturbation.get("recovery_profile") != (
        "left_endpoint_linear_half_open_step_30_one_minus_epsilon_step_39_"
        "one_minus_epsilon_over_10_step_40_one"
    ):
        raise MCoreConfigurationError("linear recovery profile drifted")
    if perturbation.get("source_plan_extension") != (
        "repeat_frozen_step_39_request_and_reference_incident_row_for_steps_40_through_49"
    ):
        raise MCoreConfigurationError("source-plan extension rule drifted")
    if perturbation.get("branch_cycle_breaking_control_status") != (
        "NOT_INCLUDED_NOT_EVALUATED_IN_V0.1"
    ):
        raise MCoreConfigurationError("cycle-breaking control status drifted")

    if tuple(document.get("paired_invariants", ())) != _INVARIANT_KEYS:
        raise MCoreConfigurationError("paired invariant registry drifted")
    measurement = _mapping(document.get("trajectory_measurement"), "measurement")
    if measurement.get("norm_orders") != [1.0, 2.0, "positive_infinity"]:
        raise MCoreConfigurationError("norm sensitivity must cover p=1,2,infinity")
    if measurement.get("seconds_per_model_time_unit") is not None:
        raise MCoreConfigurationError("physical time mapping must remain null")

    active_sets = document.get("active_sets")
    if type(active_sets) is not list or [row.get("active_set_id") for row in active_sets] != [
        "upstream_source_trunk_cells",
        "m_core_trunk_branch_cells",
        "all_road_cells",
    ]:
        raise MCoreConfigurationError("active-set order drifted")
    if active_sets[0].get("analysis_role") != ("PRIMARY_EXCLUDES_DIRECTLY_PERTURBED_OUTGOING_LINK"):
        raise MCoreConfigurationError("primary active set must exclude primary_sink")

    sensitivity = _mapping(document.get("sensitivity_design"), "sensitivity")
    if sensitivity.get("observation_grid_strides") != [1, 2]:
        raise MCoreConfigurationError("observation-grid strides drifted")
    if sensitivity.get("observation_grid_is_solver_grid") is not False:
        raise MCoreConfigurationError("observation subsampling is not a solver grid")
    if sensitivity.get("solver_grid_convergence_evaluated") is not False:
        raise MCoreConfigurationError("solver-grid convergence must remain unevaluated")
    windows = sensitivity.get("time_windows")
    if type(windows) is not list or len(windows) != 4:
        raise MCoreConfigurationError("time-window matrix drifted")

    degeneracy = _mapping(document.get("degeneracy_rule"), "degeneracy")
    if degeneracy.get("denominator_floor") != 1e-12:
        raise MCoreConfigurationError("denominator floor drifted")
    retention = _mapping(document.get("retention"), "retention")
    if retention.get("selective_reporting_allowed") is not False or any(
        value is not True
        for key, value in retention.items()
        if key != "selective_reporting_allowed"
    ):
        raise MCoreConfigurationError("all declared retention obligations must be true")
    feedback = _mapping(document.get("feedback_viability"), "feedback_viability")
    if feedback != {
        "status": "NOT_IMPLEMENTED_NOT_EVALUATED",
        "feedback_viability_claimed": False,
    }:
        raise MCoreConfigurationError("feedback viability must remain unevaluated")


def load_m_core_v01_configuration(
    path: str | Path = M_CORE_V01_CONFIG_PATH,
) -> MCoreV01Configuration:
    """Load the exact v0.1 development configuration and fail closed on drift."""

    resolved = Path(path).resolve()
    raw = resolved.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != M_CORE_V01_CONFIG_SHA256:
        raise MCoreConfigurationError("v0.1 configuration byte identity drifted")
    try:
        document = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MCoreConfigurationError("v0.1 configuration is not valid JSON") from exc
    document = _mapping(document, "configuration root")
    _validate_configuration(document)
    return MCoreV01Configuration(resolved, digest, document)


def _source_arms(
    config: MCoreV01Configuration,
) -> dict[str, FrozenArmDefinition]:
    source = config.document["source_binding"]
    selected: dict[str, FrozenArmDefinition] = {}
    for arm in build_frozen_v8_arms():
        coordinates = arm.coordinates
        topology = coordinates.get("topology_id")
        if (
            arm.case_id == source["source_case_id"]
            and coordinates.get("scenario_id") == source["source_scenario_id"]
            and coordinates.get("policy_id") == source["reference_policy_id"]
            and topology in _TOPOLOGIES
        ):
            selected[str(topology)] = arm
    if tuple(selected) != _TOPOLOGIES:
        raise MCoreConfigurationError("could not bind both ordered T1 source topology contexts")
    return selected


def _target_movement_index(plan: NetworkSignalPlan, config: MCoreV01Configuration) -> int:
    perturbation = config.document["input_perturbation"]
    matches = [
        index
        for index, movement in enumerate(plan.configuration.movements)
        if movement.incoming_link_id == perturbation["target_incoming_link_id"]
        and movement.outgoing_link_id == perturbation["target_outgoing_link_id"]
    ]
    if len(matches) != 1:
        raise MCoreConfigurationError("target road movement is not unique in the source plan")
    return matches[0]


def _extended_reference_plan(
    reference: NetworkSignalPlan,
    config: MCoreV01Configuration,
) -> NetworkSignalPlan:
    segments = config.document["input_perturbation"]["model_step_segments"]
    final_step = int(segments["post_recovery"][1])
    if reference.steps != 40 or final_step != 50:
        raise MCoreConfigurationError("frozen 40-step source cannot use the declared extension")
    if reference.request_by_step[-1] is not None:
        raise MCoreConfigurationError("source extension requires deterministic null request")
    last_row = reference.incident_factor_by_step[-1]
    if any(float(last_row[movement]) != 1.0 for movement in reference.configuration.movements):
        raise MCoreConfigurationError("source extension requires identity incident factors")
    extension = final_step - reference.steps
    return NetworkSignalPlan(
        node_id=reference.node_id,
        configuration=reference.configuration,
        initial_phase_id=reference.initial_phase_id,
        request_by_step=reference.request_by_step + (reference.request_by_step[-1],) * extension,
        incident_factor_by_step=reference.incident_factor_by_step + (last_row,) * extension,
    )


def _event_binding(
    arm: FrozenArmDefinition,
    epsilon: float,
    config: MCoreV01Configuration,
) -> LocalSupplyLossSignalPlanBinding:
    reference = _extended_reference_plan(arm.plans[0], config)
    target = reference.configuration.movements[_target_movement_index(reference, config)]
    dt = float(arm.network.dt)
    positive_loss = epsilon if epsilon > 0.0 else 0.125
    design = LocalSupplyLossDesign(
        onset_range=(10 * dt, 10 * dt),
        impairment_duration_range=(20 * dt, 20 * dt),
        recovery_duration_range=(10 * dt, 10 * dt),
        capacity_loss_fractions=(positive_loss,),
        corridor_min_segments=1,
        corridor_max_segments=1,
        eligible_segments=("target_road_movement",),
        design_id=f"m_core_v01_epsilon_{format(epsilon, '.17g')}",
    )
    bundle = LocalSupplyLossGenerator(
        SegmentTopology(("target_road_movement",), (), topology_id=arm.arm_id),
        design,
    ).generate(
        seed=0,
        draw_index=0,
        pairing_context=PairingContext(
            demand_scenario_id=str(arm.coordinates["scenario_id"]),
            initial_state_id=arm.arm_id,
            control_context_id=str(arm.coordinates["policy_id"]),
            behavior_version="m_core_finite_amplitude_v0.1",
            simulation_seed=0,
        ),
        negative_controls=(AssignmentRole.NO_EVENT,),
    )
    return bind_local_supply_loss_to_signal_plan(
        bundle=bundle,
        role=AssignmentRole.PRIMARY if epsilon > 0.0 else AssignmentRole.NO_EVENT,
        network=arm.network,
        reference_plan=reference,
        segment_to_movement={"target_road_movement": target},
    )


def _paired_invariant_results(
    arm: FrozenArmDefinition,
    reference: NetworkSignalPlan,
    event: NetworkSignalPlan,
    epsilon: float,
    config: MCoreV01Configuration,
) -> dict[str, bool]:
    target_index = _target_movement_index(reference, config)
    target = reference.configuration.movements[target_index]
    non_target_equal = True
    target_profile_correct = (
        len(reference.incident_factor_by_step) == 50
        and _mechanical_epsilon(reference, event, config) == epsilon
    )
    for left, right in zip(
        reference.incident_factor_by_step, event.incident_factor_by_step, strict=True
    ):
        for movement in reference.configuration.movements:
            if movement == target:
                target_profile_correct &= left[movement] == 1.0
            else:
                non_target_equal &= left[movement] == right[movement]
    initial_valid = set(arm.initial_densities) == {
        link.link_id for link in arm.network.links
    } and all(
        np.asarray(arm.initial_densities[link.link_id]).shape == (link.n_cells,)
        and np.all(np.isfinite(arm.initial_densities[link.link_id]))
        for link in arm.network.links
    )
    signature = tuple(inspect.signature(run_integrated_signal_network).parameters)
    reference_is_all_one = all(
        float(row[movement]) == 1.0
        for row in reference.incident_factor_by_step
        for movement in reference.configuration.movements
    )
    shared_construction_inputs = reference.configuration is event.configuration and set(
        arm.initial_densities
    ) == {link.link_id for link in arm.network.links}
    return {
        _INVARIANT_KEYS[0]: shared_construction_inputs,
        _INVARIANT_KEYS[1]: all(
            link.n_cells >= 2 and link.dx > 0.0 and link.fd.jam_density > 0.0
            for link in arm.network.links
        ),
        _INVARIANT_KEYS[2]: initial_valid,
        _INVARIANT_KEYS[3]: shared_construction_inputs
        and bool(arm.network.source_demands and arm.network.sink_supplies),
        _INVARIANT_KEYS[4]: shared_construction_inputs and bool(arm.network.junctions),
        _INVARIANT_KEYS[5]: (
            reference.configuration is event.configuration
            and reference.initial_phase_id == event.initial_phase_id
            and reference.request_by_step == event.request_by_step
        ),
        _INVARIANT_KEYS[6]: (reference_is_all_one and non_target_equal and target_profile_correct),
        _INVARIANT_KEYS[7]: (
            reference.steps == event.steps == 50 and arm.network.dt == reference.configuration.dt
        ),
        _INVARIANT_KEYS[8]: signature == ("base_network", "initial_densities", "plans"),
    }


def _mechanical_epsilon(
    reference: NetworkSignalPlan,
    event: NetworkSignalPlan,
    config: MCoreV01Configuration,
) -> float:
    index = _target_movement_index(reference, config)
    movement = reference.configuration.movements[index]
    differences = [
        abs(float(left[movement]) - float(right[movement]))
        for left, right in zip(
            reference.incident_factor_by_step,
            event.incident_factor_by_step,
            strict=True,
        )
    ]
    scale = float(config.document["input_perturbation"]["input_scale"])
    return max(differences) / scale


def _schedule_audit(
    reference: NetworkSignalPlan,
    event: NetworkSignalPlan,
    config: MCoreV01Configuration,
) -> dict[str, Any]:
    target_index = _target_movement_index(reference, config)
    target = reference.configuration.movements[target_index]
    branch_matches = [
        movement
        for movement in reference.configuration.movements
        if movement.outgoing_link_id == "branch"
    ]
    if len(branch_matches) != 1:
        raise MCoreConfigurationError("branch road movement is not unique")
    branch = branch_matches[0]
    reference_target = [float(row[target]) for row in reference.incident_factor_by_step]
    event_target = [float(row[target]) for row in event.incident_factor_by_step]
    event_branch = [float(row[branch]) for row in event.incident_factor_by_step]
    return {
        "target_movement": {
            "incoming_link_id": target.incoming_link_id,
            "outgoing_link_id": target.outgoing_link_id,
        },
        "reference_target_factor_minimum": min(reference_target),
        "reference_target_factor_maximum": max(reference_target),
        "event_target_factor_minimum": min(event_target),
        "event_target_factor_maximum": max(event_target),
        "event_branch_factor_minimum": min(event_branch),
        "event_branch_factor_maximum": max(event_branch),
        "feedback_branch_not_directly_disabled_by_primary_loss": min(event_branch) > 0.0,
    }


def _safe_error(exc: Exception, stage: str) -> dict[str, str]:
    try:
        message = str(exc)
    except Exception:
        message = "exception message unavailable"
    return {
        "stage": stage,
        "exception_type": type(exc).__name__,
        "message": message[:1000],
    }


def _run_one(
    topology: str,
    epsilon: float,
    arm: FrozenArmDefinition,
    config: MCoreV01Configuration,
) -> tuple[dict[str, Any], IntegratedSignalNetworkResult | None]:
    record: dict[str, Any] = {
        "topology_context": topology,
        "declared_epsilon": epsilon,
        "source_arm_id": arm.arm_id,
        "source_arm_definition_sha256": arm.definition_sha256,
        "retained": True,
        "scientific_scope": "uncalibrated_software_model_falsification_only",
    }
    stage = "plan_construction"
    try:
        binding = _event_binding(arm, epsilon, config)
        reference = binding.reference_plan
        event = binding.event_plan
        invariants = _paired_invariant_results(arm, reference, event, epsilon, config)
        computed = _mechanical_epsilon(reference, event, config)
        record["mechanically_computed_normalized_epsilon"] = computed
        record["schedule_audit"] = _schedule_audit(reference, event, config)
        record["epsilon_matches_paired_schedule"] = computed == epsilon
        record["paired_invariant_results"] = invariants
        record["paired_invariants_all_pass"] = all(invariants.values())
        record["paired_invariant_evidence_mode"] = {
            key: (
                "CONSTRUCTION_OWNED_SHARED_NETWORK_OR_INITIAL_INPUT"
                if key
                in {
                    _INVARIANT_KEYS[0],
                    _INVARIANT_KEYS[1],
                    _INVARIANT_KEYS[2],
                    _INVARIANT_KEYS[3],
                    _INVARIANT_KEYS[4],
                }
                else "DIRECT_EXACT_PLAN_COMPARISON"
            )
            for key in _INVARIANT_KEYS
        }
        if (
            not record["epsilon_matches_paired_schedule"]
            or not record["paired_invariants_all_pass"]
        ):
            raise MCoreReportError("paired schedule or invariant check failed")
        stage = "integrated_execution"
        result = run_integrated_signal_network(
            arm.network,
            arm.initial_densities,
            (event,),
        )
        record["execution_status"] = "PASS"
        record["network_binding_verified"] = result.network_binding_verified
        record["time_basis"] = "model_time_units"
        record["seconds_per_model_time_unit"] = None
        record["error"] = None
        stage = "boundary_metrics"
        record["boundary_metrics"] = _cumulative_boundary_metrics(result)
        stage = "retained_evidence"
        record["retained_simulation_evidence"] = _retained_simulation_evidence(
            arm, result, binding, config
        )
        return record, result
    except Exception as exc:
        record.setdefault("mechanically_computed_normalized_epsilon", None)
        record.setdefault("schedule_audit", None)
        record.setdefault("epsilon_matches_paired_schedule", False)
        record.setdefault("paired_invariant_results", {})
        record.setdefault("paired_invariants_all_pass", False)
        record.setdefault("paired_invariant_evidence_mode", {})
        record["execution_status"] = "ERROR"
        record["network_binding_verified"] = False
        record["time_basis"] = "model_time_units"
        record["seconds_per_model_time_unit"] = None
        record["boundary_metrics"] = None
        record["retained_simulation_evidence"] = None
        record["error"] = _safe_error(exc, stage)
        return record, None


def _trajectory_and_scale(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
    configured_link_order: list[str],
) -> tuple[NDArray[np.float64], NDArray[np.float64], tuple[str, ...]]:
    if tuple(configured_link_order) != tuple(link.link_id for link in arm.network.links):
        raise MCoreReportError("configured road-link order differs from the source arm")
    histories: list[NDArray[np.float64]] = []
    scales: list[float] = []
    cell_link_ids: list[str] = []
    link_by_id = {link.link_id: link for link in arm.network.links}
    for link_id in configured_link_order:
        link = link_by_id[link_id]
        history = np.asarray(result.network_result.link_densities[link_id], dtype=np.float64)
        histories.append(history)
        scales.extend([float(link.fd.jam_density)] * link.n_cells)
        cell_link_ids.extend([link_id] * link.n_cells)
    return np.concatenate(histories, axis=1), np.asarray(scales), tuple(cell_link_ids)


def _active_mask(cell_link_ids: tuple[str, ...], link_ids: list[str]) -> NDArray[np.bool_]:
    allowed = set(link_ids)
    mask = np.asarray([link_id in allowed for link_id in cell_link_ids], dtype=np.bool_)
    if not np.any(mask):
        raise MCoreReportError("configured active set contains no road cells")
    return mask


def _observation_indices(size: int, stride: int) -> NDArray[np.int64]:
    indices = list(range(0, size, stride))
    if indices[-1] != size - 1:
        indices.append(size - 1)
    return np.asarray(indices, dtype=np.int64)


def _explicit_window_trapezoidal_weights(
    times: NDArray[np.float64], start: float, end: float
) -> NDArray[np.float64]:
    selected = np.flatnonzero((times >= start) & (times <= end))
    if selected.size == 0:
        raise MCoreReportError("time window contains no observation-grid sample")
    weights = np.zeros(times.size, dtype=np.float64)
    if selected.size == 1:
        weights[selected[0]] = 1.0
        return weights
    coordinates = times[selected]
    gaps = np.diff(coordinates)
    selected_weights = np.empty(selected.size, dtype=np.float64)
    selected_weights[0] = 0.5 * gaps[0]
    selected_weights[-1] = 0.5 * gaps[-1]
    if selected.size > 2:
        selected_weights[1:-1] = 0.5 * (gaps[:-1] + gaps[1:])
    weights[selected] = selected_weights
    return weights


def _window_steps(row: Mapping[str, Any], final_step: int) -> tuple[int, int]:
    if "start_model_step" in row:
        start = int(row["start_model_step"])
        end = int(row["end_model_step"])
    else:
        start = int(float(row["start_fraction"]) * final_step)
        end = int(float(row["end_fraction"]) * final_step)
    if start < 0 or end < start or end > final_step:
        raise MCoreConfigurationError("time-window model steps are invalid")
    return start, end


def _norm_token(value: Any) -> tuple[str, float]:
    if value == "positive_infinity":
        return "positive_infinity", math.inf
    number = float(value)
    token = format(number, ".17g")
    if token not in {"1", "2"}:
        raise MCoreConfigurationError("unsupported norm order")
    return token, number


def _amplification_fields(result: AmplificationResult) -> dict[str, Any]:
    return {
        "value": result.value,
        "numerator": result.numerator,
        "normalized_epsilon": result.normalized_epsilon,
        "effective_denominator": result.effective_denominator,
        "denominator_floor": result.denominator_floor,
        "denominator_was_floored": result.denominator_was_floored,
        "degenerate": result.degenerate,
        "selected_time_indices": list(result.selected_time_indices),
        "n_active_space": result.n_active_space,
        "spatial_weight_sum": result.spatial_weight_sum,
        "time_weight_sum": result.time_weight_sum,
        "interpretation": result.interpretation,
    }


def _cumulative_boundary_metrics(result: IntegratedSignalNetworkResult) -> dict[str, float]:
    network = result.network_result
    if network.source_link_ids != frozenset({"source"}):
        raise MCoreReportError("signed boundary metric requires the common source road link")
    configured = math.fsum(
        network.dt * float(value) for value in network.source_demand_history["source"]
    )
    admitted = math.fsum(network.dt * float(value) for value in network.source_inflows["source"])
    return {
        "configured_source_demand_cumulative_model_mass_units": configured,
        "admitted_source_flow_cumulative_model_mass_units": admitted,
        "configured_vs_admitted_shortfall_model_mass_units": configured - admitted,
    }


def _retained_simulation_evidence(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
    binding: LocalSupplyLossSignalPlanBinding,
    config: MCoreV01Configuration,
) -> dict[str, Any]:
    plan = binding.event_plan
    network = result.network_result
    target_index = _target_movement_index(plan, config)
    target = plan.configuration.movements[target_index]
    link_order = [link.link_id for link in arm.network.links]
    density_histories = {
        link_id: np.asarray(network.link_densities[link_id], dtype=np.float64).tolist()
        for link_id in link_order
    }
    step_residuals = [float(row.balance_residual) for row in network.ledger.steps]
    cumulative_residuals = [float(row.cumulative_balance_residual) for row in network.ledger.steps]
    nonfinite = 0
    below_zero = 0
    above_jam = 0
    for link in arm.network.links:
        values = np.asarray(network.link_densities[link.link_id], dtype=np.float64)
        nonfinite += int(np.count_nonzero(~np.isfinite(values)))
        below_zero += int(np.count_nonzero(values < 0.0))
        above_jam += int(np.count_nonzero(values > link.fd.jam_density))
    source_demand = np.asarray(network.source_demand_history["source"], dtype=np.float64)
    source_admitted = np.asarray(network.source_inflows["source"], dtype=np.float64)
    evidence: dict[str, Any] = {
        "source_arm_definition_sha256": arm.definition_sha256,
        "event_bridge_audit_record": binding.audit_record(),
        "request_schedule": list(plan.request_by_step),
        "movement_order": [
            {
                "incoming_link_id": movement.incoming_link_id,
                "outgoing_link_id": movement.outgoing_link_id,
            }
            for movement in plan.configuration.movements
        ],
        "reference_incident_factor_schedule": [
            [float(row[movement]) for movement in plan.configuration.movements]
            for row in binding.reference_plan.incident_factor_by_step
        ],
        "event_incident_factor_schedule": [
            [float(row[movement]) for movement in plan.configuration.movements]
            for row in plan.incident_factor_by_step
        ],
        "source_plan_extension": {
            "frozen_source_steps": arm.plans[0].steps,
            "extended_steps": plan.steps,
            "repeated_reference_step_index": 39,
            "extension_step_interval": [40, 50],
            "repeated_request": plan.request_by_step[39],
            "repeat_count": 10,
        },
        "model_time_coordinates": np.asarray(network.times, dtype=np.float64).tolist(),
        "road_link_order": link_order,
        "road_link_cell_counts": {link.link_id: link.n_cells for link in arm.network.links},
        "link_density_histories": density_histories,
        "source_configured_demand_rate_history": source_demand.tolist(),
        "source_admitted_rate_history": source_admitted.tolist(),
        "target_incident_capacity_factor_schedule": [
            float(row[target]) for row in plan.incident_factor_by_step
        ],
        "mass_balance": {
            "step_balance_residuals": step_residuals,
            "cumulative_balance_residuals": cumulative_residuals,
            "maximum_absolute_step_residual": max(abs(value) for value in step_residuals),
            "maximum_absolute_cumulative_residual": max(
                abs(value) for value in cumulative_residuals
            ),
            "configured_tolerance": float(arm.network.mass_balance_tolerance),
        },
        "hard_constraint_violation_counts": {
            "nonfinite_density": nonfinite,
            "density_below_zero": below_zero,
            "density_above_jam": above_jam,
            "source_admitted_above_configured_demand": int(
                np.count_nonzero(source_admitted > source_demand)
            ),
        },
        "integrated_result_validation_passed": result.network_binding_verified is True,
    }
    evidence["evidence_content_sha256"] = _canonical_sha256(evidence)
    return evidence


def _signed_direction(value: float, tolerance: float) -> str:
    if abs(value) <= tolerance:
        return "NULL_WITHIN_TOLERANCE"
    return "POSITIVE_BURDEN_PROXY" if value > 0.0 else "NEGATIVE_BURDEN_PROXY"


def classify_topology_signed_boundary_pattern(
    dag_value: float | None,
    cycle_value: float | None,
    *,
    tolerance: float = 1e-12,
) -> str:
    """Classify and retain a descriptive DAG/CYCLE signed-proxy pattern."""

    if dag_value is None or cycle_value is None:
        return "ERROR_OR_NOT_ASSESSED"
    if not math.isfinite(dag_value) or not math.isfinite(cycle_value):
        raise ValueError("signed boundary values must be finite or null")
    if not math.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("tolerance must be finite and non-negative")
    dag_sign = 0 if abs(dag_value) <= tolerance else (1 if dag_value > 0.0 else -1)
    cycle_sign = 0 if abs(cycle_value) <= tolerance else (1 if cycle_value > 0.0 else -1)
    if dag_sign == 0 or cycle_sign == 0:
        return "NULL_PRESENT"
    if dag_sign == cycle_sign == 1:
        return "NONREVERSAL_BOTH_POSITIVE_BURDEN_PROXY"
    if dag_sign == cycle_sign == -1:
        return "NONREVERSAL_BOTH_NEGATIVE_BURDEN_PROXY"
    if dag_sign == 1:
        return "DAG_POSITIVE_CYCLE_NEGATIVE_REVERSAL"
    return "DAG_NEGATIVE_CYCLE_POSITIVE_REVERSAL"


def _measurement_record(
    *,
    topology: str,
    epsilon: float,
    active_set: Mapping[str, Any],
    norm_token: str,
    norm_order: float,
    stride: int,
    window: Mapping[str, Any],
    arm: FrozenArmDefinition,
    reference: IntegratedSignalNetworkResult | None,
    event: IntegratedSignalNetworkResult | None,
    mechanical_epsilon: float | None,
    config: MCoreV01Configuration,
) -> dict[str, Any]:
    identity = {
        "topology_context": topology,
        "declared_epsilon": epsilon,
        "active_set_id": active_set["active_set_id"],
        "active_set_analysis_role": active_set["analysis_role"],
        "norm_order": norm_token,
        "observation_grid_stride": stride,
        "time_window_id": window["time_window_id"],
        "time_window_analysis_role": window["analysis_role"],
        "retained": True,
    }
    if reference is None or event is None or mechanical_epsilon is None:
        return {
            **identity,
            "measurement_status": "ERROR",
            "amplification": None,
            "error": {
                "stage": "upstream_simulation",
                "exception_type": "UpstreamSimulationError",
                "message": "reference or event road-traffic simulation was unavailable",
            },
        }
    try:
        link_order = config.document["trajectory_measurement"]["link_order"]
        baseline, output_scale, cell_ids = _trajectory_and_scale(arm, reference, link_order)
        perturbed, event_scale, event_cell_ids = _trajectory_and_scale(arm, event, link_order)
        if not np.array_equal(output_scale, event_scale) or cell_ids != event_cell_ids:
            raise MCoreReportError("paired trajectory coordinate system drifted")
        indices = _observation_indices(baseline.shape[0], stride)
        times = np.asarray(reference.network_result.times, dtype=np.float64)[indices]
        if not np.array_equal(times, np.asarray(event.network_result.times)[indices]):
            raise MCoreReportError("paired model-time coordinates drifted")
        final_step = baseline.shape[0] - 1
        start_step, end_step = _window_steps(window, final_step)
        model_dt = float(reference.network_result.dt)
        window_start = start_step * model_dt
        window_end = end_step * model_dt
        trapezoidal_weights = _explicit_window_trapezoidal_weights(times, window_start, window_end)
        result = finite_amplitude_amplification(
            baseline[indices],
            perturbed[indices],
            times=times,
            time_window=(window_start, window_end),
            spatial_weights=np.ones(baseline.shape[1], dtype=np.float64),
            time_weights=trapezoidal_weights,
            active_mask=_active_mask(cell_ids, active_set["link_ids"]),
            norm_order=norm_order,
            epsilon=mechanical_epsilon,
            input_scale=float(config.document["input_perturbation"]["input_scale"]),
            output_scale=output_scale,
            denominator_floor=float(config.document["degeneracy_rule"]["denominator_floor"]),
        )
        return {
            **identity,
            "measurement_status": "PASS",
            "amplification": _amplification_fields(result),
            "time_weighting_verified": "explicit_trapezoidal_on_selected_model_time_grid",
            "error": None,
        }
    except Exception as exc:
        return {
            **identity,
            "measurement_status": "ERROR",
            "amplification": None,
            "time_weighting_verified": None,
            "error": _safe_error(exc, "trajectory_projection_or_amplification"),
        }


def _summaries(measurements: list[dict[str, Any]]) -> dict[str, Any]:
    successful = [row for row in measurements if row["measurement_status"] == "PASS"]
    nondegenerate = [row for row in successful if not row["amplification"]["degenerate"]]
    primary = [
        row
        for row in nondegenerate
        if row["active_set_id"] == "upstream_source_trunk_cells"
        and row["norm_order"] == "2"
        and row["observation_grid_stride"] == 1
        and row["time_window_id"] == "post_onset_to_horizon"
    ]
    primary_values = [float(row["amplification"]["value"]) for row in primary]
    return {
        "summary_role": "audit_counts_plus_single_predeclared_primary_definition",
        "heterogeneous_measurement_definitions_are_not_pooled": True,
        "complete_cube_is_the_measurements_collection": True,
        "scheduled_measurement_count": len(measurements),
        "successful_measurement_count": len(successful),
        "error_measurement_count": len(measurements) - len(successful),
        "degenerate_measurement_count": len(successful) - len(nondegenerate),
        "nondegenerate_measurement_count": len(nondegenerate),
        "primary_definition": {
            "active_set_id": "upstream_source_trunk_cells",
            "norm_order": "2",
            "observation_grid_stride": 1,
            "time_window_id": "post_onset_to_horizon",
        },
        "primary_nondegenerate_count": len(primary_values),
        "primary_nondegenerate_minimum": min(primary_values) if primary_values else None,
        "primary_nondegenerate_median": (
            float(np.median(primary_values)) if primary_values else None
        ),
        "primary_nondegenerate_maximum": max(primary_values) if primary_values else None,
        "degenerate_and_error_records_excluded_from_numerical_summary_only": True,
    }


def _report_without_seal(report: Mapping[str, Any]) -> dict[str, Any]:
    payload = dict(report)
    payload.pop("report_content_sha256", None)
    return payload


def _report_float(value: Any, *, name: str, nonnegative: bool = False) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise MCoreReportError(f"{name} must be an exact finite float")
    if nonnegative and value < 0.0:
        raise MCoreReportError(f"{name} must be non-negative")
    return value


def _exact_json_tree_equal(observed: Any, expected: Any) -> bool:
    """Compare JSON trees without Python's bool/int/float equality aliases."""

    if type(observed) is not type(expected):
        return False
    if type(expected) is dict:
        return set(observed) == set(expected) and all(
            _exact_json_tree_equal(observed[key], value) for key, value in expected.items()
        )
    if type(expected) is list:
        return len(observed) == len(expected) and all(
            _exact_json_tree_equal(left, right)
            for left, right in zip(observed, expected, strict=True)
        )
    return observed == expected


def _report_float_list(
    value: Any,
    *,
    name: str,
    length: int,
    nonnegative: bool = False,
) -> list[float]:
    if type(value) is not list or len(value) != length:
        raise MCoreReportError(f"{name} has the wrong list shape")
    return [
        _report_float(item, name=f"{name}[{index}]", nonnegative=nonnegative)
        for index, item in enumerate(value)
    ]


def _validate_successful_evidence_structure(
    evidence: Any,
    *,
    arm: FrozenArmDefinition,
    binding: LocalSupplyLossSignalPlanBinding,
    config: MCoreV01Configuration,
) -> tuple[list[float], list[float], list[float]]:
    """Validate retained result evidence without re-running the traffic solver."""

    evidence_keys = {
        "source_arm_definition_sha256",
        "event_bridge_audit_record",
        "request_schedule",
        "movement_order",
        "reference_incident_factor_schedule",
        "event_incident_factor_schedule",
        "source_plan_extension",
        "model_time_coordinates",
        "road_link_order",
        "road_link_cell_counts",
        "link_density_histories",
        "source_configured_demand_rate_history",
        "source_admitted_rate_history",
        "target_incident_capacity_factor_schedule",
        "mass_balance",
        "hard_constraint_violation_counts",
        "integrated_result_validation_passed",
        "evidence_content_sha256",
    }
    if type(evidence) is not dict or set(evidence) != evidence_keys:
        raise MCoreReportError("retained simulation evidence schema drifted")
    seal_body = dict(evidence)
    observed_seal = seal_body.pop("evidence_content_sha256")
    if type(observed_seal) is not str or observed_seal != _canonical_sha256(seal_body):
        raise MCoreReportError("retained simulation evidence SHA-256 mismatch")
    audit = evidence["event_bridge_audit_record"]
    if (
        evidence["source_arm_definition_sha256"] != arm.definition_sha256
        or type(audit) is not dict
        or not verify_binding_record(audit)
        or not _exact_json_tree_equal(audit, binding.audit_record())
    ):
        raise MCoreReportError("retained event-to-signal bridge evidence drifted")

    plan = binding.event_plan
    reference = binding.reference_plan
    movement_order = [
        {
            "incoming_link_id": movement.incoming_link_id,
            "outgoing_link_id": movement.outgoing_link_id,
        }
        for movement in plan.configuration.movements
    ]
    reference_factors = [
        [float(row[movement]) for movement in plan.configuration.movements]
        for row in reference.incident_factor_by_step
    ]
    event_factors = [
        [float(row[movement]) for movement in plan.configuration.movements]
        for row in plan.incident_factor_by_step
    ]
    target = plan.configuration.movements[_target_movement_index(plan, config)]
    if (
        not _exact_json_tree_equal(evidence["request_schedule"], list(plan.request_by_step))
        or not _exact_json_tree_equal(evidence["movement_order"], movement_order)
        or not _exact_json_tree_equal(
            evidence["reference_incident_factor_schedule"], reference_factors
        )
        or not _exact_json_tree_equal(evidence["event_incident_factor_schedule"], event_factors)
        or not _exact_json_tree_equal(
            evidence["target_incident_capacity_factor_schedule"],
            [float(row[target]) for row in plan.incident_factor_by_step],
        )
    ):
        raise MCoreReportError("retained signal schedule evidence drifted")

    expected_extension = {
        "frozen_source_steps": arm.plans[0].steps,
        "extended_steps": plan.steps,
        "repeated_reference_step_index": 39,
        "extension_step_interval": [40, 50],
        "repeated_request": plan.request_by_step[39],
        "repeat_count": 10,
    }
    if not _exact_json_tree_equal(evidence["source_plan_extension"], expected_extension):
        raise MCoreReportError("retained source-plan extension evidence drifted")

    expected_times = (
        0.0 + float(arm.network.dt) * np.arange(plan.steps + 1, dtype=np.float64)
    ).tolist()
    times = _report_float_list(
        evidence["model_time_coordinates"],
        name="retained evidence model_time_coordinates",
        length=plan.steps + 1,
    )
    if times != expected_times:
        raise MCoreReportError("retained model-time coordinates drifted")
    link_order = [link.link_id for link in arm.network.links]
    cell_counts = {link.link_id: link.n_cells for link in arm.network.links}
    if not _exact_json_tree_equal(
        evidence["road_link_order"], link_order
    ) or not _exact_json_tree_equal(evidence["road_link_cell_counts"], cell_counts):
        raise MCoreReportError("retained road-link coordinate system drifted")

    histories = evidence["link_density_histories"]
    if type(histories) is not dict or set(histories) != set(link_order):
        raise MCoreReportError("retained density-history road-link schema drifted")
    violation_counts = {
        "nonfinite_density": 0,
        "density_below_zero": 0,
        "density_above_jam": 0,
        "source_admitted_above_configured_demand": 0,
    }
    network_mass_by_time = [0.0] * (plan.steps + 1)
    for link in arm.network.links:
        history = histories[link.link_id]
        if type(history) is not list or len(history) != plan.steps + 1:
            raise MCoreReportError("retained density-history time shape drifted")
        parsed_rows: list[list[float]] = []
        for time_index, values in enumerate(history):
            parsed_rows.append(
                _report_float_list(
                    values,
                    name=f"retained density {link.link_id}[{time_index}]",
                    length=link.n_cells,
                )
            )
        if (
            parsed_rows[0]
            != np.asarray(arm.initial_densities[link.link_id], dtype=np.float64).tolist()
        ):
            raise MCoreReportError("retained initial road density drifted")
        for time_index, values in enumerate(parsed_rows):
            network_mass_by_time[time_index] = math.fsum(
                (
                    network_mass_by_time[time_index],
                    math.fsum(float(link.dx) * value for value in values),
                )
            )
        violation_counts["density_below_zero"] += sum(
            value < 0.0 for values in parsed_rows for value in values
        )
        violation_counts["density_above_jam"] += sum(
            value > float(link.fd.jam_density) for values in parsed_rows for value in values
        )

    configured = _report_float_list(
        evidence["source_configured_demand_rate_history"],
        name="retained source configured demand",
        length=plan.steps,
        nonnegative=True,
    )
    admitted = _report_float_list(
        evidence["source_admitted_rate_history"],
        name="retained source admitted flow",
        length=plan.steps,
        nonnegative=True,
    )
    source_profile = arm.network.source_demands.get("source")
    if source_profile is None:
        raise MCoreReportError("source road-link demand profile is unavailable")
    expected_configured = [
        float(source_profile(time) if callable(source_profile) else source_profile)
        for time in times[:-1]
    ]
    if configured != expected_configured:
        raise MCoreReportError("retained configured source-demand history drifted")
    violation_counts["source_admitted_above_configured_demand"] = sum(
        observed > available for observed, available in zip(admitted, configured, strict=True)
    )

    mass_balance = evidence["mass_balance"]
    if type(mass_balance) is not dict or set(mass_balance) != {
        "step_balance_residuals",
        "cumulative_balance_residuals",
        "maximum_absolute_step_residual",
        "maximum_absolute_cumulative_residual",
        "configured_tolerance",
    }:
        raise MCoreReportError("retained mass-balance schema drifted")
    step_residuals = _report_float_list(
        mass_balance["step_balance_residuals"],
        name="retained step mass-balance residuals",
        length=plan.steps,
    )
    cumulative_residuals = _report_float_list(
        mass_balance["cumulative_balance_residuals"],
        name="retained cumulative mass-balance residuals",
        length=plan.steps,
    )
    cumulative_from_steps = 0.0
    absolute_step_sum = 0.0
    configured_tolerance = float(arm.network.mass_balance_tolerance)
    dt = float(arm.network.dt)
    sink_link_ids = set(arm.network.sink_supplies)
    maximum_outflow_mass_per_step = dt * math.fsum(
        float(link.fd.capacity) for link in arm.network.links if link.link_id in sink_link_ids
    )
    cumulative_admitted_mass = 0.0
    for index, (step_residual, cumulative_residual) in enumerate(
        zip(step_residuals, cumulative_residuals, strict=True)
    ):
        cumulative_from_steps = math.fsum((cumulative_from_steps, step_residual))
        absolute_step_sum = math.fsum((absolute_step_sum, abs(step_residual)))
        admitted_mass = dt * admitted[index]
        cumulative_admitted_mass = math.fsum((cumulative_admitted_mass, admitted_mass))
        step_scale_bound = max(
            1.0,
            abs(network_mass_by_time[index]),
            abs(network_mass_by_time[index + 1]),
            admitted_mass,
            maximum_outflow_mass_per_step,
        )
        cumulative_scale_bound = max(
            1.0,
            abs(network_mass_by_time[0]),
            abs(network_mass_by_time[index + 1]),
            cumulative_admitted_mass,
            (index + 1) * maximum_outflow_mass_per_step,
        )
        if (
            abs(step_residual) > configured_tolerance * step_scale_bound
            or abs(cumulative_residual) > configured_tolerance * cumulative_scale_bound
        ):
            raise MCoreReportError("retained mass-balance residual exceeds solver tolerance")
        roundoff_bound = max(
            1e-14,
            10.0 * configured_tolerance * max(1.0, absolute_step_sum, abs(cumulative_residual)),
        )
        if not math.isclose(
            cumulative_residual,
            cumulative_from_steps,
            rel_tol=0.0,
            abs_tol=roundoff_bound,
        ):
            raise MCoreReportError(f"cumulative mass-balance residual {index} is inconsistent")
    if (
        _report_float(
            mass_balance["maximum_absolute_step_residual"],
            name="maximum absolute step residual",
            nonnegative=True,
        )
        != max(abs(value) for value in step_residuals)
        or _report_float(
            mass_balance["maximum_absolute_cumulative_residual"],
            name="maximum absolute cumulative residual",
            nonnegative=True,
        )
        != max(abs(value) for value in cumulative_residuals)
        or mass_balance["configured_tolerance"] != configured_tolerance
    ):
        raise MCoreReportError("retained mass-balance derivation drifted")

    hard_constraints = evidence["hard_constraint_violation_counts"]
    if (
        type(hard_constraints) is not dict
        or set(hard_constraints) != set(violation_counts)
        or any(type(value) is not int or value < 0 for value in hard_constraints.values())
        or hard_constraints != violation_counts
        or any(value != 0 for value in hard_constraints.values())
        or evidence["integrated_result_validation_passed"] is not True
    ):
        raise MCoreReportError("retained hard-constraint evidence drifted")
    return times, configured, admitted


def _validate_successful_simulation_structure(
    row: Mapping[str, Any],
    *,
    arm: FrozenArmDefinition,
    binding: LocalSupplyLossSignalPlanBinding,
    config: MCoreV01Configuration,
) -> None:
    if row["network_binding_verified"] is not True or row["error"] is not None:
        raise MCoreReportError("successful simulation status fields are inconsistent")
    boundary = row["boundary_metrics"]
    if type(boundary) is not dict or set(boundary) != {
        "configured_source_demand_cumulative_model_mass_units",
        "admitted_source_flow_cumulative_model_mass_units",
        "configured_vs_admitted_shortfall_model_mass_units",
    }:
        raise MCoreReportError("successful boundary-metric schema drifted")
    for key, value in boundary.items():
        _report_float(value, name=f"boundary_metrics.{key}")
    _times, configured, admitted = _validate_successful_evidence_structure(
        row["retained_simulation_evidence"],
        arm=arm,
        binding=binding,
        config=config,
    )
    dt = float(arm.network.dt)
    configured_total = math.fsum(dt * value for value in configured)
    admitted_total = math.fsum(dt * value for value in admitted)
    expected_boundary = {
        "configured_source_demand_cumulative_model_mass_units": configured_total,
        "admitted_source_flow_cumulative_model_mass_units": admitted_total,
        "configured_vs_admitted_shortfall_model_mass_units": (configured_total - admitted_total),
    }
    if any(
        not math.isclose(
            boundary[key],
            expected,
            rel_tol=1e-12,
            abs_tol=1e-14,
        )
        for key, expected in expected_boundary.items()
    ):
        raise MCoreReportError("successful boundary metrics are not evidence-derived")


def _validate_measurement_structure(
    row: Mapping[str, Any],
    *,
    active_set: Mapping[str, Any],
    window: Mapping[str, Any],
    arm: FrozenArmDefinition,
    norm_order: float,
    simulations_by_key: Mapping[tuple[str, float], Mapping[str, Any]],
    config: MCoreV01Configuration,
) -> None:
    if (
        row["active_set_analysis_role"] != active_set["analysis_role"]
        or row["time_window_analysis_role"] != window["analysis_role"]
        or row["retained"] is not True
    ):
        raise MCoreReportError("measurement identity or analysis role drifted")
    topology = row["topology_context"]
    epsilon = row["declared_epsilon"]
    reference = simulations_by_key[(topology, 0.0)]
    event = simulations_by_key[(topology, epsilon)]
    upstream_available = (
        reference["execution_status"] == "PASS" and event["execution_status"] == "PASS"
    )
    status = row["measurement_status"]
    if status == "ERROR":
        error = row["error"]
        if (
            row["amplification"] is not None
            or type(error) is not dict
            or set(error) != {"stage", "exception_type", "message"}
            or type(error["exception_type"]) is not str
            or not error["exception_type"]
            or type(error["message"]) is not str
            or len(error["message"]) > 1000
        ):
            raise MCoreReportError("failed measurement fields are inconsistent")
        if not upstream_available:
            expected = {
                "stage": "upstream_simulation",
                "exception_type": "UpstreamSimulationError",
                "message": "reference or event road-traffic simulation was unavailable",
            }
            if error != expected or "time_weighting_verified" in row:
                raise MCoreReportError("upstream measurement failure dependency drifted")
        elif (
            error["stage"] != "trajectory_projection_or_amplification"
            or "time_weighting_verified" not in row
            or row.get("time_weighting_verified") is not None
        ):
            raise MCoreReportError("trajectory-projection failure structure drifted")
        return
    if status != "PASS" or not upstream_available:
        raise MCoreReportError("measurement status disagrees with upstream simulations")
    if row["error"] is not None or row["time_weighting_verified"] != (
        "explicit_trapezoidal_on_selected_model_time_grid"
    ):
        raise MCoreReportError("successful measurement status fields drifted")
    amplification = row["amplification"]
    amplification_keys = {
        "value",
        "numerator",
        "normalized_epsilon",
        "effective_denominator",
        "denominator_floor",
        "denominator_was_floored",
        "degenerate",
        "selected_time_indices",
        "n_active_space",
        "spatial_weight_sum",
        "time_weight_sum",
        "interpretation",
    }
    if type(amplification) is not dict or set(amplification) != amplification_keys:
        raise MCoreReportError("amplification schema drifted")
    for key in (
        "value",
        "numerator",
        "normalized_epsilon",
        "effective_denominator",
        "denominator_floor",
        "spatial_weight_sum",
        "time_weight_sum",
    ):
        _report_float(amplification[key], name=f"amplification.{key}", nonnegative=True)
    if (
        type(amplification["denominator_was_floored"]) is not bool
        or type(amplification["degenerate"]) is not bool
        or type(amplification["n_active_space"]) is not int
        or amplification["n_active_space"] <= 0
        or amplification["interpretation"]
        != "Descriptive finite-amplitude ratio only; it does not identify causality or "
        "establish a phase transition."
    ):
        raise MCoreReportError("amplification type or interpretation drifted")

    simulation = simulations_by_key[(topology, epsilon)]
    normalized = simulation["mechanically_computed_normalized_epsilon"] / float(
        config.document["input_perturbation"]["input_scale"]
    )
    floor = float(config.document["degeneracy_rule"]["denominator_floor"])
    floored = normalized <= floor
    if (
        amplification["normalized_epsilon"] != normalized
        or amplification["denominator_floor"] != floor
        or amplification["effective_denominator"] != max(normalized, floor)
        or amplification["denominator_was_floored"] is not floored
        or amplification["degenerate"] is not floored
        or not math.isclose(
            amplification["value"],
            amplification["numerator"] / amplification["effective_denominator"],
            rel_tol=1e-15,
            abs_tol=0.0,
        )
    ):
        raise MCoreReportError("amplification denominator derivation drifted")
    if normalized == 0.0 and (amplification["numerator"] != 0.0 or amplification["value"] != 0.0):
        raise MCoreReportError("zero-dose amplification must remain exactly null")

    link_counts = {link.link_id: link.n_cells for link in arm.network.links}
    n_active = sum(link_counts[link_id] for link_id in active_set["link_ids"])
    if amplification["n_active_space"] != n_active or amplification["spatial_weight_sum"] != float(
        n_active
    ):
        raise MCoreReportError("amplification active-space derivation drifted")
    evidence = simulation["retained_simulation_evidence"]
    times = np.asarray(evidence["model_time_coordinates"], dtype=np.float64)
    observation_indices = _observation_indices(times.size, row["observation_grid_stride"])
    sampled_times = times[observation_indices]
    start_step, end_step = _window_steps(window, times.size - 1)
    start = start_step * float(arm.network.dt)
    end = end_step * float(arm.network.dt)
    selected = np.flatnonzero((sampled_times >= start) & (sampled_times <= end))
    selected_list = [int(value) for value in selected]
    selected_report = amplification["selected_time_indices"]
    if (
        type(selected_report) is not list
        or any(type(value) is not int for value in selected_report)
        or selected_report != selected_list
    ):
        raise MCoreReportError("amplification selected-time indices drifted")
    weights = _explicit_window_trapezoidal_weights(sampled_times, start, end)
    if not math.isclose(
        amplification["time_weight_sum"],
        float(np.sum(weights)),
        rel_tol=1e-15,
        abs_tol=1e-15,
    ):
        raise MCoreReportError("amplification time-weight derivation drifted")

    configured_link_order = config.document["trajectory_measurement"]["link_order"]
    expected_link_order = [link.link_id for link in arm.network.links]
    if configured_link_order != expected_link_order:
        raise MCoreReportError("configured road-link trajectory order drifted")

    def retained_trajectory(simulation_row: Mapping[str, Any]) -> NDArray[np.float64]:
        retained = simulation_row["retained_simulation_evidence"]
        return np.concatenate(
            [
                np.asarray(retained["link_density_histories"][link_id], dtype=np.float64)
                for link_id in configured_link_order
            ],
            axis=1,
        )

    baseline = retained_trajectory(reference)
    perturbed = retained_trajectory(event)
    output_scale = np.asarray(
        [float(link.fd.jam_density) for link in arm.network.links for _ in range(link.n_cells)],
        dtype=np.float64,
    )
    cell_link_ids = tuple(link.link_id for link in arm.network.links for _ in range(link.n_cells))
    recomputed = _amplification_fields(
        finite_amplitude_amplification(
            baseline[observation_indices],
            perturbed[observation_indices],
            times=sampled_times,
            time_window=(start, end),
            spatial_weights=np.ones(baseline.shape[1], dtype=np.float64),
            time_weights=weights,
            active_mask=_active_mask(cell_link_ids, active_set["link_ids"]),
            norm_order=norm_order,
            epsilon=simulation["mechanically_computed_normalized_epsilon"],
            input_scale=float(config.document["input_perturbation"]["input_scale"]),
            output_scale=output_scale,
            denominator_floor=floor,
        )
    )
    floating_fields = {
        "value",
        "numerator",
        "normalized_epsilon",
        "effective_denominator",
        "denominator_floor",
        "spatial_weight_sum",
        "time_weight_sum",
    }
    for key in floating_fields:
        if not math.isclose(
            amplification[key],
            recomputed[key],
            rel_tol=1e-12,
            abs_tol=1e-14,
        ):
            raise MCoreReportError(f"amplification field {key} is not retained-trajectory-derived")
    for key in amplification_keys - floating_fields:
        if not _exact_json_tree_equal(amplification[key], recomputed[key]):
            raise MCoreReportError(f"amplification field {key} is not retained-trajectory-derived")


def validate_m_core_finite_amplitude_v01_report(
    report: dict[str, Any],
    config_path: str | Path = M_CORE_V01_CONFIG_PATH,
    *,
    perform_numerical_replay: bool = True,
) -> None:
    """Validate the exact report tree and optionally replay the traffic solver.

    Exact schemas, fixed roster identities, retained evidence, and all
    report-internal derivations, including diagnostic projections recomputed
    from the retained trajectories under a tight tolerance, are always
    validated.  Traffic-solver replay may be disabled only when a cross-runtime
    receiver must preserve platform-level numerical differences for
    classification.  The embedded hashes detect accidental mutation.
    Authenticity against a deliberate edit-and-rehash requires an externally
    fixed expected digest.
    """

    if type(perform_numerical_replay) is not bool:
        raise TypeError("perform_numerical_replay must be an exact boolean")
    if type(report) is not dict:
        raise TypeError("report must be an exact dict")
    try:
        json.dumps(report, sort_keys=True, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise MCoreReportError("report must be finite JSON") from exc
    config = load_m_core_v01_configuration(config_path)
    if report.get("report_content_sha256") != _canonical_sha256(_report_without_seal(report)):
        raise MCoreReportError("report content SHA-256 mismatch")
    expected_top_level_keys = {
        "report_schema_version",
        "document_id",
        "status",
        "configuration_sha256",
        "source_t1_specification_sha256",
        "source_t1_analysis_contract_sha256",
        "scientific_scope",
        "network_domain",
        "time_basis",
        "seconds_per_model_time_unit",
        "physical_calibration_complete",
        "empirical_evidence_claimed",
        "causal_effect_claimed",
        "cycle_effect_identified",
        "solver_grid_convergence_evaluated",
        "observation_subsampling_evaluated",
        "independent_solver_replication_evaluated",
        "feedback_viability_status",
        "feedback_viability_evaluated",
        "publication_readiness_claimed",
        "measurement_collection_role",
        "integrity_statement",
        "external_fixed_digest_required_for_authenticity",
        "error_record_integrity_limit",
        "residual_limitation",
        "all_null_reversal_nonreversal_and_failures_retained",
        "simulations",
        "measurements",
        "topology_context_patterns",
        "summary",
        "report_content_sha256",
    }
    if set(report) != expected_top_level_keys:
        raise MCoreReportError("top-level report schema drifted")
    if (
        report.get("document_id") != "M-CORE-FINITE-AMPLITUDE-DEVELOPMENT-v0.1"
        or report.get("configuration_sha256") != config.sha256
        or report.get("scientific_scope") != "uncalibrated_software_model_falsification_only"
        or report.get("network_domain") != "urban_road_traffic_network_signal_control"
        or report.get("time_basis") != "model_time_units"
        or report.get("seconds_per_model_time_unit") is not None
        or report.get("report_schema_version") != "0.1.0"
        or report.get("source_t1_specification_sha256") != FROZEN_V8_SPEC_SHA256
        or report.get("source_t1_analysis_contract_sha256") != FROZEN_V8_ANALYSIS_CONTRACT_SHA256
    ):
        raise MCoreReportError("top-level identity or scientific scope drifted")
    for key in (
        "physical_calibration_complete",
        "empirical_evidence_claimed",
        "causal_effect_claimed",
        "cycle_effect_identified",
        "solver_grid_convergence_evaluated",
        "feedback_viability_evaluated",
        "publication_readiness_claimed",
    ):
        if report.get(key) is not False:
            raise MCoreReportError(f"{key} must remain false")
    if report.get("feedback_viability_status") != "NOT_IMPLEMENTED_NOT_EVALUATED":
        raise MCoreReportError("feedback viability status drifted")
    if (
        report.get("measurement_collection_role")
        != "720_predeclared_diagnostic_projections_not_720_scientific_samples"
        or report.get("integrity_statement")
        != "self_hash_detects_accidental_change_only_and_does_not_prevent_intentional_"
        "modification_followed_by_rehashing"
        or report.get("external_fixed_digest_required_for_authenticity") is not True
        or report.get("observation_subsampling_evaluated") is not True
        or report.get("independent_solver_replication_evaluated") is not False
        or report.get("all_null_reversal_nonreversal_and_failures_retained") is not True
        or report.get("error_record_integrity_limit")
        != "retained_ERROR_structure_does_not_authenticate_the_external_exception;_"
        "authenticity_requires_an_external_fixed_report_digest_and_environment_logs"
        or report.get("residual_limitation")
        != "The model records boundary admission but does not explicitly accumulate an "
        "external-source queue; the signed proxy is not total delay or unserved demand."
    ):
        raise MCoreReportError("audit-scope declaration drifted")

    ladder = config.document["input_perturbation"]["epsilon_ladder"]
    simulations = report.get("simulations")
    if type(simulations) is not list or len(simulations) != len(_TOPOLOGIES) * len(ladder):
        raise MCoreReportError("all 2x5 simulations must be retained")
    expected_simulation_keys = [
        (topology, epsilon) for topology in _TOPOLOGIES for epsilon in ladder
    ]
    if any(type(row) is not dict for row in simulations) or any(
        type(row.get("topology_context")) is not str
        or type(row.get("declared_epsilon")) is not float
        or not _exact_json_tree_equal(
            [row.get("topology_context"), row.get("declared_epsilon")],
            [expected_topology, expected_epsilon],
        )
        for row, (expected_topology, expected_epsilon) in zip(
            simulations, expected_simulation_keys, strict=True
        )
    ):
        raise MCoreReportError("simulation matrix identity or order drifted")
    source_arms = _source_arms(config)
    replay_results: dict[tuple[str, float], IntegratedSignalNetworkResult | None] = {}
    simulation_keys = {
        "topology_context",
        "declared_epsilon",
        "source_arm_id",
        "source_arm_definition_sha256",
        "retained",
        "scientific_scope",
        "mechanically_computed_normalized_epsilon",
        "schedule_audit",
        "epsilon_matches_paired_schedule",
        "paired_invariant_results",
        "paired_invariants_all_pass",
        "paired_invariant_evidence_mode",
        "execution_status",
        "network_binding_verified",
        "time_basis",
        "seconds_per_model_time_unit",
        "error",
        "boundary_metrics",
        "retained_simulation_evidence",
        "signed_boundary_admission_burden_proxy_model_mass_units",
        "signed_boundary_proxy_direction",
        "signed_metric_role",
        "total_delay_or_unserved_demand_interpretation_allowed",
    }
    for row in simulations:
        if type(row) is not dict or set(row) != simulation_keys:
            raise MCoreReportError("simulation schema drifted")
        topology = row["topology_context"]
        epsilon = row["declared_epsilon"]
        arm = source_arms[topology]
        if (
            row["source_arm_id"] != arm.arm_id
            or row["source_arm_definition_sha256"] != arm.definition_sha256
            or row["retained"] is not True
            or row["scientific_scope"] != "uncalibrated_software_model_falsification_only"
            or row["time_basis"] != "model_time_units"
            or row["seconds_per_model_time_unit"] is not None
            or row["signed_metric_role"] != "boundary_admission_burden_proxy_only"
            or row["total_delay_or_unserved_demand_interpretation_allowed"] is not False
        ):
            raise MCoreReportError("simulation identity or scope drifted")
        status = row.get("execution_status")
        evidence = row.get("retained_simulation_evidence")
        if status == "PASS":
            binding = _event_binding(arm, epsilon, config)
            reference_plan = binding.reference_plan
            event_plan = binding.event_plan
            invariants = _paired_invariant_results(
                arm,
                reference_plan,
                event_plan,
                epsilon,
                config,
            )
            expected_preexecution = {
                "mechanically_computed_normalized_epsilon": _mechanical_epsilon(
                    reference_plan, event_plan, config
                ),
                "schedule_audit": _schedule_audit(reference_plan, event_plan, config),
                "epsilon_matches_paired_schedule": True,
                "paired_invariant_results": invariants,
                "paired_invariants_all_pass": all(invariants.values()),
                "paired_invariant_evidence_mode": {
                    key: (
                        "CONSTRUCTION_OWNED_SHARED_NETWORK_OR_INITIAL_INPUT"
                        if key in set(_INVARIANT_KEYS[:5])
                        else "DIRECT_EXACT_PLAN_COMPARISON"
                    )
                    for key in _INVARIANT_KEYS
                },
            }
            if any(
                not _exact_json_tree_equal(row[key], value)
                for key, value in expected_preexecution.items()
            ):
                raise MCoreReportError("successful simulation pre-execution evidence drifted")
            _validate_successful_simulation_structure(
                row,
                arm=arm,
                binding=binding,
                config=config,
            )
            if perform_numerical_replay:
                expected, replay = _run_one(topology, epsilon, arm, config)
                if replay is None or expected["execution_status"] != "PASS":
                    raise MCoreReportError(
                        "successful simulation could not be deterministically replayed"
                    )
                for key in simulation_keys - {
                    "signed_boundary_admission_burden_proxy_model_mass_units",
                    "signed_boundary_proxy_direction",
                    "signed_metric_role",
                    "total_delay_or_unserved_demand_interpretation_allowed",
                }:
                    if row[key] != expected[key]:
                        raise MCoreReportError(f"successful simulation replay mismatch: {key}")
                replay_results[(topology, epsilon)] = replay
            else:
                replay_results[(topology, epsilon)] = None
        elif status == "ERROR":
            error = row.get("error")
            if (
                evidence is not None
                or row.get("boundary_metrics") is not None
                or row.get("network_binding_verified") is not False
                or type(error) is not dict
                or set(error) != {"stage", "exception_type", "message"}
                or error["stage"]
                not in {
                    "plan_construction",
                    "integrated_execution",
                    "boundary_metrics",
                    "retained_evidence",
                }
                or type(error["exception_type"]) is not str
                or not error["exception_type"]
                or type(error["message"]) is not str
                or len(error["message"]) > 1000
            ):
                raise MCoreReportError("failed simulation fields are inconsistent")
            if error["stage"] != "plan_construction":
                binding = _event_binding(arm, epsilon, config)
                reference_plan = binding.reference_plan
                event_plan = binding.event_plan
                invariants = _paired_invariant_results(
                    arm,
                    reference_plan,
                    event_plan,
                    epsilon,
                    config,
                )
                expected_preexecution = {
                    "mechanically_computed_normalized_epsilon": _mechanical_epsilon(
                        reference_plan, event_plan, config
                    ),
                    "schedule_audit": _schedule_audit(reference_plan, event_plan, config),
                    "epsilon_matches_paired_schedule": True,
                    "paired_invariant_results": invariants,
                    "paired_invariants_all_pass": all(invariants.values()),
                    "paired_invariant_evidence_mode": {
                        key: (
                            "CONSTRUCTION_OWNED_SHARED_NETWORK_OR_INITIAL_INPUT"
                            if key in set(_INVARIANT_KEYS[:5])
                            else "DIRECT_EXACT_PLAN_COMPARISON"
                        )
                        for key in _INVARIANT_KEYS
                    },
                }
                if any(
                    not _exact_json_tree_equal(row[key], value)
                    for key, value in expected_preexecution.items()
                ):
                    raise MCoreReportError("failed simulation pre-execution evidence drifted")
            else:
                observed_prefix = {
                    "mechanically_computed_normalized_epsilon": row[
                        "mechanically_computed_normalized_epsilon"
                    ],
                    "schedule_audit": row["schedule_audit"],
                    "epsilon_matches_paired_schedule": row["epsilon_matches_paired_schedule"],
                    "paired_invariant_results": row["paired_invariant_results"],
                    "paired_invariants_all_pass": row["paired_invariants_all_pass"],
                    "paired_invariant_evidence_mode": row["paired_invariant_evidence_mode"],
                }
                defaults = {
                    "mechanically_computed_normalized_epsilon": None,
                    "schedule_audit": None,
                    "epsilon_matches_paired_schedule": False,
                    "paired_invariant_results": {},
                    "paired_invariants_all_pass": False,
                    "paired_invariant_evidence_mode": {},
                }
                candidates = [defaults]
                try:
                    binding = _event_binding(arm, epsilon, config)
                    reference_plan = binding.reference_plan
                    event_plan = binding.event_plan
                    invariants = _paired_invariant_results(
                        arm,
                        reference_plan,
                        event_plan,
                        epsilon,
                        config,
                    )
                    mechanical = _mechanical_epsilon(reference_plan, event_plan, config)
                    complete = {
                        "mechanically_computed_normalized_epsilon": mechanical,
                        "schedule_audit": _schedule_audit(reference_plan, event_plan, config),
                        "epsilon_matches_paired_schedule": mechanical == epsilon,
                        "paired_invariant_results": invariants,
                        "paired_invariants_all_pass": all(invariants.values()),
                        "paired_invariant_evidence_mode": {
                            key: (
                                "CONSTRUCTION_OWNED_SHARED_NETWORK_OR_INITIAL_INPUT"
                                if key in set(_INVARIANT_KEYS[:5])
                                else "DIRECT_EXACT_PLAN_COMPARISON"
                            )
                            for key in _INVARIANT_KEYS
                        },
                    }
                    mechanical_only = dict(defaults)
                    mechanical_only["mechanically_computed_normalized_epsilon"] = mechanical
                    candidates.append(mechanical_only)
                    if mechanical != epsilon or not all(invariants.values()):
                        candidates.append(complete)
                except Exception:
                    pass
                if not any(
                    _exact_json_tree_equal(observed_prefix, candidate) for candidate in candidates
                ):
                    raise MCoreReportError("plan-construction failure prefix drifted")
            replay_results[(topology, epsilon)] = None
        else:
            raise MCoreReportError("unknown simulation execution status")

    tolerance = float(
        config.document["signed_boundary_measurement"]["zero_tolerance_model_mass_units"]
    )
    for topology in _TOPOLOGIES:
        reference = next(
            row
            for row in simulations
            if row["topology_context"] == topology and row["declared_epsilon"] == 0.0
        )
        for row in (item for item in simulations if item["topology_context"] == topology):
            if reference["boundary_metrics"] is None or row["boundary_metrics"] is None:
                proxy = None
                direction = "ERROR_OR_NOT_ASSESSED"
            else:
                proxy = (
                    reference["boundary_metrics"][
                        "admitted_source_flow_cumulative_model_mass_units"
                    ]
                    - row["boundary_metrics"]["admitted_source_flow_cumulative_model_mass_units"]
                )
                direction = _signed_direction(proxy, tolerance)
            observed_proxy = row["signed_boundary_admission_burden_proxy_model_mass_units"]
            if (
                (proxy is None and observed_proxy is not None)
                or (
                    proxy is not None
                    and (type(observed_proxy) is not float or observed_proxy != proxy)
                )
                or row["signed_boundary_proxy_direction"] != direction
            ):
                raise MCoreReportError("signed simulation proxy drifted")

    active_sets = config.document["active_sets"]
    norms = [
        _norm_token(item)[0] for item in config.document["trajectory_measurement"]["norm_orders"]
    ]
    strides = config.document["sensitivity_design"]["observation_grid_strides"]
    windows = config.document["sensitivity_design"]["time_windows"]
    expected_measurement_keys = [
        (
            topology,
            epsilon,
            active["active_set_id"],
            norm,
            stride,
            window["time_window_id"],
        )
        for topology in _TOPOLOGIES
        for epsilon in ladder
        for active in active_sets
        for norm in norms
        for stride in strides
        for window in windows
    ]
    measurements = report.get("measurements")
    if type(measurements) is not list or len(measurements) != len(expected_measurement_keys):
        raise MCoreReportError("complete sensitivity matrix was not retained")
    if any(type(row) is not dict for row in measurements):
        raise MCoreReportError("measurement rows must be exact objects")
    observed_measurement_keys = [
        [
            row.get("topology_context"),
            row.get("declared_epsilon"),
            row.get("active_set_id"),
            row.get("norm_order"),
            row.get("observation_grid_stride"),
            row.get("time_window_id"),
        ]
        for row in measurements
    ]
    if any(
        type(observed[0]) is not str
        or type(observed[1]) is not float
        or type(observed[2]) is not str
        or type(observed[3]) is not str
        or type(observed[4]) is not int
        or type(observed[5]) is not str
        or not _exact_json_tree_equal(observed, list(expected))
        for observed, expected in zip(
            observed_measurement_keys, expected_measurement_keys, strict=True
        )
    ):
        raise MCoreReportError("sensitivity matrix identity or order drifted")
    if any(row.get("retained") is not True for row in measurements):
        raise MCoreReportError("a scheduled measurement was not retained")
    simulations_by_key = {
        (item["topology_context"], item["declared_epsilon"]): item for item in simulations
    }
    measurement_pass_keys = {
        "topology_context",
        "declared_epsilon",
        "active_set_id",
        "active_set_analysis_role",
        "norm_order",
        "observation_grid_stride",
        "time_window_id",
        "time_window_analysis_role",
        "retained",
        "measurement_status",
        "amplification",
        "time_weighting_verified",
        "error",
    }
    measurement_error_keys = measurement_pass_keys - {"time_weighting_verified"}
    for row in measurements:
        status = row.get("measurement_status")
        if status not in {"PASS", "ERROR"}:
            raise MCoreReportError("unknown measurement status")
        if status == "PASS":
            expected_keys = measurement_pass_keys
        else:
            error = row.get("error")
            expected_keys = (
                measurement_error_keys
                if type(error) is dict and error.get("stage") == "upstream_simulation"
                else measurement_pass_keys
            )
        if set(row) != expected_keys:
            raise MCoreReportError("measurement schema drifted")
        topology = row["topology_context"]
        epsilon = row["declared_epsilon"]
        active = next(item for item in active_sets if item["active_set_id"] == row["active_set_id"])
        window = next(item for item in windows if item["time_window_id"] == row["time_window_id"])
        norm_order = next(
            value
            for token, value in map(
                _norm_token,
                config.document["trajectory_measurement"]["norm_orders"],
            )
            if token == row["norm_order"]
        )
        _validate_measurement_structure(
            row,
            active_set=active,
            window=window,
            arm=source_arms[topology],
            norm_order=norm_order,
            simulations_by_key=simulations_by_key,
            config=config,
        )
        if perform_numerical_replay:
            expected = _measurement_record(
                topology=topology,
                epsilon=epsilon,
                active_set=active,
                norm_token=row["norm_order"],
                norm_order=norm_order,
                stride=row["observation_grid_stride"],
                window=window,
                arm=source_arms[topology],
                reference=replay_results[(topology, 0.0)],
                event=replay_results[(topology, epsilon)],
                mechanical_epsilon=(
                    epsilon if replay_results[(topology, epsilon)] is not None else None
                ),
                config=config,
            )
            if row != expected:
                raise MCoreReportError("measurement deterministic replay mismatch")

    topology_patterns = report.get("topology_context_patterns")
    if (
        type(topology_patterns) is not list
        or any(type(row) is not dict for row in topology_patterns)
        or any(type(row.get("declared_epsilon")) is not float for row in topology_patterns)
        or not _exact_json_tree_equal(
            [row.get("declared_epsilon") for row in topology_patterns], ladder
        )
    ):
        raise MCoreReportError("all signed topology-context patterns must be retained")
    if any(row.get("retained") is not True for row in topology_patterns):
        raise MCoreReportError("a signed topology-context pattern was not retained")
    for row in topology_patterns:
        if type(row) is not dict or set(row) != {
            "declared_epsilon",
            "DAG_signed_boundary_proxy_model_mass_units",
            "CYCLE_signed_boundary_proxy_model_mass_units",
            "classification",
            "topology_context_contrast_identifies_cycle_effect",
            "retained",
        }:
            raise MCoreReportError("signed-pattern schema drifted")
        epsilon = row["declared_epsilon"]
        values = {
            topology: next(
                item["signed_boundary_admission_burden_proxy_model_mass_units"]
                for item in simulations
                if item["topology_context"] == topology and item["declared_epsilon"] == epsilon
            )
            for topology in _TOPOLOGIES
        }
        if (
            not _exact_json_tree_equal(
                row["DAG_signed_boundary_proxy_model_mass_units"], values["DAG"]
            )
            or not _exact_json_tree_equal(
                row["CYCLE_signed_boundary_proxy_model_mass_units"], values["CYCLE"]
            )
            or row["classification"]
            != classify_topology_signed_boundary_pattern(
                values["DAG"], values["CYCLE"], tolerance=tolerance
            )
            or row["topology_context_contrast_identifies_cycle_effect"] is not False
        ):
            raise MCoreReportError("signed topology-context pattern drifted")
    error_count = sum(row["execution_status"] == "ERROR" for row in simulations)
    expected_status = (
        "DEVELOPMENT_COMPLETE_WITH_RETAINED_ERRORS" if error_count else "DEVELOPMENT_COMPLETE"
    )
    if report["status"] != expected_status:
        raise MCoreReportError("top-level completion status drifted")
    if not _exact_json_tree_equal(report.get("summary"), _summaries(measurements)):
        raise MCoreReportError("measurement summary is inconsistent")


def run_m_core_finite_amplitude_development_v01(
    config_path: str | Path = M_CORE_V01_CONFIG_PATH,
) -> dict[str, Any]:
    """Run the fixed 2-topology by 5-dose uncalibrated development matrix."""

    config = load_m_core_v01_configuration(config_path)
    source_arms = _source_arms(config)
    ladder = config.document["input_perturbation"]["epsilon_ladder"]
    simulation_records: list[dict[str, Any]] = []
    results: dict[tuple[str, float], IntegratedSignalNetworkResult | None] = {}
    mechanical_epsilons: dict[tuple[str, float], float | None] = {}
    for topology in _TOPOLOGIES:
        arm = source_arms[topology]
        for epsilon in ladder:
            record, result = _run_one(topology, epsilon, arm, config)
            simulation_records.append(record)
            results[(topology, epsilon)] = result
            mechanical_epsilons[(topology, epsilon)] = record[
                "mechanically_computed_normalized_epsilon"
            ]

    tolerance = float(
        config.document["signed_boundary_measurement"]["zero_tolerance_model_mass_units"]
    )
    for topology in _TOPOLOGIES:
        reference_record = next(
            row
            for row in simulation_records
            if row["topology_context"] == topology and row["declared_epsilon"] == 0.0
        )
        reference_boundary = reference_record["boundary_metrics"]
        for record in simulation_records:
            if record["topology_context"] != topology:
                continue
            if reference_boundary is None or record["boundary_metrics"] is None:
                record["signed_boundary_admission_burden_proxy_model_mass_units"] = None
                record["signed_boundary_proxy_direction"] = "ERROR_OR_NOT_ASSESSED"
            else:
                proxy = (
                    reference_boundary["admitted_source_flow_cumulative_model_mass_units"]
                    - record["boundary_metrics"]["admitted_source_flow_cumulative_model_mass_units"]
                )
                record["signed_boundary_admission_burden_proxy_model_mass_units"] = proxy
                record["signed_boundary_proxy_direction"] = _signed_direction(proxy, tolerance)
            record["signed_metric_role"] = "boundary_admission_burden_proxy_only"
            record["total_delay_or_unserved_demand_interpretation_allowed"] = False

    measurements: list[dict[str, Any]] = []
    active_sets = config.document["active_sets"]
    norms = [_norm_token(item) for item in config.document["trajectory_measurement"]["norm_orders"]]
    strides = config.document["sensitivity_design"]["observation_grid_strides"]
    windows = config.document["sensitivity_design"]["time_windows"]
    for topology in _TOPOLOGIES:
        arm = source_arms[topology]
        reference = results[(topology, 0.0)]
        for epsilon in ladder:
            event = results[(topology, epsilon)]
            for active in active_sets:
                for norm_token, norm_order in norms:
                    for stride in strides:
                        for window in windows:
                            measurements.append(
                                _measurement_record(
                                    topology=topology,
                                    epsilon=epsilon,
                                    active_set=active,
                                    norm_token=norm_token,
                                    norm_order=norm_order,
                                    stride=stride,
                                    window=window,
                                    arm=arm,
                                    reference=reference,
                                    event=event,
                                    mechanical_epsilon=mechanical_epsilons[(topology, epsilon)],
                                    config=config,
                                )
                            )

    topology_patterns: list[dict[str, Any]] = []
    for epsilon in ladder:
        values = {}
        for topology in _TOPOLOGIES:
            record = next(
                row
                for row in simulation_records
                if row["topology_context"] == topology and row["declared_epsilon"] == epsilon
            )
            values[topology] = record["signed_boundary_admission_burden_proxy_model_mass_units"]
        topology_patterns.append(
            {
                "declared_epsilon": epsilon,
                "DAG_signed_boundary_proxy_model_mass_units": values["DAG"],
                "CYCLE_signed_boundary_proxy_model_mass_units": values["CYCLE"],
                "classification": classify_topology_signed_boundary_pattern(
                    values["DAG"], values["CYCLE"], tolerance=tolerance
                ),
                "topology_context_contrast_identifies_cycle_effect": False,
                "retained": True,
            }
        )

    error_count = sum(row["execution_status"] == "ERROR" for row in simulation_records)
    report: dict[str, Any] = {
        "report_schema_version": "0.1.0",
        "document_id": "M-CORE-FINITE-AMPLITUDE-DEVELOPMENT-v0.1",
        "status": (
            "DEVELOPMENT_COMPLETE_WITH_RETAINED_ERRORS" if error_count else "DEVELOPMENT_COMPLETE"
        ),
        "configuration_sha256": config.sha256,
        "source_t1_specification_sha256": FROZEN_V8_SPEC_SHA256,
        "source_t1_analysis_contract_sha256": FROZEN_V8_ANALYSIS_CONTRACT_SHA256,
        "scientific_scope": "uncalibrated_software_model_falsification_only",
        "network_domain": "urban_road_traffic_network_signal_control",
        "time_basis": "model_time_units",
        "seconds_per_model_time_unit": None,
        "physical_calibration_complete": False,
        "empirical_evidence_claimed": False,
        "causal_effect_claimed": False,
        "cycle_effect_identified": False,
        "solver_grid_convergence_evaluated": False,
        "observation_subsampling_evaluated": True,
        "independent_solver_replication_evaluated": False,
        "feedback_viability_status": "NOT_IMPLEMENTED_NOT_EVALUATED",
        "feedback_viability_evaluated": False,
        "publication_readiness_claimed": False,
        "measurement_collection_role": (
            "720_predeclared_diagnostic_projections_not_720_scientific_samples"
        ),
        "integrity_statement": (
            "self_hash_detects_accidental_change_only_and_does_not_prevent_intentional_"
            "modification_followed_by_rehashing"
        ),
        "external_fixed_digest_required_for_authenticity": True,
        "error_record_integrity_limit": (
            "retained_ERROR_structure_does_not_authenticate_the_external_exception;_"
            "authenticity_requires_an_external_fixed_report_digest_and_environment_logs"
        ),
        "residual_limitation": (
            "The model records boundary admission but does not explicitly accumulate an "
            "external-source queue; the signed proxy is not total delay or unserved demand."
        ),
        "all_null_reversal_nonreversal_and_failures_retained": True,
        "simulations": simulation_records,
        "measurements": measurements,
        "topology_context_patterns": topology_patterns,
        "summary": _summaries(measurements),
    }
    report["report_content_sha256"] = _canonical_sha256(report)
    validate_m_core_finite_amplitude_v01_report(report, config_path)
    return report
