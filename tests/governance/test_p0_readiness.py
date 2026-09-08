from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path
from typing import Any

import pytest

import scripts.verify_p0_readiness as verifier

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(name="tmp_path")
def workspace_tmp_path() -> Path:
    """Use a workspace-local root when the host pytest temp ACL is unavailable."""

    base = ROOT / "test-tmp-p0-readiness-v22"
    base.mkdir(exist_ok=True)
    path = base / uuid.uuid4().hex
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def gate_record(gate_id: str, content_hash: str) -> dict[str, Any]:
    return {
        "record_type": "INSTANCE",
        "gate_id": gate_id,
        "stage_id": "P0",
        "kind": "governance",
        "owner_role": "PI",
        "reviewer_role": "STAT",
        "criteria_source": f"criteria#{gate_id}",
        "evidence_report": f"reports/gates/{gate_id}.yaml",
        "status": "CLOSED",
        "decision": "PASSED",
        "content_hash": content_hash,
        "signoffs": [
            {
                "role": "PI",
                "signer_id": "pi-1",
                "signed_at_utc": "2026-08-25T01:04:00Z",
                "decision": "PASSED",
                "content_hash_sha256": content_hash,
            },
            {
                "role": "STAT",
                "signer_id": "stat-1",
                "signed_at_utc": "2026-08-25T01:04:00Z",
                "decision": "PASSED",
                "content_hash_sha256": content_hash,
            },
        ],
    }


