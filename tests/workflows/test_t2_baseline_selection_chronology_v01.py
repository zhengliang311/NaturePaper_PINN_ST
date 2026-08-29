from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from collections.abc import Callable
from dataclasses import fields, replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cascade_pinn.sumo import baseline_selection_external_chronology_v01 as chronology
from cascade_pinn.sumo import baseline_selection_raw_replay_v05 as replay
from cascade_pinn.sumo.campaign_manifest_v05 import canonical_json_bytes
from cascade_pinn.sumo.native_result_adapter import SumoNativeResultEvidence
from cascade_pinn.sumo.test_only_signed_journal_v01 import (
    MAX_TEST_ONLY_JOURNAL_BYTES,
    MAX_TEST_ONLY_LINE_BYTES,
    build_test_only_key_registry_v01,
    build_test_only_registry_entry_v01,
    derive_test_only_ed25519_key_id_v01,
    make_test_only_unsigned_record_v01,
    sign_test_only_record_v01,
    verify_test_only_signed_journal_v01,
)

ROOT = Path(__file__).resolve().parents[2]


def _load_native_fixture_module() -> ModuleType:
    path = ROOT / "tests/sumo/test_native_result_adapter.py"
    spec = importlib.util.spec_from_file_location("_chronology_native_fixture", path)
    if spec is None or spec.loader is None:  # pragma: no cover - static repository invariant
        raise RuntimeError("cannot load native-result fixture module")
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


NATIVE_FIXTURES = _load_native_fixture_module()
PayloadMutation = Callable[[str, str | None, dict[str, Any]], None]


def _load_cli_module() -> ModuleType:
    path = ROOT / "scripts/remote/verify_t2_baseline_selection_chronology_v01.py"
    spec = importlib.util.spec_from_file_location("_chronology_cli", path)
    if spec is None or spec.loader is None:  # pragma: no cover - static repository invariant
        raise RuntimeError("cannot load chronology CLI module")
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


CHRONOLOGY_CLI = _load_cli_module()


@pytest.fixture(scope="module")
def baseline_bundle() -> tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes]:
    evidence, source_commit = NATIVE_FIXTURES._baseline_selection_fixture()
    candidate_raw = replay.generate_baseline_selection_candidate_v05(
        evidence=evidence,
        generator_source_commit=source_commit,
    )
    return evidence, source_commit, candidate_raw


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _terminal_hashes(native: SumoNativeResultEvidence) -> dict[str, str]:
    return {field.name: _sha256(getattr(native, field.name)) for field in fields(native)}


def _execution_roster_hash(execution_ids: list[str]) -> str:
    return _sha256(
        canonical_json_bytes(
            {
                "execution_ids": execution_ids,
                "schema_version": chronology.EXECUTION_ROSTER_IDENTITY_SCHEMA_VERSION,
            }
        )
    )


def _identifier_roster_hash(values: list[str], *, roster_type: str) -> str:
    return _sha256(
        canonical_json_bytes({"identifiers": values, "roster_type": roster_type})
    )


def _locked_manifest(
    candidate_raw: bytes,
    *,
    clusters: list[str] | None = None,
) -> bytes:
    return canonical_json_bytes(
        {
            "locked_parent_event_cluster_ids": clusters or ["locked-event-cluster-001"],
            "locked_result_artifact_raw_sha256_values": ["a" * 64, "b" * 64],
            "locked_result_release_id": "locked-release-001",
            "primary_comparator_candidate_raw_sha256": _sha256(candidate_raw),
            "schema_version": chronology.LOCKED_RESULT_IDENTITY_SCHEMA_VERSION,
        }
    )


