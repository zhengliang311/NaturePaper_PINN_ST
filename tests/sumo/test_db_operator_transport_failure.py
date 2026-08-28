from __future__ import annotations

import hashlib
import json
import runpy
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest


ROOT = Path(__file__).resolve().parents[2]
OPERATOR_PATH = ROOT / "scripts" / "sumo" / "operator_server_db_sv01_v05.py"


def _operator() -> dict[str, Any]:
    return runpy.run_path(str(OPERATOR_PATH))


def _exercise_remote_role(
    operator: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    stdout: bytes,
    return_code: bytes,
    output_presence: bytes,
    stderr: bytes,
    output: bytes,
    failed_transfer: str | None = None,
    fail_execute: bool = False,
) -> tuple[dict[str, Any], Path, Path, list[str]]:
    globals_dict = operator["_remote_role"].__globals__
    ssh_calls = 0
    transfers: list[str] = []

    def fake_ssh(*_args: object, **_kwargs: object) -> tuple[bytes, dict[str, str]]:
        nonlocal ssh_calls
        ssh_calls += 1
        return b"", {"stage": "bootstrap"}

    def fake_capture(
        *_args: object, **_kwargs: object
    ) -> tuple[
        bytes,
        bytes,
        int,
        dict[str, str] | None,
        list[tuple[str, Exception]],
    ]:
        if fail_execute:
            return (
                stdout,
                b"synthetic SSH transport diagnostic\n",
                255,
                None,
                [
                    (
                        "execute_ssh_return_code",
                        operator["OperatorError"](
                            "synthetic execute transport failure"
                        ),
                    )
                ],
            )
        return stdout, b"strict ssh transcript\n", 0, {"stage": "execute"}, []

    def fake_scp(*_args: object, **kwargs: object) -> dict[str, str]:
        if kwargs.get("sources") is not None:
            transfers.append("upload")
            if failed_transfer == "upload":
                raise operator["OperatorError"]("synthetic upload failure")
            return {"stage": "upload"}
        remote_source = str(kwargs["remote_source"])
        destination = Path(kwargs["local_destination"])
        if remote_source.endswith("db_sv01_collector.rc"):
            artifact, raw = "collector_return_code", return_code
        elif remote_source.endswith("db_sv01_output_presence.txt"):
            artifact, raw = "output_presence", output_presence
        elif remote_source.endswith("db_sv01_collector.stderr"):
            artifact, raw = "collector_stderr", stderr
        elif remote_source.endswith("db_sv01_receipt.json"):
            artifact, raw = "evidence", output
        else:  # pragma: no cover - any new transfer must be classified explicitly
            raise AssertionError(remote_source)
        transfers.append(artifact)
        if failed_transfer == artifact:
            raise operator["OperatorError"](
                f"synthetic {artifact} transfer failure"
            )
        destination.write_bytes(raw)
        return {"stage": artifact}

    monkeypatch.setitem(globals_dict, "_run_ssh_guarded", fake_ssh)
    monkeypatch.setitem(globals_dict, "_run_ssh_capture_guarded", fake_capture)
    monkeypatch.setitem(globals_dict, "_scp", fake_scp)
    monkeypatch.setitem(
        globals_dict, "_revalidate_controls", lambda *_args, **_kwargs: None
    )
    monkeypatch.setitem(
        globals_dict, "_revalidate_exact_state", lambda *_args, **_kwargs: None
    )
    attempts = tmp_path / "attempts"
    failures = attempts / "failures"
    failures.mkdir(parents=True)
    local_receipt = attempts / "accepted.json"
    role_id = operator["REFERENCE_ROLE_ID"]
    runtime_receipt = {
        "artifact_evidence": [
            {"component_id": component, "realpath": f"/controlled/{component.lower()}"}
            for component in ("PYTHON", "SUMO", "NETCONVERT")
        ],
        "environment": {
            "path_raw": "/controlled/bin",
            "pythonpath_raw": "/controlled/tools",
            "sumo_home_raw": "/controlled/sumo",
        },
    }
    arguments = {
        "repo": ROOT,
        "state_root": tmp_path / "state",
        "state_authority": {},
        "policy": {
            "slots": {
                "GPU1": {"alias": "gpu1"},
                "GPU2": {"alias": "gpu2"},
            }
        },
        "effective_policy": {},
        "run_id": "transport-test",
        "commit": "a" * 40,
        "role_id": role_id,
        "fixture_tar": tmp_path / "fixture.tar",
        "collector_path": tmp_path / "collector.py",
        "collector_source_sha256": "b" * 64,
        "runtime_receipt": runtime_receipt,
        "runtime_receipt_sha256": "c" * 64,
        "local_receipt": local_receipt,
        "failure_dir": failures,
        "git_executable": tmp_path / "git",
        "source_records": {},
    }
    try:
        operator["_remote_role"](SimpleNamespace(), **arguments)
    except Exception as error:
        setattr(error, "_db_test_context", (operator, failures, local_receipt, transfers))
        raise
    return operator, failures, local_receipt, transfers


