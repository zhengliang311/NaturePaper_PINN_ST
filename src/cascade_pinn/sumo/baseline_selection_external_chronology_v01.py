"""Permanent TEST_ONLY signed chronology around baseline calibration replay.

The adapter verifies one exact Ed25519 JSONL state machine and regenerates the
native-SUMO v0.5 baseline-selection candidate from all raw evidence.  Its key
registry, signatures, timestamps, report, and all public APIs are permanently
diagnostic and non-authorizing.  In particular, a successful return is not a
production chronology, formal baseline admission, or scientific conclusion.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Literal

from . import baseline_selection_raw_replay_v05 as replay
from .campaign_manifest_v05 import canonical_json_bytes
from .native_result_adapter import SumoNativeResultEvidence
from .test_only_signed_journal_v01 import (
    MAX_TEST_ONLY_JOURNAL_BYTES,
    MAX_TEST_ONLY_LINE_BYTES,
    TestOnlySignedJournalV01Error,
    TestOnlyVerifiedRecordV01,
    verify_test_only_signed_journal_v01,
)

ROOT = Path(__file__).resolve().parents[3]
CONTRACT_RELATIVE_PATH = (
    "configs/environments/t2_baseline_selection_external_chronology_contract_v0.1.json"
)
PAYLOAD_SCHEMA_RELATIVE_PATH = (
    "configs/environments/schemas/t2_baseline_selection_chronology_v0.1.schema.json"
)
DEFAULT_CONTRACT = ROOT / CONTRACT_RELATIVE_PATH
DEFAULT_PAYLOAD_SCHEMA = ROOT / PAYLOAD_SCHEMA_RELATIVE_PATH

CONTRACT_SCHEMA_VERSION = "T2-BASELINE-SELECTION-EXTERNAL-CHRONOLOGY-CONTRACT-v0.1.0"
INPUT_INDEX_SCHEMA_VERSION = "T2-BASELINE-SELECTION-PREOUTCOME-EVIDENCE-INDEX-v0.1.0"
EXECUTION_ROSTER_IDENTITY_SCHEMA_VERSION = (
    "T2-BASELINE-SELECTION-EXECUTION-ROSTER-IDENTITY-v0.1.0"
)
LOCKED_RESULT_IDENTITY_SCHEMA_VERSION = (
    "T2-BASELINE-LOCKED-RESULT-IDENTITY-MANIFEST-v0.1.0"
)
REPORT_SCHEMA_VERSION = "T2-BASELINE-SELECTION-TEST-ONLY-CHRONOLOGY-REPORT-v0.1.0"
REPORT_STATUS = "TEST_ONLY_SIGNED_CHRONOLOGY_STRUCTURALLY_VALID_NON_AUTHORIZING"
TEST_ONLY_DOMAIN = "TEST_ONLY/CASCADE_PINN/T2_BASELINE_SELECTION_CHRONOLOGY/v0.1"
TEST_ONLY_PURPOSE = "TEST_ONLY_T2_BASELINE_SELECTION_CHRONOLOGY_V0.1"
EXPECTED_CONTRACT_RAW_SHA256 = "3b909f2c339a42cebab5dab04bc0622c5288f834ee74362a1e08821507f03534"
EXPECTED_PAYLOAD_SCHEMA_RAW_SHA256 = (
    "187ee3a41ee87cac687c9297b35b1ad4cc6bc9eb4a9386fd8449fc8bada3e5ef"
)

MAX_CONTRACT_BYTES = 1_048_576
MAX_SCHEMA_BYTES = 2_097_152
MAX_LOCKED_IDENTITY_MANIFEST_BYTES = 8_388_608
MAX_REPORT_BYTES = 16_777_216
MAX_CHRONOLOGY_EXECUTIONS = 512
MAX_LOCKED_RESULT_IDENTITIES = 4096
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", flags=re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}\Z", flags=re.ASCII)


class BaselineSelectionExternalChronologyV01Error(ValueError):
    """Raised when TEST_ONLY chronology or complete raw regeneration differs."""


@dataclass(frozen=True, slots=True)
class BaselineSelectionExternalChronologyVerificationV01:
    """Immutable diagnostic result with authority properties fixed to false."""

    report_raw: bytes

    @property
    def test_only_signed_chronology_structurally_valid(self) -> Literal[True]:
        return True

    @property
    def production_or_trusted_chronology_established(self) -> Literal[False]:
        return False

    @property
    def formal_baseline_selection_admission(self) -> Literal[False]:
        return False

    @property
    def scientific_inference_supported(self) -> Literal[False]:
        return False

    @property
    def authorizes_sumo_execution(self) -> Literal[False]:
        return False

    @property
    def authorizes_pinn_execution(self) -> Literal[False]:
        return False


def _fail(message: str) -> None:
    raise BaselineSelectionExternalChronologyV01Error(message)


def _sha256(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("SHA-256 input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _strict_json_object(raw: bytes, *, name: str, maximum_bytes: int) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum_bytes:
        _fail(f"{name} must be nonempty bounded exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        _fail(f"{name} must be BOM-free UTF-8 with one terminal LF")

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for key, child in pairs:
            if key in value:
                _fail(f"{name} has a duplicate JSON key: {key!r}")
            value[key] = child
        return value

    def reject_float(token: str) -> None:
        _fail(f"{name} contains a forbidden JSON float: {token!r}")

    def reject_constant(token: str) -> None:
        _fail(f"{name} contains a forbidden JSON constant: {token!r}")

    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=unique,
            parse_float=reject_float,
            parse_constant=reject_constant,
        )
    except BaselineSelectionExternalChronologyV01Error:
        raise
    except (RecursionError, UnicodeDecodeError, ValueError) as error:
        raise BaselineSelectionExternalChronologyV01Error(
            f"{name} is not strict UTF-8 JSON"
        ) from error
    if type(value) is not dict or unicodedata.normalize("NFC", text) != text:
        _fail(f"{name} must be one normalized JSON object")
    if canonical_json_bytes(value) != raw:
        _fail(f"{name} is not compact sorted canonical JSON")
    return value


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        _fail(f"{name} has missing or additional fields")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        _fail(f"{name} is not a canonical ASCII identifier")
    return value


def _sha256_value(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        _fail(f"{name} is not lowercase SHA-256")
    return value


def _validate_static_artifacts(contract_raw: bytes, payload_schema_raw: bytes) -> None:
    if type(contract_raw) is not bytes or len(contract_raw) > MAX_CONTRACT_BYTES:
        _fail("chronology contract bytes are invalid")
    if _sha256(contract_raw) != EXPECTED_CONTRACT_RAW_SHA256:
        _fail("chronology contract differs from the source-pinned bytes")
    if type(payload_schema_raw) is not bytes or len(payload_schema_raw) > MAX_SCHEMA_BYTES:
        _fail("chronology payload schema bytes are invalid")
    if _sha256(payload_schema_raw) != EXPECTED_PAYLOAD_SCHEMA_RAW_SHA256:
        _fail("chronology payload schema differs from the source-pinned bytes")
    contract = json.loads(contract_raw)
    scale = contract.get("diagnostic_scale_domain", {})
    freeze = contract.get("input_freeze_policy", {})
    journal = contract.get("journal_policy", {})
    locked = contract.get("locked_result_policy", {})
    if (
        contract.get("schema_version") != CONTRACT_SCHEMA_VERSION
        or journal.get("domain") != TEST_ONLY_DOMAIN
        or journal.get("purpose") != TEST_ONLY_PURPOSE
        or journal.get("semantic_group_boundary_count") != 6
        or journal.get("semantic_group_boundary_rule")
        != "VERIFIED_JOURNAL_TIME_STRICT_LESS_THAN"
        or journal.get("same_journal_time_within_authority_or_terminal_group_allowed")
        is not True
        or scale.get("maximum_calibration_executions") != MAX_CHRONOLOGY_EXECUTIONS
        or scale.get("native_baseline_v0_5_maximum_executions") != replay.MAX_EXECUTIONS
        or scale.get("claim_covers_full_baseline_v0_5_execution_domain") is not False
        or scale.get("shared_test_only_journal_maximum_bytes")
        != MAX_TEST_ONLY_JOURNAL_BYTES
        or scale.get("shared_test_only_line_maximum_bytes") != MAX_TEST_ONLY_LINE_BYTES
        or freeze.get("complete_preoutcome_index_embedded_in_signed_line") is not False
        or freeze.get("complete_preoutcome_index_hash_bound_by_inputs_frozen") is not True
        or locked.get("maximum_cluster_or_artifact_identities_per_manifest")
        != MAX_LOCKED_RESULT_IDENTITIES
        or contract.get("production_eligibility")
        != "PERMANENTLY_TEST_ONLY_DIAGNOSTIC_NON_AUTHORIZING"
        or contract.get("payload_schema", {}).get("raw_sha256")
        != EXPECTED_PAYLOAD_SCHEMA_RAW_SHA256
        or any(value is not False for value in contract.get("admission_policy", {}).values())
        or any(
            value is not False
            for value in contract.get("trust_policy", {}).values()
            if type(value) is bool
        )
    ):
        _fail("chronology contract weakens its permanent TEST_ONLY policy")


def _raw_hash_mapping(value: object, *, name: str) -> dict[str, str]:
    if type(value) is not dict or not value:
        _fail(f"{name} must be a nonempty exact dictionary")
    result: dict[str, str] = {}
    for key in sorted(value):
        _identifier(key, name=f"{name} key")
        raw = value[key]
        if type(raw) is not bytes or not raw:
            _fail(f"{name}[{key!r}] must be nonempty exact bytes")
        result[key] = _sha256(raw)
    return result


def _chronology_roster(raw: bytes) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    roster = _strict_json_object(
        raw,
        name="calibration roster",
        maximum_bytes=replay.MAX_ROSTER_BYTES,
    )
    executions = roster.get("execution_records")
    if type(executions) is not list or not executions:
        _fail("calibration roster lacks a nonempty execution list")
    if len(executions) > MAX_CHRONOLOGY_EXECUTIONS:
        _fail(
            "calibration execution count exceeds the explicit TEST_ONLY chronology domain"
        )
    if any(type(row) is not dict for row in executions):
        _fail("calibration execution roster contains a non-object row")
    return roster, executions


def _nested_raw_hash_mapping(
    mappings: dict[str, object], *, expected_outer_keys: set[str], name: str
) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {key: {} for key in sorted(expected_outer_keys)}
    for role, mapping in mappings.items():
        if type(mapping) is not dict or set(mapping) != expected_outer_keys:
            _fail(f"{name} role {role!r} differs from the exact outer key set")
        for outer_key in sorted(expected_outer_keys):
            raw = mapping[outer_key]
            if type(raw) is not bytes or not raw:
                _fail(f"{name} raw artifact is not nonempty exact bytes")
            result[outer_key][role] = _sha256(raw)
    return result


def derive_preoutcome_evidence_index_v01(
    *,
    evidence: replay.BaselineSelectionRawEvidenceV05,
    baseline_replay_contract_raw: bytes | None = None,
    native_adapter_contract_raw: bytes | None = None,
) -> dict[str, Any]:
    """Derive the complete exact raw-hash index committed before outcomes."""

    if type(evidence) is not replay.BaselineSelectionRawEvidenceV05:
        _fail("baseline evidence must use the exact v0.5 evidence type")
    if baseline_replay_contract_raw is None:
        baseline_replay_contract_raw = replay.DEFAULT_CONTRACT.read_bytes()
    if native_adapter_contract_raw is None:
        native_adapter_contract_raw = replay.DEFAULT_NATIVE_ADAPTER_CONTRACT.read_bytes()
    roster, executions = _chronology_roster(evidence.calibration_roster_raw)
    cases = roster.get("calibration_cases")
    if type(cases) is not list or not cases:
        _fail("calibration roster lacks executions or cases")
    execution_ids = [
        _identifier(row.get("execution_id"), name="execution id")
        for row in executions
        if type(row) is dict
    ]
    case_ids = [
        _identifier(row.get("calibration_case_id"), name="calibration case id")
        for row in cases
        if type(row) is dict
    ]
    if len(execution_ids) != len(executions) or len(set(execution_ids)) != len(execution_ids):
        _fail("calibration execution ids are missing or duplicated")
    if len(case_ids) != len(cases) or len(set(case_ids)) != len(case_ids):
        _fail("calibration case ids are missing or duplicated")
    execution_set = set(execution_ids)
    case_set = set(case_ids)
    method_ids = {row.get("method_id") for row in executions if type(row) is dict}
    if any(type(value) is not str for value in method_ids):
        _fail("calibration roster has an invalid method id")
    method_set = {str(value) for value in method_ids}

    case_artifacts = _nested_raw_hash_mapping(
        {
            "calibration_case_specification": evidence.calibration_case_specification_raw_by_case,
            "extreme_event_specification": evidence.extreme_event_specification_raw_by_case,
            "planned_route_vehicle_plan": evidence.planned_route_vehicle_plan_raw_by_case,
            "random_seed_specification": evidence.random_seed_specification_raw_by_case,
            "road_network": evidence.road_network_raw_by_case,
            "signal_control_evaluation_specification": (
                evidence.signal_control_evaluation_specification_raw_by_case
            ),
            "sumo_command_specification": evidence.sumo_command_specification_raw_by_case,
            "sumo_configuration": evidence.sumo_configuration_raw_by_case,
            "traffic_demand": evidence.traffic_demand_raw_by_case,
        },
        expected_outer_keys=case_set,
        name="calibration case artifacts",
    )
    method_artifacts = _nested_raw_hash_mapping(
        {
            "budget_specification": evidence.comparator_budget_specification_raw_by_method,
            "build_manifest": evidence.comparator_build_manifest_raw_by_method,
            "configuration": evidence.comparator_configuration_raw_by_method,
            "dependency_lock": evidence.comparator_dependency_lock_raw_by_method,
            "entrypoint_argv": evidence.comparator_entrypoint_argv_raw_by_method,
            "implementation_artifact": evidence.comparator_implementation_artifact_raw_by_method,
        },
        expected_outer_keys=method_set,
        name="comparator artifacts",
    )
    scientific_inputs = _raw_hash_mapping(
        evidence.scientific_input_manifest_raw_by_execution_id,
        name="scientific input manifests",
    )
    if set(scientific_inputs) != execution_set:
        _fail("scientific input manifests differ from the exact execution set")
    if type(evidence.native_evidence_by_execution_id) is not dict or set(
        evidence.native_evidence_by_execution_id
    ) != execution_set:
        _fail("native evidence differs from the exact execution set")
    run_authorities: dict[str, str] = {}
    for execution_id in sorted(execution_set):
        native = evidence.native_evidence_by_execution_id[execution_id]
        if type(native) is not SumoNativeResultEvidence:
            _fail("native evidence must use the exact native adapter evidence type")
        run_authorities[execution_id] = _sha256(native.run_authority_raw)
    locked = _raw_hash_mapping(
        evidence.locked_design_artifact_raw_by_role,
        name="locked design artifacts",
    )
    if set(locked) != set(replay.LOCKED_DESIGN_ARTIFACT_ROLES):
        _fail("locked design artifacts differ from the exact nine-role set")
    return {
        "baseline_raw_replay_contract_raw_sha256": _sha256(baseline_replay_contract_raw),
        "calibration_case_artifact_raw_sha256_by_case": case_artifacts,
        "calibration_roster_raw_sha256": _sha256(evidence.calibration_roster_raw),
        "comparator_artifact_raw_sha256_by_method": method_artifacts,
        "comparator_registry_raw_sha256": _sha256(evidence.comparator_registry_raw),
        "locked_design_artifact_raw_sha256_by_role": locked,
        "main_experiment_template_raw_sha256": _sha256(evidence.main_experiment_template_raw),
        "native_adapter_contract_raw_sha256": _sha256(native_adapter_contract_raw),
        "run_authority_raw_sha256_by_execution_id": run_authorities,
        "schema_version": INPUT_INDEX_SCHEMA_VERSION,
        "scientific_input_manifest_raw_sha256_by_execution_id": scientific_inputs,
    }


def derive_preoutcome_evidence_index_raw_v01(
    *,
    evidence: replay.BaselineSelectionRawEvidenceV05,
    baseline_replay_contract_raw: bytes | None = None,
    native_adapter_contract_raw: bytes | None = None,
) -> bytes:
    """Return the external canonical index bytes bound by ``INPUTS_FROZEN``."""

    return canonical_json_bytes(
        derive_preoutcome_evidence_index_v01(
            evidence=evidence,
            baseline_replay_contract_raw=baseline_replay_contract_raw,
            native_adapter_contract_raw=native_adapter_contract_raw,
        )
    )


def _native_terminal_hashes(native: SumoNativeResultEvidence) -> dict[str, str]:
    result: dict[str, str] = {}
    for field in fields(SumoNativeResultEvidence):
        raw = getattr(native, field.name)
        if type(raw) is not bytes or not raw:
            _fail("terminal native evidence contains invalid raw bytes")
        result[field.name] = _sha256(raw)
    return result


def _expect_payload(
    record: TestOnlyVerifiedRecordV01,
    expected: dict[str, Any],
    *,
    state_name: str,
) -> None:
    if record.payload_canonical_json_line != canonical_json_bytes(expected):
        _fail(f"signed chronology payload differs at {state_name}")


def _roster_identity_raw(execution_ids: list[str]) -> bytes:
    return canonical_json_bytes(
        {
            "execution_ids": execution_ids,
            "schema_version": EXECUTION_ROSTER_IDENTITY_SCHEMA_VERSION,
        }
    )


def _identifier_roster_raw(values: list[str], *, roster_type: str) -> bytes:
    return canonical_json_bytes({"identifiers": values, "roster_type": roster_type})


def _strict_journal_time_boundary(
    *,
    earlier: TestOnlyVerifiedRecordV01,
    later: TestOnlyVerifiedRecordV01,
    name: str,
) -> None:
    if not earlier.journal_time_unix_ns < later.journal_time_unix_ns:
        _fail(f"{name} requires a strict verified journal_time_unix_ns boundary")


def _locked_identity(
    raw: bytes,
    *,
    candidate_raw_sha256: str,
    expected_locked_cluster_ids: list[str],
    calibration_cluster_ids: list[str],
) -> dict[str, Any]:
    manifest = _exact_keys(
        _strict_json_object(
            raw,
            name="locked-result identity manifest",
            maximum_bytes=MAX_LOCKED_IDENTITY_MANIFEST_BYTES,
        ),
        {
            "locked_parent_event_cluster_ids",
            "locked_result_artifact_raw_sha256_values",
            "locked_result_release_id",
            "primary_comparator_candidate_raw_sha256",
            "schema_version",
        },
        name="locked-result identity manifest",
    )
    if manifest["schema_version"] != LOCKED_RESULT_IDENTITY_SCHEMA_VERSION:
        _fail("locked-result identity manifest schema differs")
    _identifier(manifest["locked_result_release_id"], name="locked-result release id")
    if manifest["primary_comparator_candidate_raw_sha256"] != candidate_raw_sha256:
        _fail("locked-result identity manifest binds a different candidate")
    clusters = manifest["locked_parent_event_cluster_ids"]
    if (
        type(clusters) is not list
        or not clusters
        or len(clusters) > MAX_LOCKED_RESULT_IDENTITIES
        or any(type(item) is not str for item in clusters)
        or clusters != sorted(set(clusters))
    ):
        _fail("locked-result parent-event cluster identity is malformed")
    if set(clusters) & set(calibration_cluster_ids):
        _fail("calibration and locked parent-event clusters overlap")
    if clusters != expected_locked_cluster_ids:
        _fail("locked-result parent-event cluster identity differs from the frozen set")
    hashes = manifest["locked_result_artifact_raw_sha256_values"]
    if (
        type(hashes) is not list
        or not hashes
        or len(hashes) > MAX_LOCKED_RESULT_IDENTITIES
        or hashes != sorted(set(hashes))
        or any(_SHA256.fullmatch(item) is None for item in hashes if type(item) is str)
        or any(type(item) is not str for item in hashes)
    ):
        _fail("locked-result artifact hashes must be a nonempty sorted unique SHA-256 list")
    return manifest


def verify_test_only_baseline_selection_chronology_v01(
    *,
    journal_raw: bytes,
    key_registry_raw: bytes,
    selection_candidate_raw: bytes,
    evidence: replay.BaselineSelectionRawEvidenceV05,
    expected_generator_source_commit: str,
    verification_time_unix_ns: int,
    locked_result_identity_manifest_raw_or_null: bytes | None = None,
    contract_raw: bytes | None = None,
    payload_schema_raw: bytes | None = None,
    baseline_replay_contract_raw: bytes | None = None,
    native_adapter_contract_raw: bytes | None = None,
) -> BaselineSelectionExternalChronologyVerificationV01:
    """Verify the exact TEST_ONLY journal and regenerate all native calibration evidence."""

    if contract_raw is None:
        contract_raw = DEFAULT_CONTRACT.read_bytes()
    if payload_schema_raw is None:
        payload_schema_raw = DEFAULT_PAYLOAD_SCHEMA.read_bytes()
    if baseline_replay_contract_raw is None:
        baseline_replay_contract_raw = replay.DEFAULT_CONTRACT.read_bytes()
    if native_adapter_contract_raw is None:
        native_adapter_contract_raw = replay.DEFAULT_NATIVE_ADAPTER_CONTRACT.read_bytes()
    _validate_static_artifacts(contract_raw, payload_schema_raw)
    roster, executions = _chronology_roster(evidence.calibration_roster_raw)
    try:
        verified_journal = verify_test_only_signed_journal_v01(
            journal_raw=journal_raw,
            registry_raw=key_registry_raw,
            expected_domain=TEST_ONLY_DOMAIN,
            expected_purpose=TEST_ONLY_PURPOSE,
            verification_time_unix_ns=verification_time_unix_ns,
        )
    except TestOnlySignedJournalV01Error as error:
        raise BaselineSelectionExternalChronologyV01Error(
            "TEST_ONLY signed journal cryptographic verification failed"
        ) from error
    candidate_hash = _sha256(selection_candidate_raw)
    try:
        candidate = replay.verify_baseline_selection_candidate_v05(
            selection_candidate_raw,
            expected_candidate_raw_sha256=candidate_hash,
            evidence=evidence,
            expected_generator_source_commit=expected_generator_source_commit,
            contract_raw=baseline_replay_contract_raw,
            native_adapter_contract_raw=native_adapter_contract_raw,
        )
    except replay.BaselineSelectionRawReplayV05Error as error:
        raise BaselineSelectionExternalChronologyV01Error(
            "complete native v0.5 candidate regeneration failed"
        ) from error
    template = json.loads(evidence.main_experiment_template_raw)
    registry = json.loads(evidence.comparator_registry_raw)
    execution_ids = [row["execution_id"] for row in executions]
    execution_roster_hash = _sha256(_roster_identity_raw(execution_ids))
    calibration_cluster_ids = sorted(
        {row["parent_event_cluster_id"] for row in roster["calibration_cases"]}
    )
    locked_cluster_ids = template["locked_parent_event_cluster_ids"]
    if locked_cluster_ids != sorted(set(locked_cluster_ids)):
        _fail("locked parent-event cluster ids must be sorted and unique")
    if set(calibration_cluster_ids) & set(locked_cluster_ids):
        _fail("calibration and locked parent-event clusters overlap before release")
    input_index_raw = derive_preoutcome_evidence_index_raw_v01(
        evidence=evidence,
        baseline_replay_contract_raw=baseline_replay_contract_raw,
        native_adapter_contract_raw=native_adapter_contract_raw,
    )
    input_index_hash = _sha256(input_index_raw)
    records = verified_journal.records
    expected_count = 2 * len(executions) + 4 + (
        1 if locked_result_identity_manifest_raw_or_null is not None else 0
    )
    if len(records) != expected_count:
        _fail("signed chronology record count differs from the complete state machine")
    position = 0
    freeze_record = records[position]
    _expect_payload(
        freeze_record,
        {
            "calibration_execution_count": len(execution_ids),
            "calibration_execution_roster_raw_sha256": execution_roster_hash,
            "calibration_roster_id": roster["roster_id"],
            "comparator_universe_id": registry["comparator_universe_id"],
            "input_evidence_index_raw_sha256": input_index_hash,
            "record_type": "INPUTS_FROZEN",
        },
        state_name="INPUTS_FROZEN",
    )
    position += 1
    authority_hash_by_execution: dict[str, str] = {}
    authority_records: list[TestOnlyVerifiedRecordV01] = []
    for execution in executions:
        execution_id = execution["execution_id"]
        _expect_payload(
            records[position],
            {
                "attempt_id": execution["attempt_id"],
                "attempt_index": 1,
                "calibration_case_id": execution["calibration_case_id"],
                "execution_id": execution_id,
                "input_evidence_index_raw_sha256": input_index_hash,
                "method_id": execution["method_id"],
                "record_type": "CALIBRATION_AUTHORITY_ISSUED",
                "run_authority_raw_sha256": execution["expected_run_authority_raw_sha256"],
                "scientific_input_manifest_raw_sha256": execution[
                    "expected_scientific_input_manifest_raw_sha256"
                ],
            },
            state_name=f"CALIBRATION_AUTHORITY_ISSUED:{execution_id}",
        )
        authority_hash_by_execution[execution_id] = records[position].signed_line_sha256
        authority_records.append(records[position])
        position += 1
    final_authority_hash = records[position - 1].signed_line_sha256
    authority_closure_record = records[position]
    _expect_payload(
        authority_closure_record,
        {
            "authority_execution_roster_raw_sha256": execution_roster_hash,
            "authority_record_count": len(execution_ids),
            "final_authority_signed_line_sha256": final_authority_hash,
            "record_type": "CALIBRATION_AUTHORITIES_ISSUED",
        },
        state_name="CALIBRATION_AUTHORITIES_ISSUED",
    )
    _strict_journal_time_boundary(
        earlier=freeze_record,
        later=authority_records[0],
        name="INPUTS_FROZEN_TO_CALIBRATION_AUTHORITY_ISSUED",
    )
    _strict_journal_time_boundary(
        earlier=authority_records[-1],
        later=authority_closure_record,
        name="CALIBRATION_AUTHORITY_ISSUED_TO_AUTHORITIES_CLOSED",
    )
    position += 1
    terminal_records: list[TestOnlyVerifiedRecordV01] = []
    for execution in executions:
        execution_id = execution["execution_id"]
        _expect_payload(
            records[position],
            {
                "authority_signed_line_sha256": authority_hash_by_execution[execution_id],
                "execution_id": execution_id,
                "native_raw_evidence_sha256_by_role": _native_terminal_hashes(
                    evidence.native_evidence_by_execution_id[execution_id]
                ),
                "record_type": "CALIBRATION_EXECUTION_TERMINAL",
            },
            state_name=f"CALIBRATION_EXECUTION_TERMINAL:{execution_id}",
        )
        terminal_records.append(records[position])
        position += 1
    final_terminal_hash = records[position - 1].signed_line_sha256
    evidence_closure_record = records[position]
    _expect_payload(
        evidence_closure_record,
        {
            "final_terminal_signed_line_sha256": final_terminal_hash,
            "record_type": "CALIBRATION_EVIDENCE_CLOSED",
            "terminal_execution_roster_raw_sha256": execution_roster_hash,
            "terminal_record_count": len(execution_ids),
        },
        state_name="CALIBRATION_EVIDENCE_CLOSED",
    )
    _strict_journal_time_boundary(
        earlier=authority_closure_record,
        later=terminal_records[0],
        name="AUTHORITIES_CLOSED_TO_CALIBRATION_EXECUTION_TERMINAL",
    )
    _strict_journal_time_boundary(
        earlier=terminal_records[-1],
        later=evidence_closure_record,
        name="CALIBRATION_EXECUTION_TERMINAL_TO_EVIDENCE_CLOSED",
    )
    position += 1
    co_winners = candidate["exact_primary_co_winner_method_ids"]
    diagnostic_primary = candidate["diagnostic_primary_comparator_method_id_or_null"]
    primary_commit_record = records[position]
    _expect_payload(
        primary_commit_record,
        {
            "diagnostic_primary_comparator_method_id_or_null": diagnostic_primary,
            "exact_primary_co_winner_method_ids": co_winners,
            "record_type": "PRIMARY_COMPARATOR_COMMITTED",
            "selection_candidate_raw_sha256": candidate_hash,
        },
        state_name="PRIMARY_COMPARATOR_COMMITTED",
    )
    _strict_journal_time_boundary(
        earlier=evidence_closure_record,
        later=primary_commit_record,
        name="CALIBRATION_EVIDENCE_CLOSED_TO_PRIMARY_COMPARATOR_COMMITTED",
    )
    position += 1
    locked_manifest_hash: str | None = None
    if locked_result_identity_manifest_raw_or_null is not None:
        locked_manifest = _locked_identity(
            locked_result_identity_manifest_raw_or_null,
            candidate_raw_sha256=candidate_hash,
            expected_locked_cluster_ids=locked_cluster_ids,
            calibration_cluster_ids=calibration_cluster_ids,
        )
        locked_manifest_hash = _sha256(locked_result_identity_manifest_raw_or_null)
        locked_release_record = records[position]
        locked_cluster_roster_hash = _sha256(
            _identifier_roster_raw(
                locked_manifest["locked_parent_event_cluster_ids"],
                roster_type="LOCKED_PARENT_EVENT_CLUSTERS",
            )
        )
        locked_artifact_roster_hash = _sha256(
            _identifier_roster_raw(
                locked_manifest["locked_result_artifact_raw_sha256_values"],
                roster_type="LOCKED_RESULT_ARTIFACT_SHA256_VALUES",
            )
        )
        _expect_payload(
            locked_release_record,
            {
                "locked_parent_event_cluster_count": len(
                    locked_manifest["locked_parent_event_cluster_ids"]
                ),
                "locked_parent_event_cluster_roster_raw_sha256": (
                    locked_cluster_roster_hash
                ),
                "locked_result_artifact_count": len(
                    locked_manifest["locked_result_artifact_raw_sha256_values"]
                ),
                "locked_result_artifact_roster_raw_sha256": (
                    locked_artifact_roster_hash
                ),
                "locked_result_identity_manifest_raw_sha256": locked_manifest_hash,
                "locked_result_release_id": locked_manifest["locked_result_release_id"],
                "primary_comparator_candidate_raw_sha256": candidate_hash,
                "record_type": "LOCKED_RESULTS_RELEASED",
            },
            state_name="LOCKED_RESULTS_RELEASED",
        )
        _strict_journal_time_boundary(
            earlier=primary_commit_record,
            later=locked_release_record,
            name="PRIMARY_COMPARATOR_COMMITTED_TO_LOCKED_RESULTS_RELEASED",
        )
        position += 1
    if position != len(records):
        _fail("signed chronology contains an unconsumed record")
    report = {
        "admission_policy": {
            "authorizes_pinn_execution": False,
            "authorizes_sumo_execution": False,
            "formal_baseline_selection_admission": False,
            "production_or_trusted_chronology_established": False,
            "scientific_inference_supported": False,
            "scientifically_supported_primary_comparator_method_id_or_null": None,
        },
        "baseline_raw_replay_contract_raw_sha256": _sha256(baseline_replay_contract_raw),
        "calibration_execution_count": len(executions),
        "calibration_parent_event_cluster_count": len(calibration_cluster_ids),
        "calibration_parent_event_cluster_roster_raw_sha256": _sha256(
            _identifier_roster_raw(
                calibration_cluster_ids,
                roster_type="CALIBRATION_PARENT_EVENT_CLUSTERS",
            )
        ),
        "chronology_contract_raw_sha256": _sha256(contract_raw),
        "diagnostic_primary_comparator_method_id_or_null": diagnostic_primary,
        "exact_primary_co_winner_method_ids": co_winners,
        "input_evidence_index_raw_sha256": input_index_hash,
        "locked_parent_event_cluster_count": len(locked_cluster_ids),
        "locked_parent_event_cluster_roster_raw_sha256": _sha256(
            _identifier_roster_raw(
                locked_cluster_ids,
                roster_type="LOCKED_PARENT_EVENT_CLUSTERS",
            )
        ),
        "locked_result_identity_manifest_raw_sha256_or_null": locked_manifest_hash,
        "locked_results_release_present": locked_manifest_hash is not None,
        "native_adapter_contract_raw_sha256": _sha256(native_adapter_contract_raw),
        "no_hidden_prior_attempts_established": False,
        "payload_schema_raw_sha256": _sha256(payload_schema_raw),
        "schema_version": REPORT_SCHEMA_VERSION,
        "selection_candidate_raw_sha256": candidate_hash,
        "status": REPORT_STATUS,
        "test_only_key_registry_raw_sha256": _sha256(key_registry_raw),
        "test_only_signed_chronology_structurally_valid": True,
        "test_only_signed_journal_final_line_sha256": (
            verified_journal.final_signed_line_sha256
        ),
        "test_only_signed_journal_raw_sha256": verified_journal.journal_raw_sha256,
        "test_only_signed_record_count": verified_journal.record_count,
        "test_only_shared_journal_max_bytes": MAX_TEST_ONLY_JOURNAL_BYTES,
        "test_only_shared_line_max_bytes": MAX_TEST_ONLY_LINE_BYTES,
        "test_only_supported_calibration_execution_maximum": MAX_CHRONOLOGY_EXECUTIONS,
        "trusted_failure_attribution_established": False,
        "trusted_launcher_input_consumption_established": False,
    }
    report["report_payload_sha256"] = _sha256(canonical_json_bytes(report))
    report_raw = canonical_json_bytes(report)
    if len(report_raw) > MAX_REPORT_BYTES:
        _fail("TEST_ONLY chronology report exceeds its output byte cap")
    return BaselineSelectionExternalChronologyVerificationV01(report_raw=report_raw)


__all__ = [
    "BaselineSelectionExternalChronologyV01Error",
    "BaselineSelectionExternalChronologyVerificationV01",
    "CONTRACT_SCHEMA_VERSION",
    "DEFAULT_CONTRACT",
    "DEFAULT_PAYLOAD_SCHEMA",
    "EXECUTION_ROSTER_IDENTITY_SCHEMA_VERSION",
    "EXPECTED_CONTRACT_RAW_SHA256",
    "EXPECTED_PAYLOAD_SCHEMA_RAW_SHA256",
    "INPUT_INDEX_SCHEMA_VERSION",
    "LOCKED_RESULT_IDENTITY_SCHEMA_VERSION",
    "MAX_CHRONOLOGY_EXECUTIONS",
    "MAX_LOCKED_RESULT_IDENTITIES",
    "REPORT_SCHEMA_VERSION",
    "REPORT_STATUS",
    "TEST_ONLY_DOMAIN",
    "TEST_ONLY_PURPOSE",
    "derive_preoutcome_evidence_index_v01",
    "derive_preoutcome_evidence_index_raw_v01",
    "verify_test_only_baseline_selection_chronology_v01",
]
