from __future__ import annotations

import json
import runpy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest


ROOT = Path(__file__).resolve().parents[2]
OPERATOR_PATH = ROOT / "scripts" / "sumo" / "operator_server_db_sv01_v05.py"
ATTEMPT_RAW = b'{"controlled":"remote DB receipt"}\n'
TAMPERED_FINAL_RAW = b'{"controlled":"tampered final receipt"}\n'
SESSION = {"session_id": "controlled-remote-session"}


def _operator() -> dict[str, Any]:
    return runpy.run_path(str(OPERATOR_PATH))


def _run_acceptance_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    injected_stage: str,
) -> tuple[dict[str, Any], dict[str, Any], Path, Path, list[bytes], Exception]:
    operator = _operator()
    globals_dict = operator["_execute_locked"].__globals__
    role_id = operator["REFERENCE_ROLE_ID"]
    state_root = tmp_path / "state"
    run_id = f"local-acceptance-{injected_stage.replace('_', '-')}"
    run_dir = state_root / "zero-step-microgates" / "runs" / run_id
    attempt_path = run_dir / "attempts" / f"{role_id}.json"
    final_path = run_dir / "receipts" / f"{role_id}.json"
    failures_dir = run_dir / "attempts" / "failures"
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    post_copy = {"ready": False, "failed": False}
    verifier_calls: list[bytes] = []

    def base_write(path: Path, raw: bytes) -> None:
        with path.open("xb") as stream:
            stream.write(raw)
        assert path.read_bytes() == raw

    production_revalidate = globals_dict["_revalidate_controls"]

    def revalidate(*args: object, **kwargs: object) -> None:
        production_revalidate(*args, **kwargs)
        if (
            injected_stage
            in {"post_final_copy_revalidation", "post_final_copy_tamper"}
            and post_copy["ready"]
            and not post_copy["failed"]
        ):
            post_copy["failed"] = True
            if injected_stage == "post_final_copy_tamper":
                final_path.write_bytes(TAMPERED_FINAL_RAW)
                return
            raise operator["OperatorError"](
                "synthetic post-final-copy revalidation failure"
            )

    def write_durable(path: Path, raw: bytes) -> None:
        if injected_stage == "final_copy" and path == final_path:
            raise operator["OperatorError"]("synthetic final copy failure")
        base_write(path, raw)
        if injected_stage == "final_copy_after_write" and path == final_path:
            raise operator["OperatorError"](
                "synthetic final copy failure after complete write"
            )
        if (
            injected_stage
            in {"post_final_copy_revalidation", "post_final_copy_tamper"}
            and path == final_path
        ):
            post_copy["ready"] = True

    def regular_bytes(path: Path, **kwargs: Any) -> bytes:
        if (
            injected_stage == "attempt_read"
            and path == attempt_path
            and kwargs.get("name") == "DB-SV01 receipt"
        ):
            raise operator["OperatorError"]("synthetic attempt read failure")
        raw = path.read_bytes()
        if not kwargs.get("allow_empty", False) and not raw:
            raise operator["OperatorError"]("synthetic empty local artifact")
        if len(raw) > kwargs["maximum"]:
            raise operator["OperatorError"]("synthetic oversized local artifact")
        return raw

    def verify(receipt_raw: bytes, *_args: object, **_kwargs: object) -> Any:
        verifier_calls.append(receipt_raw)
        if injected_stage == "production_verifier":
            raise operator["OperatorError"]("synthetic production verifier rejection")
        return SimpleNamespace(artifact_sha256="d" * 64, status="PASS")

    db_module = SimpleNamespace(
        _COLLECTOR_SOURCE_PATH=None,
        aggregate_db_sv01_pair=lambda *_args: None,
        build_db_sv01_fixture=lambda *_args, **_kwargs: SimpleNamespace(
            files={"fixture.txt": b"fixture\n"},
            manifest_sha256="e" * 64,
        ),
        verify_db_sv01_observation_bytes=verify,
    )

    def imported_modules(
        _repo: Path,
        _source_records: dict[str, dict[str, Any]],
        names: tuple[str, ...],
    ) -> dict[str, Any]:
        return {
            name: db_module if name.endswith(".db_sv01_v05") else SimpleNamespace()
            for name in names
        }

    runtime_roles = {
        current_role: (tmp_path / f"{current_role}.json", b"runtime\n", {})
        for current_role in (
            operator["REFERENCE_ROLE_ID"],
            operator["COMPATIBILITY_ROLE_ID"],
        )
    }

    def remote_role(*_args: object, **kwargs: Any) -> list[dict[str, str]]:
        base_write(kwargs["local_receipt"], ATTEMPT_RAW)
        return [SESSION]

    runtime_operator = SimpleNamespace(
        _load_state_authority=lambda *_args: {},
        _outside_repository=lambda path, _repo: Path(path),
        _policy_binding=lambda *_args: {"policy": "controlled"},
        _require_distinct_slot_targets=lambda *_args: None,
        _revalidate_all_policy_snapshots=lambda *_args: None,
        _validate_ssh_policy_once=lambda _repo, _policy, slot: {"slot": slot},
    )
    runtime_lock_relative = operator["RUNTIME_LOCK_RELATIVE_PATH"]
    collector_relative = operator["COLLECTOR_RELATIVE_PATH"]
    source_records = {
        runtime_lock_relative: {"raw": b"runtime lock\n"},
        collector_relative: {"raw": b"collector source\n"},
    }
    monkeypatch.setitem(globals_dict, "sys", SimpleNamespace(modules={}))
    monkeypatch.setitem(globals_dict, "_revalidate_exact_state", lambda *_a, **_k: None)
    monkeypatch.setitem(
        globals_dict,
        "_revalidate_repository_snapshot",
        lambda *_a, **_k: None,
    )
    monkeypatch.setitem(globals_dict, "_revalidate_controls", revalidate)
    monkeypatch.setitem(globals_dict, "_verify_imported_module", lambda *_a, **_k: None)
    monkeypatch.setitem(globals_dict, "_import_modules_from_commit_bytes", imported_modules)
    monkeypatch.setitem(
        globals_dict,
        "_runtime_inputs",
        lambda *_args, **_kwargs: (b"deployment\n", runtime_roles),
    )

    def tar_fixture(path: Path, *_args: object, **_kwargs: object) -> dict[str, object]:
        raw = b"controlled fixture tar\n"
        base_write(path, raw)
        return {"byte_count": len(raw), "sha256": operator["_sha256"](raw)}

    monkeypatch.setitem(
        globals_dict,
        "_tar_fixture",
        tar_fixture,
    )
    monkeypatch.setitem(globals_dict, "_remote_role", remote_role)
    monkeypatch.setitem(globals_dict, "_write_durable", write_durable)
    monkeypatch.setitem(globals_dict, "_regular_bytes", regular_bytes)
    monkeypatch.setitem(
        globals_dict,
        "_durable_existing_bytes",
        lambda path, **_kwargs: path.read_bytes(),
    )

    arguments = SimpleNamespace(runtime_run_dir=runtime_dir, run_id=run_id)
    with pytest.raises(operator["OperatorError"]) as caught:
        operator["_execute_locked"](
            arguments,
            repo=ROOT,
            runtime_operator=runtime_operator,
            policy={},
            state_root_argument=state_root,
            git_executable=tmp_path / "git",
            commit="a" * 40,
            source_records=source_records,
        )
    manifest_path = failures_dir / f"{role_id}.failure.json"
    assert manifest_path.exists(), (
        f"operator failed without local-acceptance manifest: {caught.value!r}; "
        f"cause={caught.value.__cause__!r}"
    )
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    assert operator["_canonical_json"](manifest) == raw
    return (
        operator,
        manifest,
        attempt_path,
        final_path,
        verifier_calls,
        caught.value,
    )


