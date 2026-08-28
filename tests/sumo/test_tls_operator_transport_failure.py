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
OPERATOR_PATH = ROOT / "scripts" / "sumo" / "operator_server_tls_sv01_v05.py"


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
    evidence: bytes,
    failed_transfer: str | None = None,
    failed_ssh_stage: str | None = None,
    failed_revalidation_calls: set[int] | None = None,
    failed_persistence_suffix: str | None = None,
    max_stdout_bytes: int | None = None,
) -> tuple[dict[str, Any], Path, Path, list[str]]:
    globals_dict = operator["_remote_role"].__globals__
    ssh_calls = 0
    transfers: list[str] = []

    def fake_ssh(*_args: object, **_kwargs: object) -> tuple[bytes, dict[str, str]]:
        nonlocal ssh_calls
        ssh_calls += 1
        if ssh_calls == 1:
            if failed_ssh_stage == "bootstrap":
                raise operator["OperatorError"]("synthetic bootstrap SSH failure")
            return b"", {"stage": "bootstrap"}
        raise AssertionError("execute must use the forensic SSH capture helper")

    def fake_capture(
        *_args: object, **_kwargs: object
    ) -> tuple[
        bytes,
        bytes,
        int,
        dict[str, str] | None,
        list[tuple[str, Exception]],
    ]:
        if failed_ssh_stage == "execute":
            return (
                stdout,
                b"synthetic SSH transport diagnostic\n",
                255,
                None,
                [
                    (
                        "execute_ssh_return_code",
                        operator["OperatorError"]("synthetic execute SSH failure"),
                    )
                ],
            )
        return stdout, b"strict SSH transcript\n", 0, {"stage": "execute"}, []

    def fake_scp(*_args: object, **kwargs: object) -> dict[str, str]:
        if kwargs.get("sources") is not None:
            transfers.append("upload")
            if failed_transfer == "upload":
                raise operator["OperatorError"]("synthetic upload failure")
            return {"stage": "upload"}
        remote_source = str(kwargs["remote_source"])
        destination = Path(kwargs["local_destination"])
        if remote_source.endswith("tls_sv01_collector.rc"):
            artifact, raw = "collector_return_code", return_code
        elif remote_source.endswith("tls_sv01_output_presence.txt"):
            artifact, raw = "output_presence", output_presence
        elif remote_source.endswith("tls_sv01_collector.stderr"):
            artifact, raw = "collector_stderr", stderr
        elif remote_source.endswith("tls_sv01_evidence.tar"):
            artifact, raw = "evidence", evidence
        else:  # pragma: no cover - a new unclassified transfer must fail loudly
            raise AssertionError(remote_source)
        transfers.append(artifact)
        if failed_transfer == artifact:
            raise operator["OperatorError"](f"synthetic {artifact} transfer failure")
        destination.write_bytes(raw)
        return {"stage": artifact}

    monkeypatch.setitem(globals_dict, "_run_ssh_guarded", fake_ssh)
    monkeypatch.setitem(globals_dict, "_run_ssh_capture_guarded", fake_capture)
    monkeypatch.setitem(globals_dict, "_scp", fake_scp)
    if max_stdout_bytes is not None:
        monkeypatch.setitem(globals_dict, "MAX_STDOUT_BYTES", max_stdout_bytes)
    revalidation_calls = 0

    def fake_revalidate(*_args: object, **_kwargs: object) -> None:
        nonlocal revalidation_calls
        revalidation_calls += 1
        if revalidation_calls in (failed_revalidation_calls or set()):
            raise operator["OperatorError"]("synthetic revalidation failure")

    monkeypatch.setitem(globals_dict, "_revalidate_controls", fake_revalidate)
    if failed_persistence_suffix is not None:
        durable_write = globals_dict["_write_durable"]

        def fake_durable_write(path: Path, raw: bytes) -> None:
            if path.name.endswith(failed_persistence_suffix):
                raise operator["OperatorError"]("synthetic durable-write failure")
            durable_write(path, raw)

        monkeypatch.setitem(globals_dict, "_write_durable", fake_durable_write)
    attempts = tmp_path / "attempts"
    failures = attempts / "failures"
    failures.mkdir(parents=True)
    local_evidence = attempts / "accepted.tar"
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
        "input_path": tmp_path / "input.tar",
        "input_raw": b"input",
        "collector_path": tmp_path / "collector.py",
        "collector_raw": b"collector",
        "runtime_receipt": runtime_receipt,
        "runtime_receipt_raw": b"runtime",
        "local_evidence": local_evidence,
        "failure_dir": failures,
        "git_executable": tmp_path / "git",
        "source_records": {},
    }
    try:
        operator["_remote_role"](SimpleNamespace(), **arguments)
    except Exception as error:
        setattr(error, "_tls_test_context", (operator, failures, local_evidence, transfers))
        raise
    return operator, failures, local_evidence, transfers