def _summary(operator: dict[str, Any], output: bytes, status: str) -> bytes:
    return operator["_canonical_json"](
        {
            "byte_count": len(output),
            "output_name": "db_sv01_receipt.json",
            "sha256": hashlib.sha256(output).hexdigest(),
            "status": status,
        }
    )


def _manifest(operator: dict[str, Any], failures: Path, role_id: str) -> dict[str, Any]:
    raw = (failures / f"{role_id}.failure.json").read_bytes()
    value = json.loads(raw)
    assert operator["_canonical_json"](value) == raw
    return value


def _capture_arguments(tmp_path: Path) -> dict[str, Any]:
    return {
        "repo": ROOT,
        "state_root": tmp_path / "state",
        "state_authority": {},
        "policy": {"slots": {"GPU1": {"alias": "gpu1"}}},
        "effective_policy": {"controlled": "policy"},
        "slot_id": "GPU1",
        "remote_command": "controlled collector command",
        "git_executable": tmp_path / "git",
        "commit": "a" * 40,
        "source_records": {},
    }


def _capture_runtime(session_calls: list[object]) -> SimpleNamespace:
    def session_record(*args: object, **kwargs: object) -> dict[str, str]:
        session_calls.append((args, kwargs))
        return {"stage": "execute"}

    return SimpleNamespace(
        _client_environment=lambda: {"STRICT_TEST": "1"},
        _new_session_id=lambda: "capture-session",
        _session_record=session_record,
        _ssh_base=lambda *_args, **_kwargs: ["ssh", "-strict"],
    )


def test_malformed_stdout_still_retrieves_and_persists_every_available_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = b"complete DB output bytes"
    malformed = b"not-json\n"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=malformed,
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=b"",
            output=output,
        )
    _loaded, failures, local_receipt, transfers = caught.value._db_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = _manifest(operator, failures, role_id)
    assert transfers == [
        "upload",
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert manifest["summary"] is None
    assert manifest["summary_error"] == "collector_summary_not_json"
    assert (failures / f"{role_id}.collector.stdout").read_bytes() == malformed
    assert (failures / f"{role_id}.collector.rc").read_bytes() == b"0\n"
    assert (failures / f"{role_id}.collector.output_presence").read_bytes() == b"1\n"
    assert (failures / f"{role_id}.collector.stderr").read_bytes() == b""
    assert (failures / f"{role_id}.db_sv01_failure.json").read_bytes() == output
    assert not local_receipt.exists()


def test_return_code_scp_failure_does_not_stop_remaining_forensic_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = b"complete DB output bytes"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=_summary(operator, output, "RECEIPT_WRITTEN"),
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=b"",
            output=output,
            failed_transfer="collector_return_code",
        )
    _loaded, failures, local_receipt, transfers = caught.value._db_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = _manifest(operator, failures, role_id)
    assert transfers == [
        "upload",
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert any(
        row["stage"] == "collector_return_code"
        for row in manifest["transfer_errors"]
    )
    assert manifest["artifacts"]["collector_return_code"]["available"] is False
    assert manifest["artifacts"]["output_presence"]["available"] is True
    assert manifest["artifacts"]["collector_stderr"]["available"] is True
    assert manifest["artifacts"]["evidence"]["available"] is True
    assert (failures / f"{role_id}.db_sv01_failure.json").read_bytes() == output
    assert not local_receipt.exists()


def test_nonempty_stderr_on_nominal_success_is_rejected_and_persisted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = b"complete DB output bytes"
    diagnostic = b"unexpected diagnostic\n"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=_summary(operator, output, "RECEIPT_WRITTEN"),
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=diagnostic,
            output=output,
        )
    _loaded, failures, local_receipt, _transfers = caught.value._db_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = _manifest(operator, failures, role_id)
    assert manifest["reason"] == "successful_collector_stderr_nonempty"
    assert (failures / f"{role_id}.collector.stderr").read_bytes() == diagnostic
    assert (failures / f"{role_id}.db_sv01_failure.json").read_bytes() == output
    assert not local_receipt.exists()


