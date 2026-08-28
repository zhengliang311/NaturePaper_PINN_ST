from __future__ import annotations

import hashlib
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import pytest


ROOT = Path(__file__).resolve().parents[2]
OPERATOR_PATH = ROOT / "scripts" / "sumo" / "operator_server_tls_sv01_v05.py"
RUN_ID = "tls-cross-role-final-revalidation-test"


def _operator() -> dict[str, Any]:
    return runpy.run_path(str(OPERATOR_PATH))


def _campaign_manifest(operator: dict[str, Any], run_dir: Path) -> dict[str, Any]:
    path = run_dir / "attempts" / "failures" / "campaign.failure.json"
    raw = path.read_bytes()
    value = json.loads(raw.decode("utf-8", errors="strict"))
    assert raw == operator["_canonical_json"](value)
    return value


def _campaign_harness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    failure_mode: str | None = None,
    tamper_first_role_during_second: bool = False,
    runtime_failure_marker: str | None = None,
    replace_runtime_directory_during_first_remote: bool = False,
    marker_after_operator_result: str | None = None,
    tamper_after_write: str | None = None,
) -> tuple[
    dict[str, Any],
    Path,
    dict[str, bytes],
    bytes,
    Callable[[], dict[str, Any]],
]:
    operator = _operator()
    execute_globals = operator["_execute_locked"].__globals__
    reference_role = operator["REFERENCE_ROLE_ID"]
    compatibility_role = operator["COMPATIBILITY_ROLE_ID"]
    accepted_raws = {
        reference_role: b"production-verified-reference-role-evidence",
        compatibility_role: b"production-verified-compatibility-role-evidence",
    }
    tampered_reference = b"tampered-while-the-second-role-was-running"

    for name in tuple(sys.modules):
        if name == "cascade_pinn" or name.startswith("cascade_pinn."):
            monkeypatch.delitem(sys.modules, name, raising=False)

    class RuntimeOperator:
        @staticmethod
        def _outside_repository(path: Path, _repo: Path) -> Path:
            return Path(path)

        @staticmethod
        def _load_state_authority(_repo: Path, _state_root: Path) -> dict[str, Any]:
            return {}

        @staticmethod
        def _validate_ssh_policy_once(
            _repo: Path,
            _policy: dict[str, Any],
            slot: str,
        ) -> dict[str, str]:
            return {"slot_id": slot}

        @staticmethod
        def _require_distinct_slot_targets(_effective: dict[str, Any]) -> None:
            return None

        @staticmethod
        def _policy_binding(
            _policy: dict[str, Any],
            _effective: dict[str, Any],
        ) -> dict[str, Any]:
            return {}

        @staticmethod
        def _revalidate_all_policy_snapshots(
            _repo: Path,
            _policy: dict[str, Any],
        ) -> None:
            return None

    def verify_input(_raw: bytes, **kwargs: Any) -> Any:
        return SimpleNamespace(role_id=kwargs["expected_role_id"])

    def verify_role(raw: bytes, verified_input: Any) -> Any:
        return SimpleNamespace(
            archive_sha256=hashlib.sha256(raw).hexdigest(),
            compiled_network_sha256_by_program=(("OFFSET_0", "b" * 64),),
            input_bundle_sha256="c" * 64,
            matrix_decision=SimpleNamespace(artifact_bytes=b"matrix-decision\n"),
            role_id=verified_input.role_id,
            status="PASS",
        )

    def aggregate(_verified_roles: list[Any]) -> Any:
        if failure_mode == "aggregate":
            raise operator["OperatorError"]("injected cross-environment aggregation failure")
        return SimpleNamespace(
            artifact_bytes=b'{"status":"PASS"}\n',
            status="PASS",
        )

    tls_server = SimpleNamespace(
        aggregate_tls_sv01_cross_environment=aggregate,
        verify_tls_sv01_input_bundle_bytes=verify_input,
        verify_tls_sv01_role_evidence_bytes=verify_role,
    )
    imported = {
        name: SimpleNamespace()
        for name in (
            "cascade_pinn",
            "cascade_pinn.sumo",
            "cascade_pinn.sumo.model",
            "cascade_pinn.sumo.ledger",
            "cascade_pinn.sumo.mapping",
            "cascade_pinn.sumo.server_runtime_v05",
            "cascade_pinn.sumo.server_runtime_attestation_v05",
            "cascade_pinn.sumo.tls_sv01",
            "cascade_pinn.sumo.toy_assets",
        )
    }
    imported["cascade_pinn.sumo.tls_sv01_server_v05"] = tls_server

    monkeypatch.setitem(execute_globals, "_revalidate_exact_state", lambda *a, **k: None)
    monkeypatch.setitem(
        execute_globals,
        "_revalidate_repository_snapshot",
        lambda *a, **k: None,
    )
    monkeypatch.setitem(
        execute_globals,
        "_import_modules_from_commit_bytes",
        lambda *a, **k: imported,
    )
    monkeypatch.setitem(execute_globals, "_verify_imported_module", lambda *a, **k: None)
    monkeypatch.setitem(
        execute_globals,
        "_runtime_inputs",
        lambda *a, **k: (
            b"deployment\n",
            {
                reference_role: (b"{}\n", {}),
                compatibility_role: (b"{}\n", {}),
            },
        ),
    )
    monkeypatch.setitem(
        execute_globals,
        "_input_bundle",
        lambda _path, **kwargs: (
            f"input-{kwargs['role_id']}".encode("ascii"),
            {},
        ),
    )
    monkeypatch.setitem(
        execute_globals,
        "_source_snapshot_sha256",
        lambda _records: "d" * 64,
    )
    monkeypatch.setitem(
        execute_globals,
        "_runtime_state_binding",
        lambda _state: {},
    )

    state_root = tmp_path / "state"
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    run_dir = state_root / "zero-step-microgates" / "runs" / RUN_ID
    remote_calls = 0

    def remote_role(*_args: Any, **kwargs: Any) -> list[dict[str, str]]:
        nonlocal remote_calls
        remote_calls += 1
        role_id = kwargs["role_id"]
        if tamper_first_role_during_second and remote_calls == 2:
            first_final = run_dir / "evidence" / f"{reference_role}.tar"
            first_final.write_bytes(tampered_reference)
        if remote_calls == 1 and runtime_failure_marker is not None:
            (runtime_dir / runtime_failure_marker).write_bytes(b"{}\n")
        if remote_calls == 1 and replace_runtime_directory_during_first_remote:
            runtime_dir.rename(tmp_path / "runtime-replaced-authority")
            runtime_dir.mkdir()
        kwargs["local_evidence"].write_bytes(accepted_raws[role_id])
        return [{"role_id": role_id, "session_id": f"session-{remote_calls}"}]

    monkeypatch.setitem(execute_globals, "_remote_role", remote_role)
    original_write = execute_globals["_write_durable"]

    def controlled_write(path: Path, raw: bytes) -> None:
        if (
            failure_mode == "cross_verdict_write"
            and path.name == "cross_environment_verdict.json"
        ):
            raise operator["OperatorError"](
                "injected cross-environment verdict persistence failure"
            )
        if failure_mode == "operator_result_write" and path.name == "operator_result.json":
            raise operator["OperatorError"]("injected operator-result persistence failure")
        original_write(path, raw)
        if path.name == tamper_after_write:
            path.write_bytes(b"tampered authoritative artifact\n")
        if path.name == "operator_result.json" and marker_after_operator_result:
            (runtime_dir / marker_after_operator_result).write_bytes(b"{}\n")

    monkeypatch.setitem(execute_globals, "_write_durable", controlled_write)
    runtime_operator = RuntimeOperator()
    source_records = {
        operator["RUNTIME_LOCK_RELATIVE_PATH"]: {"raw": b"runtime-lock"},
        operator["COLLECTOR_RELATIVE_PATH"]: {"raw": b"collector-source"},
    }

    def invoke() -> dict[str, Any]:
        return operator["_execute_locked"](
            SimpleNamespace(runtime_run_dir=runtime_dir, run_id=RUN_ID),
            repo=tmp_path / "repo",
            runtime_operator=runtime_operator,
            policy={"slots": {}},
            state_root_argument=state_root,
            git_executable=tmp_path / "git",
            commit="a" * 40,
            source_records=source_records,
        )

    return operator, run_dir, accepted_raws, tampered_reference, invoke


