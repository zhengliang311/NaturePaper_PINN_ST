"""Bind native SUMO receipts to a diagnostic method-by-environment roster.

The bridge performs no traffic simulation and imports no TraCI API. It derives
each native receipt again from the complete raw evidence, preserves exact
integer traffic metrics, and audits four-run candidate/baseline by
reference/target blocks. It never treats machines or algorithmic seeds as new
scientific sampling units and cannot grant execution, formal, or scientific
authority.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from .native_result_adapter import (
    SumoNativeResultAdapterError,
    SumoNativeResultEvidence,
    derive_native_result_receipt,
)

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONTRACT = ROOT / "configs/environments/sumo_method_pair_bridge_contract_v0.1.json"
DEFAULT_NATIVE_ADAPTER_CONTRACT = (
    ROOT / "configs/physics/sumo_native_result_adapter_contract_v0.1.json"
)
EXPECTED_CONTRACT_SHA256 = "69581bd07e48dbf5912252b33069ee636eee8ce6246305c1cf1c187eea2a762e"
EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256 = (
    "a5a6f231122d616507d92169f22ec3453270894d3c2de73ee8a595a10c9dbb49"
)
EXPECTED_METHOD_PAIR_V04_CONTRACT_SHA256 = (
    "6dc3db90a993b7fff16477d8d6f94783259dd4736f75f5a430f78dff181024c3"
)
EXECUTION_BINDING_SCHEMA_VERSION = "SUMO-METHOD-PAIR-EXECUTION-BINDING-v0.1"
COMPUTE_ENVIRONMENT_SCHEMA_VERSION = "SUMO-METHOD-PAIR-COMPUTE-ENVIRONMENT-v0.1"
EXECUTION_RECEIPT_SCHEMA_VERSION = "SUMO-METHOD-PAIR-EXECUTION-BRIDGE-RECEIPT-v0.1"
ROSTER_SCHEMA_VERSION = "SUMO-METHOD-PAIR-BRIDGE-ROSTER-v0.1"
BUNDLE_RECEIPT_SCHEMA_VERSION = "SUMO-METHOD-PAIR-BRIDGE-BUNDLE-RECEIPT-v0.1"
NATIVE_RECEIPT_SCHEMA_VERSION = "SUMO-NATIVE-RESULT-DERIVATION-RECEIPT-v0.1"
PRIMARY_METRIC_ID = "planned_demand_finite_horizon_system_time_lower_bound_sum_ms"
METHOD_ROLES = ("CANDIDATE", "STRONGEST_BASELINE")
ENVIRONMENT_ROLES = ("REFERENCE", "TARGET")
FACTOR_AXES = (
    "physical_hardware",
    "firmware_driver",
    "os_kernel",
    "interpreter_runtime",
    "sumo_traci_runtime",
    "scientific_libraries",
    "numerical_policy",
)
ENVIRONMENT_CONTRAST_TYPES = (
    "CROSS_HOST_COMMON_RUNTIME",
    "CROSS_HOST_HARDWARE_STACK_BUNDLE",
    "MULTI_AXIS_ROBUSTNESS",
    "SAME_HOST_REPEAT",
    "SAME_HOST_SUMO_VERSION",
)
NATIVE_ARTIFACT_FIELDS = {
    "event_ledger": "event_ledger_raw",
    "execution_trace": "execution_trace_raw",
    "fcd_xml": "fcd_xml_raw",
    "quality_ledger": "quality_ledger_raw",
    "route_ledger": "route_ledger_raw",
    "signal_ledger": "signal_ledger_raw",
    "statistic_xml": "statistic_xml_raw",
    "summary_xml": "summary_xml_raw",
    "tripinfo_xml": "tripinfo_xml_raw",
    "vehicle_ledger": "vehicle_ledger_raw",
}
_MAX_CONTRACT_BYTES = 2_000_000
_MAX_RECORD_BYTES = 16_000_000
_MAX_NATIVE_AUTHORITY_OR_MANIFEST_BYTES = 16_000_000
_MAX_NATIVE_ARTIFACT_BYTES = 268_435_456
_MAX_NATIVE_TOTAL_ARTIFACT_BYTES = 536_870_912
_MAX_BUNDLE_ALL_RAW_EVIDENCE_BYTES = 1_073_741_824
_MAX_EXECUTION_RECORDS = 4096
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}\Z")
_SUMO_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")


class SumoMethodPairBridgeError(ValueError):
    """Raised when method-pair traffic evidence fails closed."""


@dataclass(frozen=True, slots=True)
class SumoMethodPairExecutionEvidence:
    """Exact raw evidence for one method-role/execution-id composite key."""

    binding_record_raw: bytes
    compute_environment_record_raw: bytes
    v03_workload_receipt_raw: bytes
    v03_work_count_receipt_raw: bytes
    native_evidence: SumoNativeResultEvidence


def _sha256(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("hash input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _canonical_json(value: object) -> bytes:
    try:
        return (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("ascii")
    except (RecursionError, TypeError, ValueError) as exc:
        raise SumoMethodPairBridgeError("value is not canonical-JSON serializable") from exc


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SumoMethodPairBridgeError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_json_floats(value: object, *, name: str) -> None:
    if type(value) is float:
        if not math.isfinite(value):
            raise SumoMethodPairBridgeError(f"{name} contains a non-finite number")
        raise SumoMethodPairBridgeError(f"{name} contains a JSON float")
    if type(value) is dict:
        for key, child in value.items():
            _reject_json_floats(child, name=f"{name}.{key}")
    elif type(value) is list:
        for index, child in enumerate(value):
            _reject_json_floats(child, name=f"{name}[{index}]")


def _json_object(
    raw: bytes,
    *,
    name: str,
    maximum_bytes: int,
    canonical: bool,
) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum_bytes:
        raise SumoMethodPairBridgeError(f"{name} must be non-empty bounded exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise SumoMethodPairBridgeError(f"{name} has a BOM or CR byte")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=lambda token: (_ for _ in ()).throw(
                ValueError(f"non-finite JSON token {token}")
            ),
        )
    except (RecursionError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise SumoMethodPairBridgeError(f"{name} is not strict UTF-8 JSON") from exc
    if type(value) is not dict:
        raise SumoMethodPairBridgeError(f"{name} must be a JSON object")
    try:
        _reject_json_floats(value, name=name)
        if canonical and _canonical_json(value) != raw:
            raise SumoMethodPairBridgeError(f"{name} must use canonical JSON bytes")
    except RecursionError as exc:
        raise SumoMethodPairBridgeError(f"{name} exceeds the JSON nesting limit") from exc
    return value


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise SumoMethodPairBridgeError(f"{name} has missing or additional fields")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise SumoMethodPairBridgeError(f"{name} is not a canonical identifier")
    return value


def _sha256_value(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise SumoMethodPairBridgeError(f"{name} is not a lowercase SHA-256")
    return value


def _source_commit(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or len(value) not in {40, 64}
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise SumoMethodPairBridgeError(f"{name} is not a lowercase Git object id")
    return value


def _nonnegative_int(value: object, *, name: str) -> int:
    if type(value) is not int or value < 0:
        raise SumoMethodPairBridgeError(f"{name} must be a nonnegative integer")
    return value


def _positive_int(value: object, *, name: str) -> int:
    if type(value) is not int or value < 1:
        raise SumoMethodPairBridgeError(f"{name} must be a positive integer")
    return value


def _exact_bytes(raw: bytes, *, name: str, maximum_bytes: int) -> bytes:
    if type(raw) is not bytes or not raw or len(raw) > maximum_bytes:
        raise SumoMethodPairBridgeError(f"{name} must be non-empty bounded exact bytes")
    return raw


def _identifier_list(value: object, *, name: str) -> list[str]:
    if type(value) is not list:
        raise SumoMethodPairBridgeError(f"{name} must be a list")
    result = [_identifier(item, name=f"{name} item") for item in value]
    if result != sorted(set(result)):
        raise SumoMethodPairBridgeError(f"{name} must be sorted and unique")
    return result


def _factor_axis_list(value: object, *, name: str) -> list[str]:
    if type(value) is not list or any(item not in FACTOR_AXES for item in value):
        raise SumoMethodPairBridgeError(f"{name} contains an unknown factor axis")
    expected = [axis for axis in FACTOR_AXES if axis in value]
    if value != expected:
        raise SumoMethodPairBridgeError(f"{name} must be unique in contract axis order")
    return list(value)


def _read_default(path: Path, *, name: str) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:  # pragma: no cover - packaging failure
        raise SumoMethodPairBridgeError(f"cannot read the default {name}") from exc


def _contract(raw: bytes | None) -> dict[str, Any]:
    if raw is None:
        raw = _read_default(DEFAULT_CONTRACT, name="bridge contract")
    _exact_bytes(raw, name="bridge contract", maximum_bytes=_MAX_CONTRACT_BYTES)
    if _sha256(raw) != EXPECTED_CONTRACT_SHA256:
        raise SumoMethodPairBridgeError("bridge contract raw bytes differ")
    contract = _json_object(
        raw,
        name="bridge contract",
        maximum_bytes=_MAX_CONTRACT_BYTES,
        canonical=False,
    )
    if (
        contract.get("schema_version") != "SUMO-METHOD-PAIR-BRIDGE-CONTRACT-v0.1"
        or contract.get("status") != "IMPLEMENTED_DIAGNOSTIC_NOT_INTEGRATED"
        or contract.get("admission_policy")
        != {
            "authorizes_sumo_execution": False,
            "bridge_selection_can_pass": False,
            "diagnostic_bridge_replay_can_pass": True,
            "formal_admission_can_pass": False,
            "scientific_inference_can_pass": False,
            "selection_eligibility_may_be_retained_but_cannot_grant_formal_status": True,
        }
        or tuple(contract.get("compute_environment_policy", {}).get("factor_axes", ()))
        != FACTOR_AXES
        or tuple(contract.get("pairing_policy", {}).get("allowed_environment_contrast_types", ()))
        != ENVIRONMENT_CONTRAST_TYPES
        or contract.get("execution_binding_policy", {}).get(
            "maximum_aggregate_native_artifact_bytes"
        )
        != _MAX_NATIVE_TOTAL_ARTIFACT_BYTES
        or contract.get("execution_binding_policy", {}).get("maximum_bundle_all_raw_evidence_bytes")
        != _MAX_BUNDLE_ALL_RAW_EVIDENCE_BYTES
    ):
        raise SumoMethodPairBridgeError("bridge contract semantics differ")
    return contract


def _native_contract(raw: bytes | None) -> bytes:
    if raw is None:
        raw = _read_default(DEFAULT_NATIVE_ADAPTER_CONTRACT, name="native adapter contract")
    _exact_bytes(raw, name="native adapter contract", maximum_bytes=_MAX_CONTRACT_BYTES)
    if _sha256(raw) != EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256:
        raise SumoMethodPairBridgeError("native adapter contract raw bytes differ")
    return raw


def _binding_record(raw: bytes) -> dict[str, Any]:
    record = _json_object(
        raw,
        name="execution binding record",
        maximum_bytes=_MAX_RECORD_BYTES,
        canonical=True,
    )
    _exact_keys(
        record,
        {
            "analysis_id",
            "authorizes_sumo_execution",
            "bridge_contract_raw_sha256",
            "budget_specification_raw_sha256",
            "city_id",
            "compute_environment_record_raw_sha256",
            "contrast_id",
            "environment_contrast_type",
            "environment_id",
            "environment_role",
            "execution_id",
            "expected_output_namespace_id",
            "expected_output_namespace_sha256",
            "expected_run_authority_raw_sha256",
            "expected_scientific_input_manifest_sha256",
            "expected_simulation_step_count",
            "expected_sumo_binary_sha256",
            "expected_sumo_cli_argv_sha256",
            "expected_sumo_semantic_version",
            "external_preexecution_authority_chronology_established",
            "extreme_event_scenario_raw_sha256",
            "family_id",
            "formal_admission",
            "method_configuration_raw_sha256",
            "method_id",
            "method_pair_v04_contract_raw_sha256",
            "method_role",
            "native_adapter_contract_raw_sha256",
            "parent_cluster_id",
            "preregistered_changed_factor_axes",
            "primary_metric_direction",
            "primary_metric_id",
            "road_traffic_network_raw_sha256",
            "run_id",
            "schema_version",
            "scientific_cell_id",
            "scientific_design_record_raw_sha256",
            "scientific_inference_supported",
            "scientific_unit_id",
            "scientific_unit_raw_identity_sha256",
            "seed_id",
            "simulation_protocol_raw_sha256",
            "source_commit",
            "start_time_ms",
            "step_length_ms",
            "terminal_time_ms",
            "traffic_demand_raw_sha256",
            "v03_environment_contract_raw_sha256",
            "v03_work_count_receipt_raw_sha256",
            "v03_work_count_trace_raw_sha256",
            "v03_workload_receipt_raw_sha256",
            "work_count_unit",
        },
        name="execution binding record",
    )
    if record["schema_version"] != EXECUTION_BINDING_SCHEMA_VERSION:
        raise SumoMethodPairBridgeError("execution binding schema differs")
    if record["method_role"] not in METHOD_ROLES:
        raise SumoMethodPairBridgeError("execution binding method role differs")
    if record["environment_role"] not in ENVIRONMENT_ROLES:
        raise SumoMethodPairBridgeError("execution binding environment role differs")
    if record["environment_contrast_type"] not in ENVIRONMENT_CONTRAST_TYPES:
        raise SumoMethodPairBridgeError("execution binding environment contrast differs")
    for field in (
        "analysis_id",
        "city_id",
        "contrast_id",
        "environment_id",
        "execution_id",
        "expected_output_namespace_id",
        "family_id",
        "method_id",
        "parent_cluster_id",
        "run_id",
        "scientific_cell_id",
        "scientific_unit_id",
        "seed_id",
    ):
        _identifier(record[field], name=f"execution binding {field}")
    _source_commit(record["source_commit"], name="execution binding source commit")
    for field in (
        "bridge_contract_raw_sha256",
        "budget_specification_raw_sha256",
        "compute_environment_record_raw_sha256",
        "expected_output_namespace_sha256",
        "expected_run_authority_raw_sha256",
        "expected_scientific_input_manifest_sha256",
        "expected_sumo_binary_sha256",
        "expected_sumo_cli_argv_sha256",
        "extreme_event_scenario_raw_sha256",
        "method_configuration_raw_sha256",
        "method_pair_v04_contract_raw_sha256",
        "native_adapter_contract_raw_sha256",
        "road_traffic_network_raw_sha256",
        "scientific_design_record_raw_sha256",
        "scientific_unit_raw_identity_sha256",
        "simulation_protocol_raw_sha256",
        "traffic_demand_raw_sha256",
        "v03_environment_contract_raw_sha256",
        "v03_work_count_receipt_raw_sha256",
        "v03_work_count_trace_raw_sha256",
        "v03_workload_receipt_raw_sha256",
    ):
        _sha256_value(record[field], name=f"execution binding {field}")
    if record["bridge_contract_raw_sha256"] != EXPECTED_CONTRACT_SHA256:
        raise SumoMethodPairBridgeError("execution binding uses another bridge contract")
    if record["native_adapter_contract_raw_sha256"] != EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256:
        raise SumoMethodPairBridgeError("execution binding uses another native adapter contract")
    if record["method_pair_v04_contract_raw_sha256"] != EXPECTED_METHOD_PAIR_V04_CONTRACT_SHA256:
        raise SumoMethodPairBridgeError("execution binding uses another method-pair contract")
    if (
        type(record["expected_sumo_semantic_version"]) is not str
        or _SUMO_VERSION.fullmatch(record["expected_sumo_semantic_version"]) is None
    ):
        raise SumoMethodPairBridgeError("execution binding SUMO version differs")
    start = _nonnegative_int(record["start_time_ms"], name="binding start time")
    step = _positive_int(record["step_length_ms"], name="binding step length")
    terminal = _positive_int(record["terminal_time_ms"], name="binding terminal time")
    expected_steps = _positive_int(
        record["expected_simulation_step_count"],
        name="expected simulation-step count",
    )
    if (
        terminal <= start
        or (terminal - start) % step
        or (terminal - start) // step != expected_steps
    ):
        raise SumoMethodPairBridgeError("execution binding has an inconsistent finite time grid")
    if record["work_count_unit"] != "simulation_steps":
        raise SumoMethodPairBridgeError("execution binding work-count unit differs")
    if (
        record["primary_metric_id"] != PRIMARY_METRIC_ID
        or record["primary_metric_direction"] != "LOWER_IS_BETTER"
    ):
        raise SumoMethodPairBridgeError("execution binding primary traffic metric differs")
    changed_axes = _factor_axis_list(
        record["preregistered_changed_factor_axes"],
        name="preregistered changed factor axes",
    )
    contrast = record["environment_contrast_type"]
    if contrast in {"SAME_HOST_REPEAT", "CROSS_HOST_COMMON_RUNTIME"} and changed_axes:
        raise SumoMethodPairBridgeError("no-change contrast preregisters changed factor axes")
    if contrast == "SAME_HOST_SUMO_VERSION" and changed_axes != ["sumo_traci_runtime"]:
        raise SumoMethodPairBridgeError("SUMO-version contrast must change only SUMO/TraCI")
    if contrast == "CROSS_HOST_HARDWARE_STACK_BUNDLE" and changed_axes not in (
        ["physical_hardware"],
        ["physical_hardware", "firmware_driver"],
    ):
        raise SumoMethodPairBridgeError("hardware-stack contrast has invalid changed axes")
    if contrast == "MULTI_AXIS_ROBUSTNESS" and len(changed_axes) < 2:
        raise SumoMethodPairBridgeError("multi-axis contrast needs at least two changed axes")
    for field in (
        "authorizes_sumo_execution",
        "external_preexecution_authority_chronology_established",
        "formal_admission",
        "scientific_inference_supported",
    ):
        if record[field] is not False:
            raise SumoMethodPairBridgeError(f"execution binding cannot enable {field}")
    return record


def _compute_environment_record(raw: bytes) -> dict[str, Any]:
    record = _json_object(
        raw,
        name="compute-environment projection record",
        maximum_bytes=_MAX_RECORD_BYTES,
        canonical=True,
    )
    _exact_keys(
        record,
        {
            "allocation_identity_sha256",
            "analysis_id",
            "cpuset_identity_sha256",
            "environment_id",
            "environment_role",
            "execution_id",
            "factor_axis_identity_sha256",
            "gpu_visible_set_identity_sha256",
            "launcher_placement_raw_sha256",
            "physical_instance_identity_sha256",
            "post_raw_sha256",
            "pre_raw_sha256",
            "process_identity_sha256",
            "process_nonce_sha256",
            "run_id",
            "runtime_equivalence_identity_sha256",
            "schema_version",
            "scientific_cell_id",
            "selected_device_identity_sha256",
            "upstream_compute_environment_formal_admission",
            "upstream_compute_reason_codes",
            "upstream_environment_report_raw_sha256",
            "upstream_v03_compute_raw_replay_performed_by_bridge",
            "v03_environment_contract_raw_sha256",
            "workload_exposed_firmware_class_identity_sha256",
            "workload_exposed_resource_class_identity_sha256",
            "workload_kind",
        },
        name="compute-environment projection record",
    )
    if record["schema_version"] != COMPUTE_ENVIRONMENT_SCHEMA_VERSION:
        raise SumoMethodPairBridgeError("compute-environment projection schema differs")
    if record["environment_role"] not in ENVIRONMENT_ROLES:
        raise SumoMethodPairBridgeError("compute-environment role differs")
    if record["workload_kind"] != "SUMO_TRAFFIC_SIMULATION":
        raise SumoMethodPairBridgeError("compute-environment workload kind differs")
    for field in (
        "analysis_id",
        "environment_id",
        "execution_id",
        "run_id",
        "scientific_cell_id",
    ):
        _identifier(record[field], name=f"compute-environment {field}")
    for field in (
        "allocation_identity_sha256",
        "cpuset_identity_sha256",
        "gpu_visible_set_identity_sha256",
        "launcher_placement_raw_sha256",
        "physical_instance_identity_sha256",
        "post_raw_sha256",
        "pre_raw_sha256",
        "process_identity_sha256",
        "process_nonce_sha256",
        "runtime_equivalence_identity_sha256",
        "selected_device_identity_sha256",
        "upstream_environment_report_raw_sha256",
        "v03_environment_contract_raw_sha256",
        "workload_exposed_firmware_class_identity_sha256",
        "workload_exposed_resource_class_identity_sha256",
    ):
        _sha256_value(record[field], name=f"compute-environment {field}")
    axes = _exact_keys(
        record["factor_axis_identity_sha256"],
        set(FACTOR_AXES),
        name="compute-environment factor axes",
    )
    for axis in FACTOR_AXES:
        _sha256_value(axes[axis], name=f"compute-environment {axis} axis")
    if record["runtime_equivalence_identity_sha256"] != _sha256(_canonical_json(axes)):
        raise SumoMethodPairBridgeError("runtime-equivalence composite differs from seven axes")
    _identifier_list(
        record["upstream_compute_reason_codes"],
        name="upstream compute reason codes",
    )
    if record["upstream_compute_environment_formal_admission"] is not False:
        raise SumoMethodPairBridgeError("upstream compute formal status must remain false")
    if record["upstream_v03_compute_raw_replay_performed_by_bridge"] is not False:
        raise SumoMethodPairBridgeError("bridge cannot claim upstream v0.3 raw replay")
    return record


def _work_count_receipt(raw: bytes) -> dict[str, Any]:
    receipt = _json_object(
        raw,
        name="v0.3 work-count receipt",
        maximum_bytes=_MAX_RECORD_BYTES,
        canonical=True,
    )
    _exact_keys(
        receipt,
        {
            "allocation_identity_sha256",
            "analysis_id",
            "declared_work_count",
            "execution_id",
            "gpu_visible_set_identity_sha256",
            "process_identity_sha256",
            "raw_trace_sha256",
            "run_id",
            "schema_version",
            "work_count_unit",
            "workload_kind",
            "workload_receipt_sha256",
        },
        name="v0.3 work-count receipt",
    )
    if receipt["schema_version"] != "WORK_COUNT_RECEIPT-v0.3":
        raise SumoMethodPairBridgeError("v0.3 work-count receipt schema differs")
    for field in ("analysis_id", "execution_id", "run_id"):
        _identifier(receipt[field], name=f"v0.3 work-count {field}")
    for field in (
        "allocation_identity_sha256",
        "gpu_visible_set_identity_sha256",
        "process_identity_sha256",
        "raw_trace_sha256",
        "workload_receipt_sha256",
    ):
        _sha256_value(receipt[field], name=f"v0.3 work-count {field}")
    _positive_int(receipt["declared_work_count"], name="v0.3 declared work count")
    if (
        receipt["workload_kind"] != "SUMO_TRAFFIC_SIMULATION"
        or receipt["work_count_unit"] != "simulation_steps"
    ):
        raise SumoMethodPairBridgeError("v0.3 work-count workload kind or unit differs")
    return receipt


def _validate_native_evidence_bytes(evidence: SumoNativeResultEvidence) -> None:
    if type(evidence) is not SumoNativeResultEvidence:
        raise TypeError("native_evidence must be an exact SumoNativeResultEvidence record")
    total_artifact_bytes = 0
    for definition in fields(SumoNativeResultEvidence):
        raw = getattr(evidence, definition.name)
        maximum = (
            _MAX_NATIVE_AUTHORITY_OR_MANIFEST_BYTES
            if definition.name in {"run_authority_raw", "source_output_manifest_raw"}
            else _MAX_NATIVE_ARTIFACT_BYTES
        )
        _exact_bytes(raw, name=f"native evidence {definition.name}", maximum_bytes=maximum)
        if definition.name not in {"run_authority_raw", "source_output_manifest_raw"}:
            total_artifact_bytes += len(raw)
    if total_artifact_bytes > _MAX_NATIVE_TOTAL_ARTIFACT_BYTES:
        raise SumoMethodPairBridgeError("native evidence exceeds the aggregate artifact limit")


def _execution_evidence_raw_byte_count(evidence: SumoMethodPairExecutionEvidence) -> int:
    total = 0
    for field_name in (
        "binding_record_raw",
        "compute_environment_record_raw",
        "v03_workload_receipt_raw",
        "v03_work_count_receipt_raw",
    ):
        raw = getattr(evidence, field_name)
        if type(raw) is not bytes:
            raise TypeError(f"{field_name} must be exact bytes")
        total += len(raw)
    if type(evidence.native_evidence) is not SumoNativeResultEvidence:
        raise TypeError("native_evidence must be an exact SumoNativeResultEvidence record")
    for definition in fields(SumoNativeResultEvidence):
        raw = getattr(evidence.native_evidence, definition.name)
        if type(raw) is not bytes:
            raise TypeError(f"native evidence {definition.name} must be exact bytes")
        total += len(raw)
    return total


def _metric_records(
    native_receipt: dict[str, Any],
    *,
    contract: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    raw_records = native_receipt.get("metric_records")
    if type(raw_records) is not list or not raw_records:
        raise SumoMethodPairBridgeError("native receipt lacks metric records")
    records: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_records):
        row = _exact_keys(
            raw,
            {"denominator", "metric_id", "numerator", "unit"},
            name=f"native metric record {index}",
        )
        _identifier(row["metric_id"], name=f"native metric id {index}")
        if type(row["numerator"]) is not int or type(row["denominator"]) is not int:
            raise SumoMethodPairBridgeError("native metric rational must use exact integers")
        if row["denominator"] < 1 or row["numerator"] < 0:
            raise SumoMethodPairBridgeError("native metric rational is outside its domain")
        _identifier(row["unit"], name=f"native metric unit {index}")
        records.append(dict(row))
    ids = [row["metric_id"] for row in records]
    if ids != sorted(set(ids)):
        raise SumoMethodPairBridgeError("native metric records must be sorted and unique")
    primary = [row for row in records if row["metric_id"] == PRIMARY_METRIC_ID]
    if len(primary) != 1:
        raise SumoMethodPairBridgeError("native receipt lacks exactly one primary traffic metric")
    crosswalk = contract["metric_crosswalk"]
    if (
        crosswalk["native_metric_id"] != PRIMARY_METRIC_ID
        or primary[0]["denominator"] != crosswalk["denominator"]
        or primary[0]["unit"] != crosswalk["unit"]
        or crosswalk["transformation"] != "IDENTITY_EXACT_INTEGER_RATIONAL"
    ):
        raise SumoMethodPairBridgeError("primary traffic metric rational or unit differs")
    return records, primary[0]


def _derive_execution_receipt(
    evidence: SumoMethodPairExecutionEvidence,
    *,
    contract: dict[str, Any],
    native_contract_raw: bytes,
) -> bytes:
    if type(evidence) is not SumoMethodPairExecutionEvidence:
        raise TypeError("execution evidence must use the exact bridge evidence type")
    binding_raw = _exact_bytes(
        evidence.binding_record_raw,
        name="execution binding record",
        maximum_bytes=_MAX_RECORD_BYTES,
    )
    compute_raw = _exact_bytes(
        evidence.compute_environment_record_raw,
        name="compute-environment projection record",
        maximum_bytes=_MAX_RECORD_BYTES,
    )
    workload_raw = _exact_bytes(
        evidence.v03_workload_receipt_raw,
        name="v0.3 workload receipt",
        maximum_bytes=_MAX_RECORD_BYTES,
    )
    work_count_raw = _exact_bytes(
        evidence.v03_work_count_receipt_raw,
        name="v0.3 work-count receipt",
        maximum_bytes=_MAX_RECORD_BYTES,
    )
    binding = _binding_record(binding_raw)
    compute = _compute_environment_record(compute_raw)
    work_count = _work_count_receipt(work_count_raw)
    _validate_native_evidence_bytes(evidence.native_evidence)

    expected_hashes = {
        "compute_environment_record_raw_sha256": _sha256(compute_raw),
        "v03_workload_receipt_raw_sha256": _sha256(workload_raw),
        "v03_work_count_receipt_raw_sha256": _sha256(work_count_raw),
    }
    if any(binding[field] != digest for field, digest in expected_hashes.items()):
        raise SumoMethodPairBridgeError("execution binding raw artifact hash differs")
    for field in (
        "analysis_id",
        "environment_id",
        "environment_role",
        "execution_id",
        "run_id",
        "scientific_cell_id",
        "v03_environment_contract_raw_sha256",
    ):
        if compute[field] != binding[field]:
            raise SumoMethodPairBridgeError(f"compute-environment {field} differs from binding")
    for field in ("analysis_id", "execution_id", "run_id"):
        if work_count[field] != binding[field]:
            raise SumoMethodPairBridgeError(f"v0.3 work-count {field} differs from binding")
    for field in (
        "allocation_identity_sha256",
        "gpu_visible_set_identity_sha256",
        "process_identity_sha256",
    ):
        if work_count[field] != compute[field]:
            raise SumoMethodPairBridgeError(
                f"v0.3 work-count {field} differs from compute environment"
            )
    if work_count["raw_trace_sha256"] != binding["v03_work_count_trace_raw_sha256"]:
        raise SumoMethodPairBridgeError("v0.3 work-count trace hash differs from binding")
    if work_count["workload_receipt_sha256"] != _sha256(workload_raw):
        raise SumoMethodPairBridgeError("v0.3 work-count receipt binds another workload receipt")

    authority = _json_object(
        evidence.native_evidence.run_authority_raw,
        name="native run authority",
        maximum_bytes=_MAX_NATIVE_AUTHORITY_OR_MANIFEST_BYTES,
        canonical=True,
    )
    manifest = _json_object(
        evidence.native_evidence.source_output_manifest_raw,
        name="native source output manifest",
        maximum_bytes=_MAX_NATIVE_AUTHORITY_OR_MANIFEST_BYTES,
        canonical=True,
    )
    if (
        _sha256(evidence.native_evidence.run_authority_raw)
        != binding["expected_run_authority_raw_sha256"]
    ):
        raise SumoMethodPairBridgeError("native run authority differs from external binding")
    repeated_identity = {
        "output_namespace_id": "expected_output_namespace_id",
        "output_namespace_sha256": "expected_output_namespace_sha256",
        "run_id": "run_id",
        "scientific_input_manifest_sha256": "expected_scientific_input_manifest_sha256",
        "source_commit": "source_commit",
        "start_time_ms": "start_time_ms",
        "step_length_ms": "step_length_ms",
        "sumo_binary_sha256": "expected_sumo_binary_sha256",
        "sumo_cli_argv_sha256": "expected_sumo_cli_argv_sha256",
        "sumo_semantic_version": "expected_sumo_semantic_version",
        "terminal_time_ms": "terminal_time_ms",
    }
    for source_name, source in (("authority", authority), ("manifest", manifest)):
        for source_field, binding_field in repeated_identity.items():
            if source.get(source_field) != binding[binding_field]:
                raise SumoMethodPairBridgeError(
                    f"native {source_name} {source_field} differs from binding"
                )
    if authority.get("runtime_receipt_sha256") != _sha256(workload_raw):
        raise SumoMethodPairBridgeError(
            "native authority runtime receipt differs from the v0.3 workload receipt"
        )
    expected_steps = binding["expected_simulation_step_count"]
    if manifest.get("expected_successful_simulation_step_count") != expected_steps:
        raise SumoMethodPairBridgeError("native manifest expected step count differs from binding")

    try:
        native_raw = derive_native_result_receipt(
            evidence=evidence.native_evidence,
            expected_run_authority_sha256=binding["expected_run_authority_raw_sha256"],
            contract_raw=native_contract_raw,
        )
    except SumoNativeResultAdapterError as exc:
        raise SumoMethodPairBridgeError("native SUMO result derivation failed") from exc
    native = _json_object(
        native_raw,
        name="native derivation receipt",
        maximum_bytes=_MAX_RECORD_BYTES,
        canonical=True,
    )
    if (
        native.get("schema_version") != NATIVE_RECEIPT_SCHEMA_VERSION
        or native.get("adapter_contract_raw_sha256") != EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256
        or native.get("run_id") != binding["run_id"]
        or native.get("source_output_manifest_raw_sha256")
        != _sha256(evidence.native_evidence.source_output_manifest_raw)
        or native.get("run_authority", {}).get("raw_sha256")
        != binding["expected_run_authority_raw_sha256"]
    ):
        raise SumoMethodPairBridgeError("native derivation receipt identity differs")
    expected_artifact_hashes = {
        artifact_id: _sha256(getattr(evidence.native_evidence, field_name))
        for artifact_id, field_name in sorted(NATIVE_ARTIFACT_FIELDS.items())
    }
    if native.get("artifact_raw_sha256") != expected_artifact_hashes:
        raise SumoMethodPairBridgeError("native derivation receipt artifact map differs")
    native_steps = _positive_int(
        native.get("successful_simulation_step_count"),
        name="native successful simulation-step count",
    )
    declared_steps = work_count["declared_work_count"]
    if expected_steps != native_steps or expected_steps != declared_steps:
        raise SumoMethodPairBridgeError("planned, native and v0.3 simulation-step counts differ")
    if native.get("native_work_count_replay_passed") is not True:
        raise SumoMethodPairBridgeError("native work-count replay did not pass")

    expected_flags = contract["replay_projection"]["native_atomic_cross_source_flags"]
    flags = native.get("cross_source_replay")
    if (
        type(flags) is not dict
        or sorted(flags) != expected_flags
        or any(flags[name] is not True for name in expected_flags)
    ):
        raise SumoMethodPairBridgeError("native atomic cross-source replay flags differ")
    native_metrics, primary = _metric_records(native, contract=contract)
    feasibility = native.get("joint_feasibility_for_primary_comparison")
    selection_eligible = native.get("selection_eligible")
    violation_codes = native.get("joint_constraint_violation_codes")
    if type(feasibility) is not bool or selection_eligible is not feasibility:
        raise SumoMethodPairBridgeError("native feasibility and selection eligibility differ")
    if type(violation_codes) is not list or any(
        type(value) is not str for value in violation_codes
    ):
        raise SumoMethodPairBridgeError("native joint-constraint evidence is not a string list")
    if (
        violation_codes != sorted(set(violation_codes))
        or any(_IDENTIFIER.fullmatch(value) is None for value in violation_codes)
        or feasibility != (not violation_codes)
    ):
        raise SumoMethodPairBridgeError("native joint-constraint evidence differs")
    eligibility = native.get("metric_eligibility")
    if (
        type(eligibility) is not dict
        or eligibility.get("primary_efficiency_metric_id") != PRIMARY_METRIC_ID
        or eligibility.get("primary_efficiency_metric_comparison_eligible") is not feasibility
        or eligibility.get("selection_eligible") is not feasibility
        or eligibility.get("departed_only_tripinfo_efficiency_sums_comparison_eligible")
        is not False
    ):
        raise SumoMethodPairBridgeError("native metric eligibility differs")
    if (
        native.get("bounded_in_memory_diagnostic_only") is not True
        or native.get("city_scale_result_derivation_supported") is not False
        or native.get("formal_admission") is not False
        or native.get("scientific_inference_supported") is not False
    ):
        raise SumoMethodPairBridgeError("native receipt cannot enable formal scientific status")
    for field in ("native_statistic_safety", "quality_observations"):
        if type(native.get(field)) is not dict:
            raise SumoMethodPairBridgeError(f"native receipt lacks {field}")

    legacy_conjunction = contract["replay_projection"][
        "legacy_v04_summary_trajectory_ledger_crosscheck_conjunction"
    ]
    legacy_summary_crosscheck = all(flags[name] for name in legacy_conjunction)
    derived_primary = {
        "denominator": primary["denominator"],
        "direction": contract["metric_crosswalk"]["direction"],
        "metric_id": contract["metric_crosswalk"]["method_pair_metric_id"],
        "native_metric_id": primary["metric_id"],
        "numerator": primary["numerator"],
        "population": contract["metric_crosswalk"]["population"],
        "transformation": contract["metric_crosswalk"]["transformation"],
        "unit": primary["unit"],
    }
    native_reason_codes = _identifier_list(
        native.get("reason_codes"),
        name="native reason codes",
    )
    reason_codes = set(contract["formal_blockers"])
    reason_codes.update(f"NATIVE__{reason}" for reason in native_reason_codes)
    reason_codes.update(
        f"UPSTREAM_COMPUTE__{reason}" for reason in compute["upstream_compute_reason_codes"]
    )
    if not compute["upstream_compute_environment_formal_admission"]:
        reason_codes.add("UPSTREAM_COMPUTE_ENVIRONMENT_NOT_FORMALLY_ADMITTED")
    receipt = {
        "artifact_raw_sha256": expected_artifact_hashes,
        "authorizes_sumo_execution": False,
        "bridge_contract_raw_sha256": EXPECTED_CONTRACT_SHA256,
        "compute_environment_record": compute,
        "compute_environment_record_raw_sha256": _sha256(compute_raw),
        "diagnostic_bridge_replay_passed": True,
        "environment_id": binding["environment_id"],
        "environment_role": binding["environment_role"],
        "execution_binding_record": binding,
        "execution_binding_record_raw_sha256": _sha256(binding_raw),
        "execution_id": binding["execution_id"],
        "external_immutable_execution_roster_verified": False,
        "external_preexecution_authority_chronology_established": False,
        "failed_run_omission_prevention_established": False,
        "formal_admission": False,
        "joint_constraint_violation_codes": list(violation_codes),
        "joint_feasibility_for_primary_comparison": feasibility,
        "legacy_v04_diagnostic_projection": {
            "derived_metric_records": [derived_primary],
            "expected_simulation_step_count": expected_steps,
            "fcd_time_grid_replay_passed": flags["fcd_time_grid_replay_passed"],
            "metric_derivation_report_raw_sha256": _sha256(native_raw),
            "native_work_count_replay_passed": True,
            "no_argument_simulation_step_count": native_steps,
            "summary_trajectory_ledger_crosscheck_passed": legacy_summary_crosscheck,
            "tripinfo_vehicle_universe_replay_passed": flags[
                "tripinfo_vehicle_universe_replay_passed"
            ],
        },
        "method_by_compute_environment_interaction_evaluated": False,
        "method_id": binding["method_id"],
        "method_pair_v04_contract_raw_sha256": EXPECTED_METHOD_PAIR_V04_CONTRACT_SHA256,
        "method_role": binding["method_role"],
        "native_adapter_contract_raw_sha256": EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256,
        "native_atomic_cross_source_replay": dict(flags),
        "native_derivation_receipt_raw_sha256": _sha256(native_raw),
        "native_metric_records": native_metrics,
        "native_primary_metric_selection_eligible": feasibility,
        "native_selection_eligibility_retained": feasibility,
        "native_source_output_manifest_raw_sha256": _sha256(
            evidence.native_evidence.source_output_manifest_raw
        ),
        "native_statistic_safety": native["native_statistic_safety"],
        "primary_metric_record": derived_primary,
        "quality_observations": native["quality_observations"],
        "reason_codes": sorted(reason_codes),
        "run_id": binding["run_id"],
        "schema_version": EXECUTION_RECEIPT_SCHEMA_VERSION,
        "scientific_cell_id": binding["scientific_cell_id"],
        "scientific_inference_supported": False,
        "selection_eligible": False,
        "source_commit": binding["source_commit"],
        "sumo_execution_identity": {
            "extreme_event_ledger_raw_sha256": authority["extreme_event_ledger_raw_sha256"],
            "output_namespace_id": authority["output_namespace_id"],
            "output_namespace_sha256": authority["output_namespace_sha256"],
            "planned_route_ledger_raw_sha256": authority["planned_route_ledger_raw_sha256"],
            "run_authority_raw_sha256": binding["expected_run_authority_raw_sha256"],
            "runtime_receipt_sha256": authority["runtime_receipt_sha256"],
            "scientific_input_manifest_sha256": authority["scientific_input_manifest_sha256"],
            "sumo_binary_sha256": authority["sumo_binary_sha256"],
            "sumo_cli_argv_sha256": authority["sumo_cli_argv_sha256"],
            "sumo_semantic_version": authority["sumo_semantic_version"],
        },
        "time_grid": {
            "expected_simulation_step_count": expected_steps,
            "start_time_ms": binding["start_time_ms"],
            "step_length_ms": binding["step_length_ms"],
            "terminal_time_ms": binding["terminal_time_ms"],
        },
        "trusted_launcher_issuance_verified": False,
        "upstream_v03_compute_raw_replay_performed_by_bridge": False,
        "v03_declared_simulation_step_count": declared_steps,
        "v03_work_count_receipt_raw_sha256": _sha256(work_count_raw),
        "v03_workload_receipt_raw_sha256": _sha256(workload_raw),
        "v04_native_adapter_integration_status": (
            "DIAGNOSTIC_PROJECTION_NOT_CONSUMED_BY_V04_VERIFIER"
        ),
        "work_count_three_way_match": True,
        "work_count_unit": "simulation_steps",
    }
    return _canonical_json(receipt)


def derive_sumo_method_pair_execution_receipt(
    *,
    evidence: SumoMethodPairExecutionEvidence,
    contract_raw: bytes | None = None,
    native_adapter_contract_raw: bytes | None = None,
) -> bytes:
    """Return one deterministic, non-authorizing execution bridge receipt."""

    contract = _contract(contract_raw)
    native_raw = _native_contract(native_adapter_contract_raw)
    return _derive_execution_receipt(evidence, contract=contract, native_contract_raw=native_raw)


def _roster_record(raw: bytes) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    roster = _json_object(
        raw,
        name="method-pair bridge roster",
        maximum_bytes=_MAX_RECORD_BYTES,
        canonical=True,
    )
    _exact_keys(
        roster,
        {
            "authorizes_sumo_execution",
            "bridge_contract_raw_sha256",
            "formal_admission",
            "records",
            "schema_version",
            "scientific_inference_supported",
        },
        name="method-pair bridge roster",
    )
    if roster["schema_version"] != ROSTER_SCHEMA_VERSION:
        raise SumoMethodPairBridgeError("method-pair bridge roster schema differs")
    if roster["bridge_contract_raw_sha256"] != EXPECTED_CONTRACT_SHA256:
        raise SumoMethodPairBridgeError("method-pair bridge roster binds another contract")
    for field in (
        "authorizes_sumo_execution",
        "formal_admission",
        "scientific_inference_supported",
    ):
        if roster[field] is not False:
            raise SumoMethodPairBridgeError(f"method-pair bridge roster cannot enable {field}")
    raw_records = roster["records"]
    if type(raw_records) is not list or not raw_records:
        raise SumoMethodPairBridgeError("method-pair bridge roster records must be non-empty")
    if len(raw_records) > _MAX_EXECUTION_RECORDS:
        raise SumoMethodPairBridgeError("method-pair bridge roster exceeds the execution limit")
    records: list[dict[str, Any]] = []
    for index, raw_record in enumerate(raw_records):
        record = _exact_keys(
            raw_record,
            {
                "city_id",
                "contrast_id",
                "environment_contrast_type",
                "environment_role",
                "execution_binding_record_raw_sha256",
                "execution_id",
                "family_id",
                "method_role",
                "parent_cluster_id",
                "scientific_cell_id",
                "scientific_unit_id",
                "seed_id",
            },
            name=f"roster record {index}",
        )
        if record["method_role"] not in METHOD_ROLES:
            raise SumoMethodPairBridgeError("roster method role differs")
        if record["environment_role"] not in ENVIRONMENT_ROLES:
            raise SumoMethodPairBridgeError("roster environment role differs")
        if record["environment_contrast_type"] not in ENVIRONMENT_CONTRAST_TYPES:
            raise SumoMethodPairBridgeError("roster environment contrast differs")
        for field in (
            "city_id",
            "contrast_id",
            "execution_id",
            "family_id",
            "parent_cluster_id",
            "scientific_cell_id",
            "scientific_unit_id",
            "seed_id",
        ):
            _identifier(record[field], name=f"roster {field}")
        _sha256_value(
            record["execution_binding_record_raw_sha256"],
            name="roster execution binding hash",
        )
        records.append(dict(record))
    method_order = {role: index for index, role in enumerate(METHOD_ROLES)}
    environment_order = {role: index for index, role in enumerate(ENVIRONMENT_ROLES)}
    expected_order = sorted(
        records,
        key=lambda row: (
            row["family_id"],
            row["contrast_id"],
            row["scientific_cell_id"],
            environment_order[row["environment_role"]],
            method_order[row["method_role"]],
            row["execution_id"],
        ),
    )
    if records != expected_order:
        raise SumoMethodPairBridgeError("method-pair bridge roster order differs")
    composite = [(row["method_role"], row["execution_id"]) for row in records]
    if len(composite) != len(set(composite)):
        raise SumoMethodPairBridgeError("method-role/execution-id composite key is duplicated")
    return roster, records


def _environment_signature(
    receipt: dict[str, Any],
    *,
    contract: dict[str, Any],
) -> dict[str, Any]:
    compute = receipt["compute_environment_record"]
    fields_to_compare = contract["compute_environment_policy"][
        "candidate_and_baseline_comparability_fields"
    ]
    return {field: compute[field] for field in fields_to_compare}


def _validate_environment_contrast(
    reference: dict[str, Any],
    target: dict[str, Any],
) -> dict[str, Any]:
    reference_binding = reference["execution_binding_record"]
    reference_compute = reference["compute_environment_record"]
    target_compute = target["compute_environment_record"]
    if reference_compute["environment_id"] == target_compute["environment_id"]:
        raise SumoMethodPairBridgeError("reference and target logical environment ids must differ")
    actual_changed_axes = [
        axis
        for axis in FACTOR_AXES
        if reference_compute["factor_axis_identity_sha256"][axis]
        != target_compute["factor_axis_identity_sha256"][axis]
    ]
    preregistered = reference_binding["preregistered_changed_factor_axes"]
    if actual_changed_axes != preregistered:
        raise SumoMethodPairBridgeError("observed changed axes differ from preregistration")
    same_physical_instance = (
        reference_compute["physical_instance_identity_sha256"]
        == target_compute["physical_instance_identity_sha256"]
    )
    contrast = reference_binding["environment_contrast_type"]
    placement_fields = (
        "cpuset_identity_sha256",
        "gpu_visible_set_identity_sha256",
        "selected_device_identity_sha256",
    )
    same_placement = all(
        reference_compute[field] == target_compute[field] for field in placement_fields
    )
    if contrast == "SAME_HOST_REPEAT":
        if not same_physical_instance or actual_changed_axes or not same_placement:
            raise SumoMethodPairBridgeError("same-host repeat changed host, runtime, or placement")
    elif contrast == "SAME_HOST_SUMO_VERSION":
        if (
            not same_physical_instance
            or actual_changed_axes != ["sumo_traci_runtime"]
            or not same_placement
        ):
            raise SumoMethodPairBridgeError("same-host SUMO contrast changed another factor")
        reference_sumo = reference["sumo_execution_identity"]
        target_sumo = target["sumo_execution_identity"]
        if reference_sumo["sumo_semantic_version"] == target_sumo["sumo_semantic_version"]:
            raise SumoMethodPairBridgeError(
                "SUMO-version contrast retained the same semantic version"
            )
    elif contrast == "CROSS_HOST_COMMON_RUNTIME":
        if same_physical_instance or actual_changed_axes:
            raise SumoMethodPairBridgeError("cross-host common-runtime contrast is inconsistent")
    elif contrast == "CROSS_HOST_HARDWARE_STACK_BUNDLE":
        if same_physical_instance or actual_changed_axes not in (
            ["physical_hardware"],
            ["physical_hardware", "firmware_driver"],
        ):
            raise SumoMethodPairBridgeError("cross-host hardware-stack contrast is inconsistent")
    elif contrast == "MULTI_AXIS_ROBUSTNESS":
        if len(actual_changed_axes) < 2:
            raise SumoMethodPairBridgeError("multi-axis contrast changed fewer than two axes")
    else:  # pragma: no cover - validated binding
        raise SumoMethodPairBridgeError("unknown environment contrast")
    if "physical_hardware" not in actual_changed_axes and (
        reference_compute["workload_exposed_resource_class_identity_sha256"]
        != target_compute["workload_exposed_resource_class_identity_sha256"]
    ):
        raise SumoMethodPairBridgeError("resource class drift is hidden outside its factor axis")
    if "firmware_driver" not in actual_changed_axes and (
        reference_compute["workload_exposed_firmware_class_identity_sha256"]
        != target_compute["workload_exposed_firmware_class_identity_sha256"]
    ):
        raise SumoMethodPairBridgeError("firmware class drift is hidden outside its factor axis")
    reference_sumo = reference["sumo_execution_identity"]
    target_sumo = target["sumo_execution_identity"]
    if "sumo_traci_runtime" not in actual_changed_axes and (
        reference_sumo["sumo_binary_sha256"] != target_sumo["sumo_binary_sha256"]
        or reference_sumo["sumo_semantic_version"] != target_sumo["sumo_semantic_version"]
    ):
        raise SumoMethodPairBridgeError("SUMO binary/version drift is hidden outside its axis")
    return {
        "actual_changed_factor_axes": actual_changed_axes,
        "environment_contrast_type": contrast,
        "host_instance_relationship": (
            "SAME_PHYSICAL_INSTANCE" if same_physical_instance else "DIFFERENT_PHYSICAL_INSTANCES"
        ),
        "placement_identity_equal": same_placement,
        "preregistered_changed_factor_axes": list(preregistered),
    }


def derive_sumo_method_pair_bridge_bundle(
    *,
    evidence_records: Sequence[SumoMethodPairExecutionEvidence],
    expected_roster_raw: bytes,
    contract_raw: bytes | None = None,
    native_adapter_contract_raw: bytes | None = None,
) -> bytes:
    """Derive complete diagnostic four-run blocks without computing method effects."""

    if type(evidence_records) not in {list, tuple}:
        raise TypeError("evidence_records must be an exact list or tuple")
    if not evidence_records or len(evidence_records) > _MAX_EXECUTION_RECORDS:
        raise SumoMethodPairBridgeError("evidence record count is empty or exceeds the limit")
    evidence_tuple = tuple(evidence_records)
    if any(type(evidence) is not SumoMethodPairExecutionEvidence for evidence in evidence_tuple):
        raise TypeError("evidence_records must contain exact bridge evidence records")
    bundle_raw_byte_count = 0
    for evidence in evidence_tuple:
        bundle_raw_byte_count += _execution_evidence_raw_byte_count(evidence)
        if bundle_raw_byte_count > _MAX_BUNDLE_ALL_RAW_EVIDENCE_BYTES:
            raise SumoMethodPairBridgeError("bundle exceeds the aggregate raw-evidence limit")
    contract = _contract(contract_raw)
    native_raw = _native_contract(native_adapter_contract_raw)
    roster_raw = _exact_bytes(
        expected_roster_raw,
        name="method-pair bridge roster",
        maximum_bytes=_MAX_RECORD_BYTES,
    )
    _, roster_records = _roster_record(roster_raw)

    evidence_by_key: dict[tuple[str, str], SumoMethodPairExecutionEvidence] = {}
    binding_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for evidence in evidence_tuple:
        binding = _binding_record(evidence.binding_record_raw)
        key = (binding["method_role"], binding["execution_id"])
        if key in evidence_by_key:
            raise SumoMethodPairBridgeError("bridge evidence duplicates a composite key")
        evidence_by_key[key] = evidence
        binding_by_key[key] = binding
    roster_keys = {(row["method_role"], row["execution_id"]) for row in roster_records}
    if set(evidence_by_key) != roster_keys:
        raise SumoMethodPairBridgeError("bridge evidence differs from the complete roster")
    global_fields = contract["pairing_policy"]["bundle_global_exact_fields"]
    first_binding = next(iter(binding_by_key.values()))
    bundle_global_identity = {field: first_binding[field] for field in global_fields}
    for binding in binding_by_key.values():
        if any(binding[field] != value for field, value in bundle_global_identity.items()):
            raise SumoMethodPairBridgeError("bundle-global execution identity changed")

    receipt_rows: list[dict[str, Any]] = []
    unique_execution_values: dict[str, list[str]] = {
        "expected_run_authority_raw_sha256": [],
        "output_namespace_sha256": [],
        "process_identity_sha256": [],
        "process_nonce_sha256": [],
        "run_id": [],
        "v03_workload_receipt_raw_sha256": [],
    }
    for roster_row in roster_records:
        key = (roster_row["method_role"], roster_row["execution_id"])
        evidence = evidence_by_key[key]
        binding = binding_by_key[key]
        if (
            _sha256(evidence.binding_record_raw)
            != roster_row["execution_binding_record_raw_sha256"]
        ):
            raise SumoMethodPairBridgeError("roster binds another execution binding record")
        for field in (
            "city_id",
            "contrast_id",
            "environment_contrast_type",
            "environment_role",
            "family_id",
            "method_role",
            "parent_cluster_id",
            "scientific_cell_id",
            "scientific_unit_id",
            "seed_id",
        ):
            if binding[field] != roster_row[field]:
                raise SumoMethodPairBridgeError("roster and execution binding fields differ")
        receipt_raw = _derive_execution_receipt(
            evidence,
            contract=contract,
            native_contract_raw=native_raw,
        )
        receipt = _json_object(
            receipt_raw,
            name="execution bridge receipt",
            maximum_bytes=_MAX_RECORD_BYTES,
            canonical=True,
        )
        compute = receipt["compute_environment_record"]
        unique_execution_values["expected_run_authority_raw_sha256"].append(
            binding["expected_run_authority_raw_sha256"]
        )
        unique_execution_values["output_namespace_sha256"].append(
            receipt["sumo_execution_identity"]["output_namespace_sha256"]
        )
        unique_execution_values["process_identity_sha256"].append(
            compute["process_identity_sha256"]
        )
        unique_execution_values["process_nonce_sha256"].append(compute["process_nonce_sha256"])
        unique_execution_values["run_id"].append(receipt["run_id"])
        unique_execution_values["v03_workload_receipt_raw_sha256"].append(
            binding["v03_workload_receipt_raw_sha256"]
        )
        receipt_rows.append(
            {
                "execution_receipt": receipt,
                "execution_receipt_raw_sha256": _sha256(receipt_raw),
            }
        )
    for field, values in unique_execution_values.items():
        if len(values) != len(set(values)):
            raise SumoMethodPairBridgeError(f"{field} must be globally unique across executions")

    rows_by_cell: dict[str, dict[tuple[str, str], dict[str, Any]]] = {}
    for row in receipt_rows:
        receipt = row["execution_receipt"]
        key = (receipt["environment_role"], receipt["method_role"])
        cell = receipt["scientific_cell_id"]
        if key in rows_by_cell.setdefault(cell, {}):
            raise SumoMethodPairBridgeError("scientific cell duplicates a four-run member")
        rows_by_cell[cell][key] = row
    required_keys = {
        (environment, method) for environment in ENVIRONMENT_ROLES for method in METHOD_ROLES
    }
    four_run_blocks: list[dict[str, Any]] = []
    hierarchy_by_unit: dict[str, tuple[str, str]] = {}
    cell_identity_by_id: dict[str, tuple[str, ...]] = {}
    unit_seed_cells: set[tuple[str, str, str, str]] = set()
    repeat_ids_by_unit: dict[str, set[str]] = {}
    raw_identity_by_unit: dict[str, str] = {}
    unit_by_raw_identity: dict[str, str] = {}
    traffic_input_signature_by_unit: dict[str, dict[str, str]] = {}
    scientific_design_record_hashes: set[str] = set()
    environment_signature_by_family_role: dict[tuple[str, str, str], dict[str, Any]] = {}
    method_signature_by_role: dict[str, dict[str, Any]] = {}
    environment_signature_by_id: dict[str, dict[str, Any]] = {}
    shared_fields = contract["pairing_policy"]["four_run_exact_shared_fields"]
    method_fields = contract["pairing_policy"]["method_identity_equal_across_environments"]

    for cell in sorted(rows_by_cell):
        rows = rows_by_cell[cell]
        if set(rows) != required_keys:
            raise SumoMethodPairBridgeError("scientific cell lacks a complete four-run block")
        receipts = [
            rows[(environment, method)]["execution_receipt"]
            for environment in ENVIRONMENT_ROLES
            for method in METHOD_ROLES
        ]
        bindings = [receipt["execution_binding_record"] for receipt in receipts]
        anchor = bindings[0]
        for field in shared_fields:
            if any(binding[field] != anchor[field] for binding in bindings[1:]):
                raise SumoMethodPairBridgeError(f"four-run shared field differs: {field}")
        cell_identity = (
            anchor["family_id"],
            anchor["contrast_id"],
            anchor["scientific_unit_id"],
            anchor["parent_cluster_id"],
            anchor["city_id"],
            anchor["seed_id"],
        )
        if cell in cell_identity_by_id and cell_identity_by_id[cell] != cell_identity:
            raise SumoMethodPairBridgeError("one scientific cell id changed hierarchy")
        cell_identity_by_id[cell] = cell_identity
        unit_seed_key = (
            anchor["family_id"],
            anchor["contrast_id"],
            anchor["scientific_unit_id"],
            anchor["seed_id"],
        )
        if unit_seed_key in unit_seed_cells:
            raise SumoMethodPairBridgeError("one unit/repeat appears in more than one cell")
        unit_seed_cells.add(unit_seed_key)
        hierarchy = (anchor["parent_cluster_id"], anchor["city_id"])
        unit_id = anchor["scientific_unit_id"]
        if unit_id in hierarchy_by_unit and hierarchy_by_unit[unit_id] != hierarchy:
            raise SumoMethodPairBridgeError("one scientific unit changed parent cluster or city")
        hierarchy_by_unit[unit_id] = hierarchy
        repeat_ids_by_unit.setdefault(unit_id, set()).add(anchor["seed_id"])
        scientific_design_record_hashes.add(anchor["scientific_design_record_raw_sha256"])
        unit_raw_identity = anchor["scientific_unit_raw_identity_sha256"]
        if unit_id in raw_identity_by_unit and raw_identity_by_unit[unit_id] != unit_raw_identity:
            raise SumoMethodPairBridgeError("one scientific unit changed raw identity")
        if (
            unit_raw_identity in unit_by_raw_identity
            and unit_by_raw_identity[unit_raw_identity] != unit_id
        ):
            raise SumoMethodPairBridgeError(
                "two scientific unit ids reuse one raw identity (byte-exact pseudoreplication)"
            )
        raw_identity_by_unit[unit_id] = unit_raw_identity
        unit_by_raw_identity[unit_raw_identity] = unit_id
        traffic_input_signature = {
            "city_id": anchor["city_id"],
            "extreme_event_scenario_raw_sha256": anchor["extreme_event_scenario_raw_sha256"],
            "parent_cluster_id": anchor["parent_cluster_id"],
            "road_traffic_network_raw_sha256": anchor["road_traffic_network_raw_sha256"],
            "scientific_unit_raw_identity_sha256": unit_raw_identity,
            "traffic_demand_raw_sha256": anchor["traffic_demand_raw_sha256"],
        }
        if (
            unit_id in traffic_input_signature_by_unit
            and traffic_input_signature_by_unit[unit_id] != traffic_input_signature
        ):
            raise SumoMethodPairBridgeError("one scientific unit changed traffic input identity")
        traffic_input_signature_by_unit[unit_id] = traffic_input_signature

        environment_signatures: dict[str, dict[str, Any]] = {}
        executions: list[dict[str, Any]] = []
        for environment in ENVIRONMENT_ROLES:
            candidate = rows[(environment, "CANDIDATE")]["execution_receipt"]
            baseline = rows[(environment, "STRONGEST_BASELINE")]["execution_receipt"]
            candidate_signature = _environment_signature(candidate, contract=contract)
            baseline_signature = _environment_signature(baseline, contract=contract)
            if candidate_signature != baseline_signature:
                raise SumoMethodPairBridgeError(
                    "candidate and baseline differ on a compute comparability field"
                )
            if (
                candidate["sumo_execution_identity"]["sumo_binary_sha256"]
                != baseline["sumo_execution_identity"]["sumo_binary_sha256"]
                or candidate["sumo_execution_identity"]["sumo_semantic_version"]
                != baseline["sumo_execution_identity"]["sumo_semantic_version"]
            ):
                raise SumoMethodPairBridgeError(
                    "candidate and baseline use different SUMO binaries within an environment"
                )
            environment_signatures[environment] = candidate_signature
            family_environment_key = (
                anchor["family_id"],
                anchor["contrast_id"],
                environment,
            )
            if (
                family_environment_key in environment_signature_by_family_role
                and environment_signature_by_family_role[family_environment_key]
                != candidate_signature
            ):
                raise SumoMethodPairBridgeError(
                    "one family environment role changed across scientific cells"
                )
            environment_signature_by_family_role[family_environment_key] = candidate_signature
            environment_id = candidate["environment_id"]
            if (
                environment_id in environment_signature_by_id
                and environment_signature_by_id[environment_id] != candidate_signature
            ):
                raise SumoMethodPairBridgeError("one logical environment id changed identity")
            environment_signature_by_id[environment_id] = candidate_signature
            for method in METHOD_ROLES:
                row = rows[(environment, method)]
                receipt = row["execution_receipt"]
                executions.append(
                    {
                        "environment_id": receipt["environment_id"],
                        "environment_role": environment,
                        "execution_id": receipt["execution_id"],
                        "execution_receipt_raw_sha256": row["execution_receipt_raw_sha256"],
                        "method_id": receipt["method_id"],
                        "method_role": method,
                        "native_primary_metric_selection_eligible": receipt[
                            "native_primary_metric_selection_eligible"
                        ],
                        "run_id": receipt["run_id"],
                    }
                )
        if environment_signatures["REFERENCE"] == environment_signatures["TARGET"]:
            if anchor["environment_contrast_type"] not in {
                "SAME_HOST_REPEAT",
                "CROSS_HOST_COMMON_RUNTIME",
            }:
                raise SumoMethodPairBridgeError(
                    "changed-runtime contrast retained identical environment signatures"
                )
        for method in METHOD_ROLES:
            reference_binding = rows[("REFERENCE", method)]["execution_receipt"][
                "execution_binding_record"
            ]
            target_binding = rows[("TARGET", method)]["execution_receipt"][
                "execution_binding_record"
            ]
            method_signature = {field: reference_binding[field] for field in method_fields}
            if any(target_binding[field] != value for field, value in method_signature.items()):
                raise SumoMethodPairBridgeError("method identity changed across environments")
            if (
                method in method_signature_by_role
                and method_signature_by_role[method] != method_signature
            ):
                raise SumoMethodPairBridgeError("one method identity changed across the bundle")
            method_signature_by_role[method] = method_signature
        candidate_id = rows[("REFERENCE", "CANDIDATE")]["execution_receipt"]["method_id"]
        baseline_id = rows[("REFERENCE", "STRONGEST_BASELINE")]["execution_receipt"]["method_id"]
        if candidate_id == baseline_id:
            raise SumoMethodPairBridgeError("candidate and strongest baseline method ids coincide")
        candidate_configuration = rows[("REFERENCE", "CANDIDATE")]["execution_receipt"][
            "execution_binding_record"
        ]["method_configuration_raw_sha256"]
        baseline_configuration = rows[("REFERENCE", "STRONGEST_BASELINE")]["execution_receipt"][
            "execution_binding_record"
        ]["method_configuration_raw_sha256"]
        if candidate_configuration == baseline_configuration:
            raise SumoMethodPairBridgeError(
                "candidate and strongest baseline method configurations coincide"
            )
        contrast_diagnostic = _validate_environment_contrast(
            rows[("REFERENCE", "CANDIDATE")]["execution_receipt"],
            rows[("TARGET", "CANDIDATE")]["execution_receipt"],
        )
        four_run_joint_feasibility = all(
            receipt["native_primary_metric_selection_eligible"] for receipt in receipts
        )
        aggregate_violations = [
            {
                "joint_constraint_violation_codes": receipt["joint_constraint_violation_codes"],
                "run_id": receipt["run_id"],
            }
            for receipt in receipts
            if receipt["joint_constraint_violation_codes"]
        ]
        four_run_blocks.append(
            {
                "aggregate_joint_constraint_violations": aggregate_violations,
                "all_four_native_primary_metrics_selection_eligible": (four_run_joint_feasibility),
                "city_id": anchor["city_id"],
                "contrast_id": anchor["contrast_id"],
                "environment_contrast_diagnostic": contrast_diagnostic,
                "executions": executions,
                "family_id": anchor["family_id"],
                "four_run_joint_feasibility_for_primary_comparison": (four_run_joint_feasibility),
                "four_run_selection_eligible": False,
                "method_effects_derived": False,
                "parent_cluster_id": anchor["parent_cluster_id"],
                "scientific_cell_id": cell,
                "scientific_unit_id": anchor["scientific_unit_id"],
                "seed_id": anchor["seed_id"],
            }
        )

    if len(scientific_design_record_hashes) != 1:
        raise SumoMethodPairBridgeError("bundle binds more than one scientific-design record")
    parent_cluster_to_city: dict[str, str] = {}
    for parent_cluster, city in hierarchy_by_unit.values():
        if (
            parent_cluster in parent_cluster_to_city
            and parent_cluster_to_city[parent_cluster] != city
        ):
            raise SumoMethodPairBridgeError("one parent cluster changed city")
        parent_cluster_to_city[parent_cluster] = city
    algorithmic_repeat_roster = [
        {
            "algorithmic_repeat_ids": sorted(repeat_ids_by_unit[unit_id]),
            "scientific_unit_id": unit_id,
        }
        for unit_id in sorted(repeat_ids_by_unit)
    ]
    raw_execution_count = len(receipt_rows)
    return _canonical_json(
        {
            "algorithmic_repeat_roster": algorithmic_repeat_roster,
            "authorizes_sumo_execution": False,
            "bridge_contract_raw_sha256": EXPECTED_CONTRACT_SHA256,
            "bundle_global_identity": bundle_global_identity,
            "compute_environment_configuration_equality_establishes_numerical_equivalence": False,
            "compute_environments_counted_as_scientific_replicates": False,
            "cross_machine_results_pooled": False,
            "diagnostic_bridge_bundle_replay_passed": True,
            "external_immutable_execution_roster_verified": False,
            "execution_receipts": receipt_rows,
            "formal_admission": False,
            "failed_run_omission_prevention_established": False,
            "four_run_block_count": len(four_run_blocks),
            "four_run_blocks": four_run_blocks,
            "method_by_compute_environment_interaction_evaluated": False,
            "native_adapter_contract_raw_sha256": EXPECTED_NATIVE_ADAPTER_CONTRACT_SHA256,
            "raw_execution_count": raw_execution_count,
            "reason_codes": list(contract["formal_blockers"]),
            "roster_raw_sha256": _sha256(roster_raw),
            "same_host_repeat_stability_evaluated": False,
            "schema_version": BUNDLE_RECEIPT_SCHEMA_VERSION,
            "scientific_design_record_raw_sha256": next(iter(scientific_design_record_hashes)),
            "scientific_inference_supported": False,
            "selection_eligible": False,
            "descriptive_roster_counts": {
                "city_count": len({city for _, city in hierarchy_by_unit.values()}),
                "environment_count": len(environment_signature_by_id),
                "environment_interaction_cell_count": len(four_run_blocks),
                "parent_cluster_count": len(parent_cluster_to_city),
                "raw_execution_count": raw_execution_count,
                "scientific_cell_count": len(four_run_blocks),
                "scientific_unit_count": len(hierarchy_by_unit),
            },
            "scientific_sample_size_established": False,
            "scientific_unit_domain_semantic_independence_established": False,
            "seeds_counted_as_scientific_replicates": False,
            "trusted_launcher_issuance_verified": False,
            "upstream_v03_compute_raw_replay_performed_by_bridge": False,
            "v04_native_adapter_integration_status": (
                "DIAGNOSTIC_PROJECTION_NOT_CONSUMED_BY_V04_VERIFIER"
            ),
        }
    )


__all__ = [
    "BUNDLE_RECEIPT_SCHEMA_VERSION",
    "COMPUTE_ENVIRONMENT_SCHEMA_VERSION",
    "ENVIRONMENT_CONTRAST_TYPES",
    "ENVIRONMENT_ROLES",
    "EXECUTION_BINDING_SCHEMA_VERSION",
    "EXECUTION_RECEIPT_SCHEMA_VERSION",
    "EXPECTED_CONTRACT_SHA256",
    "FACTOR_AXES",
    "METHOD_ROLES",
    "PRIMARY_METRIC_ID",
    "ROSTER_SCHEMA_VERSION",
    "SumoMethodPairBridgeError",
    "SumoMethodPairExecutionEvidence",
    "derive_sumo_method_pair_bridge_bundle",
    "derive_sumo_method_pair_execution_receipt",
]