def _pass_summary(operator: dict[str, Any], evidence: bytes) -> bytes:
    return operator["_canonical_json"](
        {
            "byte_count": len(evidence),
            "output_name": "tls_sv01_evidence.tar",
            "sha256": hashlib.sha256(evidence).hexdigest(),
            "status": "PASS_EVIDENCE_WRITTEN",
        }
    )


def test_wrapper_writes_atomic_controls_and_exits_zero() -> None:
    source = OPERATOR_PATH.read_text(encoding="utf-8")
    remote = source[
        source.index("def _remote_role(") : source.index("def _write_durable(")
    ]
    assert 'f"set -eu; cd' in remote
    assert 'RCTMP=\\"$RCFILE.tmp.$$\\"' in remote
    assert 'PRESENCETMP=\\"$PRESENCEFILE.tmp.$$\\"' in remote
    assert remote.count("/bin/mv -f --") == 2
    assert 'PRESENCEFILE={shlex.quote(presence_name)}' in remote
    assert 'exit 0"' in remote


def test_execute_capture_preserves_nonzero_ssh_streams_without_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator()
    globals_dict = operator["_run_ssh_capture_guarded"].__globals__
    revalidations = 0

    def fake_revalidate(*_args: object, **_kwargs: object) -> None:
        nonlocal revalidations
        revalidations += 1

    def fake_run(*_args: object, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            returncode=255,
            stdout=b"collector stdout before wrapper failure\n",
            stderr=b"raw SSH failure transcript\n",
        )

    class RuntimeOperator:
        _run_bounded_process = staticmethod(fake_run)

        @staticmethod
        def _new_session_id() -> str:
            return "session-id"

        @staticmethod
        def _ssh_base(*_args: object, **_kwargs: object) -> list[str]:
            return ["ssh", "-F", "controlled-config"]

        @staticmethod
        def _client_environment() -> dict[str, str]:
            return {"PATH": "controlled"}

        @staticmethod
        def _session_record(*_args: object, **_kwargs: object) -> dict[str, str]:
            raise AssertionError("a nonzero SSH operation cannot create a session record")

    monkeypatch.setitem(globals_dict, "_revalidate_controls", fake_revalidate)
    stdout, stderr, return_code, session, errors = operator[
        "_run_ssh_capture_guarded"
    ](
        RuntimeOperator(),
        repo=ROOT,
        state_root=tmp_path / "state",
        state_authority={},
        policy={"slots": {"GPU1": {"alias": "gpu1"}}},
        effective_policy={},
        slot_id="GPU1",
        remote_command="controlled-command",
        git_executable=tmp_path / "git",
        commit="a" * 40,
        source_records={},
    )
    assert revalidations == 2
    assert stdout == b"collector stdout before wrapper failure\n"
    assert stderr == b"raw SSH failure transcript\n"
    assert return_code == 255
    assert session is None
    assert [stage for stage, _error in errors] == ["execute_ssh_return_code"]