def _signed_bundle(
    *,
    evidence: replay.BaselineSelectionRawEvidenceV05,
    candidate_raw: bytes,
    mutation: PayloadMutation | None = None,
    authority_rows_mode: str = "COMPLETE",
    terminal_rows_mode: str = "COMPLETE",
    outcome_before_freeze: bool = False,
    locked_manifest_raw: bytes | None = None,
    locked_release_before_primary: bool = False,
    signing_domain: str = chronology.TEST_ONLY_DOMAIN,
    signing_purpose: str = chronology.TEST_ONLY_PURPOSE,
    registry_purpose: str | None = None,
    registry_seed: bytes | None = None,
    equal_boundary_or_null: str | None = None,
) -> tuple[bytes, bytes]:
    seed = bytes(range(32))
    registry_seed = seed if registry_seed is None else registry_seed
    signing_key = Ed25519PrivateKey.from_private_bytes(seed)
    signing_public = signing_key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    registry_key = Ed25519PrivateKey.from_private_bytes(registry_seed)
    registry_public = registry_key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    issuer_key_id = derive_test_only_ed25519_key_id_v01(signing_public)
    entry = build_test_only_registry_entry_v01(
        public_key_raw=registry_public,
        purpose=registry_purpose or signing_purpose,
        not_before_unix_ns=1,
        not_after_unix_ns=10_000,
    )
    registry_raw = build_test_only_key_registry_v01(entries=[entry])
    signed_lines: list[bytes] = []
    stage_times = {
        "INPUTS_FROZEN": 100,
        "CALIBRATION_AUTHORITY_ISSUED": 200,
        "CALIBRATION_AUTHORITIES_ISSUED": 300,
        "CALIBRATION_EXECUTION_TERMINAL": 400,
        "CALIBRATION_EVIDENCE_CLOSED": 500,
        "PRIMARY_COMPARATOR_COMMITTED": 600,
        "LOCKED_RESULTS_RELEASED": 700,
    }
    equal_boundary_later_stage = {
        "FREEZE_AUTHORITY": "CALIBRATION_AUTHORITY_ISSUED",
        "AUTHORITY_CLOSURE": "CALIBRATION_AUTHORITIES_ISSUED",
        "CLOSURE_TERMINAL": "CALIBRATION_EXECUTION_TERMINAL",
        "TERMINAL_EVIDENCE": "CALIBRATION_EVIDENCE_CLOSED",
        "EVIDENCE_PRIMARY": "PRIMARY_COMPARATOR_COMMITTED",
        "PRIMARY_LOCKED": "LOCKED_RESULTS_RELEASED",
    }
    equal_boundary_earlier_stage = {
        "FREEZE_AUTHORITY": "INPUTS_FROZEN",
        "AUTHORITY_CLOSURE": "CALIBRATION_AUTHORITY_ISSUED",
        "CLOSURE_TERMINAL": "CALIBRATION_AUTHORITIES_ISSUED",
        "TERMINAL_EVIDENCE": "CALIBRATION_EXECUTION_TERMINAL",
        "EVIDENCE_PRIMARY": "CALIBRATION_EVIDENCE_CLOSED",
        "PRIMARY_LOCKED": "PRIMARY_COMPARATOR_COMMITTED",
    }
    if equal_boundary_or_null is not None:
        stage_times[equal_boundary_later_stage[equal_boundary_or_null]] = stage_times[
            equal_boundary_earlier_stage[equal_boundary_or_null]
        ]

    def append(stage: str, payload: dict[str, Any], execution_id: str | None = None) -> str:
        if mutation is not None:
            mutation(stage, execution_id, payload)
        previous = _sha256(signed_lines[-1]) if signed_lines else None
        record_time = stage_times[stage]
        unsigned = make_test_only_unsigned_record_v01(
            event_time_unix_ns=record_time,
            issuer_key_id=issuer_key_id,
            issuer_purpose=signing_purpose,
            journal_index=len(signed_lines),
            journal_time_unix_ns=record_time,
            payload=payload,
            previous_signed_line_sha256_or_null=previous,
        )
        line = sign_test_only_record_v01(
            unsigned_record=unsigned,
            ed25519_seed_raw=seed,
            domain=signing_domain,
        )
        signed_lines.append(line)
        return _sha256(line)

    roster = json.loads(evidence.calibration_roster_raw)
    candidate = json.loads(candidate_raw)
    executions = roster["execution_records"]
    execution_ids = [row["execution_id"] for row in executions]
    execution_roster_hash = _execution_roster_hash(execution_ids)
    input_index_raw = chronology.derive_preoutcome_evidence_index_raw_v01(
        evidence=evidence
    )
    input_index_hash = _sha256(input_index_raw)
    primary_payload = {
        "diagnostic_primary_comparator_method_id_or_null": candidate[
            "diagnostic_primary_comparator_method_id_or_null"
        ],
        "exact_primary_co_winner_method_ids": candidate[
            "exact_primary_co_winner_method_ids"
        ],
        "record_type": "PRIMARY_COMPARATOR_COMMITTED",
        "selection_candidate_raw_sha256": _sha256(candidate_raw),
    }
    if outcome_before_freeze:
        append("PRIMARY_COMPARATOR_COMMITTED", dict(primary_payload))
    append(
        "INPUTS_FROZEN",
        {
            "calibration_execution_count": len(execution_ids),
            "calibration_execution_roster_raw_sha256": execution_roster_hash,
            "calibration_roster_id": roster["roster_id"],
            "comparator_universe_id": json.loads(evidence.comparator_registry_raw)[
                "comparator_universe_id"
            ],
            "input_evidence_index_raw_sha256": input_index_hash,
            "record_type": "INPUTS_FROZEN",
        },
    )
    authority_rows = list(executions)
    if authority_rows_mode == "MISSING_LAST":
        authority_rows = authority_rows[:-1]
    elif authority_rows_mode == "DUPLICATE_FIRST":
        authority_rows[-1] = authority_rows[0]
    elif authority_rows_mode == "REVERSED":
        authority_rows.reverse()
    authority_hashes: dict[str, str] = {}
    for execution in authority_rows:
        execution_id = execution["execution_id"]
        authority_hashes[execution_id] = append(
            "CALIBRATION_AUTHORITY_ISSUED",
            {
                "attempt_id": execution["attempt_id"],
                "attempt_index": 1,
                "calibration_case_id": execution["calibration_case_id"],
                "execution_id": execution_id,
                "input_evidence_index_raw_sha256": input_index_hash,
                "method_id": execution["method_id"],
                "record_type": "CALIBRATION_AUTHORITY_ISSUED",
                "run_authority_raw_sha256": execution[
                    "expected_run_authority_raw_sha256"
                ],
                "scientific_input_manifest_raw_sha256": execution[
                    "expected_scientific_input_manifest_raw_sha256"
                ],
            },
            execution_id,
        )
    append(
        "CALIBRATION_AUTHORITIES_ISSUED",
        {
            "authority_execution_roster_raw_sha256": _execution_roster_hash(
                [row["execution_id"] for row in authority_rows]
            ),
            "authority_record_count": len(authority_rows),
            "final_authority_signed_line_sha256": _sha256(signed_lines[-1]),
            "record_type": "CALIBRATION_AUTHORITIES_ISSUED",
        },
    )
    terminal_rows = list(executions)
    if terminal_rows_mode == "MISSING_LAST":
        terminal_rows = terminal_rows[:-1]
    elif terminal_rows_mode == "DUPLICATE_FIRST":
        terminal_rows[-1] = terminal_rows[0]
    elif terminal_rows_mode == "REVERSED":
        terminal_rows.reverse()
    for execution in terminal_rows:
        execution_id = execution["execution_id"]
        append(
            "CALIBRATION_EXECUTION_TERMINAL",
            {
                "authority_signed_line_sha256": authority_hashes.get(
                    execution_id, "0" * 64
                ),
                "execution_id": execution_id,
                "native_raw_evidence_sha256_by_role": _terminal_hashes(
                    evidence.native_evidence_by_execution_id[execution_id]
                ),
                "record_type": "CALIBRATION_EXECUTION_TERMINAL",
            },
            execution_id,
        )
    append(
        "CALIBRATION_EVIDENCE_CLOSED",
        {
            "final_terminal_signed_line_sha256": _sha256(signed_lines[-1]),
            "record_type": "CALIBRATION_EVIDENCE_CLOSED",
            "terminal_execution_roster_raw_sha256": _execution_roster_hash(
                [row["execution_id"] for row in terminal_rows]
            ),
            "terminal_record_count": len(terminal_rows),
        },
    )
    locked_payload: dict[str, Any] | None = None
    if locked_manifest_raw is not None:
        locked = json.loads(locked_manifest_raw)
        locked_payload = {
            "locked_parent_event_cluster_count": len(
                locked["locked_parent_event_cluster_ids"]
            ),
            "locked_parent_event_cluster_roster_raw_sha256": _identifier_roster_hash(
                locked["locked_parent_event_cluster_ids"],
                roster_type="LOCKED_PARENT_EVENT_CLUSTERS",
            ),
            "locked_result_artifact_count": len(
                locked["locked_result_artifact_raw_sha256_values"]
            ),
            "locked_result_artifact_roster_raw_sha256": _identifier_roster_hash(
                locked["locked_result_artifact_raw_sha256_values"],
                roster_type="LOCKED_RESULT_ARTIFACT_SHA256_VALUES",
            ),
            "locked_result_identity_manifest_raw_sha256": _sha256(locked_manifest_raw),
            "locked_result_release_id": locked["locked_result_release_id"],
            "primary_comparator_candidate_raw_sha256": _sha256(candidate_raw),
            "record_type": "LOCKED_RESULTS_RELEASED",
        }
    if locked_payload is not None and locked_release_before_primary:
        append("LOCKED_RESULTS_RELEASED", dict(locked_payload))
    if not outcome_before_freeze:
        append("PRIMARY_COMPARATOR_COMMITTED", dict(primary_payload))
    if locked_payload is not None and not locked_release_before_primary:
        append("LOCKED_RESULTS_RELEASED", dict(locked_payload))
    return b"".join(signed_lines), registry_raw