def build_ready_bundle(root: Path) -> None:
    for relative in verifier.REQUIRED:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() in {".yaml", ".yml", ".json"}:
            write_json(path, {"status": "FROZEN", "value": "SET"})
        elif path.suffix.lower() == ".csv":
            path.write_text("field\nSET\n", encoding="utf-8")
        else:
            path.write_text("complete\n", encoding="utf-8")

    project = {
        "status": "FROZEN",
        "frozen_at_utc": "2026-08-25T01:02:03Z",
        "freeze_hash_sha256": "",
        "freeze_hash_policy": json.loads(
            json.dumps(verifier.PROJECT_FREEZE_HASH_POLICY)
        ),
        "locked_registries": {
            "pipeline": "configs/governance/pipeline_dag.yaml",
            "gates": "configs/governance/gate_registry.yaml",
            "claims": "evidence_ledger/claim_evidence_ledger.yaml",
        },
        "readiness_checks": {
            name: True for name in sorted(verifier.REQUIRED_PROJECT_READINESS_CHECKS)
        },
        "approvals": {
            "required_roles": sorted(verifier.REQUIRED_PROJECT_APPROVAL_ROLES),
            "decision": "APPROVED",
            "signoffs": [],
        },
    }
    freeze_hash = verifier.canonical_project_freeze_hash(project)
    project["freeze_hash_sha256"] = freeze_hash
    project["approvals"]["signoffs"] = [
        {
            "role": role,
            "signer_id": f"{role.casefold()}-1",
            "signed_at_utc": "2026-08-25T01:03:00Z",
            "decision": "APPROVED",
            "content_hash_sha256": freeze_hash,
        }
        for role in sorted(verifier.REQUIRED_PROJECT_APPROVAL_ROLES)
    ]
    write_json(root / verifier.PROJECT_FREEZE_RELATIVE, project)

    pipeline = {
        "stages": [
            {
                "id": "P0",
                "name": "P0 governance freeze",
                "depends_on": [],
                "required_gates_in": [],
                "gates_out": ["G0", "GP0"],
                "lifecycle_status": "CLOSED",
                "gate_decision": "PASSED",
            }
        ]
    }
    write_json(root / verifier.PIPELINE_RELATIVE, pipeline)

    evidence_hashes: dict[str, str] = {}
    for gate_id in verifier.P0_GATE_IDS:
        evidence = root / "reports" / "gates" / f"{gate_id}.yaml"
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_text(f"gate_id: {gate_id}\ndecision: PASSED\n", encoding="utf-8")
        evidence_hashes[gate_id] = hashlib.sha256(evidence.read_bytes()).hexdigest()

    registry = {
        "status": "FROZEN",
        "gates": [
            gate_record("G0", evidence_hashes["G0"]),
            gate_record("GP0", evidence_hashes["GP0"]),
            {
                "record_type": "TEMPLATE",
                "gate_id": "TBD",
                "status": "TEMPLATE",
                "content_hash": "TBD",
            },
        ],
        "templates": [{"gate_id": "TBD", "content_hash": "TBD"}],
    }
    write_json(root / verifier.GATE_REGISTRY_RELATIVE, registry)

    write_json(
        root / "evidence_ledger" / "claim_evidence_ledger.yaml",
        {"claims": [{"id": "C-1", "required_gates": ["G0", "GP0"]}]},
    )
    matrix = root / "configs" / "governance" / "gp_test_matrix.csv"
    matrix.write_text(
        "gate_id,stage_id,claim_ids\nGP0,P0,C-1\n",
        encoding="utf-8",
    )
    risk_register = root / "configs" / "governance" / "risk_register.csv"
    risk_register.write_text(
        "risk_id,related_gates,related_claims\nR-001,G0|GP0,C-1\n", encoding="utf-8"
    )
    write_json(
        root / "configs" / "governance" / "run_manifest_template.yaml",
        {"status": "TEMPLATE", "run": {"run_id": "TBD", "command": "TBD"}},
    )
    write_json(
        root / verifier.PUBLIC_DATA_FEASIBILITY_RELATIVE,
        {
            "schema_version": "1.0.0",
            "registry_id": "PUBLIC-DATA-FEASIBILITY-test",
            "observed_at_utc": "2026-08-25T01:05:00Z",
            "status": "SCREENED_NOT_IMPORTED",
            "purpose": "metadata-only feasibility screen",
            "decision_rules": {"public_access_is_not_gate_evidence": True},
            "sources": [
                {
                    "source_id": "SOURCE-1",
                    "stated_license": "TBD_PER_RESOURCE",
                    "provisional_role": "DEVELOPMENT_ONLY",
                    "flagship_chain_sufficient_alone": False,
                    "import_decision": "BLOCKED_PENDING_LICENSE",
                }
            ],
            "portfolio_assessment": {
                "public_only_nature_flagship_ready": False,
                "reason": "A screen is not an imported or eligible confirmatory source.",
            },
        },
    )
    write_json(
        root / "configs" / "governance" / "submission_materials_checklist.yaml",
        {"status": "DRAFT", "target_journal": "TBD", "items": []},
    )
    write_json(
        root / verifier.READINESS_REPORT_RELATIVE,
        {
            "status": "CLOSED",
            "decision": "PASSED",
            "g0_passed": True,
            "gp0_passed": True,
            "confirmatory_runs_authorized": True,
            "unresolved": [],
        },
    )


def audit_as_clean_repo(root: Path, monkeypatch: pytest.MonkeyPatch) -> verifier.AuditResult:
    monkeypatch.setattr(verifier, "git_state", lambda _root: (True, True, False))
    monkeypatch.setattr(
        verifier,
        "validate_p0_scientific_semantics",
        lambda _root: {"valid": True, "errors": []},
    )
    return verifier.audit(root)


def test_ready_bundle_passes_and_template_tbd_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.ready is True
    assert result.project_freeze_ready is True
    assert result.g0_gp0_ready is True
    assert result.public_data_registry_valid is True
    assert result.pipeline_dag_valid is True
    assert result.governance_links_valid is True
    assert result.p0_scientific_semantics_valid is True
    assert result.unresolved_placeholders == {}
    assert result.template_files_skipped == (
        "configs/governance/run_manifest_template.yaml",
    )
    assert result.future_stage_placeholder_files_skipped == (
        "configs/governance/submission_materials_checklist.yaml",
        "data/registry/public_data_feasibility.yaml",
    )