def test_exact_success_validates_all_controls_before_writing_formal_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = b"verified DB success output"
    operator = _operator()
    _loaded, failures, local_receipt, transfers = _exercise_remote_role(
        operator,
        tmp_path,
        monkeypatch,
        stdout=_summary(operator, output, "RECEIPT_WRITTEN"),
        return_code=b"0\n",
        output_presence=b"1\n",
        stderr=b"",
        output=output,
    )
    assert transfers[-4:] == [
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert local_receipt.read_bytes() == output
    assert not any(failures.iterdir())


def test_canonical_collector_failure_is_persisted_before_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = b"canonical DB collector failure evidence"
    operator = _operator()
    with pytest.raises(operator["OperatorError"], match="wrote failure evidence") as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=_summary(operator, output, "FAIL_EVIDENCE_WRITTEN"),
            return_code=b"2\n",
            output_presence=b"1\n",
            stderr=b"controlled collector diagnostic\n",
            output=output,
        )
    _loaded, failures, local_receipt, _transfers = caught.value._db_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = _manifest(operator, failures, role_id)
    assert manifest["status"] == "FAIL_EVIDENCE_PERSISTED"
    assert manifest["reason"] == "collector_reported_failure"
    assert manifest["collector_return_code"] == 2
    assert (failures / f"{role_id}.db_sv01_failure.json").read_bytes() == output
    assert not local_receipt.exists()