def _verify(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
    **journal_kwargs: Any,
) -> chronology.BaselineSelectionExternalChronologyVerificationV01:
    evidence, source_commit, candidate_raw = baseline_bundle
    journal_raw, registry_raw = _signed_bundle(
        evidence=evidence,
        candidate_raw=candidate_raw,
        **journal_kwargs,
    )
    return chronology.verify_test_only_baseline_selection_chronology_v01(
        journal_raw=journal_raw,
        key_registry_raw=registry_raw,
        selection_candidate_raw=candidate_raw,
        evidence=evidence,
        expected_generator_source_commit=source_commit,
        verification_time_unix_ns=900,
        locked_result_identity_manifest_raw_or_null=journal_kwargs.get(
            "locked_manifest_raw"
        ),
    )


def test_complete_signed_chronology_is_structurally_valid_but_never_authorizing(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
) -> None:
    result = _verify(baseline_bundle)
    report = json.loads(result.report_raw)
    assert result.test_only_signed_chronology_structurally_valid is True
    assert result.production_or_trusted_chronology_established is False
    assert result.formal_baseline_selection_admission is False
    assert result.scientific_inference_supported is False
    assert result.authorizes_sumo_execution is False
    assert result.authorizes_pinn_execution is False
    assert report["test_only_signed_chronology_structurally_valid"] is True
    assert report["no_hidden_prior_attempts_established"] is False
    assert report["trusted_failure_attribution_established"] is False
    assert report["trusted_launcher_input_consumption_established"] is False
    assert all(
        value is False or value is None for value in report["admission_policy"].values()
    )
    assert "selected_method_id" not in result.report_raw.decode("ascii")
    assert '"strongest_method_id"' not in result.report_raw.decode("ascii")