def test_p0_scientific_semantic_validator_failure_blocks_readiness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    monkeypatch.setattr(verifier, "git_state", lambda _root: (True, True, False))
    monkeypatch.setattr(
        verifier,
        "validate_p0_scientific_semantics",
        lambda _root: {
            "valid": False,
            "errors": [{"code": "FH2_WEIGHT_SCHEMA_MISMATCH"}],
        },
    )

    result = verifier.audit(tmp_path)

    assert result.ready is False
    assert result.p0_scientific_semantics_valid is False
    assert result.p0_scientific_semantic_error_codes == (
        "FH2_WEIGHT_SCHEMA_MISMATCH",
    )


def test_exact_live_tbd_blocks_but_result_dependent_prose_does_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    contract = tmp_path / "configs" / "governance" / "baseline_fairness_contract.yaml"
    write_json(
        contract,
        {
            "status": "FROZEN",
            "allowed_wording": "TBD after evidence",
            "live_budget": "TBD",
        },
    )

    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert result.ready is False
    assert result.unresolved_placeholders == {
        "configs/governance/baseline_fairness_contract.yaml": 1
    }


def test_underscore_delimited_tbd_blocks_in_any_identifier_position(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    contract = tmp_path / "configs" / "governance" / "baseline_fairness_contract.yaml"
    write_json(
        contract,
        {
            "status": "FROZEN",
            "prefix": "TBD_PER_RESOURCE",
            "infix": "PATH_BOUND_TBD_UNTIL_FREEZE",
            "suffix": "harm_margin_TBD",
            "prose": "TBD after evidence",
            "ordinary": "NOT_TBDETERMINED",
        },
    )

    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert result.ready is False
    assert result.unresolved_placeholders == {
        "configs/governance/baseline_fairness_contract.yaml": 3
    }


def test_screened_not_imported_registry_is_honest_structure_not_g0_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert result.public_data_registry_valid is True

    path = tmp_path / verifier.PUBLIC_DATA_FEASIBILITY_RELATIVE
    registry = read_json(path)
    registry["portfolio_assessment"]["public_only_nature_flagship_ready"] = True
    write_json(path, registry)
    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert result.public_data_registry_valid is False
    assert "SCREENED_PUBLIC_DATA_MUST_NOT_CLAIM_FLAGSHIP_READY" in (
        result.public_data_registry_findings
    )


def test_project_freeze_requires_true_checks_approved_decision_and_full_signoffs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    path = tmp_path / verifier.PROJECT_FREEZE_RELATIVE
    project = read_json(path)
    project["readiness_checks"]["city_roles_committed"] = False
    project["readiness_checks"].pop("gp0_matrix_complete")
    project["approvals"]["decision"] = "NOT_ASSESSED"
    project["approvals"]["required_roles"].remove("SAFETY")
    project["approvals"]["signoffs"] = project["approvals"]["signoffs"][:1]
    write_json(path, project)

    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert result.project_freeze_ready is False
    assert "READINESS_CHECK_NOT_TRUE:city_roles_committed" in result.project_freeze_findings
    assert "READINESS_CHECK_MISSING:gp0_matrix_complete" in result.project_freeze_findings
    assert "APPROVAL_REQUIRED_ROLE_NOT_DECLARED:SAFETY" in result.project_freeze_findings
    assert "APPROVAL_DECISION_NOT_APPROVED" in result.project_freeze_findings
    assert "APPROVAL_SIGNOFF_MISSING:STAT" in result.project_freeze_findings


def test_project_freeze_hash_detects_post_signature_content_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    path = tmp_path / verifier.PROJECT_FREEZE_RELATIVE
    project = read_json(path)
    project["locked_registries"]["extra"] = "configs/governance/extra.yaml"
    write_json(path, project)

    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.project_freeze_ready is False
    assert "PROJECT_FREEZE_HASH_MISMATCH" in result.project_freeze_findings


def test_project_freeze_requires_each_signer_to_sign_the_frozen_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    path = tmp_path / verifier.PROJECT_FREEZE_RELATIVE
    project = read_json(path)
    project["approvals"]["signoffs"][0].pop("content_hash_sha256")
    role = project["approvals"]["signoffs"][0]["role"]
    write_json(path, project)

    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.project_freeze_ready is False
    assert f"APPROVAL_SIGNOFF_HASH_INVALID:{role}" in result.project_freeze_findings


def test_project_freeze_rejects_an_unrecognised_hash_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    path = tmp_path / verifier.PROJECT_FREEZE_RELATIVE
    project = read_json(path)
    project["freeze_hash_policy"]["excluded_fields"].append("readiness_checks")
    write_json(path, project)

    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.project_freeze_ready is False
    assert "PROJECT_FREEZE_HASH_POLICY_INVALID" in result.project_freeze_findings


def test_g0_gp0_report_pipeline_and_gate_records_must_each_be_passed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    report_path = tmp_path / verifier.READINESS_REPORT_RELATIVE
    report = read_json(report_path)
    report["gp0_passed"] = False
    write_json(report_path, report)
    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert "G0_GP0_REPORT_FLAG_NOT_TRUE:gp0_passed" in result.g0_gp0_findings

    build_ready_bundle(tmp_path)
    pipeline_path = tmp_path / verifier.PIPELINE_RELATIVE
    pipeline = read_json(pipeline_path)
    pipeline["stages"][0]["lifecycle_status"] = "DRAFT"
    pipeline["stages"][0]["gate_decision"] = "NOT_ASSESSED"
    write_json(pipeline_path, pipeline)
    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert "PIPELINE_P0_STATUS_NOT_CLOSED" in result.g0_gp0_findings
    assert "PIPELINE_P0_DECISION_NOT_PASSED" in result.g0_gp0_findings

    build_ready_bundle(tmp_path)
    registry_path = tmp_path / verifier.GATE_REGISTRY_RELATIVE
    registry = read_json(registry_path)
    registry["gates"][0].update(
        {"status": "DRAFT", "decision": "NOT_ASSESSED", "content_hash": None, "signoffs": []}
    )
    write_json(registry_path, registry)
    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert "GATE_STATUS_NOT_CLOSED:G0" in result.g0_gp0_findings
    assert "GATE_DECISION_NOT_PASSED:G0" in result.g0_gp0_findings
    assert result.governance_links_valid is True


def test_pipeline_and_cross_file_validator_results_are_readiness_blocking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    pipeline_path = tmp_path / verifier.PIPELINE_RELATIVE
    pipeline = read_json(pipeline_path)
    pipeline["stages"][0]["depends_on"] = ["MISSING"]
    write_json(pipeline_path, pipeline)
    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert result.pipeline_dag_valid is False
    assert "UNKNOWN_DEPENDENCY" in result.pipeline_dag_error_codes
    assert result.ready is False

    build_ready_bundle(tmp_path)
    registry_path = tmp_path / verifier.GATE_REGISTRY_RELATIVE
    registry = read_json(registry_path)
    registry["gates"][1]["stage_id"] = "P404"
    write_json(registry_path, registry)
    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert result.governance_links_valid is False
    assert "REGISTRY_STAGE_MISMATCH" in result.governance_link_error_codes
    assert "GP_STAGE_MISMATCH" in result.governance_link_error_codes


def test_new_governance_artifact_is_strictly_required(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    missing = tmp_path / "configs" / "governance" / "endpoint_manual.yaml"
    missing.unlink()

    result = audit_as_clean_repo(tmp_path, monkeypatch)
    assert result.ready is False
    assert "configs/governance/endpoint_manual.yaml" in result.missing_files


@pytest.mark.parametrize(
    "relative",
    [
        "README.md",
        "docs/leak.md",
        "tests/leak.txt",
        "data/registry/leak.json",
        "reports/leak.txt",
    ],
)
def test_secret_scan_covers_repository_text_without_echoing_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relative: str
) -> None:
    build_ready_bundle(tmp_path)
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    credential_key = "pass" + "word"
    canary = "canary" + "-credential-value"
    path.write_text('"' + credential_key + '": "' + canary + '"\n', encoding="utf-8")

    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.ready is False
    assert f"{relative}:SECRET_ASSIGNMENT" in result.sensitive_assignments
    assert canary not in "\n".join(result.sensitive_assignments)


def test_secret_scan_ignores_explicit_placeholders_and_excluded_trees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    credential_key = "api_" + "key"
    for relative in (
        "data/raw/fixture.txt",
        "patches/example.patch",
        ".pytest_cache/example.txt",
        ".codex/cache/restricted/example.txt",
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(credential_key + "=excluded-canary\n", encoding="utf-8")
    placeholder = tmp_path / "docs" / "credential-template.md"
    placeholder.parent.mkdir(parents=True, exist_ok=True)
    placeholder.write_text(credential_key + "=${API_KEY}\n", encoding="utf-8")

    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.ready is True
    assert result.sensitive_assignments == ()


def test_secret_scan_ignores_noncredential_security_policy_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    policy = tmp_path / "configs" / "security-policy.json"
    policy.parent.mkdir(parents=True, exist_ok=True)
    policy.write_text(
        "\n".join(
            (
                "{",
                '  "private_key_access": "FORBIDDEN",',
                '  "issuer_service_holds_private_key": true,',
                '  "private_key_handle_path": "/etc/example/key_handle.json",',
                '  "private_key_storage_mode": '
                '"NONEXPORTABLE_HARDWARE_OR_ISOLATED_KEY_AGENT_HANDLE_ONLY",',
                '  "launcher_nonexportable_private_key_handle": "0400"',
                "}",
            )
        ),
        encoding="utf-8",
    )
    ssh_policy = tmp_path / "scripts" / "ssh_policy.py"
    ssh_policy.parent.mkdir(parents=True, exist_ok=True)
    ssh_policy.write_text(
        '    "PasswordAuthentication=no",\n'
        '    "passwordauthentication": {"no"},\n',
        encoding="utf-8",
    )

    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.ready is True
    assert result.sensitive_assignments == ()


@pytest.mark.parametrize(
    ("credential_key", "literal_value"),
    [
        ("pass" + "word", '"literal-secret-canary"'),
        ("private_" + "key", 'SecretStr("literal-secret-canary")'),
        ("api_" + "key", '{"value":"literal-secret-canary"}'),
        ("Password" + "Authentication", "yes"),
        ("pass" + "word", "0400"),
        ("pass" + "word_mode", "ALLCAPSSECRETCANARY"),
    ],
)
def test_secret_scan_policy_metadata_exemption_does_not_hide_real_literals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    credential_key: str,
    literal_value: str,
) -> None:
    build_ready_bundle(tmp_path)
    path = tmp_path / "docs" / "credential-canary.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"{credential_key}={literal_value}\n",
        encoding="utf-8",
    )

    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.ready is False
    assert "docs/credential-canary.txt:SECRET_ASSIGNMENT" in (
        result.sensitive_assignments
    )
    assert "literal-secret-canary" not in "\n".join(result.sensitive_assignments)