@pytest.mark.parametrize(
    "marker_name",
    ("campaign.failure.json", "deployment_campaign.failure.json"),
)
def test_first_remote_role_runtime_failure_authority_aborts_campaign(
    marker_name: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, run_dir, _accepted, _tampered, invoke = _campaign_harness(
        tmp_path,
        monkeypatch,
        runtime_failure_marker=marker_name,
    )
    reference_role = operator["REFERENCE_ROLE_ID"]
    compatibility_role = operator["COMPATIBILITY_ROLE_ID"]

    with pytest.raises(
        operator["OperatorError"],
        match=f"{reference_role}_post_remote_role_revalidation",
    ):
        invoke()

    manifest = _campaign_manifest(operator, run_dir)
    assert manifest["stage"] == f"{reference_role}_post_remote_role_revalidation"
    assert manifest["operator_result_written"] is False
    assert not (run_dir / "operator_result.json").exists()
    assert not (run_dir / "attempts" / f"{compatibility_role}.tar").exists()


def test_runtime_directory_replacement_between_controls_aborts_campaign(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, run_dir, _accepted, _tampered, invoke = _campaign_harness(
        tmp_path,
        monkeypatch,
        replace_runtime_directory_during_first_remote=True,
    )
    reference_role = operator["REFERENCE_ROLE_ID"]

    with pytest.raises(
        operator["OperatorError"],
        match=f"{reference_role}_post_remote_role_revalidation",
    ):
        invoke()

    manifest = _campaign_manifest(operator, run_dir)
    assert manifest["stage"] == f"{reference_role}_post_remote_role_revalidation"
    assert manifest["operator_result_written"] is False
    assert not (run_dir / "operator_result.json").exists()


def test_marker_created_after_operator_result_still_has_failure_authority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, run_dir, _accepted, _tampered, invoke = _campaign_harness(
        tmp_path,
        monkeypatch,
        marker_after_operator_result="campaign.failure.json",
    )

    with pytest.raises(
        operator["OperatorError"],
        match="post_operator_result_control_revalidation",
    ):
        invoke()

    manifest = _campaign_manifest(operator, run_dir)
    assert manifest["stage"] == "post_operator_result_control_revalidation"
    assert manifest["operator_result_written"] is True
    assert (run_dir / "operator_result.json").exists()
    assert manifest["status"].endswith("CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED")


@pytest.mark.parametrize(
    ("artifact_name", "expected_stage"),
    (
        (
            "cross_environment_verdict.json",
            "post_cross_environment_verdict_revalidation",
        ),
        ("operator_result.json", "final_authoritative_artifact_revalidation"),
    ),
)
def test_post_write_authoritative_artifact_tamper_aborts_campaign(
    artifact_name: str,
    expected_stage: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, run_dir, _accepted, _tampered, invoke = _campaign_harness(
        tmp_path,
        monkeypatch,
        tamper_after_write=artifact_name,
    )

    with pytest.raises(operator["OperatorError"], match=expected_stage):
        invoke()

    assert (run_dir / artifact_name).read_bytes() == (
        b"tampered authoritative artifact\n"
    )
    manifest = _campaign_manifest(operator, run_dir)
    assert manifest["stage"] == expected_stage
    assert manifest["status"].endswith("CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED")


def test_second_role_tamper_of_first_final_is_campaign_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, run_dir, accepted_raws, tampered_reference, invoke = _campaign_harness(
        tmp_path,
        monkeypatch,
        tamper_first_role_during_second=True,
    )
    reference_role = operator["REFERENCE_ROLE_ID"]

    with pytest.raises(
        operator["OperatorError"],
        match="pre_cross_environment_final_evidence_revalidation",
    ):
        invoke()

    manifest = _campaign_manifest(operator, run_dir)
    assert manifest["stage"] == "pre_cross_environment_final_evidence_revalidation"
    assert manifest["status"] == "CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["operator_result_written"] is False
    assert manifest["operation_errors"][0]["stage"] == manifest["stage"]
    role_record = manifest["role_artifacts"][reference_role]
    assert role_record["accepted"]["sha256"] == operator["_sha256"](
        accepted_raws[reference_role]
    )
    assert role_record["accepted"]["persisted"] is True
    assert role_record["final"]["sha256"] == operator["_sha256"](
        tampered_reference
    )
    assert role_record["final"]["matches_accepted"] is False
    assert role_record["final"]["persisted"] is True
    assert not (run_dir / "operator_result.json").exists()
    assert not (run_dir / "cross_environment_verdict.json").exists()


@pytest.mark.parametrize(
    ("failure_mode", "expected_stage", "cross_verdict_written"),
    (
        ("aggregate", "cross_environment_aggregation", False),
        ("cross_verdict_write", "cross_environment_verdict_persistence", False),
        ("operator_result_write", "operator_result_persistence", True),
    ),
)
def test_campaign_stage_failures_persist_structured_diagnostics(
    failure_mode: str,
    expected_stage: str,
    cross_verdict_written: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, run_dir, accepted_raws, _tampered, invoke = _campaign_harness(
        tmp_path,
        monkeypatch,
        failure_mode=failure_mode,
    )

    with pytest.raises(operator["OperatorError"], match=expected_stage):
        invoke()

    manifest = _campaign_manifest(operator, run_dir)
    assert manifest["stage"] == expected_stage
    assert manifest["status"] == "CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["operator_result_written"] is False
    assert manifest["operation_errors"][0]["stage"] == expected_stage
    assert manifest["persistence_errors"] == []
    assert set(manifest["role_artifacts"]) == set(accepted_raws)
    assert all(
        record["accepted"]["persisted"] is True
        and record["final"]["matches_accepted"] is True
        and record["final"]["persisted"] is True
        for record in manifest["role_artifacts"].values()
    )
    related = manifest["related_artifacts"]
    assert related["cross_environment_verdict.json"]["available"] is (
        cross_verdict_written
    )
    assert related["operator_result.json"]["available"] is False
    assert not (run_dir / "operator_result.json").exists()
