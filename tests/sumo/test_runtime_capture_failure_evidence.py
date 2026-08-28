from __future__ import annotations

import json
import os
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import pytest


ROOT = Path(__file__).resolve().parents[2]
OPERATOR_PATH = ROOT / "scripts" / "sumo" / "operator_server_runtime_capture_v05.py"
ROLE_ID = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
CAPTURE_ID = "capture-runtime-failure-test"
RUN_ID = "runtime-failure-test"
SESSION_ID = "session-runtime-failure-test"


def _operator() -> dict[str, Any]:
    return runpy.run_path(str(OPERATOR_PATH))


def _case(tmp_path: Path) -> tuple[Path, Path, dict[str, Any]]:
    repo = tmp_path / "repo"
    run_directory = tmp_path / "state" / "runs" / RUN_ID
    repo.mkdir()
    run_directory.mkdir(parents=True)
    reservation = {
        "capture_id": CAPTURE_ID,
        "capture_sequence": 7,
        "host_slot": "GPU1",
        "role_id": ROLE_ID,
        "run_id": RUN_ID,
    }
    return repo, run_directory, reservation


def _summary(operator: dict[str, Any], receipt: bytes) -> bytes:
    value = {
        "audit_sha256": "b" * 64,
        "capture_id": CAPTURE_ID,
        "mode": "CAPTURE",
        "receipt_byte_count": len(receipt),
        "receipt_sha256": operator["hashlib"].sha256(receipt).hexdigest(),
        "session_id": SESSION_ID,
        "status": "READY_TO_STREAM",
    }
    return (
        b"OpenSSH diagnostic\nT2_OPERATOR_REMOTE_SUMMARY:"
        + operator["_canonical_bytes"](value)
    )