def test_execute_capture_preserves_streams_but_withholds_session_after_state_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator()
    globals_dict = operator["_run_ssh_capture_guarded"].__globals__
    revalidations = 0

    def fake_revalidate(*_args: object, **_kwargs: object) -> None:
        nonlocal revalidations
        revalidations += 1
        if revalidations == 2:
            raise operator["OperatorError"]("synthetic post-execution state change")

    def fake_run(*_args: object, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(returncode=0, stdout=b"summary\n", stderr=b"ssh log\n")

    class RuntimeOperator:
        _run_bounded_process = staticmethod(fake_run)

        @staticmethod
        def _new_session_id() -> str:
            return "session-id"

        @staticmethod
        def _ssh_base(*_args: object, **_kwargs: object) -> list[str]:
            return ["ssh"]

        @staticmethod
        def _client_environment() -> dict[str, str]:
            return {"PATH": "controlled"}

        @staticmethod
        def _session_record(*_args: object, **_kwargs: object) -> dict[str, str]:
            raise AssertionError("changed controls cannot produce an accepted session")

    monkeypatch.setitem(globals_dict, "_revalidate_controls", fake_revalidate)
    stdout, stderr, return_code, session, errors = operator[
        "_run_ssh_capture_guarded"
    ](
        RuntimeOperator(),
        repo=ROOT,
        state_root=tmp_path / "state",
        state_authority={},
        policy={"slots": {"GPU1": {"alias": "gpu1"}}},
        effective_policy={},
        slot_id="GPU1",
        remote_command="controlled-command",
        git_executable=tmp_path / "git",
        commit="a" * 40,
        source_records={},
    )
    assert stdout == b"summary\n"
    assert stderr == b"ssh log\n"
    assert return_code == 0
    assert session is None
    assert [stage for stage, _error in errors] == ["execute_ssh_end_revalidation"]


def test_execute_capture_preserves_timeout_streams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator()
    globals_dict = operator["_run_ssh_capture_guarded"].__globals__

    def fake_run(*_args: object, **_kwargs: object) -> SimpleNamespace:
        raise subprocess.TimeoutExpired(
            cmd=["ssh"],
            timeout=120,
            output=b"collector stdout before timeout\n",
            stderr=b"SSH stderr before timeout\n",
        )

    class RuntimeOperator:
        _run_bounded_process = staticmethod(fake_run)
        _new_session_id = staticmethod(lambda: "session-id")
        _ssh_base = staticmethod(lambda *_args, **_kwargs: ["ssh"])
        _client_environment = staticmethod(lambda: {"PATH": "controlled"})

        @staticmethod
        def _session_record(*_args: object, **_kwargs: object) -> dict[str, str]:
            raise AssertionError("a timed-out SSH operation cannot create a session")

    monkeypatch.setitem(
        globals_dict, "_revalidate_controls", lambda *_args, **_kwargs: None
    )
    stdout, stderr, return_code, session, errors = operator[
        "_run_ssh_capture_guarded"
    ](
        RuntimeOperator(),
        repo=ROOT,
        state_root=tmp_path / "state",
        state_authority={},
        policy={"slots": {"GPU1": {"alias": "gpu1"}}},
        effective_policy={},
        slot_id="GPU1",
        remote_command="controlled-command",
        git_executable=tmp_path / "git",
        commit="a" * 40,
        source_records={},
    )
    assert stdout == b"collector stdout before timeout\n"
    assert stderr == b"SSH stderr before timeout\n"
    assert return_code is None
    assert session is None
    assert [stage for stage, _error in errors] == ["execute_ssh_timeout"]


def test_malformed_summary_still_persists_all_available_raw_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"complete evidence bytes"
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
            evidence=evidence,
        )
    _loaded, failures, local_evidence, transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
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
    assert (failures / f"{role_id}.tls_sv01_evidence.tar").read_bytes() == evidence
    assert not local_evidence.exists()


def test_nonfinite_json_summary_cannot_bypass_failure_persistence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"complete evidence bytes"
    nonfinite = (
        b'{"byte_count":NaN,"output_name":"tls_sv01_evidence.tar",'
        b'"sha256":"' + b"0" * 64 + b'","status":"PASS_EVIDENCE_WRITTEN"}\n'
    )
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=nonfinite,
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=b"",
            evidence=evidence,
        )
    _loaded, failures, _local_evidence, _transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    assert manifest["summary_error"] == "collector_summary_noncanonical_or_invalid"
    assert (failures / f"{role_id}.collector.stdout").read_bytes() == nonfinite