def test_execution_groups_may_share_time_internally_but_all_boundaries_are_strict(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
) -> None:
    evidence, _source_commit, candidate_raw = baseline_bundle
    journal_raw, registry_raw = _signed_bundle(
        evidence=evidence,
        candidate_raw=candidate_raw,
    )
    verified = verify_test_only_signed_journal_v01(
        journal_raw=journal_raw,
        registry_raw=registry_raw,
        expected_domain=chronology.TEST_ONLY_DOMAIN,
        expected_purpose=chronology.TEST_ONLY_PURPOSE,
        verification_time_unix_ns=900,
    )
    records_by_type: dict[str, list[int]] = {}
    for record in verified.records:
        record_type = json.loads(record.payload_canonical_json_line)["record_type"]
        records_by_type.setdefault(record_type, []).append(record.journal_time_unix_ns)
    assert len(set(records_by_type["CALIBRATION_AUTHORITY_ISSUED"])) == 1
    assert len(set(records_by_type["CALIBRATION_EXECUTION_TERMINAL"])) == 1
    _verify(baseline_bundle)


@pytest.mark.parametrize(
    "equal_boundary",
    [
        "FREEZE_AUTHORITY",
        "AUTHORITY_CLOSURE",
        "CLOSURE_TERMINAL",
        "TERMINAL_EVIDENCE",
        "EVIDENCE_PRIMARY",
        "PRIMARY_LOCKED",
    ],
)
def test_same_time_or_intersecting_semantic_group_boundary_fails_closed(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
    equal_boundary: str,
) -> None:
    _evidence, _source_commit, candidate_raw = baseline_bundle
    kwargs: dict[str, Any] = {"equal_boundary_or_null": equal_boundary}
    if equal_boundary == "PRIMARY_LOCKED":
        kwargs["locked_manifest_raw"] = _locked_manifest(candidate_raw)
    with pytest.raises(
        chronology.BaselineSelectionExternalChronologyV01Error,
        match="strict verified journal_time_unix_ns boundary",
    ):
        _verify(baseline_bundle, **kwargs)