def test_execute_transport_failure_still_retrieves_and_persists_all_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = b"DB output recovered after uncertain execute transport"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=b"must not be returned",
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=b"",
            output=output,
            fail_execute=True,
        )
    _loaded, failures, local_receipt, transfers = caught.value._db_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = _manifest(operator, failures, role_id)
    assert transfers == [
        "upload",
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert "synthetic execute transport failure" in manifest["operation_errors"][
        "execute_ssh_return_code"
    ]
    assert manifest["summary"] is None
    assert manifest["summary_error"] == "collector_summary_not_json"
    assert manifest["artifacts"]["collector_stdout"]["available"] is True
    assert (failures / f"{role_id}.collector.stdout").read_bytes() == (
        b"must not be returned"
    )
    assert manifest["execute_ssh_return_code"] == 255
    assert (failures / f"{role_id}.execute_ssh.rc").read_bytes() == b"255\n"
    assert (failures / f"{role_id}.execute_ssh.stderr").read_bytes() == (
        b"synthetic SSH transport diagnostic\n"
    )
    for artifact in (
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ):
        assert manifest["artifacts"][artifact]["available"] is True
    assert (failures / f"{role_id}.collector.rc").read_bytes() == b"0\n"
    assert (failures / f"{role_id}.collector.output_presence").read_bytes() == b"1\n"
    assert (failures / f"{role_id}.collector.stderr").read_bytes() == b""
    assert (failures / f"{role_id}.db_sv01_failure.json").read_bytes() == output
    assert not local_receipt.exists()


def test_upload_failure_still_attempts_and_persists_all_forensic_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = b"DB output recovered after uncertain upload transport"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=b"must not be returned",
            return_code=b"2\n",
            output_presence=b"1\n",
            stderr=b"remote diagnostic retained\n",
            output=output,
            failed_transfer="upload",
        )
    _loaded, failures, local_receipt, transfers = caught.value._db_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = _manifest(operator, failures, role_id)
    assert transfers == [
        "upload",
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert "synthetic upload failure" in manifest["operation_errors"]["upload"]
    assert "execute" not in manifest["operation_errors"]
    assert manifest["summary"] is None
    assert manifest["summary_error"] == "collector_stdout_unavailable"
    for artifact in (
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ):
        assert manifest["artifacts"][artifact]["available"] is True
    assert (failures / f"{role_id}.collector.rc").read_bytes() == b"2\n"
    assert (failures / f"{role_id}.collector.output_presence").read_bytes() == b"1\n"
    assert (failures / f"{role_id}.collector.stderr").read_bytes() == (
        b"remote diagnostic retained\n"
    )
    assert (failures / f"{role_id}.db_sv01_failure.json").read_bytes() == output
    assert not local_receipt.exists()


def test_execute_capture_preserves_nonzero_ssh_streams_and_revalidates_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator()
    globals_dict = operator["_run_ssh_capture_guarded"].__globals__
    revalidations: list[dict[str, Any]] = []
    session_calls: list[object] = []
    expected_stdout = b"collector summary survived rc255\n"
    expected_stderr = b"ssh transport failed after remote execution\n"

    def revalidate(**kwargs: Any) -> None:
        revalidations.append(kwargs)

    def run(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(
            args=["ssh"],
            returncode=255,
            stdout=expected_stdout,
            stderr=expected_stderr,
        )

    monkeypatch.setitem(globals_dict, "_revalidate_controls", revalidate)
    runtime_operator = _capture_runtime(session_calls)
    runtime_operator._run_bounded_process = run
    stdout, stderr, return_code, session, errors = operator[
        "_run_ssh_capture_guarded"
    ](
        runtime_operator,
        **_capture_arguments(tmp_path),
    )
    assert stdout == expected_stdout
    assert stderr == expected_stderr
    assert return_code == 255
    assert session is None
    assert session_calls == []
    assert len(revalidations) == 2
    assert [stage for stage, _error in errors] == ["execute_ssh_return_code"]


def test_execute_capture_preserves_timeout_streams_without_rc_or_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator()
    globals_dict = operator["_run_ssh_capture_guarded"].__globals__
    revalidations: list[dict[str, Any]] = []
    session_calls: list[object] = []
    expected_stdout = b"partial collector stdout before timeout\n"
    expected_stderr = b"partial ssh stderr before timeout\n"

    def revalidate(**kwargs: Any) -> None:
        revalidations.append(kwargs)

    def run(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        raise subprocess.TimeoutExpired(
            cmd=["ssh"],
            timeout=120,
            output=expected_stdout,
            stderr=expected_stderr,
        )

    monkeypatch.setitem(globals_dict, "_revalidate_controls", revalidate)
    runtime_operator = _capture_runtime(session_calls)
    runtime_operator._run_bounded_process = run
    stdout, stderr, return_code, session, errors = operator[
        "_run_ssh_capture_guarded"
    ](
        runtime_operator,
        **_capture_arguments(tmp_path),
    )
    assert stdout == expected_stdout
    assert stderr == expected_stderr
    assert return_code is None
    assert session is None
    assert session_calls == []
    assert len(revalidations) == 2
    assert [stage for stage, _error in errors] == ["execute_ssh_timeout"]


def test_nan_summary_with_absent_presence_still_downloads_output_and_manifests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = b"forensic DB output despite invalid summary and presence"
    nan_summary = (
        b'{"byte_count":NaN,"output_name":"db_sv01_receipt.json",'
        b'"sha256":"'
        + hashlib.sha256(output).hexdigest().encode("ascii")
        + b'","status":"RECEIPT_WRITTEN"}\n'
    )
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=nan_summary,
            return_code=b"0\n",
            output_presence=b"0\n",
            stderr=b"",
            output=output,
        )
    _loaded, failures, local_receipt, transfers = caught.value._db_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = _manifest(operator, failures, role_id)
    assert transfers == [
        "upload",
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert manifest["summary"] is None
    assert manifest["summary_error"] == "collector_summary_noncanonical_or_invalid"
    assert (failures / f"{role_id}.collector.stdout").read_bytes() == nan_summary
    assert (failures / f"{role_id}.collector.output_presence").read_bytes() == b"0\n"
    assert (failures / f"{role_id}.db_sv01_failure.json").read_bytes() == output
    assert manifest["artifacts"]["evidence"]["available"] is True
    assert manifest["artifacts"]["evidence"]["persisted"] is True
    assert not local_receipt.exists()


def test_failure_evidence_write_error_yields_partial_diagnostics_not_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = b"canonical DB collector failure that cannot be durably copied"
    operator = _operator()
    globals_dict = operator["_remote_role"].__globals__
    original_write = globals_dict["_write_durable"]

    def fail_evidence_write(path: Path, raw: bytes) -> None:
        if path.name.endswith(".db_sv01_failure.json"):
            raise operator["OperatorError"]("synthetic evidence persistence failure")
        original_write(path, raw)

    monkeypatch.setitem(globals_dict, "_write_durable", fail_evidence_write)
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=_summary(operator, output, "FAIL_EVIDENCE_WRITTEN"),
            return_code=b"2\n",
            output_presence=b"1\n",
            stderr=b"controlled collector diagnostic\n",
            output=output,
        )
    assert "wrote failure evidence" not in str(caught.value)
    _loaded, failures, local_receipt, _transfers = caught.value._db_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = _manifest(operator, failures, role_id)
    assert manifest["status"] == "PARTIAL_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["reason"] == "failure_artifact_persistence_incomplete"
    assert manifest["artifacts"]["evidence"] == {
        "available": True,
        "byte_count": len(output),
        "file": None,
        "persisted": False,
        "sha256": hashlib.sha256(output).hexdigest(),
    }
    assert any(
        row["stage"] == "evidence"
        and "synthetic evidence persistence failure" in row["error"]
        for row in manifest["persistence_errors"]
    )
    assert not (failures / f"{role_id}.db_sv01_failure.json").exists()
    assert not local_receipt.exists()