def test_one_scp_failure_does_not_stop_remaining_forensic_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"complete evidence bytes"
    operator = _operator()
    summary = _pass_summary(operator, evidence)
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=summary,
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=b"",
            evidence=evidence,
            failed_transfer="output_presence",
        )
    _loaded, failures, _local_evidence, transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    assert transfers == [
        "upload",
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert [row["stage"] for row in manifest["transfer_errors"]] == ["output_presence"]
    assert manifest["artifacts"]["output_presence"]["available"] is False
    assert manifest["artifacts"]["collector_stderr"]["available"] is True
    assert manifest["artifacts"]["evidence"]["available"] is True
    assert (failures / f"{role_id}.tls_sv01_evidence.tar").read_bytes() == evidence


def test_nonempty_stderr_on_nominal_success_is_rejected_and_persisted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"complete evidence bytes"
    diagnostic = b"unexpected diagnostic\n"
    operator = _operator()
    summary = _pass_summary(operator, evidence)
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=summary,
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=diagnostic,
            evidence=evidence,
        )
    _loaded, failures, local_evidence, _transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    assert manifest["reason"] == "successful_collector_stderr_nonempty"
    assert (failures / f"{role_id}.collector.stderr").read_bytes() == diagnostic
    assert (failures / f"{role_id}.tls_sv01_evidence.tar").read_bytes() == evidence
    assert not local_evidence.exists()


def test_canonical_collector_failure_is_persisted_before_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"canonical collector failure evidence"
    operator = _operator()
    summary = operator["_canonical_json"](
        {
            "byte_count": len(evidence),
            "output_name": "tls_sv01_evidence.tar",
            "sha256": hashlib.sha256(evidence).hexdigest(),
            "status": "FAIL_EVIDENCE_WRITTEN",
        }
    )
    with pytest.raises(operator["OperatorError"], match="wrote failure evidence") as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=summary,
            return_code=b"2\n",
            output_presence=b"1\n",
            stderr=b"controlled collector diagnostic\n",
            evidence=evidence,
        )
    _loaded, failures, _local_evidence, _transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    assert manifest["status"] == "FAIL_EVIDENCE_PERSISTED"
    assert manifest["reason"] == "collector_reported_failure"
    assert manifest["collector_return_code"] == 2
    assert (failures / f"{role_id}.tls_sv01_evidence.tar").read_bytes() == evidence


def test_collector_failure_never_claims_persistence_when_evidence_write_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"canonical collector failure evidence"
    operator = _operator()
    summary = operator["_canonical_json"](
        {
            "byte_count": len(evidence),
            "output_name": "tls_sv01_evidence.tar",
            "sha256": hashlib.sha256(evidence).hexdigest(),
            "status": "FAIL_EVIDENCE_WRITTEN",
        }
    )
    with pytest.raises(
        operator["OperatorError"], match="failure diagnostics are incomplete"
    ) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=summary,
            return_code=b"2\n",
            output_presence=b"1\n",
            stderr=b"controlled collector diagnostic\n",
            evidence=evidence,
            failed_persistence_suffix=".tls_sv01_evidence.tar",
        )
    _loaded, failures, _local_evidence, _transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    assert manifest["status"] == "PARTIAL_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["reason"] == "failure_artifact_persistence_incomplete"
    assert manifest["artifacts"]["evidence"]["available"] is True
    assert manifest["artifacts"]["evidence"]["persisted"] is False


def test_exact_success_copies_only_verified_staged_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"verified success evidence"
    operator = _operator()
    summary = _pass_summary(operator, evidence)
    _loaded, failures, local_evidence, transfers = _exercise_remote_role(
        operator,
        tmp_path,
        monkeypatch,
        stdout=summary,
        return_code=b"0\n",
        output_presence=b"1\n",
        stderr=b"",
        evidence=evidence,
    )
    assert transfers[-4:] == [
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert local_evidence.read_bytes() == evidence
    assert not any(failures.iterdir())


def test_revalidation_errors_do_not_erase_forensic_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"complete evidence bytes"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=b"malformed\n",
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=b"",
            evidence=evidence,
            failed_revalidation_calls={1, 3},
        )
    _loaded, failures, _local_evidence, _transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    stages = [row["stage"] for row in manifest["operation_errors"]]
    assert "pre_result_decision_revalidation" in stages
    assert "failure_persistence_end_revalidation" in stages
    assert (failures / f"{role_id}.collector.stdout").read_bytes() == b"malformed\n"
    assert (failures / f"{role_id}.tls_sv01_evidence.tar").read_bytes() == evidence