def test_external_preoutcome_index_is_canonical_hash_bound_not_line_embedded(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
) -> None:
    evidence, _source_commit, candidate_raw = baseline_bundle
    first = chronology.derive_preoutcome_evidence_index_raw_v01(evidence=evidence)
    second = chronology.derive_preoutcome_evidence_index_raw_v01(evidence=evidence)
    assert first == second == canonical_json_bytes(json.loads(first))
    journal_raw, _registry_raw = _signed_bundle(
        evidence=evidence,
        candidate_raw=candidate_raw,
    )
    first_payload = json.loads(journal_raw.splitlines()[0])["payload"]
    assert first_payload["input_evidence_index_raw_sha256"] == _sha256(first)
    assert "input_evidence_index" not in first_payload


def test_payload_schema_closes_full_external_index_and_exact_twelve_native_roles() -> None:
    schema = json.loads(chronology.DEFAULT_PAYLOAD_SCHEMA.read_bytes())
    definitions = schema["$defs"]
    index = definitions["preoutcome_evidence_index"]
    expected_index_fields = {
        "baseline_raw_replay_contract_raw_sha256",
        "calibration_case_artifact_raw_sha256_by_case",
        "calibration_roster_raw_sha256",
        "comparator_artifact_raw_sha256_by_method",
        "comparator_registry_raw_sha256",
        "locked_design_artifact_raw_sha256_by_role",
        "main_experiment_template_raw_sha256",
        "native_adapter_contract_raw_sha256",
        "run_authority_raw_sha256_by_execution_id",
        "schema_version",
        "scientific_input_manifest_raw_sha256_by_execution_id",
    }
    assert index["additionalProperties"] is False
    assert set(index["properties"]) == set(index["required"]) == expected_index_fields
    assert index["maxProperties"] == index["minProperties"] == 11
    role_expectations = {
        "calibration_case_artifact_hashes": 9,
        "comparator_artifact_hashes": 6,
        "locked_design_artifact_hashes": 9,
    }
    for definition_name, count in role_expectations.items():
        definition = definitions[definition_name]
        assert definition["additionalProperties"] is False
        assert set(definition["properties"]) == set(definition["required"])
        assert definition["maxProperties"] == definition["minProperties"] == count
    native = definitions["native_raw_evidence_hashes"]
    expected_native_roles = {field.name for field in fields(SumoNativeResultEvidence)}
    assert len(expected_native_roles) == 12
    assert native["additionalProperties"] is False
    assert set(native["properties"]) == set(native["required"]) == expected_native_roles
    assert native["maxProperties"] == native["minProperties"] == 12
    for map_name in (
        "calibration_case_artifact_map",
        "comparator_artifact_map",
        "execution_hash_map",
    ):
        assert definitions[map_name]["additionalProperties"] is False
        assert definitions[map_name]["maxProperties"] == chronology.MAX_CHRONOLOGY_EXECUTIONS


def test_execution_domain_fails_before_index_build_and_does_not_claim_v05_full_domain(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
) -> None:
    evidence, _source_commit, _candidate_raw = baseline_bundle
    roster = json.loads(evidence.calibration_roster_raw)
    first_execution = roster["execution_records"][0]
    roster["execution_records"] = [
        {**first_execution, "execution_id": f"oversize-execution-{index:04d}"}
        for index in range(chronology.MAX_CHRONOLOGY_EXECUTIONS + 1)
    ]
    oversized = replace(
        evidence,
        calibration_roster_raw=canonical_json_bytes(roster),
        scientific_input_manifest_raw_by_execution_id={},
    )
    with pytest.raises(
        chronology.BaselineSelectionExternalChronologyV01Error,
        match="explicit TEST_ONLY chronology domain",
    ):
        chronology.derive_preoutcome_evidence_index_raw_v01(evidence=oversized)
    contract = json.loads(chronology.DEFAULT_CONTRACT.read_bytes())
    scale = contract["diagnostic_scale_domain"]
    assert chronology.MAX_CHRONOLOGY_EXECUTIONS == 512
    assert chronology.MAX_CHRONOLOGY_EXECUTIONS < replay.MAX_EXECUTIONS
    assert scale["claim_covers_full_baseline_v0_5_execution_domain"] is False


