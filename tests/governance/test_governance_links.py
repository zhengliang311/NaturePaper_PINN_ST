from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from scripts.validate_governance_links import validate_governance_links


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "validate_governance_links.py"


@pytest.fixture(name="tmp_path")
def workspace_tmp_path() -> Path:
    """Use a workspace-local root when the host pytest temp ACL is unavailable."""

    base = ROOT / "test-tmp-governance-links-v22"
    base.mkdir(exist_ok=True)
    path = base / uuid.uuid4().hex
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def gate_record(gate_id: str, stage_id: str) -> dict[str, object]:
    return {
        "record_type": "INSTANCE",
        "gate_id": gate_id,
        "stage_id": stage_id,
        "kind": "test",
        "owner_role": "OWNER",
        "reviewer_role": "REVIEWER",
        "criteria_source": f"criteria#{gate_id}",
        "evidence_report": f"reports/{gate_id}.yaml",
        "status": "DRAFT",
        "decision": "NOT_ASSESSED",
        "content_hash": None,
        "signoffs": [],
    }


def base_documents() -> tuple[
    dict[str, object], dict[str, object], list[dict[str, str]], dict[str, object]
]:
    pipeline = {
        "stages": [
            {
                "id": "P0",
                "required_gates_in": [],
                "gates_out": ["G0"],
            },
            {
                "id": "P1",
                "required_gates_in": ["G0"],
                "gates_out": ["GP1"],
            },
        ]
    }
    claims = {
        "claims": [
            {
                "id": "C-1",
                "required_gates": ["G0", "GP1"],
            }
        ]
    }
    gp_rows = [{"gate_id": "GP1", "stage_id": "P1", "claim_ids": "C-1"}]
    registry = {"gates": [gate_record("G0", "P0"), gate_record("GP1", "P1")]}
    return pipeline, claims, gp_rows, registry


def write_bundle(
    tmp_path: Path,
    pipeline: dict[str, object],
    claims: dict[str, object],
    gp_rows: list[dict[str, str]],
    registry: dict[str, object],
) -> Path:
    governance = tmp_path / "configs" / "governance"
    ledger = tmp_path / "evidence_ledger"
    governance.mkdir(parents=True)
    ledger.mkdir(parents=True)
    (governance / "pipeline_dag.yaml").write_text(
        json.dumps(pipeline, ensure_ascii=False), encoding="utf-8"
    )
    (ledger / "claim_evidence_ledger.yaml").write_text(
        json.dumps(claims, ensure_ascii=False), encoding="utf-8"
    )
    (governance / "gate_registry.yaml").write_text(
        json.dumps(registry, ensure_ascii=False), encoding="utf-8"
    )
    with (governance / "gp_test_matrix.csv").open(
        "w", encoding="utf-8", newline=""
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=["gate_id", "stage_id", "claim_ids"])
        writer.writeheader()
        writer.writerows(gp_rows)
    with (governance / "risk_register.csv").open(
        "w", encoding="utf-8", newline=""
    ) as stream:
        writer = csv.DictWriter(
            stream, fieldnames=["risk_id", "related_gates", "related_claims"]
        )
        writer.writeheader()
        writer.writerow({"risk_id": "R-001", "related_gates": "G0", "related_claims": "C-1"})
    return tmp_path


def error_codes(result: dict[str, object]) -> set[str]:
    errors = result["errors"]
    assert isinstance(errors, list)
    return {str(error["code"]) for error in errors}


def test_valid_cross_file_bundle_passes(tmp_path: Path) -> None:
    result = validate_governance_links(write_bundle(tmp_path, *base_documents()))
    assert result["valid"] is True
    assert result["errors"] == []
    assert result["summary"] == {
        "stage_count": 2,
        "registered_gate_count": 2,
        "claim_count": 1,
        "template_records_ignored": 0,
        "error_count": 0,
    }


