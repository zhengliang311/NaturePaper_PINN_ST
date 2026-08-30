"""Replay production v0.3 compute evidence against native SUMO evidence (v0.2).

This is a diagnostic raw-evidence bridge.  It accepts no caller-produced
compute projection, workload receipt, work-count projection, v0.3 report, or
verifier callback.  The bridge snapshots two strict v0.3 raw bundles, invokes
the production v0.3 verifier, independently invokes the public compute v0.3
PRE/workload/POST verifier for every execution, and derives every native SUMO
receipt again from retained artifacts.

The positive fields establish bounded raw-byte consistency only.  They do not
establish that a SUMO subprocess was launched by a trusted authority, that the
declared roster existed outside the submitted bundle before execution, or that
the evidence supports formal admission, method selection, or scientific
inference.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from types import MappingProxyType
from typing import Any

from cascade_pinn.sumo.native_result_adapter import (
    EXPECTED_CONTRACT_SHA256 as EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256,
)
from cascade_pinn.sumo.native_result_adapter import (
    SumoNativeResultAdapterError,
    SumoNativeResultEvidence,
    derive_native_result_receipt,
)
from scripts.remote import verify_compute_environment_v03 as compute_v03
from scripts.remote import verify_result_sensitivity_method_pair_v041 as method_pair_v041
from scripts.remote import verify_result_sensitivity_v03 as v03
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    load_json_bytes,
    require_exact_keys,
    require_identifier,
    require_sha256,
    sha256_bytes,
    sha256_value,
)

ROOT = Path(__file__).resolve().parents[2]
NATIVE_ADAPTER_CONTRACT = ROOT / "configs/physics/sumo_native_result_adapter_contract_v0.1.json"
BRIDGE_CONTRACT = ROOT / "configs/environments/sumo_method_pair_raw_replay_contract_v0.2.json"
SCHEMA_VERSION = "SUMO-METHOD-PAIR-RAW-REPLAY-REPORT-v0.2"
CONTRACT_SCHEMA_VERSION = "SUMO-METHOD-PAIR-RAW-REPLAY-CONTRACT-v0.2"
EXPECTED_BRIDGE_CONTRACT_SHA256 = "8a1ecf1f9e2c99eb97681007ff0931c039c72035003e5011148c6d7fdafb0fcc"
METHOD_ROLES = ("CANDIDATE", "STRONGEST_BASELINE")
ENVIRONMENT_ROLES = ("REFERENCE", "TARGET")
PRIMARY_METRIC_ID = "planned_demand_finite_horizon_system_time_lower_bound_sum_ms"
BUDGET_SCHEMA_VERSION = "METHOD-FIXED-WORK-BUDGET-SPECIFICATION-v0.4"
FACTOR_AXES = tuple(v03.AXES)
AXIS_PAIR_FIELDS = {
    "PHYSICAL_HARDWARE": "physical_hardware_identity_sha256",
    "FIRMWARE_DRIVER": "firmware_driver_identity_sha256",
    "OS_KERNEL": "os_kernel_identity_sha256",
    "INTERPRETER_RUNTIME": "interpreter_runtime_identity_sha256",
    "SUMO_TRACI_RUNTIME": "sumo_traci_runtime_identity_sha256",
    "SCIENTIFIC_LIBRARIES": "scientific_libraries_identity_sha256",
    "NUMERICAL_POLICY": "numerical_policy_identity_sha256",
}

# These limits are enforced before parsing, hashing, verify_analysis, verify_run,
# or native derivation.  They deliberately bound a portable in-memory verifier;
# they are not a city-scale streaming claim.
_MAX_EXECUTIONS_PER_METHOD = 4096
_MAX_TOTAL_EXECUTIONS = 4096
_MAX_SEMANTIC_PAYLOADS_PER_EXECUTION = 4096
_MAX_TOTAL_SEMANTIC_PAYLOAD_ENTRIES = 65_536
_MAX_TOTAL_IDENTIFIER_UTF8_BYTES = 8_388_608
_MAX_BUNDLE_CONTROL_RAW_BYTES = 16_000_000
_MAX_V03_EVIDENCE_FIELD_BYTES = 268_435_456
_MAX_V03_EXECUTION_RAW_BYTES = 536_870_912
_MAX_NATIVE_CONTROL_RAW_BYTES = 16_000_000
_MAX_NATIVE_ARTIFACT_RAW_BYTES = 268_435_456
_MAX_NATIVE_EXECUTION_RAW_BYTES = 536_870_912
_MAX_ALL_INPUT_RAW_BYTES = 1_073_741_824
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}\Z")
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))

# Reuse the already-public strict bundle type.  No report or callback is part of
# this type, and v0.2 reconstructs every ExecutionEvidence instance below.
V03RawBundle = method_pair_v041.V03RawBundle


@dataclass(frozen=True, slots=True)
class SumoMethodPairRawReplayEvidence:
    """Complete candidate/baseline raw bundles plus native evidence only."""

    candidate: V03RawBundle
    strongest_baseline: V03RawBundle
    native_evidence_by_method_role: Mapping[str, Mapping[str, SumoNativeResultEvidence]]


@dataclass(frozen=True, slots=True)
class _BundlePreflight:
    execution_count: int
    execution_ids: frozenset[str]
    identifier_utf8_byte_count: int
    raw_byte_count: int
    semantic_payload_entry_count: int


@dataclass(frozen=True, slots=True)
class _NativePreflight:
    execution_ids_by_role: tuple[tuple[str, tuple[str, ...]], ...]
    raw_byte_count: int


def _load_bridge_contract() -> tuple[dict[str, Any], bytes]:
    try:
        raw = BRIDGE_CONTRACT.read_bytes()
    except OSError as exc:
        raise ComputeAuditError("cannot read the pinned v0.2 bridge contract") from exc
    if sha256_bytes(raw) != EXPECTED_BRIDGE_CONTRACT_SHA256:
        raise ComputeAuditError("v0.2 bridge contract differs from pinned exact bytes")
    contract = load_json_bytes(
        raw, name="SUMO method-pair raw-replay contract v0.2", require_canonical=False
    )
    if contract.get("schema_version") != CONTRACT_SCHEMA_VERSION:
        raise ComputeAuditError("v0.2 bridge contract schema differs")
    if contract.get("limits") != {
        "all_input_raw_bytes": _MAX_ALL_INPUT_RAW_BYTES,
        "bundle_control_raw_bytes": _MAX_BUNDLE_CONTROL_RAW_BYTES,
        "executions_per_method": _MAX_EXECUTIONS_PER_METHOD,
        "native_artifact_raw_bytes": _MAX_NATIVE_ARTIFACT_RAW_BYTES,
        "native_control_raw_bytes": _MAX_NATIVE_CONTROL_RAW_BYTES,
        "native_execution_raw_bytes": _MAX_NATIVE_EXECUTION_RAW_BYTES,
        "semantic_payloads_per_execution": _MAX_SEMANTIC_PAYLOADS_PER_EXECUTION,
        "total_identifier_utf8_bytes": _MAX_TOTAL_IDENTIFIER_UTF8_BYTES,
        "total_semantic_payload_entries": _MAX_TOTAL_SEMANTIC_PAYLOAD_ENTRIES,
        "total_candidate_baseline_executions": _MAX_TOTAL_EXECUTIONS,
        "v03_evidence_field_raw_bytes": _MAX_V03_EVIDENCE_FIELD_BYTES,
        "v03_execution_raw_bytes": _MAX_V03_EXECUTION_RAW_BYTES,
    }:
        raise ComputeAuditError("v0.2 bridge resource limits differ")
    if contract.get("pins") != {
        "compute_environment_pair_schema_version": "COMPUTE_ENVIRONMENT_PAIR-v0.3",
        "native_adapter_contract_raw_sha256": EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256,
        "native_result_receipt_schema_version": ("SUMO-NATIVE-RESULT-DERIVATION-RECEIPT-v0.1"),
        "result_sensitivity_contract_raw_sha256": v03.EXPECTED_CONTRACT_SHA256,
        "result_sensitivity_report_schema_version": "RESULT_SENSITIVITY_REPORT-v0.3",
    }:
        raise ComputeAuditError("v0.2 bridge upstream pins differ")
    if contract.get("admission_policy") != {
        "actual_sumo_subprocess_execution_can_pass": False,
        "formal_admission_can_pass": False,
        "method_selection_can_pass": False,
        "scientific_inference_can_pass": False,
        "trusted_launcher_issuance_can_pass": False,
        "trusted_preexecution_chronology_can_pass": False,
        "work_count_semantic_reexecution_can_pass": False,
    }:
        raise ComputeAuditError("v0.2 bridge admission boundary differs")
    if contract.get("raw_replay_policy") != {
        "native_sumo_raw_replay_can_pass": True,
        "scientific_result_to_native_metric_semantic_crosswalk_implemented": False,
        "v03_compute_raw_replay_can_pass": True,
        "work_count_raw_binding_replay_can_pass": True,
    }:
        raise ComputeAuditError("v0.2 bridge raw-replay policy differs")
    if contract.get("input_policy") != {
        "caller_compute_projection_allowed": False,
        "caller_v03_report_allowed": False,
        "caller_verifier_callback_allowed": False,
        "caller_work_count_projection_allowed": False,
        "caller_workload_receipt_projection_allowed": False,
        "native_evidence_roles": list(METHOD_ROLES),
        "production_v03_environment_verifier_mode": "PRODUCTION_DEFAULT",
        "semantic_payload_raw_nonempty_required": True,
        "snapshot_second_preflight_required": True,
        "strict_execution_evidence_copy_required": True,
    }:
        raise ComputeAuditError("v0.2 bridge input policy differs")
    if contract.get("compute_identity_policy") != {
        "candidate_baseline_environment_contract_exact_bytes_required": True,
        "candidate_baseline_same_environment_actual_placement_equal_required": True,
        "direct_pair_actual_placement_to_report_bound_launcher_to_plan_three_way_required": True,
        "factor_axes_source": "VERIFIED_COMPUTE_PAIR_COMPARISON_VALUES",
        "sumo_binary_and_semantic_version_exact_cross_binding_required": True,
        "sumo_identity_sources": [
            "VERIFIED_COMPUTE_PAIR_SUMO_AXIS_EVIDENCE",
            "NATIVE_RUN_AUTHORITY",
            "NATIVE_SOURCE_OUTPUT_MANIFEST",
            "NATIVE_RECEIPT_BOUND_AUTHORITY_AND_MANIFEST",
        ],
    }:
        raise ComputeAuditError("v0.2 bridge compute-identity policy differs")
    if contract.get("fair_simulation_policy") != {
        "budget_specification_exact_keys": [
            "fixed_work_count",
            "schema_version",
            "work_budget_kind",
            "work_count_unit",
        ],
        "budget_specification_schema_version": BUDGET_SCHEMA_VERSION,
        "candidate_baseline_canonical_budget_bytes_exact_equal_required": True,
        "candidate_baseline_fixed_simulation_step_signature_equal_required": True,
        "exactly_one_budget_specification_per_execution_required": True,
        "four_run_expected_simulation_step_count_equal_required": True,
        "four_run_start_step_terminal_time_grid_equal_required": True,
        "four_run_successful_simulation_step_count_equal_required": True,
        "time_grid_sources": [
            "NATIVE_RUN_AUTHORITY",
            "NATIVE_SOURCE_OUTPUT_MANIFEST",
            "NATIVE_RECEIPT_BOUND_AUTHORITY_AND_MANIFEST",
        ],
    }:
        raise ComputeAuditError("v0.2 bridge fair-simulation policy differs")
    if set(contract) != {
        "admission_policy",
        "compute_identity_policy",
        "fair_simulation_policy",
        "input_policy",
        "limits",
        "pins",
        "raw_replay_policy",
        "schema_version",
    }:
        raise ComputeAuditError("v0.2 bridge contract has unknown or missing sections")
    return contract, raw


def _bounded_exact_bytes(
    value: object,
    *,
    name: str,
    maximum: int,
    allow_empty: bool = False,
) -> int:
    if type(value) is not bytes:
        raise ComputeAuditError(f"{name} must be exact bytes")
    if not allow_empty and not value:
        raise ComputeAuditError(f"{name} must be non-empty")
    if len(value) > maximum:
        raise ComputeAuditError(f"{name} exceeds its raw-byte resource limit")
    return len(value)


def _preflight_bundle(bundle: object, *, name: str) -> _BundlePreflight:
    """Count and bound raw input without parsing or hashing any supplied byte."""

    if type(bundle) is not V03RawBundle:
        raise ComputeAuditError(f"{name} must use the exact V03RawBundle type")
    total = 0
    identifier_utf8_bytes = 0
    semantic_payload_entries = 0
    for field_name in (
        "analysis_plan_raw",
        "execution_order_receipt_raw",
        "environment_contract_raw",
        "sensitivity_contract_raw",
    ):
        total += _bounded_exact_bytes(
            getattr(bundle, field_name),
            name=f"{name} {field_name}",
            maximum=_MAX_BUNDLE_CONTROL_RAW_BYTES,
        )
    evidence_map = bundle.evidence_by_execution
    if type(evidence_map) not in {dict, _MAPPING_PROXY_TYPE} or not evidence_map:
        raise ComputeAuditError(
            f"{name} evidence mapping must be a non-empty exact dict or sealed snapshot"
        )
    if len(evidence_map) > _MAX_EXECUTIONS_PER_METHOD:
        raise ComputeAuditError(f"{name} has too many executions")
    for execution_id, evidence in evidence_map.items():
        if type(execution_id) is not str or _IDENTIFIER.fullmatch(execution_id) is None:
            raise ComputeAuditError(f"{name} execution id is invalid")
        identifier_utf8_bytes += len(execution_id.encode("utf-8"))
        if identifier_utf8_bytes > _MAX_TOTAL_IDENTIFIER_UTF8_BYTES:
            raise ComputeAuditError(f"{name} exceeds the total identifier UTF-8 byte limit")
        if type(evidence) is not v03.ExecutionEvidence:
            raise ComputeAuditError(
                f"{name} evidence must use the exact strict ExecutionEvidence type"
            )
        execution_total = 0
        for definition in fields(v03.ExecutionEvidence):
            if definition.name == "semantic_payload_raw_by_id":
                continue
            raw = getattr(evidence, definition.name)
            if raw is None and definition.name.startswith("wall_clock_sampler_"):
                continue
            count = _bounded_exact_bytes(
                raw,
                name=f"{name} {execution_id} {definition.name}",
                maximum=_MAX_V03_EVIDENCE_FIELD_BYTES,
            )
            execution_total += count
            total += count
        payloads = evidence.semantic_payload_raw_by_id
        if type(payloads) not in {dict, _MAPPING_PROXY_TYPE} or not payloads:
            raise ComputeAuditError(
                f"{name} {execution_id} semantic payloads must be a non-empty exact dict "
                "or sealed snapshot"
            )
        if len(payloads) > _MAX_SEMANTIC_PAYLOADS_PER_EXECUTION:
            raise ComputeAuditError(f"{name} {execution_id} has too many semantic payloads")
        semantic_payload_entries += len(payloads)
        if semantic_payload_entries > _MAX_TOTAL_SEMANTIC_PAYLOAD_ENTRIES:
            raise ComputeAuditError(f"{name} exceeds the total semantic-payload entry limit")
        for payload_id, raw in payloads.items():
            if type(payload_id) is not str or _IDENTIFIER.fullmatch(payload_id) is None:
                raise ComputeAuditError(f"{name} semantic payload id is invalid")
            identifier_utf8_bytes += len(payload_id.encode("utf-8"))
            if identifier_utf8_bytes > _MAX_TOTAL_IDENTIFIER_UTF8_BYTES:
                raise ComputeAuditError(f"{name} exceeds the total identifier UTF-8 byte limit")
            count = _bounded_exact_bytes(
                raw,
                name=f"{name} {execution_id} semantic payload {payload_id}",
                maximum=_MAX_V03_EVIDENCE_FIELD_BYTES,
            )
            execution_total += count
            total += count
        if execution_total > _MAX_V03_EXECUTION_RAW_BYTES:
            raise ComputeAuditError(
                f"{name} {execution_id} v0.3 evidence exceeds its per-execution "
                "aggregate raw-byte limit"
            )
    return _BundlePreflight(
        execution_count=len(evidence_map),
        execution_ids=frozenset(evidence_map),
        identifier_utf8_byte_count=identifier_utf8_bytes,
        raw_byte_count=total,
        semantic_payload_entry_count=semantic_payload_entries,
    )


def _preflight_native(
    value: object,
    *,
    expected_execution_ids_by_role: Mapping[str, set[str]],
) -> _NativePreflight:
    if type(value) not in {dict, _MAPPING_PROXY_TYPE} or set(value) != set(METHOD_ROLES):
        raise ComputeAuditError("native evidence must be an exact two-role candidate/baseline dict")
    total = 0
    for role in METHOD_ROLES:
        evidence_map = value[role]
        if type(evidence_map) not in {dict, _MAPPING_PROXY_TYPE}:
            raise ComputeAuditError(
                f"{role} native evidence must be an exact dict or sealed snapshot"
            )
        if set(evidence_map) != expected_execution_ids_by_role[role]:
            raise ComputeAuditError(
                f"{role} native evidence set differs from the submitted v0.3 bundle"
            )
        for execution_id, evidence in evidence_map.items():
            if type(evidence) is not SumoNativeResultEvidence:
                raise ComputeAuditError(
                    "native evidence must use the exact SumoNativeResultEvidence type"
                )
            execution_total = 0
            for definition in fields(SumoNativeResultEvidence):
                raw = getattr(evidence, definition.name)
                maximum = (
                    _MAX_NATIVE_CONTROL_RAW_BYTES
                    if definition.name in {"run_authority_raw", "source_output_manifest_raw"}
                    else _MAX_NATIVE_ARTIFACT_RAW_BYTES
                )
                count = _bounded_exact_bytes(
                    raw,
                    name=f"{role} {execution_id} native {definition.name}",
                    maximum=maximum,
                )
                execution_total += count
                total += count
            if execution_total > _MAX_NATIVE_EXECUTION_RAW_BYTES:
                raise ComputeAuditError(
                    f"{role} {execution_id} native evidence exceeds its aggregate limit"
                )
    return _NativePreflight(
        execution_ids_by_role=tuple((role, tuple(sorted(value[role]))) for role in METHOD_ROLES),
        raw_byte_count=total,
    )


def _snapshot_execution(evidence: v03.ExecutionEvidence) -> v03.ExecutionEvidence:
    payloads = MappingProxyType(dict(evidence.semantic_payload_raw_by_id))
    return v03.ExecutionEvidence(
        pre_raw=evidence.pre_raw,
        workload_raw=evidence.workload_raw,
        post_raw=evidence.post_raw,
        scientific_workload_raw=evidence.scientific_workload_raw,
        semantic_payload_manifest_raw=evidence.semantic_payload_manifest_raw,
        semantic_payload_raw_by_id=payloads,
        launcher_placement_raw=evidence.launcher_placement_raw,
        work_count_receipt_raw=evidence.work_count_receipt_raw,
        work_count_trace_raw=evidence.work_count_trace_raw,
        scientific_result_raw=evidence.scientific_result_raw,
        semantic_result_manifest_raw=evidence.semantic_result_manifest_raw,
        wall_clock_sampler_raw=evidence.wall_clock_sampler_raw,
        wall_clock_sampler_source_raw=evidence.wall_clock_sampler_source_raw,
        wall_clock_sampler_executable_raw=evidence.wall_clock_sampler_executable_raw,
    )


def _snapshot_bundle(bundle: V03RawBundle) -> V03RawBundle:
    # ``dict(exact_dict)`` takes one bounded key/value snapshot under the CPython
    # interpreter lock.  Every frozen ExecutionEvidence is then reconstructed,
    # including a sealed copy of its otherwise mutable payload mapping.
    analysis_plan_raw = bundle.analysis_plan_raw
    execution_order_receipt_raw = bundle.execution_order_receipt_raw
    environment_contract_raw = bundle.environment_contract_raw
    sensitivity_contract_raw = bundle.sensitivity_contract_raw
    source = dict(bundle.evidence_by_execution)
    copied = {
        execution_id: _snapshot_execution(evidence) for execution_id, evidence in source.items()
    }
    return V03RawBundle(
        analysis_plan_raw=analysis_plan_raw,
        evidence_by_execution=MappingProxyType(copied),
        execution_order_receipt_raw=execution_order_receipt_raw,
        environment_contract_raw=environment_contract_raw,
        sensitivity_contract_raw=sensitivity_contract_raw,
    )


def _snapshot_native(
    raw: Mapping[str, Mapping[str, SumoNativeResultEvidence]],
) -> Mapping[str, Mapping[str, SumoNativeResultEvidence]]:
    outer = dict(raw)
    result: dict[str, Mapping[str, SumoNativeResultEvidence]] = {}
    for role in METHOD_ROLES:
        source = dict(outer[role])
        copied: dict[str, SumoNativeResultEvidence] = {}
        for execution_id, evidence in source.items():
            copied[execution_id] = SumoNativeResultEvidence(
                **{
                    definition.name: getattr(evidence, definition.name)
                    for definition in fields(SumoNativeResultEvidence)
                }
            )
        result[role] = MappingProxyType(copied)
    return MappingProxyType(result)


def _git_oid(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or len(value) not in {40, 64}
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ComputeAuditError(f"{name} must be a lowercase 40- or 64-hex object id")
    return value


def _plan_projection(raw: bytes, *, name: str) -> dict[str, Any]:
    plan = load_json_bytes(raw, name=f"{name} v0.3 plan", require_canonical=True)
    analysis_id = require_identifier(plan.get("analysis_id"), name=f"{name} analysis id")
    source_commit = _git_oid(plan.get("source_commit"), name=f"{name} source commit")
    executions = plan.get("executions")
    contrasts = plan.get("contrasts")
    if type(executions) is not list or not executions:
        raise ComputeAuditError(f"{name} v0.3 plan has no executions")
    if type(contrasts) is not list or not contrasts:
        raise ComputeAuditError(f"{name} v0.3 plan has no contrasts")
    execution_by_id: dict[str, dict[str, Any]] = {}
    for row in executions:
        if type(row) is not dict:
            raise ComputeAuditError(f"{name} execution row must be an object")
        execution_id = require_identifier(row.get("execution_id"), name=f"{name} execution id")
        if execution_id in execution_by_id:
            raise ComputeAuditError(f"{name} repeats an execution id")
        execution_by_id[execution_id] = row
    member_by_execution: dict[str, dict[str, Any]] = {}
    for contrast in contrasts:
        if type(contrast) is not dict:
            raise ComputeAuditError(f"{name} contrast row must be an object")
        members = contrast.get("member_execution_ids")
        if type(members) is not list or len(members) != 2:
            raise ComputeAuditError(f"{name} contrast must contain exactly two members")
        for index, execution_id in enumerate(members):
            require_identifier(execution_id, name=f"{name} contrast member")
            if execution_id not in execution_by_id or execution_id in member_by_execution:
                raise ComputeAuditError(
                    f"{name} contrast membership is incomplete, duplicate, or unknown"
                )
            member_by_execution[execution_id] = {
                "contrast_family_id": contrast.get("contrast_family_id"),
                "contrast_id": contrast.get("contrast_id"),
                "contrast_type": contrast.get("contrast_type"),
                "environment_role": ENVIRONMENT_ROLES[index],
                "preregistered_axis_category": contrast.get("preregistered_axis_category"),
                "preregistered_changed_axes": contrast.get("preregistered_changed_axes"),
                "preregistered_host_instance_relationship": contrast.get(
                    "preregistered_host_instance_relationship"
                ),
            }
    if set(member_by_execution) != set(execution_by_id):
        raise ComputeAuditError(f"{name} executions are not exactly covered by contrasts")
    by_cell_role: dict[tuple[str, str], dict[str, Any]] = {}
    for execution_id, execution in execution_by_id.items():
        cell_id = require_identifier(
            execution.get("scientific_cell_id"), name=f"{name} scientific cell id"
        )
        member = member_by_execution[execution_id]
        key = (cell_id, member["environment_role"])
        if key in by_cell_role:
            raise ComputeAuditError(f"{name} duplicates a cell/environment member")
        by_cell_role[key] = {
            **member,
            "execution": execution,
            "execution_id": execution_id,
            "scientific_cell_id": cell_id,
        }
    cells = {cell for cell, _ in by_cell_role}
    required = {(cell, role) for cell in cells for role in ENVIRONMENT_ROLES}
    if set(by_cell_role) != required:
        raise ComputeAuditError(f"{name} lacks a complete reference/target crossing")
    return {
        "analysis_id": analysis_id,
        "by_cell_role": by_cell_role,
        "cells": cells,
        "execution_by_id": execution_by_id,
        "source_commit": source_commit,
    }


def _replay_bundle(bundle: V03RawBundle, *, name: str) -> dict[str, Any]:
    report = v03.verify_analysis(
        analysis_plan_raw=bundle.analysis_plan_raw,
        evidence_by_execution=bundle.evidence_by_execution,
        execution_order_receipt_raw=bundle.execution_order_receipt_raw,
        environment_contract_raw=bundle.environment_contract_raw,
        environment_verifier=None,
        test_only_allow_environment_verifier=False,
        sensitivity_contract_raw=bundle.sensitivity_contract_raw,
    )
    if report.get("schema_version") != "RESULT_SENSITIVITY_REPORT-v0.3":
        raise ComputeAuditError(f"{name} v0.3 report schema differs")
    if report.get("environment_verifier_mode") != "PRODUCTION_DEFAULT":
        raise ComputeAuditError(f"{name} did not use the production v0.3 verifier")
    for field in (
        "diagnostic_design_and_environment_replay_pass",
        "diagnostic_result_byte_sensitivity_replay_pass",
        "diagnostic_scientific_input_raw_binding_replay_pass",
    ):
        if report.get(field) is not True:
            raise ComputeAuditError(f"{name} upstream raw replay did not pass: {field}")
    if (
        report.get("formal_result_sensitivity_admission") is not False
        or report.get("scientific_inference_supported") is not False
        or report.get("work_count_semantic_replay_implemented") is not False
    ):
        raise ComputeAuditError(f"{name} upstream authority boundary changed")
    return report


def _semantic_projection(evidence: v03.ExecutionEvidence, *, name: str) -> dict[str, Any]:
    manifest = load_json_bytes(
        evidence.semantic_payload_manifest_raw,
        name=f"{name} semantic manifest",
        require_canonical=True,
    )
    workload = load_json_bytes(
        evidence.scientific_workload_raw,
        name=f"{name} scientific workload",
        require_canonical=True,
    )
    work_count = load_json_bytes(
        evidence.work_count_receipt_raw,
        name=f"{name} work-count receipt",
        require_canonical=True,
    )
    payload_rows = manifest.get("payloads")
    if type(payload_rows) is not list or not payload_rows:
        raise ComputeAuditError(f"{name} semantic manifest has no payload rows")
    role_payloads: dict[str, list[tuple[str, bytes]]] = {}
    for row in payload_rows:
        if type(row) is not dict:
            raise ComputeAuditError(f"{name} semantic payload row must be an object")
        payload_id = require_identifier(row.get("payload_id"), name=f"{name} payload id")
        role = require_identifier(row.get("semantic_role"), name=f"{name} semantic role")
        if payload_id not in evidence.semantic_payload_raw_by_id:
            raise ComputeAuditError(f"{name} semantic payload bytes are missing")
        role_payloads.setdefault(role, []).append(
            (payload_id, evidence.semantic_payload_raw_by_id[payload_id])
        )
    for rows in role_payloads.values():
        rows.sort(key=lambda row: row[0])
    for required_role in (
        "BUDGET_SPECIFICATION",
        "METHOD_CONFIGURATION",
        "SEED_ASSIGNMENT",
        "TRAFFIC_NETWORK",
    ):
        if required_role not in role_payloads:
            raise ComputeAuditError(f"{name} lacks required semantic role {required_role}")
    if len(role_payloads["BUDGET_SPECIFICATION"]) != 1:
        raise ComputeAuditError(f"{name} must contain exactly one BUDGET_SPECIFICATION payload")
    if workload.get("workload_kind") != "SUMO_TRAFFIC_SIMULATION":
        raise ComputeAuditError(f"{name} is not a SUMO traffic-simulation workload")
    if workload.get("scientific_work_budget_kind") != "FIXED_WORK":
        raise ComputeAuditError(f"{name} does not use a fixed scientific work budget")
    if workload.get("work_count_unit") != "simulation_steps":
        raise ComputeAuditError(f"{name} workload work-count unit is not simulation_steps")
    if work_count.get("workload_kind") != "SUMO_TRAFFIC_SIMULATION":
        raise ComputeAuditError(f"{name} work-count workload kind differs")
    if work_count.get("work_count_unit") != "simulation_steps":
        raise ComputeAuditError(f"{name} work-count unit is not simulation_steps")
    declared_count = work_count.get("declared_work_count")
    if type(declared_count) is not int or declared_count < 1:
        raise ComputeAuditError(f"{name} declared work count is invalid")
    budget_raw = role_payloads["BUDGET_SPECIFICATION"][0][1]
    budget = load_json_bytes(
        budget_raw,
        name=f"{name} fixed-work budget specification",
        require_canonical=True,
    )
    require_exact_keys(
        budget,
        {
            "fixed_work_count",
            "schema_version",
            "work_budget_kind",
            "work_count_unit",
        },
        name=f"{name} fixed-work budget specification",
    )
    if budget["schema_version"] != BUDGET_SCHEMA_VERSION:
        raise ComputeAuditError(f"{name} fixed-work budget schema differs")
    if budget["work_budget_kind"] != "FIXED_WORK":
        raise ComputeAuditError(f"{name} budget kind is not FIXED_WORK")
    if budget["work_count_unit"] != "simulation_steps":
        raise ComputeAuditError(f"{name} budget unit is not simulation_steps")
    if (
        type(budget["fixed_work_count"]) is not int
        or budget["fixed_work_count"] < 1
        or budget["fixed_work_count"] != declared_count
    ):
        raise ComputeAuditError(f"{name} budget count differs from the work-count receipt")
    return {
        "budget_payload_raw": budget_raw,
        "budget_specification": dict(budget),
        "declared_scientific_unit_id": manifest.get("declared_scientific_unit_id"),
        "declared_work_count": declared_count,
        "method_payloads": tuple(role_payloads["METHOD_CONFIGURATION"]),
        "non_method_budget_payloads": {
            role: tuple(rows)
            for role, rows in sorted(role_payloads.items())
            if role not in {"BUDGET_SPECIFICATION", "METHOD_CONFIGURATION"}
        },
        "scientific_cell_id": manifest.get("scientific_cell_id"),
        "seed_assignment_sha256": manifest.get("seed_assignment_sha256"),
        "seed_id": manifest.get("seed_id"),
    }


def _direct_pair_placement(pair: Mapping[str, Any], *, execution_id: str) -> dict[str, str]:
    comparison = pair.get("comparison_values")
    if type(comparison) is not dict:
        raise ComputeAuditError(f"{execution_id} direct compute pair lacks comparison values")
    allocation = comparison.get("allocation_identity")
    if type(allocation) is not dict:
        raise ComputeAuditError(f"{execution_id} direct compute pair lacks allocation evidence")
    selected = allocation.get("selected_accelerator")
    if type(selected) is not dict:
        raise ComputeAuditError(f"{execution_id} direct compute pair lacks device evidence")
    try:
        cpuset_material = {
            "linux": allocation["linux"],
            "logical_cpu_count": allocation["logical_cpu_count"],
            "platform_family": allocation["platform_family"],
            "windows_processor_groups": allocation["windows_processor_groups"],
        }
        visible_set_material = {
            "cuda_visible_devices_present": selected["cuda_visible_devices_present"],
            "cuda_visible_devices_sha256": selected["cuda_visible_devices_sha256"],
            "cuda_visible_token_count": selected["cuda_visible_token_count"],
            "cuda_visible_token_sha256": selected["cuda_visible_token_sha256"],
        }
        selected_device_material = {
            "requested_device_ordinal": selected["requested_device_ordinal"],
            "runtime_current_device_ordinal": selected["runtime_current_device_ordinal"],
            "runtime_properties": selected["runtime_properties"],
            "selected_inventory_binding": selected["selected_inventory_binding"],
        }
    except KeyError as exc:
        raise ComputeAuditError(
            f"{execution_id} direct compute pair placement evidence is incomplete"
        ) from exc
    return {
        "actual_cpuset_identity_sha256": sha256_value(cpuset_material),
        "actual_gpu_visible_set_identity_sha256": sha256_value(visible_set_material),
        "actual_selected_device_identity_sha256": sha256_value(selected_device_material),
    }


def _direct_pair_sumo_identity(pair: Mapping[str, Any], *, execution_id: str) -> dict[str, str]:
    try:
        sumo = pair["comparison_values"]["factor_axes"]["sumo_traci_runtime"]["evidence"]["sumo"]
    except (KeyError, TypeError) as exc:
        raise ComputeAuditError(
            f"{execution_id} direct compute pair lacks verified SUMO evidence"
        ) from exc
    if type(sumo) is not dict:
        raise ComputeAuditError(f"{execution_id} verified SUMO evidence is not an object")
    binary_sha256 = require_sha256(
        sumo.get("binary_sha256"), name=f"{execution_id} verified SUMO binary"
    )
    semantic_version = sumo.get("semantic_version")
    if type(semantic_version) is not str or not semantic_version or len(semantic_version) > 128:
        raise ComputeAuditError(f"{execution_id} verified SUMO semantic version is invalid")
    return {
        "sumo_binary_sha256": binary_sha256,
        "sumo_semantic_version": semantic_version,
    }


def _compute_projection(
    *,
    bundle: V03RawBundle,
    report: Mapping[str, Any],
    plan_row: Mapping[str, Any],
    execution_id: str,
    evidence: v03.ExecutionEvidence,
) -> dict[str, Any]:
    environment_contract = load_json_bytes(
        bundle.environment_contract_raw,
        name="compute-environment v0.3 contract",
        require_canonical=False,
    )
    pair = compute_v03.verify_run(
        pre_raw=evidence.pre_raw,
        workload_raw=evidence.workload_raw,
        post_raw=evidence.post_raw,
        expected_workload_spec_raw_sha256=plan_row["compute_workload_spec_raw_sha256"],
        expected_scientific_input_manifest_sha256=sha256_bytes(evidence.scientific_workload_raw),
        contract=environment_contract,
        contract_raw=bundle.environment_contract_raw,
    )
    if (
        pair.get("pair_schema_version") != "COMPUTE_ENVIRONMENT_PAIR-v0.3"
        or pair.get("raw_replay_complete") is not True
        or pair.get("internal_consistency") is not True
        or pair.get("formal_admission") is not False
        or pair.get("eligible") is not False
    ):
        raise ComputeAuditError(
            f"{execution_id} compute PRE/workload/POST raw replay boundary changed"
        )
    replayed = report.get("replayed_executions", {}).get(execution_id)
    if type(replayed) is not dict:
        raise ComputeAuditError(f"{execution_id} is absent from the v0.3 replay report")
    factor_axes = {axis: pair[AXIS_PAIR_FIELDS[axis]] for axis in FACTOR_AXES}
    expected_report = {
        "allocation_identity_sha256": pair["allocation_identity_sha256"],
        "factor_axis_identity_sha256": factor_axes,
        "physical_instance_identity_sha256": pair["physical_instance_identity_sha256"],
        "process_identity_sha256": pair["process_identity_sha256"],
        "process_nonce_sha256": v03.process_nonce_commitment(pair["process_nonce"]),
        "run_id": pair["run_id"],
        "runtime_equivalence_identity_sha256": pair["runtime_equivalence_identity_sha256"],
        "scientific_input_manifest_sha256": pair["scientific_input_manifest_sha256"],
        "upstream_compute_pair_sha256": pair["pair_sha256"],
        "workload_receipt_sha256": pair["workload_receipt_sha256"],
    }
    for field, expected in expected_report.items():
        if replayed.get(field) != expected:
            raise ComputeAuditError(
                f"{execution_id} v0.3 report differs from direct verify_run: {field}"
            )
    actual_placement = _direct_pair_placement(pair, execution_id=execution_id)
    launcher = load_json_bytes(
        evidence.launcher_placement_raw,
        name=f"{execution_id} v0.3 launcher placement",
        require_canonical=True,
    )
    if replayed.get("launcher_placement_raw_sha256") != sha256_bytes(
        evidence.launcher_placement_raw
    ):
        raise ComputeAuditError(
            f"{execution_id} v0.3 report does not bind the launcher-placement bytes"
        )
    requested_placement = {
        "actual_cpuset_identity_sha256": launcher.get("requested_cpuset_identity_sha256"),
        "actual_gpu_visible_set_identity_sha256": launcher.get(
            "requested_gpu_visible_set_identity_sha256"
        ),
        "actual_selected_device_identity_sha256": launcher.get("requested_device_identity_sha256"),
    }
    planned_placement = {
        "actual_cpuset_identity_sha256": plan_row["expected_cpuset_identity_sha256"],
        "actual_gpu_visible_set_identity_sha256": plan_row[
            "expected_gpu_visible_set_identity_sha256"
        ],
        "actual_selected_device_identity_sha256": plan_row[
            "expected_selected_device_identity_sha256"
        ],
    }
    if actual_placement != requested_placement or actual_placement != planned_placement:
        raise ComputeAuditError(
            f"{execution_id} direct-pair actual placement differs from the "
            "v0.3-report-bound launcher projection or plan"
        )
    if (
        replayed.get("gpu_visible_set_identity_sha256")
        != actual_placement["actual_gpu_visible_set_identity_sha256"]
    ):
        raise ComputeAuditError(
            f"{execution_id} v0.3 report GPU-visible-set identity differs from direct replay"
        )
    verified_sumo_identity = _direct_pair_sumo_identity(pair, execution_id=execution_id)
    return {
        **actual_placement,
        "allocation_identity_sha256": pair["allocation_identity_sha256"],
        "environment_id": plan_row["environment_id"],
        "factor_axis_identity_sha256": factor_axes,
        "physical_instance_identity_sha256": pair["physical_instance_identity_sha256"],
        "process_identity_sha256": pair["process_identity_sha256"],
        "process_nonce_sha256": v03.process_nonce_commitment(pair["process_nonce"]),
        "raw_replay_complete": True,
        "run_id": pair["run_id"],
        "runtime_equivalence_identity_sha256": pair["runtime_equivalence_identity_sha256"],
        "scientific_input_manifest_sha256": pair["scientific_input_manifest_sha256"],
        "upstream_compute_formal_admission": False,
        "upstream_compute_pair_sha256": pair["pair_sha256"],
        "upstream_compute_reason_codes": pair["reason_codes"],
        "verified_sumo_identity": verified_sumo_identity,
        "workload_exposed_firmware_class_identity_sha256": pair[
            "workload_exposed_firmware_class_identity_sha256"
        ],
        "workload_exposed_resource_class_identity_sha256": pair[
            "workload_exposed_resource_class_identity_sha256"
        ],
        "workload_receipt_sha256": pair["workload_receipt_sha256"],
    }


def _native_projection(
    *,
    evidence: SumoNativeResultEvidence,
    v03_evidence: v03.ExecutionEvidence,
    compute: Mapping[str, Any],
    plan_row: Mapping[str, Any],
    source_commit: str,
    native_contract_raw: bytes,
) -> dict[str, Any]:
    expected_authority_sha256 = sha256_bytes(evidence.run_authority_raw)
    try:
        receipt_raw = derive_native_result_receipt(
            evidence=evidence,
            expected_run_authority_sha256=expected_authority_sha256,
            contract_raw=native_contract_raw,
        )
    except SumoNativeResultAdapterError as exc:
        raise ComputeAuditError("native SUMO result derivation failed") from exc
    receipt = load_json_bytes(
        receipt_raw, name="native SUMO derivation receipt", require_canonical=True
    )
    if (
        receipt.get("schema_version") != "SUMO-NATIVE-RESULT-DERIVATION-RECEIPT-v0.1"
        or receipt.get("adapter_contract_raw_sha256") != EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256
    ):
        raise ComputeAuditError("native SUMO receipt schema or contract pin differs")
    authority = load_json_bytes(
        evidence.run_authority_raw, name="native SUMO run authority", require_canonical=True
    )
    manifest = load_json_bytes(
        evidence.source_output_manifest_raw,
        name="native SUMO output manifest",
        require_canonical=True,
    )
    execution_id = plan_row["execution_id"]
    run_id = compute["run_id"]
    for value, field_name in (
        (authority.get("run_id"), "authority run id"),
        (manifest.get("run_id"), "manifest run id"),
        (receipt.get("run_id"), "receipt run id"),
    ):
        if value != run_id:
            raise ComputeAuditError(f"{execution_id} native {field_name} differs from v0.3")
    if receipt.get("run_authority", {}).get(
        "raw_sha256"
    ) != expected_authority_sha256 or receipt.get(
        "source_output_manifest_raw_sha256"
    ) != sha256_bytes(evidence.source_output_manifest_raw):
        raise ComputeAuditError(
            f"{execution_id} native receipt does not bind the supplied authority and manifest"
        )
    if authority.get("runtime_receipt_sha256") != sha256_bytes(v03_evidence.workload_raw):
        raise ComputeAuditError(
            f"{execution_id} native authority does not bind the v0.3 workload receipt"
        )
    expected_scientific_input = sha256_bytes(v03_evidence.scientific_workload_raw)
    if any(
        value != expected_scientific_input
        for value in (
            authority.get("scientific_input_manifest_sha256"),
            manifest.get("scientific_input_manifest_sha256"),
            compute["scientific_input_manifest_sha256"],
        )
    ):
        raise ComputeAuditError(
            f"{execution_id} native scientific input differs from v0.3 raw bytes"
        )
    if (
        authority.get("source_commit") != source_commit
        or manifest.get("source_commit") != source_commit
    ):
        raise ComputeAuditError(f"{execution_id} native source commit differs from v0.3")
    verified_sumo_identity = compute["verified_sumo_identity"]
    authority_sumo_identity = {
        "sumo_binary_sha256": authority.get("sumo_binary_sha256"),
        "sumo_semantic_version": authority.get("sumo_semantic_version"),
    }
    manifest_sumo_identity = {
        "sumo_binary_sha256": manifest.get("sumo_binary_sha256"),
        "sumo_semantic_version": manifest.get("sumo_semantic_version"),
    }
    if (
        authority_sumo_identity != verified_sumo_identity
        or manifest_sumo_identity != verified_sumo_identity
    ):
        raise ComputeAuditError(
            f"{execution_id} native SUMO binary/version differs from direct verify_run evidence"
        )
    authority_time_grid = {
        "start_time_ms": authority.get("start_time_ms"),
        "step_length_ms": authority.get("step_length_ms"),
        "terminal_time_ms": authority.get("terminal_time_ms"),
    }
    manifest_time_grid = {
        "start_time_ms": manifest.get("start_time_ms"),
        "step_length_ms": manifest.get("step_length_ms"),
        "terminal_time_ms": manifest.get("terminal_time_ms"),
    }
    if authority_time_grid != manifest_time_grid:
        raise ComputeAuditError(f"{execution_id} native authority and manifest time grids differ")
    start_time_ms = authority_time_grid["start_time_ms"]
    step_length_ms = authority_time_grid["step_length_ms"]
    terminal_time_ms = authority_time_grid["terminal_time_ms"]
    if (
        type(start_time_ms) is not int
        or start_time_ms < 0
        or type(step_length_ms) is not int
        or step_length_ms < 1
        or type(terminal_time_ms) is not int
        or terminal_time_ms <= start_time_ms
        or (terminal_time_ms - start_time_ms) % step_length_ms != 0
    ):
        raise ComputeAuditError(f"{execution_id} native SUMO time grid is invalid")
    expected_count = plan_row["expected_work_count"]
    if type(expected_count) is not int or expected_count < 1:
        raise ComputeAuditError(f"{execution_id} planned work count is invalid")
    if (
        plan_row.get("expected_work_count_unit") != "simulation_steps"
        or manifest.get("expected_successful_simulation_step_count") != expected_count
        or receipt.get("successful_simulation_step_count") != expected_count
        or receipt.get("native_work_count_replay_passed") is not True
        or (terminal_time_ms - start_time_ms) // step_length_ms != expected_count
    ):
        raise ComputeAuditError(
            f"{execution_id} planned and native SUMO simulation-step counts differ"
        )
    if (
        receipt.get("diagnostic_native_result_derivation_pass") is not True
        or receipt.get("formal_admission") is not False
        or receipt.get("scientific_inference_supported") is not False
    ):
        raise ComputeAuditError(f"{execution_id} native replay authority boundary changed")
    metric_rows = receipt.get("metric_records")
    if type(metric_rows) is not list:
        raise ComputeAuditError(f"{execution_id} native receipt lacks metric records")
    matches = [row for row in metric_rows if row.get("metric_id") == PRIMARY_METRIC_ID]
    if len(matches) != 1:
        raise ComputeAuditError(f"{execution_id} native receipt lacks the primary metric")
    metric = matches[0]
    if (
        type(metric.get("numerator")) is not int
        or metric["numerator"] < 0
        or type(metric.get("denominator")) is not int
        or metric["denominator"] < 1
        or metric.get("unit") != "milliseconds"
    ):
        raise ComputeAuditError(f"{execution_id} native primary metric is not exact")
    return {
        "expected_run_authority_raw_sha256": expected_authority_sha256,
        "joint_constraint_violation_codes": receipt["joint_constraint_violation_codes"],
        "native_joint_feasibility_for_primary_comparison": receipt[
            "joint_feasibility_for_primary_comparison"
        ],
        "native_primary_metric": {
            "denominator": metric["denominator"],
            "metric_id": PRIMARY_METRIC_ID,
            "numerator": metric["numerator"],
            "unit": metric["unit"],
        },
        "native_receipt_raw_sha256": sha256_bytes(receipt_raw),
        "output_namespace_sha256": authority["output_namespace_sha256"],
        "receipt_bound_sumo_identity": dict(verified_sumo_identity),
        "run_id": run_id,
        "simulation_step_counts": {
            "expected_simulation_step_count": expected_count,
            "successful_simulation_step_count": receipt["successful_simulation_step_count"],
        },
        "simulation_time_grid": authority_time_grid,
        "sumo_runtime_identity": {
            "sumo_binary_sha256": authority["sumo_binary_sha256"],
            "sumo_cli_argv_sha256": authority["sumo_cli_argv_sha256"],
            "sumo_semantic_version": authority["sumo_semantic_version"],
        },
    }


def _common_environment_signature(projection: Mapping[str, Any]) -> dict[str, Any]:
    return {
        field: projection[field]
        for field in (
            "actual_cpuset_identity_sha256",
            "actual_gpu_visible_set_identity_sha256",
            "actual_selected_device_identity_sha256",
            "environment_id",
            "factor_axis_identity_sha256",
            "physical_instance_identity_sha256",
            "runtime_equivalence_identity_sha256",
            "workload_exposed_firmware_class_identity_sha256",
            "workload_exposed_resource_class_identity_sha256",
        )
    }


def _require_equal_fixed_simulation_steps(
    signatures: Mapping[str, tuple[int, str]],
) -> tuple[int, str]:
    if set(signatures) != set(METHOD_ROLES):
        raise ComputeAuditError("fixed-work signatures do not cover both method roles")
    candidate = signatures["CANDIDATE"]
    baseline = signatures["STRONGEST_BASELINE"]
    if candidate != baseline or candidate[1] != "simulation_steps":
        raise ComputeAuditError(
            "candidate and strongest-baseline fixed simulation-step signatures differ"
        )
    return candidate


def _require_equal_canonical_budget_bytes(signatures: Mapping[str, bytes]) -> bytes:
    if set(signatures) != set(METHOD_ROLES):
        raise ComputeAuditError("budget bytes do not cover both method roles")
    candidate = signatures["CANDIDATE"]
    baseline = signatures["STRONGEST_BASELINE"]
    if type(candidate) is not bytes or type(baseline) is not bytes or candidate != baseline:
        raise ComputeAuditError("candidate and strongest-baseline canonical budget bytes differ")
    return candidate


def verify_sumo_method_pair_bridge(
    *,
    method_pair_analysis_id: str,
    evidence: SumoMethodPairRawReplayEvidence,
) -> dict[str, Any]:
    """Replay a complete candidate/baseline by reference/target SUMO matrix."""

    require_identifier(method_pair_analysis_id, name="method-pair analysis id")
    if type(evidence) is not SumoMethodPairRawReplayEvidence:
        raise ComputeAuditError("evidence must use the exact v0.2 evidence type")

    # This entire block deliberately precedes every supplied-byte parser, hash,
    # production verifier, and native adapter invocation.
    candidate_first = _preflight_bundle(evidence.candidate, name="candidate")
    baseline_first = _preflight_bundle(evidence.strongest_baseline, name="strongest baseline")
    if candidate_first.execution_count + baseline_first.execution_count > _MAX_TOTAL_EXECUTIONS:
        raise ComputeAuditError(
            "candidate plus strongest-baseline executions exceed the total limit"
        )
    if (
        candidate_first.semantic_payload_entry_count + baseline_first.semantic_payload_entry_count
        > _MAX_TOTAL_SEMANTIC_PAYLOAD_ENTRIES
    ):
        raise ComputeAuditError(
            "candidate plus strongest-baseline semantic payload entries exceed the total limit"
        )
    if (
        candidate_first.identifier_utf8_byte_count + baseline_first.identifier_utf8_byte_count
        > _MAX_TOTAL_IDENTIFIER_UTF8_BYTES
    ):
        raise ComputeAuditError(
            "candidate plus strongest-baseline identifier UTF-8 bytes exceed the total limit"
        )
    expected_ids = {
        "CANDIDATE": set(candidate_first.execution_ids),
        "STRONGEST_BASELINE": set(baseline_first.execution_ids),
    }
    native_first = _preflight_native(
        evidence.native_evidence_by_method_role,
        expected_execution_ids_by_role=expected_ids,
    )
    if (
        candidate_first.raw_byte_count + baseline_first.raw_byte_count + native_first.raw_byte_count
        > _MAX_ALL_INPUT_RAW_BYTES
    ):
        raise ComputeAuditError("all v0.2 input evidence exceeds the aggregate raw-byte limit")

    candidate_bundle = _snapshot_bundle(evidence.candidate)
    baseline_bundle = _snapshot_bundle(evidence.strongest_baseline)
    native_by_role = _snapshot_native(evidence.native_evidence_by_method_role)
    candidate_second = _preflight_bundle(candidate_bundle, name="candidate snapshot")
    baseline_second = _preflight_bundle(baseline_bundle, name="strongest baseline snapshot")
    if candidate_first != candidate_second or baseline_first != baseline_second:
        raise ComputeAuditError(
            "v0.3 input evidence count, roster, or aggregate bytes changed during snapshot"
        )
    snapshot_expected_ids = {
        "CANDIDATE": set(candidate_second.execution_ids),
        "STRONGEST_BASELINE": set(baseline_second.execution_ids),
    }
    native_second = _preflight_native(
        native_by_role,
        expected_execution_ids_by_role=snapshot_expected_ids,
    )
    if candidate_second.execution_count + baseline_second.execution_count > _MAX_TOTAL_EXECUTIONS:
        raise ComputeAuditError(
            "candidate plus strongest-baseline snapshot executions exceed the total limit"
        )
    if (
        candidate_second.semantic_payload_entry_count + baseline_second.semantic_payload_entry_count
        > _MAX_TOTAL_SEMANTIC_PAYLOAD_ENTRIES
    ):
        raise ComputeAuditError("snapshotted semantic payload entries exceed the total limit")
    if (
        candidate_second.identifier_utf8_byte_count + baseline_second.identifier_utf8_byte_count
        > _MAX_TOTAL_IDENTIFIER_UTF8_BYTES
    ):
        raise ComputeAuditError("snapshotted identifier UTF-8 bytes exceed the total limit")
    if (
        candidate_second.raw_byte_count
        + baseline_second.raw_byte_count
        + native_second.raw_byte_count
        > _MAX_ALL_INPUT_RAW_BYTES
    ):
        raise ComputeAuditError(
            "snapshotted v0.2 input evidence exceeds the aggregate raw-byte limit"
        )
    if native_first != native_second:
        raise ComputeAuditError(
            "native input evidence count, roster, or aggregate bytes changed during snapshot"
        )
    if candidate_bundle.environment_contract_raw != baseline_bundle.environment_contract_raw:
        raise ComputeAuditError(
            "candidate and strongest-baseline environment contract bytes differ"
        )
    _, bridge_contract_raw = _load_bridge_contract()
    bundles = {
        "CANDIDATE": candidate_bundle,
        "STRONGEST_BASELINE": baseline_bundle,
    }

    try:
        native_contract_raw = NATIVE_ADAPTER_CONTRACT.read_bytes()
    except OSError as exc:
        raise ComputeAuditError("cannot read the pinned native SUMO adapter contract") from exc
    if sha256_bytes(native_contract_raw) != EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256:
        raise ComputeAuditError("native SUMO adapter contract differs from pinned bytes")

    plans = {
        role: _plan_projection(bundle.analysis_plan_raw, name=role.lower())
        for role, bundle in bundles.items()
    }
    v03_analysis_ids = {plan["analysis_id"] for plan in plans.values()}
    if method_pair_analysis_id in v03_analysis_ids:
        raise ComputeAuditError(
            "method-pair analysis id must remain distinct from every v0.3 analysis id"
        )
    if plans["CANDIDATE"]["source_commit"] != plans["STRONGEST_BASELINE"]["source_commit"]:
        raise ComputeAuditError("candidate and baseline v0.3 source commits differ")
    if plans["CANDIDATE"]["cells"] != plans["STRONGEST_BASELINE"]["cells"]:
        raise ComputeAuditError("candidate and baseline scientific-cell rosters differ")

    reports = {role: _replay_bundle(bundle, name=role.lower()) for role, bundle in bundles.items()}
    projections: dict[str, dict[str, dict[str, Any]]] = {role: {} for role in METHOD_ROLES}
    all_run_ids: set[str] = set()
    all_process_ids: set[str] = set()
    all_process_nonces: set[str] = set()
    all_output_namespaces: set[str] = set()
    for role in METHOD_ROLES:
        bundle = bundles[role]
        plan = plans[role]
        for execution_id in sorted(plan["execution_by_id"]):
            raw_evidence = bundle.evidence_by_execution[execution_id]
            plan_row = plan["execution_by_id"][execution_id]
            semantic = _semantic_projection(raw_evidence, name=f"{role} {execution_id}")
            compute = _compute_projection(
                bundle=bundle,
                report=reports[role],
                plan_row=plan_row,
                execution_id=execution_id,
                evidence=raw_evidence,
            )
            if semantic["declared_work_count"] != plan_row["expected_work_count"]:
                raise ComputeAuditError(
                    f"{role} {execution_id} work-count receipt differs from the v0.3 plan"
                )
            native = _native_projection(
                evidence=native_by_role[role][execution_id],
                v03_evidence=raw_evidence,
                compute=compute,
                plan_row=plan_row,
                source_commit=plan["source_commit"],
                native_contract_raw=native_contract_raw,
            )
            for value, seen, name in (
                (compute["run_id"], all_run_ids, "run id"),
                (compute["process_identity_sha256"], all_process_ids, "process identity"),
                (compute["process_nonce_sha256"], all_process_nonces, "process nonce"),
                (
                    native["output_namespace_sha256"],
                    all_output_namespaces,
                    "SUMO output namespace",
                ),
            ):
                if value in seen:
                    raise ComputeAuditError(f"{name} is not globally unique")
                seen.add(value)
            projections[role][execution_id] = {
                "compute": compute,
                "native": native,
                "semantic": semantic,
            }

    method_payload_signature: dict[str, tuple[tuple[str, bytes], ...]] = {}
    budget_payload_signature: dict[str, bytes] = {}
    fixed_work_signature: dict[str, tuple[int, str]] = {}
    four_run_blocks: list[dict[str, Any]] = []
    for cell_id in sorted(plans["CANDIDATE"]["cells"]):
        block: dict[tuple[str, str], dict[str, Any]] = {}
        metadata_by_role: dict[str, dict[str, Any]] = {}
        for method_role in METHOD_ROLES:
            plan = plans[method_role]
            for environment_role in ENVIRONMENT_ROLES:
                metadata = plan["by_cell_role"][(cell_id, environment_role)]
                execution_id = metadata["execution_id"]
                block[(method_role, environment_role)] = projections[method_role][execution_id]
                metadata_by_role.setdefault(method_role, metadata)

        candidate_meta = metadata_by_role["CANDIDATE"]
        baseline_meta = metadata_by_role["STRONGEST_BASELINE"]
        for field in (
            "contrast_type",
            "preregistered_axis_category",
            "preregistered_changed_axes",
            "preregistered_host_instance_relationship",
        ):
            if candidate_meta[field] != baseline_meta[field]:
                raise ComputeAuditError(
                    f"{cell_id} candidate/baseline environment contrast differs: {field}"
                )
        changed_axes = candidate_meta["preregistered_changed_axes"]
        if type(changed_axes) is not list:
            raise ComputeAuditError(f"{cell_id} changed-axis declaration is invalid")

        for method_role in METHOD_ROLES:
            reference = block[(method_role, "REFERENCE")]
            target = block[(method_role, "TARGET")]
            if reference["semantic"] != target["semantic"]:
                raise ComputeAuditError(
                    f"{cell_id} {method_role} changed scientific inputs across environments"
                )
            observed_changed_axes = [
                axis
                for axis in FACTOR_AXES
                if reference["compute"]["factor_axis_identity_sha256"][axis]
                != target["compute"]["factor_axis_identity_sha256"][axis]
            ]
            if observed_changed_axes != changed_axes:
                raise ComputeAuditError(
                    f"{cell_id} {method_role} direct compute replay changed-axis set differs"
                )
            if (
                candidate_meta["contrast_type"] == "SAME_HOST_SUMO_VERSION"
                and reference["native"]["sumo_runtime_identity"]["sumo_semantic_version"]
                == target["native"]["sumo_runtime_identity"]["sumo_semantic_version"]
            ):
                raise ComputeAuditError(
                    f"{cell_id} SUMO-version contrast retained one semantic version"
                )
            semantic = reference["semantic"]
            method_payload = semantic["method_payloads"]
            budget_payload = semantic["budget_payload_raw"]
            work_signature = (semantic["declared_work_count"], "simulation_steps")
            if method_role in method_payload_signature:
                if method_payload_signature[method_role] != method_payload:
                    raise ComputeAuditError(
                        f"{method_role} method configuration changed across cells"
                    )
                if budget_payload_signature[method_role] != budget_payload:
                    raise ComputeAuditError(f"{method_role} budget bytes changed across cells")
                if fixed_work_signature[method_role] != work_signature:
                    raise ComputeAuditError(f"{method_role} fixed work changed across cells")
            else:
                method_payload_signature[method_role] = method_payload
                budget_payload_signature[method_role] = budget_payload
                fixed_work_signature[method_role] = work_signature

        candidate_semantic = block[("CANDIDATE", "REFERENCE")]["semantic"]
        baseline_semantic = block[("STRONGEST_BASELINE", "REFERENCE")]["semantic"]
        for field in (
            "declared_scientific_unit_id",
            "non_method_budget_payloads",
            "scientific_cell_id",
            "seed_assignment_sha256",
            "seed_id",
        ):
            if candidate_semantic[field] != baseline_semantic[field]:
                raise ComputeAuditError(
                    f"{cell_id} candidate/baseline scientific inputs differ: {field}"
                )
        for environment_role in ENVIRONMENT_ROLES:
            candidate = block[("CANDIDATE", environment_role)]
            baseline = block[("STRONGEST_BASELINE", environment_role)]
            if _common_environment_signature(candidate["compute"]) != (
                _common_environment_signature(baseline["compute"])
            ):
                raise ComputeAuditError(f"{cell_id} candidate/baseline common environment differs")
            if (
                candidate["native"]["sumo_runtime_identity"]
                != baseline["native"]["sumo_runtime_identity"]
            ):
                raise ComputeAuditError(f"{cell_id} candidate/baseline native SUMO runtime differs")

        native_fairness_signatures = [
            (
                projection["native"]["simulation_time_grid"]["start_time_ms"],
                projection["native"]["simulation_time_grid"]["step_length_ms"],
                projection["native"]["simulation_time_grid"]["terminal_time_ms"],
                projection["native"]["simulation_step_counts"]["expected_simulation_step_count"],
                projection["native"]["simulation_step_counts"]["successful_simulation_step_count"],
            )
            for projection in block.values()
        ]
        if len(set(native_fairness_signatures)) != 1:
            raise ComputeAuditError(
                f"{cell_id} four-run SUMO time grid or simulation-step count differs"
            )
        fair_start, fair_step, fair_terminal, fair_expected, fair_successful = (
            native_fairness_signatures[0]
        )
        executions = []
        all_native_feasible = True
        for method_role in METHOD_ROLES:
            for environment_role in ENVIRONMENT_ROLES:
                metadata = plans[method_role]["by_cell_role"][(cell_id, environment_role)]
                projection = block[(method_role, environment_role)]
                all_native_feasible &= projection["native"][
                    "native_joint_feasibility_for_primary_comparison"
                ]
                executions.append(
                    {
                        "actual_compute_placement": {
                            field: projection["compute"][field]
                            for field in (
                                "actual_cpuset_identity_sha256",
                                "actual_gpu_visible_set_identity_sha256",
                                "actual_selected_device_identity_sha256",
                            )
                        },
                        "compute_environment_pair_raw_replay_complete": True,
                        "environment_role": environment_role,
                        "execution_id": metadata["execution_id"],
                        "method_role": method_role,
                        "native_primary_metric": projection["native"]["native_primary_metric"],
                        "native_receipt_raw_sha256": projection["native"][
                            "native_receipt_raw_sha256"
                        ],
                        "run_id": projection["compute"]["run_id"],
                        "simulation_step_counts": projection["native"]["simulation_step_counts"],
                        "simulation_time_grid": projection["native"]["simulation_time_grid"],
                        "verified_sumo_identity": projection["compute"]["verified_sumo_identity"],
                    }
                )
        four_run_blocks.append(
            {
                "all_four_native_joint_feasibility_observed": all_native_feasible,
                "contrast_type": candidate_meta["contrast_type"],
                "executions": executions,
                "method_effect_derived": False,
                "method_selection_eligible": False,
                "preregistered_changed_factor_axes": changed_axes,
                "scientific_cell_id": cell_id,
                "shared_expected_simulation_step_count": fair_expected,
                "shared_simulation_time_grid": {
                    "start_time_ms": fair_start,
                    "step_length_ms": fair_step,
                    "terminal_time_ms": fair_terminal,
                },
                "shared_successful_simulation_step_count": fair_successful,
                "scientific_unit_id": candidate_semantic["declared_scientific_unit_id"],
                "seed_id": candidate_semantic["seed_id"],
            }
        )

    if method_payload_signature["CANDIDATE"] == method_payload_signature["STRONGEST_BASELINE"]:
        raise ComputeAuditError("candidate and strongest-baseline method bytes coincide")
    shared_fixed_work_count, shared_fixed_work_unit = _require_equal_fixed_simulation_steps(
        fixed_work_signature
    )
    shared_budget_raw = _require_equal_canonical_budget_bytes(budget_payload_signature)

    reason_codes = {
        "ACTUAL_SUMO_SUBPROCESS_EXECUTION_NOT_ATTESTED",
        "EXTERNAL_IMMUTABLE_EXECUTION_ROSTER_UNVERIFIED",
        "FAILED_RUN_OMISSION_PREVENTION_UNESTABLISHED",
        "SCIENTIFIC_RESULT_TO_NATIVE_METRIC_SEMANTIC_CROSSWALK_UNIMPLEMENTED",
        "TRUSTED_LAUNCHER_ISSUANCE_UNVERIFIED",
        "TRUSTED_PREEXECUTION_CHRONOLOGY_UNVERIFIED",
        "WORK_COUNT_SEMANTIC_REEXECUTION_UNIMPLEMENTED",
    }
    for method_role in METHOD_ROLES:
        reason_codes.update(
            f"UPSTREAM_{method_role}:{reason}"
            for reason in reports[method_role].get("reason_codes", [])
        )
    return {
        "actual_sumo_subprocess_execution_verified": False,
        "candidate_v03_analysis_id": plans["CANDIDATE"]["analysis_id"],
        "bridge_contract_raw_sha256": sha256_bytes(bridge_contract_raw),
        "cross_method_scientific_input_raw_binding_replay_passed": True,
        "diagnostic_native_sumo_raw_replay_passed": True,
        "diagnostic_v03_compute_raw_replay_passed": True,
        "external_immutable_execution_roster_verified": False,
        "failed_run_omission_prevention_established": False,
        "formal_admission": False,
        "four_run_block_count": len(four_run_blocks),
        "four_run_blocks": four_run_blocks,
        "method_by_compute_environment_interaction_evaluated": False,
        "method_pair_analysis_id": method_pair_analysis_id,
        "native_adapter_contract_raw_sha256": (EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256),
        "native_metric_selection_eligible": False,
        "raw_replay_complete": True,
        "reason_codes": sorted(reason_codes),
        "schema_version": SCHEMA_VERSION,
        "shared_canonical_budget_raw_sha256": sha256_bytes(shared_budget_raw),
        "shared_fixed_simulation_step_signature": {
            "fixed_work_count": shared_fixed_work_count,
            "work_count_unit": shared_fixed_work_unit,
        },
        "scientific_inference_supported": False,
        "scientific_result_to_native_metric_semantic_crosswalk_implemented": False,
        "strongest_baseline_v03_analysis_id": plans["STRONGEST_BASELINE"]["analysis_id"],
        "trusted_launcher_issuance_verified": False,
        "trusted_preexecution_authority_chronology_established": False,
        "upstream_v03_compute_raw_replay_performed_by_bridge": True,
        "v03_raw_bundle_sha256": {
            role: sha256_value(
                {
                    "analysis_plan_raw_sha256": sha256_bytes(bundles[role].analysis_plan_raw),
                    "environment_contract_raw_sha256": sha256_bytes(
                        bundles[role].environment_contract_raw
                    ),
                    "evidence_set_sha256": method_pair_v041.evidence_set_sha256(
                        bundles[role].evidence_by_execution
                    ),
                    "execution_order_receipt_raw_sha256": sha256_bytes(
                        bundles[role].execution_order_receipt_raw
                    ),
                    "sensitivity_contract_raw_sha256": sha256_bytes(
                        bundles[role].sensitivity_contract_raw
                    ),
                }
            )
            for role in METHOD_ROLES
        },
        "work_count_raw_binding_replay_passed": True,
        "work_count_semantic_replay_implemented": False,
    }


def derive_sumo_method_pair_bridge_report_raw(
    *,
    method_pair_analysis_id: str,
    evidence: SumoMethodPairRawReplayEvidence,
) -> bytes:
    """Return the canonical JSON form of :func:`verify_sumo_method_pair_bridge`."""

    return canonical_json_bytes(
        verify_sumo_method_pair_bridge(
            method_pair_analysis_id=method_pair_analysis_id,
            evidence=evidence,
        )
    )


__all__ = [
    "ENVIRONMENT_ROLES",
    "EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256",
    "FACTOR_AXES",
    "METHOD_ROLES",
    "PRIMARY_METRIC_ID",
    "SCHEMA_VERSION",
    "SumoMethodPairRawReplayEvidence",
    "V03RawBundle",
    "derive_sumo_method_pair_bridge_report_raw",
    "verify_sumo_method_pair_bridge",
]