def test_maximum_chronology_domain_fits_shared_line_and_total_journal_caps() -> None:
    seed = b"z" * 32
    public = Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    key_id = derive_test_only_ed25519_key_id_v01(public)
    registry_raw = build_test_only_key_registry_v01(
        entries=[
            build_test_only_registry_entry_v01(
                public_key_raw=public,
                purpose=chronology.TEST_ONLY_PURPOSE,
                not_before_unix_ns=1,
                not_after_unix_ns=10_000,
            )
        ]
    )
    lines: list[bytes] = []

    def append(payload: dict[str, Any], *, record_time: int) -> str:
        unsigned = make_test_only_unsigned_record_v01(
            event_time_unix_ns=record_time,
            issuer_key_id=key_id,
            issuer_purpose=chronology.TEST_ONLY_PURPOSE,
            journal_index=len(lines),
            journal_time_unix_ns=record_time,
            payload=payload,
            previous_signed_line_sha256_or_null=(
                _sha256(lines[-1]) if lines else None
            ),
        )
        line = sign_test_only_record_v01(
            unsigned_record=unsigned,
            ed25519_seed_raw=seed,
            domain=chronology.TEST_ONLY_DOMAIN,
        )
        lines.append(line)
        return _sha256(line)

    execution_ids = [
        f"e{index:03d}" + "x" * 252
        for index in range(chronology.MAX_CHRONOLOGY_EXECUTIONS)
    ]
    roster_hash = _execution_roster_hash(execution_ids)
    maximum_identifier = "m" * 256
    append(
        {
            "calibration_execution_count": chronology.MAX_CHRONOLOGY_EXECUTIONS,
            "calibration_execution_roster_raw_sha256": roster_hash,
            "calibration_roster_id": maximum_identifier,
            "comparator_universe_id": maximum_identifier,
            "input_evidence_index_raw_sha256": "1" * 64,
            "record_type": "INPUTS_FROZEN",
        },
        record_time=100,
    )
    authority_hashes: dict[str, str] = {}
    for execution_id in execution_ids:
        authority_hashes[execution_id] = append(
            {
                "attempt_id": maximum_identifier,
                "attempt_index": 1,
                "calibration_case_id": maximum_identifier,
                "execution_id": execution_id,
                "input_evidence_index_raw_sha256": "1" * 64,
                "method_id": maximum_identifier,
                "record_type": "CALIBRATION_AUTHORITY_ISSUED",
                "run_authority_raw_sha256": "2" * 64,
                "scientific_input_manifest_raw_sha256": "3" * 64,
            },
            record_time=200,
        )
    append(
        {
            "authority_execution_roster_raw_sha256": roster_hash,
            "authority_record_count": chronology.MAX_CHRONOLOGY_EXECUTIONS,
            "final_authority_signed_line_sha256": _sha256(lines[-1]),
            "record_type": "CALIBRATION_AUTHORITIES_ISSUED",
        },
        record_time=300,
    )
    native_roles = {field.name: "4" * 64 for field in fields(SumoNativeResultEvidence)}
    for execution_id in execution_ids:
        append(
            {
                "authority_signed_line_sha256": authority_hashes[execution_id],
                "execution_id": execution_id,
                "native_raw_evidence_sha256_by_role": native_roles,
                "record_type": "CALIBRATION_EXECUTION_TERMINAL",
            },
            record_time=400,
        )
    append(
        {
            "final_terminal_signed_line_sha256": _sha256(lines[-1]),
            "record_type": "CALIBRATION_EVIDENCE_CLOSED",
            "terminal_execution_roster_raw_sha256": roster_hash,
            "terminal_record_count": chronology.MAX_CHRONOLOGY_EXECUTIONS,
        },
        record_time=500,
    )
    append(
        {
            "diagnostic_primary_comparator_method_id_or_null": None,
            "exact_primary_co_winner_method_ids": [
                f"w{index:03d}" + "y" * 252 for index in range(128)
            ],
            "record_type": "PRIMARY_COMPARATOR_COMMITTED",
            "selection_candidate_raw_sha256": "5" * 64,
        },
        record_time=600,
    )
    append(
        {
            "locked_parent_event_cluster_count": 4096,
            "locked_parent_event_cluster_roster_raw_sha256": "6" * 64,
            "locked_result_artifact_count": 4096,
            "locked_result_artifact_roster_raw_sha256": "7" * 64,
            "locked_result_identity_manifest_raw_sha256": "8" * 64,
            "locked_result_release_id": maximum_identifier,
            "primary_comparator_candidate_raw_sha256": "5" * 64,
            "record_type": "LOCKED_RESULTS_RELEASED",
        },
        record_time=700,
    )
    journal_raw = b"".join(lines)
    assert max(map(len, lines)) <= MAX_TEST_ONLY_LINE_BYTES
    assert len(journal_raw) <= MAX_TEST_ONLY_JOURNAL_BYTES
    assert chronology.MAX_CHRONOLOGY_EXECUTIONS < replay.MAX_EXECUTIONS
    verified = verify_test_only_signed_journal_v01(
        journal_raw=journal_raw,
        registry_raw=registry_raw,
        expected_domain=chronology.TEST_ONLY_DOMAIN,
        expected_purpose=chronology.TEST_ONLY_PURPOSE,
        verification_time_unix_ns=900,
    )
    assert verified.record_count == 2 * chronology.MAX_CHRONOLOGY_EXECUTIONS + 5