def _install_common_mocks(
    operator: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    globals_ = operator["_capture_remote"].__globals__
    monkeypatch.setitem(globals_, "_new_session_id", lambda: SESSION_ID)
    monkeypatch.setitem(globals_, "_remote_wrapper_command", lambda **_kwargs: "cmd")
    monkeypatch.setitem(globals_, "_ssh_base", lambda *_args, **_kwargs: ["ssh"])
    monkeypatch.setitem(globals_, "_client_environment", lambda: {})
    monkeypatch.setitem(
        globals_,
        "_revalidate_policy_snapshot",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setitem(
        globals_,
        "_session_record",
        lambda _stderr, _policy, session_id: {
            "authentication_method": "publickey",
            "session_id": session_id,
        },
    )
    monkeypatch.setitem(
        globals_,
        "_production_verify",
        lambda *_args, **_kwargs: {"artifact_sha256": "a" * 64},
    )
    return globals_


def _invoke(
    operator: dict[str, Any],
    *,
    repo: Path,
    run_directory: Path,
    reservation: dict[str, Any],
) -> tuple[bytes, dict[str, Any]]:
    return operator["_capture_remote"](
        mode="capture",
        repo=repo,
        run_directory=run_directory,
        external_policy={"slots": {"GPU1": {"alias": "gpu1"}}},
        slot_id="GPU1",
        effective_policy={},
        reservation=reservation,
        commit="c" * 40,
        manifest_sha256="d" * 64,
        policy_binding_sha256="e" * 64,
        lock_raw=b"lock",
        controlled_records={},
    )


def _manifest(operator: dict[str, Any], run_directory: Path) -> dict[str, Any]:
    path = (
        run_directory
        / "failures"
        / f"{CAPTURE_ID}-{SESSION_ID}.failure.json"
    )
    raw = path.read_bytes()
    value = json.loads(raw.decode("utf-8", errors="strict"))
    assert raw == operator["_canonical_bytes"](value)
    return value


def _completed(
    receipt: bytes,
    stderr: bytes,
    *,
    return_code: int = 0,
) -> Callable[..., SimpleNamespace]:
    def run(*_args: Any, **kwargs: Any) -> SimpleNamespace:
        stdout_limit = kwargs["stdout_limit"]
        stderr_limit = kwargs["stderr_limit"]
        return SimpleNamespace(
            returncode=return_code,
            stderr=stderr[: stderr_limit + 1],
            stderr_overbound=len(stderr) > stderr_limit,
            stdout=receipt[: stdout_limit + 1],
            stdout_overbound=len(receipt) > stdout_limit,
            timed_out=False,
        )

    return run


def test_rc255_persists_partial_stdout_stderr_and_attempt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = _install_common_mocks(operator, monkeypatch)
    repo, run_directory, reservation = _case(tmp_path)
    stdout = b"partial-remote-receipt"
    stderr = b"ssh: connection closed\n"
    monkeypatch.setitem(
        globals_,
        "_run_bounded_process",
        _completed(stdout, stderr, return_code=255),
    )

    with pytest.raises(operator["OperatorError"], match="capture_ssh_return_code"):
        _invoke(
            operator,
            repo=repo,
            run_directory=run_directory,
            reservation=reservation,
        )

    manifest = _manifest(operator, run_directory)
    assert manifest["stage"] == "capture_ssh_return_code"
    assert manifest["return_code"] == 255
    assert manifest["operator_result_written"] is False
    for name, raw in (("ssh_stdout", stdout), ("ssh_stderr", stderr)):
        record = manifest["artifacts"][name]
        assert record["available"] is True
        assert record["persisted"] is True
        assert (run_directory / "failures" / record["file"]).read_bytes() == raw
    assert manifest["artifacts"]["attempt_receipt"]["persisted"] is True


def test_timeout_expired_persists_partial_streams_without_real_ssh(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = _install_common_mocks(operator, monkeypatch)
    repo, run_directory, reservation = _case(tmp_path)
    stdout = b"timeout-partial-receipt"
    stderr = b"timeout-partial-stderr"

    def timeout(*_args: Any, **_kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(
            returncode=1,
            stderr=stderr,
            stderr_overbound=False,
            stdout=stdout,
            stdout_overbound=False,
            timed_out=True,
        )

    monkeypatch.setitem(globals_, "_run_bounded_process", timeout)
    with pytest.raises(operator["OperatorError"], match="capture_ssh_timeout"):
        _invoke(
            operator,
            repo=repo,
            run_directory=run_directory,
            reservation=reservation,
        )

    manifest = _manifest(operator, run_directory)
    assert manifest["stage"] == "capture_ssh_timeout"
    assert manifest["artifacts"]["ssh_stdout"]["persisted"] is True
    assert manifest["artifacts"]["ssh_stderr"]["persisted"] is True
    attempt = manifest["artifacts"]["attempt_receipt"]
    assert attempt["persisted"] is True
    assert (run_directory / "attempts" / attempt["file"]).read_bytes() == stdout


def test_production_verifier_rejection_preserves_bound_attempt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = _install_common_mocks(operator, monkeypatch)
    repo, run_directory, reservation = _case(tmp_path)
    receipt = b'{"server":"receipt"}\n'
    stderr = _summary(operator, receipt)
    monkeypatch.setitem(
        globals_,
        "_run_bounded_process",
        _completed(receipt, stderr),
    )

    def reject_verifier(*_args: Any, **_kwargs: Any) -> None:
        raise operator["OperatorError"]("production verifier rejected receipt")

    monkeypatch.setitem(globals_, "_production_verify", reject_verifier)
    with pytest.raises(operator["OperatorError"], match="capture_production_verifier"):
        _invoke(
            operator,
            repo=repo,
            run_directory=run_directory,
            reservation=reservation,
        )

    manifest = _manifest(operator, run_directory)
    assert manifest["stage"] == "capture_production_verifier"
    assert manifest["production_verifier_passed"] is False
    assert manifest["summary"]["receipt_byte_count"] == len(receipt)
    assert manifest["artifacts"]["attempt_receipt"]["persisted"] is True
    assert manifest["artifacts"]["final_receipt"]["available"] is False


@pytest.mark.parametrize(
    ("failure_kind", "expected_stage", "final_available"),
    (
        ("copy", "capture_final_receipt_persistence", False),
        ("readback", "capture_final_receipt_readback", True),
    ),
)
def test_final_copy_and_exact_readback_failures_are_diagnosed(
    failure_kind: str,
    expected_stage: str,
    final_available: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = _install_common_mocks(operator, monkeypatch)
    repo, run_directory, reservation = _case(tmp_path)
    receipt = b'{"server":"receipt"}\n'
    monkeypatch.setitem(
        globals_,
        "_run_bounded_process",
        _completed(receipt, _summary(operator, receipt)),
    )
    final_path = run_directory / "receipts" / f"{CAPTURE_ID}.json"
    if failure_kind == "copy":
        original_write = globals_["_write_exclusive"]

        def fail_copy(path: Path, raw: bytes, **kwargs: Any) -> None:
            if path == final_path:
                raise operator["OperatorError"]("injected final copy failure")
            original_write(path, raw, **kwargs)

        monkeypatch.setitem(globals_, "_write_exclusive", fail_copy)
    else:
        original_snapshot = globals_["_regular_nofollow_snapshot"]
        final_reads = 0

        def fail_readback(path: Path, **kwargs: Any) -> dict[str, Any]:
            nonlocal final_reads
            if path == final_path:
                final_reads += 1
                if final_reads == 1:
                    raise operator["OperatorError"]("injected final readback failure")
            return original_snapshot(path, **kwargs)

        monkeypatch.setitem(
            globals_,
            "_regular_nofollow_snapshot",
            fail_readback,
        )

    with pytest.raises(operator["OperatorError"], match=expected_stage):
        _invoke(
            operator,
            repo=repo,
            run_directory=run_directory,
            reservation=reservation,
        )

    manifest = _manifest(operator, run_directory)
    assert manifest["stage"] == expected_stage
    assert manifest["production_verifier_passed"] is True
    assert manifest["artifacts"]["final_receipt"]["available"] is final_available
    if final_available:
        assert manifest["artifacts"]["final_receipt"]["persisted"] is True
        assert final_path.read_bytes() == receipt
    assert manifest["session_audit_accepted"] is False


def test_session_audit_failure_retains_verified_final_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = _install_common_mocks(operator, monkeypatch)
    repo, run_directory, reservation = _case(tmp_path)
    receipt = b'{"server":"receipt"}\n'
    monkeypatch.setitem(
        globals_,
        "_run_bounded_process",
        _completed(receipt, _summary(operator, receipt)),
    )
    audit_path = run_directory / "sessions" / f"{SESSION_ID}.json"
    original_write = globals_["_write_exclusive"]

    def fail_audit(path: Path, raw: bytes, **kwargs: Any) -> None:
        if path == audit_path:
            raise operator["OperatorError"]("injected session audit failure")
        original_write(path, raw, **kwargs)

    monkeypatch.setitem(globals_, "_write_exclusive", fail_audit)
    with pytest.raises(operator["OperatorError"], match="session_audit_persistence"):
        _invoke(
            operator,
            repo=repo,
            run_directory=run_directory,
            reservation=reservation,
        )

    manifest = _manifest(operator, run_directory)
    assert manifest["stage"] == "capture_session_audit_persistence"
    assert manifest["production_verifier_passed"] is True
    assert manifest["artifacts"]["final_receipt"]["persisted"] is True
    assert manifest["artifacts"]["session_audit"]["available"] is False
    assert manifest["session_audit_accepted"] is False


def test_overbound_stdout_is_available_but_never_persisted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = _install_common_mocks(operator, monkeypatch)
    repo, run_directory, reservation = _case(tmp_path)
    stdout = b"x" * (operator["MAX_RECEIPT_BYTES"] + 1)
    monkeypatch.setitem(
        globals_,
        "_run_bounded_process",
        _completed(stdout, b""),
    )

    with pytest.raises(operator["OperatorError"], match="capture_stdout_bound"):
        _invoke(
            operator,
            repo=repo,
            run_directory=run_directory,
            reservation=reservation,
        )

    manifest = _manifest(operator, run_directory)
    stdout_record = manifest["artifacts"]["ssh_stdout"]
    assert manifest["stage"] == "capture_stdout_bound"
    assert manifest["status"] == "PARTIAL_CAPTURE_FAILURE_DIAGNOSTICS_PERSISTED"
    assert stdout_record["available"] is True
    assert stdout_record["bounded"] is False
    assert stdout_record["byte_count"] is None
    assert stdout_record["captured_prefix_byte_count"] == operator[
        "MAX_RECEIPT_BYTES"
    ]
    assert stdout_record["observed_byte_count_at_least"] == len(stdout)
    assert stdout_record["persisted"] is True
    assert stdout_record["truncated"] is True
    assert (
        run_directory / "failures" / stdout_record["file"]
    ).read_bytes() == stdout[: operator["MAX_RECEIPT_BYTES"]]
    failure_manifest = (
        run_directory
        / "failures"
        / f"{CAPTURE_ID}-{SESSION_ID}.failure.json"
    )
    assert failure_manifest.stat().st_size < 65536


@pytest.mark.parametrize(
    "stage",
    ("deployment_bootstrap", "deployment_scp", "deployment_extract"),
)
def test_deployment_failure_writes_run_level_bounded_manifest(
    stage: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = operator["_deploy"].__globals__
    run_directory = tmp_path / "run"
    run_directory.mkdir()
    stdout = b"deployment partial stdout"
    stderr = b"deployment partial stderr"
    ssh_calls = 0

    def controlled_ssh(*_args: Any, **_kwargs: Any) -> tuple[bytes, dict[str, Any]]:
        nonlocal ssh_calls
        ssh_calls += 1
        if stage == "deployment_bootstrap" and ssh_calls == 1:
            raise operator["_TransportForensicError"](
                "injected bootstrap failure",
                return_code=23,
                stdout=stdout,
                stderr=stderr,
            )
        if stage == "deployment_extract" and ssh_calls == 2:
            raise operator["_TransportForensicError"](
                "injected extract failure",
                return_code=23,
                stdout=stdout,
                stderr=stderr,
            )
        return b"", {"session_id": f"deployment-session-{ssh_calls}"}

    def controlled_scp(*_args: Any, **kwargs: Any) -> SimpleNamespace:
        if stage == "deployment_scp":
            return _completed(stdout, stderr, return_code=23)(**kwargs)
        return _completed(b"", b"scp-session")(**kwargs)

    monkeypatch.setitem(globals_, "_run_ssh_text", controlled_ssh)
    monkeypatch.setitem(globals_, "_revalidate_policy_snapshot", lambda *_args: None)
    monkeypatch.setitem(globals_, "_ssh_base", lambda *_args, **_kwargs: ["scp"])
    monkeypatch.setitem(globals_, "_client_environment", lambda: {})
    monkeypatch.setitem(
        globals_,
        "_session_record",
        lambda _stderr, _policy, session_id: {"session_id": session_id},
    )
    monkeypatch.setitem(globals_, "_run_bounded_process", controlled_scp)
    source_records = {
        relative: {"sha256": "f" * 64}
        for relative in operator["DEPLOYED_SOURCE_PATHS"]
    }
    with pytest.raises(operator["OperatorError"], match=stage):
        operator["_deploy"](
            repo=tmp_path / "repo",
            external_policy={"slots": {"GPU1": {"alias": "gpu1"}}},
            slot_id="GPU1",
            effective_policy={},
            run_id=RUN_ID,
            commit="c" * 40,
            bundle_path=run_directory / "source.tar",
            manifest_path=run_directory / "deployment_manifest.json",
            bundle_sha256="d" * 64,
            manifest_sha256="e" * 64,
            source_records=source_records,
        )

    path = run_directory / "failures" / "deployment-GPU1.failure.json"
    raw = path.read_bytes()
    manifest = json.loads(raw.decode("utf-8", errors="strict"))
    assert raw == operator["_canonical_bytes"](manifest)
    assert manifest["stage"] == stage
    assert manifest["return_code"] == 23
    assert manifest["original_error"]["message_truncated"] is False
    expected_prior_count = 0 if stage == "deployment_bootstrap" else 1
    if stage == "deployment_extract":
        expected_prior_count = 2
    assert len(manifest["successful_prior_sessions"]) == expected_prior_count
    for name, expected in (("stdout", stdout), ("stderr", stderr)):
        artifact = manifest["artifacts"][name]
        assert artifact["available"] is True
        assert artifact["persisted"] is True
        assert (run_directory / "failures" / artifact["file"]).read_bytes() == expected


@pytest.mark.parametrize("failure_kind", ("session", "summary"))
def test_session_and_summary_failures_are_forensically_distinct(
    failure_kind: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = _install_common_mocks(operator, monkeypatch)
    repo, run_directory, reservation = _case(tmp_path)
    receipt = b'{"server":"receipt"}\n'
    stderr = _summary(operator, receipt)
    if failure_kind == "summary":
        stderr = b"OpenSSH diagnostic without wrapper summary\n"
    else:
        monkeypatch.setitem(
            globals_,
            "_session_record",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                operator["OperatorError"]("session rejected")
            ),
        )
    monkeypatch.setitem(
        globals_,
        "_run_bounded_process",
        _completed(receipt, stderr),
    )
    expected_stage = (
        "capture_session_evidence"
        if failure_kind == "session"
        else "capture_remote_summary"
    )

    with pytest.raises(operator["OperatorError"], match=expected_stage):
        _invoke(
            operator,
            repo=repo,
            run_directory=run_directory,
            reservation=reservation,
        )

    manifest = _manifest(operator, run_directory)
    assert manifest["stage"] == expected_stage
    assert manifest["artifacts"]["attempt_receipt"]["persisted"] is True


def test_success_requires_final_and_session_audit_exact_readback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = _install_common_mocks(operator, monkeypatch)
    repo, run_directory, reservation = _case(tmp_path)
    receipt = b'{"server":"receipt"}\n'
    monkeypatch.setitem(
        globals_,
        "_run_bounded_process",
        _completed(receipt, _summary(operator, receipt)),
    )

    raw, audit = _invoke(
        operator,
        repo=repo,
        run_directory=run_directory,
        reservation=reservation,
    )

    assert raw == receipt
    assert audit["artifact_sha256"] == "a" * 64
    assert (run_directory / "receipts" / f"{CAPTURE_ID}.json").read_bytes() == receipt
    audit_path = run_directory / "sessions" / f"{SESSION_ID}.json"
    assert audit_path.read_bytes() == operator["_canonical_bytes"](audit)
    assert not (
        run_directory
        / "failures"
        / f"{CAPTURE_ID}-{SESSION_ID}.failure.json"
    ).exists()


def test_existing_failure_manifest_is_not_overwritten_and_errors_are_bounded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    globals_ = _install_common_mocks(operator, monkeypatch)
    repo, run_directory, reservation = _case(tmp_path)
    failures = run_directory / "failures"
    failures.mkdir()
    manifest_path = failures / f"{CAPTURE_ID}-{SESSION_ID}.failure.json"
    existing = b'{"origin":"earlier_failure"}\n'
    manifest_path.write_bytes(existing)
    monkeypatch.setitem(
        globals_,
        "_run_bounded_process",
        _completed(b"partial", b"failure", return_code=255),
    )

    with pytest.raises(
        operator["OperatorError"],
        match="canonical diagnostics could not be persisted",
    ):
        _invoke(
            operator,
            repo=repo,
            run_directory=run_directory,
            reservation=reservation,
        )

    assert manifest_path.read_bytes() == existing
    bounded = operator["_bounded_error_record"](
        "bounded_error_test",
        ValueError("x" * (operator["MAX_FAILURE_ERROR_CHARS"] + 200)),
    )
    assert len(bounded["message"]) == operator["MAX_FAILURE_ERROR_CHARS"]
    assert bounded["message_truncated"] is True
    with pytest.raises(ValueError):
        operator["_canonical_bytes"]({"nonfinite": float("nan")})


@pytest.mark.parametrize(
    ("descriptor", "stream_name"),
    ((1, "stdout"), (2, "stderr")),
)
def test_real_local_child_stream_flood_is_killed_at_cap_plus_one(
    descriptor: int,
    stream_name: str,
) -> None:
    operator = _operator()
    limit = 4096
    code = (
        "import os\n"
        "payload=b'x'*65536\n"
        f"descriptor={descriptor}\n"
        "while True:\n"
        "    os.write(descriptor,payload)\n"
    )

    result = operator["_run_bounded_process"](
        (sys.executable, "-I", "-S", "-B", "-c", code),
        environment=dict(os.environ),
        timeout_seconds=5,
        stdout_limit=limit,
        stderr_limit=limit,
    )

    assert getattr(result, f"{stream_name}_overbound") is True
    assert len(getattr(result, stream_name)) == limit + 1
    assert result.timed_out is False


def test_real_local_child_timeout_retains_bounded_partial_streams() -> None:
    operator = _operator()
    code = (
        "import sys,time\n"
        "sys.stdout.buffer.write(b'partial-out')\n"
        "sys.stdout.buffer.flush()\n"
        "sys.stderr.buffer.write(b'partial-err')\n"
        "sys.stderr.buffer.flush()\n"
        "time.sleep(10)\n"
    )

    result = operator["_run_bounded_process"](
        (sys.executable, "-I", "-S", "-B", "-c", code),
        environment=dict(os.environ),
        timeout_seconds=0.2,
        stdout_limit=4096,
        stderr_limit=4096,
    )

    assert result.timed_out is True
    assert result.stdout == b"partial-out"
    assert result.stderr == b"partial-err"
    assert result.stdout_overbound is False
    assert result.stderr_overbound is False


def test_transport_production_paths_only_use_bounded_popen_capture() -> None:
    source = OPERATOR_PATH.read_text(encoding="utf-8")
    run_ssh = source[source.index("def _run_ssh_text(") : source.index("def _remote_relative(")]
    deploy = source[source.index("def _deploy_once(") : source.index("def _deploy(")]
    capture = source[source.index("def _capture_remote(") : source.index("def _verify_sv05(")]
    for block in (run_ssh, deploy, capture):
        assert "_run_bounded_process(" in block
        assert "subprocess.run(" not in block
    assert "stdout=descriptor" not in capture
    helper = source[source.index("def _run_bounded_process(") : source.index("def _run_git(")]
    assert "subprocess.Popen(" in helper
    assert "limit + 1" in helper


def test_campaign_artifact_revalidation_detects_receipt_and_audit_drift(
    tmp_path: Path,
) -> None:
    operator = _operator()
    repo = tmp_path / "repo"
    run_directory = tmp_path / "state" / "run"
    receipts = run_directory / "receipts"
    sessions = run_directory / "sessions"
    repo.mkdir()
    receipts.mkdir(parents=True)
    sessions.mkdir()
    expected_receipt = b'{"receipt":"exact"}\n'
    expected_audit = b'{"audit":"exact"}\n'
    expected_verification = b'{"verification":"exact"}\n'
    (receipts / "capture-a.json").write_bytes(expected_receipt)
    (sessions / "session-a.json").write_bytes(expected_audit)
    (run_directory / "verification.json").write_bytes(expected_verification)
    arguments = {
        "repo": repo,
        "run_directory": run_directory,
        "expected_receipts": {"capture-a": expected_receipt},
        "expected_session_audits": {"session-a": expected_audit},
        "expected_verification": expected_verification,
    }

    operator["_revalidate_campaign_artifacts"](**arguments)
    (receipts / "capture-a.json").write_bytes(b'{"receipt":"drift"}\n')
    with pytest.raises(operator["OperatorError"], match="receipt bytes changed"):
        operator["_revalidate_campaign_artifacts"](**arguments)
    (receipts / "capture-a.json").write_bytes(expected_receipt)
    (sessions / "session-a.json").write_bytes(b'{"audit":"drift"}\n')
    with pytest.raises(operator["OperatorError"], match="audit bytes changed"):
        operator["_revalidate_campaign_artifacts"](**arguments)
    (sessions / "session-a.json").write_bytes(expected_audit)
    (run_directory / "verification.json").write_bytes(
        b'{"verification":"drift"}\n'
    )
    with pytest.raises(
        operator["OperatorError"], match="verification bytes changed"
    ):
        operator["_revalidate_campaign_artifacts"](**arguments)


def test_campaign_inventory_revalidation_stops_at_first_extra_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    directory = tmp_path / "receipts"
    directory.mkdir()
    seen = 0

    class Stream:
        def __enter__(self) -> "Stream":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def __iter__(self) -> "Stream":
            return self

        def __next__(self) -> SimpleNamespace:
            nonlocal seen
            seen += 1
            if seen == 1:
                return SimpleNamespace(name="capture-a.json")
            return SimpleNamespace(name=f"unexpected-{seen}.json")

    globals_ = operator["_revalidate_campaign_inventory"].__globals__
    monkeypatch.setattr(globals_["os"], "scandir", lambda _path: Stream())

    with pytest.raises(operator["OperatorError"], match="inventory differs"):
        operator["_revalidate_campaign_inventory"](
            directory,
            {"capture-a.json"},
            directory_name="receipts",
        )
    assert seen == 2


def test_campaign_failure_manifest_has_priority_over_existing_verification(
    tmp_path: Path,
) -> None:
    operator = _operator()
    run_directory = tmp_path / "run"
    receipts = run_directory / "receipts"
    sessions = run_directory / "sessions"
    receipts.mkdir(parents=True)
    sessions.mkdir()
    receipt = b'{"receipt":"exact"}\n'
    audit = b'{"audit":"exact"}\n'
    verification = b'{"status":"PASS"}\n'
    (receipts / "capture-a.json").write_bytes(receipt)
    (sessions / "session-a.json").write_bytes(audit)
    (run_directory / "verification.json").write_bytes(verification)

    operator["_persist_campaign_failure"](
        run_directory=run_directory,
        campaign={"git_commit": "a" * 40, "run_id": RUN_ID},
        stage="campaign_post_verification_revalidation",
        error=operator["OperatorError"]("injected cross-capture drift"),
        expected_receipts={"capture-a": receipt},
        expected_session_audits={"session-a": audit},
        expected_verification=verification,
    )

    path = run_directory / "campaign.failure.json"
    raw = path.read_bytes()
    manifest = json.loads(raw.decode("utf-8", errors="strict"))
    assert raw == operator["_canonical_bytes"](manifest)
    assert manifest["operator_verification_written"] is True
    assert manifest["verification_authoritative"] is False
    assert manifest["stage"] == "campaign_post_verification_revalidation"
    verification_record = manifest["artifacts"]["verification"]
    receipt_record = manifest["artifacts"]["final_receipts"]["capture-a"]
    audit_record = manifest["artifacts"]["session_audits"]["session-a"]
    for record in (verification_record, receipt_record, audit_record):
        assert record["expected_copy"]["persisted"] is True
        assert record["observed_copy"]["persisted"] is True
        assert record["matches_expected"] is True


def test_execute_has_pre_and_post_aggregation_and_verification_revalidation() -> None:
    source = OPERATOR_PATH.read_text(encoding="utf-8")
    execute = source[
        source.index("def _execute_locked(") : source.index("def _default_state_root(")
    ]
    for stage in (
        "campaign_pre_sv05_revalidation",
        "campaign_post_sv05_revalidation",
        "campaign_pre_verification_revalidation",
        "campaign_post_verification_revalidation",
        "campaign_final_state_revalidation",
        "campaign_final_artifact_revalidation",
    ):
        assert stage in execute
    assert execute.count("_revalidate_campaign_artifacts(") >= 6
    final_state = execute.index('stage = "campaign_final_state_revalidation"')
    final_artifact = execute.index(
        'stage = "campaign_final_artifact_revalidation"'
    )
    assert final_state < final_artifact
    assert execute.rfind("_revalidate_state_authority(") < execute.rfind(
        "_revalidate_campaign_artifacts("
    )
    final_block = execute[
        final_artifact : execute.index("except BaseException", final_artifact)
    ]
    assert final_block.count("_revalidate_campaign_artifacts(") == 1
    assert "expected_verification=expected_verification_raw" in final_block
    assert "_revalidate_state_authority(" not in final_block
    assert "_persist_campaign_failure(" in execute


def test_campaign_failure_copies_expected_and_drifted_observed_bytes(
    tmp_path: Path,
) -> None:
    operator = _operator()
    run_directory = tmp_path / "run"
    (run_directory / "receipts").mkdir(parents=True)
    (run_directory / "sessions").mkdir()
    expected = b'{"receipt":"expected"}\n'
    observed = b'{"receipt":"observed"}\n'
    (run_directory / "receipts" / "capture-a.json").write_bytes(observed)

    operator["_persist_campaign_failure"](
        run_directory=run_directory,
        campaign={"git_commit": "a" * 40, "run_id": RUN_ID},
        stage="campaign_post_sv05_revalidation",
        error=operator["OperatorError"]("drift"),
        expected_receipts={"capture-a": expected},
        expected_session_audits={},
        expected_verification=None,
    )

    manifest = json.loads(
        (run_directory / "campaign.failure.json").read_text(encoding="utf-8")
    )
    record = manifest["artifacts"]["final_receipts"]["capture-a"]
    assert manifest["diagnostics_complete"] is True
    assert record["matches_expected"] is False
    expected_path = run_directory / "failures" / record["expected_copy"]["file"]
    observed_path = run_directory / "failures" / record["observed_copy"]["file"]
    assert expected_path.read_bytes() == expected
    assert observed_path.read_bytes() == observed


def test_campaign_failure_is_partial_when_observed_artifact_cannot_be_copied(
    tmp_path: Path,
) -> None:
    operator = _operator()
    run_directory = tmp_path / "run"
    (run_directory / "receipts").mkdir(parents=True)
    (run_directory / "sessions").mkdir()

    operator["_persist_campaign_failure"](
        run_directory=run_directory,
        campaign={"git_commit": "a" * 40, "run_id": RUN_ID},
        stage="campaign_pre_sv05_revalidation",
        error=operator["OperatorError"]("missing receipt"),
        expected_receipts={"capture-a": b"expected"},
        expected_session_audits={},
        expected_verification=None,
    )

    manifest = json.loads(
        (run_directory / "campaign.failure.json").read_text(encoding="utf-8")
    )
    record = manifest["artifacts"]["final_receipts"]["capture-a"]
    assert manifest["diagnostics_complete"] is False
    assert manifest["status"] == "PARTIAL_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    assert record["expected_copy"]["persisted"] is True
    assert record["observed_copy"]["persisted"] is False


@pytest.mark.parametrize(
    "failure_mode",
    ("gpu2_execution", "aggregate_persistence"),
)
def test_deployment_campaign_failure_recovers_prior_slot_sessions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure_mode: str,
) -> None:
    operator = _operator()
    repo = tmp_path / "repo"
    run_directory = tmp_path / "state" / "run"
    repo.mkdir()
    run_directory.mkdir(parents=True)
    campaign = {
        "git_commit": "a" * 40,
        "policy_binding_sha256": "b" * 64,
        "run_id": RUN_ID,
    }
    globals_ = operator["_deploy_campaign"].__globals__

    def deploy(*_args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        slot_id = kwargs["slot_id"]
        if failure_mode == "gpu2_execution" and slot_id == "GPU2":
            raise operator["OperatorError"]("synthetic GPU2 deployment failure")
        return [
            {"session_id": f"{slot_id.lower()}-session-{index}"}
            for index in range(1, 4)
        ]

    original_write = globals_["_write_exclusive"]

    def write_exclusive(path: Path, raw: bytes, **kwargs: Any) -> None:
        if (
            failure_mode == "aggregate_persistence"
            and path.name == "deployment_sessions.json"
        ):
            raise OSError("synthetic aggregate persistence failure")
        original_write(path, raw, **kwargs)

    monkeypatch.setitem(globals_, "_deploy", deploy)
    monkeypatch.setitem(globals_, "_write_exclusive", write_exclusive)

    with pytest.raises(operator["OperatorError"], match="deployment campaign"):
        operator["_deploy_campaign"](
            repo=repo,
            run_directory=run_directory,
            external_policy={},
            policies={"GPU1": {}, "GPU2": {}},
            campaign=campaign,
            commit=campaign["git_commit"],
            bundle=b"deployment bundle",
            manifest_sha="c" * 64,
            source_records={},
        )

    expected_slots = ["GPU1"]
    if failure_mode == "aggregate_persistence":
        expected_slots.append("GPU2")
    for slot_id in expected_slots:
        path = run_directory / f"deployment_sessions-{slot_id}.json"
        raw = path.read_bytes()
        value = json.loads(raw)
        assert raw == operator["_canonical_bytes"](value)
        assert value["host_slot"] == slot_id
        assert len(value["records"]) == 3
        assert {record["host_slot"] for record in value["records"]} == {
            slot_id
        }

    failure_raw = (run_directory / "deployment_campaign.failure.json").read_bytes()
    failure = json.loads(failure_raw)
    assert failure_raw == operator["_canonical_bytes"](failure)
    assert failure["successful_slots"] == expected_slots
    assert len(failure["successful_prior_sessions"]) == 3 * len(expected_slots)
    assert all(
        record["host_slot"] in expected_slots
        for record in failure["successful_prior_sessions"]
    )
    for slot_id in expected_slots:
        slot_artifact = failure["artifacts"]["successful_slot_sessions"][slot_id]
        slot_raw = (
            run_directory / f"deployment_sessions-{slot_id}.json"
        ).read_bytes()
        assert slot_artifact["persisted"] is True
        assert slot_artifact["matches_expected"] is True
        assert slot_artifact["sha256"] == operator["hashlib"].sha256(
            slot_raw
        ).hexdigest()
    if failure_mode == "gpu2_execution":
        assert failure["stage"] == "deployment_slot_execution:GPU2"
    else:
        assert failure["stage"] == "deployment_session_aggregate_persistence"
        assert not (run_directory / "deployment_sessions.json").exists()
    assert failure["original_error"]["stage"] == failure["stage"]


def test_campaign_failure_records_unexpected_entries_without_following(
    tmp_path: Path,
) -> None:
    operator = _operator()
    run_directory = tmp_path / "run"
    receipts = run_directory / "receipts"
    sessions = run_directory / "sessions"
    receipts.mkdir(parents=True)
    sessions.mkdir()
    expected_receipt = b'{"receipt":"exact"}\n'
    expected_session = b'{"session":"exact"}\n'
    bounded_unexpected = b"bounded unexpected receipt\n"
    (receipts / "capture-a.json").write_bytes(expected_receipt)
    (sessions / "session-a.json").write_bytes(expected_session)
    (receipts / "extra.json").write_bytes(bounded_unexpected)
    (receipts / "oversized.bin").write_bytes(
        b"x" * (operator["MAX_RECEIPT_BYTES"] + 1)
    )
    (sessions / "unexpected-directory").mkdir()

    operator["_persist_campaign_failure"](
        run_directory=run_directory,
        campaign={"git_commit": "a" * 40, "run_id": RUN_ID},
        stage="campaign_final_artifact_revalidation",
        error=operator["OperatorError"]("unexpected inventory"),
        expected_receipts={"capture-a": expected_receipt},
        expected_session_audits={"session-a": expected_session},
        expected_verification=None,
    )

    raw = (run_directory / "campaign.failure.json").read_bytes()
    manifest = json.loads(raw)
    assert raw == operator["_canonical_bytes"](manifest)
    assert manifest["diagnostics_complete"] is False
    assert manifest["status"] == "PARTIAL_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    unexpected = manifest["artifacts"]["unexpected_entries"]
    receipt_entries = {
        record["name"]: record for record in unexpected["receipts"]["entries"]
    }
    regular = receipt_entries["extra.json"]
    assert regular["entry_type"] == "REGULAR_FILE"
    assert regular["copy"]["persisted"] is True
    copied = run_directory / "failures" / regular["copy"]["file"]
    assert copied.read_bytes() == bounded_unexpected
    oversized = receipt_entries["oversized.bin"]
    assert oversized["entry_type"] == "REGULAR_FILE"
    assert oversized["source_observation"]["bounded"] is False
    assert oversized["copy"]["persisted"] is False
    session_entries = unexpected["sessions"]["entries"]
    assert len(session_entries) == 1
    assert session_entries[0]["name"] == "unexpected-directory"
    assert session_entries[0]["entry_type"] == "DIRECTORY"
    assert session_entries[0]["copy"]["persisted"] is False
    source = OPERATOR_PATH.read_text(encoding="utf-8")
    helper = source[
        source.index("def _capture_unexpected_campaign_entries(") :
        source.index("def _persist_campaign_failure(")
    ]
    assert 'entry_type = "SYMLINK"' in helper
    assert "follow_symlinks=False" in helper


@pytest.mark.parametrize(
    "failure_name",
    ("deployment_campaign.failure.json", "campaign.failure.json"),
)
@pytest.mark.parametrize("inspection_mode", ("present", "inspection_error"))
def test_transfer_only_rejects_each_failure_authority_before_policy_or_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure_name: str,
    inspection_mode: str,
) -> None:
    operator = _operator()
    repo = tmp_path / "repo"
    state_root = tmp_path / "state"
    run_directory = state_root / "runs" / RUN_ID
    repo.mkdir()
    run_directory.mkdir(parents=True)
    failure_path = run_directory / failure_name
    if inspection_mode == "present":
        failure_path.write_bytes(b"failure authority\n")
    else:
        original_lstat = Path.lstat

        def lstat(path: Path) -> os.stat_result:
            if path == failure_path:
                raise PermissionError("synthetic failure-authority check error")
            return original_lstat(path)

        monkeypatch.setattr(Path, "lstat", lstat)

    globals_ = operator["_transfer_only_locked"].__globals__
    downstream_calls: list[str] = []

    def forbidden(*_args: Any, **_kwargs: Any) -> None:
        downstream_calls.append("policy-or-network")
        raise AssertionError("failure authority did not block recovery")

    monkeypatch.setitem(globals_, "_outside_repository", lambda path, _repo: path)
    monkeypatch.setitem(globals_, "_load_state_authority", lambda *_args: {})
    monkeypatch.setitem(globals_, "_load_ssh_policy", forbidden)
    monkeypatch.setitem(globals_, "_capture_remote", forbidden)
    arguments = SimpleNamespace(
        capture_id=CAPTURE_ID,
        run_id=RUN_ID,
        ssh_policy_manifest=tmp_path / "unused-policy.json",
        state_root=state_root,
    )

    message = (
        "failure record prevents transfer recovery"
        if inspection_mode == "present"
        else "failure authority cannot be checked"
    )
    with pytest.raises(operator["OperatorError"], match=message):
        operator["_transfer_only_locked"](arguments, repo)
    assert downstream_calls == []


@pytest.mark.parametrize(
    "failure_name",
    ("deployment_campaign.failure.json", "campaign.failure.json"),
)
def test_transfer_only_rechecks_failure_authority_immediately_before_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure_name: str,
) -> None:
    operator = _operator()
    repo = tmp_path / "repo"
    state_root = tmp_path / "state"
    run_directory = state_root / "runs" / RUN_ID
    repo.mkdir()
    run_directory.mkdir(parents=True)
    commit = "a" * 40
    binding_sha = "b" * 64
    campaign = {
        "git_commit": commit,
        "run_id": RUN_ID,
        "schema_version": operator["SCHEMA_VERSION"],
    }
    manifest = {
        "git_commit": commit,
        "run_id": RUN_ID,
        "schema_version": operator["MANIFEST_SCHEMA_VERSION"],
    }
    capture = {
        "capture_id": CAPTURE_ID,
        "host_slot": "GPU1",
        "role_id": ROLE_ID,
    }
    authority = {"controlled": True}
    globals_ = operator["_transfer_only_locked"].__globals__
    network_calls: list[str] = []

    def load_policy(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        (run_directory / failure_name).write_bytes(b"late failure authority\n")
        return {"clients": {"git": {"path": tmp_path / "git"}}}

    def read_object(path: Path, *_args: Any, **_kwargs: Any) -> tuple[bytes, Any]:
        if path.name == "campaign.json":
            return operator["_canonical_bytes"](campaign), campaign
        if path.name == "policy_binding.json":
            return b"policy binding\n", {}
        return operator["_canonical_bytes"](manifest), manifest

    def forbidden_network(*_args: Any, **_kwargs: Any) -> None:
        network_calls.append("capture")
        raise AssertionError("late failure authority did not block network")

    monkeypatch.setitem(globals_, "_outside_repository", lambda path, _repo: path)
    monkeypatch.setitem(
        globals_, "_load_state_authority", lambda *_args: authority
    )
    monkeypatch.setitem(globals_, "_load_ssh_policy", load_policy)
    monkeypatch.setitem(
        globals_,
        "_validate_ssh_policy",
        lambda _repo, _policy, slot_id: {"slot_id": slot_id},
    )
    monkeypatch.setitem(
        globals_, "_require_distinct_slot_targets", lambda *_args: None
    )
    monkeypatch.setitem(globals_, "_policy_binding", lambda *_args: {})
    monkeypatch.setitem(globals_, "_read_canonical_object", read_object)
    monkeypatch.setitem(
        globals_,
        "_validate_recovery_policy_binding",
        lambda *_args: binding_sha,
    )
    monkeypatch.setitem(
        globals_, "_revalidate_all_policy_snapshots", lambda *_args: None
    )
    monkeypatch.setitem(
        globals_,
        "_repository_snapshot",
        lambda *_args, **_kwargs: (commit, {}),
    )
    monkeypatch.setitem(
        globals_,
        "_validate_campaign_and_ledger",
        lambda *_args, **_kwargs: [capture],
    )
    monkeypatch.setitem(
        globals_, "_revalidate_state_authority", lambda *_args: authority
    )
    monkeypatch.setitem(globals_, "_bundle_bytes", lambda *_args: b"bundle\n")
    monkeypatch.setitem(
        globals_, "_deployment_manifest", lambda *_args: manifest
    )
    monkeypatch.setitem(
        globals_,
        "_regular_nofollow_snapshot",
        lambda *_args, **_kwargs: {"raw": b"bundle\n"},
    )
    monkeypatch.setitem(globals_, "_capture_remote", forbidden_network)
    arguments = SimpleNamespace(
        capture_id=CAPTURE_ID,
        run_id=RUN_ID,
        ssh_policy_manifest=tmp_path / "unused-policy.json",
        state_root=state_root,
    )

    with pytest.raises(
        operator["OperatorError"], match="failure record prevents transfer recovery"
    ):
        operator["_transfer_only_locked"](arguments, repo)
    assert network_calls == []


@pytest.mark.parametrize(
    ("mutation", "expected_message"),
    (
        (
            "deployment_campaign.failure.json",
            "failure record prevents transfer recovery",
        ),
        ("campaign.failure.json", "failure record prevents transfer recovery"),
        ("receipt", "transfer-only final receipt exact readback differs"),
        ("session", "transfer-only session audit exact readback differs"),
        ("replacement", "failure authority cannot be checked"),
    ),
)
def test_transfer_only_rechecks_failure_authority_after_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
    expected_message: str,
) -> None:
    operator = _operator()
    repo = tmp_path / "repo"
    state_root = tmp_path / "state"
    run_directory = state_root / "runs" / RUN_ID
    repo.mkdir()
    run_directory.mkdir(parents=True)
    (run_directory / "receipts").mkdir()
    (run_directory / "sessions").mkdir()
    commit = "a" * 40
    binding_sha = "b" * 64
    campaign = {
        "git_commit": commit,
        "run_id": RUN_ID,
        "schema_version": operator["SCHEMA_VERSION"],
    }
    manifest = {
        "git_commit": commit,
        "run_id": RUN_ID,
        "schema_version": operator["MANIFEST_SCHEMA_VERSION"],
    }
    capture = {
        "capture_id": CAPTURE_ID,
        "host_slot": "GPU1",
        "role_id": ROLE_ID,
    }
    authority = {
        "fault_path_binding_sha256": "c" * 64,
        "high_water": 6,
        "inventory_sha256": "d" * 64,
        "namespace_id": "test-namespace",
    }
    records = {operator["LOCK_RELATIVE_PATH"]: {"raw": b"lock\n"}}
    globals_ = operator["_transfer_only_locked"].__globals__
    capture_completed = False
    artifact_tampered = False
    network_calls = 0
    displaced_run_directory = tmp_path / "displaced-runtime-run"

    def read_object(path: Path, *_args: Any, **_kwargs: Any) -> tuple[bytes, Any]:
        if path.name == "campaign.json":
            return operator["_canonical_bytes"](campaign), campaign
        if path.name == "policy_binding.json":
            return b"policy binding\n", {}
        return operator["_canonical_bytes"](manifest), manifest

    def capture_remote(*_args: Any, **_kwargs: Any) -> tuple[bytes, dict[str, Any]]:
        nonlocal capture_completed, network_calls
        network_calls += 1
        if mutation == "replacement":
            raise AssertionError("replacement authority did not block network")
        raw = b"receipt\n"
        session = {"session_id": "test-session"}
        (run_directory / "receipts").mkdir(exist_ok=True)
        (run_directory / "sessions").mkdir(exist_ok=True)
        (run_directory / "receipts" / f"{CAPTURE_ID}.json").write_bytes(raw)
        (run_directory / "sessions" / "test-session.json").write_bytes(
            operator["_canonical_bytes"](session)
        )
        if mutation.endswith(".failure.json"):
            (run_directory / mutation).write_bytes(b"late failure authority\n")
        capture_completed = True
        return raw, session

    def load_policy(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        if mutation == "replacement":
            (run_directory / "campaign.failure.json").write_bytes(b"failure\n")
            run_directory.rename(displaced_run_directory)
            run_directory.mkdir()
        return {"clients": {"git": {"path": tmp_path / "git"}}}

    def revalidate_state(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        nonlocal artifact_tampered
        if capture_completed and not artifact_tampered:
            if mutation == "receipt":
                target = run_directory / "receipts" / f"{CAPTURE_ID}.json"
                target.write_bytes(b"tampered receipt\n")
                artifact_tampered = True
            elif mutation == "session":
                target = run_directory / "sessions" / "test-session.json"
                target.write_bytes(b"tampered session\n")
                artifact_tampered = True
        return authority

    def snapshot(path: Path, **_kwargs: Any) -> dict[str, bytes]:
        if path.name == "source.tar":
            return {"raw": b"bundle\n"}
        return {"raw": path.read_bytes()}

    monkeypatch.setitem(globals_, "_outside_repository", lambda path, _repo: path)
    monkeypatch.setitem(
        globals_, "_load_state_authority", lambda *_args: authority
    )
    monkeypatch.setitem(
        globals_,
        "_load_ssh_policy",
        load_policy,
    )
    monkeypatch.setitem(
        globals_,
        "_validate_ssh_policy",
        lambda _repo, _policy, slot_id: {"slot_id": slot_id},
    )
    monkeypatch.setitem(
        globals_, "_require_distinct_slot_targets", lambda *_args: None
    )
    monkeypatch.setitem(globals_, "_policy_binding", lambda *_args: {})
    monkeypatch.setitem(globals_, "_read_canonical_object", read_object)
    monkeypatch.setitem(
        globals_,
        "_validate_recovery_policy_binding",
        lambda *_args: binding_sha,
    )
    monkeypatch.setitem(
        globals_, "_revalidate_all_policy_snapshots", lambda *_args: None
    )
    monkeypatch.setitem(
        globals_,
        "_repository_snapshot",
        lambda *_args, **_kwargs: (commit, records),
    )
    monkeypatch.setitem(
        globals_,
        "_validate_campaign_and_ledger",
        lambda *_args, **_kwargs: [capture],
    )
    monkeypatch.setitem(
        globals_, "_revalidate_state_authority", revalidate_state
    )
    monkeypatch.setitem(globals_, "_bundle_bytes", lambda *_args: b"bundle\n")
    monkeypatch.setitem(
        globals_, "_deployment_manifest", lambda *_args: manifest
    )
    monkeypatch.setitem(
        globals_,
        "_regular_nofollow_snapshot",
        snapshot,
    )
    monkeypatch.setitem(globals_, "_capture_remote", capture_remote)
    arguments = SimpleNamespace(
        capture_id=CAPTURE_ID,
        run_id=RUN_ID,
        ssh_policy_manifest=tmp_path / "unused-policy.json",
        state_root=state_root,
    )

    with pytest.raises(
        operator["OperatorError"], match=expected_message
    ):
        operator["_transfer_only_locked"](arguments, repo)
    if mutation == "replacement":
        assert network_calls == 0
        assert (displaced_run_directory / "campaign.failure.json").exists()