def _assert_common_failure(
    operator: dict[str, Any],
    manifest: dict[str, Any],
    *,
    stage: str,
) -> None:
    role_id = operator["REFERENCE_ROLE_ID"]
    assert manifest["reason"] == "local_production_acceptance_failed"
    assert manifest["role_id"] == role_id
    assert manifest["stage"] == stage
    assert manifest["sessions"] == [SESSION]
    assert manifest["status"] == "LOCAL_ACCEPTANCE_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["artifacts"]["attempt"] == {
        "available": True,
        "byte_count": len(ATTEMPT_RAW),
        "file": f"{role_id}.local_acceptance_attempt.json",
        "persisted": True,
        "sha256": operator["_sha256"](ATTEMPT_RAW),
    }
    assert manifest["persistence_errors"] == []


def _run_campaign_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    injected_stage: str,
    runtime_failure_marker: str | None = None,
    replace_runtime_directory_during_first_remote: bool = False,
    marker_after_operator_result: str | None = None,
    tamper_after_write: str | None = None,
    remote_call_log: list[str] | None = None,
    fixture_failure_role: str = "reference",
) -> tuple[
    dict[str, Any],
    dict[str, Any],
    Path,
    dict[str, bytes],
    list[tuple[Any, ...]],
    Exception,
]:
    operator = _operator()
    globals_dict = operator["_execute_locked"].__globals__
    reference = operator["REFERENCE_ROLE_ID"]
    compatibility = operator["COMPATIBILITY_ROLE_ID"]
    fixture_failure_role_id = {
        "compatibility": compatibility,
        "reference": reference,
    }[fixture_failure_role]
    role_raws = {
        reference: b'{"controlled":"reference receipt"}\n',
        compatibility: b'{"controlled":"compatibility receipt"}\n',
    }
    state_root = tmp_path / "state"
    run_id = f"campaign-{injected_stage.replace('_', '-')}"
    run_dir = state_root / "zero-step-microgates" / "runs" / run_id
    failures_dir = run_dir / "attempts" / "failures"
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    aggregate_calls: list[tuple[Any, ...]] = []
    fixture_state = {
        "collector_written": False,
        "fixture_build_calls": 0,
        "injected": False,
        "revalidations_after_collector": 0,
        "tar_completed_role": None,
    }
    collector_path = (
        run_dir / "deployment" / Path(operator["COLLECTOR_RELATIVE_PATH"]).name
    )

    def base_write(path: Path, raw: bytes) -> None:
        with path.open("xb") as stream:
            stream.write(raw)
        assert path.read_bytes() == raw

    def write_durable(path: Path, raw: bytes) -> None:
        if (
            injected_stage == "operator_result_persistence"
            and path == run_dir / "operator_result.json"
        ):
            raise operator["OperatorError"](
                "synthetic operator-result persistence failure"
            )
        base_write(path, raw)
        if path == collector_path:
            fixture_state["collector_written"] = True
        if path.name == tamper_after_write:
            path.write_bytes(b"tampered authoritative artifact\n")
        if path == run_dir / "operator_result.json" and marker_after_operator_result:
            (runtime_dir / marker_after_operator_result).write_bytes(b"{}\n")

    def regular_bytes(path: Path, **kwargs: Any) -> bytes:
        raw = path.read_bytes()
        if not kwargs.get("allow_empty", False) and not raw:
            raise operator["OperatorError"]("synthetic empty campaign artifact")
        if len(raw) > kwargs["maximum"]:
            raise operator["OperatorError"]("synthetic oversized campaign artifact")
        return raw

    def verify(receipt_raw: bytes, *_args: object, **_kwargs: object) -> Any:
        return SimpleNamespace(
            artifact_sha256=operator["_sha256"](receipt_raw),
            status="PASS",
        )

    paired = SimpleNamespace(
        canonical_json_bytes=lambda: b'{"status":"PASS"}\n',
        status="PASS",
    )

    def aggregate(*verified: Any) -> Any:
        aggregate_calls.append(verified)
        if injected_stage == "pair_aggregation":
            raise operator["OperatorError"]("synthetic pair aggregation failure")
        return paired

    def build_fixture(*_args: object, **_kwargs: object) -> Any:
        role = (reference, compatibility)[fixture_state["fixture_build_calls"]]
        fixture_state["fixture_build_calls"] += 1
        if (
            injected_stage == "fixture_build"
            and role == fixture_failure_role_id
            and not fixture_state["injected"]
        ):
            fixture_state["injected"] = True
            raise operator["OperatorError"]("synthetic fixture_build failure")
        return SimpleNamespace(
            files={"fixture.txt": b"fixture\n"},
            manifest_sha256="e" * 64,
        )

    db_module = SimpleNamespace(
        _COLLECTOR_SOURCE_PATH=None,
        aggregate_db_sv01_pair=aggregate,
        build_db_sv01_fixture=build_fixture,
        verify_db_sv01_observation_bytes=verify,
    )

    def imported_modules(
        _repo: Path,
        _source_records: dict[str, dict[str, Any]],
        names: tuple[str, ...],
    ) -> dict[str, Any]:
        return {
            name: db_module if name.endswith(".db_sv01_v05") else SimpleNamespace()
            for name in names
        }

    runtime_roles = {
        role: (tmp_path / f"{role}.json", b"runtime\n", {})
        for role in (reference, compatibility)
    }

    remote_calls = 0

    def remote_role(*_args: object, **kwargs: Any) -> list[dict[str, str]]:
        nonlocal remote_calls
        remote_calls += 1
        role = kwargs["role_id"]
        if remote_call_log is not None:
            remote_call_log.append(role)
        if injected_stage == "cross_role_final_drift" and role == compatibility:
            first_final = run_dir / "receipts" / f"{reference}.json"
            first_final.write_bytes(TAMPERED_FINAL_RAW)
        if remote_calls == 1 and runtime_failure_marker is not None:
            (runtime_dir / runtime_failure_marker).write_bytes(b"{}\n")
        if remote_calls == 1 and replace_runtime_directory_during_first_remote:
            runtime_dir.rename(tmp_path / "runtime-replaced-authority")
            runtime_dir.mkdir()
        base_write(kwargs["local_receipt"], role_raws[role])
        return [{"session_id": f"controlled-{role}"}]

    runtime_operator = SimpleNamespace(
        _load_state_authority=lambda *_args: {},
        _outside_repository=lambda path, _repo: Path(path),
        _policy_binding=lambda *_args: {"policy": "controlled"},
        _require_distinct_slot_targets=lambda *_args: None,
        _revalidate_all_policy_snapshots=lambda *_args: None,
        _validate_ssh_policy_once=lambda _repo, _policy, slot: {"slot": slot},
    )
    source_records = {
        operator["RUNTIME_LOCK_RELATIVE_PATH"]: {"raw": b"runtime lock\n"},
        operator["COLLECTOR_RELATIVE_PATH"]: {"raw": b"collector source\n"},
    }
    production_revalidate = globals_dict["_revalidate_controls"]

    def revalidate(*args: object, **kwargs: object) -> None:
        production_revalidate(*args, **kwargs)
        if fixture_state["collector_written"]:
            fixture_state["revalidations_after_collector"] += 1
        fail_pre_fixture = (
            injected_stage == "pre_fixture_revalidation"
            and fixture_state["revalidations_after_collector"]
            == (2 if fixture_failure_role_id == reference else 4)
        )
        fail_post_fixture = (
            injected_stage == "post_fixture_revalidation"
            and fixture_state["tar_completed_role"] == fixture_failure_role_id
        )
        if (
            (fail_pre_fixture or fail_post_fixture)
            and not fixture_state["injected"]
        ):
            fixture_state["injected"] = True
            raise operator["OperatorError"](
                f"synthetic {injected_stage} failure"
            )

    def tar_fixture(path: Path, *_args: object, **_kwargs: object) -> dict[str, object]:
        role = (reference, compatibility)[fixture_state["fixture_build_calls"] - 1]
        if (
            injected_stage == "fixture_tar"
            and role == fixture_failure_role_id
            and not fixture_state["injected"]
        ):
            fixture_state["injected"] = True
            raise operator["OperatorError"]("synthetic fixture_tar failure")
        raw = f"controlled {role} fixture tar\n".encode("ascii")
        base_write(path, raw)
        fixture_state["tar_completed_role"] = role
        return {"byte_count": len(raw), "sha256": operator["_sha256"](raw)}

    monkeypatch.setitem(globals_dict, "sys", SimpleNamespace(modules={}))
    monkeypatch.setitem(globals_dict, "_revalidate_exact_state", lambda *_a, **_k: None)
    monkeypatch.setitem(
        globals_dict,
        "_revalidate_repository_snapshot",
        lambda *_a, **_k: None,
    )
    monkeypatch.setitem(globals_dict, "_revalidate_controls", revalidate)
    monkeypatch.setitem(globals_dict, "_verify_imported_module", lambda *_a, **_k: None)
    monkeypatch.setitem(globals_dict, "_import_modules_from_commit_bytes", imported_modules)
    monkeypatch.setitem(
        globals_dict,
        "_runtime_inputs",
        lambda *_args, **_kwargs: (b"deployment\n", runtime_roles),
    )
    monkeypatch.setitem(
        globals_dict,
        "_tar_fixture",
        tar_fixture,
    )
    monkeypatch.setitem(globals_dict, "_remote_role", remote_role)
    monkeypatch.setitem(globals_dict, "_write_durable", write_durable)
    monkeypatch.setitem(globals_dict, "_regular_bytes", regular_bytes)
    monkeypatch.setitem(
        globals_dict,
        "_durable_existing_bytes",
        lambda path, **_kwargs: path.read_bytes(),
    )
    monkeypatch.setitem(
        globals_dict,
        "_runtime_state_binding",
        lambda *_args, **_kwargs: {"state": "controlled"},
    )
    monkeypatch.setitem(
        globals_dict,
        "_source_snapshot_sha256",
        lambda *_args, **_kwargs: "b" * 64,
    )

    arguments = SimpleNamespace(runtime_run_dir=runtime_dir, run_id=run_id)
    with pytest.raises(operator["OperatorError"]) as caught:
        operator["_execute_locked"](
            arguments,
            repo=ROOT,
            runtime_operator=runtime_operator,
            policy={},
            state_root_argument=state_root,
            git_executable=tmp_path / "git",
            commit="a" * 40,
            source_records=source_records,
        )
    manifest_path = failures_dir / "campaign.failure.json"
    assert manifest_path.exists(), (
        f"operator failed without campaign manifest: {caught.value!r}; "
        f"cause={caught.value.__cause__!r}"
    )
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    assert operator["_canonical_json"](manifest) == raw
    return operator, manifest, run_dir, role_raws, aggregate_calls, caught.value