@pytest.mark.parametrize(
    ("authority_mode", "terminal_mode"),
    [
        ("REVERSED", "COMPLETE"),
        ("DUPLICATE_FIRST", "COMPLETE"),
        ("MISSING_LAST", "COMPLETE"),
        ("COMPLETE", "REVERSED"),
        ("COMPLETE", "DUPLICATE_FIRST"),
        ("COMPLETE", "MISSING_LAST"),
    ],
)
def test_reordered_duplicate_missing_or_partial_matrix_fails_closed(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
    authority_mode: str,
    terminal_mode: str,
) -> None:
    with pytest.raises(chronology.BaselineSelectionExternalChronologyV01Error):
        _verify(
            baseline_bundle,
            authority_rows_mode=authority_mode,
            terminal_rows_mode=terminal_mode,
        )


def test_outcome_before_freeze_fails_closed(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
) -> None:
    with pytest.raises(chronology.BaselineSelectionExternalChronologyV01Error):
        _verify(baseline_bundle, outcome_before_freeze=True)


@pytest.mark.parametrize("attack", ["WINNER_INJECTION", "BOOL_AS_INT", "UNKNOWN_FIELD"])
def test_authority_payload_cannot_receive_outcomes_bool_as_int_or_unknown_fields(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
    attack: str,
) -> None:
    changed = False

    def mutation(stage: str, _execution_id: str | None, payload: dict[str, Any]) -> None:
        nonlocal changed
        if stage != "CALIBRATION_AUTHORITY_ISSUED" or changed:
            return
        changed = True
        if attack == "WINNER_INJECTION":
            payload["exact_primary_co_winner_method_ids"] = ["invented_winner"]
        elif attack == "BOOL_AS_INT":
            payload["attempt_index"] = True
        else:
            payload["caller_declared_trusted"] = True

    with pytest.raises(chronology.BaselineSelectionExternalChronologyV01Error):
        _verify(baseline_bundle, mutation=mutation)


def test_candidate_mutation_fails_complete_raw_regeneration(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
) -> None:
    evidence, source_commit, candidate_raw = baseline_bundle
    journal_raw, registry_raw = _signed_bundle(
        evidence=evidence,
        candidate_raw=candidate_raw,
    )
    candidate = json.loads(candidate_raw)
    candidate["status"] = "MUTATED"
    mutated = canonical_json_bytes(candidate)
    with pytest.raises(chronology.BaselineSelectionExternalChronologyV01Error):
        chronology.verify_test_only_baseline_selection_chronology_v01(
            journal_raw=journal_raw,
            key_registry_raw=registry_raw,
            selection_candidate_raw=mutated,
            evidence=evidence,
            expected_generator_source_commit=source_commit,
            verification_time_unix_ns=900,
        )


