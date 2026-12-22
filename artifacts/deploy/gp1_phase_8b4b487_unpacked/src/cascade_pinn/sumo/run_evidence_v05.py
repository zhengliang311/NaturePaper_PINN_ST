"""Pure fail-closed paired-launch evidence for the v0.5 road-traffic study.

The module validates files and issues no simulation calls. It intentionally
does not import TraCI, start SUMO, or advance a road-traffic simulation.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from .adapter_plan import (
    load_and_validate_adapter_plan_template,
)
from .demand_v05 import (
    FROZEN_CONTRACT_ARTIFACT_SHA256,
    FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256,
    verify_demand_route_bundle,
)
from .initial_state_v05 import (
    ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
    DEVELOPMENT_EVIDENCE_ROLE,
    FrozenTLSPlanAuthority,
    PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
    ServerExecutionIdentity,
    TLSPhaseRecord,
    TLSProgramRecord,
    TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
    TLS_SETUP_TRACE_ARTIFACT_NAME,
    canonical_initial_state_record_bytes,
    reverify_append_only_ledger_bytes,
    reverify_development_execution_receipt_chain_bytes,
    reverify_development_initial_state_raw_bundle_bytes,
    reverify_durable_artifact_receipt_raw_bytes,
)
from .event_schedule import (
    BaselineLaneState,
    BaselineSnapshot,
    PairMember,
    Severity,
    affected_lanes,
)
from .mapping_bundle import (
    EventLaneBaselineRecord,
    load_and_validate_mapping_baseline_bundle,
)
from .prelaunch import (
    PrelaunchArtifactReceipt,
    ValidatedPrelaunchAuthority,
)
from .route_xml_v05 import parse_and_reverify_route_xml_v05
from .run_manifest import (
    ALLOWED_ARM_IDS,
    LAUNCH_ARTIFACT_NAME,
    LaunchManifest,
    ManifestArtifactReceipt,
    VerifiedLaunchManifest,
    verify_launch_manifest_bytes,
)
from .server_runtime_v05 import verify_server_runtime_lock_bytes
from .runtime_options import (
    FROZEN_RUNTIME_OPTIONS,
    RuntimeOptionEvidence,
    RuntimeOptionFlushReceipt,
    RuntimeOptionReadback,
    validate_durable_runtime_option_evidence,
)


SHARED_INPUT_SCHEMA_VERSION = "T2-PAIR-SHARED-INPUT-v0.5.0"
PAIR_ATTESTATION_SCHEMA_VERSION = "T2-PAIR-PRELAUNCH-ATTESTATION-v0.5.0"
PAIR_RAW_BUNDLE_SCHEMA_VERSION = "T2-PAIR-PRELAUNCH-RAW-BUNDLE-v0.5.6"
PRELAUNCH_RAW_BUNDLE_SCHEMA_VERSION = (
    "T2-DEVELOPMENT-PRELAUNCH-RAW-BUNDLE-v0.5.5"
)
PAIR_RUN_ARM_LEDGER_SCHEMA_VERSION = "T2-GLOBAL-PAIR-RUN-ARM-LEDGER-v0.5.5"
GLOBAL_PAIR_RUN_ARM_LEDGER_ID = "t2-global-pair-run-arm-v05"
PAIR_EVIDENCE_ROLE = DEVELOPMENT_EVIDENCE_ROLE
PAIR_RUNTIME_ATTESTATION_STATUS = "NOT_IMPLEMENTED_FAIL_CLOSED"
PAIR_SERVER_GATE_STATUS = "NOT_IMPLEMENTED_FAIL_CLOSED"
PAIR_GLOBAL_UNIQUENESS_STATUS = "NOT_IMPLEMENTED_FAIL_CLOSED"
PAIR_LEDGER_EVIDENCE_STATUS = (
    "CALLER_SUPPLIED_CONSISTENCY_SNAPSHOT_NOT_DURABILITY_PROOF"
)
FIRST_STEP_AUTHORIZATION_STATUS = "NOT_IMPLEMENTED_FAIL_CLOSED"
GLOBAL_PAIR_RUN_ARM_LEDGER_PATH = "global/pair_run_arm_uniqueness.jsonl"
MAX_PAIR_RAW_BUNDLE_BYTES = 32 * 1024 * 1024
MAX_PAIR_EMBEDDED_RAW_BYTES = 16 * 1024 * 1024
MAX_PAIR_LEDGER_BYTES = 32 * 1024 * 1024
MAX_PAIR_LEDGER_ENTRIES = 100_000

SHARED_AUTHORITY_PATH = "pair/shared_pair_input_authority.json"
PAIR_ATTESTATION_PATH = "pair/pair_prelaunch_attestation.json"
SIX_BOUNDARY_TIMES_MS = (
    1_500_000,
    2_400_000,
    2_550_000,
    2_700_000,
    3_000_000,
    4_500_000,
)
TLS_IDS = ("L1", "L2", "U1", "U2")
TLS_PROGRAM_IDS = ("OFFSET_0", "OFFSET_STAGGERED")

_HEX = re.compile(r"[0-9a-f]{64}", flags=re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", flags=re.ASCII)
_INITIAL_KEYS = frozenset(
    {
        "lane_baseline_state_sha256",
        "registered_vehicle_ids",
        "simulation_time_ms",
        "tls_initial_state_sha256",
    }
)
_TLS_KEYS = frozenset(
    {
        "active_program_by_tls",
        "program_records",
        "schema_version",
        "tls_initial_state_sha256",
        "tls_plan_id",
        "tls_plan_sha256",
    }
)
_SCHEDULE_KEYS = frozenset(
    {
        "boundary_times_ms",
        "campaign_end_ms",
        "event_onset_ms",
        "impairment_end_ms",
        "latent_event_schedule_sha256",
        "recovery_e50_ms",
        "recovery_e75_ms",
        "recovery_end_ms",
        "schema_version",
    }
)
_MAPPING_KEYS = frozenset(
    {
        "baseline_state_binding_schema_version",
        "baseline_state_sha256",
        "compiled_network_sha256",
        "derived_via_to_affected_lane_pairs",
        "event_lane_baseline_records",
        "mapping_bundle_sha256",
        "mapping_normalization",
        "mapping_schema_version",
        "road_lane_model_to_sumo_mapping_records",
        "verified_full_12_movement_via_records",
    }
)
_MAPPING_PREIMAGE_KEYS = frozenset(
    {
        "baseline_state_binding_schema_version",
        "compiled_network_sha256",
        "derived_via_to_affected_lane_pairs",
        "mapping_normalization",
        "mapping_schema_version",
        "road_lane_model_to_sumo_mapping_records",
        "verified_full_12_movement_via_records",
    }
)
_ADAPTER_KEYS = frozenset(
    {
        "adapter_name",
        "adapter_plan_template_sha256",
        "adapter_version",
        "arm_id",
        "baseline_state_sha256",
        "contract_sha256",
        "execution_trace_schema",
        "expected_lane_states_sha256",
        "fixed_event_lane_ids",
        "fixed_impaired_lane_ids",
        "mapping_bundle_sha256",
        "ordered_static_operation_rows",
        "plan_template_schema",
        "prelaunch_traci_trace_head_sha256",
        "prelaunch_traci_trace_record_count",
        "runtime_option_lock_sha256",
        "runtime_option_readback_sha256",
        "runtime_selector_declarations",
        "severity_id",
    }
)
_COMPONENT_NAMES = (
    "compiled_network",
    "demand_behaviour_contract",
    "demand_route_bundle",
    "environment",
    "initial_state_record",
    "latent_event_schedule",
    "mapping_baseline_bundle",
    "prelaunch_trace",
    "route_file",
    "runtime_option_lock",
    "runtime_option_readback",
    "structural_contract",
    "sumo_config",
    "tls_plan",
)
_SHARED_KEYS = frozenset(
    {
        "behavior_id",
        "component_artifacts",
        "contract_gate_snapshot",
        "demand_behaviour_contract_sha256",
        "demand_profile_id",
        "demand_route_bundle",
        "demand_route_bundle_sha256",
        "paired_input_identity",
        "paired_input_identity_sha256",
        "scenario_pair_id",
        "schema_version",
        "seed",
        "severity_id",
        "shared_input_authority_sha256",
        "tls_plan_id",
    }
)
_ATTESTATION_KEYS = frozenset(
    {
        "arm_records",
        "attested_before_any_first_step",
        "common_input_artifact_sha256",
        "common_input_bytes_sha256",
        "paired_input_identity_sha256",
        "pair_prelaunch_attestation_sha256",
        "scenario_pair_id",
        "schema_version",
    }
)
_PAIR_COMMON_RAW_FIELDS = (
    "demand_preimage_raw_b64",
    "demand_artifact_raw_b64",
    "route_xml_raw_b64",
    "demand_contract_raw_b64",
    "structural_contract_raw_b64",
    "sumo_config_raw_b64",
    "environment_raw_b64",
    "tls_plan_raw_b64",
    "event_schedule_raw_b64",
    "mapping_raw_b64",
    "prelaunch_bundle_raw_b64",
)
_PAIR_ARM_KEYS = frozenset(
    {
        *_PAIR_COMMON_RAW_FIELDS,
        "adapter_plan_raw_b64",
        "arm_id",
        "initial_state_bundle_raw_b64",
        "launch_manifest_raw_b64",
    }
)
_PAIR_RAW_KEYS = frozenset(
    {
        "arms",
        "attested_before_any_first_step",
        "evidence_role",
        "first_step_authorization_status",
        "global_pair_run_arm_ledger_path",
        "global_pair_run_arm_ledger_raw_b64",
        "global_uniqueness_status",
        "ledger_evidence_status",
        "pair_raw_bundle_sha256",
        "runtime_attestation_status",
        "runtime_lock_raw_b64",
        "scenario_pair_id",
        "schema_version",
        "server_gate_status",
    }
)
_INITIAL_RAW_BUNDLE_KEYS = frozenset(
    {
        "arm_evidence_raw_bytes",
        "arm_evidence_receipt_raw_bytes",
        "capture_trace_raw_bytes",
        "capture_trace_receipt_raw_bytes",
        "evidence_role",
        "execution_receipt_chain_raw_bytes",
        "ledger_raw_bytes",
        "raw_bundle_sha256",
        "runtime_lock_raw_bytes",
        "schema_version",
        "setup_evidence_raw_bytes",
        "setup_evidence_receipt_raw_bytes",
        "setup_trace_raw_bytes",
        "setup_trace_receipt_raw_bytes",
    }
)
_ARM_INITIAL_EVIDENCE_KEYS = frozenset(
    {
        "arm_initial_state_evidence_schema_version",
        "arm_initial_state_evidence_sha256",
        "artifact_identity",
        "development_evidence_chain",
        "evidence_role",
        "execution_hold",
        "initial_state_record",
        "initial_state_record_canonical_json_bytes",
        "initial_state_record_sha256",
        "pre_first_step_capture_trace",
        "prelaunch_authority",
        "run_identity",
        "simulation_time_observation",
        "subrecord_sha256",
        "tls_initial_state_preimage_canonical_json_bytes",
        "tls_initial_state_preimage_sha256",
        "tls_observed_capture_records",
        "tls_plan_authority",
        "tls_setup_evidence",
        "vehicle_state_observation",
    }
)
_PRELAUNCH_RAW_BUNDLE_KEYS = frozenset(
    {
        "baseline_artifact_receipt",
        "compiled_network_xml_raw_bytes",
        "contract_sha256",
        "mapping_bundle_raw_bytes",
        "netconvert_version",
        "prelaunch_bundle_sha256",
        "prelaunch_trace_artifact_receipt",
        "prelaunch_trace_raw_bytes",
        "runtime_option_artifact_raw_bytes",
        "runtime_option_artifact_receipt",
        "runtime_option_flush_receipt",
        "schema_version",
    }
)
_PRELAUNCH_ARTIFACT_RECEIPT_KEYS = frozenset(
    {
        "acknowledged",
        "artifact_name",
        "byte_count",
        "closed",
        "record_count",
        "relative_path",
        "sha256",
    }
)
_RUNTIME_OPTION_FLUSH_RECEIPT_KEYS = frozenset(
    {
        "acknowledged",
        "artifact_name",
        "closed",
        "flush_sequence",
        "option_lock_sha256",
        "readback_sha256",
        "record_count",
    }
)
_RUNTIME_OPTION_ARTIFACT_KEYS = frozenset(
    {"records", "runtime_option_lock_sha256"}
)
_RUNTIME_OPTION_RECORD_KEYS = frozenset(
    {
        "cli_flag",
        "exact_normalized_match",
        "normalization_error",
        "normalized_argument",
        "normalized_readback",
        "normalized_type",
        "option_name",
        "ordered_index",
        "raw_argument",
        "raw_readback",
        "runtime_option_lock_sha256",
    }
)
_PRELAUNCH_MAPPING_KEYS = frozenset(
    {
        "baseline_artifact_sha256",
        "baseline_state_sha256",
        "compiled_network_sha256",
        "contract_sha256",
        "mapping_bundle_sha256",
        "prelaunch_authority_sha256",
        "prelaunch_traci_trace_artifact_sha256",
        "prelaunch_traci_trace_head_sha256",
        "prelaunch_traci_trace_record_count",
        "runtime_option_artifact_sha256",
        "runtime_option_lock_sha256",
        "runtime_option_readback_sha256",
    }
)
_PAIR_LEDGER_HEADER_KEYS = frozenset(
    {
        "append_only",
        "evidence_role",
        "genesis_sha256",
        "header_sha256",
        "ledger_id",
        "ledger_scope",
        "record_type",
        "schema_version",
    }
)
_PAIR_LEDGER_ENTRY_KEYS = frozenset(
    {
        "adapter_plan_sha256",
        "arm_id",
        "connection_id",
        "entry_sha256",
        "evidence_role",
        "initial_state_bundle_sha256",
        "launch_id",
        "launch_manifest_artifact_sha256",
        "ledger_id",
        "namespace_path",
        "previous_entry_sha256",
        "process_id",
        "process_start_time_ns",
        "record_type",
        "run_id",
        "scenario_pair_id",
        "schema_version",
        "sequence",
        "session_id",
    }
)


class RunEvidenceV05Error(ValueError):
    """Evidence was incomplete, non-canonical, forged, or inconsistent."""


def canonical_json_bytes(payload: object) -> bytes:
    """Canonical UTF-8 JSON with Unicode retained and one terminal LF."""

    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha_hex(value: object, *, name: str) -> str:
    if type(value) is not str or _HEX.fullmatch(value) is None:
        raise RunEvidenceV05Error(f"{name} must be lowercase SHA-256 hexadecimal")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise RunEvidenceV05Error(f"{name} is not a canonical identifier")
    return value


def _positive_int(value: object, *, name: str) -> int:
    if type(value) is not int or value <= 0:
        raise RunEvidenceV05Error(f"{name} must be an exact positive int")
    return value


def _safe_path(value: object) -> str:
    if type(value) is not str or not value or "\\" in value or ":" in value:
        raise RunEvidenceV05Error("relative_path must use safe POSIX syntax")
    if unicodedata.normalize("NFC", value) != value:
        raise RunEvidenceV05Error("relative_path must already be NFC")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise RunEvidenceV05Error("relative_path contains an unsafe segment")
    if path.as_posix() != value or any(character.isspace() for character in value):
        raise RunEvidenceV05Error("relative_path is not canonical")
    return value


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise RunEvidenceV05Error(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise RunEvidenceV05Error(f"non-finite JSON constant is forbidden: {value}")


def _check_nfc(value: object) -> None:
    if type(value) is str:
        if unicodedata.normalize("NFC", value) != value:
            raise RunEvidenceV05Error("JSON strings must already be NFC")
    elif type(value) is list:
        for item in value:
            _check_nfc(item)
    elif type(value) is dict:
        for key, item in value.items():
            _check_nfc(key)
            _check_nfc(item)


def load_canonical_json_object(raw: bytes, *, name: str) -> dict[str, Any]:
    """Strict duplicate-key rejecting canonical JSON loader."""

    if type(raw) is not bytes or not raw:
        raise RunEvidenceV05Error(f"{name} must be non-empty exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise RunEvidenceV05Error(f"{name} must be UTF-8/LF without BOM or CR")
    if not raw.endswith(b"\n"):
        raise RunEvidenceV05Error(f"{name} must end in exactly one LF")
    try:
        text = raw.decode("utf-8", errors="strict")
        payload = json.loads(
            text,
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RunEvidenceV05Error(f"{name} is not strict JSON") from error
    if type(payload) is not dict:
        raise RunEvidenceV05Error(f"{name} root must be an exact object")
    _check_nfc(payload)
    if raw != canonical_json_bytes(payload):
        raise RunEvidenceV05Error(f"{name} is not canonical UTF-8/LF JSON")
    return payload


def _exact_keys(payload: object, expected: frozenset[str], *, name: str) -> dict:
    if type(payload) is not dict:
        raise RunEvidenceV05Error(f"{name} must be an exact object")
    actual = frozenset(payload)
    if actual != expected:
        raise RunEvidenceV05Error(
            f"{name} keys differ; missing={sorted(expected - actual)!r}, "
            f"extra={sorted(actual - expected)!r}"
        )
    return payload


def _verify_self_hash(
    payload: dict[str, Any],
    *,
    field: str,
    expected_keys: frozenset[str],
    name: str,
) -> tuple[dict[str, Any], str]:
    _exact_keys(payload, expected_keys, name=name)
    claimed = _sha_hex(payload[field], name=field)
    preimage = {key: value for key, value in payload.items() if key != field}
    if claimed != _sha(canonical_json_bytes(preimage)):
        raise RunEvidenceV05Error(f"{name} self-hash mismatch")
    return preimage, claimed


@dataclass(frozen=True, slots=True)
class ArtifactReceiptV05:
    relative_path: str
    byte_count: int
    record_count: int
    sha256: str
    durability_sequence: int
    closed: bool
    acknowledged: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "relative_path", _safe_path(self.relative_path))
        _positive_int(self.byte_count, name="byte_count")
        _positive_int(self.record_count, name="record_count")
        _sha_hex(self.sha256, name="sha256")
        _positive_int(self.durability_sequence, name="durability_sequence")
        if type(self.closed) is not bool or type(self.acknowledged) is not bool:
            raise RunEvidenceV05Error("closed and acknowledged must be exact bools")

    def assert_binds(self, raw: bytes, *, record_count: int | None = None) -> None:
        if type(raw) is not bytes or not raw:
            raise RunEvidenceV05Error("receipt target must be non-empty exact bytes")
        if not self.closed or not self.acknowledged:
            raise RunEvidenceV05Error("artifact is not closed and acknowledged")
        if self.byte_count != len(raw) or self.sha256 != _sha(raw):
            raise RunEvidenceV05Error("receipt does not bind the exact artifact bytes")
        if record_count is not None and self.record_count != record_count:
            raise RunEvidenceV05Error("receipt record_count is inconsistent")

    def payload(self) -> dict[str, object]:
        return {
            "acknowledged": self.acknowledged,
            "byte_count": self.byte_count,
            "closed": self.closed,
            "durability_sequence": self.durability_sequence,
            "record_count": self.record_count,
            "relative_path": self.relative_path,
            "sha256": self.sha256,
        }


@dataclass(frozen=True, slots=True)
class DurableArtifactV05:
    raw_bytes: bytes
    receipt: ArtifactReceiptV05

    def __post_init__(self) -> None:
        if type(self.raw_bytes) is not bytes:
            raise RunEvidenceV05Error("raw_bytes must be exact bytes")
        if type(self.receipt) is not ArtifactReceiptV05:
            raise RunEvidenceV05Error("receipt must be exact ArtifactReceiptV05")
        self.receipt.assert_binds(self.raw_bytes)

    @property
    def sha256(self) -> str:
        return self.receipt.sha256

    def binding_payload(self) -> dict[str, object]:
        return self.receipt.payload()


def _load_contract(
    artifact: DurableArtifactV05,
    *,
    expected_sha256: str,
) -> dict[str, Any]:
    raw = artifact.raw_bytes
    expected = _sha_hex(
        expected_sha256,
        name="expected demand-behaviour contract SHA",
    )
    if artifact.sha256 != expected:
        raise RunEvidenceV05Error(
            "demand-behaviour contract bytes differ from expected authority"
        )
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise RunEvidenceV05Error("contract must be strict UTF-8/LF without BOM")
    try:
        text = raw.decode("utf-8", errors="strict")
        from ruamel.yaml import YAML

        loader = YAML(typ="safe")
        loader.allow_duplicate_keys = False
        payload = loader.load(text)
    except Exception as error:
        raise RunEvidenceV05Error("contract is not strict unique-key YAML") from error
    if type(payload) is not dict:
        raise RunEvidenceV05Error("contract root must be an object")
    claimed = _sha_hex(
        payload.get("contract_payload_sha256"),
        name="contract_payload_sha256",
    )
    preimage = {
        key: value for key, value in payload.items()
        if key != "contract_payload_sha256"
    }
    if claimed != _sha(canonical_json_bytes(preimage)):
        raise RunEvidenceV05Error("contract payload self-hash mismatch")
    return payload


def _load_bundle(
    artifact: DurableArtifactV05,
    contract: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], str]:
    payload = load_canonical_json_object(
        artifact.raw_bytes,
        name="demand_route_bundle.json",
    )
    specification = contract["bundle_contract"]
    preimage_keys = frozenset(specification["preimage_exact_keys"])
    field = specification["digest_field"]
    preimage, claimed = _verify_self_hash(
        payload,
        field=field,
        expected_keys=frozenset({*preimage_keys, field}),
        name="demand_route_bundle.json",
    )
    if payload["bundle_schema_version"] != specification["schema_version"]:
        raise RunEvidenceV05Error("demand bundle schema differs from contract")
    if type(payload["seed"]) is not int or payload["seed"] <= 0:
        raise RunEvidenceV05Error("demand bundle seed must be a positive int")
    if type(payload["profile_id"]) is not str:
        raise RunEvidenceV05Error("demand bundle profile_id must be exact str")
    golden = {
        (row["profile_id"], row["seed"]): row[field]
        for row in specification["golden_bundle_digests"]
    }
    if golden.get((payload["profile_id"], payload["seed"])) != claimed:
        raise RunEvidenceV05Error("demand bundle is not a frozen golden bundle")
    return payload, preimage, claimed

def _load_tls_plan(
    artifact: DurableArtifactV05,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    payload = load_canonical_json_object(artifact.raw_bytes, name="tls_plan.json")
    preimage, claimed = _verify_self_hash(
        payload,
        field="tls_plan_sha256",
        expected_keys=_TLS_KEYS,
        name="tls_plan.json",
    )
    if payload["schema_version"] != "T2-TLS-PLAN-v0.5.0":
        raise RunEvidenceV05Error("TLS plan schema is not frozen")
    plan_id = _identifier(payload["tls_plan_id"], name="tls_plan_id")
    if plan_id not in TLS_PROGRAM_IDS:
        raise RunEvidenceV05Error("TLS plan selects an unknown program")
    active = payload["active_program_by_tls"]
    programs = payload["program_records"]
    if type(active) is not list or type(programs) is not list:
        raise RunEvidenceV05Error("TLS active programs and records must be arrays")
    expected_active = [
        {"program_id": plan_id, "tls_id": tls_id}
        for tls_id in TLS_IDS
    ]
    if active != expected_active:
        raise RunEvidenceV05Error("TLS plan must select one exact program for all four TLS")
    program_keys = frozenset(
        {"offset_seconds_decimal", "phase_records", "program_id", "tls_id"}
    )
    phase_keys = frozenset(
        {"duration_seconds_decimal", "name", "phase_index", "state"}
    )
    phase_spec = (
        ("28.00", "GGr", "CORRIDOR_GREEN"),
        ("3.00", "yyr", "CORRIDOR_YELLOW"),
        ("2.00", "rrr", "ALL_RED_1"),
        ("22.00", "rrG", "CONNECTOR_GREEN"),
        ("3.00", "rry", "CONNECTOR_YELLOW"),
        ("2.00", "rrr", "ALL_RED_2"),
    )
    expected_phases = [
        {
            "duration_seconds_decimal": duration,
            "name": phase_name,
            "phase_index": index,
            "state": state,
        }
        for index, (duration, state, phase_name) in enumerate(phase_spec)
    ]
    staggered_offsets = {
        "L1": "15.00",
        "L2": "45.00",
        "U1": "0.00",
        "U2": "30.00",
    }
    observed: list[tuple[str, str]] = []
    for record in programs:
        _exact_keys(record, program_keys, name="TLS program record")
        tls_id = record["tls_id"]
        program_id = record["program_id"]
        observed.append((tls_id, program_id))
        if tls_id not in TLS_IDS or program_id not in TLS_PROGRAM_IDS:
            raise RunEvidenceV05Error("TLS program record has an unknown identifier")
        expected_offset = (
            "0.00"
            if program_id == "OFFSET_0"
            else staggered_offsets[tls_id]
        )
        if record["offset_seconds_decimal"] != expected_offset:
            raise RunEvidenceV05Error("TLS program offset differs from frozen plan")
        phases = record["phase_records"]
        if phases != expected_phases:
            raise RunEvidenceV05Error("TLS program phases or states drifted")
        for index, phase in enumerate(phases):
            _exact_keys(phase, phase_keys, name="TLS phase record")
            if phase["phase_index"] != index:
                raise RunEvidenceV05Error("TLS phase indices must be contiguous")
            if any(
                type(phase[key]) is not str
                for key in ("duration_seconds_decimal", "name", "state")
            ):
                raise RunEvidenceV05Error("TLS duration, name, and state must be strings")
    expected_programs = [
        (tls_id, program_id)
        for tls_id in TLS_IDS
        for program_id in TLS_PROGRAM_IDS
    ]
    if observed != expected_programs:
        raise RunEvidenceV05Error(
            "TLS plan must retain two ordered programs for each of four TLS"
        )
    active_records = [
        record for record in programs if record["program_id"] == plan_id
    ]
    initial_preimage = {
        "active_program_by_tls": active,
        "active_program_records": active_records,
    }
    initial_hash = _sha(canonical_json_bytes(initial_preimage))
    if payload["tls_initial_state_sha256"] != initial_hash:
        raise RunEvidenceV05Error("TLS initial state does not prove active programs")
    return payload, preimage, claimed


def _load_schedule(
    artifact: DurableArtifactV05,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    payload = load_canonical_json_object(
        artifact.raw_bytes,
        name="latent_event_schedule.json",
    )
    preimage, claimed = _verify_self_hash(
        payload,
        field="latent_event_schedule_sha256",
        expected_keys=_SCHEDULE_KEYS,
        name="latent_event_schedule.json",
    )
    if payload["schema_version"] != "T2-LATENT-EVENT-SCHEDULE-v0.5.0":
        raise RunEvidenceV05Error("latent schedule schema is not frozen")
    if payload["boundary_times_ms"] != list(SIX_BOUNDARY_TIMES_MS):
        raise RunEvidenceV05Error("latent schedule must retain exactly six boundaries")
    named = (
        ("event_onset_ms", 0),
        ("impairment_end_ms", 1),
        ("recovery_e50_ms", 2),
        ("recovery_e75_ms", 3),
        ("recovery_end_ms", 4),
        ("campaign_end_ms", 5),
    )
    if any(payload[name] != SIX_BOUNDARY_TIMES_MS[index] for name, index in named):
        raise RunEvidenceV05Error("named latent boundaries disagree with the six-vector")
    return payload, preimage, claimed


def _load_initial_state(artifact: DurableArtifactV05) -> dict[str, Any]:
    payload = _exact_keys(
        load_canonical_json_object(
            artifact.raw_bytes,
            name="initial_state_record.json",
        ),
        _INITIAL_KEYS,
        name="initial_state_record.json",
    )
    if payload["simulation_time_ms"] != 0:
        raise RunEvidenceV05Error("initial state must be captured at zero milliseconds")
    if payload["registered_vehicle_ids"] != []:
        raise RunEvidenceV05Error("initial state must precede all vehicle registration")
    _sha_hex(payload["lane_baseline_state_sha256"], name="lane baseline state")
    _sha_hex(payload["tls_initial_state_sha256"], name="TLS initial state")
    return payload


def _load_mapping(artifact: DurableArtifactV05) -> dict[str, Any]:
    payload = _exact_keys(
        load_canonical_json_object(
            artifact.raw_bytes,
            name="baseline_state_binding.json",
        ),
        _MAPPING_KEYS,
        name="baseline_state_binding.json",
    )
    cardinalities = {
        "derived_via_to_affected_lane_pairs": 3,
        "event_lane_baseline_records": 2,
        "road_lane_model_to_sumo_mapping_records": 40,
        "verified_full_12_movement_via_records": 12,
    }
    for field, count in cardinalities.items():
        if type(payload[field]) is not list or len(payload[field]) != count:
            raise RunEvidenceV05Error(
                f"mapping field {field} must contain exactly {count} records"
            )
    lane_ids = [
        row.get("lane_id")
        for row in payload["event_lane_baseline_records"]
        if type(row) is dict
    ]
    if lane_ids != ["u_c_0", "u_c_1"]:
        raise RunEvidenceV05Error("mapping baseline must contain exact event lanes")
    mapping = {key: payload[key] for key in _MAPPING_PREIMAGE_KEYS}
    baseline = {
        **mapping,
        "event_lane_baseline_records": payload["event_lane_baseline_records"],
    }
    if payload["mapping_bundle_sha256"] != _sha(canonical_json_bytes(mapping)):
        raise RunEvidenceV05Error("mapping bundle semantic self-hash mismatch")
    if payload["baseline_state_sha256"] != _sha(canonical_json_bytes(baseline)):
        raise RunEvidenceV05Error("baseline state semantic self-hash mismatch")
    _sha_hex(payload["compiled_network_sha256"], name="compiled network SHA")
    return payload


def _load_environment(artifact: DurableArtifactV05) -> dict[str, Any]:
    payload = load_canonical_json_object(
        artifact.raw_bytes,
        name="environment.json",
    )
    commit = payload.get("source_commit")
    if type(commit) is not str or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise RunEvidenceV05Error("environment must bind a lowercase source_commit")
    return payload


def _prelaunch_trace_head(
    artifact: DurableArtifactV05,
    *,
    genesis_sha256: str,
) -> tuple[int, str]:
    raw = artifact.raw_bytes
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise RunEvidenceV05Error("prelaunch trace must be UTF-8/LF without BOM")
    lines = raw.splitlines(keepends=True)
    if not lines or any(not line.endswith(b"\n") for line in lines):
        raise RunEvidenceV05Error("prelaunch trace has invalid LF framing")
    keys = frozenset(
        {
            "canonical_payload_json",
            "execution_trace_schema",
            "normalized_time_ms",
            "previous_record_sha256",
            "record_sha256",
            "record_type",
            "template_operation_id",
            "trace_sequence",
        }
    )
    previous = genesis_sha256
    intent_operation_id: str | None = None
    for sequence, line in enumerate(lines):
        payload = _exact_keys(
            load_canonical_json_object(line, name=f"prelaunch line {sequence}"),
            keys,
            name=f"prelaunch line {sequence}",
        )
        if (
            payload["trace_sequence"] != sequence
            or payload["previous_record_sha256"] != previous
        ):
            raise RunEvidenceV05Error("prelaunch trace hash chain is discontinuous")
        expected_type = "CALL_INTENT" if sequence % 2 == 0 else "CALL_RECEIPT"
        if payload["record_type"] != expected_type:
            raise RunEvidenceV05Error("prelaunch intent/receipt order drifted")
        if sequence % 2 == 0:
            intent_operation_id = payload["template_operation_id"]
        elif payload["template_operation_id"] != intent_operation_id:
            raise RunEvidenceV05Error("prelaunch receipt does not bind its intent")
        claimed = _sha_hex(payload["record_sha256"], name="record_sha256")
        preimage = {
            key: value for key, value in payload.items()
            if key != "record_sha256"
        }
        hash_bytes = (
            json.dumps(
                preimage,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("ascii")
        if claimed != _sha(hash_bytes):
            raise RunEvidenceV05Error("prelaunch trace record self-hash mismatch")
        previous = claimed
    if len(lines) != 30:
        raise RunEvidenceV05Error("prelaunch trace must contain exactly 30 records")
    artifact.receipt.assert_binds(raw, record_count=len(lines))
    return len(lines), previous


def _gate_snapshot(contract: dict[str, Any]) -> dict[str, object]:
    implementation = contract["reference_implementation"]
    policy = contract["authority"]["execution_location_policy"]
    expected_policy = {
        "local_SUMO_traffic_runs": "FORBIDDEN",
        "local_simulationStep_calls": "FORBIDDEN",
        "owner_constraint": (
            "all_road_traffic_experiments_execute_on_servers_only"
        ),
    }
    if any(policy.get(key) != value for key, value in expected_policy.items()):
        raise RunEvidenceV05Error("server-only execution policy drifted")
    micro = contract["sumo_api_micro_gates"]
    tls_gate = contract["paired_arm_identity"][
        "tls_active_program_hard_gate"
    ]
    initialization = tls_gate["active_program_initialization"]
    compiled_plan = tls_gate["compiled_tls_plan_file"]
    if (
        tls_gate.get("gate_id") != "T2-TLS-SV01"
        or tls_gate.get("required_before_first_simulation_step") is not True
        or compiled_plan.get("complete_plan_bytes_retained") is not True
        or initialization.get("setup_receipt_required") is not True
        or initialization.get("active_program_readback_receipt_required")
        is not True
    ):
        raise RunEvidenceV05Error("TLS active-program hard gate is incomplete")
    rows = micro["gates"]
    if type(rows) is not list:
        raise RunEvidenceV05Error("contract micro gates must be an array")
    observed: dict[str, str] = {}
    for row in rows:
        gate_id = row.get("gate_id")
        if gate_id in observed:
            raise RunEvidenceV05Error(f"duplicate demand gate: {gate_id!r}")
        observed[gate_id] = row.get("status", "NOT_RUN")
    gate_ids = tuple(f"DB-SV{index:02d}" for index in range(1, 14))
    if set(observed) != set(gate_ids):
        raise RunEvidenceV05Error(
            "contract must contain exactly DB-SV01 through DB-SV13"
        )
    return {
        "contract_status": contract["status"],
        "execution_location_policy": policy,
        "gate_decision": contract["gate_decision"],
        "generator_source_sha256": implementation[
            "campaign_generator_source_sha256"
        ],
        "generator_status": implementation["campaign_generator_status"],
        "micro_gate_execution_location": micro["execution_location"],
        "micro_gate_status": micro["status"],
        "micro_gates": [
            {"gate_id": gate_id, "status": observed[gate_id]}
            for gate_id in gate_ids
        ],
        "tls_plan_activation_gate": {
            "active_program_readback_receipt_required": (
                initialization["active_program_readback_receipt_required"]
            ),
            "complete_plan_bytes_retained": compiled_plan[
                "complete_plan_bytes_retained"
            ],
            "execution_location": tls_gate["execution_location"],
            "gate_id": tls_gate["gate_id"],
            "required_before_first_simulation_step": tls_gate[
                "required_before_first_simulation_step"
            ],
            "setup_receipt_required": initialization[
                "setup_receipt_required"
            ],
            "status": tls_gate["status"],
        },
    }

@dataclass(frozen=True, slots=True)
class SharedPairedInputAuthority:
    demand_behaviour_contract: DurableArtifactV05
    structural_contract: DurableArtifactV05
    demand_route_bundle: DurableArtifactV05
    route_file: DurableArtifactV05
    sumo_config: DurableArtifactV05
    compiled_network: DurableArtifactV05
    environment: DurableArtifactV05
    runtime_option_lock: DurableArtifactV05
    runtime_option_readback: DurableArtifactV05
    prelaunch_trace: DurableArtifactV05
    mapping_baseline_bundle: DurableArtifactV05
    tls_plan: DurableArtifactV05
    latent_event_schedule: DurableArtifactV05
    initial_state_record: DurableArtifactV05
    expected_demand_contract_sha256: str
    behavior_id: str
    severity_id: str

    def __post_init__(self) -> None:
        for name in _COMPONENT_NAMES:
            if type(getattr(self, name)) is not DurableArtifactV05:
                raise RunEvidenceV05Error(
                    f"{name} must be exact DurableArtifactV05"
                )
        paths = [
            getattr(self, name).receipt.relative_path
            for name in _COMPONENT_NAMES
        ]
        if len(paths) != len(set(paths)):
            raise RunEvidenceV05Error("shared artifact paths must be unique")
        expected_contract = _sha_hex(
            self.expected_demand_contract_sha256,
            name="expected_demand_contract_sha256",
        )
        object.__setattr__(
            self,
            "expected_demand_contract_sha256",
            expected_contract,
        )
        _identifier(self.behavior_id, name="behavior_id")
        _identifier(self.severity_id, name="severity_id")
        contract = self.contract_payload
        bundle, _, _ = _load_bundle(self.demand_route_bundle, contract)
        behaviours = bundle["behaviour_records"]
        if type(behaviours) is not dict or self.behavior_id not in behaviours:
            raise RunEvidenceV05Error("behavior_id is absent from complete bundle")
        severity_map = contract["behaviours"]["B1"][
            "severity_specific_route_map"
        ]
        if self.severity_id not in severity_map:
            raise RunEvidenceV05Error("severity_id is absent from final contract")
        tls, _, _ = _load_tls_plan(self.tls_plan)
        _load_schedule(self.latent_event_schedule)
        initial = _load_initial_state(self.initial_state_record)
        mapping = _load_mapping(self.mapping_baseline_bundle)
        if mapping["compiled_network_sha256"] != self.compiled_network.sha256:
            raise RunEvidenceV05Error("mapping does not bind compiled network bytes")
        if (
            initial["lane_baseline_state_sha256"]
            != mapping["baseline_state_sha256"]
        ):
            raise RunEvidenceV05Error("initial state does not bind lane baseline")
        if (
            initial["tls_initial_state_sha256"]
            != tls["tls_initial_state_sha256"]
        ):
            raise RunEvidenceV05Error(
                "initial state does not prove the four active TLS programs"
            )
        _load_environment(self.environment)
        load_canonical_json_object(
            self.runtime_option_lock.raw_bytes,
            name="runtime_option_lock.json",
        )
        load_canonical_json_object(
            self.runtime_option_readback.raw_bytes,
            name="runtime_option_readback.json",
        )
        _prelaunch_trace_head(
            self.prelaunch_trace,
            genesis_sha256=self.structural_contract.sha256,
        )

    @property
    def contract_payload(self) -> dict[str, Any]:
        return _load_contract(
            self.demand_behaviour_contract,
            expected_sha256=self.expected_demand_contract_sha256,
        )

    @property
    def bundle_payload(self) -> dict[str, Any]:
        return _load_bundle(
            self.demand_route_bundle,
            self.contract_payload,
        )[0]

    @property
    def demand_profile_id(self) -> str:
        return self.bundle_payload["profile_id"]

    @property
    def seed(self) -> int:
        return self.bundle_payload["seed"]

    @property
    def tls_plan_id(self) -> str:
        return _load_tls_plan(self.tls_plan)[0]["tls_plan_id"]

    @property
    def paired_input_identity(self) -> dict[str, object]:
        _, bundle_preimage, _ = _load_bundle(
            self.demand_route_bundle,
            self.contract_payload,
        )
        _, schedule_preimage, _ = _load_schedule(self.latent_event_schedule)
        identity = {
            "demand_profile_id": self.demand_profile_id,
            "demand_route_bundle_preimage": bundle_preimage,
            "initial_state_record": _load_initial_state(
                self.initial_state_record
            ),
            "latent_event_schedule": schedule_preimage,
            "seed": self.seed,
            "selected_behaviour_id": self.behavior_id,
            "severity_id": self.severity_id,
            "tls_plan_id": self.tls_plan_id,
        }
        expected = set(
            self.contract_payload["paired_arm_identity"][
                "identity_preimage_exact_keys"
            ]
        )
        if set(identity) != expected:
            raise RunEvidenceV05Error("paired identity keys differ from contract")
        return identity

    @property
    def paired_input_identity_sha256(self) -> str:
        return _sha(canonical_json_bytes(self.paired_input_identity))

    @property
    def scenario_pair_id(self) -> str:
        return f"t2pair-{self.paired_input_identity_sha256[:24]}"

    def payload_without_self_hash(self) -> dict[str, object]:
        bundle, _, bundle_hash = _load_bundle(
            self.demand_route_bundle,
            self.contract_payload,
        )
        return {
            "behavior_id": self.behavior_id,
            "component_artifacts": {
                name: getattr(self, name).binding_payload()
                for name in _COMPONENT_NAMES
            },
            "contract_gate_snapshot": _gate_snapshot(self.contract_payload),
            "demand_behaviour_contract_sha256": (
                self.demand_behaviour_contract.sha256
            ),
            "demand_profile_id": self.demand_profile_id,
            "demand_route_bundle": bundle,
            "demand_route_bundle_sha256": bundle_hash,
            "paired_input_identity": self.paired_input_identity,
            "paired_input_identity_sha256": (
                self.paired_input_identity_sha256
            ),
            "scenario_pair_id": self.scenario_pair_id,
            "schema_version": SHARED_INPUT_SCHEMA_VERSION,
            "seed": self.seed,
            "severity_id": self.severity_id,
            "tls_plan_id": self.tls_plan_id,
        }

    @property
    def shared_input_authority_sha256(self) -> str:
        return _sha(canonical_json_bytes(self.payload_without_self_hash()))

    def artifact_payload(self) -> dict[str, object]:
        return {
            **self.payload_without_self_hash(),
            "shared_input_authority_sha256": (
                self.shared_input_authority_sha256
            ),
        }

    def canonical_json_bytes(self) -> bytes:
        return canonical_json_bytes(self.artifact_payload())


@dataclass(frozen=True, slots=True)
class VerifiedSharedPairedInputAuthority:
    authority: SharedPairedInputAuthority
    artifact_bytes: bytes
    durable_receipt: ArtifactReceiptV05

    def __post_init__(self) -> None:
        if type(self.authority) is not SharedPairedInputAuthority:
            raise RunEvidenceV05Error("shared authority has wrong exact type")
        if self.artifact_bytes != self.authority.canonical_json_bytes():
            raise RunEvidenceV05Error("shared bytes differ from authority")
        if type(self.durable_receipt) is not ArtifactReceiptV05:
            raise RunEvidenceV05Error("shared receipt has wrong exact type")
        if self.durable_receipt.relative_path != SHARED_AUTHORITY_PATH:
            raise RunEvidenceV05Error("shared authority path is not frozen")
        self.durable_receipt.assert_binds(self.artifact_bytes, record_count=1)
        latest = max(
            getattr(self.authority, name).receipt.durability_sequence
            for name in _COMPONENT_NAMES
        )
        if self.durable_receipt.durability_sequence <= latest:
            raise RunEvidenceV05Error(
                "shared authority was not durable after all components"
            )

    @property
    def artifact_sha256(self) -> str:
        return self.durable_receipt.sha256


def _verify_assembled_shared_paired_input_authority_bytes(
    raw: bytes,
    *,
    durable_receipt: ArtifactReceiptV05,
    component_artifacts: dict[str, DurableArtifactV05],
    expected_demand_contract_sha256: str,
) -> VerifiedSharedPairedInputAuthority:
    payload = _exact_keys(
        load_canonical_json_object(raw, name=SHARED_AUTHORITY_PATH),
        _SHARED_KEYS,
        name=SHARED_AUTHORITY_PATH,
    )
    _verify_self_hash(
        payload,
        field="shared_input_authority_sha256",
        expected_keys=_SHARED_KEYS,
        name=SHARED_AUTHORITY_PATH,
    )
    if type(component_artifacts) is not dict:
        raise RunEvidenceV05Error("component_artifacts must be an exact dict")
    if set(component_artifacts) != set(_COMPONENT_NAMES):
        raise RunEvidenceV05Error("component_artifacts set is incomplete or extra")
    authority = SharedPairedInputAuthority(
        **component_artifacts,
        expected_demand_contract_sha256=(
            expected_demand_contract_sha256
        ),
        behavior_id=payload["behavior_id"],
        severity_id=payload["severity_id"],
    )
    if raw != authority.canonical_json_bytes():
        raise RunEvidenceV05Error(
            "shared authority does not bind supplied component bytes"
        )
    return VerifiedSharedPairedInputAuthority(
        authority,
        raw,
        durable_receipt,
    )

def _load_adapter_plan(artifact: DurableArtifactV05) -> dict[str, Any]:
    payload = load_canonical_json_object(
        artifact.raw_bytes,
        name="adapter_plan_template.json",
    )
    _verify_self_hash(
        payload,
        field="adapter_plan_template_sha256",
        expected_keys=_ADAPTER_KEYS,
        name="adapter_plan_template.json",
    )
    return payload


@dataclass(frozen=True, slots=True)
class ArmLaunchEvidenceV05:
    """One durable launch bound to shared bytes and one arm-specific plan."""

    shared: VerifiedSharedPairedInputAuthority
    launch: VerifiedLaunchManifest
    adapter_plan: DurableArtifactV05

    def __post_init__(self) -> None:
        if type(self.shared) is not VerifiedSharedPairedInputAuthority:
            raise RunEvidenceV05Error("shared evidence has wrong exact type")
        if type(self.launch) is not VerifiedLaunchManifest:
            raise RunEvidenceV05Error("launch must be exact VerifiedLaunchManifest")
        if type(self.adapter_plan) is not DurableArtifactV05:
            raise RunEvidenceV05Error("adapter_plan has wrong exact type")
        common = self.shared.authority
        manifest = self.launch.manifest
        plan = _load_adapter_plan(self.adapter_plan)
        mapping = _load_mapping(common.mapping_baseline_bundle)
        environment = _load_environment(common.environment)
        trace_count, trace_head = _prelaunch_trace_head(
            common.prelaunch_trace,
            genesis_sha256=common.structural_contract.sha256,
        )
        expected = {
            "adapter_plan_template_sha256": (
                plan["adapter_plan_template_sha256"]
            ),
            "arm_id": plan["arm_id"],
            "baseline_state_sha256": mapping["baseline_state_sha256"],
            "compiled_network_sha256": common.compiled_network.sha256,
            "config_sha256": common.sumo_config.sha256,
            "contract_sha256": common.structural_contract.sha256,
            "environment_sha256": common.environment.sha256,
            "execution_trace_schema": plan["execution_trace_schema"],
            "expected_lane_states_sha256": (
                plan["expected_lane_states_sha256"]
            ),
            "mapping_bundle_sha256": mapping["mapping_bundle_sha256"],
            "plan_template_schema": plan["plan_template_schema"],
            "prelaunch_traci_trace_head_sha256": trace_head,
            "prelaunch_traci_trace_record_count": trace_count,
            "route_sha256": common.route_file.sha256,
            "runtime_option_lock_sha256": (
                common.runtime_option_lock.sha256
            ),
            "runtime_option_readback_sha256": (
                common.runtime_option_readback.sha256
            ),
            "scenario_pair_id": common.scenario_pair_id,
            "seed": common.seed,
            "severity_id": common.severity_id,
            "source_commit": environment["source_commit"],
        }
        for field, value in expected.items():
            if getattr(manifest, field) != value:
                raise RunEvidenceV05Error(
                    f"launch field {field} differs from durable authority"
                )
        plan_bindings = {
            "arm_id": manifest.arm_id,
            "baseline_state_sha256": manifest.baseline_state_sha256,
            "contract_sha256": manifest.contract_sha256,
            "expected_lane_states_sha256": (
                manifest.expected_lane_states_sha256
            ),
            "mapping_bundle_sha256": manifest.mapping_bundle_sha256,
            "prelaunch_traci_trace_head_sha256": (
                manifest.prelaunch_traci_trace_head_sha256
            ),
            "prelaunch_traci_trace_record_count": (
                manifest.prelaunch_traci_trace_record_count
            ),
            "runtime_option_lock_sha256": (
                manifest.runtime_option_lock_sha256
            ),
            "runtime_option_readback_sha256": (
                manifest.runtime_option_readback_sha256
            ),
            "severity_id": manifest.severity_id,
        }
        if any(plan[key] != value for key, value in plan_bindings.items()):
            raise RunEvidenceV05Error(
                "adapter plan differs from launch or shared prelaunch evidence"
            )

    @property
    def arm_id(self) -> str:
        return self.launch.manifest.arm_id

    @property
    def arm_execution_identity(self) -> str:
        preimage = {
            "adapter_plan_artifact_sha256": self.adapter_plan.sha256,
            "adapter_plan_template_sha256": (
                self.launch.manifest.adapter_plan_template_sha256
            ),
            "arm_id": self.arm_id,
            "launch_manifest_artifact_sha256": self.launch.artifact_sha256,
            "launch_manifest_sha256": (
                self.launch.manifest.launch_manifest_sha256
            ),
            "paired_input_identity_sha256": (
                self.shared.authority.paired_input_identity_sha256
            ),
        }
        return _sha(canonical_json_bytes(preimage))

    def attestation_record(self) -> dict[str, str]:
        return {
            "adapter_plan_artifact_sha256": self.adapter_plan.sha256,
            "adapter_plan_template_sha256": (
                self.launch.manifest.adapter_plan_template_sha256
            ),
            "arm_execution_identity": self.arm_execution_identity,
            "arm_id": self.arm_id,
            "launch_manifest_artifact_sha256": self.launch.artifact_sha256,
            "launch_manifest_sha256": (
                self.launch.manifest.launch_manifest_sha256
            ),
        }


def _common_input_bytes_equal(
    left: VerifiedSharedPairedInputAuthority,
    right: VerifiedSharedPairedInputAuthority,
) -> bool:
    if (
        left.artifact_bytes != right.artifact_bytes
        or left.artifact_sha256 != right.artifact_sha256
    ):
        return False
    return all(
        (
            getattr(left.authority, name).raw_bytes
            == getattr(right.authority, name).raw_bytes
            and getattr(left.authority, name).sha256
            == getattr(right.authority, name).sha256
        )
        for name in _COMPONENT_NAMES
    )


@dataclass(frozen=True, slots=True)
class PairPrelaunchAttestation:
    """Exact EVENT/NO_EVENT pair evidence, still incapable of stepping SUMO."""

    arms: tuple[ArmLaunchEvidenceV05, ArmLaunchEvidenceV05]

    def __post_init__(self) -> None:
        if type(self.arms) is not tuple or len(self.arms) != 2:
            raise RunEvidenceV05Error("attestation requires exactly two arms")
        if any(type(item) is not ArmLaunchEvidenceV05 for item in self.arms):
            raise RunEvidenceV05Error("attestation arm has wrong exact type")
        by_arm = {item.arm_id: item for item in self.arms}
        if set(by_arm) != set(ALLOWED_ARM_IDS) or len(by_arm) != 2:
            raise RunEvidenceV05Error(
                "attestation requires exactly EVENT and NO_EVENT"
            )
        event = by_arm["EVENT"]
        no_event = by_arm["NO_EVENT"]
        if not _common_input_bytes_equal(event.shared, no_event.shared):
            raise RunEvidenceV05Error(
                "paired arms do not have byte-identical common inputs"
            )
        if (
            event.adapter_plan.raw_bytes == no_event.adapter_plan.raw_bytes
            or event.arm_execution_identity == no_event.arm_execution_identity
        ):
            raise RunEvidenceV05Error(
                "EVENT and NO_EVENT must have distinct arm execution identities"
            )
        object.__setattr__(self, "arms", (event, no_event))

    @property
    def shared(self) -> VerifiedSharedPairedInputAuthority:
        return self.arms[0].shared

    def payload_without_self_hash(self) -> dict[str, object]:
        return {
            "arm_records": [
                arm.attestation_record()
                for arm in self.arms
            ],
            "attested_before_any_first_step": True,
            "common_input_artifact_sha256": self.shared.artifact_sha256,
            "common_input_bytes_sha256": _sha(self.shared.artifact_bytes),
            "paired_input_identity_sha256": (
                self.shared.authority.paired_input_identity_sha256
            ),
            "scenario_pair_id": self.shared.authority.scenario_pair_id,
            "schema_version": PAIR_ATTESTATION_SCHEMA_VERSION,
        }

    @property
    def pair_prelaunch_attestation_sha256(self) -> str:
        return _sha(canonical_json_bytes(self.payload_without_self_hash()))

    def artifact_payload(self) -> dict[str, object]:
        return {
            **self.payload_without_self_hash(),
            "pair_prelaunch_attestation_sha256": (
                self.pair_prelaunch_attestation_sha256
            ),
        }

    def canonical_json_bytes(self) -> bytes:
        return canonical_json_bytes(self.artifact_payload())


@dataclass(frozen=True, slots=True)
class VerifiedPairPrelaunchAttestation:
    attestation: PairPrelaunchAttestation
    artifact_bytes: bytes
    durable_receipt: ArtifactReceiptV05

    def __post_init__(self) -> None:
        if type(self.attestation) is not PairPrelaunchAttestation:
            raise RunEvidenceV05Error("attestation has wrong exact type")
        if self.artifact_bytes != self.attestation.canonical_json_bytes():
            raise RunEvidenceV05Error("attestation bytes differ from authority")
        if type(self.durable_receipt) is not ArtifactReceiptV05:
            raise RunEvidenceV05Error("attestation receipt has wrong exact type")
        if self.durable_receipt.relative_path != PAIR_ATTESTATION_PATH:
            raise RunEvidenceV05Error("attestation path is not frozen")
        self.durable_receipt.assert_binds(self.artifact_bytes, record_count=1)
        latest = max(
            self.attestation.shared.durable_receipt.durability_sequence,
            *(
                arm.adapter_plan.receipt.durability_sequence
                for arm in self.attestation.arms
            ),
            *(
                arm.launch.durable_receipt.flush_sequence
                for arm in self.attestation.arms
            ),
        )
        if self.durable_receipt.durability_sequence <= latest:
            raise RunEvidenceV05Error(
                "attestation was not durable after both launches and plans"
            )

    @property
    def artifact_sha256(self) -> str:
        return self.durable_receipt.sha256


def _verify_assembled_pair_prelaunch_attestation_bytes(
    raw: bytes,
    *,
    durable_receipt: ArtifactReceiptV05,
    arms: tuple[ArmLaunchEvidenceV05, ArmLaunchEvidenceV05],
) -> VerifiedPairPrelaunchAttestation:
    payload = _exact_keys(
        load_canonical_json_object(raw, name=PAIR_ATTESTATION_PATH),
        _ATTESTATION_KEYS,
        name=PAIR_ATTESTATION_PATH,
    )
    _verify_self_hash(
        payload,
        field="pair_prelaunch_attestation_sha256",
        expected_keys=_ATTESTATION_KEYS,
        name=PAIR_ATTESTATION_PATH,
    )
    attestation = PairPrelaunchAttestation(arms)
    if raw != attestation.canonical_json_bytes():
        raise RunEvidenceV05Error(
            "attestation does not bind supplied EVENT and NO_EVENT launches"
        )
    return VerifiedPairPrelaunchAttestation(
        attestation,
        raw,
        durable_receipt,
    )


def _bounded_exact_raw(
    value: object,
    *,
    name: str,
    maximum: int = MAX_PAIR_EMBEDDED_RAW_BYTES,
) -> bytes:
    if type(value) is not bytes or not value:
        raise RunEvidenceV05Error(f"{name} must be non-empty exact bytes")
    if len(value) > maximum:
        raise RunEvidenceV05Error(f"{name} exceeds its byte resource limit")
    return value


def _decode_embedded_raw(value: object, *, name: str) -> bytes:
    if type(value) is not str or not value:
        raise RunEvidenceV05Error(f"{name} must be non-empty canonical base64")
    maximum_text = ((MAX_PAIR_EMBEDDED_RAW_BYTES + 2) // 3) * 4
    if len(value) > maximum_text:
        raise RunEvidenceV05Error(f"{name} exceeds its base64 resource limit")
    try:
        encoded = value.encode("ascii", errors="strict")
        raw = base64.b64decode(encoded, validate=True)
    except (UnicodeError, ValueError, binascii.Error) as error:
        raise RunEvidenceV05Error(f"{name} is not strict base64") from error
    _bounded_exact_raw(raw, name=name)
    if base64.b64encode(raw) != encoded:
        raise RunEvidenceV05Error(f"{name} is not canonical base64")
    return raw


def _raw_from_octets(value: object, *, name: str) -> bytes:
    if type(value) is not list or not value:
        raise RunEvidenceV05Error(f"{name} must be a non-empty exact octet array")
    if len(value) > MAX_PAIR_EMBEDDED_RAW_BYTES:
        raise RunEvidenceV05Error(f"{name} exceeds its byte resource limit")
    if any(type(item) is not int or not 0 <= item <= 255 for item in value):
        raise RunEvidenceV05Error(f"{name} contains a non-octet")
    try:
        return bytes(value)
    except (MemoryError, OverflowError, ValueError) as error:
        raise RunEvidenceV05Error(f"{name} cannot be materialized") from error


def _verify_any_self_hash(
    payload: dict[str, Any],
    *,
    field: str,
    name: str,
) -> None:
    if field not in payload:
        raise RunEvidenceV05Error(f"{name} lacks {field}")
    _verify_self_hash(
        payload,
        field=field,
        expected_keys=frozenset(payload),
        name=name,
    )


def _load_prelaunch_mapping_raw(raw: bytes) -> dict[str, Any]:
    payload = _exact_keys(
        load_canonical_json_object(raw, name="prelaunch mapping authority"),
        _PRELAUNCH_MAPPING_KEYS,
        name="prelaunch mapping authority",
    )
    _verify_self_hash(
        payload,
        field="prelaunch_authority_sha256",
        expected_keys=_PRELAUNCH_MAPPING_KEYS,
        name="prelaunch mapping authority",
    )
    for field in (
        "baseline_artifact_sha256",
        "baseline_state_sha256",
        "compiled_network_sha256",
        "contract_sha256",
        "mapping_bundle_sha256",
        "prelaunch_traci_trace_artifact_sha256",
        "prelaunch_traci_trace_head_sha256",
        "runtime_option_artifact_sha256",
        "runtime_option_lock_sha256",
        "runtime_option_readback_sha256",
    ):
        _sha_hex(payload[field], name=field)
    _positive_int(
        payload["prelaunch_traci_trace_record_count"],
        name="prelaunch_traci_trace_record_count",
    )
    return payload


def _load_prelaunch_artifact_receipt(
    value: object,
    *,
    name: str,
) -> PrelaunchArtifactReceipt:
    row = _exact_keys(
        value,
        _PRELAUNCH_ARTIFACT_RECEIPT_KEYS,
        name=name,
    )
    try:
        return PrelaunchArtifactReceipt(
            row["artifact_name"],
            row["relative_path"],
            row["byte_count"],
            row["record_count"],
            row["sha256"],
            row["acknowledged"],
            row["closed"],
        )
    except (TypeError, ValueError) as error:
        raise RunEvidenceV05Error(f"{name} differs") from error


def _load_runtime_option_evidence_raw(
    raw: bytes,
    *,
    flush_receipt_value: object,
) -> object:
    payload = _exact_keys(
        load_canonical_json_object(raw, name="runtime-option artifact"),
        _RUNTIME_OPTION_ARTIFACT_KEYS,
        name="runtime-option artifact",
    )
    rows = payload["records"]
    if type(rows) is not list or len(rows) != len(FROZEN_RUNTIME_OPTIONS):
        raise RunEvidenceV05Error("runtime-option record count differs")
    rebuilt = []
    try:
        for index, (row_value, spec) in enumerate(
            zip(rows, FROZEN_RUNTIME_OPTIONS, strict=True),
            start=1,
        ):
            row = _exact_keys(
                row_value,
                _RUNTIME_OPTION_RECORD_KEYS,
                name=f"runtime-option record {index}",
            )
            record = RuntimeOptionReadback(spec, row["raw_readback"])
            if record.payload() != row:
                raise RunEvidenceV05Error(
                    f"runtime-option record {index} differs"
                )
            rebuilt.append(record)
        evidence = RuntimeOptionEvidence(tuple(rebuilt))
        receipt_row = _exact_keys(
            flush_receipt_value,
            _RUNTIME_OPTION_FLUSH_RECEIPT_KEYS,
            name="runtime-option flush receipt",
        )
        flush_receipt = RuntimeOptionFlushReceipt(
            receipt_row["artifact_name"],
            receipt_row["record_count"],
            receipt_row["option_lock_sha256"],
            receipt_row["readback_sha256"],
            receipt_row["flush_sequence"],
            receipt_row["acknowledged"],
            receipt_row["closed"],
        )
        validated = validate_durable_runtime_option_evidence(
            evidence,
            flush_receipt,
        )
    except RunEvidenceV05Error:
        raise
    except (TypeError, ValueError) as error:
        raise RunEvidenceV05Error(
            "runtime-option evidence failed exact reconstruction"
        ) from error
    if (
        payload["runtime_option_lock_sha256"]
        != validated.option_lock_sha256
        or _sha(raw) != validated.readback_sha256
    ):
        raise RunEvidenceV05Error(
            "runtime-option artifact digest binding differs"
        )
    return validated


def _load_prelaunch_raw_bundle(
    raw: bytes,
    *,
    expected_contract_sha256: str,
) -> ValidatedPrelaunchAuthority:
    bundle_raw = _bounded_exact_raw(raw, name="prelaunch raw bundle")
    payload = _exact_keys(
        load_canonical_json_object(
            bundle_raw,
            name="prelaunch raw bundle",
        ),
        _PRELAUNCH_RAW_BUNDLE_KEYS,
        name="prelaunch raw bundle",
    )
    _verify_self_hash(
        payload,
        field="prelaunch_bundle_sha256",
        expected_keys=_PRELAUNCH_RAW_BUNDLE_KEYS,
        name="prelaunch raw bundle",
    )
    if (
        payload["schema_version"] != PRELAUNCH_RAW_BUNDLE_SCHEMA_VERSION
        or payload["contract_sha256"] != expected_contract_sha256
    ):
        raise RunEvidenceV05Error(
            "prelaunch raw bundle schema or contract differs"
        )
    compiled_network_raw = _raw_from_octets(
        payload["compiled_network_xml_raw_bytes"],
        name="compiled network XML raw bytes",
    )
    mapping_raw = _raw_from_octets(
        payload["mapping_bundle_raw_bytes"],
        name="mapping bundle raw bytes",
    )
    mapping_payload = _exact_keys(
        load_canonical_json_object(mapping_raw, name="mapping bundle"),
        _MAPPING_KEYS,
        name="mapping bundle",
    )
    baseline_rows = mapping_payload["event_lane_baseline_records"]
    if type(baseline_rows) is not list or len(baseline_rows) != 2:
        raise RunEvidenceV05Error("mapping baseline rows differ")
    baseline_records = []
    try:
        for index, row_value in enumerate(baseline_rows, start=1):
            row = _exact_keys(
                row_value,
                frozenset(
                    {
                        "allowed_classes",
                        "disallowed_classes",
                        "lane_id",
                        "max_speed_ieee754_hex",
                        "max_speed_mps",
                    }
                ),
                name=f"mapping baseline row {index}",
            )
            if (
                type(row["allowed_classes"]) is not list
                or type(row["disallowed_classes"]) is not list
            ):
                raise RunEvidenceV05Error(
                    "mapping baseline class arrays differ"
                )
            record = EventLaneBaselineRecord(
                row["lane_id"],
                tuple(row["allowed_classes"]),
                tuple(row["disallowed_classes"]),
                row["max_speed_mps"],
            )
            if record.payload() != row:
                raise RunEvidenceV05Error(
                    f"mapping baseline row {index} differs"
                )
            baseline_records.append(record)
        mapping = load_and_validate_mapping_baseline_bundle(
            mapping_raw,
            compiled_network_xml=compiled_network_raw,
            netconvert_version=payload["netconvert_version"],
            expected_event_lane_baseline_records=tuple(baseline_records),
        )
    except RunEvidenceV05Error:
        raise
    except (AssertionError, TypeError, ValueError) as error:
        raise RunEvidenceV05Error(
            "mapping bundle failed live reconstruction"
        ) from error
    runtime_artifact = _raw_from_octets(
        payload["runtime_option_artifact_raw_bytes"],
        name="runtime-option artifact raw bytes",
    )
    runtime_options = _load_runtime_option_evidence_raw(
        runtime_artifact,
        flush_receipt_value=payload["runtime_option_flush_receipt"],
    )
    trace_raw = _raw_from_octets(
        payload["prelaunch_trace_raw_bytes"],
        name="prelaunch trace raw bytes",
    )
    trace_lines = trace_raw.splitlines(keepends=True)
    if len(trace_lines) != 30:
        raise RunEvidenceV05Error("prelaunch trace record count differs")
    trace_head = _sha_hex(
        load_canonical_json_object(
            trace_lines[-1],
            name="prelaunch trace final record",
        ).get("record_sha256"),
        name="prelaunch trace head",
    )
    try:
        authority = ValidatedPrelaunchAuthority(
            expected_contract_sha256,
            runtime_options,
            mapping,
            runtime_artifact,
            _load_prelaunch_artifact_receipt(
                payload["runtime_option_artifact_receipt"],
                name="runtime-option artifact receipt",
            ),
            mapping_raw,
            _load_prelaunch_artifact_receipt(
                payload["baseline_artifact_receipt"],
                name="baseline artifact receipt",
            ),
            30,
            trace_head,
            trace_raw,
            _load_prelaunch_artifact_receipt(
                payload["prelaunch_trace_artifact_receipt"],
                name="prelaunch trace artifact receipt",
            ),
        )
    except RunEvidenceV05Error:
        raise
    except (IndexError, TypeError, ValueError) as error:
        raise RunEvidenceV05Error(
            "prelaunch authority failed complete raw reconstruction"
        ) from error
    return authority
def _load_complete_tls_plan_raw(raw: bytes) -> FrozenTLSPlanAuthority:
    payload = _exact_keys(
        load_canonical_json_object(raw, name="complete TLS plan"),
        frozenset(
            {
                "clock_formula",
                "program_records",
                "selected_program_id",
                "tls_ids",
                "tls_plan_schema_version",
            }
        ),
        name="complete TLS plan",
    )
    records = payload["program_records"]
    if type(records) is not list:
        raise RunEvidenceV05Error("TLS program_records must be an exact array")
    rebuilt: list[TLSProgramRecord] = []
    try:
        for record in records:
            row = _exact_keys(
                record,
                frozenset({"offset_ms", "phases", "program_id", "tls_id"}),
                name="TLS program record",
            )
            phases = row["phases"]
            if type(phases) is not list:
                raise RunEvidenceV05Error("TLS phases must be an exact array")
            phase_records = []
            for phase in phases:
                phase_row = _exact_keys(
                    phase,
                    frozenset(
                        {
                            "duration_ms",
                            "phase_index",
                            "phase_name",
                            "red_yellow_green_state",
                        }
                    ),
                    name="TLS phase record",
                )
                phase_records.append(
                    TLSPhaseRecord(
                        phase_row["phase_index"],
                        phase_row["duration_ms"],
                        phase_row["red_yellow_green_state"],
                        phase_row["phase_name"],
                    )
                )
            rebuilt.append(
                TLSProgramRecord(
                    row["tls_id"],
                    row["program_id"],
                    row["offset_ms"],
                    tuple(phase_records),
                )
            )
        authority = FrozenTLSPlanAuthority.from_complete_plan(
            payload["selected_program_id"],
            tuple(rebuilt),
        )
    except RunEvidenceV05Error:
        raise
    except (TypeError, ValueError) as error:
        raise RunEvidenceV05Error("complete TLS plan fields differ") from error
    if authority.canonical_plan_bytes != raw:
        raise RunEvidenceV05Error("complete TLS plan raw bytes differ")
    return authority


def _load_event_schedule_raw(raw: bytes) -> dict[str, Any]:
    payload = load_canonical_json_object(raw, name="latent event schedule")
    preimage, _claimed = _verify_self_hash(
        payload,
        field="latent_event_schedule_sha256",
        expected_keys=_SCHEDULE_KEYS,
        name="latent event schedule",
    )
    if payload["schema_version"] != "T2-LATENT-EVENT-SCHEDULE-v0.5.0":
        raise RunEvidenceV05Error("latent event schedule schema differs")
    boundaries = payload["boundary_times_ms"]
    if (
        type(boundaries) is not list
        or any(type(value) is not int for value in boundaries)
        or boundaries != list(SIX_BOUNDARY_TIMES_MS)
    ):
        raise RunEvidenceV05Error("latent event boundaries differ")
    named = (
        ("event_onset_ms", 0),
        ("impairment_end_ms", 1),
        ("recovery_e50_ms", 2),
        ("recovery_e75_ms", 3),
        ("recovery_end_ms", 4),
        ("campaign_end_ms", 5),
    )
    if any(
        type(payload[field]) is not int
        or payload[field] != SIX_BOUNDARY_TIMES_MS[index]
        for field, index in named
    ):
        raise RunEvidenceV05Error("named latent event boundaries differ")
    return preimage


def _load_sumo_config_raw(raw: bytes) -> bytes:
    bounded = _bounded_exact_raw(raw, name="SUMO config raw bytes")
    if (
        bounded.startswith(bytes((0xEF, 0xBB, 0xBF)))
        or bytes((13,)) in bounded
        or not bounded.endswith(bytes((10,)))
        or bounded.endswith(bytes((10, 10)))
        or b"<!DOCTYPE" in bounded
        or b"<!ENTITY" in bounded
    ):
        raise RunEvidenceV05Error("SUMO config framing or declarations differ")
    try:
        text = bounded.decode("utf-8", errors="strict")
        root = ET.fromstring(text)
    except (ET.ParseError, UnicodeDecodeError) as error:
        raise RunEvidenceV05Error("SUMO config is not strict UTF-8 XML") from error
    if root.tag != "configuration":
        raise RunEvidenceV05Error("SUMO config root must be configuration")
    return bounded


def _load_environment_raw(raw: bytes) -> dict[str, Any]:
    payload = load_canonical_json_object(raw, name="environment raw bytes")
    commit = payload.get("source_commit")
    if type(commit) is not str or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise RunEvidenceV05Error(
            "environment raw bytes lack a canonical source_commit"
        )
    return payload
def _load_adapter_plan_raw(
    raw: bytes,
    *,
    arm_id: str,
    prelaunch: ValidatedPrelaunchAuthority,
) -> dict[str, Any]:
    bounded = _bounded_exact_raw(raw, name=f"{arm_id} adapter plan")
    payload = load_canonical_json_object(
        bounded,
        name=f"{arm_id} adapter plan",
    )
    _verify_self_hash(
        payload,
        field="adapter_plan_template_sha256",
        expected_keys=_ADAPTER_KEYS,
        name=f"{arm_id} adapter plan",
    )
    if payload["arm_id"] != arm_id:
        raise RunEvidenceV05Error("adapter plan arm label differs")
    operations = payload["ordered_static_operation_rows"]
    if type(operations) is not list:
        raise RunEvidenceV05Error(
            "adapter ordered_static_operation_rows must be an exact array"
        )
    for row in operations:
        if type(row) is not dict:
            raise RunEvidenceV05Error(
                "adapter operation row must be an object"
            )
        method = row.get("traci_method", row.get("method"))
        if method in {"vehicle.setRoute", "simulationStep"}:
            raise RunEvidenceV05Error(
                "adapter plan contains a forbidden operation"
            )
        if row.get("status") == "PASS":
            raise RunEvidenceV05Error(
                "adapter plan contains a forged PASS"
            )
    mapping = prelaunch.mapping_bundle
    try:
        baseline = BaselineSnapshot(
            tuple(
                BaselineLaneState(
                    record.lane_id,
                    record.allowed_classes,
                    record.disallowed_classes,
                    record.max_speed_mps,
                )
                for record in mapping.event_lane_baseline_records
            )
        )
        verified = load_and_validate_adapter_plan_template(
            bounded,
            baseline,
            mapping_bundle=mapping,
            runtime_option_evidence=prelaunch.runtime_option_evidence,
            contract_sha256=prelaunch.contract_sha256,
            prelaunch_traci_trace_record_count=(
                prelaunch.prelaunch_traci_trace_record_count
            ),
            prelaunch_traci_trace_head_sha256=(
                prelaunch.prelaunch_traci_trace_head_sha256
            ),
            pair_member=(
                PairMember.EVENT
                if arm_id == "EVENT"
                else PairMember.NO_EVENT
            ),
            severity=Severity(payload["severity_id"]),
        )
    except (AssertionError, TypeError, ValueError) as error:
        raise RunEvidenceV05Error(
            "adapter raw bytes failed live semantic verification"
        ) from error
    expected = verified.artifact_payload()
    if payload != expected or bounded != verified.canonical_json_bytes():
        raise RunEvidenceV05Error(
            "adapter raw bytes differ from the derived static plan"
        )
    return payload


def _reverify_launch_manifest_raw(
    raw: bytes,
    *,
    ledger_sequence: int,
) -> LaunchManifest:
    bounded = _bounded_exact_raw(raw, name="launch manifest")
    try:
        receipt = ManifestArtifactReceipt(
            artifact_name=LAUNCH_ARTIFACT_NAME,
            byte_count=len(bounded),
            sha256=_sha(bounded),
            flush_sequence=ledger_sequence,
            acknowledged=True,
            closed=True,
        )
        verified = verify_launch_manifest_bytes(
            bounded,
            durable_receipt=receipt,
        )
    except Exception as error:
        raise RunEvidenceV05Error(
            "launch manifest raw bytes failed live verification"
        ) from error
    return verified.manifest


@dataclass(frozen=True, slots=True)
class _ReverifiedInitialArmRaw:
    arm_id: str
    run_id: str
    scenario_pair_id: str
    bare_initial_state_raw: bytes
    tls_initial_state_preimage_raw: bytes
    execution_chain: object
    initial_state_bundle_sha256: str


def _reverify_initial_state_bundle_raw(
    raw: bytes,
    *,
    runtime_lock_raw: bytes,
    tls_plan: FrozenTLSPlanAuthority,
    prelaunch: ValidatedPrelaunchAuthority,
) -> _ReverifiedInitialArmRaw:
    bundle_raw = _bounded_exact_raw(raw, name="initial-state raw bundle")
    payload = _exact_keys(
        load_canonical_json_object(
            bundle_raw,
            name="development initial-state raw bundle",
        ),
        _INITIAL_RAW_BUNDLE_KEYS,
        name="development initial-state raw bundle",
    )
    _verify_self_hash(
        payload,
        field="raw_bundle_sha256",
        expected_keys=_INITIAL_RAW_BUNDLE_KEYS,
        name="development initial-state raw bundle",
    )
    if (
        payload["schema_version"]
        != "T2-DEVELOPMENT-INITIAL-STATE-RAW-BUNDLE-v0.5.3"
        or payload["evidence_role"] != PAIR_EVIDENCE_ROLE
    ):
        raise RunEvidenceV05Error("initial-state raw bundle role/schema differs")
    embedded_runtime = _raw_from_octets(
        payload["runtime_lock_raw_bytes"],
        name="initial-state runtime-lock raw bytes",
    )
    if embedded_runtime != runtime_lock_raw:
        raise RunEvidenceV05Error("arm runtime-lock raw bytes differ")
    chain_raw = _raw_from_octets(
        payload["execution_receipt_chain_raw_bytes"],
        name="initial-state execution receipt chain raw bytes",
    )
    try:
        verified = reverify_development_initial_state_raw_bundle_bytes(
            bundle_raw,
            prelaunch_authority=prelaunch,
            tls_plan_authority=tls_plan,
        )
        chain = reverify_development_execution_receipt_chain_bytes(
            chain_raw,
            server_runtime_lock_raw_bytes=runtime_lock_raw,
        )
    except Exception as error:
        raise RunEvidenceV05Error(
            "initial-state raw bundle failed complete stable verification"
        ) from error
    if (
        verified.evidence_role != PAIR_EVIDENCE_ROLE
        or verified.research_execution_authorized is not False
        or verified.arm_id != chain.arm_id
        or verified.run_id != chain.run_id
        or verified.scenario_pair_id != chain.scenario_pair_id
        or verified.tls_setup_evidence.server_identity.server_runtime_lock_raw_bytes
        != runtime_lock_raw
    ):
        raise RunEvidenceV05Error(
            "initial-state verified identity or fail-closed role differs"
        )
    return _ReverifiedInitialArmRaw(
        verified.arm_id,
        verified.run_id,
        verified.scenario_pair_id,
        verified.initial_state_record_canonical_json_bytes,
        verified.tls_initial_state_preimage_canonical_json_bytes,
        chain,
        _sha(bundle_raw),
    )

@dataclass(frozen=True, slots=True)
class _ReverifiedPairRunArmLedger:
    ledger_id: str
    head_sha256: str
    entries: tuple[dict[str, Any], ...]


def _reverify_global_pair_run_arm_ledger(
    raw: bytes,
) -> _ReverifiedPairRunArmLedger:
    ledger_raw = _bounded_exact_raw(
        raw,
        name="global pair/run/arm ledger",
        maximum=MAX_PAIR_LEDGER_BYTES,
    )
    if (
        ledger_raw.startswith(bytes((0xEF, 0xBB, 0xBF)))
        or bytes((13,)) in ledger_raw
        or not ledger_raw.endswith(bytes((10,)))
    ):
        raise RunEvidenceV05Error("global pair/run/arm ledger framing differs")
    line_count = ledger_raw.count(bytes((10,)))
    if line_count < 2 or line_count - 1 > MAX_PAIR_LEDGER_ENTRIES:
        raise RunEvidenceV05Error("global pair/run/arm ledger count differs")
    try:
        lines = ledger_raw.splitlines(keepends=True)
    except (MemoryError, OverflowError) as error:
        raise RunEvidenceV05Error(
            "global pair/run/arm ledger exceeds split resources"
        ) from error
    header = _exact_keys(
        load_canonical_json_object(lines[0], name="pair ledger header"),
        _PAIR_LEDGER_HEADER_KEYS,
        name="pair ledger header",
    )
    _verify_self_hash(
        header,
        field="header_sha256",
        expected_keys=_PAIR_LEDGER_HEADER_KEYS,
        name="pair ledger header",
    )
    if (
        header["schema_version"] != PAIR_RUN_ARM_LEDGER_SCHEMA_VERSION
        or header["record_type"] != "GENESIS"
        or header["evidence_role"] != PAIR_EVIDENCE_ROLE
        or header["ledger_scope"] != "GLOBAL_PAIR_RUN_ARM"
        or header["ledger_id"] != GLOBAL_PAIR_RUN_ARM_LEDGER_ID
        or header["append_only"] is not True
    ):
        raise RunEvidenceV05Error("global pair/run/arm ledger header differs")
    ledger_id = _identifier(header["ledger_id"], name="pair ledger_id")
    genesis = _sha_hex(header["genesis_sha256"], name="pair ledger genesis")
    expected_genesis = _sha(
        canonical_json_bytes(
            {
                "evidence_role": PAIR_EVIDENCE_ROLE,
                "ledger_id": ledger_id,
                "ledger_scope": "GLOBAL_PAIR_RUN_ARM",
                "schema_version": PAIR_RUN_ARM_LEDGER_SCHEMA_VERSION,
            }
        )
    )
    if genesis != expected_genesis:
        raise RunEvidenceV05Error("global pair/run/arm ledger genesis differs")
    previous = header["header_sha256"]
    entries: list[dict[str, Any]] = []
    unique_pairs: set[tuple[str, str, str]] = set()
    unique_run_ids: set[str] = set()
    unique_launch_ids: set[str] = set()
    unique_processes: set[tuple[int, int]] = set()
    unique_session_ids: set[str] = set()
    unique_connection_ids: set[str] = set()
    unique_namespaces: set[str] = set()
    for sequence, line in enumerate(lines[1:], start=1):
        entry = _exact_keys(
            load_canonical_json_object(
                line,
                name=f"pair ledger entry {sequence}",
            ),
            _PAIR_LEDGER_ENTRY_KEYS,
            name=f"pair ledger entry {sequence}",
        )
        _verify_self_hash(
            entry,
            field="entry_sha256",
            expected_keys=_PAIR_LEDGER_ENTRY_KEYS,
            name=f"pair ledger entry {sequence}",
        )
        if (
            entry["schema_version"] != PAIR_RUN_ARM_LEDGER_SCHEMA_VERSION
            or entry["record_type"] != "PAIR_ARM"
            or entry["evidence_role"] != PAIR_EVIDENCE_ROLE
            or entry["ledger_id"] != ledger_id
            or type(entry["sequence"]) is not int
            or entry["sequence"] != sequence
            or entry["previous_entry_sha256"] != previous
        ):
            raise RunEvidenceV05Error(
                "global pair/run/arm ledger ancestry differs"
            )
        pair_id = _identifier(
            entry["scenario_pair_id"],
            name="ledger scenario_pair_id",
        )
        arm_id = entry["arm_id"]
        if type(arm_id) is not str or arm_id not in ALLOWED_ARM_IDS:
            raise RunEvidenceV05Error("ledger arm_id differs")
        run_id = _identifier(entry["run_id"], name="ledger run_id")
        launch_id = _identifier(entry["launch_id"], name="ledger launch_id")
        session_id = _identifier(entry["session_id"], name="ledger session_id")
        connection_id = _identifier(
            entry["connection_id"],
            name="ledger connection_id",
        )
        process_id = _positive_int(
            entry["process_id"],
            name="ledger process_id",
        )
        process_start = _positive_int(
            entry["process_start_time_ns"],
            name="ledger process_start_time_ns",
        )
        namespace = _safe_path(entry["namespace_path"])
        expected_namespace = f"pairs/{pair_id}/{arm_id.lower()}/{run_id}"
        if namespace != expected_namespace:
            raise RunEvidenceV05Error("ledger global namespace path differs")
        for field in (
            "adapter_plan_sha256",
            "initial_state_bundle_sha256",
            "launch_manifest_artifact_sha256",
            "previous_entry_sha256",
        ):
            _sha_hex(entry[field], name=f"ledger {field}")
        keys = (
            ((pair_id, run_id, arm_id), unique_pairs, "pair/run/arm"),
            (run_id, unique_run_ids, "run_id"),
            (launch_id, unique_launch_ids, "launch_id"),
            ((process_id, process_start), unique_processes, "process"),
            (session_id, unique_session_ids, "session_id"),
            (connection_id, unique_connection_ids, "connection_id"),
            (namespace, unique_namespaces, "namespace"),
        )
        for value, registry, label in keys:
            if value in registry:
                raise RunEvidenceV05Error(
                    f"global pair/run/arm ledger duplicates {label}"
                )
            registry.add(value)
        entries.append(entry)
        previous = entry["entry_sha256"]
    return _ReverifiedPairRunArmLedger(
        ledger_id,
        previous,
        tuple(entries),
    )


class VerifiedPairPrelaunchRawBoundary:
    """Verifier-issued raw-byte result; never a first-step capability."""

    __slots__ = (
        "_artifact_sha256",
        "_common_demand_artifact_sha256",
        "_common_physical_initial_state_sha256",
        "_event_execution_chain_sha256",
        "_event_run_id",
        "_ledger_head_sha256",
        "_no_event_execution_chain_sha256",
        "_no_event_run_id",
        "_runtime_lock_artifact_sha256",
        "_scenario_pair_id",
    )

    def __new__(
        cls,
        *_args: object,
        **_kwargs: object,
    ) -> "VerifiedPairPrelaunchRawBoundary":
        raise TypeError(
            "VerifiedPairPrelaunchRawBoundary is verifier-issued only"
        )

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("VerifiedPairPrelaunchRawBoundary is immutable")

    def __copy__(self) -> "VerifiedPairPrelaunchRawBoundary":
        raise TypeError("pair raw boundary cannot be copied")

    def __deepcopy__(self, _memo: object) -> "VerifiedPairPrelaunchRawBoundary":
        raise TypeError("pair raw boundary cannot be deep-copied")

    def __reduce__(self) -> object:
        raise TypeError("pair raw boundary cannot be serialized")

    def __reduce_ex__(self, _protocol: int) -> object:
        raise TypeError("pair raw boundary cannot be serialized")

    @property
    def artifact_sha256(self) -> str:
        return self._artifact_sha256

    @property
    def scenario_pair_id(self) -> str:
        return self._scenario_pair_id

    @property
    def event_run_id(self) -> str:
        return self._event_run_id

    @property
    def no_event_run_id(self) -> str:
        return self._no_event_run_id

    @property
    def runtime_lock_artifact_sha256(self) -> str:
        return self._runtime_lock_artifact_sha256

    @property
    def event_execution_chain_sha256(self) -> str:
        return self._event_execution_chain_sha256

    @property
    def no_event_execution_chain_sha256(self) -> str:
        return self._no_event_execution_chain_sha256

    @property
    def common_demand_artifact_sha256(self) -> str:
        return self._common_demand_artifact_sha256

    @property
    def common_physical_initial_state_sha256(self) -> str:
        return self._common_physical_initial_state_sha256

    @property
    def ledger_head_sha256(self) -> str:
        return self._ledger_head_sha256

    @property
    def evidence_role(self) -> str:
        return PAIR_EVIDENCE_ROLE

    @property
    def runtime_attestation_status(self) -> str:
        return PAIR_RUNTIME_ATTESTATION_STATUS

    @property
    def server_gate_status(self) -> str:
        return PAIR_SERVER_GATE_STATUS

    @property
    def global_uniqueness_status(self) -> str:
        return PAIR_GLOBAL_UNIQUENESS_STATUS

    @property
    def ledger_evidence_status(self) -> str:
        return PAIR_LEDGER_EVIDENCE_STATUS

    @property
    def first_step_authorization_status(self) -> str:
        return FIRST_STEP_AUTHORIZATION_STATUS

    @property
    def gate_decision(self) -> str:
        return "HOLD"

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def is_authorization_capability(self) -> bool:
        return False


def _issue_pair_raw_boundary(
    *,
    artifact_sha256: str,
    scenario_pair_id: str,
    event_run_id: str,
    no_event_run_id: str,
    runtime_lock_artifact_sha256: str,
    event_execution_chain_sha256: str,
    no_event_execution_chain_sha256: str,
    common_demand_artifact_sha256: str,
    common_physical_initial_state_sha256: str,
    ledger_head_sha256: str,
) -> VerifiedPairPrelaunchRawBoundary:
    value = object.__new__(VerifiedPairPrelaunchRawBoundary)
    object.__setattr__(value, "_artifact_sha256", artifact_sha256)
    object.__setattr__(value, "_scenario_pair_id", scenario_pair_id)
    object.__setattr__(value, "_event_run_id", event_run_id)
    object.__setattr__(value, "_no_event_run_id", no_event_run_id)
    object.__setattr__(
        value,
        "_runtime_lock_artifact_sha256",
        runtime_lock_artifact_sha256,
    )
    object.__setattr__(
        value,
        "_event_execution_chain_sha256",
        event_execution_chain_sha256,
    )
    object.__setattr__(
        value,
        "_no_event_execution_chain_sha256",
        no_event_execution_chain_sha256,
    )
    object.__setattr__(
        value,
        "_common_demand_artifact_sha256",
        common_demand_artifact_sha256,
    )
    object.__setattr__(
        value,
        "_common_physical_initial_state_sha256",
        common_physical_initial_state_sha256,
    )
    object.__setattr__(value, "_ledger_head_sha256", ledger_head_sha256)
    return value

@dataclass(frozen=True, slots=True)
class _PairRawWorkingSet:
    bundle_raw: bytes
    payload: dict[str, Any]
    scenario_pair_id: str
    event_raw: dict[str, bytes]
    no_event_raw: dict[str, bytes]
    sumo_config_raw: bytes
    environment_raw: bytes
    environment: dict[str, Any]
    runtime_lock_raw: bytes
    runtime: object
    demand: object
    route: object
    tls_plan: FrozenTLSPlanAuthority
    prelaunch: ValidatedPrelaunchAuthority
    mapping: dict[str, Any]
    event: _ReverifiedInitialArmRaw
    no_event: _ReverifiedInitialArmRaw


def _reverify_pair_raw_prefix(raw: bytes) -> _PairRawWorkingSet:
    bundle_raw = _bounded_exact_raw(
        raw,
        name="pair prelaunch raw bundle",
        maximum=MAX_PAIR_RAW_BUNDLE_BYTES,
    )
    payload = _exact_keys(
        load_canonical_json_object(
            bundle_raw,
            name="pair prelaunch raw bundle",
        ),
        _PAIR_RAW_KEYS,
        name="pair prelaunch raw bundle",
    )
    _verify_self_hash(
        payload,
        field="pair_raw_bundle_sha256",
        expected_keys=_PAIR_RAW_KEYS,
        name="pair prelaunch raw bundle",
    )
    if (
        payload["schema_version"] != PAIR_RAW_BUNDLE_SCHEMA_VERSION
        or payload["evidence_role"] != PAIR_EVIDENCE_ROLE
        or payload["runtime_attestation_status"]
        != PAIR_RUNTIME_ATTESTATION_STATUS
        or payload["server_gate_status"] != PAIR_SERVER_GATE_STATUS
        or payload["first_step_authorization_status"]
        != FIRST_STEP_AUTHORIZATION_STATUS
        or payload["global_uniqueness_status"]
        != PAIR_GLOBAL_UNIQUENESS_STATUS
        or payload["ledger_evidence_status"]
        != PAIR_LEDGER_EVIDENCE_STATUS
        or payload["attested_before_any_first_step"] is not True
        or payload["global_pair_run_arm_ledger_path"]
        != GLOBAL_PAIR_RUN_ARM_LEDGER_PATH
    ):
        raise RunEvidenceV05Error(
            "pair prelaunch role/gate/status fields were rewritten"
        )
    scenario_pair_id = _identifier(
        payload["scenario_pair_id"],
        name="pair scenario_pair_id",
    )
    arm_rows = payload["arms"]
    if type(arm_rows) is not list or len(arm_rows) != 2:
        raise RunEvidenceV05Error("pair raw bundle requires exactly two arms")
    by_arm: dict[str, dict[str, bytes]] = {}
    for row in arm_rows:
        arm = _exact_keys(row, _PAIR_ARM_KEYS, name="pair raw arm")
        arm_id = arm["arm_id"]
        if type(arm_id) is not str or arm_id not in ALLOWED_ARM_IDS:
            raise RunEvidenceV05Error("pair raw arm_id differs")
        if arm_id in by_arm:
            raise RunEvidenceV05Error("pair raw bundle duplicates an arm")
        by_arm[arm_id] = {
            key: _decode_embedded_raw(arm[key], name=f"{arm_id} {key}")
            for key in _PAIR_ARM_KEYS
            if key.endswith("_raw_b64")
        }
    if set(by_arm) != set(ALLOWED_ARM_IDS):
        raise RunEvidenceV05Error(
            "pair raw bundle requires exactly EVENT and NO_EVENT"
        )
    if [row["arm_id"] for row in arm_rows] != ["EVENT", "NO_EVENT"]:
        raise RunEvidenceV05Error(
            "pair raw arms must use canonical EVENT then NO_EVENT order"
        )
    event_raw = by_arm["EVENT"]
    no_event_raw = by_arm["NO_EVENT"]
    for field in _PAIR_COMMON_RAW_FIELDS:
        if event_raw[field] != no_event_raw[field]:
            raise RunEvidenceV05Error(
                f"paired common raw bytes differ for {field}"
            )

    runtime_lock_raw = _decode_embedded_raw(
        payload["runtime_lock_raw_b64"],
        name="runtime lock raw bytes",
    )
    try:
        runtime = verify_server_runtime_lock_bytes(runtime_lock_raw)
    except Exception as error:
        raise RunEvidenceV05Error(
            "runtime-lock raw bytes failed live verification"
        ) from error
    common = event_raw
    sumo_config_raw = _load_sumo_config_raw(
        common["sumo_config_raw_b64"]
    )
    environment_raw = common["environment_raw_b64"]
    environment = _load_environment_raw(environment_raw)
    demand_contract_raw = common["demand_contract_raw_b64"]
    structural_contract_raw = common["structural_contract_raw_b64"]
    if _sha(demand_contract_raw) != FROZEN_CONTRACT_ARTIFACT_SHA256:
        raise RunEvidenceV05Error("demand contract raw bytes are not frozen")
    if _sha(structural_contract_raw) != FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256:
        raise RunEvidenceV05Error("structural contract raw bytes are not frozen")
    try:
        demand = verify_demand_route_bundle(
            common["demand_artifact_raw_b64"],
            expected_contract_artifact_sha256=(
                FROZEN_CONTRACT_ARTIFACT_SHA256
            ),
        )
        route = parse_and_reverify_route_xml_v05(
            common["route_xml_raw_b64"],
            common["demand_artifact_raw_b64"],
        )
    except Exception as error:
        raise RunEvidenceV05Error(
            "demand artifact or route XML failed live raw verification"
        ) from error
    if (
        common["demand_preimage_raw_b64"]
        != demand.preimage_canonical_json_bytes
        or route.demand_route_bundle_sha256
        != demand.demand_route_bundle_sha256
    ):
        raise RunEvidenceV05Error(
            "demand preimage/artifact/route XML binding differs"
        )
    tls_plan = _load_complete_tls_plan_raw(common["tls_plan_raw_b64"])
    _load_event_schedule_raw(common["event_schedule_raw_b64"])
    prelaunch = _load_prelaunch_raw_bundle(
        common["prelaunch_bundle_raw_b64"],
        expected_contract_sha256=_sha(structural_contract_raw),
    )
    mapping_raw = common["mapping_raw_b64"]
    if prelaunch.mapping_bundle.canonical_json_bytes() != mapping_raw:
        raise RunEvidenceV05Error(
            "common mapping bytes differ from complete prelaunch authority"
        )
    mapping = load_canonical_json_object(
        mapping_raw,
        name="common mapping bundle",
    )

    event = _reverify_initial_state_bundle_raw(
        event_raw["initial_state_bundle_raw_b64"],
        runtime_lock_raw=runtime_lock_raw,
        tls_plan=tls_plan,
        prelaunch=prelaunch,
    )
    no_event = _reverify_initial_state_bundle_raw(
        no_event_raw["initial_state_bundle_raw_b64"],
        runtime_lock_raw=runtime_lock_raw,
        tls_plan=tls_plan,
        prelaunch=prelaunch,
    )
    if (
        event.arm_id != "EVENT"
        or no_event.arm_id != "NO_EVENT"
        or event.scenario_pair_id != scenario_pair_id
        or no_event.scenario_pair_id != scenario_pair_id
        or event.run_id == no_event.run_id
        or event.bare_initial_state_raw != no_event.bare_initial_state_raw
        or event.tls_initial_state_preimage_raw
        != no_event.tls_initial_state_preimage_raw
    ):
        raise RunEvidenceV05Error(
            "paired physical initial states or run identities differ"
        )
    initial_payload = load_canonical_json_object(
        event.bare_initial_state_raw,
        name="common physical initial state",
    )
    if initial_payload["lane_baseline_state_sha256"] != mapping[
        "baseline_state_sha256"
    ]:
        raise RunEvidenceV05Error(
            "physical initial state does not bind mapping baseline"
        )
    tls_preimage = load_canonical_json_object(
        event.tls_initial_state_preimage_raw,
        name="common TLS physical initial state",
    )
    if (
        tls_preimage.get("static_tls_plan_sha256") != tls_plan.tls_plan_sha256
        or tls_preimage.get("selected_program_id")
        != tls_plan.selected_program_id
    ):
        raise RunEvidenceV05Error(
            "physical TLS initial state does not bind complete TLS plan"
        )

    event_chain = event.execution_chain
    no_event_chain = no_event.execution_chain
    distinct_raw = (
        "launch_manifest_raw_bytes",
        "launch_receipt_raw_bytes",
        "process_receipt_raw_bytes",
        "session_receipt_raw_bytes",
        "connection_receipt_raw_bytes",
    )
    if any(
        getattr(event_chain, field) == getattr(no_event_chain, field)
        for field in distinct_raw
    ):
        raise RunEvidenceV05Error(
            "EVENT and NO_EVENT launch/process/session/connection raw chains "
            "must be distinct"
        )
    if (
        event_chain.launch_id == no_event_chain.launch_id
        or (
            event_chain.process_id,
            event_chain.process_start_time_ns,
        )
        == (
            no_event_chain.process_id,
            no_event_chain.process_start_time_ns,
        )
        or event_chain.session_id == no_event_chain.session_id
        or event_chain.connection_id == no_event_chain.connection_id
    ):
        raise RunEvidenceV05Error(
            "EVENT and NO_EVENT execution identities must be distinct"
        )
    return _PairRawWorkingSet(
        bundle_raw,
        payload,
        scenario_pair_id,
        event_raw,
        no_event_raw,
        sumo_config_raw,
        environment_raw,
        environment,
        runtime_lock_raw,
        runtime,
        demand,
        route,
        tls_plan,
        prelaunch,
        mapping,
        event,
        no_event,
    )

def _finish_pair_raw_verification(
    work: _PairRawWorkingSet,
) -> VerifiedPairPrelaunchRawBoundary:
    event_raw = work.event_raw
    no_event_raw = work.no_event_raw
    event = work.event
    no_event = work.no_event
    event_chain = event.execution_chain
    no_event_chain = no_event.execution_chain
    mapping = work.mapping
    prelaunch = work.prelaunch
    event_adapter = _load_adapter_plan_raw(
        event_raw["adapter_plan_raw_b64"],
        arm_id="EVENT",
        prelaunch=prelaunch,
    )
    no_event_adapter = _load_adapter_plan_raw(
        no_event_raw["adapter_plan_raw_b64"],
        arm_id="NO_EVENT",
        prelaunch=prelaunch,
    )
    if event_raw["adapter_plan_raw_b64"] == no_event_raw[
        "adapter_plan_raw_b64"
    ]:
        raise RunEvidenceV05Error("EVENT and NO_EVENT adapter raw bytes must differ")
    for adapter in (event_adapter, no_event_adapter):
        if (
            adapter["baseline_state_sha256"] != mapping["baseline_state_sha256"]
            or adapter["mapping_bundle_sha256"] != mapping["mapping_bundle_sha256"]
            or adapter["contract_sha256"] != prelaunch.contract_sha256
            or adapter["prelaunch_traci_trace_head_sha256"]
            != prelaunch.prelaunch_traci_trace_head_sha256
            or adapter["prelaunch_traci_trace_record_count"]
            != prelaunch.prelaunch_traci_trace_record_count
            or adapter["runtime_option_lock_sha256"]
            != prelaunch.runtime_option_evidence.option_lock_sha256
            or adapter["runtime_option_readback_sha256"]
            != prelaunch.runtime_option_evidence.readback_sha256
        ):
            raise RunEvidenceV05Error(
                "adapter raw bytes differ from common prelaunch authority"
            )

    ledger_raw = _decode_embedded_raw(
        work.payload["global_pair_run_arm_ledger_raw_b64"],
        name="global pair/run/arm ledger raw bytes",
    )
    ledger = _reverify_global_pair_run_arm_ledger(ledger_raw)
    current_entries = {
        entry["arm_id"]: entry
        for entry in ledger.entries
        if entry["scenario_pair_id"] == work.scenario_pair_id
    }
    if (
        set(current_entries) != set(ALLOWED_ARM_IDS)
        or sum(
            entry["scenario_pair_id"] == work.scenario_pair_id
            for entry in ledger.entries
        )
        != 2
    ):
        raise RunEvidenceV05Error(
            "global ledger lacks one unique entry for each pair arm"
        )
    event_entry = current_entries["EVENT"]
    no_event_entry = current_entries["NO_EVENT"]
    pairs = (
        (
            event,
            event_chain,
            event_entry,
            event_raw["launch_manifest_raw_b64"],
            event_raw["adapter_plan_raw_b64"],
        ),
        (
            no_event,
            no_event_chain,
            no_event_entry,
            no_event_raw["launch_manifest_raw_b64"],
            no_event_raw["adapter_plan_raw_b64"],
        ),
    )
    manifests: list[LaunchManifest] = []
    for initial, chain, entry, launch_raw, adapter_raw in pairs:
        if (
            entry["run_id"] != initial.run_id
            or entry["arm_id"] != initial.arm_id
            or entry["launch_id"] != chain.launch_id
            or entry["process_id"] != chain.process_id
            or entry["process_start_time_ns"] != chain.process_start_time_ns
            or entry["session_id"] != chain.session_id
            or entry["connection_id"] != chain.connection_id
            or entry["initial_state_bundle_sha256"]
            != initial.initial_state_bundle_sha256
            or entry["launch_manifest_artifact_sha256"] != _sha(launch_raw)
            or entry["adapter_plan_sha256"] != _sha(adapter_raw)
        ):
            raise RunEvidenceV05Error(
                "global ledger entry differs from arm raw evidence"
            )
        manifest = _reverify_launch_manifest_raw(
            launch_raw,
            ledger_sequence=entry["sequence"],
        )
        adapter = (
            event_adapter
            if initial.arm_id == "EVENT"
            else no_event_adapter
        )
        if (
            manifest.arm_id != initial.arm_id
            or manifest.run_id != initial.run_id
            or manifest.source_commit != work.environment["source_commit"]
            or manifest.config_sha256 != _sha(work.sumo_config_raw)
            or manifest.environment_sha256 != _sha(work.environment_raw)
            or manifest.scenario_pair_id != work.scenario_pair_id
            or manifest.adapter_plan_template_sha256
            != adapter["adapter_plan_template_sha256"]
            or manifest.route_sha256 != work.route.route_xml_sha256
            or manifest.compiled_network_sha256
            != mapping["compiled_network_sha256"]
            or manifest.mapping_bundle_sha256
            != mapping["mapping_bundle_sha256"]
            or manifest.baseline_state_sha256
            != mapping["baseline_state_sha256"]
            or manifest.contract_sha256 != prelaunch.contract_sha256
            or manifest.runtime_option_lock_sha256
            != prelaunch.runtime_option_evidence.option_lock_sha256
            or manifest.runtime_option_readback_sha256
            != prelaunch.runtime_option_evidence.readback_sha256
            or manifest.prelaunch_traci_trace_record_count
            != prelaunch.prelaunch_traci_trace_record_count
            or manifest.prelaunch_traci_trace_head_sha256
            != prelaunch.prelaunch_traci_trace_head_sha256
            or manifest.expected_lane_states_sha256
            != adapter["expected_lane_states_sha256"]
            or manifest.severity_id != adapter["severity_id"]
            or manifest.seed != work.demand.preimage["seed"]
        ):
            raise RunEvidenceV05Error(
                "launch manifest raw bytes differ from arm/common evidence"
            )
        manifests.append(manifest)
    common_launch_fields = (
        "source_commit",
        "contract_sha256",
        "config_sha256",
        "compiled_network_sha256",
        "route_sha256",
        "environment_sha256",
        "runtime_option_lock_sha256",
        "runtime_option_readback_sha256",
        "prelaunch_traci_trace_record_count",
        "prelaunch_traci_trace_head_sha256",
        "mapping_bundle_sha256",
        "baseline_state_sha256",
        "plan_template_schema",
        "execution_trace_schema",
        "seed",
        "scenario_pair_id",
        "severity_id",
    )
    if any(
        getattr(manifests[0], field) != getattr(manifests[1], field)
        for field in common_launch_fields
    ):
        raise RunEvidenceV05Error(
            "EVENT and NO_EVENT launch common fields differ"
        )
    return _issue_pair_raw_boundary(
        artifact_sha256=_sha(work.bundle_raw),
        scenario_pair_id=work.scenario_pair_id,
        event_run_id=event.run_id,
        no_event_run_id=no_event.run_id,
        runtime_lock_artifact_sha256=work.runtime.artifact_sha256,
        event_execution_chain_sha256=event_chain.chain_sha256,
        no_event_execution_chain_sha256=no_event_chain.chain_sha256,
        common_demand_artifact_sha256=_sha(
            work.event_raw["demand_artifact_raw_b64"]
        ),
        common_physical_initial_state_sha256=_sha(
            event.bare_initial_state_raw
        ),
        ledger_head_sha256=ledger.head_sha256,
    )


def verify_pair_prelaunch_attestation_bytes(
    raw: bytes,
) -> VerifiedPairPrelaunchRawBoundary:
    """Reverify one complete pair from raw bytes and remain fail-closed."""

    if type(raw) is not bytes:
        raise RunEvidenceV05Error(
            "public pair-facing verification accepts exact raw bytes only"
        )
    try:
        return _finish_pair_raw_verification(
            _reverify_pair_raw_prefix(raw)
        )
    except RunEvidenceV05Error:
        raise
    except (
        MemoryError,
        OverflowError,
        RecursionError,
        TypeError,
        UnicodeError,
        ValueError,
    ) as error:
        raise RunEvidenceV05Error(
            "pair raw bundle failed bounded live verification"
        ) from error


verify_pair_prelaunch_raw_bundle_bytes = (
    verify_pair_prelaunch_attestation_bytes
)


__all__ = [
    "FIRST_STEP_AUTHORIZATION_STATUS",
    "GLOBAL_PAIR_RUN_ARM_LEDGER_ID",
    "GLOBAL_PAIR_RUN_ARM_LEDGER_PATH",
    "PAIR_EVIDENCE_ROLE",
    "PAIR_GLOBAL_UNIQUENESS_STATUS",
    "PAIR_LEDGER_EVIDENCE_STATUS",
    "PAIR_RAW_BUNDLE_SCHEMA_VERSION",
    "PRELAUNCH_RAW_BUNDLE_SCHEMA_VERSION",
    "PAIR_RUN_ARM_LEDGER_SCHEMA_VERSION",
    "PAIR_RUNTIME_ATTESTATION_STATUS",
    "PAIR_SERVER_GATE_STATUS",
    "RunEvidenceV05Error",
    "VerifiedPairPrelaunchRawBoundary",
    "canonical_json_bytes",
    "load_canonical_json_object",
    "verify_pair_prelaunch_attestation_bytes",
    "verify_pair_prelaunch_raw_bundle_bytes",
]
