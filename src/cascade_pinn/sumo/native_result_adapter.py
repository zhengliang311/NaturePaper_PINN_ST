"""Bounded independent raw-byte derivation of native SUMO traffic results.

The adapter does not import TraCI, start SUMO, or accept runner-computed scalar
metrics. It validates an externally hash-pinned run authority, replays a bounded
mixed execution trace containing no-argument campaign ``simulationStep`` calls,
and cross-checks native SUMO XML outputs against canonical lifecycle ledgers.
The in-memory XML implementation is diagnostic and is not a city-scale adapter.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .statistic_safety import (
    DurableArtifactReceipt,
    StatisticSafetyError,
    parse_final_statistic_safety,
)

DEFAULT_CONTRACT = Path("configs/physics/sumo_native_result_adapter_contract_v0.1.json")
EXPECTED_CONTRACT_SHA256 = "a5a6f231122d616507d92169f22ec3453270894d3c2de73ee8a595a10c9dbb49"
PAIRED_EVENT_CONTRACT = Path(
    "configs/physics/sumo_native_result_adapter_paired_event_contract_v0.2.json"
)
EXPECTED_PAIRED_EVENT_CONTRACT_SHA256 = (
    "426bae0ab51ba82803560d9af986e74465d27c6ec2629f5c80b88375cb72f981"
)
REPORT_SCHEMA_VERSION = "SUMO-NATIVE-RESULT-DERIVATION-RECEIPT-v0.1"
MANIFEST_SCHEMA_VERSION = "SUMO-NATIVE-SOURCE-OUTPUT-MANIFEST-v0.1"
RUN_AUTHORITY_SCHEMA_VERSION = "SUMO-NATIVE-RUN-AUTHORITY-v0.1"
EXECUTION_TRACE_SCHEMA_VERSION = "1.0.0"
ALLOWED_TRACE_RECORD_TYPES = {
    "BOUNDARY_RECEIPT",
    "CALL_INTENT",
    "CALL_RECEIPT",
}
LEDGER_SCHEMA_VERSIONS = {
    "event_ledger": "SUMO-EVENT-LEDGER-v0.1",
    "quality_ledger": "SUMO-QUALITY-LEDGER-v0.1",
    "route_ledger": "SUMO-ROUTE-LEDGER-v0.1",
    "signal_ledger": "SUMO-SIGNAL-LEDGER-v0.1",
    "vehicle_ledger": "SUMO-VEHICLE-LEDGER-v0.1",
}
ARTIFACT_FIELDS = {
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
_DECIMAL_RE = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z")
_SUMO_VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")
_SIGNAL_STATE_RE = re.compile(r"[rRyYgGoOuUsS-]+\Z")
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


class SumoNativeResultAdapterError(ValueError):
    """Raised when raw SUMO evidence is malformed or cross-source inconsistent."""


@dataclass(frozen=True, slots=True)
class SumoNativeResultEvidence:
    """Exact raw inputs required for one independent SUMO result derivation."""

    run_authority_raw: bytes
    source_output_manifest_raw: bytes
    execution_trace_raw: bytes
    summary_xml_raw: bytes
    fcd_xml_raw: bytes
    tripinfo_xml_raw: bytes
    statistic_xml_raw: bytes
    vehicle_ledger_raw: bytes
    route_ledger_raw: bytes
    event_ledger_raw: bytes
    signal_ledger_raw: bytes
    quality_ledger_raw: bytes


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
    except (TypeError, ValueError) as exc:
        raise SumoNativeResultAdapterError("value is not canonical-JSON serializable") from exc


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SumoNativeResultAdapterError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise SumoNativeResultAdapterError(f"non-finite JSON number is forbidden: {value}")


def _reject_float(value: str) -> object:
    raise SumoNativeResultAdapterError(
        f"JSON binary-float token is forbidden; use a decimal string: {value}"
    )


def _decode_json(raw: bytes, *, name: str, canonical: bool) -> dict[str, Any]:
    if type(raw) is not bytes or not raw:
        raise SumoNativeResultAdapterError(f"{name} must be non-empty exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise SumoNativeResultAdapterError(f"{name} contains a BOM or CR byte")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_reject_float,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SumoNativeResultAdapterError(f"{name} is not strict UTF-8 JSON") from exc
    if type(value) is not dict:
        raise SumoNativeResultAdapterError(f"{name} must be a JSON object")
    if canonical and raw != _canonical_json(value):
        raise SumoNativeResultAdapterError(f"{name} is not canonical JSON with one terminal LF")
    return value


def _exact_keys(value: object, expected: Iterable[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise SumoNativeResultAdapterError(f"{name} must be an exact object")
    expected_set = set(expected)
    actual_set = set(value)
    if actual_set != expected_set:
        raise SumoNativeResultAdapterError(
            f"{name} keys differ; missing={sorted(expected_set - actual_set)}, "
            f"extra={sorted(actual_set - expected_set)}"
        )
    return value


def _identifier(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or not value
        or len(value) > 512
        or unicodedata.normalize("NFC", value) != value
        or any(
            character.isspace() or unicodedata.category(character).startswith("C")
            for character in value
        )
    ):
        raise SumoNativeResultAdapterError(f"{name} must be a non-empty normalized identifier")
    return value


def _sha256_value(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256_RE.fullmatch(value) is None:
        raise SumoNativeResultAdapterError(f"{name} must be lowercase SHA-256 hex")
    return value


def _int(value: object, *, name: str, minimum: int | None = None) -> int:
    if type(value) is not int:
        raise SumoNativeResultAdapterError(f"{name} must be an exact integer")
    if minimum is not None and value < minimum:
        raise SumoNativeResultAdapterError(f"{name} must be at least {minimum}")
    return value


def _sorted_ids(value: object, *, name: str, allow_empty: bool = True) -> list[str]:
    if type(value) is not list:
        raise SumoNativeResultAdapterError(f"{name} must be a list")
    result = [_identifier(item, name=f"{name} item") for item in value]
    if result != sorted(set(result)):
        raise SumoNativeResultAdapterError(f"{name} must be sorted and unique")
    if not allow_empty and not result:
        raise SumoNativeResultAdapterError(f"{name} must not be empty")
    return result


def _id_sequence(value: object, *, name: str, allow_empty: bool = True) -> list[str]:
    if type(value) is not list:
        raise SumoNativeResultAdapterError(f"{name} must be a list")
    result = [_identifier(item, name=f"{name} item") for item in value]
    if not allow_empty and not result:
        raise SumoNativeResultAdapterError(f"{name} must not be empty")
    return result


def _decimal(value: object, *, name: str, non_negative: bool = False) -> Decimal:
    if type(value) is not str or _DECIMAL_RE.fullmatch(value) is None:
        raise SumoNativeResultAdapterError(
            f"{name} must be a finite plain decimal string without exponent notation"
        )
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise SumoNativeResultAdapterError(f"{name} is not a decimal") from exc
    if not result.is_finite():
        raise SumoNativeResultAdapterError(f"{name} must be finite")
    if non_negative and result < 0:
        raise SumoNativeResultAdapterError(f"{name} must be non-negative")
    return result


def _seconds_to_ms(
    value: object,
    *,
    name: str,
    non_negative: bool = False,
    allow_negative_one: bool = False,
) -> int:
    seconds = _decimal(value, name=name)
    milliseconds = seconds * 1000
    if milliseconds != milliseconds.to_integral_value():
        raise SumoNativeResultAdapterError(f"{name} is not exactly representable in milliseconds")
    result = int(milliseconds)
    if allow_negative_one and result == -1000:
        return result
    if non_negative and result < 0:
        raise SumoNativeResultAdapterError(f"{name} must be non-negative")
    return result


def _decimal_text(value: Decimal) -> str:
    if value == 0:
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _xml_int(value: object, *, name: str) -> int:
    if type(value) is not str or not value.isascii() or not value.isdigit():
        raise SumoNativeResultAdapterError(f"{name} must be a non-negative XML integer")
    return int(value)


def _parse_xml(raw: bytes, *, name: str, maximum_bytes: int) -> ET.Element:
    if type(raw) is not bytes or not raw:
        raise SumoNativeResultAdapterError(f"{name} must be non-empty exact bytes")
    if len(raw) > maximum_bytes:
        raise SumoNativeResultAdapterError(f"{name} exceeds the contract byte limit")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise SumoNativeResultAdapterError(f"{name} contains a UTF-8 BOM")
    upper = raw.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise SumoNativeResultAdapterError(f"{name} contains a forbidden DTD/entity declaration")
    try:
        raw.decode("utf-8", errors="strict")
        root = ET.fromstring(raw)
    except (UnicodeDecodeError, ET.ParseError) as exc:
        raise SumoNativeResultAdapterError(f"{name} is not strict well-formed UTF-8 XML") from exc
    return root


def _source_commit(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or len(value) not in {40, 64}
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise SumoNativeResultAdapterError(f"{name} is not lowercase 40/64-hex")
    return value


def _sumo_version(value: object, *, name: str) -> str:
    if type(value) is not str or _SUMO_VERSION_RE.fullmatch(value) is None:
        raise SumoNativeResultAdapterError(f"{name} must be MAJOR.MINOR.PATCH")
    return value


def execution_trace_record_sha256(record_without_hash: Mapping[str, Any]) -> str:
    """Replay the existing execution-trace v1.0 canonical record hash."""

    if not isinstance(record_without_hash, Mapping) or "record_sha256" in record_without_hash:
        raise SumoNativeResultAdapterError("record hash preimage must omit record_sha256")
    return _sha256(_canonical_json(dict(record_without_hash)))


def _validate_contract(raw: bytes) -> dict[str, Any]:
    raw_sha256 = _sha256(raw)
    expected_schema_by_hash = {
        EXPECTED_CONTRACT_SHA256: "SUMO-NATIVE-RESULT-ADAPTER-CONTRACT-v0.1",
        EXPECTED_PAIRED_EVENT_CONTRACT_SHA256: (
            "SUMO-NATIVE-RESULT-ADAPTER-PAIRED-EVENT-CONTRACT-v0.2"
        ),
    }
    if raw_sha256 not in expected_schema_by_hash:
        raise SumoNativeResultAdapterError("SUMO native adapter contract differs from pinned bytes")
    contract = _decode_json(raw, name="SUMO native adapter contract", canonical=False)
    if contract.get("schema_version") != expected_schema_by_hash[raw_sha256]:
        raise SumoNativeResultAdapterError("SUMO native adapter contract schema differs")
    if contract.get("admission_policy") != {
        "diagnostic_native_derivation_can_pass": True,
        "formal_admission_can_pass": False,
        "scientific_inference_can_pass": False,
    }:
        raise SumoNativeResultAdapterError("SUMO native adapter admission policy differs")
    blockers = contract.get("formal_blockers")
    if type(blockers) is not list or blockers != sorted(set(blockers)):
        raise SumoNativeResultAdapterError("formal blockers must be sorted and unique")
    json_policy = contract.get("json_policy")
    if (
        type(json_policy) is not dict
        or json_policy.get("all_json_integer_fields_require_exact_int_not_bool") is not True
    ):
        raise SumoNativeResultAdapterError("strict JSON integer policy differs")
    authority_policy = contract.get("run_authority_policy")
    if (
        type(authority_policy) is not dict
        or authority_policy.get("trusted_external_chronology_established") is not False
    ):
        raise SumoNativeResultAdapterError("run-authority chronology boundary differs")
    scale = contract.get("scale_boundary")
    if (
        type(scale) is not dict
        or scale.get("city_scale_streaming_fcd_adapter_implemented") is not False
    ):
        raise SumoNativeResultAdapterError("city-scale streaming boundary differs")
    trace_policy = contract.get("execution_trace_replay")
    if type(trace_policy) is not dict or trace_policy.get("allowed_record_types") != sorted(
        ALLOWED_TRACE_RECORD_TYPES
    ):
        raise SumoNativeResultAdapterError("execution-trace record-type policy differs")
    if trace_policy.get("execution_trace_genesis_source") != (
        "EXTERNALLY_HASH_PINNED_RUN_AUTHORITY_PRELAUNCH_TRACE_HEAD"
    ):
        raise SumoNativeResultAdapterError("execution-trace genesis authority differs")
    if (
        trace_policy.get("unexpected_traci_call_action") != "HARD_FAILURE"
        or trace_policy.get("exact_operation_id_order_required") is not True
        or trace_policy.get("control_action_evidence_integrated") is not False
    ):
        raise SumoNativeResultAdapterError("execution-trace call-scope boundary differs")
    metric_policy = contract.get("metric_derivation")
    if (
        type(metric_policy) is not dict
        or metric_policy.get("departed_only_tripinfo_efficiency_sums_comparison_eligible")
        is not False
        or metric_policy.get("primary_efficiency_metric_comparison_requires_joint_feasibility")
        is not True
    ):
        raise SumoNativeResultAdapterError("departed-only metric policy differs")
    safety_policy = contract.get("safety_event_policy")
    if type(safety_policy) is not dict or safety_policy.get("nonzero_action") != (
        "RETAIN_RESULT_AND_MARK_PREDEFINED_CONSTRAINT_VIOLATION"
    ):
        raise SumoNativeResultAdapterError("nonzero safety-event policy differs")
    if (
        safety_policy.get("joint_feasibility_required_for_primary_comparison") is not True
        or safety_policy.get("teleport_nonzero_action") != "RETAIN_RESULT_AND_MARK_JOINT_INFEASIBLE"
    ):
        raise SumoNativeResultAdapterError("joint safety-feasibility policy differs")
    event_universe_nonempty = contract.get("cross_source_requirements", {}).get(
        "event_universe_nonempty"
    )
    if raw_sha256 == EXPECTED_CONTRACT_SHA256:
        if event_universe_nonempty is not True:
            raise SumoNativeResultAdapterError("legacy event-universe policy differs")
    elif (
        event_universe_nonempty is not False
        or contract.get("event_arm_policy")
        != {
            "empty_event_ledger_allowed_for_no_event_control": True,
            "event_arm_semantics_must_be_bound_by_upstream_scientific_input": True,
            "nonempty_event_ledger_still_requires_complete_start_end_pairs": True,
        }
    ):
        raise SumoNativeResultAdapterError("paired event-arm policy differs")
    return contract


def _raw_artifacts(evidence: SumoNativeResultEvidence) -> dict[str, bytes]:
    if type(evidence) is not SumoNativeResultEvidence:
        raise SumoNativeResultAdapterError(
            "evidence must use the exact SumoNativeResultEvidence type"
        )
    result: dict[str, bytes] = {}
    for artifact_id, field in ARTIFACT_FIELDS.items():
        raw = getattr(evidence, field)
        if type(raw) is not bytes or not raw:
            raise SumoNativeResultAdapterError(f"{field} must be non-empty exact bytes")
        result[artifact_id] = raw
    if type(evidence.source_output_manifest_raw) is not bytes:
        raise SumoNativeResultAdapterError("source output manifest must be exact bytes")
    if type(evidence.run_authority_raw) is not bytes or not evidence.run_authority_raw:
        raise SumoNativeResultAdapterError("run authority must be non-empty exact bytes")
    return result


def _validate_run_authority(
    raw: bytes,
    *,
    expected_raw_sha256: str,
    expected_contract_raw_sha256: str,
    contract: Mapping[str, Any],
) -> dict[str, Any]:
    expected = _sha256_value(
        expected_raw_sha256,
        name="externally expected run-authority hash",
    )
    if _sha256(raw) != expected:
        raise SumoNativeResultAdapterError(
            "run authority differs from the externally expected fixed bytes"
        )
    authority = _decode_json(raw, name="run authority", canonical=True)
    required_fields = contract["run_authority_policy"]["required_fields"]
    _exact_keys(authority, required_fields, name="run authority")
    if authority["schema_version"] != RUN_AUTHORITY_SCHEMA_VERSION:
        raise SumoNativeResultAdapterError("run-authority schema differs")
    if authority["adapter_contract_raw_sha256"] != expected_contract_raw_sha256:
        raise SumoNativeResultAdapterError("run authority binds another adapter contract")
    _identifier(authority["authority_id"], name="run authority id")
    _identifier(authority["run_id"], name="run authority run id")
    _source_commit(authority["source_commit"], name="run authority source commit")
    _identifier(authority["output_namespace_id"], name="output namespace id")
    for field in (
        "extreme_event_ledger_raw_sha256",
        "output_namespace_sha256",
        "planned_route_ledger_raw_sha256",
        "prelaunch_execution_trace_head_sha256",
        "runtime_receipt_sha256",
        "scientific_input_manifest_sha256",
        "sumo_binary_sha256",
        "sumo_cli_argv_sha256",
    ):
        _sha256_value(authority[field], name=f"run authority {field}")
    argv = authority["sumo_cli_argv"]
    if type(argv) is not list or not argv:
        raise SumoNativeResultAdapterError("run authority SUMO CLI argv must be non-empty")
    normalized_argv = [_identifier(item, name="run authority SUMO CLI argument") for item in argv]
    if authority["sumo_cli_argv_sha256"] != _sha256(_canonical_json(normalized_argv)):
        raise SumoNativeResultAdapterError("run authority SUMO CLI argv hash differs")
    start = _int(authority["start_time_ms"], name="authority start time", minimum=0)
    step = _int(authority["step_length_ms"], name="authority step length", minimum=1)
    terminal = _int(authority["terminal_time_ms"], name="authority terminal time", minimum=1)
    if terminal <= start or (terminal - start) % step:
        raise SumoNativeResultAdapterError("run authority has an invalid time grid")
    _sumo_version(authority["sumo_semantic_version"], name="authority SUMO version")
    return authority


def _validate_manifest(
    raw: bytes,
    *,
    artifacts: Mapping[str, bytes],
    authority: Mapping[str, Any],
    authority_raw_sha256: str,
    expected_contract_raw_sha256: str,
    contract: Mapping[str, Any],
) -> dict[str, Any]:
    manifest = _decode_json(raw, name="source output manifest", canonical=True)
    _exact_keys(
        manifest,
        {
            "adapter_contract_raw_sha256",
            "artifacts",
            "expected_successful_simulation_step_count",
            "execution_trace_head_sha256",
            "execution_trace_record_count",
            "fcd_device_probability_decimal",
            "fcd_output_attributes",
            "fcd_output_period_ms",
            "extreme_event_ledger_raw_sha256",
            "output_namespace_id",
            "output_namespace_sha256",
            "planned_route_ledger_raw_sha256",
            "run_id",
            "run_authority_raw_sha256",
            "runner_reported_scalar_metrics_present",
            "runtime_receipt_sha256",
            "schema_version",
            "scientific_input_manifest_sha256",
            "source_commit",
            "start_time_ms",
            "step_length_ms",
            "sumo_binary_sha256",
            "sumo_cli_argv_sha256",
            "sumo_semantic_version",
            "summary_output_period_ms",
            "terminal_time_ms",
            "tripinfo_device_probability_decimal",
            "tripinfo_write_unfinished",
        },
        name="source output manifest",
    )
    if manifest["schema_version"] != MANIFEST_SCHEMA_VERSION:
        raise SumoNativeResultAdapterError("source output manifest schema differs")
    if manifest["adapter_contract_raw_sha256"] != expected_contract_raw_sha256:
        raise SumoNativeResultAdapterError("source manifest binds another adapter contract")
    if manifest["run_authority_raw_sha256"] != authority_raw_sha256:
        raise SumoNativeResultAdapterError("source manifest binds another run authority")
    start = _int(manifest["start_time_ms"], name="start time", minimum=0)
    step = _int(manifest["step_length_ms"], name="step length", minimum=1)
    terminal = _int(manifest["terminal_time_ms"], name="terminal time", minimum=1)
    repeated_authority_fields = contract["run_authority_policy"][
        "manifest_must_repeat_exact_authority_fields"
    ]
    for field in repeated_authority_fields:
        if manifest[field] != authority[field]:
            raise SumoNativeResultAdapterError(
                f"source manifest {field} differs from the fixed run authority"
            )
    _identifier(manifest["run_id"], name="manifest run id")
    _source_commit(manifest["source_commit"], name="manifest source commit")
    _identifier(manifest["output_namespace_id"], name="manifest output namespace id")
    for field in (
        "output_namespace_sha256",
        "runtime_receipt_sha256",
        "scientific_input_manifest_sha256",
        "sumo_binary_sha256",
        "sumo_cli_argv_sha256",
    ):
        _sha256_value(manifest[field], name=f"manifest {field}")
    _sumo_version(manifest["sumo_semantic_version"], name="manifest SUMO version")
    if terminal <= start or (terminal - start) % step:
        raise SumoNativeResultAdapterError("terminal interval is not an exact positive step grid")
    expected_count = (terminal - start) // step
    declared_expected_count = _int(
        manifest["expected_successful_simulation_step_count"],
        name="expected successful simulation-step count",
        minimum=1,
    )
    if declared_expected_count != expected_count:
        raise SumoNativeResultAdapterError("manifest expected step count differs from the grid")
    fcd_period = _int(manifest["fcd_output_period_ms"], name="FCD output period", minimum=1)
    summary_period = _int(
        manifest["summary_output_period_ms"], name="summary output period", minimum=1
    )
    if fcd_period != step or summary_period != step:
        raise SumoNativeResultAdapterError("native output periods must equal step length")
    if manifest["fcd_device_probability_decimal"] != "1":
        raise SumoNativeResultAdapterError("FCD device coverage must be one")
    if manifest["tripinfo_device_probability_decimal"] != "1":
        raise SumoNativeResultAdapterError("tripinfo device coverage must be one")
    if manifest["tripinfo_write_unfinished"] is not True:
        raise SumoNativeResultAdapterError("tripinfo write-unfinished must be true")
    if manifest["runner_reported_scalar_metrics_present"] is not False:
        raise SumoNativeResultAdapterError("runner-reported scalar metrics cannot enter evidence")
    required_attributes = contract["xml_policy"]["fcd_required_vehicle_attributes"]
    if manifest["fcd_output_attributes"] != required_attributes:
        raise SumoNativeResultAdapterError("FCD output attributes differ from the contract")
    _sha256_value(manifest["execution_trace_head_sha256"], name="execution trace head")
    _int(manifest["execution_trace_record_count"], name="execution trace count", minimum=1)

    rows = manifest["artifacts"]
    if type(rows) is not list:
        raise SumoNativeResultAdapterError("manifest artifacts must be a list")
    observed_ids: list[str] = []
    for index, raw_row in enumerate(rows):
        row = _exact_keys(
            raw_row,
            {"artifact_id", "byte_length", "raw_sha256"},
            name=f"manifest artifact {index}",
        )
        artifact_id = _identifier(row["artifact_id"], name="manifest artifact id")
        if artifact_id not in artifacts:
            raise SumoNativeResultAdapterError("manifest binds an unknown artifact")
        _int(row["byte_length"], name="artifact byte length", minimum=1)
        _sha256_value(row["raw_sha256"], name="artifact raw hash")
        raw_artifact = artifacts[artifact_id]
        if row["byte_length"] != len(raw_artifact) or row["raw_sha256"] != _sha256(raw_artifact):
            raise SumoNativeResultAdapterError(f"manifest artifact binding drifted: {artifact_id}")
        observed_ids.append(artifact_id)
    if observed_ids != sorted(artifacts):
        raise SumoNativeResultAdapterError("manifest artifacts must be complete and sorted")
    externally_bound_artifacts = {
        "event_ledger": "extreme_event_ledger_raw_sha256",
        "route_ledger": "planned_route_ledger_raw_sha256",
    }
    for artifact_id, authority_field in externally_bound_artifacts.items():
        expected_artifact_sha256 = authority[authority_field]
        if manifest[authority_field] != expected_artifact_sha256:
            raise SumoNativeResultAdapterError(
                f"source manifest {authority_field} differs from the fixed run authority"
            )
        if _sha256(artifacts[artifact_id]) != expected_artifact_sha256:
            raise SumoNativeResultAdapterError(
                f"{artifact_id} differs from the externally fixed run authority"
            )
    return manifest


def _decode_jsonl(raw: bytes, *, name: str) -> list[dict[str, Any]]:
    if type(raw) is not bytes or not raw or not raw.endswith(b"\n"):
        raise SumoNativeResultAdapterError(f"{name} must be non-empty JSONL ending in LF")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise SumoNativeResultAdapterError(f"{name} contains a BOM or CR byte")
    records = []
    for index, line in enumerate(raw.splitlines(keepends=True)):
        if line == b"\n":
            raise SumoNativeResultAdapterError(f"{name} contains a blank record")
        record = _decode_json(line, name=f"{name} record {index}", canonical=True)
        records.append(record)
    return records


def _trace_payload(record: Mapping[str, Any], *, name: str) -> dict[str, Any]:
    text = record["canonical_payload_json"]
    if type(text) is not str:
        raise SumoNativeResultAdapterError(f"{name} canonical payload must be text")
    try:
        ordinary = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise SumoNativeResultAdapterError(f"{name} canonical payload is invalid") from exc
    if type(ordinary) is not dict:
        raise SumoNativeResultAdapterError(f"{name} canonical payload must be an object")
    try:
        canonical = json.dumps(
            ordinary,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
    except (TypeError, ValueError) as exc:
        raise SumoNativeResultAdapterError(
            f"{name} canonical payload contains a non-finite value"
        ) from exc
    if text != canonical:
        raise SumoNativeResultAdapterError(f"{name} payload is not existing-schema canonical JSON")
    return json.loads(
        text,
        object_pairs_hook=_unique_object,
        parse_constant=_reject_constant,
        parse_float=Decimal,
    )


def _trace_time_seconds_to_ms(value: object, *, name: str) -> int:
    if type(value) is int:
        decimal = Decimal(value)
    elif type(value) is Decimal:
        decimal = value
    else:
        raise SumoNativeResultAdapterError(f"{name} must be a finite trace number")
    milliseconds = decimal * 1000
    if not decimal.is_finite() or milliseconds != milliseconds.to_integral_value():
        raise SumoNativeResultAdapterError(f"{name} is not an exact integer-millisecond time")
    result = int(milliseconds)
    if result < 0:
        raise SumoNativeResultAdapterError(f"{name} must be non-negative")
    return result


def _validate_boundary_record(
    record: Mapping[str, Any],
    payload: object,
    *,
    authority: Mapping[str, Any],
    authority_raw_sha256: str,
    boundary_kind: str,
) -> None:
    value = _exact_keys(
        payload,
        {
            "boundary_kind",
            "boundary_time_ms",
            "prelaunch_execution_trace_head_sha256",
            "run_authority_raw_sha256",
            "source_output_namespace_sha256",
        },
        name=f"{boundary_kind} boundary payload",
    )
    expected_time = (
        authority["start_time_ms"]
        if boundary_kind == "CAMPAIGN_START"
        else authority["terminal_time_ms"]
    )
    _int(value["boundary_time_ms"], name=f"{boundary_kind} boundary time", minimum=0)
    if value != {
        "boundary_kind": boundary_kind,
        "boundary_time_ms": expected_time,
        "prelaunch_execution_trace_head_sha256": authority["prelaunch_execution_trace_head_sha256"],
        "run_authority_raw_sha256": authority_raw_sha256,
        "source_output_namespace_sha256": authority["output_namespace_sha256"],
    }:
        raise SumoNativeResultAdapterError(
            f"{boundary_kind} boundary does not bind the exact run authority"
        )
    if record["normalized_time_ms"] != expected_time:
        raise SumoNativeResultAdapterError(f"{boundary_kind} boundary time differs")


def _validate_execution_trace(
    raw: bytes,
    *,
    manifest: Mapping[str, Any],
    authority: Mapping[str, Any],
    authority_raw_sha256: str,
) -> list[dict[str, Any]]:
    records = _decode_jsonl(raw, name="bounded adapter execution trace")
    if len(records) != manifest["execution_trace_record_count"]:
        raise SumoNativeResultAdapterError("bounded execution-trace record count differs")
    previous = authority["prelaunch_execution_trace_head_sha256"]
    allowed_keys = {
        "canonical_payload_json",
        "execution_trace_schema",
        "normalized_time_ms",
        "previous_record_sha256",
        "record_sha256",
        "record_type",
        "template_operation_id",
        "trace_sequence",
    }
    payloads: list[dict[str, Any]] = []
    previous_time: int | None = None
    for index, record in enumerate(records):
        _exact_keys(record, allowed_keys, name=f"execution trace record {index}")
        if record["execution_trace_schema"] != EXECUTION_TRACE_SCHEMA_VERSION:
            raise SumoNativeResultAdapterError("execution trace schema differs")
        trace_sequence = _int(record["trace_sequence"], name="trace sequence", minimum=0)
        if trace_sequence != index:
            raise SumoNativeResultAdapterError("execution trace sequence is missing/duplicated")
        normalized_time = _int(
            record["normalized_time_ms"], name="trace normalized time", minimum=0
        )
        if previous_time is not None and normalized_time < previous_time:
            raise SumoNativeResultAdapterError("execution trace time decreased")
        previous_time = normalized_time
        _identifier(record["template_operation_id"], name="trace template operation id")
        record_type = _identifier(record["record_type"], name="trace record type")
        if record_type not in ALLOWED_TRACE_RECORD_TYPES:
            raise SumoNativeResultAdapterError("execution trace record type is not allowed")
        _sha256_value(record["record_sha256"], name="trace record hash")
        if record["previous_record_sha256"] != previous:
            raise SumoNativeResultAdapterError("bounded execution-trace predecessor differs")
        body = {key: value for key, value in record.items() if key != "record_sha256"}
        if record["record_sha256"] != execution_trace_record_sha256(body):
            raise SumoNativeResultAdapterError("bounded execution-trace self hash differs")
        previous = record["record_sha256"]
        payloads.append(_trace_payload(record, name=f"execution trace record {index}"))
    if previous != manifest["execution_trace_head_sha256"]:
        raise SumoNativeResultAdapterError("bounded execution-trace head differs")
    boundary_indexes = [
        index for index, record in enumerate(records) if record["record_type"] == "BOUNDARY_RECEIPT"
    ]
    if boundary_indexes != [0, len(records) - 1]:
        raise SumoNativeResultAdapterError(
            "execution trace requires exactly first/last campaign boundary receipts"
        )
    if records[0]["template_operation_id"] != "campaign_start_boundary":
        raise SumoNativeResultAdapterError("campaign-start boundary operation id differs")
    if records[-1]["template_operation_id"] != "campaign_end_boundary":
        raise SumoNativeResultAdapterError("campaign-end boundary operation id differs")
    _validate_boundary_record(
        records[0],
        payloads[0],
        authority=authority,
        authority_raw_sha256=authority_raw_sha256,
        boundary_kind="CAMPAIGN_START",
    )
    _validate_boundary_record(
        records[-1],
        payloads[-1],
        authority=authority,
        authority_raw_sha256=authority_raw_sha256,
        boundary_kind="CAMPAIGN_END",
    )

    call_pairs: dict[int, tuple[dict[str, Any], dict[str, Any]]] = {}
    for index, record in enumerate(records):
        if record["record_type"] == "CALL_RECEIPT":
            if index == 0 or records[index - 1]["record_type"] != "CALL_INTENT":
                raise SumoNativeResultAdapterError("CALL_RECEIPT lacks its adjacent CALL_INTENT")
            if (
                record["normalized_time_ms"] != records[index - 1]["normalized_time_ms"]
                or record["template_operation_id"] != records[index - 1]["template_operation_id"]
            ):
                raise SumoNativeResultAdapterError(
                    "CALL_RECEIPT time/operation differs from its CALL_INTENT"
                )
            continue
        if record["record_type"] != "CALL_INTENT":
            continue
        if index + 1 >= len(records) or records[index + 1]["record_type"] != "CALL_RECEIPT":
            raise SumoNativeResultAdapterError("CALL_INTENT lacks its adjacent CALL_RECEIPT")
        intent = _exact_keys(
            payloads[index],
            {"canonical_resolved_arguments", "fully_resolved_method", "kind"},
            name="execution trace call intent payload",
        )
        receipt = _exact_keys(
            payloads[index + 1],
            {
                "call_status",
                "exception_message",
                "exception_type",
                "linked_intent_record_sha256",
                "raw_return",
            },
            name="execution trace call receipt payload",
        )
        if receipt["linked_intent_record_sha256"] != record["record_sha256"]:
            raise SumoNativeResultAdapterError("call receipt links another intent")
        if (
            receipt["call_status"] != "SUCCEEDED"
            or receipt["exception_message"] is not None
            or receipt["exception_type"] is not None
        ):
            raise SumoNativeResultAdapterError("failed TraCI call is retained and fails closed")
        call_pairs[index] = (intent, receipt)

    allowed_methods = {"traci.simulation.getTime", "traci.simulationStep"}
    for intent, _ in call_pairs.values():
        method = intent["fully_resolved_method"]
        if method not in allowed_methods:
            if type(method) is str and "simulationstep" in method.lower():
                raise SumoNativeResultAdapterError("simulationStep method alias is forbidden")
            raise SumoNativeResultAdapterError(
                "unexpected TraCI call is outside the bounded diagnostic trace"
            )

    expected_count = manifest["expected_successful_simulation_step_count"]
    expected_record_count = 2 + expected_count * 6
    if len(records) != expected_record_count:
        raise SumoNativeResultAdapterError("execution trace has a missing/extra call pair")
    expected_intent_indexes = list(range(1, len(records) - 1, 2))
    if list(call_pairs) != expected_intent_indexes:
        raise SumoNativeResultAdapterError("execution trace call-pair order differs")

    expected_calls: list[dict[str, Any]] = []
    for step_index in range(1, expected_count + 1):
        before = manifest["start_time_ms"] + (step_index - 1) * manifest["step_length_ms"]
        after = before + manifest["step_length_ms"]
        expected_calls.extend(
            [
                {
                    "kind": "GETTER",
                    "method": "traci.simulation.getTime",
                    "operation_id": f"step_{step_index:04d}_pre_time",
                    "time_ms": before,
                },
                {
                    "kind": "SIMULATION_STEP",
                    "method": "traci.simulationStep",
                    "operation_id": f"step_{step_index:04d}",
                    "time_ms": before,
                },
                {
                    "kind": "GETTER",
                    "method": "traci.simulation.getTime",
                    "operation_id": f"step_{step_index:04d}_post_time",
                    "time_ms": after,
                },
            ]
        )

    receipts: list[dict[str, Any]] = []
    for intent_index, expected_call in zip(expected_intent_indexes, expected_calls, strict=True):
        intent, call_receipt = call_pairs[intent_index]
        method = intent["fully_resolved_method"]
        if method == "traci.simulationStep" and (
            intent["kind"] != "SIMULATION_STEP" or intent["canonical_resolved_arguments"] != {}
        ):
            raise SumoNativeResultAdapterError(
                "only no-argument traci.simulationStep() is admissible; target-time call rejected"
            )
        if intent != {
            "canonical_resolved_arguments": {},
            "fully_resolved_method": expected_call["method"],
            "kind": expected_call["kind"],
        }:
            raise SumoNativeResultAdapterError("execution trace call payload/order differs")
        record = records[intent_index]
        if (
            record["normalized_time_ms"] != expected_call["time_ms"]
            or record["template_operation_id"] != expected_call["operation_id"]
        ):
            raise SumoNativeResultAdapterError(
                "execution trace operation id/time differs from the exact call order"
            )
        if method == "traci.simulationStep":
            if call_receipt["raw_return"] is not None:
                raise SumoNativeResultAdapterError(
                    "campaign simulationStep must return Python None"
                )
            if expected_call["time_ms"] >= manifest["terminal_time_ms"]:
                raise SumoNativeResultAdapterError(
                    "simulationStep continued at/after terminal time"
                )
            receipts.append(
                {
                    "intent_record_sha256": record["record_sha256"],
                    "interval_end_ms": expected_call["time_ms"] + manifest["step_length_ms"],
                    "interval_start_ms": expected_call["time_ms"],
                    "receipt_record_sha256": records[intent_index + 1]["record_sha256"],
                }
            )
        else:
            label = (
                "pre-step getTime"
                if expected_call["operation_id"].endswith("_pre_time")
                else "post-step getTime"
            )
            observed_time = _trace_time_seconds_to_ms(call_receipt["raw_return"], name=label)
            if observed_time != expected_call["time_ms"]:
                raise SumoNativeResultAdapterError(f"{label} raw return differs")
    if not receipts or receipts[-1]["interval_end_ms"] != manifest["terminal_time_ms"]:
        raise SumoNativeResultAdapterError("execution trace does not end on terminal step")
    return receipts


def _validate_statistic_safety(
    raw: bytes,
    *,
    manifest: Mapping[str, Any],
    quality: Mapping[str, Any],
    summary: list[dict[str, int]],
    maximum_bytes: int,
) -> dict[str, Any]:
    """Parse exact final safety counters and retain coherent nonzero outcomes."""

    _parse_xml(raw, name="statistic-output.xml", maximum_bytes=maximum_bytes)
    try:
        observation = parse_final_statistic_safety(
            raw,
            durable_receipt=DurableArtifactReceipt(
                artifact_name="statistic-output.xml",
                byte_count=len(raw),
                sha256=_sha256(raw),
                flush_sequence=manifest["execution_trace_record_count"],
                acknowledged=True,
                closed=True,
            ),
        )
    except (StatisticSafetyError, TypeError, ValueError) as exc:
        raise SumoNativeResultAdapterError(
            "native statistic-output.xml safety evidence is invalid"
        ) from exc
    if (observation.collisions == 0) != (summary[-1]["collisions"] == 0):
        raise SumoNativeResultAdapterError(
            "native statistic collision zero status differs from summary.xml"
        )
    if (observation.collisions == 0) != (quality["totals"]["collision"] == 0):
        raise SumoNativeResultAdapterError(
            "native statistic collision zero status differs from quality ledger"
        )
    if (observation.emergency_stops == 0) != (quality["totals"]["emergency_stop"] == 0):
        raise SumoNativeResultAdapterError(
            "native statistic emergency-stop zero status differs from quality ledger"
        )
    constraint_violations = []
    if observation.collisions:
        constraint_violations.append("COLLISIONS_NONZERO")
    if observation.emergency_braking:
        constraint_violations.append("EMERGENCY_BRAKING_NONZERO")
    if observation.emergency_stops:
        constraint_violations.append("EMERGENCY_STOPS_NONZERO")
    constraint_satisfied = not constraint_violations
    return {
        "collisions": observation.collisions,
        "constraint_violation_codes": constraint_violations,
        "emergency_braking": observation.emergency_braking,
        "emergency_stops": observation.emergency_stops,
        "observation_sha256": observation.observation_sha256,
        "predefined_feasibility_status": (
            "FEASIBLE_ZERO_SAFETY_EVENTS"
            if constraint_satisfied
            else "CONSTRAINT_VIOLATION_RETAINED"
        ),
        "predefined_penalty_status": (
            "NO_SAFETY_PENALTY_REQUIRED"
            if constraint_satisfied
            else "SAFETY_PENALTY_FLAG_REQUIRED_NO_NUMERIC_MAGNITUDE"
        ),
        "raw_xml_byte_count": observation.raw_xml_byte_count,
        "raw_xml_sha256": observation.raw_xml_sha256,
        "zero_safety_constraint_satisfied": constraint_satisfied,
    }


def _load_ledger(raw: bytes, *, artifact_id: str, run_id: str) -> dict[str, Any]:
    ledger = _decode_json(raw, name=artifact_id, canonical=True)
    if ledger.get("schema_version") != LEDGER_SCHEMA_VERSIONS[artifact_id]:
        raise SumoNativeResultAdapterError(f"{artifact_id} schema differs")
    if ledger.get("run_id") != run_id:
        raise SumoNativeResultAdapterError(f"{artifact_id} run id differs")
    return ledger


def _validate_route_ledger(
    raw: bytes, *, run_id: str, manifest: Mapping[str, Any]
) -> dict[str, Any]:
    ledger = _load_ledger(raw, artifact_id="route_ledger", run_id=run_id)
    _exact_keys(ledger, {"run_id", "schema_version", "vehicles"}, name="route ledger")
    rows = ledger["vehicles"]
    if type(rows) is not list or not rows:
        raise SumoNativeResultAdapterError("route ledger must contain planned vehicles")
    vehicles: dict[str, dict[str, Any]] = {}
    ordered: list[str] = []
    for index, raw_row in enumerate(rows):
        row = _exact_keys(
            raw_row,
            {"planned_depart_time_ms", "route_edge_ids", "vehicle_id"},
            name=f"route vehicle {index}",
        )
        vehicle_id = _identifier(row["vehicle_id"], name="route vehicle id")
        planned = _int(row["planned_depart_time_ms"], name="planned departure", minimum=0)
        if not manifest["start_time_ms"] <= planned < manifest["terminal_time_ms"]:
            raise SumoNativeResultAdapterError("planned departure lies outside the simulation")
        edges = _id_sequence(row["route_edge_ids"], name="route edge ids", allow_empty=False)
        vehicles[vehicle_id] = {"planned_depart_time_ms": planned, "route_edge_ids": edges}
        ordered.append(vehicle_id)
    if ordered != sorted(set(ordered)):
        raise SumoNativeResultAdapterError("route vehicles must be sorted and unique")
    return vehicles


def _validate_vehicle_ledger(
    raw: bytes,
    *,
    run_id: str,
    manifest: Mapping[str, Any],
    planned_ids: set[str],
    quality: Mapping[str, Any],
) -> dict[str, Any]:
    ledger = _load_ledger(raw, artifact_id="vehicle_ledger", run_id=run_id)
    _exact_keys(
        ledger,
        {"planned_vehicle_ids", "run_id", "schema_version", "steps", "terminal"},
        name="vehicle ledger",
    )
    if set(_sorted_ids(ledger["planned_vehicle_ids"], name="planned vehicle ids")) != planned_ids:
        raise SumoNativeResultAdapterError("route and vehicle planned universes differ")
    steps = ledger["steps"]
    expected_count = manifest["expected_successful_simulation_step_count"]
    if type(steps) is not list or len(steps) != expected_count:
        raise SumoNativeResultAdapterError("vehicle ledger has a missing/extra step")
    active: set[str] = set()
    teleport_buffer: set[str] = set()
    pending: set[str] = set(planned_ids)
    arrived: set[str] = set()
    removed: set[str] = set()
    departed_time: dict[str, int] = {}
    arrived_time: dict[str, int] = {}
    removed_time: dict[str, int] = {}
    teleport_started_ids: set[str] = set()
    teleport_ended_ids: set[str] = set()
    fcd_ids_by_time: dict[int, set[str]] = {}
    step_states: list[dict[str, Any]] = []
    for index, raw_step in enumerate(steps, start=1):
        step = _exact_keys(
            raw_step,
            {
                "active_after_ids",
                "arrived_ids",
                "departed_ids",
                "fcd_vehicle_ids",
                "pending_after_ids",
                "removed_ids",
                "step_index",
                "time_after_ms",
                "time_before_ms",
            },
            name=f"vehicle ledger step {index}",
        )
        before = manifest["start_time_ms"] + (index - 1) * manifest["step_length_ms"]
        after = before + manifest["step_length_ms"]
        step_index = _int(step["step_index"], name="vehicle step index", minimum=1)
        time_before = _int(step["time_before_ms"], name="vehicle time before", minimum=0)
        time_after = _int(step["time_after_ms"], name="vehicle time after", minimum=1)
        if step_index != index or time_before != before or time_after != after:
            raise SumoNativeResultAdapterError("vehicle ledger step differs from time grid")
        departed = set(_sorted_ids(step["departed_ids"], name="departed ids"))
        step_arrived = set(_sorted_ids(step["arrived_ids"], name="arrived ids"))
        step_removed = set(_sorted_ids(step["removed_ids"], name="removed ids"))
        if not departed <= pending:
            raise SumoNativeResultAdapterError("vehicle departs twice or was never pending")
        on_network_during = active | departed
        registered = on_network_during | teleport_buffer
        if step_arrived & step_removed or not (step_arrived | step_removed) <= registered:
            raise SumoNativeResultAdapterError("arrival/removal lifecycle relation is invalid")
        quality_step = quality["step_events"][index - 1]
        teleport_start = quality_step["teleport_start"]
        teleport_end = quality_step["teleport_end"]
        if teleport_start & teleport_end:
            raise SumoNativeResultAdapterError(
                "teleport START/END ids must be disjoint within one step"
            )
        if teleport_start & teleport_started_ids or teleport_end & teleport_ended_ids:
            raise SumoNativeResultAdapterError("teleport START/END event is duplicated")
        if not teleport_start <= on_network_during:
            raise SumoNativeResultAdapterError(
                "teleport START names a vehicle that is not on-network active"
            )
        if not teleport_end <= teleport_buffer:
            raise SumoNativeResultAdapterError(
                "teleport END occurs before a matching active teleport START"
            )
        on_network_observable = on_network_during | teleport_end
        collision_ids = quality_step["collision"]
        emergency_stop_ids = quality_step["emergency_stop"]
        if not collision_ids <= on_network_observable:
            raise SumoNativeResultAdapterError(
                "collision ids include a vehicle that is not on-network active in the step"
            )
        if not emergency_stop_ids <= on_network_observable:
            raise SumoNativeResultAdapterError(
                "emergency-stop ids include a vehicle that is not on-network active in the step"
            )

        terminal_events = step_arrived | step_removed
        if teleport_start & terminal_events:
            raise SumoNativeResultAdapterError(
                "teleport START cannot coincide with arrival or removal"
            )
        buffer_terminal_events = teleport_buffer & terminal_events
        if not buffer_terminal_events <= teleport_end:
            raise SumoNativeResultAdapterError(
                "a buffered vehicle cannot arrive or be removed without same-step teleport END"
            )
        transferred_active = (on_network_during - teleport_start) | teleport_end
        expected_active = transferred_active - terminal_events
        expected_buffer = (teleport_buffer - teleport_end) | teleport_start
        expected_pending = pending - departed
        active_after = set(_sorted_ids(step["active_after_ids"], name="active after ids"))
        pending_after = set(_sorted_ids(step["pending_after_ids"], name="pending after ids"))
        fcd_ids = set(_sorted_ids(step["fcd_vehicle_ids"], name="FCD vehicle ids"))
        if active_after != expected_active or pending_after != expected_pending:
            raise SumoNativeResultAdapterError("vehicle lifecycle partition is not conserved")
        if fcd_ids != on_network_during:
            raise SumoNativeResultAdapterError(
                "FCD expected ids do not cover every on-network vehicle"
            )
        for vehicle_id in departed:
            departed_time[vehicle_id] = before
        for vehicle_id in step_arrived:
            arrived_time[vehicle_id] = after
        for vehicle_id in step_removed:
            removed_time[vehicle_id] = after
        active = active_after
        teleport_buffer = expected_buffer
        pending = pending_after
        teleport_started_ids.update(teleport_start)
        teleport_ended_ids.update(teleport_end)
        arrived.update(step_arrived)
        removed.update(step_removed)
        fcd_ids_by_time[before] = fcd_ids
        step_states.append(
            {
                "active_after": set(active),
                "arrived": set(arrived),
                "departed": set(departed_time),
                "on_network_during": set(on_network_during),
                "pending_after": set(pending),
                "removed": set(removed),
                "teleport_buffer_after": set(teleport_buffer),
            }
        )
    terminal = _exact_keys(
        ledger["terminal"],
        {"active_ids", "arrived_ids", "pending_ids", "removed_ids", "time_ms"},
        name="vehicle ledger terminal",
    )
    terminal_sets = {
        "active": set(_sorted_ids(terminal["active_ids"], name="terminal active ids")),
        "arrived": set(_sorted_ids(terminal["arrived_ids"], name="terminal arrived ids")),
        "pending": set(_sorted_ids(terminal["pending_ids"], name="terminal pending ids")),
        "removed": set(_sorted_ids(terminal["removed_ids"], name="terminal removed ids")),
    }
    terminal_time = _int(terminal["time_ms"], name="vehicle terminal time", minimum=1)
    if terminal_time != manifest["terminal_time_ms"]:
        raise SumoNativeResultAdapterError("vehicle terminal time differs")
    if teleport_buffer:
        raise SumoNativeResultAdapterError("teleport buffer is not empty at terminal")
    if terminal_sets != {
        "active": active,
        "arrived": arrived,
        "pending": pending,
        "removed": removed,
    }:
        raise SumoNativeResultAdapterError("vehicle terminal sets differ from step replay")
    if set().union(*terminal_sets.values()) != planned_ids or sum(
        len(value) for value in terminal_sets.values()
    ) != len(planned_ids):
        raise SumoNativeResultAdapterError("terminal vehicle sets do not partition the universe")
    return {
        "departed_time": departed_time,
        "arrived_time": arrived_time,
        "removed_time": removed_time,
        "fcd_ids_by_time": fcd_ids_by_time,
        "step_states": step_states,
        "terminal": terminal_sets,
    }


def _validate_event_ledger(
    raw: bytes,
    *,
    run_id: str,
    manifest: Mapping[str, Any],
    allow_empty: bool,
) -> int:
    ledger = _load_ledger(raw, artifact_id="event_ledger", run_id=run_id)
    _exact_keys(ledger, {"records", "run_id", "schema_version"}, name="event ledger")
    rows = ledger["records"]
    if type(rows) is not list:
        raise SumoNativeResultAdapterError("event records must be a list")
    if not rows and allow_empty:
        return 0
    if not rows:
        raise SumoNativeResultAdapterError("event records must be a non-empty list")
    ordered: list[tuple[int, str, str]] = []
    states: dict[str, dict[str, tuple[int, tuple[str, ...]]]] = {}
    for index, raw_row in enumerate(rows):
        row = _exact_keys(
            raw_row,
            {"affected_road_element_ids", "event_id", "event_state", "time_ms"},
            name=f"event record {index}",
        )
        event_id = _identifier(row["event_id"], name="event id")
        if row["event_state"] not in {"END", "START"}:
            raise SumoNativeResultAdapterError("event state must be START or END")
        time_ms = _int(row["time_ms"], name="event time", minimum=manifest["start_time_ms"])
        if (
            time_ms > manifest["terminal_time_ms"]
            or (time_ms - manifest["start_time_ms"]) % manifest["step_length_ms"]
        ):
            raise SumoNativeResultAdapterError("event time is outside the exact boundary grid")
        affected_road_element_ids = tuple(
            _sorted_ids(
                row["affected_road_element_ids"], name="affected road elements", allow_empty=False
            )
        )
        if row["event_state"] in states.setdefault(event_id, {}):
            raise SumoNativeResultAdapterError("event state is duplicated")
        states[event_id][row["event_state"]] = (time_ms, affected_road_element_ids)
        ordered.append((time_ms, event_id, row["event_state"]))
    if ordered != sorted(ordered):
        raise SumoNativeResultAdapterError("event records must be canonically ordered")
    for item in states.values():
        if set(item) != {"START", "END"} or item["START"][0] >= item["END"][0]:
            raise SumoNativeResultAdapterError("each event needs one START strictly before one END")
        if item["START"][1] != item["END"][1]:
            raise SumoNativeResultAdapterError("event START/END affected road-element sets differ")
    return len(states)


def _validate_signal_ledger(raw: bytes, *, run_id: str, manifest: Mapping[str, Any]) -> int:
    ledger = _load_ledger(raw, artifact_id="signal_ledger", run_id=run_id)
    _exact_keys(ledger, {"records", "run_id", "schema_version"}, name="signal ledger")
    rows = ledger["records"]
    if type(rows) is not list or not rows:
        raise SumoNativeResultAdapterError("signal ledger must contain traffic-signal states")
    by_time: dict[int, set[str]] = {}
    ordered: list[tuple[int, str]] = []
    for index, raw_row in enumerate(rows):
        row = _exact_keys(
            raw_row,
            {"phase_index", "program_id", "signal_state", "time_ms", "tls_id"},
            name=f"signal record {index}",
        )
        time_ms = _int(row["time_ms"], name="signal time", minimum=manifest["start_time_ms"])
        tls_id = _identifier(row["tls_id"], name="traffic-signal id")
        _identifier(row["program_id"], name="traffic-signal program id")
        _int(row["phase_index"], name="traffic-signal phase index", minimum=0)
        if (
            type(row["signal_state"]) is not str
            or _SIGNAL_STATE_RE.fullmatch(row["signal_state"]) is None
        ):
            raise SumoNativeResultAdapterError("traffic-signal state string is invalid")
        if tls_id in by_time.setdefault(time_ms, set()):
            raise SumoNativeResultAdapterError("traffic-signal time/id pair is duplicated")
        by_time[time_ms].add(tls_id)
        ordered.append((time_ms, tls_id))
    if ordered != sorted(ordered):
        raise SumoNativeResultAdapterError("signal records must be sorted by time and tls id")
    expected_times = {
        manifest["start_time_ms"] + index * manifest["step_length_ms"]
        for index in range(manifest["expected_successful_simulation_step_count"])
    }
    if set(by_time) != expected_times:
        raise SumoNativeResultAdapterError("signal ledger has a missing/extra time boundary")
    tls_sets = list(by_time.values())
    if not tls_sets[0] or any(item != tls_sets[0] for item in tls_sets[1:]):
        raise SumoNativeResultAdapterError("signal ledger TLS universe changes across time")
    return len(tls_sets[0])


def _validate_quality_ledger(
    raw: bytes,
    *,
    run_id: str,
    manifest: Mapping[str, Any],
    planned_ids: set[str],
) -> dict[str, Any]:
    ledger = _load_ledger(raw, artifact_id="quality_ledger", run_id=run_id)
    _exact_keys(ledger, {"run_id", "schema_version", "steps", "terminal"}, name="quality ledger")
    steps = ledger["steps"]
    if (
        type(steps) is not list
        or len(steps) != manifest["expected_successful_simulation_step_count"]
    ):
        raise SumoNativeResultAdapterError("quality ledger has a missing/extra step")
    totals = {"collision": 0, "emergency_stop": 0, "teleport_start": 0, "teleport_end": 0}
    unique_ids = {key: set() for key in totals}
    step_events: list[dict[str, set[str]]] = []
    for index, raw_step in enumerate(steps, start=1):
        step = _exact_keys(
            raw_step,
            {
                "collision_vehicle_ids",
                "emergency_stop_vehicle_ids",
                "step_index",
                "teleport_end_vehicle_ids",
                "teleport_start_vehicle_ids",
                "time_after_ms",
            },
            name=f"quality step {index}",
        )
        expected_time = manifest["start_time_ms"] + index * manifest["step_length_ms"]
        step_index = _int(step["step_index"], name="quality step index", minimum=1)
        time_after = _int(step["time_after_ms"], name="quality time after", minimum=1)
        if step_index != index or time_after != expected_time:
            raise SumoNativeResultAdapterError("quality ledger differs from the exact step grid")
        observed_step_events: dict[str, set[str]] = {}
        for key, field in (
            ("collision", "collision_vehicle_ids"),
            ("emergency_stop", "emergency_stop_vehicle_ids"),
            ("teleport_start", "teleport_start_vehicle_ids"),
            ("teleport_end", "teleport_end_vehicle_ids"),
        ):
            ids = set(_sorted_ids(step[field], name=field))
            if not ids <= planned_ids:
                raise SumoNativeResultAdapterError("quality ledger names an unplanned vehicle")
            totals[key] += len(ids)
            unique_ids[key].update(ids)
            observed_step_events[key] = ids
        step_events.append(observed_step_events)
    terminal = _exact_keys(
        ledger["terminal"],
        {"fatal_error_count", "outputs_closed", "sumo_closed", "time_ms"},
        name="quality terminal",
    )
    fatal_error_count = _int(
        terminal["fatal_error_count"], name="quality fatal-error count", minimum=0
    )
    terminal_time = _int(terminal["time_ms"], name="quality terminal time", minimum=1)
    if type(terminal["outputs_closed"]) is not bool or type(terminal["sumo_closed"]) is not bool:
        raise SumoNativeResultAdapterError("quality terminal closure flags must be exact booleans")
    if (
        terminal
        != {
            "fatal_error_count": fatal_error_count,
            "outputs_closed": True,
            "sumo_closed": True,
            "time_ms": terminal_time,
        }
        or fatal_error_count != 0
        or terminal_time != manifest["terminal_time_ms"]
    ):
        raise SumoNativeResultAdapterError("SUMO/output closure is incomplete or fatal")
    return {"step_events": step_events, "totals": totals, "unique_ids": unique_ids}


def _validate_summary_xml(
    raw: bytes,
    *,
    manifest: Mapping[str, Any],
    vehicle: Mapping[str, Any],
    quality: Mapping[str, Any],
    maximum_bytes: int,
) -> list[dict[str, int]]:
    root = _parse_xml(raw, name="summary.xml", maximum_bytes=maximum_bytes)
    if root.tag != "summary":
        raise SumoNativeResultAdapterError("summary.xml root must be summary")
    rows: list[dict[str, int]] = []
    required = {
        "arrived",
        "collisions",
        "ended",
        "inserted",
        "loaded",
        "running",
        "teleports",
        "time",
        "waiting",
    }
    children = list(root)
    if len(children) != manifest["expected_successful_simulation_step_count"]:
        raise SumoNativeResultAdapterError("summary.xml has a missing/extra step")
    previous: dict[str, int] | None = None
    for index, element in enumerate(children):
        if element.tag != "step" or list(element):
            raise SumoNativeResultAdapterError("summary.xml may contain only empty step elements")
        if not required <= set(element.attrib):
            raise SumoNativeResultAdapterError("summary step lacks a required native attribute")
        time_ms = _seconds_to_ms(element.attrib["time"], name="summary time", non_negative=True)
        expected_time = manifest["start_time_ms"] + index * manifest["step_length_ms"]
        if time_ms != expected_time:
            raise SumoNativeResultAdapterError("summary.xml differs from the exact time grid")
        row = {
            field: _xml_int(element.attrib[field], name=f"summary {field}")
            for field in required - {"time"}
        }
        row["time_ms"] = time_ms
        state = vehicle["step_states"][index]
        expected = {
            "arrived": len(state["arrived"]),
            "ended": len(state["arrived"] | state["removed"]),
            "inserted": len(state["departed"]),
            "loaded": sum(len(value) for value in vehicle["terminal"].values()),
            "running": len(state["active_after"]),
            "waiting": len(state["pending_after"]),
        }
        if any(row[field] != value for field, value in expected.items()):
            raise SumoNativeResultAdapterError(
                "summary counts differ from vehicle lifecycle replay"
            )
        if previous is not None and any(
            row[field] < previous[field]
            for field in ("arrived", "collisions", "ended", "inserted", "loaded", "teleports")
        ):
            raise SumoNativeResultAdapterError("summary cumulative counts decreased")
        if not row["arrived"] <= row["ended"] <= row["inserted"] <= row["loaded"]:
            raise SumoNativeResultAdapterError("summary cumulative count relation is invalid")
        previous = row
        rows.append(row)
    final = rows[-1]
    if (final["collisions"] == 0) != (quality["totals"]["collision"] == 0):
        raise SumoNativeResultAdapterError(
            "summary collision zero status differs from quality ledger"
        )
    if final["teleports"] != quality["totals"]["teleport_start"]:
        raise SumoNativeResultAdapterError("summary teleports differ from quality ledger")
    return rows


def _validate_fcd_xml(
    raw: bytes,
    *,
    manifest: Mapping[str, Any],
    vehicle: Mapping[str, Any],
    maximum_bytes: int,
) -> dict[str, Any]:
    root = _parse_xml(raw, name="fcd.xml", maximum_bytes=maximum_bytes)
    if root.tag != "fcd-export":
        raise SumoNativeResultAdapterError("fcd.xml root must be fcd-export")
    timesteps = list(root)
    if len(timesteps) != manifest["expected_successful_simulation_step_count"]:
        raise SumoNativeResultAdapterError("fcd.xml has a missing/extra timestep")
    required = {"edge", "id", "lane", "pos", "speed", "x", "y"}
    coverage: dict[str, dict[str, Any]] = {}
    observation_count = 0
    all_edges: set[str] = set()
    all_lanes: set[str] = set()
    for index, timestep in enumerate(timesteps):
        if timestep.tag != "timestep":
            raise SumoNativeResultAdapterError("fcd.xml contains a non-timestep child")
        time_ms = _seconds_to_ms(timestep.attrib.get("time"), name="FCD time", non_negative=True)
        expected_time = manifest["start_time_ms"] + index * manifest["step_length_ms"]
        if time_ms != expected_time:
            raise SumoNativeResultAdapterError("fcd.xml differs from the exact time grid")
        observed_ids: set[str] = set()
        for element in list(timestep):
            if element.tag != "vehicle" or list(element):
                raise SumoNativeResultAdapterError("FCD timestep may contain only vehicles")
            if not required <= set(element.attrib):
                raise SumoNativeResultAdapterError("FCD vehicle lacks a required native attribute")
            vehicle_id = _identifier(element.attrib["id"], name="FCD vehicle id")
            if vehicle_id in observed_ids:
                raise SumoNativeResultAdapterError("FCD timestep duplicates a vehicle")
            observed_ids.add(vehicle_id)
            edge = _identifier(element.attrib["edge"], name="FCD edge id")
            lane = _identifier(element.attrib["lane"], name="FCD lane id")
            x = _decimal(element.attrib["x"], name="FCD x")
            y = _decimal(element.attrib["y"], name="FCD y")
            _decimal(element.attrib["pos"], name="FCD lane position", non_negative=True)
            _decimal(element.attrib["speed"], name="FCD speed", non_negative=True)
            record = coverage.setdefault(
                vehicle_id,
                {
                    "edges": set(),
                    "first_time_ms": time_ms,
                    "lanes": set(),
                    "last_time_ms": time_ms,
                    "observation_count": 0,
                    "x_max": x,
                    "x_min": x,
                    "y_max": y,
                    "y_min": y,
                },
            )
            record["edges"].add(edge)
            record["lanes"].add(lane)
            record["last_time_ms"] = time_ms
            record["observation_count"] += 1
            record["x_min"] = min(record["x_min"], x)
            record["x_max"] = max(record["x_max"], x)
            record["y_min"] = min(record["y_min"], y)
            record["y_max"] = max(record["y_max"], y)
            all_edges.add(edge)
            all_lanes.add(lane)
            observation_count += 1
        if observed_ids != vehicle["fcd_ids_by_time"][time_ms]:
            raise SumoNativeResultAdapterError("raw FCD vehicle ids differ from vehicle ledger")
    if set(coverage) != set(vehicle["departed_time"]):
        raise SumoNativeResultAdapterError("FCD omits or adds a departed vehicle")
    rows = []
    for vehicle_id in sorted(coverage):
        item = coverage[vehicle_id]
        rows.append(
            {
                "distinct_edge_count": len(item["edges"]),
                "distinct_lane_count": len(item["lanes"]),
                "first_time_ms": item["first_time_ms"],
                "last_time_ms": item["last_time_ms"],
                "observation_count": item["observation_count"],
                "vehicle_id": vehicle_id,
                "x_max_decimal": _decimal_text(item["x_max"]),
                "x_min_decimal": _decimal_text(item["x_min"]),
                "y_max_decimal": _decimal_text(item["y_max"]),
                "y_min_decimal": _decimal_text(item["y_min"]),
            }
        )
    return {
        "distinct_edge_count": len(all_edges),
        "distinct_lane_count": len(all_lanes),
        "expected_vehicle_step_observation_count": sum(
            len(value) for value in vehicle["fcd_ids_by_time"].values()
        ),
        "observed_vehicle_step_observation_count": observation_count,
        "vehicles": rows,
    }


def _validate_tripinfo_xml(
    raw: bytes,
    *,
    manifest: Mapping[str, Any],
    routes: Mapping[str, Any],
    vehicle: Mapping[str, Any],
    maximum_bytes: int,
) -> dict[str, Any]:
    root = _parse_xml(raw, name="tripinfo.xml", maximum_bytes=maximum_bytes)
    if root.tag != "tripinfos":
        raise SumoNativeResultAdapterError("tripinfo.xml root must be tripinfos")
    required = {
        "arrival",
        "depart",
        "departDelay",
        "duration",
        "id",
        "timeLoss",
        "vaporized",
        "waitingCount",
        "waitingTime",
    }
    rows: dict[str, dict[str, Any]] = {}
    sums = {
        "depart_delay_sum_ms": 0,
        "duration_sum_ms": 0,
        "time_loss_sum_ms": 0,
        "waiting_count_sum": 0,
        "waiting_time_sum_ms": 0,
    }
    arrived: set[str] = set()
    removed: set[str] = set()
    unfinished_active: set[str] = set()
    for element in list(root):
        if element.tag != "tripinfo" or list(element):
            raise SumoNativeResultAdapterError("tripinfo.xml may contain only flat tripinfo rows")
        if not required <= set(element.attrib):
            raise SumoNativeResultAdapterError("tripinfo row lacks a required native attribute")
        vehicle_id = _identifier(element.attrib["id"], name="tripinfo vehicle id")
        if vehicle_id in rows:
            raise SumoNativeResultAdapterError("tripinfo duplicates a vehicle")
        if vehicle_id not in routes:
            raise SumoNativeResultAdapterError("tripinfo names an unplanned vehicle")
        depart = _seconds_to_ms(element.attrib["depart"], name="trip depart", non_negative=True)
        delay = _seconds_to_ms(
            element.attrib["departDelay"], name="trip depart delay", non_negative=True
        )
        arrival = _seconds_to_ms(
            element.attrib["arrival"], name="trip arrival", allow_negative_one=True
        )
        duration = _seconds_to_ms(
            element.attrib["duration"], name="trip duration", non_negative=True
        )
        time_loss = _seconds_to_ms(
            element.attrib["timeLoss"], name="trip time loss", non_negative=True
        )
        waiting_time = _seconds_to_ms(
            element.attrib["waitingTime"], name="trip waiting time", non_negative=True
        )
        waiting_count = _xml_int(element.attrib["waitingCount"], name="trip waiting count")
        if element.attrib["vaporized"] not in {"", "false", "true"}:
            raise SumoNativeResultAdapterError("trip vaporized flag is not canonical")
        vaporized = element.attrib["vaporized"] == "true"
        if depart != vehicle["departed_time"].get(vehicle_id):
            raise SumoNativeResultAdapterError("trip depart differs from vehicle ledger")
        if routes[vehicle_id]["planned_depart_time_ms"] + delay != depart:
            raise SumoNativeResultAdapterError("trip departDelay does not replay planned departure")
        if vaporized:
            if arrival != -1000 or duration != vehicle["removed_time"].get(vehicle_id) - depart:
                raise SumoNativeResultAdapterError("vaporized trip lifecycle/duration differs")
            removed.add(vehicle_id)
        elif arrival == -1000:
            if duration != manifest["terminal_time_ms"] - depart:
                raise SumoNativeResultAdapterError("unfinished trip duration differs from terminal")
            unfinished_active.add(vehicle_id)
        else:
            if arrival != vehicle["arrived_time"].get(vehicle_id) or duration != arrival - depart:
                raise SumoNativeResultAdapterError("arrived trip lifecycle/duration differs")
            arrived.add(vehicle_id)
        sums["depart_delay_sum_ms"] += delay
        sums["duration_sum_ms"] += duration
        sums["time_loss_sum_ms"] += time_loss
        sums["waiting_count_sum"] += waiting_count
        sums["waiting_time_sum_ms"] += waiting_time
        rows[vehicle_id] = {"arrival_ms": arrival, "vaporized": vaporized}
    if set(rows) != set(vehicle["departed_time"]):
        raise SumoNativeResultAdapterError("tripinfo omits or adds a departed vehicle")
    terminal = vehicle["terminal"]
    if arrived != terminal["arrived"]:
        raise SumoNativeResultAdapterError("tripinfo arrived universe differs from vehicle ledger")
    if removed != terminal["removed"]:
        raise SumoNativeResultAdapterError("tripinfo vaporized universe differs from removed ids")
    if unfinished_active != terminal["active"]:
        raise SumoNativeResultAdapterError("tripinfo unfinished universe differs from active ids")
    return {"arrived": arrived, "removed": removed, "sums": sums}


def _metric(metric_id: str, numerator: int, denominator: int, unit: str) -> dict[str, Any]:
    return {
        "denominator": denominator,
        "metric_id": metric_id,
        "numerator": numerator,
        "unit": unit,
    }


def derive_native_result_receipt(
    *,
    evidence: SumoNativeResultEvidence,
    expected_run_authority_sha256: str,
    contract_raw: bytes | None = None,
) -> bytes:
    """Return a canonical independent derivation receipt from exact raw bytes."""

    if contract_raw is None:
        try:
            contract_raw = DEFAULT_CONTRACT.read_bytes()
        except OSError as exc:
            raise SumoNativeResultAdapterError(
                "cannot read authoritative adapter contract"
            ) from exc
    if type(contract_raw) is not bytes:
        raise SumoNativeResultAdapterError("adapter contract must be exact bytes")
    contract = _validate_contract(contract_raw)
    contract_raw_sha256 = _sha256(contract_raw)
    artifacts = _raw_artifacts(evidence)
    authority = _validate_run_authority(
        evidence.run_authority_raw,
        expected_raw_sha256=expected_run_authority_sha256,
        expected_contract_raw_sha256=contract_raw_sha256,
        contract=contract,
    )
    authority_raw_sha256 = _sha256(evidence.run_authority_raw)
    maximum_bytes = contract["artifact_bindings"]["maximum_raw_artifact_bytes"]
    if any(len(raw) > maximum_bytes for raw in artifacts.values()):
        raise SumoNativeResultAdapterError("one raw artifact exceeds the contract byte limit")
    manifest = _validate_manifest(
        evidence.source_output_manifest_raw,
        artifacts=artifacts,
        authority=authority,
        authority_raw_sha256=authority_raw_sha256,
        expected_contract_raw_sha256=contract_raw_sha256,
        contract=contract,
    )
    run_id = manifest["run_id"]
    receipts = _validate_execution_trace(
        evidence.execution_trace_raw,
        manifest=manifest,
        authority=authority,
        authority_raw_sha256=authority_raw_sha256,
    )
    routes = _validate_route_ledger(evidence.route_ledger_raw, run_id=run_id, manifest=manifest)
    planned_ids = set(routes)
    quality = _validate_quality_ledger(
        evidence.quality_ledger_raw,
        run_id=run_id,
        manifest=manifest,
        planned_ids=planned_ids,
    )
    vehicle = _validate_vehicle_ledger(
        evidence.vehicle_ledger_raw,
        run_id=run_id,
        manifest=manifest,
        planned_ids=planned_ids,
        quality=quality,
    )
    event_count = _validate_event_ledger(
        evidence.event_ledger_raw,
        run_id=run_id,
        manifest=manifest,
        allow_empty=not contract["cross_source_requirements"]["event_universe_nonempty"],
    )
    tls_count = _validate_signal_ledger(
        evidence.signal_ledger_raw, run_id=run_id, manifest=manifest
    )
    summary = _validate_summary_xml(
        evidence.summary_xml_raw,
        manifest=manifest,
        vehicle=vehicle,
        quality=quality,
        maximum_bytes=maximum_bytes,
    )
    statistic_safety = _validate_statistic_safety(
        evidence.statistic_xml_raw,
        manifest=manifest,
        quality=quality,
        summary=summary,
        maximum_bytes=maximum_bytes,
    )
    fcd = _validate_fcd_xml(
        evidence.fcd_xml_raw,
        manifest=manifest,
        vehicle=vehicle,
        maximum_bytes=maximum_bytes,
    )
    tripinfo = _validate_tripinfo_xml(
        evidence.tripinfo_xml_raw,
        manifest=manifest,
        routes=routes,
        vehicle=vehicle,
        maximum_bytes=maximum_bytes,
    )
    terminal = vehicle["terminal"]
    joint_constraint_violation_codes = list(statistic_safety["constraint_violation_codes"])
    if quality["totals"]["teleport_start"]:
        joint_constraint_violation_codes.append("TELEPORT_STARTS_NONZERO")
    if quality["totals"]["teleport_end"]:
        joint_constraint_violation_codes.append("TELEPORT_ENDS_NONZERO")
    joint_constraint_violation_codes = sorted(set(joint_constraint_violation_codes))
    joint_feasibility_for_primary_comparison = not joint_constraint_violation_codes
    planned_count = len(planned_ids)
    arrived_count = len(terminal["arrived"])
    failed_count = len(terminal["removed"])
    unfinished_count = len(terminal["active"] | terminal["pending"])
    pending_delay_lower_bound = sum(
        manifest["terminal_time_ms"] - routes[vehicle_id]["planned_depart_time_ms"]
        for vehicle_id in terminal["pending"]
    )
    sums = tripinfo["sums"]
    planned_demand_system_time_lower_bound = sum(
        (
            vehicle["arrived_time"].get(vehicle_id, manifest["terminal_time_ms"])
            - routes[vehicle_id]["planned_depart_time_ms"]
        )
        for vehicle_id in planned_ids
    )
    metrics = [
        _metric("arrived_vehicle_count", arrived_count, 1, "vehicles"),
        _metric("completion_rate", arrived_count, planned_count, "fraction"),
        _metric("depart_delay_sum_ms", sums["depart_delay_sum_ms"], 1, "milliseconds"),
        _metric("duration_sum_ms", sums["duration_sum_ms"], 1, "milliseconds"),
        _metric("failed_vehicle_count", failed_count, 1, "vehicles"),
        _metric(
            "pending_depart_delay_lower_bound_sum_ms", pending_delay_lower_bound, 1, "milliseconds"
        ),
        _metric("pending_vehicle_count", len(terminal["pending"]), 1, "vehicles"),
        _metric(
            "planned_demand_finite_horizon_system_time_lower_bound_sum_ms",
            planned_demand_system_time_lower_bound,
            1,
            "milliseconds",
        ),
        _metric("time_loss_sum_ms", sums["time_loss_sum_ms"], 1, "milliseconds"),
        _metric("unfinished_vehicle_count", unfinished_count, 1, "vehicles"),
        _metric("waiting_count_sum", sums["waiting_count_sum"], 1, "episodes"),
        _metric("waiting_time_sum_ms", sums["waiting_time_sum_ms"], 1, "milliseconds"),
    ]
    metrics.sort(key=lambda row: row["metric_id"])
    report = {
        "adapter_contract_raw_sha256": contract_raw_sha256,
        "artifact_raw_sha256": {
            artifact_id: _sha256(raw) for artifact_id, raw in sorted(artifacts.items())
        },
        "cross_source_replay": {
            "bounded_execution_trace_replay_passed": True,
            "fcd_time_grid_replay_passed": True,
            "fcd_vehicle_ledger_crosscheck_passed": True,
            "manifest_raw_binding_replay_passed": True,
            "route_vehicle_universe_replay_passed": True,
            "safety_vehicle_lifecycle_crosscheck_passed": True,
            "statistic_summary_quality_safety_status_crosscheck_passed": True,
            "summary_vehicle_partition_replay_passed": True,
            "tripinfo_vehicle_universe_replay_passed": True,
            "vehicle_lifecycle_replay_passed": True,
        },
        "bounded_in_memory_diagnostic_only": True,
        "city_scale_result_derivation_supported": False,
        "city_scale_streaming_fcd_adapter_implemented": False,
        "diagnostic_native_result_derivation_pass": True,
        "efficiency_metric_derivation_valid": True,
        "event_count": event_count,
        "fcd_spatiotemporal_coverage": fcd,
        "formal_admission": False,
        "metric_records": metrics,
        "metric_eligibility": {
            "all_planned_demand_successfully_arrived": terminal["arrived"] == planned_ids,
            "departed_only_tripinfo_efficiency_metric_ids": [
                "depart_delay_sum_ms",
                "duration_sum_ms",
                "time_loss_sum_ms",
                "waiting_count_sum",
                "waiting_time_sum_ms",
            ],
            "departed_only_tripinfo_efficiency_sums_comparison_eligible": False,
            "efficiency_metric_derivation_valid": True,
            "joint_feasibility_for_primary_comparison": (joint_feasibility_for_primary_comparison),
            "primary_efficiency_metric_comparison_eligible": (
                joint_feasibility_for_primary_comparison
            ),
            "primary_efficiency_metric_id": (
                "planned_demand_finite_horizon_system_time_lower_bound_sum_ms"
            ),
            "selection_eligible": joint_feasibility_for_primary_comparison,
        },
        "native_work_count_replay_passed": True,
        "native_statistic_safety": statistic_safety,
        "joint_constraint_violation_codes": joint_constraint_violation_codes,
        "joint_feasibility_for_primary_comparison": (joint_feasibility_for_primary_comparison),
        "quality_observations": {
            "collision_vehicle_observation_count": quality["totals"]["collision"],
            "emergency_stop_vehicle_observation_count": quality["totals"]["emergency_stop"],
            "teleport_end_vehicle_observation_count": quality["totals"]["teleport_end"],
            "teleport_start_vehicle_observation_count": quality["totals"]["teleport_start"],
        },
        "reason_codes": list(contract["formal_blockers"]),
        "run_id": run_id,
        "run_authority": {
            "authority_id": authority["authority_id"],
            "raw_sha256": authority_raw_sha256,
            "trusted_external_chronology_established": False,
        },
        "schema_version": REPORT_SCHEMA_VERSION,
        "scientific_inference_supported": False,
        "selection_eligible": joint_feasibility_for_primary_comparison,
        "source_output_manifest_raw_sha256": _sha256(evidence.source_output_manifest_raw),
        "successful_simulation_step_count": len(receipts),
        "summary_final_time_ms": summary[-1]["time_ms"],
        "traffic_signal_controller_count": tls_count,
    }
    return _canonical_json(report)


__all__ = [
    "EXPECTED_CONTRACT_SHA256",
    "EXPECTED_PAIRED_EVENT_CONTRACT_SHA256",
    "PAIRED_EVENT_CONTRACT",
    "SumoNativeResultAdapterError",
    "SumoNativeResultEvidence",
    "derive_native_result_receipt",
    "execution_trace_record_sha256",
]
