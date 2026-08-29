"""Replay two production v0.3 matrices as a diagnostic method pair (v0.4).

This module is intentionally a narrow wrapper.  It accepts raw evidence, calls
the production v0.3 verifier itself for each method, and then checks the
candidate/baseline four-run blocks.  The resulting arithmetic is descriptive:
it never grants scientific inference, equivalence, or formal admission.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote import verify_result_sensitivity_v03 as v03
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - direct-path CLI after deployment
    import verify_result_sensitivity_v03 as v03
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


DEFAULT_CONTRACT = Path("configs/environments/result_sensitivity_method_pair_contract_v0.4.json")
EXPECTED_CONTRACT_SHA256 = "6dc3db90a993b7fff16477d8d6f94783259dd4736f75f5a430f78dff181024c3"
SUMO_NATIVE_ADAPTER_CONTRACT = Path("configs/physics/sumo_native_result_adapter_contract_v0.1.json")
EXPECTED_SUMO_NATIVE_ADAPTER_CONTRACT_SHA256 = (
    "a5a6f231122d616507d92169f22ec3453270894d3c2de73ee8a595a10c9dbb49"
)
SCHEMA_VERSION = "RESULT_SENSITIVITY_METHOD_PAIR_PLAN-v0.4"
REPORT_SCHEMA_VERSION = "RESULT_SENSITIVITY_METHOD_PAIR_REPORT-v0.4"
METHOD_ROLES = ("CANDIDATE", "STRONGEST_BASELINE")
ENVIRONMENT_MEMBERS = ("REFERENCE", "TARGET")
BUDGET_COMPARISON_MODES = (
    "BEST_PRACTICE_METHOD_SPECIFIC_FIXED_WORK",
    "EQUALIZED_WORK",
)
BUDGET_SPECIFICATION_SCHEMA_VERSION = "METHOD-FIXED-WORK-BUDGET-SPECIFICATION-v0.4"
BASELINE_SCORE_AGGREGATION_RULE = "BINARY64_FSUM_ARITHMETIC_MEAN_OVER_SORTED_RECORDS"
BASELINE_TIE_BREAK_RULE = "LEXICOGRAPHIC_METHOD_ID_ASCENDING"
BASELINE_METRIC_DERIVATION_REPORT_SCHEMA_VERSION = "BASELINE_METRIC_DERIVATION_REPORT-v0.4"
EXCLUDED_UNIT_IDENTITY_ROLES = {
    "BUDGET_SPECIFICATION",
    "METHOD_CONFIGURATION",
    "SEED_ASSIGNMENT",
}
COMMON_ENVIRONMENT_FIELDS = (
    "environment_id",
    "factor_axis_identity_sha256",
    "gpu_visible_set_identity_sha256",
    "physical_instance_identity_sha256",
    "runtime_equivalence_identity_sha256",
    "workload_exposed_firmware_class_identity_sha256",
    "workload_exposed_resource_class_identity_sha256",
)


@dataclass(frozen=True)
class V03RawBundle:
    """One complete raw v0.3 analysis bundle; no caller-produced report exists."""

    analysis_plan_raw: bytes
    evidence_by_execution: Mapping[str, v03.ExecutionEvidence]
    execution_order_receipt_raw: bytes
    environment_contract_raw: bytes
    sensitivity_contract_raw: bytes


@dataclass(frozen=True)
class MethodPairEvidence:
    """The only accepted v0.4 evidence envelope."""

    candidate: V03RawBundle
    strongest_baseline: V03RawBundle
    baseline_calibration_output_raw_by_score_record_id: Mapping[str, bytes]
    baseline_comparator_registry_raw: bytes
    baseline_comparator_dependency_lock_raw_by_method: Mapping[str, bytes]
    baseline_comparator_implementation_artifact_raw_by_method: Mapping[str, bytes]
    baseline_metric_derivation_report_raw_by_score_record_id: Mapping[str, bytes]
    baseline_selection_protocol_raw: bytes
    baseline_selection_report_raw: bytes
    sumo_native_adapter_contract_raw: bytes


def _reject_json_floats(value: object, *, path: str) -> None:
    if type(value) is float:
        raise ComputeAuditError(f"{path} contains a JSON number; use exact encoded values")
    if type(value) is dict:
        for key, item in value.items():
            _reject_json_floats(item, path=f"{path}.{key}")
    elif type(value) is list:
        for index, item in enumerate(value):
            _reject_json_floats(item, path=f"{path}[{index}]")


def _git_oid(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or len(value) not in {40, 64}
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ComputeAuditError(f"{name} must be a lowercase 40- or 64-hex object id")
    return value


def evidence_set_sha256(evidence_by_execution: Mapping[str, v03.ExecutionEvidence]) -> str:
    """Commit every raw evidence byte in one strict v0.3 evidence mapping."""

    if not isinstance(evidence_by_execution, Mapping) or not evidence_by_execution:
        raise ComputeAuditError("v0.3 evidence set must be a non-empty mapping")
    records: list[dict[str, Any]] = []
    for execution_id in sorted(evidence_by_execution):
        require_identifier(execution_id, name="evidence execution id")
        evidence = evidence_by_execution[execution_id]
        if type(evidence) is not v03.ExecutionEvidence:
            raise ComputeAuditError("v0.3 evidence must use the exact ExecutionEvidence type")
        payloads = evidence.semantic_payload_raw_by_id
        if not isinstance(payloads, Mapping) or not payloads:
            raise ComputeAuditError("semantic payload evidence must be a non-empty mapping")
        payload_rows = []
        for payload_id in sorted(payloads):
            require_identifier(payload_id, name="semantic payload id")
            raw = payloads[payload_id]
            if type(raw) is not bytes:
                raise ComputeAuditError("semantic payload evidence must be exact bytes")
            payload_rows.append({"payload_id": payload_id, "raw_sha256": sha256_bytes(raw)})
        raw_fields = {
            "launcher_placement_raw_sha256": evidence.launcher_placement_raw,
            "post_raw_sha256": evidence.post_raw,
            "pre_raw_sha256": evidence.pre_raw,
            "scientific_result_raw_sha256": evidence.scientific_result_raw,
            "scientific_workload_raw_sha256": evidence.scientific_workload_raw,
            "semantic_payload_manifest_raw_sha256": evidence.semantic_payload_manifest_raw,
            "semantic_result_manifest_raw_sha256": evidence.semantic_result_manifest_raw,
            "work_count_receipt_raw_sha256": evidence.work_count_receipt_raw,
            "work_count_trace_raw_sha256": evidence.work_count_trace_raw,
            "workload_raw_sha256": evidence.workload_raw,
        }
        row: dict[str, Any] = {
            "execution_id": execution_id,
            "semantic_payloads": payload_rows,
        }
        for field, raw in raw_fields.items():
            if type(raw) is not bytes:
                raise ComputeAuditError(f"{field} must be exact bytes")
            row[field] = sha256_bytes(raw)
        for field in (
            "wall_clock_sampler_raw",
            "wall_clock_sampler_source_raw",
            "wall_clock_sampler_executable_raw",
        ):
            raw = getattr(evidence, field)
            if raw is not None and type(raw) is not bytes:
                raise ComputeAuditError(f"{field} must be null or exact bytes")
            row[f"{field}_sha256"] = None if raw is None else sha256_bytes(raw)
        records.append(row)
    return sha256_value(records)


def _validate_contract(raw: bytes) -> dict[str, Any]:
    if sha256_bytes(raw) != EXPECTED_CONTRACT_SHA256:
        raise ComputeAuditError("method-pair contract differs from the pinned v0.4 bytes")
    contract = load_json_bytes(raw, name="method-pair contract", require_canonical=False)
    if contract.get("schema_version") != "RESULT_SENSITIVITY_METHOD_PAIR_CONTRACT-v0.4":
        raise ComputeAuditError("method-pair contract schema differs")
    admission = contract.get("admission_policy")
    if admission != {
        "diagnostic_method_pair_replay_can_pass": True,
        "formal_engineering_qc_can_pass": False,
        "formal_result_sensitivity_admission_can_pass": False,
        "scientific_inference_can_pass": False,
    }:
        raise ComputeAuditError("method-pair admission policy differs")
    if contract.get("baseline_selection_policy") != {
        "calibration_case_role_crossing_required": True,
        "calibration_score_records_required": True,
        "complete_frozen_comparator_registry_required": True,
        "comparator_registry_binds_configuration_source_dependency_and_artifact_identities": True,
        "comparator_registry_raw_artifact_replay_required": True,
        "comparator_reproducible_build_proven": False,
        "deterministic_metric_direction_and_tie_break_replay_required": True,
        "equal_calibration_case_weighting_required": True,
        "locked_result_access_during_selection_allowed": False,
        "metric_derivation_report_raw_binding_required": True,
        "native_calibration_metric_derivation_replay_implemented": False,
        "raw_calibration_output_binding_required": True,
        "raw_registry_protocol_and_report_required": True,
        "selected_method_must_equal_strongest_baseline_method": True,
        "trusted_selection_chronology_implemented": False,
    }:
        raise ComputeAuditError("method-pair baseline-selection policy differs")
    if (
        contract.get("environment_effect_policy", {}).get(
            "causal_difference_in_differences_claim_allowed"
        )
        is not False
    ):
        raise ComputeAuditError("causal difference-in-differences claims must remain forbidden")
    work_policy = contract.get("work_budget_policy", {})
    if (
        work_policy.get("allowed_budget_comparison_modes") != list(BUDGET_COMPARISON_MODES)
        or work_policy.get("recommended_primary_mode") != "BEST_PRACTICE_METHOD_SPECIFIC_FIXED_WORK"
        or work_policy.get("budget_comparison_mode_declaration_required") is not True
        or work_policy.get("budget_specification_schema")
        != {
            "exact_keys": [
                "fixed_work_count",
                "schema_version",
                "work_budget_kind",
                "work_count_unit",
            ],
            "schema_version": BUDGET_SPECIFICATION_SCHEMA_VERSION,
            "work_budget_kind": "FIXED_WORK",
        }
    ):
        raise ComputeAuditError("method-pair budget-comparison policy differs")
    payload_policy = contract.get("method_pair_payload_policy", {})
    if (
        payload_policy.get("budget_specification_canonical_schema_required") is not True
        or payload_policy.get(
            "budget_specification_complete_bytes_constant_across_all_cells_within_role"
        )
        is not True
    ):
        raise ComputeAuditError("method-pair budget-payload policy differs")
    roster_policy = contract.get("execution_roster_policy", {})
    if roster_policy != {
        "declared_execution_roster_byte_commitment_replay_required": True,
        "external_immutable_execution_roster_implemented": False,
        "failed_run_omission_prevention_established": False,
        "trusted_launcher_execution_issuance_implemented": False,
    }:
        raise ComputeAuditError("method-pair execution-roster trust policy differs")
    sampling_policy = contract.get("sampling_hierarchy_policy", {})
    if (
        sampling_policy.get("domain_semantic_unit_fingerprint_implemented") is not False
        or sampling_policy.get("raw_byte_identity_establishes_domain_semantic_independence")
        is not False
    ):
        raise ComputeAuditError("scientific-unit semantic-fingerprint policy differs")
    blockers = contract.get("formal_blockers")
    if (
        type(blockers) is not list
        or blockers != sorted(set(blockers))
        or any(type(item) is not str for item in blockers)
    ):
        raise ComputeAuditError("method-pair formal blockers must be sorted and unique")
    return contract


def _validate_bundle_type(bundle: object, *, name: str) -> V03RawBundle:
    if type(bundle) is not V03RawBundle:
        raise ComputeAuditError(f"{name} must use the exact V03RawBundle type")
    for field in (
        "analysis_plan_raw",
        "execution_order_receipt_raw",
        "environment_contract_raw",
        "sensitivity_contract_raw",
    ):
        if type(getattr(bundle, field)) is not bytes:
            raise ComputeAuditError(f"{name} {field} must be exact bytes")
    return bundle


def _replay_v03(bundle: V03RawBundle, *, name: str) -> dict[str, Any]:
    """Always use the production verifier path; injection has no wrapper input."""

    report = v03.verify_analysis(
        analysis_plan_raw=bundle.analysis_plan_raw,
        evidence_by_execution=bundle.evidence_by_execution,
        execution_order_receipt_raw=bundle.execution_order_receipt_raw,
        environment_contract_raw=bundle.environment_contract_raw,
        environment_verifier=None,
        test_only_allow_environment_verifier=False,
        sensitivity_contract_raw=bundle.sensitivity_contract_raw,
    )
    if report.get("environment_verifier_mode") != "PRODUCTION_DEFAULT":
        raise ComputeAuditError(f"{name} did not use the production v0.3 verifier")
    for field in (
        "diagnostic_design_and_environment_replay_pass",
        "diagnostic_result_byte_sensitivity_replay_pass",
        "diagnostic_scientific_input_raw_binding_replay_pass",
    ):
        if report.get(field) is not True:
            raise ComputeAuditError(f"{name} upstream diagnostic replay did not pass: {field}")
    if report.get("formal_result_sensitivity_admission") is not False:
        raise ComputeAuditError("v0.3 formal admission unexpectedly became true")
    return report


def _validate_bundle_binding(value: object, *, bundle: V03RawBundle, name: str) -> None:
    binding = require_exact_keys(
        value,
        {
            "analysis_plan_raw_sha256",
            "environment_contract_raw_sha256",
            "evidence_set_sha256",
            "execution_order_receipt_raw_sha256",
            "sensitivity_contract_raw_sha256",
        },
        name=name,
    )
    expected = {
        "analysis_plan_raw_sha256": sha256_bytes(bundle.analysis_plan_raw),
        "environment_contract_raw_sha256": sha256_bytes(bundle.environment_contract_raw),
        "evidence_set_sha256": evidence_set_sha256(bundle.evidence_by_execution),
        "execution_order_receipt_raw_sha256": sha256_bytes(bundle.execution_order_receipt_raw),
        "sensitivity_contract_raw_sha256": sha256_bytes(bundle.sensitivity_contract_raw),
    }
    for field, digest in expected.items():
        require_sha256(binding[field], name=f"{name} {field}")
        if binding[field] != digest:
            raise ComputeAuditError(f"{name} raw binding drifted: {field}")


def execution_roster_sha256(
    candidate_plan: Mapping[str, Any], baseline_plan: Mapping[str, Any]
) -> str:
    """Commit the two declared execution rosters without claiming external chronology."""

    records: list[dict[str, Any]] = []
    for role, plan in (
        ("CANDIDATE", candidate_plan),
        ("STRONGEST_BASELINE", baseline_plan),
    ):
        executions = plan.get("executions")
        if type(executions) is not list or not executions:
            raise ComputeAuditError("declared execution roster must be a non-empty list")
        for execution in executions:
            if not isinstance(execution, Mapping):
                raise ComputeAuditError("declared execution roster row must be an object")
            records.append(
                {
                    "contrast_id": require_identifier(
                        execution.get("contrast_id"), name="roster contrast id"
                    ),
                    "environment_id": require_identifier(
                        execution.get("environment_id"), name="roster environment id"
                    ),
                    "execution_id": require_identifier(
                        execution.get("execution_id"), name="roster execution id"
                    ),
                    "method_role": role,
                    "scientific_cell_id": require_identifier(
                        execution.get("scientific_cell_id"), name="roster scientific cell id"
                    ),
                }
            )
    records.sort(key=lambda row: (row["method_role"], row["execution_id"]))
    if len({(row["method_role"], row["execution_id"]) for row in records}) != len(records):
        raise ComputeAuditError("declared execution roster repeats an execution id within role")
    return sha256_value(
        {
            "executions": records,
            "schema_version": "METHOD-PAIR-DECLARED-EXECUTION-ROSTER-v0.4",
        }
    )


def _validate_execution_roster_commitment(
    value: object,
    *,
    candidate_plan: Mapping[str, Any],
    baseline_plan: Mapping[str, Any],
) -> str:
    commitment = require_exact_keys(
        value,
        {
            "declared_execution_roster_sha256",
            "external_immutable_roster_receipt_present",
            "trusted_external_chronology_established",
            "trusted_launcher_execution_issuance_established",
        },
        name="execution-roster commitment",
    )
    if commitment["external_immutable_roster_receipt_present"] is not False:
        raise ComputeAuditError("external immutable roster receipt is not implemented")
    if commitment["trusted_external_chronology_established"] is not False:
        raise ComputeAuditError("trusted external roster chronology is not established")
    if commitment["trusted_launcher_execution_issuance_established"] is not False:
        raise ComputeAuditError("trusted launcher execution issuance is not established")
    expected = execution_roster_sha256(candidate_plan, baseline_plan)
    require_sha256(
        commitment["declared_execution_roster_sha256"],
        name="declared execution-roster hash",
    )
    if commitment["declared_execution_roster_sha256"] != expected:
        raise ComputeAuditError("declared execution-roster byte commitment drifted")
    return expected


def _raw_artifact_mapping(value: object, *, name: str) -> dict[str, bytes]:
    if type(value) is not dict or not value:
        raise ComputeAuditError(f"{name} must be a non-empty exact mapping")
    result: dict[str, bytes] = {}
    for raw_key in sorted(value):
        key = require_identifier(raw_key, name=f"{name} key")
        raw = value[raw_key]
        if type(raw) is not bytes or not raw:
            raise ComputeAuditError(f"{name} values must be non-empty exact bytes")
        result[key] = raw
    return result


def _validate_baseline_selection(
    value: object,
    *,
    baseline_configuration_sha256: str,
    evidence: MethodPairEvidence,
    baseline_method_id: str,
    baseline_plan: Mapping[str, Any],
    source_commit: str,
) -> dict[str, Any]:
    plan_binding = require_exact_keys(
        value,
        {
            "comparator_registry_raw_sha256",
            "selected_before_any_locked_result",
            "selection_protocol_raw_sha256",
            "selection_report_raw_sha256",
            "status",
        },
        name="baseline-selection plan binding",
    )
    if plan_binding["status"] != "FROZEN_STRONGEST_BASELINE":
        raise ComputeAuditError("baseline selection is not frozen")
    if plan_binding["selected_before_any_locked_result"] is not True:
        raise ComputeAuditError("baseline selection declares locked-result access")
    raws = {
        "comparator_registry_raw_sha256": evidence.baseline_comparator_registry_raw,
        "selection_protocol_raw_sha256": evidence.baseline_selection_protocol_raw,
        "selection_report_raw_sha256": evidence.baseline_selection_report_raw,
    }
    for field, raw in raws.items():
        if type(raw) is not bytes:
            raise ComputeAuditError("baseline-selection evidence must be exact raw bytes")
        require_sha256(plan_binding[field], name=f"baseline selection {field}")
        if plan_binding[field] != sha256_bytes(raw):
            raise ComputeAuditError(f"baseline-selection raw binding drifted: {field}")

    registry = load_json_bytes(
        evidence.baseline_comparator_registry_raw,
        name="baseline comparator registry",
        require_canonical=True,
    )
    require_exact_keys(
        registry,
        {"comparators", "frozen_source_commit", "schema_version"},
        name="baseline comparator registry",
    )
    if registry["schema_version"] != "BASELINE_COMPARATOR_REGISTRY-v0.4":
        raise ComputeAuditError("baseline comparator registry schema differs")
    if registry["frozen_source_commit"] != source_commit:
        raise ComputeAuditError("baseline comparator registry source commit drifted")
    comparator_rows = registry["comparators"]
    if type(comparator_rows) is not list or not comparator_rows:
        raise ComputeAuditError("baseline comparator registry must contain comparator rows")
    comparators: dict[str, dict[str, str]] = {}
    ordered_comparator_ids: list[str] = []
    configuration_hashes: list[str] = []
    for index, raw_row in enumerate(comparator_rows):
        row = require_exact_keys(
            raw_row,
            {
                "configuration_raw_sha256",
                "dependency_lock_raw_sha256",
                "implementation_artifact_raw_sha256",
                "method_id",
                "source_commit",
            },
            name=f"baseline comparator registry row {index}",
        )
        method_id = require_identifier(row["method_id"], name="baseline comparator method id")
        if row["source_commit"] != source_commit:
            raise ComputeAuditError("baseline comparator implementation source commit drifted")
        configuration_hash = require_sha256(
            row["configuration_raw_sha256"], name="baseline comparator configuration hash"
        )
        require_sha256(
            row["dependency_lock_raw_sha256"], name="baseline comparator dependency-lock hash"
        )
        require_sha256(
            row["implementation_artifact_raw_sha256"],
            name="baseline comparator implementation-artifact hash",
        )
        comparators[method_id] = dict(row)
        ordered_comparator_ids.append(method_id)
        configuration_hashes.append(configuration_hash)
    if ordered_comparator_ids != sorted(set(ordered_comparator_ids)):
        raise ComputeAuditError("baseline comparator rows must be sorted and unique by method id")
    if len(set(configuration_hashes)) != len(configuration_hashes):
        raise ComputeAuditError("baseline comparator configuration identities must be unique")
    comparator_ids = ordered_comparator_ids
    dependency_locks = _raw_artifact_mapping(
        evidence.baseline_comparator_dependency_lock_raw_by_method,
        name="baseline comparator dependency-lock evidence",
    )
    implementation_artifacts = _raw_artifact_mapping(
        evidence.baseline_comparator_implementation_artifact_raw_by_method,
        name="baseline comparator implementation-artifact evidence",
    )
    if set(dependency_locks) != set(comparator_ids):
        raise ComputeAuditError("baseline dependency-lock evidence differs from registry")
    if set(implementation_artifacts) != set(comparator_ids):
        raise ComputeAuditError("baseline implementation-artifact evidence differs from registry")
    for method_id in comparator_ids:
        if (
            sha256_bytes(dependency_locks[method_id])
            != comparators[method_id]["dependency_lock_raw_sha256"]
        ):
            raise ComputeAuditError("baseline comparator dependency-lock raw bytes differ")
        if (
            sha256_bytes(implementation_artifacts[method_id])
            != comparators[method_id]["implementation_artifact_raw_sha256"]
        ):
            raise ComputeAuditError("baseline comparator implementation raw bytes differ")

    protocol = load_json_bytes(
        evidence.baseline_selection_protocol_raw,
        name="baseline selection protocol",
        require_canonical=True,
    )
    require_exact_keys(
        protocol,
        {
            "locked_test_access_allowed",
            "schema_version",
            "score_aggregation_rule",
            "selection_metric_id",
            "selection_metric_direction",
            "selection_split_roles",
            "tie_break_rule",
        },
        name="baseline selection protocol",
    )
    if protocol["schema_version"] != "BASELINE_SELECTION_PROTOCOL-v0.4":
        raise ComputeAuditError("baseline selection protocol schema differs")
    if protocol["locked_test_access_allowed"] is not False:
        raise ComputeAuditError("baseline selection allowed locked-test access")
    selection_metric_id = require_identifier(
        protocol["selection_metric_id"], name="baseline selection metric"
    )
    if protocol["score_aggregation_rule"] != BASELINE_SCORE_AGGREGATION_RULE:
        raise ComputeAuditError("baseline calibration-score aggregation rule differs")
    if protocol["tie_break_rule"] != BASELINE_TIE_BREAK_RULE:
        raise ComputeAuditError("baseline tie-break rule differs")
    if protocol["selection_metric_direction"] not in {
        "HIGHER_IS_BETTER",
        "LOWER_IS_BETTER",
    }:
        raise ComputeAuditError("baseline selection metric direction is unknown")
    baseline_metrics = {row["metric_id"]: row for row in baseline_plan["metrics"]}
    if selection_metric_id not in baseline_metrics:
        raise ComputeAuditError("baseline selection metric is absent from the baseline plan")
    if protocol["selection_metric_direction"] != baseline_metrics[selection_metric_id]["direction"]:
        raise ComputeAuditError(
            "baseline selection metric direction drifted from the baseline plan"
        )
    split_roles = protocol["selection_split_roles"]
    if (
        type(split_roles) is not list
        or split_roles != sorted(set(split_roles))
        or not split_roles
        or any(role not in {"CALIBRATION", "TRAIN", "TUNE"} for role in split_roles)
    ):
        raise ComputeAuditError("baseline selection split roles are not canonical non-test roles")

    selection = load_json_bytes(
        evidence.baseline_selection_report_raw,
        name="baseline selection report",
        require_canonical=True,
    )
    require_exact_keys(
        selection,
        {
            "calibration_score_records",
            "comparator_registry_raw_sha256",
            "evaluated_method_ids",
            "schema_version",
            "selected_method_id",
            "selection_protocol_raw_sha256",
            "selection_status",
        },
        name="baseline selection report",
    )
    if selection["schema_version"] != "BASELINE_SELECTION_REPORT-v0.4":
        raise ComputeAuditError("baseline selection report schema differs")
    if selection["selection_status"] != "FROZEN_BEFORE_LOCKED_RESULT":
        raise ComputeAuditError("baseline selection chronology status differs")
    if selection["comparator_registry_raw_sha256"] != sha256_bytes(
        evidence.baseline_comparator_registry_raw
    ) or selection["selection_protocol_raw_sha256"] != sha256_bytes(
        evidence.baseline_selection_protocol_raw
    ):
        raise ComputeAuditError("baseline selection report does not bind registry/protocol bytes")
    evaluated = selection["evaluated_method_ids"]
    if type(evaluated) is not list:
        raise ComputeAuditError("evaluated baseline method ids must be a list")
    evaluated = [require_identifier(item, name="evaluated baseline method") for item in evaluated]
    if evaluated != sorted(set(evaluated)) or evaluated != comparator_ids:
        raise ComputeAuditError("evaluated baselines differ from the frozen comparator registry")
    raw_scores = selection["calibration_score_records"]
    if type(raw_scores) is not list or not raw_scores:
        raise ComputeAuditError("baseline selection report lacks raw calibration scores")
    calibration_outputs = _raw_artifact_mapping(
        evidence.baseline_calibration_output_raw_by_score_record_id,
        name="baseline raw calibration-output evidence",
    )
    derivation_reports = _raw_artifact_mapping(
        evidence.baseline_metric_derivation_report_raw_by_score_record_id,
        name="baseline metric-derivation-report evidence",
    )
    scores_by_method: dict[str, list[float]] = {method_id: [] for method_id in comparator_ids}
    case_roles_by_method: dict[str, set[tuple[str, str]]] = {
        method_id: set() for method_id in comparator_ids
    }
    ordered_score_keys: list[tuple[str, str, str]] = []
    score_record_ids: list[str] = []
    for index, raw_row in enumerate(raw_scores):
        row = require_exact_keys(
            raw_row,
            {
                "calibration_case_id",
                "method_id",
                "metric_derivation_report_raw_sha256",
                "raw_calibration_output_sha256",
                "score_hex",
                "score_record_id",
                "split_role",
            },
            name=f"baseline calibration score record {index}",
        )
        method_id = require_identifier(row["method_id"], name="calibration-score method id")
        case_id = require_identifier(row["calibration_case_id"], name="calibration-score case id")
        record_id = require_identifier(row["score_record_id"], name="calibration-score record id")
        if method_id not in scores_by_method:
            raise ComputeAuditError("calibration score names an unregistered baseline")
        if row["split_role"] not in split_roles:
            raise ComputeAuditError("calibration score uses an undeclared selection split")
        output_hash = require_sha256(
            row["raw_calibration_output_sha256"],
            name="raw calibration-output hash",
        )
        derivation_hash = require_sha256(
            row["metric_derivation_report_raw_sha256"],
            name="metric-derivation-report hash",
        )
        if record_id not in calibration_outputs or record_id not in derivation_reports:
            raise ComputeAuditError("calibration score lacks exact raw artifact evidence")
        if sha256_bytes(calibration_outputs[record_id]) != output_hash:
            raise ComputeAuditError("raw calibration-output bytes differ from score record")
        if sha256_bytes(derivation_reports[record_id]) != derivation_hash:
            raise ComputeAuditError("metric-derivation-report bytes differ from score record")
        score = require_hex_float(row["score_hex"], name="baseline calibration score")
        derivation = load_json_bytes(
            derivation_reports[record_id],
            name=f"baseline metric derivation report {record_id}",
            require_canonical=True,
        )
        require_exact_keys(
            derivation,
            {
                "calibration_case_id",
                "method_id",
                "raw_calibration_output_sha256",
                "schema_version",
                "score_hex",
                "score_record_id",
                "selection_metric_id",
                "split_role",
            },
            name=f"baseline metric derivation report {record_id}",
        )
        if derivation != {
            "calibration_case_id": case_id,
            "method_id": method_id,
            "raw_calibration_output_sha256": output_hash,
            "schema_version": BASELINE_METRIC_DERIVATION_REPORT_SCHEMA_VERSION,
            "score_hex": score.hex(),
            "score_record_id": record_id,
            "selection_metric_id": selection_metric_id,
            "split_role": row["split_role"],
        }:
            raise ComputeAuditError("metric-derivation report differs from score record")
        scores_by_method[method_id].append(score)
        case_roles_by_method[method_id].add((case_id, row["split_role"]))
        ordered_score_keys.append((method_id, case_id, row["split_role"]))
        score_record_ids.append(record_id)
    if ordered_score_keys != sorted(set(ordered_score_keys)):
        raise ComputeAuditError("calibration score records must be sorted and unique")
    if len(score_record_ids) != len(set(score_record_ids)):
        raise ComputeAuditError("calibration score record ids must be globally unique")
    if set(score_record_ids) != set(calibration_outputs) or set(score_record_ids) != set(
        derivation_reports
    ):
        raise ComputeAuditError("calibration raw artifact evidence differs from score roster")
    if any(not values for values in scores_by_method.values()):
        raise ComputeAuditError("calibration scores do not cover every frozen comparator")
    required_case_roles = case_roles_by_method[comparator_ids[0]]
    if not required_case_roles or any(
        values != required_case_roles for values in case_roles_by_method.values()
    ):
        raise ComputeAuditError(
            "every baseline method must cover the identical calibration case/split roster"
        )
    try:
        aggregate_by_method = {
            method_id: math.fsum(values) / len(values)
            for method_id, values in scores_by_method.items()
        }
    except OverflowError as exc:
        raise ComputeAuditError("baseline calibration-score aggregation overflowed") from exc
    if any(not math.isfinite(value) for value in aggregate_by_method.values()):
        raise ComputeAuditError("baseline calibration-score aggregate is non-finite")
    if protocol["selection_metric_direction"] == "LOWER_IS_BETTER":
        replayed_selected_method_id = min(
            comparator_ids,
            key=lambda method_id: (aggregate_by_method[method_id], method_id),
        )
    else:
        replayed_selected_method_id = min(
            comparator_ids,
            key=lambda method_id: (-aggregate_by_method[method_id], method_id),
        )
    if selection["selected_method_id"] != replayed_selected_method_id:
        raise ComputeAuditError("selected baseline method differs from supplied-score replay")
    if replayed_selected_method_id != baseline_method_id:
        raise ComputeAuditError("supplied-score selected baseline differs from the method pair")
    if comparators[baseline_method_id]["configuration_raw_sha256"] != baseline_configuration_sha256:
        raise ComputeAuditError(
            "selected baseline registry configuration differs from replayed method bytes"
        )
    return {
        "calibration_case_role_count": len(required_case_roles),
        "calibration_raw_output_and_derivation_report_binding_replay_pass": True,
        "comparator_count": len(comparator_ids),
        "comparator_registry_dependency_and_implementation_raw_binding_replay_pass": True,
        "replayed_aggregate_scores": [
            {
                "aggregate_score_hex": aggregate_by_method[method_id].hex(),
                "method_id": method_id,
                "raw_score_record_count": len(scores_by_method[method_id]),
            }
            for method_id in comparator_ids
        ],
        "selection_metric_direction": protocol["selection_metric_direction"],
        "selection_metric_id": selection_metric_id,
        "replayed_selected_method_id": baseline_method_id,
    }


def _validate_plan(
    raw: bytes,
    *,
    evidence: MethodPairEvidence,
    contract: Mapping[str, Any],
) -> dict[str, Any]:
    plan = load_json_bytes(raw, name="method-pair analysis plan", require_canonical=True)
    _reject_json_floats(plan, path="method_pair_plan")
    require_exact_keys(
        plan,
        {
            "analysis_id",
            "baseline_selection",
            "budget_comparison_mode",
            "candidate_v03",
            "cross_method_randomization",
            "execution_roster_commitment",
            "failure_policy",
            "family_mappings",
            "method_pair",
            "method_pair_contract_raw_sha256",
            "metrics",
            "native_adapter_bindings",
            "sampling_hierarchy",
            "schema_version",
            "scientific_inference_policy",
            "source_commit",
            "status",
            "strongest_baseline_v03",
        },
        name="method-pair analysis plan",
    )
    if plan["schema_version"] != SCHEMA_VERSION:
        raise ComputeAuditError("method-pair analysis-plan schema differs")
    if plan["status"] != "FROZEN_FOR_EXECUTION":
        raise ComputeAuditError("only a frozen method-pair plan can be replayed")
    require_identifier(plan["analysis_id"], name="method-pair analysis id")
    _git_oid(plan["source_commit"], name="method-pair source commit")
    require_sha256(plan["method_pair_contract_raw_sha256"], name="method-pair contract hash")
    if plan["method_pair_contract_raw_sha256"] != EXPECTED_CONTRACT_SHA256:
        raise ComputeAuditError("method-pair plan binds another v0.4 contract")
    if plan["scientific_inference_policy"] != {
        "formal_result_sensitivity_admission": False,
        "scientific_inference_supported": False,
    }:
        raise ComputeAuditError("method-pair plan cannot enable formal scientific inference")
    if plan["failure_policy"] != {
        "complete_case_deletion_allowed": False,
        "failed_execution_policy": "RETAIN_AND_FAIL_CLOSED",
    }:
        raise ComputeAuditError("method-pair failure policy differs")
    if plan["budget_comparison_mode"] not in BUDGET_COMPARISON_MODES:
        raise ComputeAuditError("method-pair budget comparison mode is absent or unknown")
    _validate_bundle_binding(
        plan["candidate_v03"], bundle=evidence.candidate, name="candidate v0.3 bundle"
    )
    _validate_bundle_binding(
        plan["strongest_baseline_v03"],
        bundle=evidence.strongest_baseline,
        name="strongest-baseline v0.3 bundle",
    )
    return plan


def _validate_method_pair(value: object) -> dict[str, str]:
    pair = require_exact_keys(
        value,
        {
            "candidate_budget_specification_raw_sha256",
            "candidate_method_configuration_raw_sha256",
            "candidate_method_id",
            "strongest_baseline_budget_specification_raw_sha256",
            "strongest_baseline_method_configuration_raw_sha256",
            "strongest_baseline_method_id",
        },
        name="method pair",
    )
    result = {
        "candidate_budget_specification_raw_sha256": require_sha256(
            pair["candidate_budget_specification_raw_sha256"],
            name="candidate budget-specification hash",
        ),
        "candidate_method_id": require_identifier(
            pair["candidate_method_id"], name="candidate method id"
        ),
        "strongest_baseline_method_id": require_identifier(
            pair["strongest_baseline_method_id"], name="baseline method id"
        ),
        "candidate_method_configuration_raw_sha256": require_sha256(
            pair["candidate_method_configuration_raw_sha256"],
            name="candidate method-configuration hash",
        ),
        "strongest_baseline_method_configuration_raw_sha256": require_sha256(
            pair["strongest_baseline_method_configuration_raw_sha256"],
            name="baseline method-configuration hash",
        ),
        "strongest_baseline_budget_specification_raw_sha256": require_sha256(
            pair["strongest_baseline_budget_specification_raw_sha256"],
            name="baseline budget-specification hash",
        ),
    }
    if result["candidate_method_id"] == result["strongest_baseline_method_id"]:
        raise ComputeAuditError("candidate and strongest-baseline method ids must differ")
    if (
        result["candidate_method_configuration_raw_sha256"]
        == result["strongest_baseline_method_configuration_raw_sha256"]
    ):
        raise ComputeAuditError("candidate and baseline method-configuration bytes must differ")
    return result


def _validate_metrics(
    value: object,
    *,
    candidate_plan: Mapping[str, Any],
    baseline_plan: Mapping[str, Any],
) -> list[dict[str, Any]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("method-pair plan must contain metrics")
    candidate_metrics = {item["metric_id"]: item for item in candidate_plan["metrics"]}
    baseline_metrics = {item["metric_id"]: item for item in baseline_plan["metrics"]}
    rows: list[dict[str, Any]] = []
    ordered_ids: list[str] = []
    mapped_candidate: set[str] = set()
    mapped_baseline: set[str] = set()
    for index, raw in enumerate(value):
        metric = require_exact_keys(
            raw,
            {
                "candidate_metric_id",
                "direction",
                "environment_equivalence_margin_hex",
                "equivalence_claim_rule",
                "estimand",
                "metric_id",
                "p_value_nonsignificance_is_equivalence",
                "primary_status",
                "strongest_baseline_metric_id",
            },
            name=f"method-pair metric {index}",
        )
        metric_id = require_identifier(metric["metric_id"], name="method-pair metric id")
        candidate_id = require_identifier(metric["candidate_metric_id"], name="candidate metric id")
        baseline_id = require_identifier(
            metric["strongest_baseline_metric_id"], name="baseline metric id"
        )
        if candidate_id not in candidate_metrics or baseline_id not in baseline_metrics:
            raise ComputeAuditError("method-pair metric names an absent v0.3 metric")
        if candidate_id in mapped_candidate or baseline_id in mapped_baseline:
            raise ComputeAuditError("one v0.3 metric cannot be mapped more than once")
        mapped_candidate.add(candidate_id)
        mapped_baseline.add(baseline_id)
        candidate_metric = candidate_metrics[candidate_id]
        baseline_metric = baseline_metrics[baseline_id]
        for field in ("direction", "estimand", "missing_value_policy", "transformation"):
            if candidate_metric[field] != baseline_metric[field]:
                raise ComputeAuditError(f"candidate/baseline v0.3 metric {field} drifted")
        if metric["direction"] != candidate_metric["direction"]:
            raise ComputeAuditError("method-pair metric direction drifted from v0.3")
        if metric["estimand"] != candidate_metric["estimand"]:
            raise ComputeAuditError("method-pair metric estimand drifted from v0.3")
        if metric["equivalence_claim_rule"] != "PREDECLARED_INTERVAL_WITHIN_MARGIN_REQUIRED":
            raise ComputeAuditError("method-pair equivalence rule permits an invalid shortcut")
        if metric["p_value_nonsignificance_is_equivalence"] is not False:
            raise ComputeAuditError("p > 0.05 cannot be interpreted as equivalence")
        if metric["primary_status"] not in {"PRIMARY", "SECONDARY"}:
            raise ComputeAuditError("metric primary status is unknown")
        require_identifier(metric["estimand"], name="method-pair estimand")
        require_hex_float(
            metric["environment_equivalence_margin_hex"],
            name="environment equivalence margin",
            non_negative=True,
        )
        ordered_ids.append(metric_id)
        rows.append(dict(metric))
    if ordered_ids != sorted(set(ordered_ids)):
        raise ComputeAuditError("method-pair metrics must be sorted and unique")
    if mapped_candidate != set(candidate_metrics) or mapped_baseline != set(baseline_metrics):
        raise ComputeAuditError("method-pair metrics must cover both complete v0.3 metric sets")
    if not any(row["primary_status"] == "PRIMARY" for row in rows):
        raise ComputeAuditError("method-pair plan lacks a primary metric")
    return rows


def _validate_native_bindings(
    value: object,
    *,
    contract: Mapping[str, Any],
    sumo_native_adapter_contract_raw: bytes,
) -> None:
    if type(value) is not list or len(value) != 2:
        raise ComputeAuditError("both native adapter bindings are required")
    if type(sumo_native_adapter_contract_raw) is not bytes:
        raise ComputeAuditError("SUMO native adapter contract must be exact raw bytes")
    if (
        sha256_bytes(sumo_native_adapter_contract_raw)
        != EXPECTED_SUMO_NATIVE_ADAPTER_CONTRACT_SHA256
    ):
        raise ComputeAuditError("SUMO native adapter standalone contract raw bytes differ")
    sumo_standalone = load_json_bytes(
        sumo_native_adapter_contract_raw,
        name="SUMO native adapter standalone contract",
        require_canonical=False,
    )
    if sumo_standalone.get(
        "adapter_id"
    ) != "SUMO-SIMULATION-STEP-TRAJECTORY-v0.1" or sumo_standalone.get("admission_policy") != {
        "diagnostic_native_derivation_can_pass": True,
        "formal_admission_can_pass": False,
        "scientific_inference_can_pass": False,
    }:
        raise ComputeAuditError("SUMO native adapter standalone contract semantics differ")
    rows: dict[str, dict[str, Any]] = {}
    ordered: list[str] = []
    for index, raw in enumerate(value):
        if type(raw) is not dict:
            raise ComputeAuditError(f"native adapter binding {index} must be an object")
        kind = raw.get("workload_kind")
        if kind not in {"PINN_TRAINING", "SUMO_TRAFFIC_SIMULATION"}:
            raise ComputeAuditError("native adapter workload kind is unknown")
        if kind in rows:
            raise ComputeAuditError("duplicate native adapter workload kind")
        expected = contract["native_adapter_contracts"][kind]
        if kind == "PINN_TRAINING":
            row = require_exact_keys(
                raw,
                {
                    "adapter_contract_sha256",
                    "adapter_id",
                    "implementation_status",
                    "workload_kind",
                },
                name=f"native adapter binding {index}",
            )
            if row["implementation_status"] != "REQUIRED_NOT_IMPLEMENTED":
                raise ComputeAuditError("PINN native adapter cannot be declared implemented")
            require_sha256(row["adapter_contract_sha256"], name="native adapter contract hash")
            if row["adapter_contract_sha256"] != sha256_value(expected):
                raise ComputeAuditError("PINN native adapter contract subsection hash drifted")
        else:
            row = require_exact_keys(
                raw,
                {
                    "adapter_id",
                    "implementation_status",
                    "standalone_contract_raw_sha256",
                    "standalone_contract_relative_path",
                    "workload_kind",
                },
                name=f"native adapter binding {index}",
            )
            if row["implementation_status"] != "IMPLEMENTED_DIAGNOSTIC_NOT_INTEGRATED":
                raise ComputeAuditError("SUMO native adapter integration status differs")
            require_sha256(
                row["standalone_contract_raw_sha256"],
                name="SUMO native adapter standalone contract hash",
            )
            if (
                expected.get("standalone_contract_raw_sha256")
                != EXPECTED_SUMO_NATIVE_ADAPTER_CONTRACT_SHA256
                or row["standalone_contract_raw_sha256"]
                != EXPECTED_SUMO_NATIVE_ADAPTER_CONTRACT_SHA256
            ):
                raise ComputeAuditError("SUMO standalone adapter contract hash drifted")
            if (
                expected.get("standalone_contract_relative_path")
                != SUMO_NATIVE_ADAPTER_CONTRACT.as_posix()
                or row["standalone_contract_relative_path"]
                != SUMO_NATIVE_ADAPTER_CONTRACT.as_posix()
            ):
                raise ComputeAuditError("SUMO standalone adapter contract path drifted")
        if row["adapter_id"] != expected["adapter_id"]:
            raise ComputeAuditError("native adapter id drifted from the v0.4 contract")
        if row["implementation_status"] != expected["implementation_status"]:
            raise ComputeAuditError("native adapter status drifted from the v0.4 contract")
        rows[kind] = dict(row)
        ordered.append(kind)
    if ordered != sorted(rows):
        raise ComputeAuditError("native adapter bindings must be sorted by workload kind")


def _family_index(plan: Mapping[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    executions = {row["execution_id"]: row for row in plan["executions"]}
    families: dict[str, dict[str, dict[str, Any]]] = {}
    for contrast in plan["contrasts"]:
        cell_id = executions[contrast["member_execution_ids"][0]]["scientific_cell_id"]
        families.setdefault(contrast["contrast_family_id"], {})[cell_id] = contrast
    return families


def _contrast_signature(contrast: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        contrast["contrast_type"],
        tuple(contrast["preregistered_changed_axes"]),
        contrast["preregistered_axis_category"],
        contrast["preregistered_host_instance_relationship"],
    )


def _validate_family_mappings(
    value: object,
    *,
    candidate_plan: Mapping[str, Any],
    baseline_plan: Mapping[str, Any],
) -> list[dict[str, Any]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("method-pair plan must map every contrast family")
    candidate_families = _family_index(candidate_plan)
    baseline_families = _family_index(baseline_plan)
    mappings: list[dict[str, Any]] = []
    ordered_ids: list[str] = []
    candidate_used: set[str] = set()
    baseline_used: set[str] = set()
    expected_cells = {
        row["scientific_cell_id"] for row in candidate_plan["design"]["unit_seed_cells"]
    }
    for index, raw in enumerate(value):
        mapping = require_exact_keys(
            raw,
            {
                "candidate_v03_family_id",
                "family_id",
                "reference_member_index",
                "strongest_baseline_v03_family_id",
                "target_member_index",
            },
            name=f"method-pair family mapping {index}",
        )
        family_id = require_identifier(mapping["family_id"], name="method-pair family id")
        candidate_id = require_identifier(
            mapping["candidate_v03_family_id"], name="candidate v0.3 family id"
        )
        baseline_id = require_identifier(
            mapping["strongest_baseline_v03_family_id"], name="baseline v0.3 family id"
        )
        if candidate_id not in candidate_families or baseline_id not in baseline_families:
            raise ComputeAuditError("family mapping names an absent v0.3 contrast family")
        if candidate_id in candidate_used or baseline_id in baseline_used:
            raise ComputeAuditError("v0.3 contrast family is mapped more than once")
        candidate_used.add(candidate_id)
        baseline_used.add(baseline_id)
        reference_index = require_int(
            mapping["reference_member_index"], name="reference member index", minimum=0
        )
        target_index = require_int(
            mapping["target_member_index"], name="target member index", minimum=0
        )
        if (reference_index, target_index) != (0, 1):
            raise ComputeAuditError("v0.4 requires member 0=reference and member 1=target")
        candidate_cells = candidate_families[candidate_id]
        baseline_cells = baseline_families[baseline_id]
        if set(candidate_cells) != expected_cells or set(baseline_cells) != expected_cells:
            raise ComputeAuditError("method family lacks a complete unit-by-seed 2x2 block matrix")
        candidate_signatures = {_contrast_signature(item) for item in candidate_cells.values()}
        baseline_signatures = {_contrast_signature(item) for item in baseline_cells.values()}
        if len(candidate_signatures) != 1 or candidate_signatures != baseline_signatures:
            raise ComputeAuditError("candidate/baseline environment contrast signatures drifted")
        ordered_ids.append(family_id)
        mappings.append(dict(mapping))
    if ordered_ids != sorted(set(ordered_ids)):
        raise ComputeAuditError("family mappings must be sorted and unique")
    if candidate_used != set(candidate_families) or baseline_used != set(baseline_families):
        raise ComputeAuditError("family mappings must cover both complete v0.3 family sets")
    return mappings


def _manifest_parts(evidence: v03.ExecutionEvidence) -> tuple[dict[str, str], dict[str, Any]]:
    manifest = load_json_bytes(
        evidence.semantic_payload_manifest_raw,
        name="semantic payload manifest",
        require_canonical=True,
    )
    roles: dict[str, str] = {}
    for row in manifest["payloads"]:
        payload_id = row["payload_id"]
        if payload_id in roles:
            raise ComputeAuditError("semantic payload manifest repeats a payload id")
        roles[payload_id] = row["semantic_role"]
    if set(roles) != set(evidence.semantic_payload_raw_by_id):
        raise ComputeAuditError("semantic payload ids differ from the raw evidence mapping")
    return roles, manifest


def _method_raw(evidence: v03.ExecutionEvidence) -> bytes:
    roles, _ = _manifest_parts(evidence)
    method_ids = [item for item, role in roles.items() if role == "METHOD_CONFIGURATION"]
    if len(method_ids) != 1:
        raise ComputeAuditError("each execution must contain exactly one method configuration")
    return evidence.semantic_payload_raw_by_id[method_ids[0]]


def _budget_raw(evidence: v03.ExecutionEvidence) -> bytes:
    roles, _ = _manifest_parts(evidence)
    budget_ids = [item for item, role in roles.items() if role == "BUDGET_SPECIFICATION"]
    if len(budget_ids) != 1:
        raise ComputeAuditError("each execution must contain exactly one budget specification")
    return evidence.semantic_payload_raw_by_id[budget_ids[0]]


def _validate_budget_specification(raw: bytes, *, name: str) -> dict[str, Any]:
    specification = load_json_bytes(raw, name=name, require_canonical=True)
    _reject_json_floats(specification, path=name)
    row = require_exact_keys(
        specification,
        {"fixed_work_count", "schema_version", "work_budget_kind", "work_count_unit"},
        name=name,
    )
    if row["schema_version"] != BUDGET_SPECIFICATION_SCHEMA_VERSION:
        raise ComputeAuditError(f"{name} schema differs")
    if row["work_budget_kind"] != "FIXED_WORK":
        raise ComputeAuditError(f"{name} must declare FIXED_WORK")
    return {
        "fixed_work_count": require_int(
            row["fixed_work_count"], name=f"{name} fixed work count", minimum=1
        ),
        "schema_version": row["schema_version"],
        "work_budget_kind": row["work_budget_kind"],
        "work_count_unit": require_identifier(
            row["work_count_unit"], name=f"{name} work-count unit"
        ),
    }


def _validate_role_budget_specification(
    *,
    bundle: V03RawBundle,
    expected_raw_sha256: str,
    plan: Mapping[str, Any],
    role: str,
) -> tuple[bytes, dict[str, Any]]:
    raw_by_execution = {
        execution_id: _budget_raw(evidence)
        for execution_id, evidence in bundle.evidence_by_execution.items()
    }
    unique_raw = set(raw_by_execution.values())
    if len(unique_raw) != 1:
        raise ComputeAuditError(
            f"{role} complete budget-specification bytes drifted across "
            "environments, scientific units, or seeds"
        )
    raw = next(iter(unique_raw))
    if sha256_bytes(raw) != expected_raw_sha256:
        raise ComputeAuditError(f"{role} budget-specification hash differs from the method pair")
    specification = _validate_budget_specification(raw, name=f"{role} budget specification")
    executions = {row["execution_id"]: row for row in plan["executions"]}
    if set(raw_by_execution) != set(executions):
        raise ComputeAuditError(f"{role} budget evidence differs from the execution roster")
    for execution_id in sorted(executions):
        execution = executions[execution_id]
        if (
            execution["scientific_work_budget_kind"] != specification["work_budget_kind"]
            or execution["expected_work_count"] != specification["fixed_work_count"]
            or execution["expected_work_count_unit"] != specification["work_count_unit"]
        ):
            raise ComputeAuditError(
                f"{role} execution {execution_id} differs from the canonical budget specification"
            )
    return raw, specification


def _unit_raw_payload_identity(evidence: v03.ExecutionEvidence) -> tuple[str, str]:
    roles, manifest = _manifest_parts(evidence)
    rows = []
    for payload_id in sorted(roles):
        role = roles[payload_id]
        if role in EXCLUDED_UNIT_IDENTITY_ROLES:
            continue
        raw = evidence.semantic_payload_raw_by_id[payload_id]
        rows.append(
            {
                "byte_length": len(raw),
                "payload_id": payload_id,
                "raw_sha256": sha256_bytes(raw),
                "semantic_role": role,
            }
        )
    if not rows:
        raise ComputeAuditError("scientific unit raw-byte identity has no included payload")
    return manifest["declared_scientific_unit_id"], sha256_value(rows)


def derive_unit_raw_payload_identities(bundle: V03RawBundle) -> dict[str, str]:
    """Derive byte identities only; this does not establish domain-semantic identity."""

    identities: dict[str, set[str]] = {}
    for evidence in bundle.evidence_by_execution.values():
        unit_id, identity = _unit_raw_payload_identity(evidence)
        identities.setdefault(unit_id, set()).add(identity)
    result: dict[str, str] = {}
    for unit_id, values in identities.items():
        if len(values) != 1:
            raise ComputeAuditError(
                "scientific unit raw payload identity changed across seed/method"
            )
        result[unit_id] = next(iter(values))
    if len(set(result.values())) != len(result):
        raise ComputeAuditError(
            "declared scientific unit ids reuse one raw payload identity "
            "(byte-exact pseudoreplication)"
        )
    return result


def _validate_sampling_hierarchy(
    value: object,
    *,
    candidate_plan: Mapping[str, Any],
    candidate_bundle: V03RawBundle,
    baseline_bundle: V03RawBundle,
) -> dict[str, str]:
    hierarchy = require_exact_keys(
        value,
        {
            "domain_semantic_unit_fingerprint_implemented",
            "parent_clusters",
            "raw_byte_identity_establishes_domain_semantic_independence",
            "scientific_independence_established",
            "scientific_units",
            "seeds",
            "seeds_counted_as_scientific_replicates",
        },
        name="sampling hierarchy",
    )
    if hierarchy["scientific_independence_established"] is not False:
        raise ComputeAuditError("scientific sampling independence is not established")
    if hierarchy["domain_semantic_unit_fingerprint_implemented"] is not False:
        raise ComputeAuditError("domain-semantic unit fingerprint is not implemented")
    if hierarchy["raw_byte_identity_establishes_domain_semantic_independence"] is not False:
        raise ComputeAuditError(
            "raw-byte unit identity cannot establish domain-semantic independence"
        )
    if hierarchy["seeds_counted_as_scientific_replicates"] is not False:
        raise ComputeAuditError("seeds cannot be counted as scientific replicates")
    expected_seeds = candidate_plan["design"]["seeds"]
    if hierarchy["seeds"] != expected_seeds:
        raise ComputeAuditError("sampling-hierarchy seeds drifted from the v0.3 design")
    parent_rows = hierarchy["parent_clusters"]
    if type(parent_rows) is not list or not parent_rows:
        raise ComputeAuditError("at least one parent cluster must be declared")
    parents: list[str] = []
    for index, raw in enumerate(parent_rows):
        row = require_exact_keys(
            raw,
            {"parent_cluster_id", "sampling_independence_status"},
            name=f"parent cluster {index}",
        )
        parent_id = require_identifier(row["parent_cluster_id"], name="parent cluster id")
        if row["sampling_independence_status"] != "DECLARED_NOT_PROVEN_INDEPENDENT":
            raise ComputeAuditError("parent-cluster independence must remain unproven")
        parents.append(parent_id)
    if parents != sorted(set(parents)):
        raise ComputeAuditError("parent clusters must be sorted and unique")

    candidate_identities = derive_unit_raw_payload_identities(candidate_bundle)
    baseline_identities = derive_unit_raw_payload_identities(baseline_bundle)
    if candidate_identities != baseline_identities:
        raise ComputeAuditError("candidate/baseline scientific unit raw payload identities drifted")
    expected_units = [
        item["declared_scientific_unit_id"]
        for item in candidate_plan["design"]["declared_scientific_units"]
    ]
    unit_rows = hierarchy["scientific_units"]
    if type(unit_rows) is not list:
        raise ComputeAuditError("sampling-hierarchy scientific units must be a list")
    unit_to_parent: dict[str, str] = {}
    ordered_units: list[str] = []
    for index, raw in enumerate(unit_rows):
        row = require_exact_keys(
            raw,
            {
                "parent_cluster_id",
                "scientific_unit_id",
                "unit_raw_payload_identity_sha256",
            },
            name=f"sampling scientific unit {index}",
        )
        unit_id = require_identifier(row["scientific_unit_id"], name="scientific unit id")
        parent_id = require_identifier(row["parent_cluster_id"], name="unit parent cluster id")
        if parent_id not in parents:
            raise ComputeAuditError("scientific unit names an undeclared parent cluster")
        require_sha256(row["unit_raw_payload_identity_sha256"], name="unit raw payload identity")
        if candidate_identities.get(unit_id) != row["unit_raw_payload_identity_sha256"]:
            raise ComputeAuditError("declared scientific unit raw payload identity drifted")
        unit_to_parent[unit_id] = parent_id
        ordered_units.append(unit_id)
    if ordered_units != sorted(set(ordered_units)) or ordered_units != expected_units:
        raise ComputeAuditError("sampling scientific units differ from the full v0.3 design")
    if set(parents) != set(unit_to_parent.values()):
        raise ComputeAuditError("every declared parent cluster must contain a scientific unit")
    return unit_to_parent


def _validate_randomization(value: object) -> str:
    randomization = require_exact_keys(
        value,
        {
            "actual_pre_post_chronology_must_match",
            "algorithm_id",
            "method_order_randomized_within_environment_cell",
            "seed_hex",
        },
        name="cross-method randomization",
    )
    if randomization["algorithm_id"] != "SHA256_ASCII_METHOD_ORDER-v1":
        raise ComputeAuditError("cross-method randomization algorithm differs")
    if randomization["actual_pre_post_chronology_must_match"] is not True:
        raise ComputeAuditError("cross-method chronology replay must be required")
    if randomization["method_order_randomized_within_environment_cell"] is not True:
        raise ComputeAuditError("method order must be randomized within each environment cell")
    return require_sha256(randomization["seed_hex"], name="cross-method randomization seed")


def expected_first_method_role(
    *, seed_hex: str, analysis_id: str, family_id: str, cell_id: str, environment_member: str
) -> str:
    """Replay SHA256_ASCII_METHOD_ORDER-v1 exactly."""

    require_sha256(seed_hex, name="cross-method randomization seed")
    fields = (
        "SHA256_ASCII_METHOD_ORDER-v1",
        seed_hex,
        require_identifier(analysis_id, name="analysis id"),
        require_identifier(family_id, name="family id"),
        require_identifier(cell_id, name="cell id"),
        environment_member,
    )
    if environment_member not in ENVIRONMENT_MEMBERS:
        raise ComputeAuditError("environment member is unknown")
    digest = hashlib.sha256("|".join(fields).encode("ascii")).digest()
    return METHOD_ROLES[digest[0] & 1]


def _utc(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise ComputeAuditError(f"{name} must be canonical UTC text")
    try:
        result = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ComputeAuditError(f"{name} is not a UTC timestamp") from exc
    if result.isoformat().replace("+00:00", "Z") != value:
        raise ComputeAuditError(f"{name} is not canonical UTC text")
    return result


def _compare_payloads(
    candidate: v03.ExecutionEvidence,
    baseline: v03.ExecutionEvidence,
    *,
    budget_comparison_mode: str,
) -> None:
    candidate_roles, candidate_manifest = _manifest_parts(candidate)
    baseline_roles, baseline_manifest = _manifest_parts(baseline)
    if candidate_roles != baseline_roles:
        raise ComputeAuditError("candidate/baseline semantic payload ids or roles drifted")
    for field in (
        "declared_scientific_unit_id",
        "scientific_cell_id",
        "seed_assignment_sha256",
        "seed_id",
    ):
        if candidate_manifest[field] != baseline_manifest[field]:
            raise ComputeAuditError("candidate/baseline semantic manifest cell metadata drifted")
    for payload_id, role in candidate_roles.items():
        if role == "METHOD_CONFIGURATION" or (
            role == "BUDGET_SPECIFICATION"
            and budget_comparison_mode == "BEST_PRACTICE_METHOD_SPECIFIC_FIXED_WORK"
        ):
            continue
        if (
            candidate.semantic_payload_raw_by_id[payload_id]
            != baseline.semantic_payload_raw_by_id[payload_id]
        ):
            raise ComputeAuditError(
                "candidate/baseline scientific input drifted outside the allowed "
                "method/budget roles"
            )
    candidate_workload = load_json_bytes(
        candidate.scientific_workload_raw,
        name="candidate scientific workload",
        require_canonical=True,
    )
    baseline_workload = load_json_bytes(
        baseline.scientific_workload_raw,
        name="baseline scientific workload",
        require_canonical=True,
    )
    ignored = {"method_artifact_sha256", "semantic_payload_manifest_raw_sha256"}
    if budget_comparison_mode == "BEST_PRACTICE_METHOD_SPECIFIC_FIXED_WORK":
        ignored.update({"budget_artifact_sha256", "work_count_unit"})
    if {key: value for key, value in candidate_workload.items() if key not in ignored} != {
        key: value for key, value in baseline_workload.items() if key not in ignored
    }:
        raise ComputeAuditError("candidate/baseline scientific workload drifted beyond method")
    candidate_placement = load_json_bytes(
        candidate.launcher_placement_raw,
        name="candidate launcher placement",
        require_canonical=True,
    )
    baseline_placement = load_json_bytes(
        baseline.launcher_placement_raw,
        name="baseline launcher placement",
        require_canonical=True,
    )
    for field in (
        "requested_cpuset_identity_sha256",
        "requested_device_identity_sha256",
        "requested_gpu_visible_set_identity_sha256",
        "requested_resource_class",
    ):
        if candidate_placement[field] != baseline_placement[field]:
            raise ComputeAuditError(f"candidate/baseline common placement drifted: {field}")


def _result_value(evidence: v03.ExecutionEvidence, metric_id: str) -> float:
    result = load_json_bytes(
        evidence.scientific_result_raw, name="scientific result", require_canonical=True
    )
    values = {row["metric_id"]: float.fromhex(row["value_hex"]) for row in result["metrics"]}
    value = values[metric_id]
    if not math.isfinite(value):
        raise ComputeAuditError("scientific result is non-finite")
    return value


def _directional_effect(candidate: float, baseline: float, direction: str) -> float:
    effect = candidate - baseline if direction == "HIGHER_IS_BETTER" else baseline - candidate
    if not math.isfinite(effect):
        raise ComputeAuditError("direction-normalized method effect became non-finite")
    return effect


def verify_method_pair(
    *,
    method_pair_plan_raw: bytes,
    evidence: MethodPairEvidence,
    method_pair_contract_raw: bytes | None = None,
) -> dict[str, Any]:
    """Replay a candidate/baseline pair without accepting any self-reported v0.3 report."""

    if type(method_pair_plan_raw) is not bytes:
        raise ComputeAuditError("method-pair plan must be exact raw bytes")
    if type(evidence) is not MethodPairEvidence:
        raise ComputeAuditError("method-pair evidence must use the exact MethodPairEvidence type")
    candidate_bundle = _validate_bundle_type(evidence.candidate, name="candidate bundle")
    baseline_bundle = _validate_bundle_type(
        evidence.strongest_baseline, name="strongest-baseline bundle"
    )
    if method_pair_contract_raw is None:
        try:
            method_pair_contract_raw = DEFAULT_CONTRACT.read_bytes()
        except OSError as exc:
            raise ComputeAuditError("cannot read the authoritative method-pair contract") from exc
    if type(method_pair_contract_raw) is not bytes:
        raise ComputeAuditError("method-pair contract must be exact raw bytes")
    contract = _validate_contract(method_pair_contract_raw)

    # Raw v0.3 production replays happen before any wrapper arithmetic.
    candidate_report = _replay_v03(candidate_bundle, name="candidate")
    baseline_report = _replay_v03(baseline_bundle, name="strongest baseline")
    plan = _validate_plan(method_pair_plan_raw, evidence=evidence, contract=contract)
    candidate_plan = load_json_bytes(
        candidate_bundle.analysis_plan_raw, name="candidate v0.3 plan", require_canonical=True
    )
    baseline_plan = load_json_bytes(
        baseline_bundle.analysis_plan_raw, name="baseline v0.3 plan", require_canonical=True
    )
    if not (
        plan["source_commit"] == candidate_plan["source_commit"] == baseline_plan["source_commit"]
    ):
        raise ComputeAuditError(
            "method-pair source commit differs from replayed candidate/baseline plans"
        )
    if candidate_bundle.environment_contract_raw != baseline_bundle.environment_contract_raw:
        raise ComputeAuditError("candidate/baseline compute-environment contract bytes differ")
    if candidate_bundle.sensitivity_contract_raw != baseline_bundle.sensitivity_contract_raw:
        raise ComputeAuditError("candidate/baseline v0.3 sensitivity contract bytes differ")
    if candidate_plan["design"] != baseline_plan["design"]:
        raise ComputeAuditError("candidate/baseline unit-by-seed designs differ")

    method_pair = _validate_method_pair(plan["method_pair"])
    metrics = _validate_metrics(
        plan["metrics"], candidate_plan=candidate_plan, baseline_plan=baseline_plan
    )
    _validate_native_bindings(
        plan["native_adapter_bindings"],
        contract=contract,
        sumo_native_adapter_contract_raw=evidence.sumo_native_adapter_contract_raw,
    )
    mappings = _validate_family_mappings(
        plan["family_mappings"],
        candidate_plan=candidate_plan,
        baseline_plan=baseline_plan,
    )
    unit_to_parent = _validate_sampling_hierarchy(
        plan["sampling_hierarchy"],
        candidate_plan=candidate_plan,
        candidate_bundle=candidate_bundle,
        baseline_bundle=baseline_bundle,
    )
    random_seed = _validate_randomization(plan["cross_method_randomization"])
    roster_sha256 = _validate_execution_roster_commitment(
        plan["execution_roster_commitment"],
        candidate_plan=candidate_plan,
        baseline_plan=baseline_plan,
    )

    candidate_method_hashes = {
        sha256_bytes(_method_raw(item)) for item in candidate_bundle.evidence_by_execution.values()
    }
    baseline_method_hashes = {
        sha256_bytes(_method_raw(item)) for item in baseline_bundle.evidence_by_execution.values()
    }
    if candidate_method_hashes != {method_pair["candidate_method_configuration_raw_sha256"]}:
        raise ComputeAuditError("candidate method configuration drifted across executions")
    if baseline_method_hashes != {
        method_pair["strongest_baseline_method_configuration_raw_sha256"]
    }:
        raise ComputeAuditError("strongest-baseline method configuration drifted across executions")
    candidate_budget_raw, candidate_budget_specification = _validate_role_budget_specification(
        bundle=candidate_bundle,
        expected_raw_sha256=method_pair["candidate_budget_specification_raw_sha256"],
        plan=candidate_plan,
        role="CANDIDATE",
    )
    baseline_budget_raw, baseline_budget_specification = _validate_role_budget_specification(
        bundle=baseline_bundle,
        expected_raw_sha256=method_pair["strongest_baseline_budget_specification_raw_sha256"],
        plan=baseline_plan,
        role="STRONGEST_BASELINE",
    )
    budget_comparison_mode = plan["budget_comparison_mode"]
    if budget_comparison_mode == "EQUALIZED_WORK" and candidate_budget_raw != baseline_budget_raw:
        raise ComputeAuditError(
            "EQUALIZED_WORK requires identical complete candidate/baseline budget specifications"
        )
    selection_summary = _validate_baseline_selection(
        plan["baseline_selection"],
        baseline_configuration_sha256=method_pair[
            "strongest_baseline_method_configuration_raw_sha256"
        ],
        evidence=evidence,
        baseline_method_id=method_pair["strongest_baseline_method_id"],
        baseline_plan=baseline_plan,
        source_commit=plan["source_commit"],
    )

    # Four executions must be four distinct processes/runs, not relabelled evidence.
    for identity_field in ("run_id", "process_nonce_sha256", "process_identity_sha256"):
        candidate_values = {
            row[identity_field] for row in candidate_report["replayed_executions"].values()
        }
        baseline_values = {
            row[identity_field] for row in baseline_report["replayed_executions"].values()
        }
        if candidate_values & baseline_values:
            raise ComputeAuditError(f"candidate/baseline reuse an execution {identity_field}")

    candidate_executions = {row["execution_id"]: row for row in candidate_plan["executions"]}
    baseline_executions = {row["execution_id"]: row for row in baseline_plan["executions"]}
    candidate_families = _family_index(candidate_plan)
    baseline_families = _family_index(baseline_plan)
    cells = {row["scientific_cell_id"]: row for row in candidate_plan["design"]["unit_seed_cells"]}

    paired_effects: list[dict[str, Any]] = []
    interactions: list[dict[str, Any]] = []
    order_rows: list[dict[str, Any]] = []
    four_run_blocks: list[dict[str, Any]] = []
    fixed_work_signature_by_role: dict[str, tuple[Any, ...]] = {}
    for mapping in mappings:
        family_id = mapping["family_id"]
        candidate_family = candidate_families[mapping["candidate_v03_family_id"]]
        baseline_family = baseline_families[mapping["strongest_baseline_v03_family_id"]]
        for cell_id in sorted(cells):
            cell = cells[cell_id]
            candidate_members = candidate_family[cell_id]["member_execution_ids"]
            baseline_members = baseline_family[cell_id]["member_execution_ids"]
            block_ids: dict[str, dict[str, str]] = {}
            effects_by_metric: dict[str, dict[str, float]] = {
                metric["metric_id"]: {} for metric in metrics
            }
            candidate_fixed_work_signature: tuple[Any, ...] | None = None
            baseline_fixed_work_signature: tuple[Any, ...] | None = None
            for member_index, environment_member in enumerate(ENVIRONMENT_MEMBERS):
                candidate_id = candidate_members[member_index]
                baseline_id = baseline_members[member_index]
                candidate_execution = candidate_executions[candidate_id]
                baseline_execution = baseline_executions[baseline_id]
                candidate_raw = candidate_bundle.evidence_by_execution[candidate_id]
                baseline_raw = baseline_bundle.evidence_by_execution[baseline_id]
                _compare_payloads(
                    candidate_raw,
                    baseline_raw,
                    budget_comparison_mode=budget_comparison_mode,
                )
                candidate_signature = (
                    candidate_execution["workload_kind"],
                    candidate_execution["scientific_work_budget_kind"],
                    candidate_execution["expected_work_count"],
                    candidate_execution["expected_work_count_unit"],
                )
                baseline_signature = (
                    baseline_execution["workload_kind"],
                    baseline_execution["scientific_work_budget_kind"],
                    baseline_execution["expected_work_count"],
                    baseline_execution["expected_work_count_unit"],
                )
                if candidate_signature[0] != baseline_signature[0]:
                    raise ComputeAuditError("candidate/baseline workload kind drifted")
                if candidate_signature[1] != "FIXED_WORK" or baseline_signature[1] != "FIXED_WORK":
                    raise ComputeAuditError("wall-clock time cannot replace the fixed-work budget")
                for role, signature in (
                    ("CANDIDATE", candidate_signature),
                    ("STRONGEST_BASELINE", baseline_signature),
                ):
                    prior = fixed_work_signature_by_role.setdefault(role, signature)
                    if prior != signature:
                        raise ComputeAuditError(
                            f"{role} fixed-work budget drifted across "
                            "environments, scientific units, or seeds"
                        )
                if (
                    budget_comparison_mode == "EQUALIZED_WORK"
                    and candidate_signature != baseline_signature
                ):
                    raise ComputeAuditError(
                        "EQUALIZED_WORK requires identical candidate/baseline fixed-work budgets"
                    )
                if candidate_fixed_work_signature is None:
                    candidate_fixed_work_signature = candidate_signature
                    baseline_fixed_work_signature = baseline_signature
                for raw_workload in (candidate_raw.workload_raw, baseline_raw.workload_raw):
                    workload_receipt = load_json_bytes(
                        raw_workload, name="compute workload receipt", require_canonical=True
                    )
                    if workload_receipt.get("exit_code") != 0:
                        raise ComputeAuditError("failed execution is retained and fails closed")

                candidate_replay = candidate_report["replayed_executions"][candidate_id]
                baseline_replay = baseline_report["replayed_executions"][baseline_id]
                for field in COMMON_ENVIRONMENT_FIELDS:
                    if candidate_replay[field] != baseline_replay[field]:
                        raise ComputeAuditError(
                            f"candidate/baseline common environment drifted: {field}"
                        )
                candidate_pre = _utc(
                    load_json_bytes(
                        candidate_raw.pre_raw, name="candidate PRE", require_canonical=True
                    )["collection_time_utc"],
                    name="candidate PRE time",
                )
                candidate_post = _utc(
                    load_json_bytes(
                        candidate_raw.post_raw, name="candidate POST", require_canonical=True
                    )["collection_time_utc"],
                    name="candidate POST time",
                )
                baseline_pre = _utc(
                    load_json_bytes(
                        baseline_raw.pre_raw, name="baseline PRE", require_canonical=True
                    )["collection_time_utc"],
                    name="baseline PRE time",
                )
                baseline_post = _utc(
                    load_json_bytes(
                        baseline_raw.post_raw, name="baseline POST", require_canonical=True
                    )["collection_time_utc"],
                    name="baseline POST time",
                )
                if candidate_post < baseline_pre:
                    observed_first = "CANDIDATE"
                elif baseline_post < candidate_pre:
                    observed_first = "STRONGEST_BASELINE"
                else:
                    raise ComputeAuditError("candidate/baseline execution intervals overlap")
                expected_first = expected_first_method_role(
                    seed_hex=random_seed,
                    analysis_id=plan["analysis_id"],
                    family_id=family_id,
                    cell_id=cell_id,
                    environment_member=environment_member,
                )
                if observed_first != expected_first:
                    raise ComputeAuditError("cross-method chronology differs from randomized order")
                order_rows.append(
                    {
                        "cell_id": cell_id,
                        "environment_member": environment_member,
                        "expected_first_method_role": expected_first,
                        "family_id": family_id,
                        "observed_first_method_role": observed_first,
                    }
                )
                block_ids[environment_member] = {
                    "candidate_execution_id": candidate_id,
                    "strongest_baseline_execution_id": baseline_id,
                }
                for metric in metrics:
                    candidate_value = _result_value(candidate_raw, metric["candidate_metric_id"])
                    baseline_value = _result_value(
                        baseline_raw, metric["strongest_baseline_metric_id"]
                    )
                    effect = _directional_effect(
                        candidate_value, baseline_value, metric["direction"]
                    )
                    effects_by_metric[metric["metric_id"]][environment_member] = effect
                    paired_effects.append(
                        {
                            "candidate_value_hex": candidate_value.hex(),
                            "cell_id": cell_id,
                            "direction": metric["direction"],
                            "direction_normalized_candidate_effect_hex": effect.hex(),
                            "environment_member": environment_member,
                            "family_id": family_id,
                            "metric_id": metric["metric_id"],
                            "parent_cluster_id": unit_to_parent[
                                cell["declared_scientific_unit_id"]
                            ],
                            "scientific_unit_id": cell["declared_scientific_unit_id"],
                            "seed_id": cell["seed_id"],
                            "strongest_baseline_value_hex": baseline_value.hex(),
                        }
                    )
            if set(block_ids) != set(ENVIRONMENT_MEMBERS):
                raise ComputeAuditError("method pair lacks a complete 2x2 four-run block")
            if candidate_fixed_work_signature is None or baseline_fixed_work_signature is None:
                raise ComputeAuditError("method pair has no fixed-work evidence")
            four_run_blocks.append(
                {
                    "budget_comparison_mode": budget_comparison_mode,
                    "candidate_fixed_work_count": candidate_fixed_work_signature[2],
                    "candidate_fixed_work_count_unit": candidate_fixed_work_signature[3],
                    "cell_id": cell_id,
                    "execution_ids": block_ids,
                    "family_id": family_id,
                    "scientific_unit_id": cell["declared_scientific_unit_id"],
                    "seed_id": cell["seed_id"],
                    "strongest_baseline_fixed_work_count": baseline_fixed_work_signature[2],
                    "strongest_baseline_fixed_work_count_unit": baseline_fixed_work_signature[3],
                    "workload_kind": candidate_fixed_work_signature[0],
                }
            )
            for metric in metrics:
                effects = effects_by_metric[metric["metric_id"]]
                interaction = effects["TARGET"] - effects["REFERENCE"]
                if not math.isfinite(interaction):
                    raise ComputeAuditError("method-by-environment interaction became non-finite")
                interactions.append(
                    {
                        "cell_id": cell_id,
                        "family_id": family_id,
                        "interpretation": (
                            "DESCRIPTIVE_METHOD_BY_COMPUTE_ENVIRONMENT_INTERACTION_"
                            "NOT_REAL_WORLD_CAUSAL_DID"
                        ),
                        "method_by_environment_interaction_hex": interaction.hex(),
                        "metric_id": metric["metric_id"],
                        "parent_cluster_id": unit_to_parent[cell["declared_scientific_unit_id"]],
                        "reference_environment_effect_hex": effects["REFERENCE"].hex(),
                        "scientific_unit_id": cell["declared_scientific_unit_id"],
                        "seed_id": cell["seed_id"],
                        "target_environment_effect_hex": effects["TARGET"].hex(),
                    }
                )

    expected_block_count = len(mappings) * len(cells)
    if len(four_run_blocks) != expected_block_count:
        raise ComputeAuditError("method-pair matrix has a missing four-run block")
    reason_codes = set(contract["formal_blockers"])
    for role, report in (
        ("CANDIDATE", candidate_report),
        ("STRONGEST_BASELINE", baseline_report),
    ):
        reason_codes.update(
            f"UPSTREAM_{role}:{reason}" for reason in report.get("reason_codes", [])
        )
    return {
        "analysis_id": plan["analysis_id"],
        "baseline_calibration_native_metric_derivation_replay_pass": False,
        "baseline_comparator_reproducible_build_proven": False,
        "baseline_selection_summary": selection_summary,
        "baseline_selection_trusted_chronology_established": False,
        "budget_comparison_mode": budget_comparison_mode,
        "budget_specification_replay": {
            "candidate": {
                "fixed_work_count": candidate_budget_specification["fixed_work_count"],
                "raw_sha256": sha256_bytes(candidate_budget_raw),
                "work_count_unit": candidate_budget_specification["work_count_unit"],
            },
            "complete_bytes_constant_within_each_method": True,
            "complete_bytes_equal_across_methods": candidate_budget_raw == baseline_budget_raw,
            "strongest_baseline": {
                "fixed_work_count": baseline_budget_specification["fixed_work_count"],
                "raw_sha256": sha256_bytes(baseline_budget_raw),
                "work_count_unit": baseline_budget_specification["work_count_unit"],
            },
        },
        "candidate_v03_report_sha256": sha256_value(candidate_report),
        "cross_method_randomization_replay_pass": True,
        "cross_method_trusted_external_chronology_established": False,
        "declared_execution_roster_byte_commitment_replay_pass": True,
        "declared_execution_roster_sha256": roster_sha256,
        "diagnostic_fixed_work_four_run_block_replay_pass": True,
        "diagnostic_method_pair_replay_pass": True,
        "diagnostic_native_adapter_replay_pass": False,
        "diagnostic_mode_authorized_scientific_input_byte_replay_pass": True,
        "diagnostic_raw_unit_payload_identity_replay_pass": True,
        "domain_semantic_unit_fingerprint_replay_pass": False,
        "external_immutable_execution_roster_established": False,
        "failed_run_omission_prevention_established": False,
        "formal_engineering_qc_pass": False,
        "formal_result_sensitivity_admission": False,
        "four_run_block_count": len(four_run_blocks),
        "four_run_blocks": four_run_blocks,
        "interpretation_scope": (
            "DESCRIPTIVE_PAIRED_METHOD_EFFECT_AND_COMPUTE_ENVIRONMENT_INTERACTION_"
            "NOT_REAL_WORLD_CAUSAL_DID"
        ),
        "method_by_environment_interactions": interactions,
        "method_pair_contract_sha256": EXPECTED_CONTRACT_SHA256,
        "method_pair_plan_sha256": sha256_bytes(method_pair_plan_raw),
        "native_adapter_status": {
            "PINN_TRAINING": "REQUIRED_NOT_IMPLEMENTED",
            "SUMO_TRAFFIC_SIMULATION": "IMPLEMENTED_DIAGNOSTIC_NOT_INTEGRATED",
        },
        "paired_method_effects": paired_effects,
        "p_value_nonsignificance_interpreted_as_equivalence": False,
        "parent_cluster_sampling_independence_established": False,
        "randomized_order_replay": order_rows,
        "raw_byte_identity_establishes_domain_semantic_independence": False,
        "reason_codes": sorted(reason_codes),
        "schema_version": REPORT_SCHEMA_VERSION,
        "scientific_effect_equivalence_evaluated": False,
        "scientific_independence_established": False,
        "supplied_score_baseline_selection_replay_pass": True,
        "scientific_inference_supported": False,
        "seeds_counted_as_scientific_replicates": False,
        "strongest_baseline_v03_report_sha256": sha256_value(baseline_report),
        "trusted_launcher_execution_issuance_established": False,
    }


def _read_bundle(
    *,
    plan: Path,
    catalog: Path,
    order: Path,
    environment_contract: Path,
    sensitivity_contract: Path,
) -> V03RawBundle:
    evidence, _ = v03._read_evidence_catalog(catalog)
    return V03RawBundle(
        analysis_plan_raw=plan.read_bytes(),
        evidence_by_execution=evidence,
        execution_order_receipt_raw=order.read_bytes(),
        environment_contract_raw=environment_contract.read_bytes(),
        sensitivity_contract_raw=sensitivity_contract.read_bytes(),
    )


def _read_named_raw_artifacts(values: Sequence[str], *, name: str) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    for value in values:
        identifier, separator, path_text = value.partition("=")
        if separator != "=" or not path_text:
            raise ComputeAuditError(f"{name} must use IDENTIFIER=PATH")
        identifier = require_identifier(identifier, name=f"{name} identifier")
        if identifier in result:
            raise ComputeAuditError(f"{name} repeats an identifier")
        try:
            result[identifier] = Path(path_text).read_bytes()
        except OSError as exc:
            raise ComputeAuditError(f"cannot read {name} for {identifier}") from exc
    if not result:
        raise ComputeAuditError(f"{name} cannot be empty")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Replay a raw candidate/strongest-baseline v0.4 method pair"
    )
    parser.add_argument("--method-pair-plan", type=Path, required=True)
    parser.add_argument("--method-pair-contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--candidate-analysis-plan", type=Path, required=True)
    parser.add_argument("--candidate-evidence-catalog", type=Path, required=True)
    parser.add_argument("--candidate-execution-order-receipt", type=Path, required=True)
    parser.add_argument("--candidate-environment-contract", type=Path, required=True)
    parser.add_argument("--candidate-sensitivity-contract", type=Path, default=v03.DEFAULT_CONTRACT)
    parser.add_argument("--baseline-analysis-plan", type=Path, required=True)
    parser.add_argument("--baseline-evidence-catalog", type=Path, required=True)
    parser.add_argument("--baseline-execution-order-receipt", type=Path, required=True)
    parser.add_argument("--baseline-environment-contract", type=Path, required=True)
    parser.add_argument("--baseline-sensitivity-contract", type=Path, default=v03.DEFAULT_CONTRACT)
    parser.add_argument("--baseline-comparator-registry", type=Path, required=True)
    parser.add_argument(
        "--baseline-comparator-dependency-lock",
        action="append",
        required=True,
        metavar="METHOD_ID=PATH",
    )
    parser.add_argument(
        "--baseline-comparator-implementation-artifact",
        action="append",
        required=True,
        metavar="METHOD_ID=PATH",
    )
    parser.add_argument(
        "--baseline-calibration-output",
        action="append",
        required=True,
        metavar="SCORE_RECORD_ID=PATH",
    )
    parser.add_argument(
        "--baseline-metric-derivation-report",
        action="append",
        required=True,
        metavar="SCORE_RECORD_ID=PATH",
    )
    parser.add_argument("--baseline-selection-protocol", type=Path, required=True)
    parser.add_argument("--baseline-selection-report", type=Path, required=True)
    parser.add_argument(
        "--sumo-native-adapter-contract",
        type=Path,
        default=SUMO_NATIVE_ADAPTER_CONTRACT,
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        candidate = _read_bundle(
            plan=args.candidate_analysis_plan,
            catalog=args.candidate_evidence_catalog,
            order=args.candidate_execution_order_receipt,
            environment_contract=args.candidate_environment_contract,
            sensitivity_contract=args.candidate_sensitivity_contract,
        )
        baseline = _read_bundle(
            plan=args.baseline_analysis_plan,
            catalog=args.baseline_evidence_catalog,
            order=args.baseline_execution_order_receipt,
            environment_contract=args.baseline_environment_contract,
            sensitivity_contract=args.baseline_sensitivity_contract,
        )
        pair_evidence = MethodPairEvidence(
            candidate=candidate,
            strongest_baseline=baseline,
            baseline_calibration_output_raw_by_score_record_id=_read_named_raw_artifacts(
                args.baseline_calibration_output,
                name="baseline calibration output",
            ),
            baseline_comparator_registry_raw=args.baseline_comparator_registry.read_bytes(),
            baseline_comparator_dependency_lock_raw_by_method=_read_named_raw_artifacts(
                args.baseline_comparator_dependency_lock,
                name="baseline comparator dependency lock",
            ),
            baseline_comparator_implementation_artifact_raw_by_method=(
                _read_named_raw_artifacts(
                    args.baseline_comparator_implementation_artifact,
                    name="baseline comparator implementation artifact",
                )
            ),
            baseline_metric_derivation_report_raw_by_score_record_id=(
                _read_named_raw_artifacts(
                    args.baseline_metric_derivation_report,
                    name="baseline metric derivation report",
                )
            ),
            baseline_selection_protocol_raw=args.baseline_selection_protocol.read_bytes(),
            baseline_selection_report_raw=args.baseline_selection_report.read_bytes(),
            sumo_native_adapter_contract_raw=args.sumo_native_adapter_contract.read_bytes(),
        )
        report = verify_method_pair(
            method_pair_plan_raw=args.method_pair_plan.read_bytes(),
            evidence=pair_evidence,
            method_pair_contract_raw=args.method_pair_contract.read_bytes(),
        )
        write_exclusive(args.output, canonical_json_bytes(report))
    except (ComputeAuditError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0 if report["formal_result_sensitivity_admission"] else 3


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