def test_one_raw_persistence_failure_does_not_block_other_raw_or_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"complete evidence bytes"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=b"malformed\n",
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=b"diagnostic\n",
            evidence=evidence,
            failed_persistence_suffix=".collector.stderr",
        )
    _loaded, failures, _local_evidence, _transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    assert [row["stage"] for row in manifest["persistence_errors"]] == [
        "collector_stderr"
    ]
    assert manifest["status"] == "PARTIAL_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["reason"] == "failure_artifact_persistence_incomplete"
    assert manifest["artifacts"]["collector_stderr"]["available"] is True
    assert manifest["artifacts"]["collector_stderr"]["persisted"] is False
    assert (failures / f"{role_id}.collector.stdout").read_bytes() == b"malformed\n"
    assert (failures / f"{role_id}.tls_sv01_evidence.tar").read_bytes() == evidence


def test_execute_ssh_failure_still_attempts_and_persists_remote_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"remote evidence after SSH transport failure"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=b"unused",
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=b"",
            evidence=evidence,
            failed_ssh_stage="execute",
        )
    _loaded, failures, _local_evidence, transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    assert transfers[-4:] == [
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert [row["stage"] for row in manifest["operation_errors"]] == [
        "execute_ssh_return_code"
    ]
    assert manifest["artifacts"]["collector_stdout"]["available"] is True
    assert manifest["execute_ssh_return_code"] == 255
    assert (failures / f"{role_id}.collector.stdout").read_bytes() == b"unused"
    assert (failures / f"{role_id}.execute_ssh.rc").read_bytes() == b"255\n"
    assert (failures / f"{role_id}.execute_ssh.stderr").read_bytes() == (
        b"synthetic SSH transport diagnostic\n"
    )
    assert (failures / f"{role_id}.tls_sv01_evidence.tar").read_bytes() == evidence


def test_upload_scp_failure_still_attempts_all_forensic_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = b"possibly partial remote evidence"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=b"unused",
            return_code=b"2\n",
            output_presence=b"1\n",
            stderr=b"upload failed\n",
            evidence=evidence,
            failed_transfer="upload",
        )
    _loaded, failures, _local_evidence, transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    assert transfers == [
        "upload",
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ]
    assert [row["stage"] for row in manifest["transfer_errors"]] == ["upload"]
    assert manifest["artifacts"]["collector_stdout"]["available"] is False
    assert (failures / f"{role_id}.collector.stderr").read_bytes() == b"upload failed\n"


def test_overbound_stdout_records_hash_but_is_not_durably_copied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stdout = b"overbound malformed stdout\n"
    evidence = b"complete evidence bytes"
    operator = _operator()
    with pytest.raises(operator["OperatorError"]) as caught:
        _exercise_remote_role(
            operator,
            tmp_path,
            monkeypatch,
            stdout=stdout,
            return_code=b"0\n",
            output_presence=b"1\n",
            stderr=b"",
            evidence=evidence,
            max_stdout_bytes=4,
        )
    _loaded, failures, _local_evidence, _transfers = caught.value._tls_test_context
    role_id = operator["REFERENCE_ROLE_ID"]
    manifest = json.loads((failures / f"{role_id}.failure.json").read_bytes())
    artifact = manifest["artifacts"]["collector_stdout"]
    assert artifact == {
        "available": True,
        "byte_count": len(stdout),
        "file": None,
        "persisted": False,
        "sha256": hashlib.sha256(stdout).hexdigest(),
    }
    assert [row["stage"] for row in manifest["persistence_errors"]] == [
        "collector_stdout"
    ]
    assert not (failures / f"{role_id}.collector.stdout").exists()
