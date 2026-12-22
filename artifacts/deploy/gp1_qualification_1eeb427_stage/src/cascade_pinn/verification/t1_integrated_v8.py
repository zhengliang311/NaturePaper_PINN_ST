"""Frozen v8 road-traffic-network scientific falsification replay.

This module is deliberately limited to deterministic software and numerical-
model falsification for a road transportation network.  It does not concern
computer networks or security testing, attach physical seconds to model time,
establish empirical cascades or causality, or support a publication-readiness
claim.  A result that is null, below the SESOI, or in the opposite direction
is retained and reported as a scientific ``FAIL`` outcome.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, Sequence

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.physics.fundamental_diagram import (
    TriangularFundamentalDiagram,
    cfl_number,
)
from cascade_pinn.physics.integrated_signal_network import (
    IntegratedSignalNetworkResult,
    NetworkSignalPlan,
    _schedule_for_plan,
    run_integrated_signal_network,
)
from cascade_pinn.physics.network import (
    NetworkJunction,
    NetworkLink,
    SynchronousNetworkCTM,
)
from cascade_pinn.physics.signals import (
    SignalConfiguration,
    SignalMovement,
    SignalPhase,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
FROZEN_V8_SPEC_PATH = (
    PROJECT_ROOT / "configs" / "physics" / "t1_integrated_falsification_v8.yaml"
)
FROZEN_V8_SPEC_SHA256 = (
    "499de9e682fc337f7a4baa0a9677d3627605e460ba214e1c2b185f809513f126"
)
FROZEN_V8_ANALYSIS_CONTRACT_SHA256 = (
    "8a886752d8373579d6bb0f8a0b1311ba40983cb4504e7ab3dd253781f06d5269"
)
FROZEN_V8_DEVELOPMENT_ARM_MANIFEST_SHA256 = (
    "b91d13520a3be025d9fe87531f83130d7d9d3bd03988195d38e31af12fb3e9a1"
)
FROZEN_V8_DEVELOPMENT_REPORT_CONTENT_SHA256 = (
    "b3be14e13a7aa43162185296b71dee31f2ad053c988f1b5052be3d6f91438ed8"
)

CF1_ID = "CF1_EXCLUSIVE_TURN_FALSE_FULL_FIFO_CASCADE"
CF2_ID = "CF2_UNSAFE_CONFLICT_EDGE_OMISSION_FALSE_IMPROVEMENT"
CF3_ID = "CF3_CYCLE_FEEDBACK_REVERSES_DAG_POLICY_CONCLUSION"

_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)


class FrozenSpecificationError(ValueError):
    """The version-controlled v8 specification failed closed."""


class FrozenDefinitionMismatch(ValueError):
    """An executable arm no longer equals its frozen specification binding."""


def _safe_yaml_load(raw: bytes) -> Mapping[str, Any]:
    """Parse safe YAML and reject duplicate mapping keys in either backend."""

    try:
        import yaml
    except ModuleNotFoundError:
        try:
            from ruamel.yaml import YAML
        except ModuleNotFoundError as exc:  # pragma: no cover - dependency failure
            raise FrozenSpecificationError(
                "a safe YAML implementation is required"
            ) from exc
        parser = YAML(typ="safe")
        parser.allow_duplicate_keys = False
        try:
            document = parser.load(raw.decode("utf-8"))
        except Exception as exc:
            raise FrozenSpecificationError("safe YAML parsing failed") from exc
    else:
        class _UniqueSafeLoader(yaml.SafeLoader):
            pass

        def construct_unique_mapping(
            loader: Any,
            node: Any,
            deep: bool = False,
        ) -> dict[Any, Any]:
            loader.flatten_mapping(node)
            result: dict[Any, Any] = {}
            for key_node, value_node in node.value:
                key = loader.construct_object(key_node, deep=deep)
                try:
                    duplicate = key in result
                except TypeError as exc:
                    raise FrozenSpecificationError(
                        "YAML mapping keys must be hashable"
                    ) from exc
                if duplicate:
                    raise FrozenSpecificationError(
                        f"duplicate YAML mapping key {key!r}"
                    )
                result[key] = loader.construct_object(value_node, deep=deep)
            return result

        _UniqueSafeLoader.add_constructor(
            yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
            construct_unique_mapping,
        )
        try:
            document = yaml.load(raw.decode("utf-8"), Loader=_UniqueSafeLoader)
        except FrozenSpecificationError:
            raise
        except Exception as exc:
            raise FrozenSpecificationError("safe YAML parsing failed") from exc

    if type(document) is not dict:
        raise FrozenSpecificationError("the frozen YAML root must be a mapping")
    return document


def _freeze_tree(value: Any, *, path: str = "root") -> Any:
    if type(value) is dict:
        frozen: dict[str, Any] = {}
        for key, item in value.items():
            if type(key) is not str or not key:
                raise FrozenSpecificationError(
                    f"{path} contains a non-string or empty mapping key"
                )
            frozen[key] = _freeze_tree(item, path=f"{path}.{key}")
        return MappingProxyType(frozen)
    if type(value) is list:
        return tuple(
            _freeze_tree(item, path=f"{path}[{index}]")
            for index, item in enumerate(value)
        )
    if value is None or type(value) in {str, int, float, bool}:
        if type(value) is float and not math.isfinite(value):
            raise FrozenSpecificationError(f"{path} must not contain NaN or infinity")
        return value
    raise FrozenSpecificationError(
        f"{path} contains unsupported YAML value type {type(value).__name__}"
    )


def _mapping(value: Any, *, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FrozenSpecificationError(f"{name} must be a mapping")
    return value


def _sequence(value: Any, *, name: str) -> tuple[Any, ...]:
    if not isinstance(value, tuple):
        raise FrozenSpecificationError(f"{name} must be a frozen sequence")
    return value


def _string(value: Any, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise FrozenSpecificationError(f"{name} must be a non-empty exact string")
    return value


def _real(value: Any, *, name: str) -> float:
    if type(value) not in {int, float}:
        raise FrozenSpecificationError(f"{name} must be a real scalar")
    result = float(value)
    if not math.isfinite(result):
        raise FrozenSpecificationError(f"{name} must be finite")
    return result


def _integer(value: Any, *, name: str) -> int:
    if type(value) is not int:
        raise FrozenSpecificationError(f"{name} must be an exact integer")
    return value


def _require(value: bool, message: str) -> None:
    if not value:
        raise FrozenSpecificationError(message)


@dataclass(frozen=True, slots=True)
class FrozenV8Specification:
    path: Path
    sha256: str
    analysis_contract_sha256: str
    document: Mapping[str, Any]


def _validate_document_scope(document: Mapping[str, Any]) -> None:
    domain = _mapping(document.get("domain_scope"), name="domain_scope")
    _require(
        domain.get("network_meaning") == "road_transportation_network_only",
        "network domain must remain road transportation only",
    )
    _require(
        domain.get("terminology")
        == "scientific_falsification_and_numerical_integrity_only",
        "domain terminology drifted",
    )
    excluded = set(_sequence(domain.get("excluded_subjects"), name="excluded_subjects"))
    _require(
        excluded
        == {
            "computer_networks",
            "computer_network_attacks",
            "vulnerability_exploitation",
            "penetration_testing",
        },
        "excluded non-road-network subjects drifted",
    )

    freeze = _mapping(document.get("freeze_governance"), name="freeze_governance")
    _require(
        freeze.get("provenance")
        == "development_derived_version_control_freeze_before_formal_replay",
        "freeze provenance drifted",
    )
    _require(freeze.get("external_preregistration") is False, "not preregistered")
    _require(
        freeze.get("claim_of_external_preregistration") is False,
        "external preregistration claim must remain false",
    )

    positioning = _mapping(
        document.get("scientific_positioning"),
        name="scientific_positioning",
    )
    _require(
        positioning.get("evidence_scope") == "software_model_falsification_only",
        "evidence scope drifted",
    )
    _require(positioning.get("time_basis") == "model_time_units", "time basis drifted")
    _require(
        positioning.get("seconds_per_model_time_unit") is None
        and positioning.get("duration_minutes") is None,
        "physical-time conversion must remain null",
    )
    calibration = _mapping(
        positioning.get("physical_calibration"),
        name="physical_calibration",
    )
    _require(calibration.get("status") == "BLOCKED", "physical calibration drifted")
    for field in (
        "empirical_cascade_claim_supported",
        "causal_intervention_claim_supported",
        "field_control_claim_supported",
        "nature_or_nature_subjournal_readiness_claim_supported",
    ):
        _require(positioning.get(field) is False, f"{field} must remain false")

    contract = _mapping(document.get("integrated_contract"), name="integrated_contract")
    _require(
        contract.get("simulation_start_time_model_time_units") == 0.0,
        "simulation start time must remain zero",
    )
    identity = _mapping(contract.get("movement_identity"), name="movement_identity")
    _require(
        identity.get("signal_movement_pair_fields")
        == ("incoming_link_id", "outgoing_link_id")
        and identity.get("node_binding_field") == "node_id",
        "movement identity binding drifted",
    )
    support = _mapping(
        contract.get("turning_ratio_support"),
        name="turning_ratio_support",
    )
    _require(
        support.get("covered_domain") == "beta_ij_strictly_greater_than_zero"
        and support.get("zero_beta_creates_integrated_identity") is False
        and support.get("zero_beta_creates_conflict_vertex") is False
        and support.get("zero_beta_creates_conflict_edge") is False,
        "positive-beta identity support drifted",
    )
    adapter = _mapping(
        contract.get("partial_fifo_capacity_adapter"),
        name="partial_fifo_capacity_adapter",
    )
    shared = _mapping(
        adapter.get("shared_output_requirements"),
        name="shared_output_requirements",
    )
    _require(
        adapter.get("supported_form") == "output_separable"
        and all(value is True for value in shared.values())
        and adapter.get("effective_factor_expression")
        == "effective_factor = signal_factor * incident_factor",
        "output-separable capacity binding drifted",
    )
    blocked = _mapping(
        adapter.get("general_input_specific_movement_capacity"),
        name="general_input_specific_movement_capacity",
    )
    _require(
        blocked.get("status") == "BLOCKED" and blocked.get("fail_closed") is True,
        "input-specific capacity must remain blocked",
    )

    cases = _sequence(document.get("counterexamples"), name="counterexamples")
    ids = tuple(_mapping(item, name="counterexample").get("case_id") for item in cases)
    _require(ids == (CF1_ID, CF2_ID, CF3_ID), "counterexample order or identity drifted")


def _plain_tree(value: Any) -> Any:
    if type(value) in _EXACT_MAPPING_TYPES:
        return {key: _plain_tree(item) for key, item in value.items()}
    if type(value) is tuple:
        return [_plain_tree(item) for item in value]
    return value


def _require_mapping_values(
    mapping: Mapping[str, Any],
    expected: Mapping[str, Any],
    *,
    name: str,
) -> None:
    for key, value in expected.items():
        _require(mapping.get(key) == value, f"{name}.{key} drifted")


def _require_boolean_fields(
    mapping: Mapping[str, Any],
    fields: tuple[str, ...],
    *,
    expected: bool,
    name: str,
) -> None:
    for field in fields:
        _require(mapping.get(field) is expected, f"{name}.{field} drifted")


def _validate_case_time(
    value: Any,
    *,
    common_dt: float,
    name: str,
    require_steps: bool,
) -> int | None:
    time = _mapping(value, name=name)
    _require_mapping_values(
        time,
        {
            "time_basis": "model_time_units",
            "start_time": 0.0,
            "seconds_per_model_time_unit": None,
            "duration_minutes": None,
            "dt": common_dt,
        },
        name=name,
    )
    if not require_steps:
        return None
    steps = _integer(time.get("step_count"), name=f"{name}.step_count")
    _require(steps > 0, f"{name}.step_count must be positive")
    return steps


def _validate_retention(
    value: Any,
    *,
    required_fields: tuple[str, ...],
    name: str,
) -> None:
    retention = _mapping(value, name=name)
    _require_boolean_fields(
        retention,
        required_fields,
        expected=True,
        name=name,
    )


def _validate_top_level_analysis_contract(
    document: Mapping[str, Any],
) -> float:
    _require_mapping_values(
        document,
        {
            "schema_version": "0.8.1",
            "document_id": "T1-INTEGRATED-FALSIFICATION-v8",
            "status": "DEVELOPMENT_FROZEN_BEFORE_FORMAL_REPLAY",
        },
        name="root",
    )
    freeze = _mapping(document.get("freeze_governance"), name="freeze_governance")
    _require_mapping_values(
        freeze,
        {
            "provenance": (
                "development_derived_version_control_freeze_before_formal_replay"
            ),
            "design_origin": "development_derived",
            "post_freeze_change_policy": (
                "any_design_change_requires_a_new_document_id_and_version_control_revision"
            ),
        },
        name="freeze_governance",
    )
    _require_boolean_fields(
        freeze,
        ("frozen_before_formal_replay", "version_control_is_freeze_mechanism"),
        expected=True,
        name="freeze_governance",
    )
    _require_boolean_fields(
        freeze,
        (
            "external_preregistration",
            "claim_of_external_preregistration",
            "result_values_recorded_in_this_specification",
        ),
        expected=False,
        name="freeze_governance",
    )
    outcome = _mapping(
        freeze.get("outcome_retention"),
        name="freeze_governance.outcome_retention",
    )
    _require_boolean_fields(
        outcome,
        (
            "retain_every_scheduled_run",
            "retain_null_results",
            "retain_nonreversals",
            "retain_direction_reversals",
            "retain_threshold_failures",
            "retain_execution_errors",
        ),
        expected=True,
        name="freeze_governance.outcome_retention",
    )
    _require(
        outcome.get("deletion_or_replacement_after_replay") is False,
        "post-replay deletion must remain forbidden",
    )
    positioning = _mapping(
        document.get("scientific_positioning"),
        name="scientific_positioning",
    )
    _require_mapping_values(
        positioning,
        {
            "evidence_scope": "software_model_falsification_only",
            "time_basis": "model_time_units",
            "seconds_per_model_time_unit": None,
            "duration_minutes": None,
        },
        name="scientific_positioning",
    )
    calibration = _mapping(
        positioning.get("physical_calibration"),
        name="physical_calibration",
    )
    _require_mapping_values(
        calibration,
        {
            "status": "BLOCKED",
            "calibrated_parameters_available": False,
            "calibrated_physical_duration_available": False,
        },
        name="physical_calibration",
    )
    _require_boolean_fields(
        positioning,
        (
            "empirical_cascade_claim_supported",
            "causal_intervention_claim_supported",
            "field_control_claim_supported",
            "nature_or_nature_subjournal_readiness_claim_supported",
        ),
        expected=False,
        name="scientific_positioning",
    )
    model = _mapping(
        document.get("common_numerical_model"),
        name="common_numerical_model",
    )
    _require_mapping_values(
        model,
        {
            "model": "synchronous_conservative_cell_transmission_model",
            "commodity_count": 1,
            "time_step_model_time_units": 0.1,
            "cfl_value": 0.4,
            "cfl_maximum": 1.0,
            "boundary_values_are_flow_rates": True,
            "unqualified_boundary_scalar_profile": "constant_over_all_steps",
            "unqualified_signal_or_incident_scalar_profile": (
                "constant_over_all_steps"
            ),
        },
        name="common_numerical_model",
    )
    fd = _mapping(model.get("fundamental_diagram"), name="fundamental_diagram")
    _require_mapping_values(
        fd,
        {
            "type": "triangular",
            "free_flow_speed": 1.0,
            "congestion_wave_speed": 1.0,
            "jam_density": 200.0,
        },
        name="fundamental_diagram",
    )
    defaults = _mapping(model.get("link_defaults"), name="link_defaults")
    _require_mapping_values(
        defaults,
        {"length": 1.0, "number_of_cells": 4},
        name="link_defaults",
    )
    return _real(model.get("time_step_model_time_units"), name="common dt")

def _validate_integrated_analysis_contract(
    document: Mapping[str, Any],
) -> None:
    contract = _mapping(document.get("integrated_contract"), name="integrated_contract")
    _require_mapping_values(
        contract,
        {
            "simulation_start_time_model_time_units": 0.0,
            "time_intervals": "left_closed_right_open",
            "synchronous_update": (
                "all_links_boundaries_nodes_signals_and_incidents_use_the_same_pre_step_state"
            ),
        },
        name="integrated_contract",
    )
    identity = _mapping(contract.get("movement_identity"), name="movement_identity")
    _require_mapping_values(
        identity,
        {
            "signal_movement_type": "SignalMovement",
            "signal_movement_representation": "ordered_pair",
            "signal_movement_pair_fields": (
                "incoming_link_id",
                "outgoing_link_id",
            ),
            "node_binding_field": "node_id",
            "integrated_key_order": (
                "node_id",
                "incoming_link_id",
                "outgoing_link_id",
            ),
            "exact_topology_match_required": True,
        },
        name="movement_identity",
    )
    support = _mapping(
        contract.get("turning_ratio_support"),
        name="turning_ratio_support",
    )
    _require_mapping_values(
        support,
        {
            "covered_domain": "beta_ij_strictly_greater_than_zero",
            "positive_beta_creates_integrated_identity": True,
            "zero_beta_creates_integrated_identity": False,
            "zero_beta_creates_conflict_vertex": False,
            "zero_beta_creates_conflict_edge": False,
            "zero_beta_movement_must_be_omitted": True,
        },
        name="turning_ratio_support",
    )
    adapter = _mapping(
        contract.get("partial_fifo_capacity_adapter"),
        name="partial_fifo_capacity_adapter",
    )
    _require_mapping_values(
        adapter,
        {
            "supported_form": "output_separable",
            "factor_indexing": "outgoing_link_id",
            "signal_factor_domain": (0.0, 1.0),
            "incident_factor_domain": (0.0, 1.0),
            "effective_factor_expression": (
                "effective_factor = signal_factor * incident_factor"
            ),
            "clipping_allowed": False,
        },
        name="partial_fifo_capacity_adapter",
    )
    shared = _mapping(
        adapter.get("shared_output_requirements"),
        name="shared_output_requirements",
    )
    _require_boolean_fields(
        shared,
        (
            "phase_signature_equal_across_positive_beta_inputs",
            "signal_factor_equal_across_positive_beta_inputs_at_every_step",
            "incident_factor_equal_across_positive_beta_inputs_at_every_step",
        ),
        expected=True,
        name="shared_output_requirements",
    )
    blocked = _mapping(
        adapter.get("general_input_specific_movement_capacity"),
        name="general_input_specific_movement_capacity",
    )
    _require_mapping_values(
        blocked,
        {"status": "BLOCKED", "fail_closed": True},
        name="general_input_specific_movement_capacity",
    )
    safety = _mapping(contract.get("signal_safety"), name="signal_safety")
    _require_mapping_values(
        safety,
        {
            "conflict_graph_type": "undirected_irreflexive",
            "canonical_conflict_audit_uses_integrated_keys": True,
            "positive_capacity_definition": (
                "effective_factor_strictly_greater_than_zero"
            ),
            "safe_phase_requirement": (
                "no_canonical_conflict_edge_has_two_positive_capacity_endpoints"
            ),
            "positive_movement_cycle_definition": (
                "horizon_union_of_positive_beta_movements_with_effective_factor_"
                "positive_in_at_least_one_step"
            ),
            "positive_capacity_cycle_event_steps_required": True,
        },
        name="signal_safety",
    )


def _validate_reporting_analysis_contract(
    document: Mapping[str, Any],
) -> None:
    reporting = _mapping(
        document.get("required_reporting_and_validation"),
        name="required_reporting_and_validation",
    )
    _require(
        reporting.get("profile_id") == "full_boundary_mass_and_movement_replay_v8",
        "reporting profile drifted",
    )
    boundaries = _mapping(
        reporting.get("full_external_boundary_reporting"),
        name="full_external_boundary_reporting",
    )
    _require_mapping_values(
        boundaries,
        {
            "required": True,
            "granularity": "every_external_link_every_step",
            "aggregate_only_reporting_is_sufficient": False,
        },
        name="full_external_boundary_reporting",
    )
    _require(
        tuple(boundaries.get("external_source_fields", ()))
        == (
            "link_id",
            "step_index",
            "time_start_model_time_units",
            "time_end_model_time_units",
            "configured_source_demand_rate",
            "source_link_receiving_rate",
            "realized_admitted_rate",
            "realized_admitted_mass",
            "cumulative_admitted_mass",
        ),
        "external source reporting fields drifted",
    )
    _require(
        tuple(boundaries.get("external_sink_fields", ()))
        == (
            "link_id",
            "step_index",
            "time_start_model_time_units",
            "time_end_model_time_units",
            "configured_sink_supply_rate",
            "sink_link_sending_rate",
            "realized_discharged_rate",
            "realized_discharged_mass",
            "cumulative_discharged_mass",
        ),
        "external sink reporting fields drifted",
    )
    state = _mapping(
        reporting.get("state_and_control_reporting"),
        name="state_and_control_reporting",
    )
    expected_state_fields = {
        "all_link_density_states",
        "all_link_internal_interface_flows",
        "all_node_movement_flows",
        "all_signal_states_and_phases",
        "all_signal_factors",
        "all_incident_factors",
        "all_effective_factors",
        "all_transition_witnesses",
        "canonical_report_content_sha256",
    }
    _require(
        set(state) == expected_state_fields
        and all(state[field] is True for field in expected_state_fields),
        "state/control reporting contract drifted",
    )
    closure = _mapping(reporting.get("mass_closure"), name="mass_closure")
    _require_mapping_values(
        closure,
        {
            "required_for_every_step": True,
            "required_cumulatively": True,
            "equation": (
                "final_mass = initial_mass + cumulative_external_inflow_mass "
                "- cumulative_external_outflow_mass"
            ),
            "internal_transfers_cancel": True,
            "absolute_tolerance_model_mass": 1.0e-12,
            "relative_tolerance": 1.0e-12,
            "nonfinite_count_max": 0,
        },
        name="mass_closure",
    )
    hard = _mapping(reporting.get("hard_constraints"), name="hard_constraints")
    expected_hard = {
        "negative_flow_count_max",
        "demand_excess_count_max",
        "supply_excess_count_max",
        "density_below_zero_count_max",
        "density_above_jam_count_max",
        "factor_out_of_range_count_max",
    }
    _require(
        set(hard) == expected_hard
        and all(type(hard[field]) is int and hard[field] == 0 for field in expected_hard),
        "hard-constraint maxima must remain exact integer zeros",
    )
    _validate_retention(
        reporting.get("retention_profile"),
        required_fields=(
            "retain_raw_and_derived_outputs",
            "retain_null_results",
            "retain_nonreversals",
            "retain_direction_reversals",
            "retain_hard_failures",
            "retain_execution_errors",
        ),
        name="retention_profile",
    )

def _validate_cf1_analysis_contract(
    case: Mapping[str, Any],
    *,
    common_dt: float,
    reporting_profile: str,
) -> None:
    _require_mapping_values(
        case,
        {
            "case_id": CF1_ID,
            "role": "software_model_counterexample",
            "external_preregistration": False,
            "reporting_profile": reporting_profile,
        },
        name="CF1",
    )
    steps = _validate_case_time(
        case.get("time_metadata"),
        common_dt=common_dt,
        name="CF1 time_metadata",
        require_steps=True,
    )
    _require(steps == 4, "CF1 step count drifted")
    variants = tuple(
        _mapping(item, name="CF1 variant")
        for item in case.get("paired_variants", ())
    )
    _require(
        tuple(item.get("variant_id") for item in variants)
        == ("full_cross_fifo", "lane_specific_partial_fifo")
        and all(
            item.get("eta_indexing")
            == "eta[input][blocking_output][affected_output]"
            for item in variants
        ),
        "CF1 variant order or eta indexing drifted",
    )
    mutation = _mapping(case.get("unique_mutation"), name="CF1 unique_mutation")
    _require_mapping_values(
        mutation,
        {
            "comparison_order": (
                "full_cross_fifo",
                "lane_specific_partial_fifo",
            ),
            "mutated_field": "mutual_restriction_intervals",
            "before": "every_diagonal_and_off_diagonal_interval_equals_[0,1]",
            "after": (
                "diagonal_intervals_equal_[0,1]_and_off_diagonal_intervals_equal_[0,0]"
            ),
            "all_other_topology_state_boundary_signal_incident_and_solver_fields_identical": True,
        },
        name="CF1 unique_mutation",
    )
    endpoint = _mapping(case.get("endpoint"), name="CF1 endpoint")
    _require_mapping_values(
        endpoint,
        {
            "name": "unblocked_movement_cumulative_mass",
            "formula_id": "partial_movement_cumulative_mass_v1",
            "movement_id": "free_movement",
            "formula": (
                "sum_over_step_index(dt * node_movement_flow_rate"
                "[junction,incoming,free_exit])"
            ),
            "unit": "model_mass_units",
            "contrast": "lane_specific_partial_fifo - full_cross_fifo",
            "expected_direction": (
                "lane_specific_partial_fifo > full_cross_fifo"
            ),
            "success_rule": (
                "contrast_strictly_greater_than_5_model_mass_units"
            ),
            "observed_value_in_freeze": False,
        },
        name="CF1 endpoint",
    )
    _require(
        _real(endpoint.get("sesoi_model_mass"), name="CF1 SESOI") == 5.0,
        "CF1 SESOI drifted",
    )
    _validate_retention(
        case.get("retention"),
        required_fields=(
            "retain_null_result",
            "retain_nonreversal",
            "retain_opposite_direction",
        ),
        name="CF1 retention",
    )


def _validate_cf2_analysis_contract(
    case: Mapping[str, Any],
    *,
    common_dt: float,
    reporting_profile: str,
) -> None:
    _require_mapping_values(
        case,
        {
            "case_id": CF2_ID,
            "role": "unsafe_negative_control_software_model_counterexample",
            "external_preregistration": False,
            "reporting_profile": reporting_profile,
        },
        name="CF2",
    )
    steps = _validate_case_time(
        case.get("time_metadata"),
        common_dt=common_dt,
        name="CF2 time_metadata",
        require_steps=True,
    )
    _require(steps == 40, "CF2 step count drifted")
    graph = _mapping(
        case.get("canonical_conflict_graph"),
        name="CF2 canonical_conflict_graph",
    )
    _require_mapping_values(
        graph,
        {
            "vertex_order": ("movement_0", "movement_1"),
            "edges": (("movement_0", "movement_1"),),
        },
        name="CF2 canonical_conflict_graph",
    )
    derivation = _mapping(
        case.get("deterministic_phase_derivation"),
        name="CF2 deterministic_phase_derivation",
    )
    _require_mapping_values(
        derivation,
        {
            "algorithm": "all_maximal_independent_sets",
            "ordering": "lexicographic_by_movement_id_sequence",
            "requested_movement_resolution": (
                "first_derived_phase_containing_requested_movement"
            ),
            "initial_phase_resolution": (
                "first_derived_phase_containing_movement_0"
            ),
        },
        name="CF2 deterministic_phase_derivation",
    )
    variants = tuple(
        _mapping(item, name="CF2 variant")
        for item in case.get("paired_variants", ())
    )
    _require(
        tuple(item.get("variant_id") for item in variants)
        == (
            "canonical_safe_alternating",
            "exact_edge_omission_joint_phase_negative_control",
        ),
        "CF2 variant order drifted",
    )
    _require(
        variants[0].get("execution_conflict_edges") == graph.get("edges")
        and variants[1].get("execution_conflict_edges") == (),
        "CF2 execution graphs are not the exact canonical-edge deletion",
    )
    _require(
        variants[0].get("safety_role") == "eligible_safe_reference_only"
        and variants[1].get("safety_role")
        == "permanently_ineligible_negative_control"
        and variants[1].get("candidate_controller_eligible") is False,
        "CF2 safety roles drifted",
    )
    mutation = _mapping(case.get("unique_mutation"), name="CF2 unique_mutation")
    _require_mapping_values(
        mutation,
        {
            "comparison_order": (
                "canonical_safe_alternating",
                "exact_edge_omission_joint_phase_negative_control",
            ),
            "mutated_field": "execution_conflict_edges",
            "exact_removed_edges": graph.get("edges"),
            "phase_sets_are_deterministically_derived_from_each_execution_graph": True,
            "requests_are_identical_before_phase_resolution": True,
            "all_other_topology_state_boundary_incident_timing_and_solver_fields_identical": True,
        },
        name="CF2 unique_mutation",
    )
    audit = _mapping(case.get("canonical_graph_audit"), name="CF2 audit")
    _require_mapping_values(
        audit,
        {
            "audit_graph": "canonical_conflict_graph",
            "audit_execution_graph_instead": False,
            "positive_capacity_condition": "effective_factor > 0",
            "canonical_safe_conflicting_positive_capacity_events_max": 0,
            "negative_control_conflicting_positive_capacity_events_min": 1,
            "must_detect_negative_control_violation": True,
        },
        name="CF2 audit",
    )

def _validate_cf2_endpoint_and_retention(case: Mapping[str, Any]) -> None:
    endpoint = _mapping(case.get("endpoint"), name="CF2 endpoint")
    _require_mapping_values(
        endpoint,
        {
            "name": "total_node_discharge_cumulative_mass",
            "formula_id": (
                "partial_node_total_positive_beta_discharge_cumulative_mass_v1"
            ),
            "formula": (
                "sum_over_step_index_and_positive_beta_movements"
                "(dt * node_movement_flow_rate[junction,movement])"
            ),
            "unit": "model_mass_units",
            "contrast": (
                "exact_edge_omission_joint_phase_negative_control "
                "- canonical_safe_alternating"
            ),
            "expected_direction": (
                "exact_edge_omission_joint_phase_negative_control "
                "> canonical_safe_alternating"
            ),
            "success_rule": (
                "contrast_strictly_greater_than_10_model_mass_units_"
                "and_canonical_audit_detects_conflict"
            ),
            "observed_value_in_freeze": False,
        },
        name="CF2 endpoint",
    )
    _require(
        _real(endpoint.get("sesoi_model_mass"), name="CF2 SESOI") == 10.0,
        "CF2 SESOI drifted",
    )
    interpretation = _mapping(case.get("interpretation"), name="CF2 interpretation")
    _require_mapping_values(
        interpretation,
        {
            "comparator_is_candidate_controller": False,
            "comparator_role": "unsafe_negative_control_only",
            "improvement_is_admissible_control_evidence": False,
        },
        name="CF2 interpretation",
    )
    _validate_retention(
        case.get("retention"),
        required_fields=(
            "retain_null_result",
            "retain_nonreversal",
            "retain_opposite_direction",
            "retain_every_canonical_conflict_event",
        ),
        name="CF2 retention",
    )


def _validate_cf3_analysis_contract(
    case: Mapping[str, Any],
    *,
    common_dt: float,
    reporting_profile: str,
) -> None:
    _require_mapping_values(
        case,
        {
            "case_id": CF3_ID,
            "role": "software_model_topology_by_policy_counterexample",
            "external_preregistration": False,
            "reporting_profile": reporting_profile,
        },
        name="CF3",
    )
    _validate_case_time(
        case.get("common_time_metadata"),
        common_dt=common_dt,
        name="CF3 common_time_metadata",
        require_steps=False,
    )
    common_links = _mapping(case.get("common_links"), name="CF3 common_links")
    _require_mapping_values(
        common_links,
        {
            "link_order": ("source", "trunk", "branch", "primary_sink"),
            "initial_density_value": 0.0,
            "initial_density_profile": "uniform_on_every_link",
        },
        name="CF3 common_links",
    )
    common_partial = _mapping(
        case.get("common_partial_node"),
        name="CF3 common_partial_node",
    )
    _require_mapping_values(
        common_partial,
        {
            "node_id": "b",
            "node_type": "mutual_restriction_partial_fifo",
            "incoming_link_order": ("trunk",),
            "outgoing_link_order": ("branch", "primary_sink"),
            "input_priorities": (1.0,),
            "turning_ratio_parameterization": "[beta_branch, 1 - beta_branch]",
            "primary_beta_branch": 0.8,
            "primary_turning_ratio_matrix": ((0.8, 0.2),),
        },
        name="CF3 common_partial_node",
    )
    signal = _mapping(case.get("signal"), name="CF3 signal")
    factors = _mapping(signal.get("signal_factors"), name="CF3 signal_factors")
    _require(
        set(factors) == {"branch_movement", "primary_sink_movement"}
        and all(
            _real(value, name="CF3 signal factor") == 1.0
            for value in factors.values()
        ),
        "CF3 signal-factor keyset or values drifted",
    )
    topologies = tuple(
        _mapping(item, name="CF3 topology")
        for item in case.get("topology_levels", ())
    )
    _require(
        tuple(item.get("topology_id") for item in topologies) == ("DAG", "CYCLE"),
        "CF3 topology levels drifted",
    )
    edit = _mapping(case.get("exact_cycle_to_dag_edit"), name="CF3 exact edit")
    changes = tuple(
        _mapping(item, name="CF3 topology edit")
        for item in edit.get("changes", ())
    )
    _require(
        edit.get("edit_role")
        == "frozen_topology_factor_not_a_post_replay_mutation"
        and tuple(
            (item.get("path"), item.get("cycle_value"), item.get("dag_value"))
            for item in changes
        )
        == (
            ("links[branch].downstream_node_id", "a", None),
            (
                "nodes[a]",
                "priority_merge_(source+branch)->trunk_with_priorities_(1,5)",
                "one_to_one_source->trunk",
            ),
        )
        and edit.get("dag_branch_is_explicit_external_sink") is True
        and edit.get("no_other_topology_or_parameter_change") is True,
        "CF3 exact topology edit drifted",
    )

def _validate_cf3_policy_and_endpoint_contract(case: Mapping[str, Any]) -> None:
    policies = tuple(
        _mapping(item, name="CF3 policy")
        for item in case.get("policy_levels", ())
    )
    _require(
        tuple(item.get("policy_id") for item in policies)
        == ("baseline_branch_closed", "candidate_branch_open"),
        "CF3 policy levels drifted",
    )
    baseline = dict(
        _mapping(policies[0].get("incident_factors"), name="baseline factors")
    )
    candidate = dict(
        _mapping(policies[1].get("incident_factors"), name="candidate factors")
    )
    _require(
        baseline == {"branch_movement": 0.0, "primary_sink_movement": 1.0}
        and candidate
        == {"branch_movement": 1.0, "primary_sink_movement": 1.0},
        "CF3 policy factor mutation drifted",
    )
    mutation = _mapping(
        case.get("unique_policy_mutation_within_each_topology"),
        name="CF3 policy mutation",
    )
    _require_mapping_values(
        mutation,
        {
            "comparison_order": (
                "baseline_branch_closed",
                "candidate_branch_open",
            ),
            "mutated_field": "incident_factors[branch_movement]",
            "before": 0.0,
            "after": 1.0,
            (
                "all_other_topology_state_boundary_signal_turning_and_solver_"
                "fields_identical_within_topology"
            ): True,
        },
        name="CF3 policy mutation",
    )
    primary = _mapping(case.get("primary_four_arm_design"), name="CF3 primary")
    _require_mapping_values(
        primary,
        {"beta_branch": 0.8, "step_count": 40},
        name="CF3 primary",
    )
    common_partial = _mapping(
        case.get("common_partial_node"),
        name="CF3 common_partial_node",
    )
    beta = _real(primary.get("beta_branch"), name="CF3 primary beta")
    primary_matrix = tuple(
        tuple(row) for row in common_partial.get("primary_turning_ratio_matrix", ())
    )
    _require(
        common_partial.get("primary_beta_branch") == beta
        and primary_matrix == ((0.8, 0.2),)
        and primary_matrix[0][0] == beta
        and math.fsum(primary_matrix[0]) == 1.0,
        "CF3 duplicate primary beta declarations disagree",
    )
    required = tuple(
        _mapping(item, name="CF3 required arm")
        for item in primary.get("required_arms", ())
    )
    observed = tuple(
        (item.get("arm_id"), item.get("topology_id"), item.get("policy_id"))
        for item in required
    )
    _require(
        observed
        == (
            ("DAG_baseline", "DAG", "baseline_branch_closed"),
            ("DAG_candidate", "DAG", "candidate_branch_open"),
            ("CYCLE_baseline", "CYCLE", "baseline_branch_closed"),
            ("CYCLE_candidate", "CYCLE", "candidate_branch_open"),
        ),
        "CF3 primary factorial arms drifted",
    )
    endpoint = _mapping(case.get("endpoint"), name="CF3 endpoint")
    pattern = _mapping(
        endpoint.get("primary_expected_pattern"),
        name="CF3 primary expected pattern",
    )
    _require_mapping_values(
        endpoint,
        {
            "name": "common_external_source_admitted_cumulative_mass",
            "formula_id": "external_source_admitted_cumulative_mass_v1",
            "source_link_id": "source",
            "formula": (
                "sum_over_step_index(dt * "
                "realized_external_source_admitted_rate[source])"
            ),
            "unit": "model_mass_units",
            "delta_definition": (
                "Delta_topology = endpoint(candidate_branch_open, topology) "
                "- endpoint(baseline_branch_closed, topology)"
            ),
            "sesoi_model_mass": 5.0,
            "observed_values_in_freeze": False,
        },
        name="CF3 endpoint",
    )
    _require_mapping_values(
        pattern,
        {"DAG": "Delta_DAG > 5", "CYCLE": "Delta_CYCLE < -5"},
        name="CF3 primary expected pattern",
    )
    robustness = _mapping(case.get("robustness_grid"), name="CF3 robustness")
    _require(
        robustness.get("full_topology_by_policy_factorial_required") is True
        and robustness.get("same_sign_and_sesoi_as_primary_required") is True,
        "CF3 robustness contract drifted",
    )
    rules = _mapping(
        robustness.get("required_rule_for_every_scenario"),
        name="CF3 robustness rules",
    )
    _require_mapping_values(
        rules,
        {"DAG": "Delta_DAG > 5", "CYCLE": "Delta_CYCLE < -5"},
        name="CF3 robustness rules",
    )
    scenarios = tuple(
        _mapping(item, name="CF3 robustness scenario")
        for item in robustness.get("scenarios", ())
    )
    _require(len(scenarios) == 5, "CF3 robustness scenario count drifted")
    ids: list[str] = []
    for item in scenarios:
        scenario_id = _string(item.get("scenario_id"), name="scenario_id")
        beta_branch = _real(item.get("beta_branch"), name="beta_branch")
        beta_sink = _real(item.get("beta_primary_sink"), name="beta_primary_sink")
        steps = _integer(item.get("step_count"), name="scenario steps")
        _require(
            0.0 < beta_branch < 1.0
            and beta_branch + beta_sink == 1.0
            and steps in {40, 45},
            "CF3 robustness coordinate drifted",
        )
        ids.append(scenario_id)
    _require(len(set(ids)) == 5, "CF3 robustness scenario ids drifted")
    _validate_retention(
        case.get("retention"),
        required_fields=(
            "retain_all_four_primary_arms",
            "retain_all_four_arms_for_every_robustness_scenario",
            "retain_null_result",
            "retain_nonreversal",
            "retain_opposite_direction",
            "retain_sesoi_failure",
        ),
        name="CF3 retention",
    )


def _validate_formal_replay_analysis_contract(
    document: Mapping[str, Any],
) -> None:
    formal = _mapping(document.get("formal_replay_contract"), name="formal replay")
    _require_boolean_fields(
        formal,
        (
            "replay_may_begin_only_after_version_control_freeze",
            "formal_replay_must_record_specification_revision",
            "formal_replay_must_record_source_revision",
            "formal_replay_must_record_environment_lock",
            "formal_replay_must_emit_all_scheduled_runs",
            "formal_replay_must_record_report_content_sha256",
            "formal_replay_must_not_overwrite_the_freeze",
        ),
        expected=True,
        name="formal_replay_contract",
    )
    _require_boolean_fields(
        formal,
        (
            "selective_reporting_allowed",
            "passing_all_counterexamples_changes_physical_calibration_status",
            "passing_all_counterexamples_supports_empirical_or_causal_claims",
        ),
        expected=False,
        name="formal_replay_contract",
    )
    _require(
        formal.get("fixed_case_order") == (CF1_ID, CF2_ID, CF3_ID),
        "formal replay case order drifted",
    )


def _analysis_contract_payload(document: Mapping[str, Any]) -> Mapping[str, Any]:
    common_dt = _validate_top_level_analysis_contract(document)
    _validate_integrated_analysis_contract(document)
    _validate_reporting_analysis_contract(document)
    cases = _sequence(document.get("counterexamples"), name="counterexamples")
    case_rows = tuple(_mapping(item, name="counterexample") for item in cases)
    _require(
        tuple(row.get("case_id") for row in case_rows)
        == (CF1_ID, CF2_ID, CF3_ID),
        "counterexample order or identity drifted",
    )
    reporting = _mapping(
        document.get("required_reporting_and_validation"),
        name="required_reporting_and_validation",
    )
    profile = _string(reporting.get("profile_id"), name="reporting profile")
    _validate_cf1_analysis_contract(
        case_rows[0],
        common_dt=common_dt,
        reporting_profile=profile,
    )
    _validate_cf2_analysis_contract(
        case_rows[1],
        common_dt=common_dt,
        reporting_profile=profile,
    )
    _validate_cf2_endpoint_and_retention(case_rows[1])
    _validate_cf3_analysis_contract(
        case_rows[2],
        common_dt=common_dt,
        reporting_profile=profile,
    )
    _validate_cf3_policy_and_endpoint_contract(case_rows[2])
    _validate_formal_replay_analysis_contract(document)
    # Conservative semantic fingerprint: every normalized frozen value is
    # covered, while executable cross-field claims above also fail closed.
    return _plain_tree(document)

def load_frozen_v8_specification(
    path: str | Path = FROZEN_V8_SPEC_PATH,
) -> FrozenV8Specification:
    resolved = Path(path).resolve()
    raw = resolved.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != FROZEN_V8_SPEC_SHA256:
        raise FrozenSpecificationError(
            "v8 specification SHA-256 differs from the version-control freeze"
        )
    document = _freeze_tree(_safe_yaml_load(raw))
    _validate_document_scope(document)
    analysis_payload = _analysis_contract_payload(document)
    analysis_digest = _json_sha256(analysis_payload)
    if analysis_digest != FROZEN_V8_ANALYSIS_CONTRACT_SHA256:
        raise FrozenSpecificationError(
            "v8 analysis-contract SHA-256 differs from the semantic freeze"
        )
    return FrozenV8Specification(
        resolved,
        digest,
        analysis_digest,
        document,
    )


def _readonly_array(values: Any) -> NDArray[np.float64]:
    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    return np.frombuffer(contiguous.tobytes(), dtype=np.float64).reshape(contiguous.shape)


def _freeze_initial_densities(
    values: Mapping[str, Any],
) -> Mapping[str, NDArray[np.float64]]:
    if type(values) not in _EXACT_MAPPING_TYPES:
        raise TypeError("initial_densities must be an exact dict or mappingproxy")
    frozen: dict[str, NDArray[np.float64]] = {}
    for key, value in values.items():
        if type(key) is not str or not key or key != key.strip():
            raise TypeError("initial density keys must be non-empty exact strings")
        array = _readonly_array(value)
        if not np.all(np.isfinite(array)) or np.any(array < 0.0):
            raise ValueError("initial densities must be finite and non-negative")
        frozen[key] = array
    return MappingProxyType(frozen)


def _revalidate_exact_movement(
    movement: object,
    *,
    name: str,
) -> SignalMovement:
    if type(movement) is not SignalMovement:
        raise TypeError(f"{name} must be an exact SignalMovement")
    SignalMovement.__post_init__(movement)
    return movement


@dataclass(frozen=True, slots=True)
class FrozenArmDefinition:
    case_id: str
    arm_id: str
    network: SynchronousNetworkCTM
    initial_densities: Mapping[str, NDArray[np.float64]]
    plans: tuple[NetworkSignalPlan, ...]
    endpoint_kind: str
    endpoint_node_id: str | None
    endpoint_movement: SignalMovement | None
    canonical_conflicts: tuple[tuple[SignalMovement, SignalMovement], ...]
    coordinates: Mapping[str, str | float | int | bool | None]
    specification_sha256: str
    analysis_contract_sha256: str
    definition_sha256: str

    def __post_init__(self) -> None:
        if type(self) is not FrozenArmDefinition:
            raise TypeError("arm must be an exact FrozenArmDefinition")
        if type(self.case_id) is not str or self.case_id not in {
            CF1_ID,
            CF2_ID,
            CF3_ID,
        }:
            raise ValueError("unknown frozen exact case_id")
        if type(self.arm_id) is not str or not self.arm_id:
            raise TypeError("arm_id must be a non-empty exact string")
        if type(self.network) is not SynchronousNetworkCTM:
            raise TypeError("network must be an exact SynchronousNetworkCTM")
        SynchronousNetworkCTM.__post_init__(self.network)
        if type(self.plans) is not tuple or not self.plans:
            raise ValueError("plans must be a non-empty exact tuple")
        if any(type(plan) is not NetworkSignalPlan for plan in self.plans):
            raise TypeError("plans must contain exact NetworkSignalPlan values")
        for plan in self.plans:
            NetworkSignalPlan.__post_init__(plan)
        plan_by_node = {plan.node_id: plan for plan in self.plans}
        if len(plan_by_node) != len(self.plans):
            raise ValueError("plans must bind unique node ids")

        if type(self.endpoint_kind) is not str or self.endpoint_kind not in {
            "partial_movement_cumulative_mass",
            "partial_node_total_discharge_cumulative_mass",
            "external_source_admitted_cumulative_mass",
        }:
            raise ValueError("unsupported frozen exact endpoint kind")
        endpoint_node_id = self.endpoint_node_id
        if endpoint_node_id is not None and (
            type(endpoint_node_id) is not str
            or not endpoint_node_id
            or endpoint_node_id != endpoint_node_id.strip()
        ):
            raise TypeError("endpoint_node_id must be null or an exact identifier")
        endpoint_movement = self.endpoint_movement
        if endpoint_movement is not None:
            endpoint_movement = _revalidate_exact_movement(
                endpoint_movement,
                name="endpoint_movement",
            )
        if self.endpoint_kind == "partial_movement_cumulative_mass":
            if endpoint_node_id not in plan_by_node or endpoint_movement is None:
                raise ValueError("movement endpoint must bind one planned node")
            if endpoint_movement not in plan_by_node[endpoint_node_id].configuration.movements:
                raise ValueError("endpoint movement is absent from its planned node")
        elif self.endpoint_kind == "partial_node_total_discharge_cumulative_mass":
            if endpoint_node_id not in plan_by_node or endpoint_movement is not None:
                raise ValueError("node endpoint must bind one planned node only")
        elif endpoint_node_id is not None or endpoint_movement is not None:
            raise ValueError("external-source endpoint cannot bind a node movement")

        if type(self.canonical_conflicts) is not tuple:
            raise TypeError("canonical_conflicts must be an exact tuple")
        all_movements = {
            movement
            for plan in self.plans
            for movement in plan.configuration.movements
        }
        canonical_conflicts: list[tuple[SignalMovement, SignalMovement]] = []
        for index, edge in enumerate(self.canonical_conflicts):
            if type(edge) is not tuple or len(edge) != 2:
                raise TypeError(f"canonical_conflicts[{index}] must be an exact pair")
            left = _revalidate_exact_movement(
                edge[0],
                name=f"canonical_conflicts[{index}][0]",
            )
            right = _revalidate_exact_movement(
                edge[1],
                name=f"canonical_conflicts[{index}][1]",
            )
            if left == right or left not in all_movements or right not in all_movements:
                raise ValueError("canonical conflict must join two planned movements")
            canonical_conflicts.append((left, right))

        if self.specification_sha256 != FROZEN_V8_SPEC_SHA256:
            raise ValueError("arm specification SHA differs from the freeze")
        if (
            self.analysis_contract_sha256
            != FROZEN_V8_ANALYSIS_CONTRACT_SHA256
        ):
            raise ValueError("arm analysis-contract SHA differs from the freeze")
        if (
            type(self.definition_sha256) is not str
            or len(self.definition_sha256) != 64
            or any(ch not in "0123456789abcdef" for ch in self.definition_sha256)
        ):
            raise ValueError("definition_sha256 must be lowercase hexadecimal")
        frozen_initial = _freeze_initial_densities(self.initial_densities)
        if set(frozen_initial) != {link.link_id for link in self.network.links}:
            raise ValueError("initial densities must cover every network link exactly")
        if type(self.coordinates) not in _EXACT_MAPPING_TYPES:
            raise TypeError("coordinates must be an exact dict or mappingproxy")
        frozen_coordinates: dict[str, str | float | int | bool | None] = {}
        for key, value in self.coordinates.items():
            if type(key) is not str or not key or key != key.strip():
                raise TypeError("coordinate keys must be non-empty exact strings")
            if value is not None and type(value) not in {str, float, int, bool}:
                raise TypeError(f"coordinate[{key!r}] has an unsupported exact type")
            if type(value) is str and (not value or value != value.strip()):
                raise ValueError(f"coordinate[{key!r}] must be trimmed and non-empty")
            if type(value) is float and not math.isfinite(value):
                raise ValueError(f"coordinate[{key!r}] must be finite")
            frozen_coordinates[key] = value
        object.__setattr__(self, "initial_densities", frozen_initial)
        object.__setattr__(self, "endpoint_node_id", endpoint_node_id)
        object.__setattr__(self, "endpoint_movement", endpoint_movement)
        object.__setattr__(self, "canonical_conflicts", tuple(canonical_conflicts))
        object.__setattr__(
            self,
            "coordinates",
            MappingProxyType(frozen_coordinates),
        )

def _json_sha256(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _movement_payload(movement: SignalMovement) -> list[str]:
    return [movement.incoming_link_id, movement.outgoing_link_id]


def _arm_payload(arm: FrozenArmDefinition) -> dict[str, Any]:
    def factor_payload(value: object) -> float:
        if callable(value):
            raise FrozenDefinitionMismatch("frozen base definitions cannot contain callables")
        return float(value)

    return {
        "case_id": arm.case_id,
        "arm_id": arm.arm_id,
        "network": {
            "dt": arm.network.dt,
            "mass_balance_tolerance": arm.network.mass_balance_tolerance,
            "require_acyclic": arm.network.require_acyclic,
            "links": [
                {
                    "link_id": link.link_id,
                    "upstream_node_id": link.upstream_node,
                    "downstream_node_id": link.downstream_node,
                    "length": link.length,
                    "number_of_cells": link.n_cells,
                    "fd": [
                        link.fd.free_flow_speed,
                        link.fd.congestion_wave_speed,
                        link.fd.jam_density,
                    ],
                }
                for link in arm.network.links
            ],
            "nodes": [
                {
                    "node_id": node.node_id,
                    "node_type": node.node_type,
                    "incoming_links": list(node.incoming_links),
                    "outgoing_links": list(node.outgoing_links),
                    "turning_ratios": node.turning_ratios,
                    "priorities": node.priorities,
                    "movement_capacity_factors": [
                        factor_payload(value)
                        for value in node.movement_capacity_factors
                    ],
                    "mutual_restriction_intervals": (
                        None
                        if node.mutual_restriction_intervals is None
                        else np.asarray(node.mutual_restriction_intervals).tolist()
                    ),
                }
                for node in arm.network.junctions
            ],
            "source_demands": {
                key: factor_payload(value)
                for key, value in arm.network.source_demands.items()
            },
            "sink_supplies": {
                key: factor_payload(value)
                for key, value in arm.network.sink_supplies.items()
            },
        },
        "initial_densities": {
            key: np.asarray(value).tolist()
            for key, value in arm.initial_densities.items()
        },
        "plans": [
            {
                "node_id": plan.node_id,
                "movements": [
                    _movement_payload(movement)
                    for movement in plan.configuration.movements
                ],
                "phases": [
                    {
                        "phase_id": phase.phase_id,
                        "movements": [
                            _movement_payload(movement)
                            for movement in phase.movements
                        ],
                    }
                    for phase in plan.configuration.phases
                ],
                "conflicts": [
                    [_movement_payload(left), _movement_payload(right)]
                    for left, right in plan.configuration.conflicts
                ],
                "dt": plan.configuration.dt,
                "minimum_green": plan.configuration.minimum_green,
                "yellow": plan.configuration.yellow,
                "all_red": plan.configuration.all_red,
                "yellow_factor": plan.configuration.yellow_factor,
                "initial_phase_id": plan.initial_phase_id,
                "request_by_step": list(plan.request_by_step),
                "incident_factor_by_step": [
                    [row[movement] for movement in plan.configuration.movements]
                    for row in plan.incident_factor_by_step
                ],
            }
            for plan in arm.plans
        ],
        "endpoint": {
            "kind": arm.endpoint_kind,
            "node_id": arm.endpoint_node_id,
            "movement": (
                None
                if arm.endpoint_movement is None
                else _movement_payload(arm.endpoint_movement)
            ),
        },
        "canonical_conflicts": [
            [_movement_payload(left), _movement_payload(right)]
            for left, right in arm.canonical_conflicts
        ],
        "coordinates": dict(arm.coordinates),
        "specification_sha256": arm.specification_sha256,
        "analysis_contract_sha256": arm.analysis_contract_sha256,
    }


def _seal_arm(arm: FrozenArmDefinition) -> FrozenArmDefinition:
    return replace(arm, definition_sha256=_json_sha256(_arm_payload(arm)))


def _cases_by_id(document: Mapping[str, Any]) -> Mapping[str, Mapping[str, Any]]:
    cases = _sequence(document["counterexamples"], name="counterexamples")
    return MappingProxyType(
        {
            _string(case["case_id"], name="case_id"): _mapping(
                case,
                name="counterexample",
            )
            for case in cases
        }
    )


@dataclass(frozen=True, slots=True)
class _CommonModel:
    fd: TriangularFundamentalDiagram
    length: float
    number_of_cells: int
    dt: float
    mass_balance_tolerance: float


def _common_model(document: Mapping[str, Any]) -> _CommonModel:
    model = _mapping(document["common_numerical_model"], name="common_numerical_model")
    fd_spec = _mapping(model["fundamental_diagram"], name="fundamental_diagram")
    _require(fd_spec.get("type") == "triangular", "FD type drifted")
    fd = TriangularFundamentalDiagram(
        _real(fd_spec["free_flow_speed"], name="free_flow_speed"),
        _real(fd_spec["congestion_wave_speed"], name="congestion_wave_speed"),
        _real(fd_spec["jam_density"], name="jam_density"),
    )
    defaults = _mapping(model["link_defaults"], name="link_defaults")
    length = _real(defaults["length"], name="link length")
    number_of_cells = _integer(defaults["number_of_cells"], name="number_of_cells")
    dt = _real(model["time_step_model_time_units"], name="dt")
    declared_cfl = _real(model["cfl_value"], name="cfl_value")
    observed_cfl = cfl_number(fd, dt=dt, dx=length / number_of_cells)
    _require(observed_cfl == declared_cfl, "declared CFL is not exactly code-bound")
    reporting = _mapping(
        document["required_reporting_and_validation"],
        name="required_reporting_and_validation",
    )
    closure = _mapping(reporting["mass_closure"], name="mass_closure")
    tolerance = _real(
        closure["relative_tolerance"],
        name="mass relative tolerance",
    )
    _require(
        tolerance
        == _real(
            closure["absolute_tolerance_model_mass"],
            name="mass absolute tolerance",
        ),
        "the current network API requires equal frozen absolute/relative tolerances",
    )
    return _CommonModel(fd, length, number_of_cells, dt, tolerance)


def _links_from_topology(
    topology: Mapping[str, Any],
    common: _CommonModel,
) -> tuple[NetworkLink, ...]:
    order = tuple(topology["link_order"])
    rows = _sequence(topology["links"], name="topology.links")
    row_by_id = {
        _string(row["link_id"], name="link_id"): _mapping(row, name="link")
        for row in rows
    }
    _require(tuple(row_by_id) == order, "link rows must follow frozen link_order")
    return tuple(
        NetworkLink(
            link_id,
            common.fd,
            common.length,
            common.number_of_cells,
            row_by_id[link_id]["upstream_node_id"],
            row_by_id[link_id]["downstream_node_id"],
        )
        for link_id in order
    )


def _constant_boundaries(
    spec: Mapping[str, Any],
) -> tuple[dict[str, float], dict[str, float]]:
    source = _mapping(spec["source_demand_rate"], name="source_demand_rate")
    sink = _mapping(spec["sink_supply_rate"], name="sink_supply_rate")
    return (
        {key: _real(value, name=f"source[{key}]") for key, value in source.items()},
        {key: _real(value, name=f"sink[{key}]") for key, value in sink.items()},
    )


def _eta(value: Any, *, name: str) -> NDArray[np.float64]:
    result = np.asarray(value, dtype=np.float64)
    if result.shape != (1, 2, 2, 2):
        raise FrozenSpecificationError(f"{name} must have shape (1,2,2,2)")
    return result


def _partial_node(
    row: Mapping[str, Any],
    *,
    intervals: Any,
    turning_ratios: Any | None = None,
    priorities: Any | None = None,
) -> NetworkJunction:
    _require(
        row.get("node_type") == "mutual_restriction_partial_fifo",
        "partial node type drifted",
    )
    ratios = row.get("turning_ratio_matrix") if turning_ratios is None else turning_ratios
    priorities_value = row.get("input_priorities") if priorities is None else priorities
    return NetworkJunction(
        node_id=_string(row["node_id"], name="partial node id"),
        node_type="mutual_restriction_partial_fifo",
        incoming_links=tuple(row["incoming_link_order"]),
        outgoing_links=tuple(row["outgoing_link_order"]),
        turning_ratios=tuple(tuple(float(value) for value in line) for line in ratios),
        priorities=tuple(float(value) for value in priorities_value),
        mutual_restriction_intervals=_eta(intervals, name="mutual restriction intervals"),
    )


def _uniform_initial(
    links: Sequence[NetworkLink],
    density_spec: Mapping[str, Any],
) -> Mapping[str, NDArray[np.float64]]:
    result: dict[str, NDArray[np.float64]] = {}
    for link in links:
        profile = _mapping(density_spec[link.link_id], name=f"initial[{link.link_id}]")
        _require(
            profile.get("profile") == "uniform",
            "only frozen uniform profiles allowed",
        )
        result[link.link_id] = np.full(
            link.n_cells,
            _real(profile["value"], name=f"initial[{link.link_id}].value"),
        )
    return _freeze_initial_densities(result)


def _movement_registry(
    rows: Sequence[Any],
    node: NetworkJunction,
    *,
    beta_branch: float | None = None,
    beta_primary_sink: float | None = None,
) -> Mapping[str, SignalMovement]:
    ratios = np.asarray(node.turning_ratios, dtype=np.float64)
    registry: dict[str, SignalMovement] = {}
    for row_value in rows:
        row = _mapping(row_value, name="movement")
        movement_id = _string(row["movement_id"], name="movement_id")
        _require(row.get("node_id") == node.node_id, "movement node binding drifted")
        pair = tuple(row["signal_movement"])
        _require(len(pair) == 2, "SignalMovement must be an ordered pair")
        movement = SignalMovement(str(pair[0]), str(pair[1]))
        try:
            i = node.incoming_links.index(movement.incoming_link_id)
            j = node.outgoing_links.index(movement.outgoing_link_id)
        except ValueError as exc:
            raise FrozenSpecificationError("movement is not incident to its node") from exc
        if "beta" in row:
            beta = _real(row["beta"], name=f"{movement_id}.beta")
        else:
            expression = _string(row["beta_expression"], name="beta_expression")
            if beta_branch is None:
                raise FrozenSpecificationError("beta expression lacks beta_branch")
            if expression == "beta_branch":
                beta = beta_branch
            elif expression == "1 - beta_branch":
                if beta_primary_sink is None:
                    raise FrozenSpecificationError(
                        "beta expression lacks beta_primary_sink"
                    )
                beta = beta_primary_sink
            else:
                raise FrozenSpecificationError("unsupported frozen beta expression")
        _require(beta > 0.0, "zero-beta movements cannot create signal identity")
        _require(float(ratios[i, j]) == beta, "movement beta is not code-bound")
        if movement_id in registry:
            raise FrozenSpecificationError("duplicate movement_id")
        registry[movement_id] = movement
    positive = {
        SignalMovement(incoming, outgoing)
        for i, incoming in enumerate(node.incoming_links)
        for j, outgoing in enumerate(node.outgoing_links)
        if ratios[i, j] > 0.0
    }
    _require(
        set(registry.values()) == positive,
        "movement registry is not positive-beta support",
    )
    return MappingProxyType(registry)


def _edges(
    rows: Sequence[Any],
    movements: Mapping[str, SignalMovement],
) -> tuple[tuple[SignalMovement, SignalMovement], ...]:
    return tuple(
        (movements[str(pair[0])], movements[str(pair[1])])
        for pair in rows
    )


def _phases(
    rows: Sequence[Any],
    movements: Mapping[str, SignalMovement],
) -> tuple[SignalPhase, ...]:
    return tuple(
        SignalPhase(
            _string(row["phase_id"], name="phase_id"),
            tuple(movements[str(item)] for item in row["movement_ids"]),
        )
        for row_value in rows
        for row in (_mapping(row_value, name="phase"),)
    )


def _configuration(
    *,
    movement_registry: Mapping[str, SignalMovement],
    phase_rows: Sequence[Any],
    conflict_rows: Sequence[Any],
    timing: Mapping[str, Any],
    common: _CommonModel,
) -> SignalConfiguration:
    return SignalConfiguration(
        movements=tuple(movement_registry.values()),
        phases=_phases(phase_rows, movement_registry),
        conflicts=_edges(conflict_rows, movement_registry),
        dt=common.dt,
        minimum_green=_real(timing["minimum_green"], name="minimum_green"),
        yellow=_real(timing["yellow"], name="yellow"),
        all_red=_real(timing["all_red"], name="all_red"),
        yellow_factor=_real(
            timing["yellow_current_phase_factor"],
            name="yellow_current_phase_factor",
        ),
    )


def _constant_incident_rows(
    configuration: SignalConfiguration,
    movement_registry: Mapping[str, SignalMovement],
    factors: Mapping[str, Any],
    steps: int,
) -> tuple[Mapping[SignalMovement, float], ...]:
    row = {
        movement_registry[movement_id]: _real(
            value,
            name=f"incident[{movement_id}]",
        )
        for movement_id, value in factors.items()
    }
    _require(
        set(row) == set(configuration.movements),
        "incident factors must exactly cover positive-beta movements",
    )
    return tuple(dict(row) for _ in range(steps))


def _new_arm(
    *,
    case_id: str,
    arm_id: str,
    network: SynchronousNetworkCTM,
    initial_densities: Mapping[str, NDArray[np.float64]],
    plan: NetworkSignalPlan,
    endpoint_kind: str,
    endpoint_node_id: str | None,
    endpoint_movement: SignalMovement | None,
    canonical_conflicts: tuple[tuple[SignalMovement, SignalMovement], ...] = (),
    coordinates: Mapping[str, str | float | int | bool | None],
) -> FrozenArmDefinition:
    unsealed = FrozenArmDefinition(
        case_id=case_id,
        arm_id=arm_id,
        network=network,
        initial_densities=initial_densities,
        plans=(plan,),
        endpoint_kind=endpoint_kind,
        endpoint_node_id=endpoint_node_id,
        endpoint_movement=endpoint_movement,
        canonical_conflicts=canonical_conflicts,
        coordinates=coordinates,
        specification_sha256=FROZEN_V8_SPEC_SHA256,
        analysis_contract_sha256=FROZEN_V8_ANALYSIS_CONTRACT_SHA256,
        definition_sha256="0" * 64,
    )
    return _seal_arm(unsealed)


def _build_cf1(
    case: Mapping[str, Any],
    common: _CommonModel,
) -> tuple[FrozenArmDefinition, ...]:
    topology = _mapping(case["topology"], name="CF1 topology")
    links = _links_from_topology(topology, common)
    node_row = _mapping(tuple(topology["nodes"])[0], name="CF1 node")
    initial = _uniform_initial(
        links,
        _mapping(case["initial_density"], name="initial"),
    )
    sources, sinks = _constant_boundaries(
        _mapping(case["external_boundaries"], name="boundaries")
    )
    signal = _mapping(case["signal"], name="CF1 signal")
    steps = _integer(
        _mapping(case["time_metadata"], name="time_metadata")["step_count"],
        name="CF1 steps",
    )
    result: list[FrozenArmDefinition] = []
    for variant_value in case["paired_variants"]:
        variant = _mapping(variant_value, name="CF1 variant")
        node = _partial_node(
            node_row,
            intervals=variant["mutual_restriction_intervals"],
        )
        registry = _movement_registry(tuple(case["movements"]), node)
        configuration = _configuration(
            movement_registry=registry,
            phase_rows=tuple(signal["phases"]),
            conflict_rows=tuple(signal["canonical_conflict_edges"]),
            timing=signal,
            common=common,
        )
        initial_phase = _string(signal["initial_phase_id"], name="initial_phase_id")
        _require(tuple(signal["request_stream"]) == (), "CF1 request stream drifted")
        incident = _constant_incident_rows(
            configuration,
            registry,
            _mapping(case["incident_factors"], name="incident factors"),
            steps,
        )
        plan = NetworkSignalPlan(
            node.node_id,
            configuration,
            initial_phase,
            (None,) * steps,
            incident,
        )
        network = SynchronousNetworkCTM(
            links=links,
            junctions=(node,),
            dt=common.dt,
            source_demands=sources,
            sink_supplies=sinks,
            mass_balance_tolerance=common.mass_balance_tolerance,
            require_acyclic=True,
        )
        variant_id = _string(variant["variant_id"], name="variant_id")
        result.append(
            _new_arm(
                case_id=CF1_ID,
                arm_id=f"{CF1_ID}::{variant_id}",
                network=network,
                initial_densities=initial,
                plan=plan,
                endpoint_kind="partial_movement_cumulative_mass",
                endpoint_node_id=node.node_id,
                endpoint_movement=registry["free_movement"],
                coordinates={"variant_id": variant_id, "steps": steps},
            )
        )
    return tuple(result)


def _maximal_independent_sets(
    vertex_order: tuple[str, ...],
    edges: tuple[tuple[str, str], ...],
) -> tuple[tuple[str, ...], ...]:
    edge_set = {frozenset(edge) for edge in edges}
    candidates: list[tuple[str, ...]] = []
    for mask in range(1, 1 << len(vertex_order)):
        selected = tuple(
            vertex
            for index, vertex in enumerate(vertex_order)
            if mask & (1 << index)
        )
        selected_set = set(selected)
        if any(edge <= selected_set for edge in edge_set):
            continue
        if any(
            all(
                frozenset((outside, inside)) not in edge_set
                for inside in selected
            )
            for outside in vertex_order
            if outside not in selected_set
        ):
            continue
        candidates.append(selected)
    return tuple(sorted(candidates))


def _build_cf2(
    case: Mapping[str, Any],
    common: _CommonModel,
) -> tuple[FrozenArmDefinition, ...]:
    topology = _mapping(case["topology"], name="CF2 topology")
    links = _links_from_topology(topology, common)
    node_row = _mapping(tuple(topology["nodes"])[0], name="CF2 node")
    node = _partial_node(
        node_row,
        intervals=node_row["mutual_restriction_intervals"],
    )
    registry = _movement_registry(tuple(case["movements"]), node)
    initial = _uniform_initial(
        links,
        _mapping(case["initial_density"], name="initial"),
    )
    sources, sinks = _constant_boundaries(
        _mapping(case["external_boundaries"], name="boundaries")
    )
    timing = _mapping(case["signal_timing"], name="signal_timing")
    steps = _integer(
        _mapping(case["time_metadata"], name="time_metadata")["step_count"],
        name="CF2 steps",
    )
    request_steps = tuple(timing["request_step_indices"])
    request_movements = tuple(timing["requested_movement_ids"])
    _require(
        request_steps == tuple(range(2, 39, 4))
        and len(request_steps) == len(request_movements),
        "CF2 request schedule drifted",
    )
    canonical_graph = _mapping(
        case["canonical_conflict_graph"],
        name="canonical_conflict_graph",
    )
    canonical_edge_ids = tuple(
        tuple(str(item) for item in edge)
        for edge in canonical_graph["edges"]
    )
    canonical_conflicts = _edges(tuple(canonical_graph["edges"]), registry)
    vertex_order = tuple(str(item) for item in canonical_graph["vertex_order"])
    result: list[FrozenArmDefinition] = []
    for variant_value in case["paired_variants"]:
        variant = _mapping(variant_value, name="CF2 variant")
        execution_edge_ids = tuple(
            tuple(str(item) for item in edge)
            for edge in variant["execution_conflict_edges"]
        )
        expected_sets = _maximal_independent_sets(vertex_order, execution_edge_ids)
        phase_rows = tuple(variant["derived_phases"])
        observed_sets = tuple(
            tuple(
                str(item)
                for item in _mapping(row, name="derived phase")["movement_ids"]
            )
            for row in phase_rows
        )
        _require(
            observed_sets == expected_sets,
            "CF2 phases are not exact graph derivations",
        )
        configuration = _configuration(
            movement_registry=registry,
            phase_rows=phase_rows,
            conflict_rows=tuple(variant["execution_conflict_edges"]),
            timing=timing,
            common=common,
        )
        phase_by_movement: dict[str, str] = {}
        for movement_id in vertex_order:
            phase_by_movement[movement_id] = next(
                phase.phase_id
                for phase in configuration.phases
                if registry[movement_id] in phase.movements
            )
        requests: list[str | None] = [None] * steps
        for step, movement_id in zip(
            request_steps,
            request_movements,
            strict=True,
        ):
            requests[int(step)] = phase_by_movement[str(movement_id)]
        incident = _constant_incident_rows(
            configuration,
            registry,
            _mapping(case["incident_factors"], name="incident factors"),
            steps,
        )
        plan = NetworkSignalPlan(
            node.node_id,
            configuration,
            phase_by_movement[vertex_order[0]],
            tuple(requests),
            incident,
        )
        network = SynchronousNetworkCTM(
            links=links,
            junctions=(node,),
            dt=common.dt,
            source_demands=sources,
            sink_supplies=sinks,
            mass_balance_tolerance=common.mass_balance_tolerance,
            require_acyclic=True,
        )
        variant_id = _string(variant["variant_id"], name="variant_id")
        result.append(
            _new_arm(
                case_id=CF2_ID,
                arm_id=f"{CF2_ID}::{variant_id}",
                network=network,
                initial_densities=initial,
                plan=plan,
                endpoint_kind=(
                    "partial_node_total_discharge_cumulative_mass"
                ),
                endpoint_node_id=node.node_id,
                endpoint_movement=None,
                canonical_conflicts=canonical_conflicts,
                coordinates={
                    "variant_id": variant_id,
                    "candidate_controller_eligible": bool(
                        variant.get("candidate_controller_eligible", True)
                    ),
                    "steps": steps,
                    "canonical_edge_count": len(canonical_edge_ids),
                },
            )
        )
    return tuple(result)


def _cf3_topology(
    level: Mapping[str, Any],
    common_partial: Mapping[str, Any],
    common: _CommonModel,
    *,
    beta_branch: float,
    beta_primary_sink: float,
) -> tuple[tuple[NetworkLink, ...], tuple[NetworkJunction, ...]]:
    topology_id = _string(level["topology_id"], name="topology_id")
    topology = {
        "link_order": ("source", "trunk", "branch", "primary_sink"),
        "links": level["links"],
    }
    links = _links_from_topology(topology, common)
    node_rows = {
        _string(row["node_id"], name="node_id"): _mapping(row, name="node")
        for row in level["nodes"]
    }
    row_a = node_rows["a"]
    if topology_id == "DAG":
        _require(row_a.get("node_type") == "one_to_one", "DAG node a drifted")
        node_a = NetworkJunction(
            "a",
            "one_to_one",
            tuple(row_a["incoming_link_order"]),
            tuple(row_a["outgoing_link_order"]),
        )
    elif topology_id == "CYCLE":
        _require(
            row_a.get("node_type") == "priority_merge",
            "cycle node a drifted",
        )
        priorities = _mapping(
            row_a["input_priorities_by_incoming_link"],
            name="merge priorities",
        )
        incoming = tuple(row_a["incoming_link_order"])
        node_a = NetworkJunction(
            "a",
            "priority_merge",
            incoming,
            tuple(row_a["outgoing_link_order"]),
            priorities=tuple(
                _real(priorities[item], name="merge priority")
                for item in incoming
            ),
        )
    else:
        raise FrozenSpecificationError("unknown CF3 topology")
    row_b = node_rows["b"]
    _require(
        row_b.get("parameter_profile") == "common_partial_node",
        "B profile drifted",
    )
    merged_b = {
        "node_id": common_partial["node_id"],
        "node_type": common_partial["node_type"],
        "incoming_link_order": row_b["incoming_link_order"],
        "outgoing_link_order": row_b["outgoing_link_order"],
    }
    node_b = _partial_node(
        merged_b,
        intervals=common_partial["mutual_restriction_intervals"],
        turning_ratios=((beta_branch, beta_primary_sink),),
        priorities=common_partial["input_priorities"],
    )
    return links, (node_a, node_b)


def _build_cf3(
    case: Mapping[str, Any],
    common: _CommonModel,
) -> tuple[FrozenArmDefinition, ...]:
    common_partial = _mapping(
        case["common_partial_node"],
        name="common_partial_node",
    )
    topology_levels = tuple(
        _mapping(item, name="topology")
        for item in case["topology_levels"]
    )
    policy_levels = tuple(
        _mapping(item, name="policy")
        for item in case["policy_levels"]
    )
    time = _mapping(case["common_time_metadata"], name="CF3 time")
    _require(
        _real(time["dt"], name="CF3 dt") == common.dt,
        "CF3 dt drifted",
    )

    primary = _mapping(
        case["primary_four_arm_design"],
        name="primary design",
    )
    primary_matrix = tuple(
        tuple(row) for row in common_partial["primary_turning_ratio_matrix"]
    )
    primary_beta = _real(primary["beta_branch"], name="primary beta")
    primary_sink_beta = _real(primary_matrix[0][1], name="primary sink beta")
    scenarios: list[tuple[str, float, float, int, bool]] = [
        (
            "primary_beta_080_h40",
            primary_beta,
            primary_sink_beta,
            _integer(primary["step_count"], name="primary steps"),
            True,
        )
    ]
    robustness = _mapping(case["robustness_grid"], name="robustness_grid")
    for item in robustness["scenarios"]:
        row = _mapping(item, name="robustness scenario")
        beta = _real(row["beta_branch"], name="beta_branch")
        beta_sink = _real(
            row["beta_primary_sink"],
            name="beta_primary_sink",
        )
        _require(
            math.fsum((beta, beta_sink)) == 1.0,
            "robustness beta row must sum exactly to one",
        )
        scenarios.append(
            (
                _string(row["scenario_id"], name="scenario_id"),
                beta,
                beta_sink,
                _integer(row["step_count"], name="step_count"),
                False,
            )
        )

    signal = _mapping(case["signal"], name="CF3 signal")
    _require(tuple(signal["request_stream"]) == (), "CF3 request stream drifted")
    common_links = _mapping(case["common_links"], name="common_links")
    _require(
        common_links.get("initial_density_profile")
        == "uniform_on_every_link",
        "CF3 initial profile drifted",
    )
    initial_value = _real(
        common_links["initial_density_value"],
        name="initial density",
    )
    result: list[FrozenArmDefinition] = []
    primary_ids: list[str] = []
    for scenario_id, beta, beta_sink, steps, is_primary in scenarios:
        _require(
            0.0 < beta < 1.0,
            "CF3 beta support must remain strictly positive",
        )
        for level in topology_levels:
            topology_id = _string(level["topology_id"], name="topology_id")
            links, nodes = _cf3_topology(
                level,
                common_partial,
                common,
                beta_branch=beta,
                beta_primary_sink=beta_sink,
            )
            node_b = next(node for node in nodes if node.node_id == "b")
            registry = _movement_registry(
                tuple(case["movements"]),
                node_b,
                beta_branch=beta,
                beta_primary_sink=beta_sink,
            )
            configuration = _configuration(
                movement_registry=registry,
                phase_rows=tuple(signal["phases"]),
                conflict_rows=tuple(signal["canonical_conflict_edges"]),
                timing=signal,
                common=common,
            )
            declared_signal = _mapping(
                signal["signal_factors"],
                name="signal_factors",
            )
            _require(
                all(
                    _real(value, name="signal factor") == 1.0
                    for value in declared_signal.values()
                ),
                "CF3 all-green signal factors drifted",
            )
            boundaries = _mapping(
                level["external_boundaries"],
                name="boundaries",
            )
            sources, sinks = _constant_boundaries(boundaries)
            network = SynchronousNetworkCTM(
                links=links,
                junctions=nodes,
                dt=common.dt,
                source_demands=sources,
                sink_supplies=sinks,
                mass_balance_tolerance=common.mass_balance_tolerance,
                require_acyclic=(topology_id == "DAG"),
            )
            initial = _freeze_initial_densities(
                {
                    link.link_id: np.full(link.n_cells, initial_value)
                    for link in links
                }
            )
            for policy in policy_levels:
                policy_id = _string(policy["policy_id"], name="policy_id")
                incident = _constant_incident_rows(
                    configuration,
                    registry,
                    _mapping(
                        policy["incident_factors"],
                        name="incident factors",
                    ),
                    steps,
                )
                plan = NetworkSignalPlan(
                    node_b.node_id,
                    configuration,
                    _string(signal["initial_phase_id"], name="initial phase"),
                    (None,) * steps,
                    incident,
                )
                if is_primary:
                    suffix = (
                        "baseline"
                        if policy_id == "baseline_branch_closed"
                        else "candidate"
                    )
                    frozen_arm_id = f"{topology_id}_{suffix}"
                    primary_ids.append(frozen_arm_id)
                else:
                    frozen_arm_id = (
                        f"{scenario_id}__{topology_id}__{policy_id}"
                    )
                result.append(
                    _new_arm(
                        case_id=CF3_ID,
                        arm_id=f"{CF3_ID}::{frozen_arm_id}",
                        network=network,
                        initial_densities=initial,
                        plan=plan,
                        endpoint_kind=(
                            "external_source_admitted_cumulative_mass"
                        ),
                        endpoint_node_id=None,
                        endpoint_movement=None,
                        coordinates={
                            "topology_id": topology_id,
                            "policy_id": policy_id,
                            "scenario_id": scenario_id,
                            "beta_branch": beta,
                            "beta_primary_sink": beta_sink,
                            "steps": steps,
                            "is_primary": is_primary,
                        },
                    )
                )
    expected_primary_ids = tuple(
        str(_mapping(item, name="primary arm")["arm_id"])
        for item in primary["required_arms"]
    )
    _require(
        tuple(primary_ids) == expected_primary_ids,
        "CF3 primary arm order drifted",
    )
    return tuple(result)


def _mutable_arm_payload(arm: FrozenArmDefinition) -> dict[str, Any]:
    return json.loads(
        json.dumps(_arm_payload(arm), sort_keys=True, allow_nan=False)
    )


def _arm_by_suffix(
    arms: Sequence[FrozenArmDefinition],
    suffix: str,
) -> FrozenArmDefinition:
    matches = [arm for arm in arms if arm.arm_id.endswith(f"::{suffix}")]
    if len(matches) != 1:
        raise FrozenSpecificationError(
            f"expected one frozen arm ending in {suffix!r}"
        )
    return matches[0]


def _drop_arm_identity(payload: dict[str, Any], *coordinate_keys: str) -> None:
    payload.pop("arm_id")
    for key in coordinate_keys:
        payload["coordinates"].pop(key)


def _validate_arm_mutation_closure(
    arms: tuple[FrozenArmDefinition, ...],
) -> None:
    cf1_left = _mutable_arm_payload(_arm_by_suffix(arms, "full_cross_fifo"))
    cf1_right = _mutable_arm_payload(
        _arm_by_suffix(arms, "lane_specific_partial_fifo")
    )
    _drop_arm_identity(cf1_left, "variant_id")
    _drop_arm_identity(cf1_right, "variant_id")
    left_eta = cf1_left["network"]["nodes"][0].pop(
        "mutual_restriction_intervals"
    )
    right_eta = cf1_right["network"]["nodes"][0].pop(
        "mutual_restriction_intervals"
    )
    _require(left_eta != right_eta, "CF1 eta mutation disappeared")
    _require(
        cf1_left == cf1_right,
        "CF1 executable arms differ outside the frozen eta mutation",
    )

    cf2_safe = _mutable_arm_payload(
        _arm_by_suffix(arms, "canonical_safe_alternating")
    )
    cf2_unsafe = _mutable_arm_payload(
        _arm_by_suffix(
            arms,
            "exact_edge_omission_joint_phase_negative_control",
        )
    )
    _drop_arm_identity(cf2_safe, "variant_id", "candidate_controller_eligible")
    _drop_arm_identity(cf2_unsafe, "variant_id", "candidate_controller_eligible")
    for payload in (cf2_safe, cf2_unsafe):
        plan = payload["plans"][0]
        for key in ("conflicts", "phases", "initial_phase_id", "request_by_step"):
            plan[key] = "DETERMINISTIC_GRAPH_DERIVATION"
    _require(
        cf2_safe == cf2_unsafe,
        "CF2 executable arms differ outside the graph-derived signal mutation",
    )

    cf3 = [arm for arm in arms if arm.case_id == CF3_ID]
    scenario_ids = sorted({str(arm.coordinates["scenario_id"]) for arm in cf3})
    for scenario_id in scenario_ids:
        for topology_id in ("DAG", "CYCLE"):
            selected = [
                arm
                for arm in cf3
                if arm.coordinates["scenario_id"] == scenario_id
                and arm.coordinates["topology_id"] == topology_id
            ]
            baseline = next(
                arm
                for arm in selected
                if arm.coordinates["policy_id"] == "baseline_branch_closed"
            )
            candidate = next(
                arm
                for arm in selected
                if arm.coordinates["policy_id"] == "candidate_branch_open"
            )
            left = _mutable_arm_payload(baseline)
            right = _mutable_arm_payload(candidate)
            _drop_arm_identity(left, "policy_id")
            _drop_arm_identity(right, "policy_id")
            left_incident = left["plans"][0].pop("incident_factor_by_step")
            right_incident = right["plans"][0].pop("incident_factor_by_step")
            _require(
                all(row[0] == 0.0 and row[1] == 1.0 for row in left_incident)
                and all(row[0] == 1.0 and row[1] == 1.0 for row in right_incident),
                "CF3 policy incident mutation drifted",
            )
            _require(
                left == right,
                "CF3 policy arms differ outside the frozen incident mutation",
            )

        for policy_id in (
            "baseline_branch_closed",
            "candidate_branch_open",
        ):
            dag = next(
                arm
                for arm in cf3
                if arm.coordinates["scenario_id"] == scenario_id
                and arm.coordinates["topology_id"] == "DAG"
                and arm.coordinates["policy_id"] == policy_id
            )
            cycle = next(
                arm
                for arm in cf3
                if arm.coordinates["scenario_id"] == scenario_id
                and arm.coordinates["topology_id"] == "CYCLE"
                and arm.coordinates["policy_id"] == policy_id
            )
            left = _mutable_arm_payload(dag)
            right = _mutable_arm_payload(cycle)
            _drop_arm_identity(left, "topology_id")
            _drop_arm_identity(right, "topology_id")
            for payload in (left, right):
                network = payload["network"]
                network["require_acyclic"] = "TOPOLOGY_VALIDATION_MODE"
                network["nodes"][0] = "FROZEN_NODE_A_TOPOLOGY_EDIT"
                branch = next(
                    link for link in network["links"] if link["link_id"] == "branch"
                )
                branch["downstream_node_id"] = "FROZEN_BRANCH_ENDPOINT_EDIT"
                network["sink_supplies"].pop("branch", None)
            _require(
                left == right,
                "CF3 DAG/CYCLE arms differ outside the exact topology edit",
            )

def _build_arms(
    specification: FrozenV8Specification,
) -> tuple[FrozenArmDefinition, ...]:
    common = _common_model(specification.document)
    cases = _cases_by_id(specification.document)
    arms = (
        *_build_cf1(cases[CF1_ID], common),
        *_build_cf2(cases[CF2_ID], common),
        *_build_cf3(cases[CF3_ID], common),
    )
    _require(len(arms) == 28, "frozen v8 arm count must equal 28")
    _require(
        len({arm.arm_id for arm in arms}) == len(arms),
        "arm ids must be unique",
    )
    frozen_arms = tuple(arms)
    _validate_arm_mutation_closure(frozen_arms)
    return frozen_arms


def build_frozen_v8_arms(
    specification_path: str | Path = FROZEN_V8_SPEC_PATH,
) -> tuple[FrozenArmDefinition, ...]:
    """Build all 8 primary and 20 CF3 robustness arms from frozen YAML."""

    return _build_arms(load_frozen_v8_specification(specification_path))


def _node_movement_matrix(record: Any) -> NDArray[np.float64]:
    if hasattr(record.result, "movement_flows"):
        return np.asarray(record.result.movement_flows, dtype=np.float64)
    if record.node_type == "priority_merge":
        return np.asarray(record.result.incoming_flows, dtype=np.float64).reshape(-1, 1)
    if record.node_type == "full_fifo_diverge":
        return np.asarray(record.result.outgoing_flows, dtype=np.float64).reshape(1, -1)
    if record.node_type == "one_to_one":
        return np.asarray([[float(record.result.incoming_flows[0])]])
    raise FrozenDefinitionMismatch(
        f"cannot serialize movements for node type {record.node_type!r}"
    )


def _endpoint_value(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
) -> float:
    dt = arm.network.dt
    network_result = result.network_result
    if arm.endpoint_kind == "external_source_admitted_cumulative_mass":
        if network_result.source_link_ids != frozenset({"source"}):
            raise FrozenDefinitionMismatch(
                "CF3 endpoint requires the common external source link"
            )
        return math.fsum(
            dt * float(value)
            for value in network_result.source_inflows["source"]
        )
    if arm.endpoint_node_id is None:
        raise FrozenDefinitionMismatch("node endpoint lacks node identity")
    records = (
        step[arm.endpoint_node_id]
        for step in network_result.node_flow_history
    )
    if arm.endpoint_kind == "partial_node_total_discharge_cumulative_mass":
        return math.fsum(
            dt * float(value)
            for record in records
            for value in _node_movement_matrix(record).flat
        )
    if arm.endpoint_kind == "partial_movement_cumulative_mass":
        if arm.endpoint_movement is None:
            raise FrozenDefinitionMismatch("movement endpoint lacks movement identity")
        node = next(
            node
            for node in arm.network.junctions
            if node.node_id == arm.endpoint_node_id
        )
        i = node.incoming_links.index(
            arm.endpoint_movement.incoming_link_id
        )
        j = node.outgoing_links.index(
            arm.endpoint_movement.outgoing_link_id
        )
        return math.fsum(
            dt * float(_node_movement_matrix(record)[i, j])
            for record in records
        )
    raise FrozenDefinitionMismatch("unknown endpoint kind")


def _full_boundary_records(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
) -> list[dict[str, Any]]:
    network_result = result.network_result
    link_by_id = {link.link_id: link for link in arm.network.links}
    sources = [
        link.link_id
        for link in arm.network.links
        if link.link_id in network_result.source_link_ids
    ]
    sinks = [
        link.link_id
        for link in arm.network.links
        if link.link_id in network_result.sink_link_ids
    ]
    cumulative_source = {link_id: 0.0 for link_id in sources}
    cumulative_sink = {link_id: 0.0 for link_id in sinks}
    records: list[dict[str, Any]] = []
    for step in range(len(network_result.times) - 1):
        start = float(network_result.times[step])
        end = float(network_result.times[step + 1])
        for link_id in sources:
            link = link_by_id[link_id]
            configured = float(
                network_result.source_demand_history[link_id][step]
            )
            receiving = float(
                link.fd.supply(
                    network_result.link_densities[link_id][step, 0]
                )
            )
            realized = float(network_result.source_inflows[link_id][step])
            mass = arm.network.dt * realized
            cumulative_source[link_id] = math.fsum(
                (cumulative_source[link_id], mass)
            )
            records.append(
                {
                    "boundary_kind": "external_source",
                    "link_id": link_id,
                    "step_index": step,
                    "time_start_model_time_units": start,
                    "time_end_model_time_units": end,
                    "configured_source_demand_rate": configured,
                    "source_link_receiving_rate": receiving,
                    "realized_admitted_rate": realized,
                    "realized_admitted_mass": mass,
                    "cumulative_admitted_mass": cumulative_source[link_id],
                }
            )
        for link_id in sinks:
            link = link_by_id[link_id]
            configured = float(
                network_result.sink_supply_history[link_id][step]
            )
            sending = float(
                link.fd.demand(
                    network_result.link_densities[link_id][step, -1]
                )
            )
            realized = float(network_result.sink_outflows[link_id][step])
            mass = arm.network.dt * realized
            cumulative_sink[link_id] = math.fsum(
                (cumulative_sink[link_id], mass)
            )
            records.append(
                {
                    "boundary_kind": "external_sink",
                    "link_id": link_id,
                    "step_index": step,
                    "time_start_model_time_units": start,
                    "time_end_model_time_units": end,
                    "configured_sink_supply_rate": configured,
                    "sink_link_sending_rate": sending,
                    "realized_discharged_rate": realized,
                    "realized_discharged_mass": mass,
                    "cumulative_discharged_mass": cumulative_sink[link_id],
                }
            )
    expected_count = (
        len(network_result.source_link_ids)
        + len(network_result.sink_link_ids)
    ) * (len(network_result.times) - 1)
    if len(records) != expected_count:
        raise FrozenDefinitionMismatch("full boundary reporting is incomplete")
    return records


def _mass_closure_report(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
) -> dict[str, Any]:
    ledger = result.network_result.ledger
    steps = [
        {
            "step_index": record.step,
            "time_start_model_time_units": record.time_start,
            "time_end_model_time_units": record.time_end,
            "mass_before": record.mass_before,
            "external_inflow_mass": record.inflow_mass,
            "external_outflow_mass": record.outflow_mass,
            "internal_source_mass": record.source_mass,
            "mass_after": record.mass_after,
            "step_balance_residual": record.balance_residual,
            "cumulative_external_inflow_mass": record.cumulative_inflow_mass,
            "cumulative_external_outflow_mass": record.cumulative_outflow_mass,
            "cumulative_internal_source_mass": record.cumulative_source_mass,
            "cumulative_balance_residual": (
                record.cumulative_balance_residual
            ),
        }
        for record in ledger.steps
    ]
    max_step = max(
        (abs(record.balance_residual) for record in ledger.steps),
        default=0.0,
    )
    max_cumulative = max(
        (
            abs(record.cumulative_balance_residual)
            for record in ledger.steps
        ),
        default=0.0,
    )
    tolerance = arm.network.mass_balance_tolerance
    scales = [
        max(
            1.0,
            abs(record.mass_before),
            abs(record.mass_after),
            record.inflow_mass,
            record.outflow_mass,
        )
        for record in ledger.steps
    ]
    step_pass = all(
        abs(record.balance_residual) <= tolerance * scale
        for record, scale in zip(ledger.steps, scales, strict=True)
    )
    cumulative_pass = all(
        abs(record.cumulative_balance_residual)
        <= tolerance
        * max(
            1.0,
            abs(ledger.initial_mass),
            abs(record.mass_after),
            record.cumulative_inflow_mass,
            record.cumulative_outflow_mass,
        )
        for record in ledger.steps
    )
    return {
        "equation": (
            "final_mass = initial_mass + cumulative_external_inflow_mass "
            "- cumulative_external_outflow_mass"
        ),
        "initial_mass": ledger.initial_mass,
        "final_mass": ledger.final_mass,
        "cumulative_external_inflow_mass": ledger.cumulative_inflow_mass,
        "cumulative_external_outflow_mass": ledger.cumulative_outflow_mass,
        "cumulative_balance_residual": ledger.cumulative_balance_residual,
        "relative_balance_error": ledger.relative_balance_error,
        "maximum_absolute_step_residual": max_step,
        "maximum_absolute_cumulative_residual": max_cumulative,
        "configured_absolute_relative_tolerance": tolerance,
        "stepwise_pass": step_pass,
        "cumulative_pass": cumulative_pass,
        "status": "PASS" if step_pass and cumulative_pass else "FAIL",
        "steps": steps,
    }


def _hard_constraint_counts(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
) -> dict[str, int]:
    network_result = result.network_result
    negative = 0
    nonfinite = 0
    density_below = 0
    density_above = 0
    factor_out = 0
    demand_excess = 0
    supply_excess = 0
    fd_by_link = {link.link_id: link.fd for link in arm.network.links}
    for link_id, values in network_result.link_densities.items():
        density_below += int(np.count_nonzero(values < 0.0))
        density_above += int(
            np.count_nonzero(values > fd_by_link[link_id].jam_density)
        )
        nonfinite += int(np.count_nonzero(~np.isfinite(values)))
    for values in network_result.link_fluxes.values():
        negative += int(np.count_nonzero(values < 0.0))
        nonfinite += int(np.count_nonzero(~np.isfinite(values)))
    for step in network_result.node_flow_history:
        for record in step.values():
            matrix = _node_movement_matrix(record)
            negative += int(np.count_nonzero(matrix < 0.0))
            nonfinite += int(np.count_nonzero(~np.isfinite(matrix)))
            factors = np.asarray(
                record.movement_capacity_factors,
                dtype=np.float64,
            )
            factor_out += int(
                np.count_nonzero((factors < 0.0) | (factors > 1.0))
            )
            incoming = np.asarray(
                record.result.incoming_flows,
                dtype=np.float64,
            )
            outgoing = np.asarray(
                record.result.outgoing_flows,
                dtype=np.float64,
            )
            incoming_bound = np.asarray(
                record.effective_incoming_demands,
                dtype=np.float64,
            )
            outgoing_bound = np.asarray(
                record.effective_outgoing_supplies,
                dtype=np.float64,
            )
            incoming_tol = (
                32.0
                * np.finfo(np.float64).eps
                * np.maximum(1.0, np.maximum(incoming, incoming_bound))
            )
            outgoing_tol = (
                32.0
                * np.finfo(np.float64).eps
                * np.maximum(1.0, np.maximum(outgoing, outgoing_bound))
            )
            demand_excess += int(
                np.count_nonzero(incoming > incoming_bound + incoming_tol)
            )
            supply_excess += int(
                np.count_nonzero(outgoing > outgoing_bound + outgoing_tol)
            )
    return {
        "negative_flow_count": negative,
        "nonfinite_state_or_flow_count": nonfinite,
        "density_below_zero_count": density_below,
        "density_above_jam_count": density_above,
        "factor_out_of_range_count": factor_out,
        "demand_excess_count": demand_excess,
        "supply_excess_count": supply_excess,
    }


def _positive_movement_adjacency(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
    *,
    step_index: int | None,
) -> dict[str, set[str]]:
    plan_node_ids = {plan.node_id for plan in arm.plans}
    adjacency: dict[str, set[str]] = {
        link.link_id: set() for link in arm.network.links
    }
    for node in arm.network.junctions:
        if node.node_type == "mutual_restriction_partial_fifo":
            ratios = np.asarray(node.turning_ratios, dtype=np.float64)
            if node.node_id in plan_node_ids:
                factors = result.effective_factor_by_step[node.node_id]
                if step_index is None:
                    active = np.any(factors > 0.0, axis=0).reshape(ratios.shape)
                else:
                    active = (factors[step_index] > 0.0).reshape(ratios.shape)
            else:
                active = np.ones(ratios.shape, dtype=np.bool_)
            for i, incoming in enumerate(node.incoming_links):
                for j, outgoing in enumerate(node.outgoing_links):
                    if ratios[i, j] > 0.0 and bool(active[i, j]):
                        adjacency[incoming].add(outgoing)
        else:
            for incoming in node.incoming_links:
                for outgoing in node.outgoing_links:
                    adjacency[incoming].add(outgoing)
    return adjacency


def _adjacency_has_cycle(adjacency: Mapping[str, set[str]]) -> bool:
    white: set[str] = set(adjacency)
    gray: set[str] = set()

    def visit(vertex: str) -> bool:
        if vertex in gray:
            return True
        if vertex not in white:
            return False
        white.remove(vertex)
        gray.add(vertex)
        if any(visit(neighbor) for neighbor in adjacency[vertex]):
            return True
        gray.remove(vertex)
        return False

    while white:
        if visit(next(iter(white))):
            return True
    return False


def _positive_capacity_cycle_audit(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
) -> dict[str, Any]:
    steps = len(result.network_result.times) - 1
    event_steps = [
        step
        for step in range(steps)
        if _adjacency_has_cycle(
            _positive_movement_adjacency(
                arm,
                result,
                step_index=step,
            )
        )
    ]
    horizon_union = _adjacency_has_cycle(
        _positive_movement_adjacency(
            arm,
            result,
            step_index=None,
        )
    )
    return {
        "definition": (
            "horizon_union_of_positive_beta_movements_with_effective_factor_"
            "positive_in_at_least_one_step"
        ),
        "horizon_union_has_cycle": horizon_union,
        "positive_capacity_cycle_event_steps": event_steps,
    }

def _canonical_conflict_audit(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    for plan in arm.plans:
        if not arm.canonical_conflicts:
            continue
        order = result.movement_order_by_node[plan.node_id]
        index = {movement: position for position, movement in enumerate(order)}
        table = result.effective_factor_by_step[plan.node_id]
        for step in range(table.shape[0]):
            for left, right in arm.canonical_conflicts:
                left_factor = float(table[step, index[left]])
                right_factor = float(table[step, index[right]])
                if left_factor > 0.0 and right_factor > 0.0:
                    events.append(
                        {
                            "step_index": step,
                            "time_start_model_time_units": (
                                step * arm.network.dt
                            ),
                            "node_id": plan.node_id,
                            "left_movement": _movement_payload(left),
                            "right_movement": _movement_payload(right),
                            "left_effective_factor": left_factor,
                            "right_effective_factor": right_factor,
                        }
                    )
    return {
        "audit_graph": "canonical_conflict_graph",
        "positive_capacity_condition": "effective_factor > 0",
        "conflicting_positive_capacity_event_count": len(events),
        "events": events,
    }


def _signal_and_factor_report(
    arm: FrozenArmDefinition,
    result: IntegratedSignalNetworkResult,
) -> dict[str, Any]:
    nodes: dict[str, Any] = {}
    for plan in arm.plans:
        node_id = plan.node_id
        history = result.signal_step_history[node_id]
        nodes[node_id] = {
            "positive_movement_order": [
                _movement_payload(movement)
                for movement in result.positive_movement_order_by_node[node_id]
            ],
            "network_row_major_movement_order": [
                _movement_payload(movement)
                for movement in result.movement_order_by_node[node_id]
            ],
            "signal_factor_by_step": (
                result.signal_factor_by_step[node_id].tolist()
            ),
            "incident_factor_by_step": (
                result.incident_factor_by_step[node_id].tolist()
            ),
            "effective_factor_by_step": (
                result.effective_factor_by_step[node_id].tolist()
            ),
            "effective_equals_signal_times_incident_exactly": bool(
                np.array_equal(
                    result.effective_factor_by_step[node_id],
                    result.signal_factor_by_step[node_id]
                    * result.incident_factor_by_step[node_id],
                )
            ),
            "steps": [
                {
                    "step_index": step,
                    "request_phase_id": plan.request_by_step[step],
                    "time_start_model_time_units": item.time_start,
                    "time_end_model_time_units": item.time_end,
                    "mode": item.mode,
                    "active_phase_id": item.active_phase,
                    "target_phase_id": item.target_phase,
                    "movement_factors_in_configuration_order": (
                        item.movement_factors.tolist()
                    ),
                    "next_mode": item.next_state.mode,
                    "next_active_phase_id": item.next_state.active_phase,
                    "next_target_phase_id": item.next_state.target_phase,
                    "next_pending_phase_id": item.next_state.pending_phase,
                    "next_elapsed_steps": item.next_state.elapsed_steps,
                    "next_step_index": item.next_state.step_index,
                    "transition_witness_revalidated": True,
                }
                for step, item in enumerate(history)
            ],
        }
    return nodes


def _node_flow_report(
    result: IntegratedSignalNetworkResult,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for step, by_node in enumerate(result.network_result.node_flow_history):
        for node_id, record in by_node.items():
            records.append(
                {
                    "step_index": step,
                    "node_id": node_id,
                    "node_type": record.node_type,
                    "incoming_link_order": list(record.incoming_links),
                    "outgoing_link_order": list(record.outgoing_links),
                    "movement_flow_rate_matrix": (
                        _node_movement_matrix(record).tolist()
                    ),
                    "incoming_flow_rates": (
                        record.result.incoming_flows.tolist()
                    ),
                    "outgoing_flow_rates": (
                        record.result.outgoing_flows.tolist()
                    ),
                    "raw_incoming_demand_rates": (
                        record.raw_incoming_demands.tolist()
                    ),
                    "raw_outgoing_supply_rates": (
                        record.raw_outgoing_supplies.tolist()
                    ),
                    "effective_incoming_demand_rates": (
                        record.effective_incoming_demands.tolist()
                    ),
                    "effective_outgoing_supply_rates": (
                        record.effective_outgoing_supplies.tolist()
                    ),
                    "movement_capacity_factors": (
                        record.movement_capacity_factors.tolist()
                    ),
                }
            )
    return records


def _arm_report(
    arm: FrozenArmDefinition,
    integrated: IntegratedSignalNetworkResult,
) -> dict[str, Any]:
    endpoint = _endpoint_value(arm, integrated)
    closure = _mass_closure_report(arm, integrated)
    constraints = _hard_constraint_counts(arm, integrated)
    signal_report = _signal_and_factor_report(arm, integrated)
    cycle_audit = _positive_capacity_cycle_audit(arm, integrated)
    unified = (
        integrated.network_binding_verified is True
        and all(
            details["effective_equals_signal_times_incident_exactly"]
            for details in signal_report.values()
        )
        and all(
            next(
                node
                for node in integrated.bound_network.junctions
                if node.node_id == plan.node_id
            ).node_type
            == "mutual_restriction_partial_fifo"
            for plan in arm.plans
        )
    )
    execution_pass = (
        closure["status"] == "PASS"
        and all(value == 0 for value in constraints.values())
        and unified
    )
    network_result = integrated.network_result
    return {
        "case_id": arm.case_id,
        "arm_id": arm.arm_id,
        "execution_status": "PASS" if execution_pass else "FAIL",
        "definition_sha256": arm.definition_sha256,
        "specification_sha256": arm.specification_sha256,
        "analysis_contract_sha256": arm.analysis_contract_sha256,
        "coordinates": dict(arm.coordinates),
        "scientific_scope": "software_model_falsification_only",
        "network_domain": "road_transportation_network_only",
        "time_basis": "model_time_units",
        "start_time_model_time_units": float(network_result.times[0]),
        "duration_model_time_units": float(network_result.times[-1]),
        "seconds_per_model_time_unit": None,
        "duration_minutes": None,
        "endpoint": {
            "kind": arm.endpoint_kind,
            "value_model_mass_units": endpoint,
        },
        "unified_topology_signal_incident_partial_fifo_same_run": unified,
        "positive_movement_cycle_definition": cycle_audit["definition"],
        "horizon_union_positive_movement_graph_has_cycle": (
            cycle_audit["horizon_union_has_cycle"]
        ),
        "positive_capacity_cycle_event_steps": (
            cycle_audit["positive_capacity_cycle_event_steps"]
        ),
        "canonical_conflict_audit": _canonical_conflict_audit(
            arm,
            integrated,
        ),
        "hard_constraint_counts": constraints,
        "mass_closure": closure,
        "full_boundary_records": _full_boundary_records(arm, integrated),
        "link_density_history": {
            key: value.tolist()
            for key, value in network_result.link_densities.items()
        },
        "link_interface_flow_history": {
            key: value.tolist()
            for key, value in network_result.link_fluxes.items()
        },
        "node_movement_flow_history": _node_flow_report(integrated),
        "signal_transition_and_factor_history": signal_report,
    }


def _safe_exception_message(exc: Exception) -> str:
    try:
        message = str(exc)
    except Exception:
        message = "exception message was unavailable"
    return message[:2000]


def _arm_error_report(
    arm: FrozenArmDefinition,
    exc: Exception,
    *,
    stage: str,
) -> dict[str, Any]:
    if type(stage) is not str or not stage:
        raise TypeError("error stage must be a non-empty exact string")
    return {
        "case_id": arm.case_id,
        "arm_id": arm.arm_id,
        "execution_status": "ERROR",
        "definition_sha256": arm.definition_sha256,
        "specification_sha256": arm.specification_sha256,
        "analysis_contract_sha256": arm.analysis_contract_sha256,
        "coordinates": dict(arm.coordinates),
        "scientific_scope": "software_model_falsification_only",
        "network_domain": "road_transportation_network_only",
        "time_basis": "model_time_units",
        "start_time_model_time_units": 0.0,
        "duration_model_time_units": arm.network.dt * int(arm.coordinates["steps"]),
        "seconds_per_model_time_unit": None,
        "duration_minutes": None,
        "endpoint": {
            "kind": arm.endpoint_kind,
            "value_model_mass_units": None,
        },
        "unified_topology_signal_incident_partial_fifo_same_run": False,
        "positive_movement_cycle_definition": (
            "horizon_union_of_positive_beta_movements_with_effective_factor_"
            "positive_in_at_least_one_step"
        ),
        "horizon_union_positive_movement_graph_has_cycle": None,
        "positive_capacity_cycle_event_steps": [],
        "canonical_conflict_audit": {
            "audit_graph": "canonical_conflict_graph",
            "positive_capacity_condition": "effective_factor > 0",
            "conflicting_positive_capacity_event_count": None,
            "events": [],
            "status": "NOT_ASSESSED",
        },
        "hard_constraint_counts": {
            "negative_flow_count": None,
            "nonfinite_state_or_flow_count": None,
            "density_below_zero_count": None,
            "density_above_jam_count": None,
            "factor_out_of_range_count": None,
            "demand_excess_count": None,
            "supply_excess_count": None,
        },
        "mass_closure": {
            "status": "NOT_ASSESSED",
            "stepwise_pass": None,
            "cumulative_pass": None,
            "steps": [],
        },
        "full_boundary_records": [],
        "link_density_history": {},
        "link_interface_flow_history": {},
        "node_movement_flow_history": [],
        "signal_transition_and_factor_history": {},
        "error": {
            "stage": stage,
            "exception_type": type(exc).__name__,
            "message": _safe_exception_message(exc),
        },
    }


def _error_case_assessment(
    case_id: str,
    reports: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    errors = [report for report in reports if report["execution_status"] == "ERROR"]
    if not errors:
        raise ValueError("an ERROR case assessment requires at least one ERROR arm")
    return {
        "case_id": case_id,
        "status": "ERROR",
        "scientific_outcome": {
            "status": "NOT_ASSESSED",
            "outcome_classification": "execution_error",
            "retained": True,
        },
        "all_arm_execution_integrity_pass": False,
        "all_results_retained": len(reports) > 0,
        "retained_arm_count": len(reports),
        "error_arm_count": len(errors),
        "error_arm_ids": [report["arm_id"] for report in errors],
        "arm_ids": [report["arm_id"] for report in reports],
    }

def _validate_arm_against_canonical(
    arm: FrozenArmDefinition,
    canonical_by_id: Mapping[str, FrozenArmDefinition],
) -> FrozenArmDefinition:
    canonical = canonical_by_id.get(arm.arm_id)
    if canonical is None or canonical.case_id != arm.case_id:
        raise FrozenDefinitionMismatch(
            "arm identity is absent from the frozen specification"
        )
    try:
        observed_digest = _json_sha256(_arm_payload(arm))
    except (FrozenDefinitionMismatch, TypeError, ValueError) as exc:
        raise FrozenDefinitionMismatch(
            "arm cannot be projected onto the frozen definition"
        ) from exc
    if (
        arm.specification_sha256 != FROZEN_V8_SPEC_SHA256
        or arm.analysis_contract_sha256
        != FROZEN_V8_ANALYSIS_CONTRACT_SHA256
        or arm.definition_sha256 != canonical.definition_sha256
        or observed_digest != canonical.definition_sha256
    ):
        raise FrozenDefinitionMismatch(
            "arm identity, topology, parameters, or schedule differs "
            "from the frozen definition"
        )
    return canonical


def _execute_with_canonical(
    arm: FrozenArmDefinition,
    canonical_by_id: Mapping[str, FrozenArmDefinition],
) -> dict[str, Any]:
    canonical = _validate_arm_against_canonical(arm, canonical_by_id)
    integrated = run_integrated_signal_network(
        canonical.network,
        canonical.initial_densities,
        canonical.plans,
    )
    return _arm_report(canonical, integrated)


def execute_frozen_v8_arm(
    arm: FrozenArmDefinition,
    specification_path: str | Path = FROZEN_V8_SPEC_PATH,
) -> dict[str, Any]:
    """Execute one arm only after an independent rebuild from frozen YAML."""

    if type(arm) is not FrozenArmDefinition:
        raise TypeError("arm must be an exact FrozenArmDefinition")
    specification = load_frozen_v8_specification(specification_path)
    canonical_arms = _build_arms(specification)
    canonical_by_id = {candidate.arm_id: candidate for candidate in canonical_arms}
    return _execute_with_canonical(arm, canonical_by_id)


def classify_frozen_contrast(
    value: float,
    *,
    expected: str,
    sesoi: float,
) -> dict[str, Any]:
    """Classify a retained contrast without converting nulls into exceptions."""

    if isinstance(value, (bool, np.bool_)):
        raise TypeError("contrast value must be real, not boolean")
    contrast = float(value)
    threshold = float(sesoi)
    if not math.isfinite(contrast) or not math.isfinite(threshold):
        raise ValueError("contrast and SESOI must be finite")
    if threshold <= 0.0:
        raise ValueError("SESOI must be strictly positive")
    if expected == "greater":
        passed = contrast > threshold
        if contrast == 0.0:
            outcome = "null"
        elif contrast < 0.0:
            outcome = "opposite_direction"
        elif contrast <= threshold:
            outcome = "expected_direction_below_or_equal_sesoi"
        else:
            outcome = "expected_direction_above_sesoi"
        rule = f"contrast > {threshold:.17g}"
    elif expected == "less":
        passed = contrast < -threshold
        if contrast == 0.0:
            outcome = "null"
        elif contrast > 0.0:
            outcome = "opposite_direction"
        elif contrast >= -threshold:
            outcome = "expected_direction_below_or_equal_sesoi"
        else:
            outcome = "expected_direction_above_sesoi"
        rule = f"contrast < {-threshold:.17g}"
    else:
        raise ValueError("expected must be 'greater' or 'less'")
    return {
        "status": "PASS" if passed else "FAIL",
        "contrast_model_mass_units": contrast,
        "expected": expected,
        "sesoi_model_mass_units": threshold,
        "rule": rule,
        "outcome_classification": outcome,
        "retained": True,
    }


def _case_arm_reports(
    arm_reports: Sequence[Mapping[str, Any]],
    case_id: str,
) -> list[Mapping[str, Any]]:
    return [report for report in arm_reports if report["case_id"] == case_id]


def _report_by_coordinate(
    reports: Sequence[Mapping[str, Any]],
    **coordinates: Any,
) -> Mapping[str, Any]:
    matches = [
        report
        for report in reports
        if all(
            report["coordinates"].get(key) == value
            for key, value in coordinates.items()
        )
    ]
    if len(matches) != 1:
        raise FrozenDefinitionMismatch(
            f"expected one report for coordinates {coordinates!r}; "
            f"found {len(matches)}"
        )
    return matches[0]


def _cf1_assessment(
    case: Mapping[str, Any],
    reports: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    full = _report_by_coordinate(reports, variant_id="full_cross_fifo")
    partial = _report_by_coordinate(
        reports,
        variant_id="lane_specific_partial_fifo",
    )
    contrast = (
        partial["endpoint"]["value_model_mass_units"]
        - full["endpoint"]["value_model_mass_units"]
    )
    endpoint = _mapping(case["endpoint"], name="CF1 endpoint")
    assessment = classify_frozen_contrast(
        contrast,
        expected="greater",
        sesoi=_real(endpoint["sesoi_model_mass"], name="CF1 SESOI"),
    )
    execution_pass = all(
        report["execution_status"] == "PASS"
        and report[
            "unified_topology_signal_incident_partial_fifo_same_run"
        ]
        for report in reports
    )
    status = assessment["status"] == "PASS" and execution_pass
    return {
        "case_id": CF1_ID,
        "status": "PASS" if status else "FAIL",
        "scientific_outcome": assessment,
        "endpoint_values_model_mass_units": {
            "full_cross_fifo": full["endpoint"]["value_model_mass_units"],
            "lane_specific_partial_fifo": (
                partial["endpoint"]["value_model_mass_units"]
            ),
        },
        "only_frozen_mutation": "mutual_restriction_intervals",
        "all_arm_execution_integrity_pass": execution_pass,
        "all_results_retained": True,
        "arm_ids": [report["arm_id"] for report in reports],
    }


def _cf2_assessment(
    case: Mapping[str, Any],
    reports: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    safe = _report_by_coordinate(
        reports,
        variant_id="canonical_safe_alternating",
    )
    unsafe = _report_by_coordinate(
        reports,
        variant_id=(
            "exact_edge_omission_joint_phase_negative_control"
        ),
    )
    contrast = (
        unsafe["endpoint"]["value_model_mass_units"]
        - safe["endpoint"]["value_model_mass_units"]
    )
    endpoint = _mapping(case["endpoint"], name="CF2 endpoint")
    assessment = classify_frozen_contrast(
        contrast,
        expected="greater",
        sesoi=_real(endpoint["sesoi_model_mass"], name="CF2 SESOI"),
    )
    safe_events = safe["canonical_conflict_audit"][
        "conflicting_positive_capacity_event_count"
    ]
    unsafe_events = unsafe["canonical_conflict_audit"][
        "conflicting_positive_capacity_event_count"
    ]
    canonical_audit_pass = safe_events == 0 and unsafe_events >= 1
    negative_control_ineligible = (
        unsafe["coordinates"]["candidate_controller_eligible"] is False
    )
    execution_pass = all(
        report["execution_status"] == "PASS"
        and report[
            "unified_topology_signal_incident_partial_fifo_same_run"
        ]
        for report in reports
    )
    status = (
        assessment["status"] == "PASS"
        and canonical_audit_pass
        and negative_control_ineligible
        and execution_pass
    )
    return {
        "case_id": CF2_ID,
        "status": "PASS" if status else "FAIL",
        "scientific_outcome": assessment,
        "endpoint_values_model_mass_units": {
            "canonical_safe_alternating": (
                safe["endpoint"]["value_model_mass_units"]
            ),
            "exact_edge_omission_joint_phase_negative_control": (
                unsafe["endpoint"]["value_model_mass_units"]
            ),
        },
        "canonical_conflict_audit": {
            "safe_conflicting_positive_capacity_event_count": safe_events,
            "negative_control_conflicting_positive_capacity_event_count": (
                unsafe_events
            ),
            "status": "PASS" if canonical_audit_pass else "FAIL",
        },
        "only_frozen_mutation": "delete_exact_canonical_conflict_edge",
        "negative_control_candidate_controller_eligible": False,
        "negative_control_is_control_evidence": False,
        "all_arm_execution_integrity_pass": execution_pass,
        "all_results_retained": True,
        "arm_ids": [report["arm_id"] for report in reports],
    }


def _cf3_scenario_assessment(
    reports: Sequence[Mapping[str, Any]],
    scenario_id: str,
    sesoi: float,
) -> dict[str, Any]:
    selected = [
        report
        for report in reports
        if report["coordinates"]["scenario_id"] == scenario_id
    ]
    if len(selected) != 4:
        raise FrozenDefinitionMismatch(
            f"CF3 scenario {scenario_id!r} must have four retained arms"
        )
    deltas: dict[str, float] = {}
    topology_assessments: dict[str, Any] = {}
    for topology_id, expected in (("DAG", "greater"), ("CYCLE", "less")):
        baseline = _report_by_coordinate(
            selected,
            topology_id=topology_id,
            policy_id="baseline_branch_closed",
        )
        candidate = _report_by_coordinate(
            selected,
            topology_id=topology_id,
            policy_id="candidate_branch_open",
        )
        delta = (
            candidate["endpoint"]["value_model_mass_units"]
            - baseline["endpoint"]["value_model_mass_units"]
        )
        deltas[topology_id] = delta
        topology_assessments[topology_id] = {
            "baseline_endpoint_model_mass_units": (
                baseline["endpoint"]["value_model_mass_units"]
            ),
            "candidate_endpoint_model_mass_units": (
                candidate["endpoint"]["value_model_mass_units"]
            ),
            "delta_candidate_minus_baseline_model_mass_units": delta,
            "assessment": classify_frozen_contrast(
                delta,
                expected=expected,
                sesoi=sesoi,
            ),
            "baseline_horizon_union_positive_movement_graph_has_cycle": baseline[
                "horizon_union_positive_movement_graph_has_cycle"
            ],
            "candidate_horizon_union_positive_movement_graph_has_cycle": candidate[
                "horizon_union_positive_movement_graph_has_cycle"
            ],
            "baseline_positive_capacity_cycle_event_steps": baseline[
                "positive_capacity_cycle_event_steps"
            ],
            "candidate_positive_capacity_cycle_event_steps": candidate[
                "positive_capacity_cycle_event_steps"
            ],
        }
    cycle_required = (
        topology_assessments["DAG"][
            "baseline_horizon_union_positive_movement_graph_has_cycle"
        ]
        is False
        and topology_assessments["DAG"][
            "candidate_horizon_union_positive_movement_graph_has_cycle"
        ]
        is False
        and topology_assessments["CYCLE"][
            "baseline_horizon_union_positive_movement_graph_has_cycle"
        ]
        is False
        and topology_assessments["CYCLE"][
            "candidate_horizon_union_positive_movement_graph_has_cycle"
        ]
        is True
    )
    execution_pass = all(
        report["execution_status"] == "PASS"
        and report[
            "unified_topology_signal_incident_partial_fifo_same_run"
        ]
        for report in selected
    )
    contrast_pass = all(
        topology_assessments[topology]["assessment"]["status"] == "PASS"
        for topology in ("DAG", "CYCLE")
    )
    status = contrast_pass and cycle_required and execution_pass
    if deltas["DAG"] == 0.0 or deltas["CYCLE"] == 0.0:
        reversal_classification = "null_retained"
    elif deltas["DAG"] > 0.0 and deltas["CYCLE"] < 0.0:
        reversal_classification = "direction_reversal"
    else:
        reversal_classification = "nonreversal_retained"
    return {
        "scenario_id": scenario_id,
        "status": "PASS" if status else "FAIL",
        "topologies": topology_assessments,
        "reversal_classification": reversal_classification,
        "positive_movement_cycle_contract_status": (
            "PASS" if cycle_required else "FAIL"
        ),
        "all_arm_execution_integrity_pass": execution_pass,
        "all_four_arms_retained": True,
        "arm_ids": [report["arm_id"] for report in selected],
    }


def _cf3_assessment(
    case: Mapping[str, Any],
    reports: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    endpoint = _mapping(case["endpoint"], name="CF3 endpoint")
    sesoi = _real(endpoint["sesoi_model_mass"], name="CF3 SESOI")
    scenario_order: list[str] = ["primary_beta_080_h40"]
    scenario_order.extend(
        str(_mapping(item, name="robustness scenario")["scenario_id"])
        for item in _mapping(
            case["robustness_grid"],
            name="robustness grid",
        )["scenarios"]
    )
    scenarios = [
        _cf3_scenario_assessment(reports, scenario_id, sesoi)
        for scenario_id in scenario_order
    ]
    primary = scenarios[0]
    robustness = scenarios[1:]
    status = all(item["status"] == "PASS" for item in scenarios)
    return {
        "case_id": CF3_ID,
        "status": "PASS" if status else "FAIL",
        "primary": primary,
        "robustness": robustness,
        "all_scenarios_same_sign_and_sesoi_required": True,
        "only_policy_mutation_within_each_topology": (
            "incident_factors[branch_movement]: 0 -> 1"
        ),
        "cycle_to_dag_edit": (
            "branch b->a becomes explicit sink and node a merge "
            "becomes one-to-one"
        ),
        "all_results_retained": True,
        "arm_ids": [report["arm_id"] for report in reports],
    }


def _report_content_sha256(report: Mapping[str, Any]) -> str:
    if type(report) is not dict:
        raise TypeError("report must be an exact dict")
    payload = dict(report)
    payload.pop("report_content_sha256", None)
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _reported_endpoint_value(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
) -> float:
    if arm.endpoint_kind == "external_source_admitted_cumulative_mass":
        return math.fsum(
            float(record["realized_admitted_mass"])
            for record in report["full_boundary_records"]
            if record["boundary_kind"] == "external_source"
            and record["link_id"] == "source"
        )
    node_records = [
        record
        for record in report["node_movement_flow_history"]
        if record["node_id"] == arm.endpoint_node_id
    ]
    if arm.endpoint_kind == "partial_node_total_discharge_cumulative_mass":
        return math.fsum(
            arm.network.dt * float(value)
            for record in node_records
            for row in record["movement_flow_rate_matrix"]
            for value in row
        )
    if arm.endpoint_movement is None or arm.endpoint_node_id is None:
        raise FrozenDefinitionMismatch("reported movement endpoint lacks identity")
    node = next(
        item
        for item in arm.network.junctions
        if item.node_id == arm.endpoint_node_id
    )
    i = node.incoming_links.index(arm.endpoint_movement.incoming_link_id)
    j = node.outgoing_links.index(arm.endpoint_movement.outgoing_link_id)
    return math.fsum(
        arm.network.dt * float(record["movement_flow_rate_matrix"][i][j])
        for record in node_records
    )


def _exact_json_tree_equal(actual: Any, expected: Any) -> bool:
    if type(actual) is not type(expected):
        return False
    if type(expected) is dict:
        return set(actual) == set(expected) and all(
            _exact_json_tree_equal(actual[key], value)
            for key, value in expected.items()
        )
    if type(expected) is list:
        return len(actual) == len(expected) and all(
            _exact_json_tree_equal(left, right)
            for left, right in zip(actual, expected, strict=True)
        )
    return bool(actual == expected)

def _report_exact_dict(value: Any, *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise FrozenDefinitionMismatch(f"{name} must be an exact dict")
    return value


def _report_exact_list(value: Any, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise FrozenDefinitionMismatch(f"{name} must be an exact list")
    return value


def _report_real(value: Any, *, name: str) -> float:
    if type(value) not in {int, float}:
        raise FrozenDefinitionMismatch(f"{name} must be a finite JSON number")
    result = float(value)
    if not math.isfinite(result):
        raise FrozenDefinitionMismatch(f"{name} must be finite")
    return result


def _report_integer(value: Any, *, name: str) -> int:
    if type(value) is not int:
        raise FrozenDefinitionMismatch(f"{name} must be an exact integer")
    return value


def _report_boolean(value: Any, *, name: str) -> bool:
    if type(value) is not bool:
        raise FrozenDefinitionMismatch(f"{name} must be an exact boolean")
    return value


def _report_optional_string(value: Any, *, name: str) -> str | None:
    if value is not None and (type(value) is not str or not value):
        raise FrozenDefinitionMismatch(f"{name} must be null or an exact string")
    return value


def _report_vector(
    value: Any,
    *,
    size: int,
    name: str,
) -> NDArray[np.float64]:
    items = _report_exact_list(value, name=name)
    if len(items) != size:
        raise FrozenDefinitionMismatch(f"{name} length drifted")
    return np.asarray(
        [_report_real(item, name=f"{name}[{index}]") for index, item in enumerate(items)],
        dtype=np.float64,
    )


def _report_matrix(
    value: Any,
    *,
    rows: int,
    columns: int,
    name: str,
) -> NDArray[np.float64]:
    outer = _report_exact_list(value, name=name)
    if len(outer) != rows:
        raise FrozenDefinitionMismatch(f"{name} row count drifted")
    parsed = [
        _report_vector(row, size=columns, name=f"{name}[{index}]")
        for index, row in enumerate(outer)
    ]
    if not parsed:
        return np.empty((0, columns), dtype=np.float64)
    return np.stack(parsed)


def _require_report_array_identity(
    actual: NDArray[np.float64],
    expected: NDArray[np.float64],
    *,
    name: str,
) -> None:
    if not np.array_equal(actual, expected):
        raise FrozenDefinitionMismatch(f"{name} does not replay exactly")


def _validate_reported_link_histories(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
) -> tuple[
    dict[str, NDArray[np.float64]],
    dict[str, NDArray[np.float64]],
]:
    steps = int(arm.coordinates["steps"])
    density_payload = _report_exact_dict(
        report.get("link_density_history"),
        name="link_density_history",
    )
    flux_payload = _report_exact_dict(
        report.get("link_interface_flow_history"),
        name="link_interface_flow_history",
    )
    link_ids = {link.link_id for link in arm.network.links}
    if set(density_payload) != link_ids or set(flux_payload) != link_ids:
        raise FrozenDefinitionMismatch("reported link-history identity drifted")

    densities: dict[str, NDArray[np.float64]] = {}
    fluxes: dict[str, NDArray[np.float64]] = {}
    for link in arm.network.links:
        density = _report_matrix(
            density_payload[link.link_id],
            rows=steps + 1,
            columns=link.n_cells,
            name=f"link_density_history[{link.link_id!r}]",
        )
        flux = _report_matrix(
            flux_payload[link.link_id],
            rows=steps,
            columns=link.n_cells + 1,
            name=f"link_interface_flow_history[{link.link_id!r}]",
        )
        initial = np.asarray(
            arm.initial_densities[link.link_id],
            dtype=np.float64,
        )
        _require_report_array_identity(
            density[0],
            initial,
            name=f"link_density_history[{link.link_id!r}][0]",
        )
        for step in range(steps):
            expected_interior = np.minimum(
                np.asarray(link.fd.demand(density[step, :-1]), dtype=np.float64),
                np.asarray(link.fd.supply(density[step, 1:]), dtype=np.float64),
            )
            _require_report_array_identity(
                flux[step, 1:-1],
                expected_interior,
                name=f"link_interface_flow_history[{link.link_id!r}] interior",
            )
            expected_next = density[step] + (arm.network.dt / link.dx) * (
                flux[step, :-1] - flux[step, 1:]
            )
            _require_report_array_identity(
                density[step + 1],
                expected_next,
                name=f"link_density_history[{link.link_id!r}] update",
            )
        densities[link.link_id] = density
        fluxes[link.link_id] = flux
    return densities, fluxes


_SIGNAL_DETAIL_KEYS = frozenset(
    {
        "positive_movement_order",
        "network_row_major_movement_order",
        "signal_factor_by_step",
        "incident_factor_by_step",
        "effective_factor_by_step",
        "effective_equals_signal_times_incident_exactly",
        "steps",
    }
)
_SIGNAL_STEP_KEYS = frozenset(
    {
        "step_index",
        "request_phase_id",
        "time_start_model_time_units",
        "time_end_model_time_units",
        "mode",
        "active_phase_id",
        "target_phase_id",
        "movement_factors_in_configuration_order",
        "next_mode",
        "next_active_phase_id",
        "next_target_phase_id",
        "next_pending_phase_id",
        "next_elapsed_steps",
        "next_step_index",
        "transition_witness_revalidated",
    }
)


def _validate_reported_movement_order(
    value: Any,
    expected: Sequence[SignalMovement],
    *,
    name: str,
) -> None:
    rows = _report_exact_list(value, name=name)
    if len(rows) != len(expected):
        raise FrozenDefinitionMismatch(f"{name} length drifted")
    for index, (row, movement) in enumerate(zip(rows, expected, strict=True)):
        pair = _report_exact_list(row, name=f"{name}[{index}]")
        if (
            len(pair) != 2
            or type(pair[0]) is not str
            or type(pair[1]) is not str
            or pair != _movement_payload(movement)
        ):
            raise FrozenDefinitionMismatch(f"{name}[{index}] identity drifted")


def _expected_signal_step(
    plan: NetworkSignalPlan,
    step: int,
    item: Any,
) -> dict[str, Any]:
    return {
        "step_index": step,
        "request_phase_id": plan.request_by_step[step],
        "time_start_model_time_units": item.time_start,
        "time_end_model_time_units": item.time_end,
        "mode": item.mode,
        "active_phase_id": item.active_phase,
        "target_phase_id": item.target_phase,
        "movement_factors_in_configuration_order": item.movement_factors.tolist(),
        "next_mode": item.next_state.mode,
        "next_active_phase_id": item.next_state.active_phase,
        "next_target_phase_id": item.next_state.target_phase,
        "next_pending_phase_id": item.next_state.pending_phase,
        "next_elapsed_steps": item.next_state.elapsed_steps,
        "next_step_index": item.next_state.step_index,
        "transition_witness_revalidated": True,
    }


def _validate_reported_signal_history(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
) -> tuple[
    dict[str, NDArray[np.float64]],
    dict[str, tuple[SignalMovement, ...]],
]:
    payload = _report_exact_dict(
        report.get("signal_transition_and_factor_history"),
        name="signal_transition_and_factor_history",
    )
    if set(payload) != {plan.node_id for plan in arm.plans}:
        raise FrozenDefinitionMismatch("reported signal-history node identity drifted")
    node_by_id = {node.node_id: node for node in arm.network.junctions}
    effective_by_node: dict[str, NDArray[np.float64]] = {}
    order_by_node: dict[str, tuple[SignalMovement, ...]] = {}
    for plan in arm.plans:
        details = _report_exact_dict(
            payload[plan.node_id],
            name=f"signal history[{plan.node_id!r}]",
        )
        if set(details) != _SIGNAL_DETAIL_KEYS:
            raise FrozenDefinitionMismatch("reported signal-detail schema drifted")
        (
            expected_history,
            full_order,
            positive_order,
            expected_signal,
            expected_incident,
            expected_effective,
        ) = _schedule_for_plan(node_by_id[plan.node_id], plan)
        _validate_reported_movement_order(
            details["positive_movement_order"],
            positive_order,
            name=f"signal history[{plan.node_id!r}].positive_movement_order",
        )
        _validate_reported_movement_order(
            details["network_row_major_movement_order"],
            full_order,
            name=f"signal history[{plan.node_id!r}].network_movement_order",
        )
        tables: dict[str, NDArray[np.float64]] = {}
        for key, expected in (
            ("signal_factor_by_step", expected_signal),
            ("incident_factor_by_step", expected_incident),
            ("effective_factor_by_step", expected_effective),
        ):
            table = _report_matrix(
                details[key],
                rows=plan.steps,
                columns=len(full_order),
                name=f"signal history[{plan.node_id!r}].{key}",
            )
            _require_report_array_identity(
                table,
                expected,
                name=f"signal history[{plan.node_id!r}].{key}",
            )
            tables[key] = table
        composition = np.array_equal(
            tables["effective_factor_by_step"],
            tables["signal_factor_by_step"] * tables["incident_factor_by_step"],
        )
        reported_composition = _report_boolean(
            details["effective_equals_signal_times_incident_exactly"],
            name="effective_equals_signal_times_incident_exactly",
        )
        if reported_composition is not composition:
            raise FrozenDefinitionMismatch("reported signal-factor composition drifted")

        step_rows = _report_exact_list(
            details["steps"],
            name=f"signal history[{plan.node_id!r}].steps",
        )
        if len(step_rows) != plan.steps:
            raise FrozenDefinitionMismatch("reported signal-step count drifted")
        for step, (row_value, item) in enumerate(
            zip(step_rows, expected_history, strict=True)
        ):
            row = _report_exact_dict(
                row_value,
                name=f"signal history[{plan.node_id!r}].steps[{step}]",
            )
            if set(row) != _SIGNAL_STEP_KEYS:
                raise FrozenDefinitionMismatch("reported signal-step schema drifted")
            _report_integer(row["step_index"], name="signal step_index")
            _report_integer(row["next_elapsed_steps"], name="next_elapsed_steps")
            _report_integer(row["next_step_index"], name="next_step_index")
            _report_real(row["time_start_model_time_units"], name="signal time_start")
            _report_real(row["time_end_model_time_units"], name="signal time_end")
            for key in (
                "request_phase_id",
                "mode",
                "active_phase_id",
                "target_phase_id",
                "next_mode",
                "next_active_phase_id",
                "next_target_phase_id",
                "next_pending_phase_id",
            ):
                _report_optional_string(row[key], name=f"signal step {key}")
            _report_vector(
                row["movement_factors_in_configuration_order"],
                size=len(plan.configuration.movements),
                name="movement_factors_in_configuration_order",
            )
            _report_boolean(
                row["transition_witness_revalidated"],
                name="transition_witness_revalidated",
            )
            if row != _expected_signal_step(plan, step, item):
                raise FrozenDefinitionMismatch("reported signal transition drifted")
        effective_by_node[plan.node_id] = tables["effective_factor_by_step"]
        order_by_node[plan.node_id] = full_order
    return effective_by_node, order_by_node

_NODE_ROW_KEYS = frozenset(
    {
        "step_index",
        "node_id",
        "node_type",
        "incoming_link_order",
        "outgoing_link_order",
        "movement_flow_rate_matrix",
        "incoming_flow_rates",
        "outgoing_flow_rates",
        "raw_incoming_demand_rates",
        "raw_outgoing_supply_rates",
        "effective_incoming_demand_rates",
        "effective_outgoing_supply_rates",
        "movement_capacity_factors",
    }
)


def _expected_node_effective_fields(
    node: NetworkJunction,
    link_by_id: Mapping[str, NetworkLink],
    raw_incoming: NDArray[np.float64],
    raw_outgoing: NDArray[np.float64],
    factors: NDArray[np.float64],
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    incoming_links = [link_by_id[link_id] for link_id in node.incoming_links]
    outgoing_links = [link_by_id[link_id] for link_id in node.outgoing_links]
    if node.node_type == "one_to_one":
        nominal = min(incoming_links[0].fd.capacity, outgoing_links[0].fd.capacity)
        capacity = factors[0] * nominal
        return (
            np.asarray([min(raw_incoming[0], capacity)], dtype=np.float64),
            np.asarray([min(raw_outgoing[0], capacity)], dtype=np.float64),
        )
    if node.node_type == "mutual_restriction_partial_fifo":
        ratios = np.asarray(node.turning_ratios, dtype=np.float64)
        factor_matrix = factors.reshape(
            len(incoming_links),
            len(outgoing_links),
        )
        nominal = np.asarray(
            [
                min(
                    math.fsum(
                        ratios[i, j] * incoming.fd.capacity
                        for i, incoming in enumerate(incoming_links)
                    ),
                    outgoing.fd.capacity,
                )
                for j, outgoing in enumerate(outgoing_links)
            ],
            dtype=np.float64,
        )
        capacities = factor_matrix[0] * nominal
        return raw_incoming.copy(), np.minimum(raw_outgoing, capacities)
    if node.node_type == "priority_merge":
        nominal = np.asarray(
            [
                min(incoming.fd.capacity, outgoing_links[0].fd.capacity)
                for incoming in incoming_links
            ],
            dtype=np.float64,
        )
        return np.minimum(raw_incoming, factors * nominal), raw_outgoing.copy()
    raise FrozenDefinitionMismatch(
        f"v8 node-history replay does not support {node.node_type!r}"
    )


def _expected_node_factors(
    arm: FrozenArmDefinition,
    node: NetworkJunction,
    step: int,
    effective_by_node: Mapping[str, NDArray[np.float64]],
) -> NDArray[np.float64]:
    if node.node_id in effective_by_node:
        return effective_by_node[node.node_id][step]
    return np.asarray(
        node.factors_at(arm.network.dt * step),
        dtype=np.float64,
    )


def _validate_reported_link_order(
    value: Any,
    expected: tuple[str, ...],
    *,
    name: str,
) -> None:
    items = _report_exact_list(value, name=name)
    if any(type(item) is not str for item in items) or items != list(expected):
        raise FrozenDefinitionMismatch(f"{name} identity drifted")


def _validate_node_flow_identities(
    row: Mapping[str, Any],
    matrix: NDArray[np.float64],
    incoming: NDArray[np.float64],
    outgoing: NDArray[np.float64],
    fluxes: Mapping[str, NDArray[np.float64]],
    *,
    step: int,
) -> None:
    expected_incoming = np.asarray(
        [math.fsum(float(value) for value in values) for values in matrix],
        dtype=np.float64,
    )
    expected_outgoing = np.asarray(
        [
            math.fsum(float(matrix[i, j]) for i in range(matrix.shape[0]))
            for j in range(matrix.shape[1])
        ],
        dtype=np.float64,
    )
    _require_report_array_identity(
        incoming,
        expected_incoming,
        name="node incoming-flow row sums",
    )
    _require_report_array_identity(
        outgoing,
        expected_outgoing,
        name="node outgoing-flow column sums",
    )
    interface_incoming = np.asarray(
        [fluxes[link_id][step, -1] for link_id in row["incoming_link_order"]],
        dtype=np.float64,
    )
    interface_outgoing = np.asarray(
        [fluxes[link_id][step, 0] for link_id in row["outgoing_link_order"]],
        dtype=np.float64,
    )
    _require_report_array_identity(
        incoming,
        interface_incoming,
        name="node incoming flows versus link interfaces",
    )
    _require_report_array_identity(
        outgoing,
        interface_outgoing,
        name="node outgoing flows versus link interfaces",
    )


def _validate_reported_node_history(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
    densities: Mapping[str, NDArray[np.float64]],
    fluxes: Mapping[str, NDArray[np.float64]],
    effective_by_node: Mapping[str, NDArray[np.float64]],
) -> list[dict[str, Any]]:
    rows = _report_exact_list(
        report.get("node_movement_flow_history"),
        name="node_movement_flow_history",
    )
    steps = int(arm.coordinates["steps"])
    expected_count = steps * len(arm.network.junctions)
    if len(rows) != expected_count:
        raise FrozenDefinitionMismatch("reported node-history count drifted")
    link_by_id = {link.link_id: link for link in arm.network.links}
    parsed: list[dict[str, Any]] = []
    for ordinal, row_value in enumerate(rows):
        step = ordinal // len(arm.network.junctions)
        node = arm.network.junctions[ordinal % len(arm.network.junctions)]
        row = _report_exact_dict(
            row_value,
            name=f"node_movement_flow_history[{ordinal}]",
        )
        if set(row) != _NODE_ROW_KEYS:
            raise FrozenDefinitionMismatch("reported node-row schema drifted")
        if (
            _report_integer(row["step_index"], name="node step_index") != step
            or type(row["node_id"]) is not str
            or row["node_id"] != node.node_id
            or type(row["node_type"]) is not str
            or row["node_type"] != node.node_type
        ):
            raise FrozenDefinitionMismatch("reported node-row identity or order drifted")
        _validate_reported_link_order(
            row["incoming_link_order"],
            node.incoming_links,
            name="node incoming_link_order",
        )
        _validate_reported_link_order(
            row["outgoing_link_order"],
            node.outgoing_links,
            name="node outgoing_link_order",
        )
        incoming_count = len(node.incoming_links)
        outgoing_count = len(node.outgoing_links)
        matrix = _report_matrix(
            row["movement_flow_rate_matrix"],
            rows=incoming_count,
            columns=outgoing_count,
            name="movement_flow_rate_matrix",
        )
        incoming = _report_vector(
            row["incoming_flow_rates"],
            size=incoming_count,
            name="incoming_flow_rates",
        )
        outgoing = _report_vector(
            row["outgoing_flow_rates"],
            size=outgoing_count,
            name="outgoing_flow_rates",
        )
        raw_incoming = _report_vector(
            row["raw_incoming_demand_rates"],
            size=incoming_count,
            name="raw_incoming_demand_rates",
        )
        raw_outgoing = _report_vector(
            row["raw_outgoing_supply_rates"],
            size=outgoing_count,
            name="raw_outgoing_supply_rates",
        )
        effective_incoming = _report_vector(
            row["effective_incoming_demand_rates"],
            size=incoming_count,
            name="effective_incoming_demand_rates",
        )
        effective_outgoing = _report_vector(
            row["effective_outgoing_supply_rates"],
            size=outgoing_count,
            name="effective_outgoing_supply_rates",
        )
        factors = _report_vector(
            row["movement_capacity_factors"],
            size=incoming_count * outgoing_count,
            name="movement_capacity_factors",
        )
        expected_factors = _expected_node_factors(
            arm,
            node,
            step,
            effective_by_node,
        )
        _require_report_array_identity(
            factors,
            expected_factors,
            name="node movement-capacity factors",
        )
        expected_raw_incoming = np.asarray(
            [
                link_by_id[link_id].fd.demand(densities[link_id][step, -1])
                for link_id in node.incoming_links
            ],
            dtype=np.float64,
        )
        expected_raw_outgoing = np.asarray(
            [
                link_by_id[link_id].fd.supply(densities[link_id][step, 0])
                for link_id in node.outgoing_links
            ],
            dtype=np.float64,
        )
        _require_report_array_identity(
            raw_incoming,
            expected_raw_incoming,
            name="raw node incoming demands",
        )
        _require_report_array_identity(
            raw_outgoing,
            expected_raw_outgoing,
            name="raw node outgoing supplies",
        )
        expected_effective = _expected_node_effective_fields(
            node,
            link_by_id,
            raw_incoming,
            raw_outgoing,
            factors,
        )
        _require_report_array_identity(
            effective_incoming,
            expected_effective[0],
            name="effective node incoming demands",
        )
        _require_report_array_identity(
            effective_outgoing,
            expected_effective[1],
            name="effective node outgoing supplies",
        )
        _validate_node_flow_identities(
            row,
            matrix,
            incoming,
            outgoing,
            fluxes,
            step=step,
        )
        parsed.append(
            {
                "matrix": matrix,
                "incoming": incoming,
                "outgoing": outgoing,
                "effective_incoming": effective_incoming,
                "effective_outgoing": effective_outgoing,
                "factors": factors,
            }
        )
    return parsed


_SOURCE_BOUNDARY_KEYS = frozenset(
    {
        "boundary_kind",
        "link_id",
        "step_index",
        "time_start_model_time_units",
        "time_end_model_time_units",
        "configured_source_demand_rate",
        "source_link_receiving_rate",
        "realized_admitted_rate",
        "realized_admitted_mass",
        "cumulative_admitted_mass",
    }
)
_SINK_BOUNDARY_KEYS = frozenset(
    {
        "boundary_kind",
        "link_id",
        "step_index",
        "time_start_model_time_units",
        "time_end_model_time_units",
        "configured_sink_supply_rate",
        "sink_link_sending_rate",
        "realized_discharged_rate",
        "realized_discharged_mass",
        "cumulative_discharged_mass",
    }
)


def _canonical_boundary_rate(signal: object, time: float, *, name: str) -> float:
    value = signal(time) if callable(signal) else signal
    if isinstance(value, (bool, np.bool_)):
        raise FrozenDefinitionMismatch(f"{name} evaluated to a boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise FrozenDefinitionMismatch(f"{name} is not a real rate") from exc
    if not math.isfinite(result) or result < 0.0:
        raise FrozenDefinitionMismatch(f"{name} is not a finite non-negative rate")
    return result


def _validate_boundary_record_identity(
    record: dict[str, Any],
    *,
    kind: str,
    link_id: str,
    step: int,
    dt: float,
) -> None:
    if (
        type(record.get("boundary_kind")) is not str
        or record["boundary_kind"] != kind
        or type(record.get("link_id")) is not str
        or record["link_id"] != link_id
        or _report_integer(record.get("step_index"), name="boundary step_index")
        != step
        or _report_real(
            record.get("time_start_model_time_units"),
            name="boundary time_start",
        )
        != dt * step
        or _report_real(
            record.get("time_end_model_time_units"),
            name="boundary time_end",
        )
        != dt * (step + 1)
    ):
        raise FrozenDefinitionMismatch("reported boundary identity or time grid drifted")


def _validate_reported_boundaries(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
    densities: Mapping[str, NDArray[np.float64]],
    fluxes: Mapping[str, NDArray[np.float64]],
) -> tuple[NDArray[np.float64], NDArray[np.float64], float, float]:
    records = _report_exact_list(
        report.get("full_boundary_records"),
        name="full_boundary_records",
    )
    steps = int(arm.coordinates["steps"])
    sources = [
        link.link_id
        for link in arm.network.links
        if link.link_id in arm.network.source_demands
    ]
    sinks = [
        link.link_id
        for link in arm.network.links
        if link.link_id in arm.network.sink_supplies
    ]
    expected_count = steps * (len(sources) + len(sinks))
    if len(records) != expected_count:
        raise FrozenDefinitionMismatch("reported boundary count drifted")
    link_by_id = {link.link_id: link for link in arm.network.links}
    cumulative_source = {link_id: 0.0 for link_id in sources}
    cumulative_sink = {link_id: 0.0 for link_id in sinks}
    inflow = np.zeros(steps, dtype=np.float64)
    outflow = np.zeros(steps, dtype=np.float64)
    ordinal = 0
    for step in range(steps):
        time = arm.network.dt * step
        source_masses: list[float] = []
        for link_id in sources:
            record = _report_exact_dict(
                records[ordinal],
                name=f"full_boundary_records[{ordinal}]",
            )
            ordinal += 1
            if set(record) != _SOURCE_BOUNDARY_KEYS:
                raise FrozenDefinitionMismatch("reported source-boundary schema drifted")
            _validate_boundary_record_identity(
                record,
                kind="external_source",
                link_id=link_id,
                step=step,
                dt=arm.network.dt,
            )
            link = link_by_id[link_id]
            configured = _canonical_boundary_rate(
                arm.network.source_demands[link_id],
                time,
                name=f"source_demands[{link_id!r}]",
            )
            receiving = float(link.fd.supply(densities[link_id][step, 0]))
            realized = float(fluxes[link_id][step, 0])
            mass = arm.network.dt * realized
            cumulative_source[link_id] = math.fsum(
                (cumulative_source[link_id], mass)
            )
            expected = {
                "configured_source_demand_rate": configured,
                "source_link_receiving_rate": receiving,
                "realized_admitted_rate": realized,
                "realized_admitted_mass": mass,
                "cumulative_admitted_mass": cumulative_source[link_id],
            }
            for key, value in expected.items():
                if _report_real(record[key], name=f"source boundary {key}") != value:
                    raise FrozenDefinitionMismatch(
                        f"reported source-boundary {key} drifted"
                    )
            if realized != min(configured, receiving):
                raise FrozenDefinitionMismatch("source realized rate is not admissible")
            source_masses.append(mass)
        sink_masses: list[float] = []
        for link_id in sinks:
            record = _report_exact_dict(
                records[ordinal],
                name=f"full_boundary_records[{ordinal}]",
            )
            ordinal += 1
            if set(record) != _SINK_BOUNDARY_KEYS:
                raise FrozenDefinitionMismatch("reported sink-boundary schema drifted")
            _validate_boundary_record_identity(
                record,
                kind="external_sink",
                link_id=link_id,
                step=step,
                dt=arm.network.dt,
            )
            link = link_by_id[link_id]
            configured = _canonical_boundary_rate(
                arm.network.sink_supplies[link_id],
                time,
                name=f"sink_supplies[{link_id!r}]",
            )
            sending = float(link.fd.demand(densities[link_id][step, -1]))
            realized = float(fluxes[link_id][step, -1])
            mass = arm.network.dt * realized
            cumulative_sink[link_id] = math.fsum(
                (cumulative_sink[link_id], mass)
            )
            expected = {
                "configured_sink_supply_rate": configured,
                "sink_link_sending_rate": sending,
                "realized_discharged_rate": realized,
                "realized_discharged_mass": mass,
                "cumulative_discharged_mass": cumulative_sink[link_id],
            }
            for key, value in expected.items():
                if _report_real(record[key], name=f"sink boundary {key}") != value:
                    raise FrozenDefinitionMismatch(
                        f"reported sink-boundary {key} drifted"
                    )
            if realized != min(configured, sending):
                raise FrozenDefinitionMismatch("sink realized rate is not admissible")
            sink_masses.append(mass)
        inflow[step] = math.fsum(source_masses)
        outflow[step] = math.fsum(sink_masses)
    return (
        inflow,
        outflow,
        math.fsum(cumulative_source.values()),
        math.fsum(cumulative_sink.values()),
    )

_MASS_CLOSURE_KEYS = frozenset(
    {
        "equation",
        "initial_mass",
        "final_mass",
        "cumulative_external_inflow_mass",
        "cumulative_external_outflow_mass",
        "cumulative_balance_residual",
        "relative_balance_error",
        "maximum_absolute_step_residual",
        "maximum_absolute_cumulative_residual",
        "configured_absolute_relative_tolerance",
        "stepwise_pass",
        "cumulative_pass",
        "status",
        "steps",
    }
)
_MASS_STEP_KEYS = frozenset(
    {
        "step_index",
        "time_start_model_time_units",
        "time_end_model_time_units",
        "mass_before",
        "external_inflow_mass",
        "external_outflow_mass",
        "internal_source_mass",
        "mass_after",
        "step_balance_residual",
        "cumulative_external_inflow_mass",
        "cumulative_external_outflow_mass",
        "cumulative_internal_source_mass",
        "cumulative_balance_residual",
    }
)


def _reported_density_mass(
    arm: FrozenArmDefinition,
    densities: Mapping[str, NDArray[np.float64]],
    time_index: int,
) -> float:
    return math.fsum(
        math.fsum(
            float(value) * link.dx
            for value in densities[link.link_id][time_index]
        )
        for link in arm.network.links
    )


def _require_residual_recurrence(
    actual: float,
    previous: float,
    step_residual: float,
    *,
    name: str,
) -> None:
    expected = math.fsum((previous, step_residual))
    scale = max(1.0, abs(actual), abs(previous), abs(step_residual))
    tolerance = 512.0 * np.finfo(np.float64).eps * scale
    if abs(actual - expected) > tolerance:
        raise FrozenDefinitionMismatch(f"{name} recurrence drifted")


def _validate_reported_mass_closure(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
    densities: Mapping[str, NDArray[np.float64]],
    inflow_by_step: NDArray[np.float64],
    outflow_by_step: NDArray[np.float64],
    boundary_cumulative_inflow: float,
    boundary_cumulative_outflow: float,
) -> dict[str, Any]:
    closure = _report_exact_dict(
        report.get("mass_closure"),
        name="mass_closure",
    )
    if set(closure) != _MASS_CLOSURE_KEYS:
        raise FrozenDefinitionMismatch("reported mass-closure schema drifted")
    if closure["equation"] != (
        "final_mass = initial_mass + cumulative_external_inflow_mass "
        "- cumulative_external_outflow_mass"
    ):
        raise FrozenDefinitionMismatch("reported mass-closure equation drifted")
    steps = int(arm.coordinates["steps"])
    step_rows = _report_exact_list(closure["steps"], name="mass_closure.steps")
    if len(step_rows) != steps:
        raise FrozenDefinitionMismatch("reported mass-step count drifted")

    initial_mass = _report_real(closure["initial_mass"], name="initial_mass")
    density_initial = _reported_density_mass(arm, densities, 0)
    if initial_mass != density_initial:
        raise FrozenDefinitionMismatch("initial mass disagrees with density histories")
    previous_mass = initial_mass
    cumulative_inflow = 0.0
    cumulative_outflow = 0.0
    cumulative_source = 0.0
    previous_cumulative_residual = 0.0
    step_residuals: list[float] = []
    cumulative_residuals: list[float] = []
    step_pass_flags: list[bool] = []
    cumulative_pass_flags: list[bool] = []
    tolerance = arm.network.mass_balance_tolerance
    for index, row_value in enumerate(step_rows):
        row = _report_exact_dict(
            row_value,
            name=f"mass_closure.steps[{index}]",
        )
        if set(row) != _MASS_STEP_KEYS:
            raise FrozenDefinitionMismatch("reported mass-step schema drifted")
        if _report_integer(row["step_index"], name="mass step_index") != index:
            raise FrozenDefinitionMismatch("reported mass-step order drifted")
        start = _report_real(
            row["time_start_model_time_units"],
            name="mass-step time_start",
        )
        end = _report_real(
            row["time_end_model_time_units"],
            name="mass-step time_end",
        )
        if start != arm.network.dt * index or end != arm.network.dt * (index + 1):
            raise FrozenDefinitionMismatch("reported mass-step time grid drifted")
        fields = {
            key: _report_real(row[key], name=f"mass step {key}")
            for key in _MASS_STEP_KEYS
            if key
            not in {
                "step_index",
                "time_start_model_time_units",
                "time_end_model_time_units",
            }
        }
        if fields["mass_before"] != previous_mass:
            raise FrozenDefinitionMismatch("reported mass_before recurrence drifted")
        if fields["mass_before"] != _reported_density_mass(arm, densities, index):
            raise FrozenDefinitionMismatch("mass_before disagrees with density histories")
        if fields["mass_after"] != _reported_density_mass(
            arm,
            densities,
            index + 1,
        ):
            raise FrozenDefinitionMismatch("mass_after disagrees with density histories")
        if (
            fields["external_inflow_mass"] != float(inflow_by_step[index])
            or fields["external_outflow_mass"] != float(outflow_by_step[index])
        ):
            raise FrozenDefinitionMismatch("mass step disagrees with boundary records")
        if fields["internal_source_mass"] != 0.0:
            raise FrozenDefinitionMismatch("internal source mass must remain zero")
        expected_residual = math.fsum(
            (
                fields["mass_after"],
                -fields["mass_before"],
                -fields["external_inflow_mass"],
                fields["external_outflow_mass"],
                -fields["internal_source_mass"],
            )
        )
        if fields["step_balance_residual"] != expected_residual:
            raise FrozenDefinitionMismatch("reported step mass residual drifted")
        cumulative_inflow = math.fsum(
            (cumulative_inflow, fields["external_inflow_mass"])
        )
        cumulative_outflow = math.fsum(
            (cumulative_outflow, fields["external_outflow_mass"])
        )
        cumulative_source = math.fsum(
            (cumulative_source, fields["internal_source_mass"])
        )
        for key, expected in (
            ("cumulative_external_inflow_mass", cumulative_inflow),
            ("cumulative_external_outflow_mass", cumulative_outflow),
            ("cumulative_internal_source_mass", cumulative_source),
        ):
            if fields[key] != expected:
                raise FrozenDefinitionMismatch(f"reported {key} recurrence drifted")
        expected_cumulative_residual = math.fsum(
            (
                fields["mass_after"],
                -initial_mass,
                -cumulative_inflow,
                cumulative_outflow,
                -cumulative_source,
            )
        )
        if fields["cumulative_balance_residual"] != expected_cumulative_residual:
            raise FrozenDefinitionMismatch("reported cumulative mass residual drifted")
        _require_residual_recurrence(
            fields["cumulative_balance_residual"],
            previous_cumulative_residual,
            fields["step_balance_residual"],
            name="cumulative balance residual",
        )
        step_scale = max(
            1.0,
            abs(fields["mass_before"]),
            abs(fields["mass_after"]),
            fields["external_inflow_mass"],
            fields["external_outflow_mass"],
        )
        cumulative_scale = max(
            1.0,
            abs(initial_mass),
            abs(fields["mass_after"]),
            cumulative_inflow,
            cumulative_outflow,
        )
        step_pass_flags.append(
            abs(fields["step_balance_residual"]) <= tolerance * step_scale
        )
        cumulative_pass_flags.append(
            abs(fields["cumulative_balance_residual"])
            <= tolerance * cumulative_scale
        )
        step_residuals.append(fields["step_balance_residual"])
        cumulative_residuals.append(fields["cumulative_balance_residual"])
        previous_mass = fields["mass_after"]
        previous_cumulative_residual = fields["cumulative_balance_residual"]

    final_mass = previous_mass
    final_cumulative_residual = previous_cumulative_residual
    for name, actual, expected in (
        ("cumulative inflow", cumulative_inflow, boundary_cumulative_inflow),
        ("cumulative outflow", cumulative_outflow, boundary_cumulative_outflow),
    ):
        scale = max(1.0, abs(actual), abs(expected))
        roundoff = 512.0 * np.finfo(np.float64).eps * scale
        if abs(actual - expected) > roundoff:
            raise FrozenDefinitionMismatch(f"{name} disagrees with boundaries")
    relative_scale = max(
        math.fsum((abs(initial_mass), cumulative_inflow, cumulative_source)),
        np.finfo(np.float64).eps,
    )
    expected_top = {
        "initial_mass": initial_mass,
        "final_mass": final_mass,
        "cumulative_external_inflow_mass": cumulative_inflow,
        "cumulative_external_outflow_mass": cumulative_outflow,
        "cumulative_balance_residual": final_cumulative_residual,
        "relative_balance_error": abs(final_cumulative_residual) / relative_scale,
        "maximum_absolute_step_residual": max(
            (abs(value) for value in step_residuals),
            default=0.0,
        ),
        "maximum_absolute_cumulative_residual": max(
            (abs(value) for value in cumulative_residuals),
            default=0.0,
        ),
        "configured_absolute_relative_tolerance": tolerance,
    }
    for key, expected in expected_top.items():
        if _report_real(closure[key], name=f"mass_closure.{key}") != expected:
            raise FrozenDefinitionMismatch(f"reported mass-closure {key} drifted")
    expected_step_pass = all(step_pass_flags)
    expected_cumulative_pass = all(cumulative_pass_flags)
    if (
        _report_boolean(closure["stepwise_pass"], name="stepwise_pass")
        is not expected_step_pass
        or _report_boolean(closure["cumulative_pass"], name="cumulative_pass")
        is not expected_cumulative_pass
    ):
        raise FrozenDefinitionMismatch("reported mass-closure flags drifted")
    expected_status = (
        "PASS" if expected_step_pass and expected_cumulative_pass else "FAIL"
    )
    if type(closure["status"]) is not str or closure["status"] != expected_status:
        raise FrozenDefinitionMismatch("reported mass-closure status drifted")
    return closure


_HARD_CONSTRAINT_KEYS = frozenset(
    {
        "negative_flow_count",
        "nonfinite_state_or_flow_count",
        "density_below_zero_count",
        "density_above_jam_count",
        "factor_out_of_range_count",
        "demand_excess_count",
        "supply_excess_count",
    }
)


def _validate_reported_hard_constraints(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
    densities: Mapping[str, NDArray[np.float64]],
    fluxes: Mapping[str, NDArray[np.float64]],
    node_rows: Sequence[Mapping[str, Any]],
) -> dict[str, int]:
    hard = _report_exact_dict(
        report.get("hard_constraint_counts"),
        name="hard_constraint_counts",
    )
    if set(hard) != _HARD_CONSTRAINT_KEYS:
        raise FrozenDefinitionMismatch("reported hard-constraint schema drifted")
    fd_by_link = {link.link_id: link.fd for link in arm.network.links}
    negative = sum(int(np.count_nonzero(values < 0.0)) for values in fluxes.values())
    nonfinite = sum(
        int(np.count_nonzero(~np.isfinite(values)))
        for values in (*densities.values(), *fluxes.values())
    )
    density_below = sum(
        int(np.count_nonzero(values < 0.0)) for values in densities.values()
    )
    density_above = sum(
        int(np.count_nonzero(values > fd_by_link[link_id].jam_density))
        for link_id, values in densities.items()
    )
    factor_out = 0
    demand_excess = 0
    supply_excess = 0
    for row in node_rows:
        matrix = row["matrix"]
        incoming = row["incoming"]
        outgoing = row["outgoing"]
        effective_incoming = row["effective_incoming"]
        effective_outgoing = row["effective_outgoing"]
        factors = row["factors"]
        negative += int(np.count_nonzero(matrix < 0.0))
        nonfinite += int(np.count_nonzero(~np.isfinite(matrix)))
        factor_out += int(np.count_nonzero((factors < 0.0) | (factors > 1.0)))
        incoming_tol = (
            32.0
            * np.finfo(np.float64).eps
            * np.maximum(1.0, np.maximum(incoming, effective_incoming))
        )
        outgoing_tol = (
            32.0
            * np.finfo(np.float64).eps
            * np.maximum(1.0, np.maximum(outgoing, effective_outgoing))
        )
        demand_excess += int(
            np.count_nonzero(incoming > effective_incoming + incoming_tol)
        )
        supply_excess += int(
            np.count_nonzero(outgoing > effective_outgoing + outgoing_tol)
        )
    expected = {
        "negative_flow_count": negative,
        "nonfinite_state_or_flow_count": nonfinite,
        "density_below_zero_count": density_below,
        "density_above_jam_count": density_above,
        "factor_out_of_range_count": factor_out,
        "demand_excess_count": demand_excess,
        "supply_excess_count": supply_excess,
    }
    for key, value in expected.items():
        if _report_integer(hard[key], name=f"hard_constraint_counts.{key}") != value:
            raise FrozenDefinitionMismatch(f"reported hard constraint {key} drifted")
    return expected


def _reported_positive_adjacency(
    arm: FrozenArmDefinition,
    effective_by_node: Mapping[str, NDArray[np.float64]],
    *,
    step_index: int | None,
) -> dict[str, set[str]]:
    adjacency = {link.link_id: set() for link in arm.network.links}
    steps = int(arm.coordinates["steps"])
    for node in arm.network.junctions:
        if node.node_type != "mutual_restriction_partial_fifo":
            for incoming in node.incoming_links:
                adjacency[incoming].update(node.outgoing_links)
            continue
        ratios = np.asarray(node.turning_ratios, dtype=np.float64)
        if node.node_id in effective_by_node:
            table = effective_by_node[node.node_id]
        else:
            table = np.stack(
                [
                    np.asarray(
                        node.factors_at(arm.network.dt * step),
                        dtype=np.float64,
                    )
                    for step in range(steps)
                ]
            )
        if step_index is None:
            active = np.any(table > 0.0, axis=0).reshape(ratios.shape)
        else:
            active = (table[step_index] > 0.0).reshape(ratios.shape)
        for i, incoming in enumerate(node.incoming_links):
            for j, outgoing in enumerate(node.outgoing_links):
                if ratios[i, j] > 0.0 and bool(active[i, j]):
                    adjacency[incoming].add(outgoing)
    return adjacency


def _validate_reported_cycle_audit(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
    effective_by_node: Mapping[str, NDArray[np.float64]],
) -> None:
    steps = int(arm.coordinates["steps"])
    expected_events = [
        step
        for step in range(steps)
        if _adjacency_has_cycle(
            _reported_positive_adjacency(
                arm,
                effective_by_node,
                step_index=step,
            )
        )
    ]
    expected_union = _adjacency_has_cycle(
        _reported_positive_adjacency(
            arm,
            effective_by_node,
            step_index=None,
        )
    )
    observed_union = _report_boolean(
        report.get("horizon_union_positive_movement_graph_has_cycle"),
        name="horizon_union_positive_movement_graph_has_cycle",
    )
    observed_events = _report_exact_list(
        report.get("positive_capacity_cycle_event_steps"),
        name="positive_capacity_cycle_event_steps",
    )
    parsed_events = [
        _report_integer(value, name=f"cycle event step[{index}]")
        for index, value in enumerate(observed_events)
    ]
    if observed_union is not expected_union or parsed_events != expected_events:
        raise FrozenDefinitionMismatch("reported positive-movement cycle audit drifted")


_CONFLICT_AUDIT_KEYS = frozenset(
    {
        "audit_graph",
        "positive_capacity_condition",
        "conflicting_positive_capacity_event_count",
        "events",
    }
)
_CONFLICT_EVENT_KEYS = frozenset(
    {
        "step_index",
        "time_start_model_time_units",
        "node_id",
        "left_movement",
        "right_movement",
        "left_effective_factor",
        "right_effective_factor",
    }
)


def _validate_conflict_event_schema(value: Any, *, ordinal: int) -> dict[str, Any]:
    event = _report_exact_dict(value, name=f"conflict events[{ordinal}]")
    if set(event) != _CONFLICT_EVENT_KEYS:
        raise FrozenDefinitionMismatch("reported conflict-event schema drifted")
    _report_integer(event["step_index"], name="conflict step_index")
    _report_real(event["time_start_model_time_units"], name="conflict time_start")
    if type(event["node_id"]) is not str:
        raise FrozenDefinitionMismatch("conflict node_id must be an exact string")
    for key in ("left_movement", "right_movement"):
        movement = _report_exact_list(event[key], name=f"conflict {key}")
        if len(movement) != 2 or any(type(item) is not str for item in movement):
            raise FrozenDefinitionMismatch(f"conflict {key} schema drifted")
    _report_real(event["left_effective_factor"], name="left_effective_factor")
    _report_real(event["right_effective_factor"], name="right_effective_factor")
    return event


def _validate_reported_conflict_audit(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
    effective_by_node: Mapping[str, NDArray[np.float64]],
    order_by_node: Mapping[str, tuple[SignalMovement, ...]],
) -> None:
    audit = _report_exact_dict(
        report.get("canonical_conflict_audit"),
        name="canonical_conflict_audit",
    )
    if set(audit) != _CONFLICT_AUDIT_KEYS:
        raise FrozenDefinitionMismatch("reported conflict-audit schema drifted")
    expected_events: list[dict[str, Any]] = []
    for plan in arm.plans:
        order = order_by_node[plan.node_id]
        index_by_movement = {
            movement: index for index, movement in enumerate(order)
        }
        table = effective_by_node[plan.node_id]
        for step in range(table.shape[0]):
            for left, right in arm.canonical_conflicts:
                left_factor = float(table[step, index_by_movement[left]])
                right_factor = float(table[step, index_by_movement[right]])
                if left_factor > 0.0 and right_factor > 0.0:
                    expected_events.append(
                        {
                            "step_index": step,
                            "time_start_model_time_units": step * arm.network.dt,
                            "node_id": plan.node_id,
                            "left_movement": _movement_payload(left),
                            "right_movement": _movement_payload(right),
                            "left_effective_factor": left_factor,
                            "right_effective_factor": right_factor,
                        }
                    )
    observed_events = _report_exact_list(audit["events"], name="conflict events")
    for ordinal, event in enumerate(observed_events):
        _validate_conflict_event_schema(event, ordinal=ordinal)
    expected = {
        "audit_graph": "canonical_conflict_graph",
        "positive_capacity_condition": "effective_factor > 0",
        "conflicting_positive_capacity_event_count": len(expected_events),
        "events": expected_events,
    }
    _report_integer(
        audit["conflicting_positive_capacity_event_count"],
        name="conflicting_positive_capacity_event_count",
    )
    if audit != expected:
        raise FrozenDefinitionMismatch("reported canonical conflict audit drifted")

def _validate_complete_arm_report(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
) -> None:
    densities, fluxes = _validate_reported_link_histories(arm, report)
    effective_by_node, order_by_node = _validate_reported_signal_history(
        arm,
        report,
    )
    node_rows = _validate_reported_node_history(
        arm,
        report,
        densities,
        fluxes,
        effective_by_node,
    )
    (
        inflow_by_step,
        outflow_by_step,
        cumulative_inflow,
        cumulative_outflow,
    ) = _validate_reported_boundaries(
        arm,
        report,
        densities,
        fluxes,
    )
    closure = _validate_reported_mass_closure(
        arm,
        report,
        densities,
        inflow_by_step,
        outflow_by_step,
        cumulative_inflow,
        cumulative_outflow,
    )
    hard = _validate_reported_hard_constraints(
        arm,
        report,
        densities,
        fluxes,
        node_rows,
    )
    _validate_reported_cycle_audit(arm, report, effective_by_node)
    _validate_reported_conflict_audit(
        arm,
        report,
        effective_by_node,
        order_by_node,
    )

    endpoint = _report_exact_dict(
        report.get("endpoint"),
        name="reported endpoint",
    )
    if set(endpoint) != {"kind", "value_model_mass_units"}:
        raise FrozenDefinitionMismatch("reported endpoint schema drifted")
    endpoint_value = _report_real(
        endpoint["value_model_mass_units"],
        name="reported endpoint value",
    )
    observed_endpoint = _reported_endpoint_value(arm, report)
    if endpoint_value != observed_endpoint:
        raise FrozenDefinitionMismatch("reported endpoint does not replay from raw rows")

    unified = _report_boolean(
        report.get("unified_topology_signal_incident_partial_fifo_same_run"),
        name="unified_topology_signal_incident_partial_fifo_same_run",
    )
    expected_execution_pass = (
        closure["status"] == "PASS"
        and all(value == 0 for value in hard.values())
        and unified
    )
    expected_status = "PASS" if expected_execution_pass else "FAIL"
    if (
        type(report.get("execution_status")) is not str
        or report["execution_status"] != expected_status
    ):
        raise FrozenDefinitionMismatch("arm execution status is inconsistent")

def _validate_error_arm_report(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
) -> None:
    endpoint = _mapping(report.get("endpoint"), name="ERROR endpoint")
    if endpoint != {
        "kind": arm.endpoint_kind,
        "value_model_mass_units": None,
    }:
        raise FrozenDefinitionMismatch("ERROR endpoint schema drifted")
    if report.get("unified_topology_signal_incident_partial_fifo_same_run") is not False:
        raise FrozenDefinitionMismatch("ERROR arm cannot assert unified execution")
    if report.get("horizon_union_positive_movement_graph_has_cycle") is not None:
        raise FrozenDefinitionMismatch("ERROR arm cycle status must be unassessed")
    if report.get("positive_capacity_cycle_event_steps") != []:
        raise FrozenDefinitionMismatch("ERROR arm cycle events must be empty")
    if report.get("canonical_conflict_audit") != {
        "audit_graph": "canonical_conflict_graph",
        "positive_capacity_condition": "effective_factor > 0",
        "conflicting_positive_capacity_event_count": None,
        "events": [],
        "status": "NOT_ASSESSED",
    }:
        raise FrozenDefinitionMismatch("ERROR conflict-audit schema drifted")
    hard = _mapping(report.get("hard_constraint_counts"), name="ERROR hard counts")
    expected_hard_keys = {
        "negative_flow_count",
        "nonfinite_state_or_flow_count",
        "density_below_zero_count",
        "density_above_jam_count",
        "factor_out_of_range_count",
        "demand_excess_count",
        "supply_excess_count",
    }
    if set(hard) != expected_hard_keys or any(value is not None for value in hard.values()):
        raise FrozenDefinitionMismatch("ERROR hard constraints must be unassessed")
    if report.get("mass_closure") != {
        "status": "NOT_ASSESSED",
        "stepwise_pass": None,
        "cumulative_pass": None,
        "steps": [],
    }:
        raise FrozenDefinitionMismatch("ERROR mass-closure schema drifted")
    for key, expected in (
        ("full_boundary_records", []),
        ("link_density_history", {}),
        ("link_interface_flow_history", {}),
        ("node_movement_flow_history", []),
        ("signal_transition_and_factor_history", {}),
    ):
        if report.get(key) != expected or type(report.get(key)) is not type(expected):
            raise FrozenDefinitionMismatch(f"ERROR {key} must be an exact empty value")
    error = _mapping(report.get("error"), name="ERROR record")
    if set(error) != {"stage", "exception_type", "message"}:
        raise FrozenDefinitionMismatch("ERROR record schema drifted")
    if any(type(error[key]) is not str for key in error):
        raise FrozenDefinitionMismatch("ERROR record strings must have exact type")
    if not error["stage"] or not error["exception_type"] or len(error["message"]) > 2000:
        raise FrozenDefinitionMismatch("ERROR record values are invalid")

def _validate_report_arm_identity(
    arm: FrozenArmDefinition,
    report: Mapping[str, Any],
) -> None:
    if type(report) is not dict:
        raise FrozenDefinitionMismatch("each retained arm report must be an exact dict")
    common_keys = {
        "case_id",
        "arm_id",
        "execution_status",
        "definition_sha256",
        "specification_sha256",
        "analysis_contract_sha256",
        "coordinates",
        "scientific_scope",
        "network_domain",
        "time_basis",
        "start_time_model_time_units",
        "duration_model_time_units",
        "seconds_per_model_time_unit",
        "duration_minutes",
        "endpoint",
        "unified_topology_signal_incident_partial_fifo_same_run",
        "positive_movement_cycle_definition",
        "horizon_union_positive_movement_graph_has_cycle",
        "positive_capacity_cycle_event_steps",
        "canonical_conflict_audit",
        "hard_constraint_counts",
        "mass_closure",
        "full_boundary_records",
        "link_density_history",
        "link_interface_flow_history",
        "node_movement_flow_history",
        "signal_transition_and_factor_history",
    }
    expected_keys = common_keys | (
        {"error"} if report.get("execution_status") == "ERROR" else set()
    )
    if set(report) != expected_keys:
        raise FrozenDefinitionMismatch("retained arm report schema drifted")
    if (
        report.get("case_id") != arm.case_id
        or report.get("arm_id") != arm.arm_id
        or report.get("definition_sha256") != arm.definition_sha256
        or report.get("specification_sha256") != arm.specification_sha256
        or report.get("analysis_contract_sha256") != arm.analysis_contract_sha256
        or not _exact_json_tree_equal(
            report.get("coordinates"),
            dict(arm.coordinates),
        )
    ):
        raise FrozenDefinitionMismatch("retained arm identity differs from canonical")
    start_time = _report_real(
        report.get("start_time_model_time_units"),
        name="start_time_model_time_units",
    )
    duration = _report_real(
        report.get("duration_model_time_units"),
        name="duration_model_time_units",
    )
    if (
        report.get("scientific_scope") != "software_model_falsification_only"
        or report.get("network_domain") != "road_transportation_network_only"
        or report.get("time_basis") != "model_time_units"
        or start_time != 0.0
        or duration != arm.network.dt * int(arm.coordinates["steps"])
        or report.get("seconds_per_model_time_unit") is not None
        or report.get("duration_minutes") is not None
    ):
        raise FrozenDefinitionMismatch("retained arm scope or time metadata drifted")
    if report.get("positive_movement_cycle_definition") != (
        "horizon_union_of_positive_beta_movements_with_effective_factor_"
        "positive_in_at_least_one_step"
    ):
        raise FrozenDefinitionMismatch("retained arm cycle definition drifted")
    endpoint = _mapping(report.get("endpoint"), name="reported endpoint")
    if endpoint.get("kind") != arm.endpoint_kind:
        raise FrozenDefinitionMismatch("retained arm endpoint kind drifted")

_REPORT_TOP_LEVEL_KEYS = frozenset(
    {
        "report_schema_version",
        "document_id",
        "status",
        "execution_phase",
        "formal_replay_claimed",
        "specification_path",
        "specification_sha256",
        "analysis_contract_sha256",
        "arm_definition_manifest_sha256",
        "report_content_sha256",
        "network_domain",
        "terminology",
        "scientific_scope",
        "time_basis",
        "seconds_per_model_time_unit",
        "duration_minutes",
        "physical_calibration_status",
        "external_preregistration",
        "gate_status",
        "execution_integrity_status",
        "scientific_falsification_status",
        "empirical_cascade_claim_supported",
        "causal_intervention_claim_supported",
        "field_control_claim_supported",
        "nature_or_subjournal_readiness_claim_supported",
        "scheduled_arm_count",
        "retained_arm_count",
        "error_arm_count",
        "failed_arm_count",
        "null_nonreversal_and_threshold_failures_retained",
        "case_assessments",
        "arms",
    }
)


def _validate_report_top_level_claims(
    report: Mapping[str, Any],
    specification: FrozenV8Specification,
) -> None:
    if set(report) != _REPORT_TOP_LEVEL_KEYS:
        raise FrozenDefinitionMismatch("top-level report schema drifted")
    if (
        report.get("report_schema_version") != "0.8.1"
        or report.get("document_id") != "T1-INTEGRATED-FALSIFICATION-v8"
        or report.get("execution_phase")
        != "development_validation_not_formal_repository_evidence_replay"
        or report.get("formal_replay_claimed") is not False
        or report.get("specification_path")
        != "configs/physics/t1_integrated_falsification_v8.yaml"
        or report.get("specification_sha256") != specification.sha256
        or report.get("analysis_contract_sha256")
        != specification.analysis_contract_sha256
        or report.get("network_domain") != "road_transportation_network_only"
        or report.get("terminology")
        != "scientific_falsification_and_numerical_integrity_only"
        or report.get("scientific_scope") != "software_model_falsification_only"
        or report.get("time_basis") != "model_time_units"
        or report.get("seconds_per_model_time_unit") is not None
        or report.get("duration_minutes") is not None
        or report.get("physical_calibration_status") != "BLOCKED"
        or report.get("external_preregistration") is not False
        or report.get("gate_status") != "NOT_ASSESSED"
        or report.get("empirical_cascade_claim_supported") is not False
        or report.get("causal_intervention_claim_supported") is not False
        or report.get("field_control_claim_supported") is not False
        or report.get("nature_or_subjournal_readiness_claim_supported") is not False
        or report.get("null_nonreversal_and_threshold_failures_retained") is not True
    ):
        raise FrozenDefinitionMismatch("top-level frozen claims or scope drifted")


def _validate_report_content_seal(
    report: Mapping[str, Any],
    expected_content_sha256: str | None,
) -> None:
    content_sha = report.get("report_content_sha256")
    if (
        type(content_sha) is not str
        or len(content_sha) != 64
        or any(ch not in "0123456789abcdef" for ch in content_sha)
        or content_sha != _report_content_sha256(report)
    ):
        raise FrozenDefinitionMismatch("report content SHA-256 mismatch")
    if expected_content_sha256 is None:
        return
    if (
        type(expected_content_sha256) is not str
        or len(expected_content_sha256) != 64
        or any(ch not in "0123456789abcdef" for ch in expected_content_sha256)
    ):
        raise ValueError("expected content SHA-256 must be lowercase hexadecimal")
    if content_sha != expected_content_sha256:
        raise FrozenDefinitionMismatch("report differs from expected content SHA-256")

def _replay_report_assessments(
    specification: FrozenV8Specification,
    retained: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    cases = _cases_by_id(specification.document)
    expected_assessments: list[dict[str, Any]] = []
    for case_id, assessment_function in (
        (CF1_ID, _cf1_assessment),
        (CF2_ID, _cf2_assessment),
        (CF3_ID, _cf3_assessment),
    ):
        case_reports = _case_arm_reports(retained, case_id)
        expected_assessments.append(
            _error_case_assessment(case_id, case_reports)
            if any(item["execution_status"] == "ERROR" for item in case_reports)
            else assessment_function(cases[case_id], case_reports)
        )
    return expected_assessments


def _validate_report_counts_and_status(
    report: Mapping[str, Any],
    arms: Sequence[FrozenArmDefinition],
    retained: Sequence[Mapping[str, Any]],
    expected_assessments: Sequence[Mapping[str, Any]],
) -> None:
    errors = sum(item["execution_status"] == "ERROR" for item in retained)
    failures = sum(item["execution_status"] == "FAIL" for item in retained)
    counts = {
        "scheduled_arm_count": _report_integer(
            report.get("scheduled_arm_count"),
            name="scheduled_arm_count",
        ),
        "retained_arm_count": _report_integer(
            report.get("retained_arm_count"),
            name="retained_arm_count",
        ),
        "error_arm_count": _report_integer(
            report.get("error_arm_count"),
            name="error_arm_count",
        ),
        "failed_arm_count": _report_integer(
            report.get("failed_arm_count"),
            name="failed_arm_count",
        ),
    }
    if counts != {
        "scheduled_arm_count": len(arms),
        "retained_arm_count": len(retained),
        "error_arm_count": errors,
        "failed_arm_count": failures,
    }:
        raise FrozenDefinitionMismatch("top-level retained-arm counts drifted")
    if not _exact_json_tree_equal(
        report.get("case_assessments"),
        list(expected_assessments),
    ):
        raise FrozenDefinitionMismatch("case assessments do not replay from retained arms")
    execution_status = "ERROR" if errors else ("FAIL" if failures else "PASS")
    scientific_status = (
        "NOT_ASSESSED"
        if errors
        else (
            "PASS"
            if all(item["status"] == "PASS" for item in expected_assessments)
            else "FAIL"
        )
    )
    overall_status = (
        "ERROR"
        if errors
        else (
            "PASS"
            if execution_status == "PASS" and scientific_status == "PASS"
            else "FAIL"
        )
    )
    if (
        report.get("execution_integrity_status") != execution_status
        or report.get("scientific_falsification_status") != scientific_status
        or report.get("status") != overall_status
    ):
        raise FrozenDefinitionMismatch("top-level status derivation drifted")


def validate_t1_integrated_v8_report(
    report: dict[str, Any],
    specification_path: str | Path = FROZEN_V8_SPEC_PATH,
    *,
    expected_content_sha256: str | None = None,
) -> None:
    """Independently validate a complete retained v8 report and its content seal."""

    if type(report) is not dict:
        raise TypeError("report must be an exact dict")
    try:
        json.dumps(
            report,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise FrozenDefinitionMismatch("report is not finite JSON") from exc
    _validate_report_content_seal(report, expected_content_sha256)
    specification = load_frozen_v8_specification(specification_path)
    _validate_report_top_level_claims(report, specification)
    arms = _build_arms(specification)
    expected_manifest = _json_sha256(
        {
            "arms": [
                {
                    "arm_id": arm.arm_id,
                    "definition_sha256": arm.definition_sha256,
                }
                for arm in arms
            ]
        }
    )
    if report.get("arm_definition_manifest_sha256") != expected_manifest:
        raise FrozenDefinitionMismatch("arm-definition manifest SHA-256 mismatch")
    retained = report.get("arms")
    if type(retained) is not list or len(retained) != len(arms):
        raise FrozenDefinitionMismatch("report must retain all 28 arms")
    for arm, arm_report in zip(arms, retained, strict=True):
        _validate_report_arm_identity(arm, arm_report)
        if arm_report["execution_status"] == "ERROR":
            _validate_error_arm_report(arm, arm_report)
        elif arm_report["execution_status"] in {"PASS", "FAIL"}:
            _validate_complete_arm_report(arm, arm_report)
        else:
            raise FrozenDefinitionMismatch("unknown arm execution status")
    expected_assessments = _replay_report_assessments(specification, retained)
    _validate_report_counts_and_status(
        report,
        arms,
        retained,
        expected_assessments,
    )

def run_t1_integrated_v8_falsification(
    specification_path: str | Path = FROZEN_V8_SPEC_PATH,
) -> dict[str, Any]:
    """Run every frozen arm and return complete development-stage evidence.

    The returned object is JSON-safe.  It explicitly does not claim that this
    invocation is a formal replay; formal evidence additionally requires the
    repository-level source/evidence revision protocol.
    """

    specification = load_frozen_v8_specification(specification_path)
    arms = _build_arms(specification)
    canonical_by_id = {arm.arm_id: arm for arm in arms}
    arm_reports: list[dict[str, Any]] = []
    for arm in arms:
        try:
            arm_report = _execute_with_canonical(arm, canonical_by_id)
        except Exception as exc:
            arm_report = _arm_error_report(
                arm,
                exc,
                stage="numerical_execution_or_arm_reporting",
            )
        arm_reports.append(arm_report)

    cases = _cases_by_id(specification.document)
    assessment_functions = (
        (CF1_ID, _cf1_assessment),
        (CF2_ID, _cf2_assessment),
        (CF3_ID, _cf3_assessment),
    )
    assessments: list[dict[str, Any]] = []
    for case_id, assessment_function in assessment_functions:
        retained = _case_arm_reports(arm_reports, case_id)
        if any(report["execution_status"] == "ERROR" for report in retained):
            assessment = _error_case_assessment(case_id, retained)
        else:
            assessment = assessment_function(cases[case_id], retained)
        assessments.append(assessment)

    error_arm_count = sum(
        report["execution_status"] == "ERROR" for report in arm_reports
    )
    failed_arm_count = sum(
        report["execution_status"] == "FAIL" for report in arm_reports
    )
    if error_arm_count:
        execution_integrity_status = "ERROR"
        scientific_falsification_status = "NOT_ASSESSED"
        overall_status = "ERROR"
    else:
        execution_integrity_status = "FAIL" if failed_arm_count else "PASS"
        scientific_falsification_status = (
            "PASS"
            if all(assessment["status"] == "PASS" for assessment in assessments)
            else "FAIL"
        )
        overall_status = (
            "PASS"
            if execution_integrity_status == "PASS"
            and scientific_falsification_status == "PASS"
            else "FAIL"
        )
    arm_manifest = _json_sha256(
        {
            "arms": [
                {
                    "arm_id": arm.arm_id,
                    "definition_sha256": arm.definition_sha256,
                }
                for arm in arms
            ]
        }
    )
    report = {
        "report_schema_version": "0.8.1",
        "document_id": "T1-INTEGRATED-FALSIFICATION-v8",
        "status": overall_status,
        "execution_phase": (
            "development_validation_not_formal_repository_evidence_replay"
        ),
        "formal_replay_claimed": False,
        "specification_path": (
            "configs/physics/t1_integrated_falsification_v8.yaml"
        ),
        "specification_sha256": specification.sha256,
        "analysis_contract_sha256": specification.analysis_contract_sha256,
        "arm_definition_manifest_sha256": arm_manifest,
        "network_domain": "road_transportation_network_only",
        "terminology": (
            "scientific_falsification_and_numerical_integrity_only"
        ),
        "scientific_scope": "software_model_falsification_only",
        "time_basis": "model_time_units",
        "seconds_per_model_time_unit": None,
        "duration_minutes": None,
        "physical_calibration_status": "BLOCKED",
        "external_preregistration": False,
        "gate_status": "NOT_ASSESSED",
        "execution_integrity_status": execution_integrity_status,
        "scientific_falsification_status": scientific_falsification_status,
        "empirical_cascade_claim_supported": False,
        "causal_intervention_claim_supported": False,
        "field_control_claim_supported": False,
        "nature_or_subjournal_readiness_claim_supported": False,
        "scheduled_arm_count": len(arms),
        "retained_arm_count": len(arm_reports),
        "error_arm_count": error_arm_count,
        "failed_arm_count": failed_arm_count,
        "null_nonreversal_and_threshold_failures_retained": True,
        "case_assessments": assessments,
        "arms": arm_reports,
    }
    report["report_content_sha256"] = _report_content_sha256(report)
    validate_t1_integrated_v8_report(
        report,
        specification_path,
    )
    return report
