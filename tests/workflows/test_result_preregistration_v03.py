from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    sha256_bytes,
)
from scripts.remote.verify_result_preregistration_v03 import (
    CONTRACT_PATH,
    canonical_plan_commitment,
    verify_preregistration,
)

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = "configs/environments/result_sensitivity_preregistration_registry_v0.3.json"
PLAN_PATH = "preregistration/analysis_plan.json"
REGISTERED_AT = "2026-08-29T00:00:00Z"
ENV_NOT_BEFORE = "2026-08-29T00:00:10Z"
RESULT_NOT_BEFORE = "2026-08-29T00:00:20Z"
SCHEMA_PATH = "configs/environments/result_sensitivity_preregistration_schema_v0.3.json"


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _git(
    repository: Path,
    *arguments: str,
    timestamp: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    environment = os.environ.copy()
    environment.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"})
    if timestamp is not None:
        environment["GIT_AUTHOR_DATE"] = timestamp
        environment["GIT_COMMITTER_DATE"] = timestamp
    return subprocess.run(
        ["git", "-C", str(repository), *arguments],
        check=check,
        capture_output=True,
        env=environment,
    )


def _write(repository: Path, relative_path: str, raw: bytes) -> None:
    path = repository / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def _commit(repository: Path, message: str, timestamp: str) -> str:
    _git(repository, "add", "--all")
    _git(
        repository,
        "-c",
        "user.name=Preregistration Test",
        "-c",
        "user.email=preregistration@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--quiet",
        "-m",
        message,
        timestamp=timestamp,
    )
    return _git(repository, "rev-parse", "HEAD").stdout.decode("ascii").strip()


def _artifact_groups(repository: Path) -> dict[str, list[dict[str, str]]]:
    groups: dict[str, list[dict[str, str]]] = {}
    for group in ("budgets", "inputs", "methods", "metrics"):
        raw = f"frozen {group} bytes\n".encode()
        relative_path = f"frozen/{group}/artifact.bin"
        _write(repository, relative_path, raw)
        groups[group] = [
            {
                "artifact_id": f"{group}_artifact",
                "blob_sha256": _sha(raw),
                "path": relative_path,
            }
        ]
    return groups


def _boundary(
    *,
    schema_version: str,
    kind: str,
    event_at: str,
    preregistration_commit: str,
    execution_commit: str,
) -> bytes:
    return canonical_json_bytes(
        {
            "analysis_id": "analysis_alpha",
            "entry_id": "entry_alpha",
            "event_at_utc": event_at,
            "event_kind": kind,
            "event_sequence_index": 0,
            "execution_commit": execution_commit,
            "preregistration_commit": preregistration_commit,
            "process_nonce_sha256": _sha(f"{kind}:{event_at}".encode()),
            "schema_version": schema_version,
        }
    )


def _fixture(
    tmp_path: Path,
    *,
    object_format: str = "sha1",
    plan_mutator: Any | None = None,
    entry_mutator: Any | None = None,
    registry_status: str = "ACTIVE",
) -> dict[str, Any]:
    repository = tmp_path / f"repository-{object_format}"
    repository.mkdir()
    initialized = subprocess.run(
        ["git", "init", "--quiet", f"--object-format={object_format}", str(repository)],
        check=False,
        capture_output=True,
    )
    if initialized.returncode != 0:
        pytest.skip(f"local Git does not support {object_format} object repositories")
    _write(repository, CONTRACT_PATH, (ROOT / CONTRACT_PATH).read_bytes())
    _write(repository, SCHEMA_PATH, (ROOT / SCHEMA_PATH).read_bytes())
    frozen = _artifact_groups(repository)
    plan = {
        "analysis_id": "analysis_alpha",
        "first_environment_pre_not_before_utc": ENV_NOT_BEFORE,
        "first_result_not_before_utc": RESULT_NOT_BEFORE,
        "frozen_artifacts": frozen,
        "planned_at_utc": REGISTERED_AT,
        "schema_version": "RESULT_SENSITIVITY_PREREGISTRATION_PLAN-v0.3",
        "status": "FROZEN_FOR_PREREGISTRATION",
    }
    if plan_mutator is not None:
        plan_mutator(plan)
    plan_raw = canonical_json_bytes(plan)
    _write(repository, PLAN_PATH, plan_raw)
    entry = {
        "analysis_id": plan["analysis_id"],
        "analysis_plan_blob_sha256": sha256_bytes(plan_raw),
        "analysis_plan_path": PLAN_PATH,
        "canonical_plan_commitment_sha256": canonical_plan_commitment(plan),
        "entry_id": "entry_alpha",
        "first_environment_pre_not_before_utc": plan["first_environment_pre_not_before_utc"],
        "first_result_not_before_utc": plan["first_result_not_before_utc"],
        "frozen_artifacts": copy.deepcopy(plan["frozen_artifacts"]),
        "planned_at_utc": plan["planned_at_utc"],
        "registered_at_utc": REGISTERED_AT,
        "status": "REGISTERED",
    }
    if entry_mutator is not None:
        entry_mutator(entry)
    registry = {
        "entries": [] if registry_status == "DRAFT_NO_REGISTERED_ANALYSIS" else [entry],
        "policy": {
            "commit_oid_is_external_not_self_embedded": True,
            "execution_commit_is_strict_descendant": True,
            "raw_git_blob_replay_required": True,
            "temporal_boundary_evidence_required_for_formal_post_execution_admission": True,
        },
        "registry_id": "urban-traffic-result-sensitivity-preregistration-v0.3",
        "schema_version": "RESULT_SENSITIVITY_PREREGISTRATION_REGISTRY-v0.3",
        "status": registry_status,
    }
    _write(repository, REGISTRY_PATH, canonical_json_bytes(registry))
    preregistration_commit = _commit(
        repository,
        "register frozen analysis plan",
        "2026-08-29T00:00:00+00:00",
    )
    _write(repository, "execution/source-marker.txt", b"execution source state\n")
    execution_commit = _commit(
        repository,
        "freeze execution source",
        "2026-08-29T00:00:05+00:00",
    )
    env_raw = _boundary(
        schema_version="PREREGISTRATION_ENV_PRE_BOUNDARY-v0.3",
        kind="ENV_PRE",
        event_at="2026-08-29T00:00:10Z",
        preregistration_commit=preregistration_commit,
        execution_commit=execution_commit,
    )
    result_raw = _boundary(
        schema_version="PREREGISTRATION_FIRST_RESULT_BOUNDARY-v0.3",
        kind="FIRST_RESULT",
        event_at="2026-08-29T00:00:20Z",
        preregistration_commit=preregistration_commit,
        execution_commit=execution_commit,
    )
    return {
        "entry_id": "entry_alpha",
        "environment_pre_boundary_raw": env_raw,
        "execution_commit": execution_commit,
        "first_result_boundary_raw": result_raw,
        "preregistration_commit": preregistration_commit,
        "repository": repository,
    }


def _verify(fixture: dict[str, Any], *, boundaries: bool = True) -> dict[str, Any]:
    return verify_preregistration(
        repository=fixture["repository"],
        preregistration_commit=fixture["preregistration_commit"],
        execution_commit=fixture["execution_commit"],
        entry_id=fixture["entry_id"],
        environment_pre_boundary_raw=(
            fixture["environment_pre_boundary_raw"] if boundaries else None
        ),
        first_result_boundary_raw=(fixture["first_result_boundary_raw"] if boundaries else None),
    )


def test_real_git_object_replay_closes_integrity_but_not_formal_preregistration(
    tmp_path: Path,
) -> None:
    report = _verify(_fixture(tmp_path))
    assert report["git_object_format"] == "sha1"
    assert report["git_object_integrity_replay_passed"] is True
    assert report["declared_chronology_consistency_passed"] is True
    assert report["formal_post_execution_preregistration_admission"] is False
    assert report["formal_preregistration_admission"] is False
    assert report["frozen_artifact_count"] == 4
    assert "INDEPENDENT_TRUSTED_TIMESTAMP_NOT_IMPLEMENTED" in report["reason_codes"]


def test_preflight_without_future_results_never_claims_post_execution_admission(
    tmp_path: Path,
) -> None:
    report = _verify(_fixture(tmp_path), boundaries=False)
    assert report["mode"] == "REGISTERED_PLAN_OBJECT_INTEGRITY_PREFLIGHT"
    assert report["git_object_integrity_replay_passed"] is True
    assert report["formal_post_execution_preregistration_admission"] is False
    assert report["reason_codes"] == [
        "COMPLETE_RESULT_SENSITIVITY_PLAN_SEMANTIC_REPLAY_NOT_IMPLEMENTED",
        "INDEPENDENT_TRUSTED_TIMESTAMP_NOT_IMPLEMENTED",
        "POST_EXECUTION_BOUNDARY_EVIDENCE_NOT_SUPPLIED",
    ]


def test_current_draft_registry_cannot_claim_a_registered_experiment(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path, registry_status="DRAFT_NO_REGISTERED_ANALYSIS")
    with pytest.raises(ComputeAuditError, match="no unique registered Git-object entry"):
        _verify(fixture)


def test_preregistration_commit_must_be_full_object_id(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    fixture["preregistration_commit"] = fixture["preregistration_commit"][:12]
    with pytest.raises(ComputeAuditError, match="full lowercase sha1"):
        _verify(fixture)


def test_execution_commit_must_be_a_strict_descendant(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    fixture["execution_commit"] = fixture["preregistration_commit"]
    with pytest.raises(ComputeAuditError, match="strict descendant"):
        _verify(fixture)


def test_unrelated_execution_commit_is_rejected(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    repository = fixture["repository"]
    tree = _git(repository, "rev-parse", f"{fixture['execution_commit']}^{{tree}}").stdout
    unrelated = (
        _git(
            repository,
            "-c",
            "user.name=Preregistration Test",
            "-c",
            "user.email=preregistration@example.invalid",
            "commit-tree",
            tree.decode("ascii").strip(),
            "-m",
            "unrelated execution source",
            timestamp="2026-08-29T00:00:05+00:00",
        )
        .stdout.decode("ascii")
        .strip()
    )
    fixture["execution_commit"] = unrelated
    with pytest.raises(ComputeAuditError, match="not descended"):
        _verify(fixture, boundaries=False)


def test_worktree_mutation_is_ignored_because_only_objects_are_evidence(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    _write(fixture["repository"], "frozen/methods/artifact.bin", b"uncommitted mutation\n")
    report = _verify(fixture)
    assert report["git_object_integrity_replay_passed"] is True
    assert report["formal_post_execution_preregistration_admission"] is False


def test_promisor_object_store_is_rejected_before_replay(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    _git(fixture["repository"], "config", "remote.origin.promisor", "true")
    with pytest.raises(ComputeAuditError, match="non-promisor"):
        _verify(fixture, boundaries=False)


def test_global_git_config_is_ignored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = _fixture(tmp_path)
    fake_home = tmp_path / "untrusted-global-git-config"
    fake_home.mkdir()
    (fake_home / ".gitconfig").write_text(
        '[remote "global-only"]\n\tpromisor = true\n', encoding="utf-8"
    )
    monkeypatch.setenv("HOME", os.fspath(fake_home))
    monkeypatch.setenv("USERPROFILE", os.fspath(fake_home))
    report = _verify(fixture, boundaries=False)
    assert report["git_object_integrity_replay_passed"] is True


def test_locked_blob_change_at_execution_commit_fails(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    repository = fixture["repository"]
    _write(repository, "frozen/methods/artifact.bin", b"changed after preregistration\n")
    fixture["execution_commit"] = _commit(
        repository,
        "mutate a locked method",
        "2026-08-29T00:00:06+00:00",
    )
    with pytest.raises(ComputeAuditError, match="differs from its preregistered SHA-256"):
        _verify(fixture, boundaries=False)


def test_registry_change_at_execution_commit_fails(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    repository = fixture["repository"]
    registry_path = repository / REGISTRY_PATH
    registry_path.write_bytes(registry_path.read_bytes() + b"\n")
    fixture["execution_commit"] = _commit(
        repository,
        "mutate the registry",
        "2026-08-29T00:00:06+00:00",
    )
    with pytest.raises(ComputeAuditError, match="registry changed"):
        _verify(fixture, boundaries=False)


def test_contract_change_at_execution_commit_fails(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    repository = fixture["repository"]
    contract_path = repository / CONTRACT_PATH
    contract_path.write_bytes(contract_path.read_bytes() + b" ")
    fixture["execution_commit"] = _commit(
        repository,
        "mutate the authority contract",
        "2026-08-29T00:00:06+00:00",
    )
    with pytest.raises(ComputeAuditError, match="authority contract changed"):
        _verify(fixture, boundaries=False)


def test_registry_must_mirror_every_frozen_artifact_hash(tmp_path: Path) -> None:
    def mutate(entry: dict[str, Any]) -> None:
        entry["frozen_artifacts"]["methods"][0]["blob_sha256"] = "f" * 64

    fixture = _fixture(tmp_path, entry_mutator=mutate)
    with pytest.raises(ComputeAuditError, match="exactly mirror"):
        _verify(fixture, boundaries=False)


def test_canonical_plan_commitment_is_replayed_not_trusted(tmp_path: Path) -> None:
    fixture = _fixture(
        tmp_path,
        entry_mutator=lambda entry: entry.update({"canonical_plan_commitment_sha256": "f" * 64}),
    )
    with pytest.raises(ComputeAuditError, match="commitment differs"):
        _verify(fixture, boundaries=False)


def test_plan_cannot_lock_itself_or_registry(tmp_path: Path) -> None:
    def mutate(plan: dict[str, Any]) -> None:
        plan["frozen_artifacts"]["methods"][0]["path"] = PLAN_PATH

    fixture = _fixture(tmp_path, plan_mutator=mutate)
    with pytest.raises(ComputeAuditError, match="self-reference"):
        _verify(fixture, boundaries=False)


def test_only_one_boundary_receipt_is_rejected(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    with pytest.raises(ComputeAuditError, match="must be supplied together"):
        verify_preregistration(
            repository=fixture["repository"],
            preregistration_commit=fixture["preregistration_commit"],
            execution_commit=fixture["execution_commit"],
            entry_id=fixture["entry_id"],
            environment_pre_boundary_raw=fixture["environment_pre_boundary_raw"],
        )


def test_first_environment_pre_cannot_predate_registration(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    fixture["environment_pre_boundary_raw"] = _boundary(
        schema_version="PREREGISTRATION_ENV_PRE_BOUNDARY-v0.3",
        kind="ENV_PRE",
        event_at="2026-08-28T23:59:59Z",
        preregistration_commit=fixture["preregistration_commit"],
        execution_commit=fixture["execution_commit"],
    )
    with pytest.raises(ComputeAuditError, match="ENV_PRE event predates"):
        _verify(fixture)


def test_first_result_cannot_predate_registered_result_boundary(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    fixture["first_result_boundary_raw"] = _boundary(
        schema_version="PREREGISTRATION_FIRST_RESULT_BOUNDARY-v0.3",
        kind="FIRST_RESULT",
        event_at="2026-08-29T00:00:19Z",
        preregistration_commit=fixture["preregistration_commit"],
        execution_commit=fixture["execution_commit"],
    )
    with pytest.raises(ComputeAuditError, match="first result predates"):
        _verify(fixture)


def test_boundary_receipt_cannot_bind_another_execution_commit(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    fixture["first_result_boundary_raw"] = _boundary(
        schema_version="PREREGISTRATION_FIRST_RESULT_BOUNDARY-v0.3",
        kind="FIRST_RESULT",
        event_at="2026-08-29T00:00:20Z",
        preregistration_commit=fixture["preregistration_commit"],
        execution_commit=fixture["preregistration_commit"],
    )
    with pytest.raises(ComputeAuditError, match="another Git commit pair"):
        _verify(fixture)


def test_sha256_git_object_repository_is_supported_when_available(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path, object_format="sha256")
    report = _verify(fixture)
    assert len(report["preregistration_commit"]) == 64
    assert report["git_object_format"] == "sha256"
    assert report["git_object_integrity_replay_passed"] is True
    assert report["formal_post_execution_preregistration_admission"] is False


def test_missing_environment_seed_workload_and_statistics_plan_cannot_be_formal(
    tmp_path: Path,
) -> None:
    """Four arbitrary blob groups are not a complete sensitivity-analysis plan."""

    report = _verify(_fixture(tmp_path))
    assert report["declared_chronology_consistency_passed"] is True
    assert report["formal_preregistration_admission"] is False
    assert (
        "COMPLETE_RESULT_SENSITIVITY_PLAN_SEMANTIC_REPLAY_NOT_IMPLEMENTED" in report["reason_codes"]
    )


def test_after_the_fact_internally_consistent_timestamps_cannot_be_formal(
    tmp_path: Path,
) -> None:
    """Self-consistent Git and JSON timestamps are not independent time evidence."""

    report = _verify(_fixture(tmp_path))
    assert report["declared_chronology_consistency_passed"] is True
    assert report["formal_preregistration_admission"] is False
    assert "INDEPENDENT_TRUSTED_TIMESTAMP_NOT_IMPLEMENTED" in report["reason_codes"]


def test_cli_is_read_only_and_emits_one_canonical_report(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    env_path = tmp_path / "env-pre.json"
    result_path = tmp_path / "first-result.json"
    env_path.write_bytes(fixture["environment_pre_boundary_raw"])
    result_path.write_bytes(fixture["first_result_boundary_raw"])
    before = _git(fixture["repository"], "status", "--porcelain=v1").stdout
    completed = subprocess.run(
        [
            os.fspath(Path(sys.executable)),
            os.fspath(ROOT / "scripts/remote/verify_result_preregistration_v03.py"),
            "--repository",
            os.fspath(fixture["repository"]),
            "--preregistration-commit",
            fixture["preregistration_commit"],
            "--execution-commit",
            fixture["execution_commit"],
            "--entry-id",
            fixture["entry_id"],
            "--environment-pre-boundary",
            os.fspath(env_path),
            "--first-result-boundary",
            os.fspath(result_path),
        ],
        check=False,
        capture_output=True,
    )
    after = _git(fixture["repository"], "status", "--porcelain=v1").stdout
    assert completed.returncode == 0
    assert completed.stderr == b""
    assert before == after == b""
    parsed = json.loads(completed.stdout)
    assert completed.stdout == canonical_json_bytes(parsed)
    assert parsed["git_object_integrity_replay_passed"] is True
    assert parsed["formal_post_execution_preregistration_admission"] is False