@pytest.mark.parametrize(
    "journal_kwargs",
    [
        {"signing_domain": "TEST_ONLY/WRONG_DOMAIN"},
        {
            "signing_purpose": "TEST_ONLY_WRONG_PURPOSE",
            "registry_purpose": "TEST_ONLY_WRONG_PURPOSE",
        },
        {"registry_seed": b"x" * 32},
    ],
)
def test_wrong_domain_purpose_or_key_fails_closed(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
    journal_kwargs: dict[str, Any],
) -> None:
    with pytest.raises(chronology.BaselineSelectionExternalChronologyV01Error):
        _verify(baseline_bundle, **journal_kwargs)


def test_signed_line_tamper_and_raw_reorder_fail_closed(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
) -> None:
    evidence, source_commit, candidate_raw = baseline_bundle
    journal_raw, registry_raw = _signed_bundle(
        evidence=evidence,
        candidate_raw=candidate_raw,
    )
    needle = _sha256(candidate_raw).encode("ascii")
    replacement = ("0" if needle[:1] != b"0" else "1").encode("ascii") + needle[1:]
    tampered = journal_raw.replace(needle, replacement, 1)
    lines = journal_raw.splitlines(keepends=True)
    reordered = b"".join([lines[1], lines[0], *lines[2:]])
    for attacked in (tampered, reordered, journal_raw + lines[-1]):
        with pytest.raises(chronology.BaselineSelectionExternalChronologyV01Error):
            chronology.verify_test_only_baseline_selection_chronology_v01(
                journal_raw=attacked,
                key_registry_raw=registry_raw,
                selection_candidate_raw=candidate_raw,
                evidence=evidence,
                expected_generator_source_commit=source_commit,
                verification_time_unix_ns=900,
            )


def test_locked_release_is_optional_postcommit_and_cluster_separated(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
) -> None:
    _evidence, _source_commit, candidate_raw = baseline_bundle
    manifest_raw = _locked_manifest(candidate_raw)
    report = json.loads(
        _verify(baseline_bundle, locked_manifest_raw=manifest_raw).report_raw
    )
    assert report["locked_results_release_present"] is True
    with pytest.raises(chronology.BaselineSelectionExternalChronologyV01Error):
        _verify(
            baseline_bundle,
            locked_manifest_raw=manifest_raw,
            locked_release_before_primary=True,
        )
    overlap = _locked_manifest(candidate_raw, clusters=["event-cluster-001"])
    with pytest.raises(
        chronology.BaselineSelectionExternalChronologyV01Error,
        match="clusters overlap",
    ):
        _verify(baseline_bundle, locked_manifest_raw=overlap)


def test_cli_success_is_fixed_non_authorizing_exit_three_and_failure_is_two(
    baseline_bundle: tuple[replay.BaselineSelectionRawEvidenceV05, str, bytes],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    evidence, source_commit, candidate_raw = baseline_bundle
    journal_raw, registry_raw = _signed_bundle(
        evidence=evidence,
        candidate_raw=candidate_raw,
    )
    (tmp_path / "journal.jsonl").write_bytes(journal_raw)
    (tmp_path / "registry.json").write_bytes(registry_raw)
    (tmp_path / "candidate.json").write_bytes(candidate_raw)
    manifest = {
        "evidence_paths": {},
        "expected_generator_source_commit": source_commit,
        "journal_path": "journal.jsonl",
        "key_registry_path": "registry.json",
        "locked_result_identity_manifest_path_or_null": None,
        "schema_version": CHRONOLOGY_CLI.BUNDLE_SCHEMA_VERSION,
        "selection_candidate_path": "candidate.json",
        "verification_time_unix_ns": 900,
    }
    monkeypatch.setattr(
        CHRONOLOGY_CLI,
        "_load_manifest",
        lambda _path: (manifest, tmp_path),
    )
    monkeypatch.setattr(
        CHRONOLOGY_CLI,
        "_load_evidence",
        lambda _base, _paths: evidence,
    )
    output = tmp_path / "report.json"
    assert (
        CHRONOLOGY_CLI.main(
            ["--bundle-manifest", str(tmp_path / "ignored.json"), "--output", str(output)]
        )
        == 3
    )
    assert json.loads(output.read_bytes())["test_only_signed_chronology_structurally_valid"]
    monkeypatch.undo()
    assert (
        CHRONOLOGY_CLI.main(["--bundle-manifest", str(tmp_path / "missing.json")]) == 2
    )
