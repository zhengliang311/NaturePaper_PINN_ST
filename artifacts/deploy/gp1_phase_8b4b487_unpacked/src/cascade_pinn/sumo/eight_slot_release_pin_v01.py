"""One-way, non-authorizing release pin for the T2 v0.6.1 companion.

The pin is deliberately a terminal leaf.  It binds the exact bytes of the
base authority contract, T2 manifest, project binding plan, structural
companion, and binding-evidence report.  None of those upstream artifacts may
bind the release pin in return.  This removes the otherwise unsatisfiable
contract/companion hash cycle without granting SUMO or PINN execution rights.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from .campaign_manifest_v05 import canonical_json_bytes
from .eight_slot_companion_v06 import (
    EightSlotCompanionV06Error,
    verify_eight_slot_companion_v06,
)

ROOT = Path(__file__).resolve().parents[3]
RELEASE_CONTRACT_RELATIVE_PATH = "configs/environments/t2_eight_slot_release_pin_contract_v0.1.json"
DEFAULT_RELEASE_CONTRACT = ROOT / RELEASE_CONTRACT_RELATIVE_PATH
EXTERNAL_RELEASE_CONTRACT_RELATIVE_PATH = (
    "configs/environments/sumo_external_execution_release_contract_v0.1.json"
)
DEFAULT_EXTERNAL_RELEASE_CONTRACT = ROOT / EXTERNAL_RELEASE_CONTRACT_RELATIVE_PATH
SOURCE_PATHS = (
    "src/cascade_pinn/sumo/campaign_manifest_v05.py",
    "src/cascade_pinn/sumo/eight_slot_companion_v06.py",
    "src/cascade_pinn/sumo/eight_slot_release_pin_v01.py",
)

SCHEMA_VERSION = "T2-EIGHT-SLOT-RELEASE-PIN-v0.1.0"
CONTRACT_SCHEMA_VERSION = "T2-EIGHT-SLOT-RELEASE-PIN-CONTRACT-v0.1.1"
EVIDENCE_SCHEMA_VERSION = "T2-EIGHT-SLOT-BINDING-EVIDENCE-REPORT-v0.6.1"
PRODUCTION_PIN_STATUS = "ONE_WAY_PROJECT_BINDING_PIN_FROZEN_NON_AUTHORIZING"
TEST_PIN_STATUS = "TEST_ONLY_ONE_WAY_RELEASE_PIN_CANDIDATE_NON_AUTHORIZING"
EVIDENCE_STATUS = "PROJECT_BINDING_EVIDENCE_RAW_REPLAY_PASS"
SLOT_UNION_DOMAIN = b"T2-EIGHT-SLOT-RELEASE-PIN-SLOT-UNION-v0.1\x00"
EXPECTED_BASE_CONTRACT_RAW_SHA256 = (
    "845de57ff3ad569188ca94d38231c92542a1ce1e9f6eadd58afcab17174e7825"
)
EXPECTED_RELEASE_CONTRACT_RAW_SHA256 = (
    "3222c118e750215505da34bf43c5119622a8b4a6a0ccfa56347f61e8464338fa"
)
EXPECTED_EXTERNAL_RELEASE_CONTRACT_RAW_SHA256 = (
    "282714ee9e81f71cce45aada006d744870b7036213efed060f814601e3e9ee48"
)

MAX_CONTRACT_BYTES = 2_000_000
MAX_T2_MANIFEST_BYTES = 4_000_000
MAX_BINDING_PLAN_BYTES = 2_000_000
MAX_COMPANION_BYTES = 32_000_000
MAX_EVIDENCE_REPORT_BYTES = 4_000_000
MAX_RELEASE_PIN_BYTES = 2_000_000
EXPECTED_SLOT_COUNT = 1056

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}\Z", flags=re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", flags=re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", flags=re.ASCII)


class EightSlotReleasePinV01Error(ValueError):
    """Raised when the one-way release dependency chain is inconsistent."""


def _sha256(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("hash input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _payload_sha256(value: object) -> str:
    return _sha256(canonical_json_bytes(value))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EightSlotReleasePinV01Error(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise EightSlotReleasePinV01Error(f"non-finite JSON constant is forbidden: {value}")


def _reject_floats(value: object, *, name: str, depth: int = 0) -> None:
    if depth > 64:
        raise EightSlotReleasePinV01Error(f"{name} exceeds the JSON nesting limit")
    if type(value) is float:
        raise EightSlotReleasePinV01Error(f"{name} contains a JSON float")
    if type(value) is dict:
        for key, child in value.items():
            _reject_floats(child, name=f"{name}.{key}", depth=depth + 1)
    elif type(value) is list:
        for index, child in enumerate(value):
            _reject_floats(child, name=f"{name}[{index}]", depth=depth + 1)


def _strict_object(
    raw: bytes,
    *,
    name: str,
    maximum_bytes: int,
    canonical: bool,
) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum_bytes:
        raise EightSlotReleasePinV01Error(f"{name} must be nonempty bounded exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise EightSlotReleasePinV01Error(f"{name} must be BOM-free UTF-8 with one terminal LF")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except EightSlotReleasePinV01Error:
        raise
    except (RecursionError, UnicodeDecodeError, ValueError) as error:
        raise EightSlotReleasePinV01Error(f"{name} is not strict JSON") from error
    if type(value) is not dict:
        raise EightSlotReleasePinV01Error(f"{name} must be a JSON object")
    if unicodedata.normalize("NFC", text) != text:
        raise EightSlotReleasePinV01Error(f"{name} must already be Unicode NFC")
    _reject_floats(value, name=name)
    if canonical and canonical_json_bytes(value) != raw:
        raise EightSlotReleasePinV01Error(f"{name} is not canonical JSON")
    return value


def _exact_keys(value: object, expected: tuple[str, ...], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != set(expected):
        raise EightSlotReleasePinV01Error(f"{name} has missing or additional fields")
    return value


def _sha256_value(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise EightSlotReleasePinV01Error(f"{name} is not a lowercase SHA-256")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise EightSlotReleasePinV01Error(f"{name} is not a canonical identifier")
    return value


def _commit(value: object, *, name: str) -> str:
    if type(value) is not str or _COMMIT.fullmatch(value) is None:
        raise EightSlotReleasePinV01Error(f"{name} is not a lowercase Git commit")
    return value


def _release_contract(raw: bytes) -> dict[str, Any]:
    if _sha256(raw) != EXPECTED_RELEASE_CONTRACT_RAW_SHA256:
        raise EightSlotReleasePinV01Error("release-pin contract is not the fixed exact bytes")
    contract = _strict_object(
        raw,
        name="release-pin contract",
        maximum_bytes=MAX_CONTRACT_BYTES,
        canonical=False,
    )
    if (
        contract.get("schema_version") != CONTRACT_SCHEMA_VERSION
        or contract.get("status")
        != "SOFTWARE_CONTRACT_IMPLEMENTED_PROJECT_RELEASE_ABSENT_NON_AUTHORIZING"
        or any(value is not False for value in contract.get("admission_policy", {}).values())
    ):
        raise EightSlotReleasePinV01Error("release-pin contract is not fail-closed v0.1")
    _exact_keys(
        contract,
        (
            "admission_policy",
            "binding_evidence_report_policy",
            "contract_id",
            "dependency_dag_policy",
            "release_pin_policy",
            "schema_version",
            "status",
        ),
        name="release-pin contract",
    )
    dag = contract.get("dependency_dag_policy")
    pin = contract.get("release_pin_policy")
    evidence = contract.get("binding_evidence_report_policy")
    if type(dag) is not dict or type(pin) is not dict or type(evidence) is not dict:
        raise EightSlotReleasePinV01Error("release-pin policy sections are absent")
    _exact_keys(
        contract["admission_policy"],
        (
            "authorizes_pinn_execution",
            "authorizes_sumo_execution",
            "formal_machine_admission_can_be_inferred_from_pin",
            "scientific_inference_can_be_inferred_from_pin",
            "trusted_chronology_can_be_inferred_from_pin",
        ),
        name="release-pin admission policy",
    )
    _exact_keys(
        dag,
        (
            "directed_edges",
            "ordered_nodes",
            "release_pin_envelope_binds_every_upstream_exact_raw_sha256",
            "release_pin_is_a_terminal_leaf",
            "upstream_artifact_may_bind_release_pin_raw_sha256",
        ),
        name="release-pin dependency policy",
    )
    _exact_keys(
        evidence,
        (
            "exact_pass_status",
            "local_pass_shaped_report_is_execution_authority",
            "production_release_pin_generation_current_status",
            "raw_evidence_replay_verifier_current_status",
            "raw_evidence_semantics_must_be_established_by_the_separately_pinned_replay_verifier",
            "required_exact_true_fields",
            "schema_version",
            "test_only_synthetic_evidence_can_become_production_release",
        ),
        name="release-pin evidence-report policy",
    )
    _exact_keys(
        pin,
        (
            "current_emittable_status",
            "frozen_slot_count",
            "output_is_canonical_json_with_one_terminal_lf",
            "payload_hash_excludes_only_release_pin_payload_sha256",
            "production_exact_status",
            "release_pin_can_replace_raw_evidence_replay",
            "release_pin_can_replace_signed_preexecution_authority",
            "release_pin_generator_source_set_bound",
            "schema_version",
            "slot_union_hash_domain",
            "test_only_candidate_has_permanent_non_promotable_marker",
        ),
        name="release-pin output policy",
    )
    ordered_nodes = [
        "BASE_EXTERNAL_AUTHORITY_CONTRACT",
        "T2_V05_MANIFEST",
        "RELEASE_PIN_CONTRACT",
        "BINDING_EVIDENCE_REPORT",
        "PROJECT_BINDING_PLAN",
        "STRUCTURAL_COMPANION",
        "RELEASE_SEMANTICS_OVERLAY",
        "RELEASE_GENERATOR_SOURCE_SET",
        "RELEASE_PIN_ENVELOPE",
    ]
    expected_edges = [
        ["BASE_EXTERNAL_AUTHORITY_CONTRACT", "BINDING_EVIDENCE_REPORT"],
        ["T2_V05_MANIFEST", "BINDING_EVIDENCE_REPORT"],
        ["BASE_EXTERNAL_AUTHORITY_CONTRACT", "PROJECT_BINDING_PLAN"],
        ["T2_V05_MANIFEST", "PROJECT_BINDING_PLAN"],
        ["BINDING_EVIDENCE_REPORT", "PROJECT_BINDING_PLAN"],
        ["BASE_EXTERNAL_AUTHORITY_CONTRACT", "STRUCTURAL_COMPANION"],
        ["T2_V05_MANIFEST", "STRUCTURAL_COMPANION"],
        ["PROJECT_BINDING_PLAN", "STRUCTURAL_COMPANION"],
        ["BASE_EXTERNAL_AUTHORITY_CONTRACT", "RELEASE_SEMANTICS_OVERLAY"],
        ["RELEASE_PIN_CONTRACT", "RELEASE_SEMANTICS_OVERLAY"],
        ["BASE_EXTERNAL_AUTHORITY_CONTRACT", "RELEASE_PIN_ENVELOPE"],
        ["T2_V05_MANIFEST", "RELEASE_PIN_ENVELOPE"],
        ["PROJECT_BINDING_PLAN", "RELEASE_PIN_ENVELOPE"],
        ["STRUCTURAL_COMPANION", "RELEASE_PIN_ENVELOPE"],
        ["BINDING_EVIDENCE_REPORT", "RELEASE_PIN_ENVELOPE"],
        ["RELEASE_PIN_CONTRACT", "RELEASE_PIN_ENVELOPE"],
        ["RELEASE_SEMANTICS_OVERLAY", "RELEASE_PIN_ENVELOPE"],
        ["RELEASE_GENERATOR_SOURCE_SET", "RELEASE_PIN_ENVELOPE"],
    ]
    expected_admission = {
        "authorizes_pinn_execution": False,
        "authorizes_sumo_execution": False,
        "formal_machine_admission_can_be_inferred_from_pin": False,
        "scientific_inference_can_be_inferred_from_pin": False,
        "trusted_chronology_can_be_inferred_from_pin": False,
    }
    expected_pass_fields = [
        "baseline_selection_raw_replay_passed",
        "binding_prerequisites_replayed_complete",
        "environment_admission_raw_replay_passed",
        "environment_host_role_mapping_raw_replay_passed",
        "method_bindings_raw_replay_passed",
    ]
    if (
        contract.get("admission_policy") != expected_admission
        or contract.get("contract_id") != "T2-EIGHT-SLOT-RELEASE-PIN-v0.1"
        or dag.get("ordered_nodes") != ordered_nodes
        or dag.get("release_pin_is_a_terminal_leaf") is not True
        or dag.get("upstream_artifact_may_bind_release_pin_raw_sha256") is not False
        or dag.get("release_pin_envelope_binds_every_upstream_exact_raw_sha256") is not True
        or pin.get("schema_version") != SCHEMA_VERSION
        or pin.get("production_exact_status") != PRODUCTION_PIN_STATUS
        or pin.get("current_emittable_status") != TEST_PIN_STATUS
        or pin.get("frozen_slot_count") != EXPECTED_SLOT_COUNT
        or pin.get("slot_union_hash_domain") != SLOT_UNION_DOMAIN[:-1].decode("ascii")
        or pin.get("release_pin_generator_source_set_bound") is not True
        or pin.get("test_only_candidate_has_permanent_non_promotable_marker") is not True
        or pin.get("output_is_canonical_json_with_one_terminal_lf") is not True
        or pin.get("payload_hash_excludes_only_release_pin_payload_sha256") is not True
        or pin.get("release_pin_can_replace_raw_evidence_replay") is not False
        or pin.get("release_pin_can_replace_signed_preexecution_authority") is not False
        or evidence.get("schema_version") != EVIDENCE_SCHEMA_VERSION
        or evidence.get("exact_pass_status") != EVIDENCE_STATUS
        or evidence.get("required_exact_true_fields") != expected_pass_fields
        or evidence.get("local_pass_shaped_report_is_execution_authority") is not False
        or evidence.get(
            "raw_evidence_semantics_must_be_established_by_the_separately_pinned_replay_verifier"
        )
        is not True
        or evidence.get("raw_evidence_replay_verifier_current_status")
        != "NOT_IMPLEMENTED_FAIL_CLOSED"
        or evidence.get("production_release_pin_generation_current_status")
        != "BLOCKED_UNTIL_RAW_REPLAY_VERIFIER_IS_PINNED"
        or evidence.get("test_only_synthetic_evidence_can_become_production_release") is not False
    ):
        raise EightSlotReleasePinV01Error("release-pin dependency policy differs")
    edges = dag.get("directed_edges")
    if type(edges) is not list or any(
        type(edge) is not list
        or len(edge) != 2
        or edge[0] not in ordered_nodes
        or edge[1] not in ordered_nodes
        or ordered_nodes.index(edge[0]) >= ordered_nodes.index(edge[1])
        for edge in edges
    ):
        raise EightSlotReleasePinV01Error("release-pin dependency graph is not acyclic")
    if any(edge[0] == "RELEASE_PIN_ENVELOPE" for edge in edges):
        raise EightSlotReleasePinV01Error("release pin is not a terminal dependency leaf")
    if edges != expected_edges:
        raise EightSlotReleasePinV01Error("release-pin dependency edge set differs")
    return contract


def _base_contract(
    raw: bytes,
    *,
    release_contract_raw: bytes,
    external_release_contract_raw: bytes,
) -> dict[str, Any]:
    if _sha256(raw) != EXPECTED_BASE_CONTRACT_RAW_SHA256:
        raise EightSlotReleasePinV01Error(
            "base external authority contract is not the fixed exact bytes"
        )
    if _sha256(external_release_contract_raw) != EXPECTED_EXTERNAL_RELEASE_CONTRACT_RAW_SHA256:
        raise EightSlotReleasePinV01Error(
            "external release-semantics overlay is not the fixed exact bytes"
        )
    contract = _strict_object(
        raw,
        name="base external authority contract",
        maximum_bytes=MAX_CONTRACT_BYTES,
        canonical=False,
    )
    if (
        contract.get("schema_version") != "SUMO-EXTERNAL-EXECUTION-AUTHORITY-CONTRACT-v0.2"
        or contract.get("status") != "DESIGN_IMPLEMENTED_EXTERNAL_ARTIFACTS_ABSENT_NON_AUTHORIZING"
        or any(value is not False for value in contract.get("admission_policy", {}).values())
    ):
        raise EightSlotReleasePinV01Error("base external authority contract differs")
    overlay = _strict_object(
        external_release_contract_raw,
        name="external release-semantics overlay",
        maximum_bytes=MAX_CONTRACT_BYTES,
        canonical=False,
    )
    _exact_keys(
        overlay,
        (
            "authorizes_sumo_execution",
            "base_authority_contract_raw_sha256",
            "base_authority_contract_relative_path",
            "base_authority_contract_schema_version",
            "expected_release_pin_raw_sha256_source",
            "inherited_base_semantics_exact",
            "release_contract_id",
            "release_instance_hash_forbidden_in_base_or_release_contract",
            "release_pin_contract_raw_sha256",
            "release_pin_contract_relative_path",
            "release_pin_raw_sha256_required_in_every_future_roster_and_authority_record",
            "schema_version",
            "signature_policy",
            "status",
            "superseded_base_json_pointers",
            "supersession_scope",
        ),
        name="external release-semantics overlay",
    )
    expected_pointers = [
        "/companion_manifest_policy/fixed_companion_or_superseding_manifest_raw_sha256",
        "/companion_manifest_policy/production_roster_requires_contract_level_non_null_exact_companion_hash_pin",
    ]
    signature = overlay.get("signature_policy")
    _exact_keys(
        signature,
        (
            "envelope_embedded_key_is_trust_root",
            "external_exact_raw_hash_root_required",
            "signature_required_in_v0_1",
        ),
        name="external release signature policy",
    )
    if (
        overlay.get("schema_version") != "SUMO-EXTERNAL-EXECUTION-RELEASE-CONTRACT-v0.1.0"
        or overlay.get("status")
        != "SOFTWARE_OVERLAY_IMPLEMENTED_RELEASE_INSTANCE_ABSENT_NON_AUTHORIZING"
        or overlay.get("authorizes_sumo_execution") is not False
        or overlay.get("supersession_scope") != "ARTIFACT_PIN_ROOT_ONLY"
        or overlay.get("inherited_base_semantics_exact") is not True
        or overlay.get("base_authority_contract_relative_path")
        != "configs/environments/sumo_external_execution_authority_contract_v0.2.json"
        or overlay.get("base_authority_contract_schema_version")
        != "SUMO-EXTERNAL-EXECUTION-AUTHORITY-CONTRACT-v0.2"
        or overlay.get("base_authority_contract_raw_sha256") != _sha256(raw)
        or overlay.get("release_pin_contract_relative_path") != RELEASE_CONTRACT_RELATIVE_PATH
        or overlay.get("release_pin_contract_raw_sha256") != _sha256(release_contract_raw)
        or overlay.get("superseded_base_json_pointers") != expected_pointers
        or overlay.get("release_instance_hash_forbidden_in_base_or_release_contract") is not True
        or overlay.get("release_contract_id") != "SUMO-EXTERNAL-EXECUTION-RELEASE-v0.1"
        or overlay.get(
            "release_pin_raw_sha256_required_in_every_future_roster_and_authority_record"
        )
        is not True
        or overlay.get("expected_release_pin_raw_sha256_source")
        != "FIXED_TRUSTED_DEPLOYMENT_NOT_ENVELOPE_RECORD_ROSTER_LAUNCHER_OR_CLI"
        or type(signature) is not dict
        or signature.get("external_exact_raw_hash_root_required") is not True
        or signature.get("envelope_embedded_key_is_trust_root") is not False
        or signature.get("signature_required_in_v0_1") is not False
    ):
        raise EightSlotReleasePinV01Error("external release-semantics overlay differs")
    if (
        contract.get("companion_manifest_policy", {}).get(
            "fixed_companion_or_superseding_manifest_raw_sha256"
        )
        is not None
    ):
        raise EightSlotReleasePinV01Error("base contract already contains an instance pin")
    return contract


def _evidence_report(
    raw: bytes,
    *,
    external_contract_raw: bytes,
    t2_manifest_raw: bytes,
    plan: dict[str, Any],
) -> dict[str, Any]:
    report = _strict_object(
        raw,
        name="binding-evidence report",
        maximum_bytes=MAX_EVIDENCE_REPORT_BYTES,
        canonical=True,
    )
    _exact_keys(
        report,
        (
            "authorizes_sumo_execution",
            "baseline_selection_raw_replay_passed",
            "baseline_selection_report_raw_sha256",
            "binding_prerequisites_replayed_complete",
            "environment_admission_raw_replay_passed",
            "environment_admission_report_raw_sha256",
            "environment_bindings_payload_sha256",
            "environment_host_role_mapping_raw_replay_passed",
            "external_authority_contract_raw_sha256",
            "method_bindings_payload_sha256",
            "method_bindings_raw_replay_passed",
            "schema_version",
            "status",
            "t2_v05_manifest_raw_sha256",
            "verifier_source_commit",
            "verifier_source_set_sha256",
        ),
        name="binding-evidence report",
    )
    readiness = plan["binding_readiness"]
    expected = {
        "baseline_selection_report_raw_sha256": readiness[
            "baseline_selection_report_raw_sha256_or_null"
        ],
        "environment_admission_report_raw_sha256": readiness[
            "environment_admission_report_raw_sha256_or_null"
        ],
        "environment_bindings_payload_sha256": _payload_sha256(plan["environment_bindings"]),
        "external_authority_contract_raw_sha256": _sha256(external_contract_raw),
        "method_bindings_payload_sha256": _payload_sha256(plan["method_bindings"]),
        "t2_v05_manifest_raw_sha256": _sha256(t2_manifest_raw),
    }
    if report.get("schema_version") != EVIDENCE_SCHEMA_VERSION:
        raise EightSlotReleasePinV01Error("binding-evidence schema differs")
    if report.get("status") != EVIDENCE_STATUS:
        raise EightSlotReleasePinV01Error("binding-evidence status is not PASS")
    if report.get("authorizes_sumo_execution") is not False:
        raise EightSlotReleasePinV01Error("binding-evidence report claims execution authority")
    pass_fields = (
        "baseline_selection_raw_replay_passed",
        "binding_prerequisites_replayed_complete",
        "environment_admission_raw_replay_passed",
        "environment_host_role_mapping_raw_replay_passed",
        "method_bindings_raw_replay_passed",
    )
    if any(report.get(field) is not True for field in pass_fields):
        raise EightSlotReleasePinV01Error("binding-evidence replay is incomplete")
    if any(report.get(field) != value for field, value in expected.items()):
        raise EightSlotReleasePinV01Error("binding-evidence raw or payload binding differs")
    if any(value is None for value in expected.values()):
        raise EightSlotReleasePinV01Error("binding-evidence references a null prerequisite")
    _commit(report.get("verifier_source_commit"), name="evidence verifier source commit")
    _sha256_value(
        report.get("verifier_source_set_sha256"),
        name="evidence verifier source set",
    )
    return report


def _slot_union(companion: dict[str, Any]) -> tuple[int, str]:
    rows: list[dict[str, str]] = []
    for campaign in companion.get("campaigns", []):
        for slot in campaign.get("canonical_slot_records", []):
            rows.append(
                {
                    "companion_slot_id": slot["companion_slot_id"],
                    "companion_slot_raw_identity_sha256": slot[
                        "companion_slot_raw_identity_sha256"
                    ],
                }
            )
    if (
        len(rows) != EXPECTED_SLOT_COUNT
        or len({row["companion_slot_id"] for row in rows}) != EXPECTED_SLOT_COUNT
    ):
        raise EightSlotReleasePinV01Error("companion slot union cardinality differs")
    raw = canonical_json_bytes(rows)
    return len(rows), _sha256(SLOT_UNION_DOMAIN + len(raw).to_bytes(8, "big") + raw)


def _source_binding() -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for order, relative_path in enumerate(SOURCE_PATHS):
        path = (ROOT / relative_path).resolve(strict=True)
        if path.relative_to(ROOT).as_posix() != relative_path:
            raise EightSlotReleasePinV01Error("release source path escaped or changed")
        raw = path.read_bytes()
        records.append(
            {
                "byte_count": len(raw),
                "relative_path": relative_path,
                "sha256": _sha256(raw),
                "source_order": order,
            }
        )
    preimage = {"source_records": records}
    return {**preimage, "source_set_sha256": _payload_sha256(preimage)}


def generate_eight_slot_release_pin_v01(
    *,
    release_id: str,
    release_source_commit: str,
    expected_companion_generator_source_commit: str,
    external_authority_contract_raw: bytes,
    t2_manifest_raw: bytes,
    binding_plan_raw: bytes,
    companion_raw: bytes,
    binding_evidence_report_raw: bytes,
    release_contract_raw: bytes | None = None,
    external_release_contract_raw: bytes | None = None,
    test_only_allow_synthetic_evidence: bool = False,
) -> bytes:
    """Construct a terminal one-way pin; never authorize a workload."""

    release_id = _identifier(release_id, name="release_id")
    release_source_commit = _commit(release_source_commit, name="release source commit")
    expected_companion_generator_source_commit = _commit(
        expected_companion_generator_source_commit,
        name="companion generator source commit",
    )
    if release_contract_raw is None:
        release_contract_raw = DEFAULT_RELEASE_CONTRACT.read_bytes()
    if external_release_contract_raw is None:
        external_release_contract_raw = DEFAULT_EXTERNAL_RELEASE_CONTRACT.read_bytes()
    if type(test_only_allow_synthetic_evidence) is not bool:
        raise EightSlotReleasePinV01Error("test-only evidence control must be an exact boolean")
    _release_contract(release_contract_raw)
    _base_contract(
        external_authority_contract_raw,
        release_contract_raw=release_contract_raw,
        external_release_contract_raw=external_release_contract_raw,
    )
    if not test_only_allow_synthetic_evidence:
        raise EightSlotReleasePinV01Error(
            "production release generation is blocked until raw evidence replay is implemented"
        )
    try:
        companion = verify_eight_slot_companion_v06(
            companion_raw,
            t2_manifest_raw=t2_manifest_raw,
            binding_plan_raw=binding_plan_raw,
            expected_generator_source_commit=expected_companion_generator_source_commit,
            external_authority_contract_raw=external_authority_contract_raw,
        )
    except EightSlotCompanionV06Error as error:
        raise EightSlotReleasePinV01Error("structural companion replay failed") from error
    plan = _strict_object(
        binding_plan_raw,
        name="project binding plan",
        maximum_bytes=MAX_BINDING_PLAN_BYTES,
        canonical=True,
    )
    if (
        plan.get("binding_readiness", {}).get("binding_prerequisites_declared_complete") is not True
        or companion.get("binding_prerequisites_declared_complete") is not True
    ):
        raise EightSlotReleasePinV01Error("project binding prerequisites are incomplete")
    evidence = _evidence_report(
        binding_evidence_report_raw,
        external_contract_raw=external_authority_contract_raw,
        t2_manifest_raw=t2_manifest_raw,
        plan=plan,
    )
    slot_count, slot_union_sha256 = _slot_union(companion)
    payload = {
        "admission_policy": {
            "authorizes_pinn_execution": False,
            "authorizes_sumo_execution": False,
            "external_release_pin_hash_root_verified": False,
            "scientific_inference_supported_by_pin_alone": False,
            "signed_preexecution_authority_established": False,
        },
        "binding_evidence_independently_replayed": False,
        "binding_evidence_report_raw_sha256": _sha256(binding_evidence_report_raw),
        "binding_evidence_verifier_source_commit": evidence["verifier_source_commit"],
        "binding_evidence_verifier_source_set_sha256": evidence["verifier_source_set_sha256"],
        "binding_plan_raw_sha256": _sha256(binding_plan_raw),
        "companion_generator_source_commit": expected_companion_generator_source_commit,
        "companion_payload_sha256": companion["companion_payload_sha256"],
        "companion_raw_sha256": _sha256(companion_raw),
        "dependency_direction": [
            "BASE_EXTERNAL_AUTHORITY_CONTRACT",
            "T2_V05_MANIFEST",
            "RELEASE_PIN_CONTRACT",
            "BINDING_EVIDENCE_REPORT",
            "PROJECT_BINDING_PLAN",
            "STRUCTURAL_COMPANION",
            "RELEASE_SEMANTICS_OVERLAY",
            "RELEASE_GENERATOR_SOURCE_SET",
            "RELEASE_PIN_ENVELOPE",
        ],
        "external_authority_contract_raw_sha256": _sha256(external_authority_contract_raw),
        "frozen_slot_count": slot_count,
        "frozen_slot_union_sha256": slot_union_sha256,
        "external_release_contract_raw_sha256": _sha256(external_release_contract_raw),
        "production_release_pin": False,
        "release_contract_raw_sha256": _sha256(release_contract_raw),
        "release_id": release_id,
        "release_generator_source_binding": _source_binding(),
        "release_pin_is_terminal_one_way_leaf": True,
        "release_source_commit": release_source_commit,
        "schema_version": SCHEMA_VERSION,
        "status": TEST_PIN_STATUS,
        "t2_v05_manifest_raw_sha256": _sha256(t2_manifest_raw),
        "test_only_synthetic_evidence": True,
        "upstream_artifacts_bind_release_pin_raw_sha256": False,
    }
    payload["release_pin_payload_sha256"] = _payload_sha256(payload)
    raw = canonical_json_bytes(payload)
    if len(raw) > MAX_RELEASE_PIN_BYTES:
        raise EightSlotReleasePinV01Error("release pin exceeds its byte cap")
    return raw


def verify_eight_slot_release_pin_v01(
    raw: bytes,
    *,
    expected_release_pin_raw_sha256: str,
    **generation_inputs: Any,
) -> dict[str, Any]:
    """Regenerate the complete release pin and reject any byte drift."""

    expected_release_pin_raw_sha256 = _sha256_value(
        expected_release_pin_raw_sha256,
        name="trusted deployment release-pin hash",
    )
    if _sha256(raw) != expected_release_pin_raw_sha256:
        raise EightSlotReleasePinV01Error("release pin differs from the trusted deployment hash")
    pin = _strict_object(
        raw,
        name="T2 release pin",
        maximum_bytes=MAX_RELEASE_PIN_BYTES,
        canonical=True,
    )
    supplied = pin.get("release_pin_payload_sha256")
    _sha256_value(supplied, name="release pin payload hash")
    preimage = dict(pin)
    preimage.pop("release_pin_payload_sha256")
    if supplied != _payload_sha256(preimage):
        raise EightSlotReleasePinV01Error("release pin payload hash differs")
    expected = generate_eight_slot_release_pin_v01(**generation_inputs)
    if raw != expected:
        raise EightSlotReleasePinV01Error("release pin differs from complete regeneration")
    return pin