def test_unregistered_produced_required_and_claim_gate_is_reported(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    registry["gates"] = [gate_record("GP1", "P1")]
    result = validate_governance_links(
        write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    )
    codes = error_codes(result)
    assert "UNREGISTERED_PRODUCED_GATE" in codes
    assert "UNREGISTERED_REQUIRED_GATE" in codes
    assert "UNREGISTERED_CLAIM_REQUIRED_GATE" in codes


def test_each_gate_has_exactly_one_pipeline_producer(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    stages = pipeline["stages"]
    assert isinstance(stages, list)
    stages.append({"id": "P2", "required_gates_in": [], "gates_out": ["GP1"]})
    result = validate_governance_links(
        write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    )
    assert "GATE_PRODUCER_COUNT" in error_codes(result)


def test_registry_stage_must_match_unique_producer(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    gates = registry["gates"]
    assert isinstance(gates, list)
    gates[1]["stage_id"] = "P0"
    result = validate_governance_links(
        write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    )
    codes = error_codes(result)
    assert "REGISTRY_STAGE_MISMATCH" in codes
    assert "GP_STAGE_MISMATCH" in codes


def test_gp_claim_ids_must_exist_in_claim_ledger(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    gp_rows[0]["claim_ids"] = "P-H1|P-H5"
    result = validate_governance_links(
        write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    )
    unknown = {
        error["claim_id"]
        for error in result["errors"]
        if error["code"] == "UNKNOWN_GP_CLAIM"
    }
    assert unknown == {"P-H1", "P-H5"}


def test_claim_required_gate_must_be_registered(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    claim_rows = claims["claims"]
    assert isinstance(claim_rows, list)
    claim_rows[0]["required_gates"] = ["G404"]
    result = validate_governance_links(
        write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    )
    assert "UNREGISTERED_CLAIM_REQUIRED_GATE" in error_codes(result)


def test_final_decision_requires_final_status_hash_and_both_signoffs(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    gates = registry["gates"]
    assert isinstance(gates, list)
    gates[1].update(
        {
            "status": "RUNNING",
            "decision": "PASSED",
            "content_hash": None,
            "signoffs": ["OWNER"],
        }
    )
    result = validate_governance_links(
        write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    )
    codes = error_codes(result)
    assert "PRE_FINAL_HAS_DECISION" in codes
    assert "FINAL_DECISION_WITH_NONFINAL_STATUS" in codes
    assert "FINAL_DECISION_MISSING_HASH" in codes
    assert "FINAL_DECISION_MISSING_SIGNOFF" in codes
    assert "INVALID_FINAL_SIGNOFF_RECORD" in codes
    assert "EVIDENCE_REPORT_MISSING" in codes


def test_final_gate_binds_decision_and_signoffs_to_evidence_bytes(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    evidence_bytes = b"gate_id: GP1\ndecision: PASSED\n"
    content_hash = hashlib.sha256(evidence_bytes).hexdigest()
    gates = registry["gates"]
    assert isinstance(gates, list)
    gates[1].update(
        {
            "status": "CLOSED",
            "decision": "PASSED",
            "content_hash": content_hash,
            "signoffs": [
                {
                    "role": "OWNER",
                    "signer_id": "owner-1",
                    "signed_at_utc": "2026-08-25T01:00:00Z",
                    "decision": "PASSED",
                    "content_hash_sha256": content_hash,
                },
                {
                    "role": "REVIEWER",
                    "signer_id": "reviewer-1",
                    "signed_at_utc": "2026-08-25T01:01:00Z",
                    "decision": "PASSED",
                    "content_hash_sha256": content_hash,
                },
            ],
        }
    )
    bundle = write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    evidence = bundle / "reports" / "GP1.yaml"
    evidence.parent.mkdir(parents=True)
    evidence.write_bytes(evidence_bytes)

    valid = validate_governance_links(bundle)
    assert valid["valid"] is True

    evidence.write_bytes(evidence_bytes + b"mutated: true\n")
    mutated = validate_governance_links(bundle)
    assert "EVIDENCE_REPORT_HASH_MISMATCH" in error_codes(mutated)

    evidence.write_bytes(evidence_bytes)
    registry_path = bundle / "configs" / "governance" / "gate_registry.yaml"
    registry_document = json.loads(registry_path.read_text(encoding="utf-8"))
    registry_document["gates"][1]["signoffs"][0]["content_hash_sha256"] = "b" * 64
    registry_path.write_text(json.dumps(registry_document), encoding="utf-8")
    bad_signature = validate_governance_links(bundle)
    assert "FINAL_SIGNOFF_HASH_MISMATCH" in error_codes(bad_signature)


def test_template_record_never_satisfies_gate_registration(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    gates = registry["gates"]
    assert isinstance(gates, list)
    gates[1]["record_type"] = "TEMPLATE"
    result = validate_governance_links(
        write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    )
    codes = error_codes(result)
    assert "TEMPLATE_DOES_NOT_REGISTER_GATE" in codes
    assert "UNREGISTERED_GP_GATE" in codes
    assert result["summary"]["template_records_ignored"] == 1


def test_cli_emits_json_and_strict_fails_on_broken_links(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    gp_rows[0]["claim_ids"] = "UNKNOWN"
    bundle = write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    relaxed = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(bundle)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    strict = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(bundle), "--strict"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    relaxed_payload = json.loads(relaxed.stdout)
    strict_payload = json.loads(strict.stdout)
    assert relaxed.returncode == 0
    assert strict.returncode != 0
    assert relaxed_payload["valid"] is False
    assert strict_payload == relaxed_payload
    assert "UNKNOWN_GP_CLAIM" in error_codes(strict_payload)


def test_risk_register_claim_and_gate_foreign_keys_fail_closed(tmp_path: Path) -> None:
    pipeline, claims, gp_rows, registry = base_documents()
    bundle = write_bundle(tmp_path, pipeline, claims, gp_rows, registry)
    risk_path = bundle / "configs" / "governance" / "risk_register.csv"
    with risk_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=["risk_id", "related_gates", "related_claims"]
        )
        writer.writeheader()
        writer.writerow(
            {
                "risk_id": "R-404",
                "related_gates": "G404",
                "related_claims": "C-404",
            }
        )

    result = validate_governance_links(bundle)

    codes = error_codes(result)
    assert "UNKNOWN_RISK_GATE" in codes
    assert "UNKNOWN_RISK_CLAIM" in codes
    assert result["valid"] is False