@pytest.mark.parametrize(
    "literal_value",
    [
        '["literal-canary"]',
        '{"value":"literal-canary"}',
        'SecretStr("literal-canary")',
        "noneButLiteralCanary",
    ],
)
def test_secret_scan_does_not_exempt_composite_or_prefixed_literals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    literal_value: str,
) -> None:
    build_ready_bundle(tmp_path)
    path = tmp_path / "docs" / "composite-literal.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    credential_key = "pass" + "word"
    path.write_text(f"{credential_key}={literal_value}\n", encoding="utf-8")

    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.ready is False
    assert "docs/composite-literal.md:SECRET_ASSIGNMENT" in result.sensitive_assignments
    assert "literal-canary" not in "\n".join(result.sensitive_assignments)


def test_secret_scan_covers_dotenv_variants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_ready_bundle(tmp_path)
    path = tmp_path / ".env.local"
    credential_key = "pass" + "word"
    canary = "dotenv" + "-literal-canary"
    path.write_text(f"{credential_key}={canary}\n", encoding="utf-8")

    result = audit_as_clean_repo(tmp_path, monkeypatch)

    assert result.ready is False
    assert ".env.local:SECRET_ASSIGNMENT" in result.sensitive_assignments
    assert canary not in "\n".join(result.sensitive_assignments)