@pytest.mark.parametrize(
    ("injected_stage", "fixture_failure_role"),
    (
        ("pre_fixture_revalidation", "reference"),
        ("fixture_build", "reference"),
        ("fixture_tar", "reference"),
        ("post_fixture_revalidation", "reference"),
        ("pre_fixture_revalidation", "compatibility"),
        ("fixture_build", "compatibility"),
        ("fixture_tar", "compatibility"),
        ("post_fixture_revalidation", "compatibility"),
    ),
)
def test_fixture_prestart_failure_is_canonical_and_never_calls_remote(
    injected_stage: str,
    fixture_failure_role: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    remote_call_log: list[str] = []
    operator, manifest, run_dir, _role_raws, aggregate_calls, error = (
        _run_campaign_failure(
            tmp_path,
            monkeypatch,
            injected_stage=injected_stage,
            remote_call_log=remote_call_log,
            fixture_failure_role=fixture_failure_role,
        )
    )
    failed_role = operator[
        "COMPATIBILITY_ROLE_ID"
        if fixture_failure_role == "compatibility"
        else "REFERENCE_ROLE_ID"
    ]
    expected_stage = f"{failed_role}_{injected_stage}"
    assert expected_stage in str(error)
    assert manifest["stage"] == expected_stage
    assert manifest["reason"] == "db_sv01_campaign_acceptance_failed"
    assert manifest["status"] == (
        "PARTIAL_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    )
    assert manifest["sessions"] == {}
    assert manifest["role_artifacts"] == {}
    assert manifest["persistence_errors"] == []
    assert manifest["operator_result_written"] is False
    assert manifest["operation_errors"] == [
        {
            "error_type": "OperatorError",
            "message": f"synthetic {injected_stage} failure",
            "stage": expected_stage,
        }
    ]
    assert remote_call_log == []
    assert aggregate_calls == []
    assert list((run_dir / "attempts").glob("*.json")) == []
    assert list((run_dir / "receipts").iterdir()) == []
    assert not (run_dir / "paired_verdict.json").exists()
    assert not (run_dir / "operator_result.json").exists()
    assert manifest["related_artifacts"] == {
        "operator_result.json": {
            "available": False,
            "byte_count": None,
            "sha256": None,
        },
        "paired_verdict.json": {
            "available": False,
            "byte_count": None,
            "sha256": None,
        },
    }


@pytest.mark.parametrize(
    "marker_name",
    ("campaign.failure.json", "deployment_campaign.failure.json"),
)
def test_first_remote_role_runtime_failure_authority_aborts_campaign(
    marker_name: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, manifest, run_dir, _role_raws, aggregate_calls, error = (
        _run_campaign_failure(
            tmp_path,
            monkeypatch,
            injected_stage=f"runtime_marker_{marker_name.split('.')[0]}",
            runtime_failure_marker=marker_name,
        )
    )
    reference = operator["REFERENCE_ROLE_ID"]
    compatibility = operator["COMPATIBILITY_ROLE_ID"]

    assert f"{reference}_post_remote_role_revalidation" in str(error)
    assert manifest["stage"] == f"{reference}_post_remote_role_revalidation"
    assert manifest["operator_result_written"] is False
    assert aggregate_calls == []
    assert not (run_dir / "operator_result.json").exists()
    assert not (run_dir / "attempts" / f"{compatibility}.json").exists()


def test_runtime_directory_replacement_between_controls_aborts_campaign(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, manifest, run_dir, _role_raws, aggregate_calls, error = (
        _run_campaign_failure(
            tmp_path,
            monkeypatch,
            injected_stage="runtime_directory_replacement",
            replace_runtime_directory_during_first_remote=True,
        )
    )
    reference = operator["REFERENCE_ROLE_ID"]

    assert f"{reference}_post_remote_role_revalidation" in str(error)
    assert manifest["stage"] == f"{reference}_post_remote_role_revalidation"
    assert manifest["operator_result_written"] is False
    assert aggregate_calls == []
    assert not (run_dir / "operator_result.json").exists()


def test_marker_created_after_operator_result_still_has_failure_authority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, manifest, run_dir, _role_raws, aggregate_calls, error = (
        _run_campaign_failure(
            tmp_path,
            monkeypatch,
            injected_stage="runtime_marker_after_operator_result",
            marker_after_operator_result="campaign.failure.json",
        )
    )

    assert "post_result_state_revalidation" in str(error)
    assert manifest["stage"] == "post_result_state_revalidation"
    assert manifest["operator_result_written"] is True
    assert len(aggregate_calls) == 1
    assert (run_dir / "operator_result.json").exists()
    assert manifest["status"].endswith("CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED")


@pytest.mark.parametrize(
    ("artifact_name", "expected_stage"),
    (
        ("paired_verdict.json", "post_paired_verdict_revalidation"),
        ("operator_result.json", "final_authoritative_artifact_revalidation"),
    ),
)
def test_post_write_authoritative_artifact_tamper_aborts_campaign(
    artifact_name: str,
    expected_stage: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator, manifest, run_dir, _role_raws, aggregate_calls, error = (
        _run_campaign_failure(
            tmp_path,
            monkeypatch,
            injected_stage=f"tamper_{artifact_name}",
            tamper_after_write=artifact_name,
        )
    )

    assert expected_stage in str(error)
    assert manifest["stage"] == expected_stage
    assert manifest["status"].endswith("CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED")
    assert len(aggregate_calls) == 1
    assert (run_dir / artifact_name).read_bytes() == (
        b"tampered authoritative artifact\n"
    )


def _assert_campaign_role_artifacts(
    operator: dict[str, Any],
    manifest: dict[str, Any],
    role_raws: dict[str, bytes],
    *,
    drifted_role: str | None = None,
) -> None:
    assert manifest["status"] == "CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["reason"] == "db_sv01_campaign_acceptance_failed"
    assert manifest["persistence_errors"] == []
    for role, expected_raw in role_raws.items():
        artifacts = manifest["role_artifacts"][role]
        assert artifacts["accepted"]["persisted"] is True
        assert artifacts["accepted"]["sha256"] == operator["_sha256"](
            expected_raw
        )
        assert artifacts["final"]["available"] is True
        assert artifacts["final"]["path_entry_present"] is True
        assert artifacts["final"]["persisted"] is True
        assert artifacts["final"]["matches_accepted"] is (role != drifted_role)


def test_production_verifier_rejection_persists_attempt_and_session_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator, manifest, _attempt, final, verifier_calls, error = (
        _run_acceptance_failure(
            tmp_path,
            monkeypatch,
            injected_stage="production_verifier",
        )
    )
    _assert_common_failure(operator, manifest, stage="production_verifier")
    assert verifier_calls == [ATTEMPT_RAW]
    assert "production_verifier" in str(error)
    assert "synthetic production verifier rejection" in manifest["operation_errors"][
        0
    ]["message"]
    assert manifest["artifacts"]["final"]["available"] is False
    assert not final.exists()


def test_final_copy_failure_persists_rejected_attempt_without_final_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator, manifest, _attempt, final, verifier_calls, error = (
        _run_acceptance_failure(
            tmp_path,
            monkeypatch,
            injected_stage="final_copy",
        )
    )
    _assert_common_failure(operator, manifest, stage="final_copy")
    assert verifier_calls == [ATTEMPT_RAW]
    assert "final_copy" in str(error)
    assert "synthetic final copy failure" in manifest["operation_errors"][0][
        "message"
    ]
    assert manifest["artifacts"]["final"]["available"] is False
    assert not final.exists()


def test_post_final_copy_revalidation_failure_records_both_exact_copies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator, manifest, _attempt, final, verifier_calls, error = (
        _run_acceptance_failure(
            tmp_path,
            monkeypatch,
            injected_stage="post_final_copy_revalidation",
        )
    )
    _assert_common_failure(
        operator,
        manifest,
        stage="post_final_copy_revalidation",
    )
    assert verifier_calls == [ATTEMPT_RAW]
    assert "post_final_copy_revalidation" in str(error)
    assert final.read_bytes() == ATTEMPT_RAW
    assert manifest["artifacts"]["final"] == {
        "available": True,
        "byte_count": len(ATTEMPT_RAW),
        "file": f"receipts/{operator['REFERENCE_ROLE_ID']}.json",
        "forensic_file": (
            f"{operator['REFERENCE_ROLE_ID']}.local_acceptance_final.json"
        ),
        "forensic_persisted": True,
        "matches_attempt": True,
        "persisted": True,
        "sha256": operator["_sha256"](ATTEMPT_RAW),
    }


def test_post_copy_revalidation_tamper_is_rejected_by_exact_final_readback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator, manifest, _attempt, final, verifier_calls, error = (
        _run_acceptance_failure(
            tmp_path,
            monkeypatch,
            injected_stage="post_final_copy_tamper",
        )
    )
    _assert_common_failure(operator, manifest, stage="post_final_copy_readback")
    assert verifier_calls == [ATTEMPT_RAW]
    assert "post_final_copy_readback" in str(error)
    assert "final receipt bytes drifted" in manifest["operation_errors"][0][
        "message"
    ]
    assert final.read_bytes() == TAMPERED_FINAL_RAW
    assert manifest["artifacts"]["final"] == {
        "available": True,
        "byte_count": len(TAMPERED_FINAL_RAW),
        "file": f"receipts/{operator['REFERENCE_ROLE_ID']}.json",
        "forensic_file": (
            f"{operator['REFERENCE_ROLE_ID']}.local_acceptance_final.json"
        ),
        "forensic_persisted": True,
        "matches_attempt": False,
        "persisted": False,
        "sha256": operator["_sha256"](TAMPERED_FINAL_RAW),
    }


def test_final_copy_write_then_raise_marks_final_available_but_unconfirmed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator, manifest, _attempt, final, verifier_calls, error = (
        _run_acceptance_failure(
            tmp_path,
            monkeypatch,
            injected_stage="final_copy_after_write",
        )
    )
    _assert_common_failure(operator, manifest, stage="final_copy")
    assert verifier_calls == [ATTEMPT_RAW]
    assert "final_copy" in str(error)
    assert "failure after complete write" in manifest["operation_errors"][0][
        "message"
    ]
    assert final.read_bytes() == ATTEMPT_RAW
    assert manifest["artifacts"]["final"] == {
        "available": True,
        "byte_count": len(ATTEMPT_RAW),
        "file": f"receipts/{operator['REFERENCE_ROLE_ID']}.json",
        "forensic_file": (
            f"{operator['REFERENCE_ROLE_ID']}.local_acceptance_final.json"
        ),
        "forensic_persisted": True,
        "matches_attempt": True,
        "persisted": False,
        "sha256": operator["_sha256"](ATTEMPT_RAW),
    }


def test_attempt_read_failure_recovers_and_persists_exact_attempt_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator, manifest, attempt, final, verifier_calls, error = (
        _run_acceptance_failure(
            tmp_path,
            monkeypatch,
            injected_stage="attempt_read",
        )
    )
    _assert_common_failure(operator, manifest, stage="attempt_read")
    assert verifier_calls == []
    assert "attempt_read" in str(error)
    assert attempt.read_bytes() == ATTEMPT_RAW
    assert "synthetic attempt read failure" in manifest["operation_errors"][0][
        "message"
    ]
    assert manifest["artifacts"]["final"]["available"] is False
    assert not final.exists()


def test_second_role_activity_cannot_hide_first_final_receipt_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator, manifest, run_dir, role_raws, aggregate_calls, error = (
        _run_campaign_failure(
            tmp_path,
            monkeypatch,
            injected_stage="cross_role_final_drift",
        )
    )
    reference = operator["REFERENCE_ROLE_ID"]
    compatibility = operator["COMPATIBILITY_ROLE_ID"]
    assert manifest["stage"] == "pre_pair_final_receipt_revalidation"
    assert "pre_pair_final_receipt_revalidation" in str(error)
    assert aggregate_calls == []
    assert manifest["sessions"] == {
        reference: [{"session_id": f"controlled-{reference}"}],
        compatibility: [{"session_id": f"controlled-{compatibility}"}],
    }
    _assert_campaign_role_artifacts(
        operator,
        manifest,
        role_raws,
        drifted_role=reference,
    )
    first_final = run_dir / "receipts" / f"{reference}.json"
    assert first_final.read_bytes() == TAMPERED_FINAL_RAW
    assert manifest["role_artifacts"][reference]["final"]["sha256"] == operator[
        "_sha256"
    ](TAMPERED_FINAL_RAW)
    assert manifest["operator_result_written"] is False
    assert not (run_dir / "operator_result.json").exists()


@pytest.mark.parametrize(
    ("injected_stage", "expected_aggregate_calls", "paired_written", "message"),
    (
        ("pair_aggregation", 1, False, "synthetic pair aggregation failure"),
        (
            "operator_result_persistence",
            1,
            True,
            "synthetic operator-result persistence failure",
        ),
    ),
)
def test_campaign_stage_failures_persist_structured_diagnostics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    injected_stage: str,
    expected_aggregate_calls: int,
    paired_written: bool,
    message: str,
) -> None:
    operator, manifest, run_dir, role_raws, aggregate_calls, error = (
        _run_campaign_failure(
            tmp_path,
            monkeypatch,
            injected_stage=injected_stage,
        )
    )
    assert manifest["stage"] == injected_stage
    assert injected_stage in str(error)
    assert len(aggregate_calls) == expected_aggregate_calls
    assert message in manifest["operation_errors"][0]["message"]
    _assert_campaign_role_artifacts(operator, manifest, role_raws)
    paired_path = run_dir / "paired_verdict.json"
    assert paired_path.exists() is paired_written
    assert manifest["related_artifacts"]["paired_verdict.json"][
        "available"
    ] is paired_written
    assert manifest["related_artifacts"]["operator_result.json"][
        "available"
    ] is False
    assert manifest["operator_result_written"] is False
    assert not (run_dir / "operator_result.json").exists()
