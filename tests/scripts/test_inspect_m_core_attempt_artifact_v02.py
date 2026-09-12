"""Check that remote inspection returns small metadata and distinguishes failures."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import inspect_m_core_attempt_artifact_v02 as inspector


def _decoded(status: str) -> SimpleNamespace:
    failure = None
    if status == "FAILED":
        failure = SimpleNamespace(
            failure_class=SimpleNamespace(value="NUMERICAL_FAILURE"),
            failed_stage_id="ANALYSIS",
            exception_type_id="builtins.FloatingPointError",
            exception_message="numerical failure " * 100,
        )
    return SimpleNamespace(
        record=SimpleNamespace(
            status=SimpleNamespace(value=status),
            execution_scope="SOFTWARE_VERIFICATION_FIXTURE",
            execution_authorized=False,
            attempt_identity=SimpleNamespace(
                content_sha256="a" * 64,
                attempt_id="ATTEMPT_A",
                host_role="CPU1",
                source_snapshot_id="source_A",
                runtime_stack_id="runtime_A",
            ),
            semantic_identity=SimpleNamespace(content_sha256="b" * 64),
            completed_stage_ids=("CONSTRUCT",),
            failure_evidence=failure,
        ),
        stdout=b"raw output",
        stderr=b"\xff\x00",
        failure_traceback_utf8=b"retained traceback" if failure else None,
    )


@pytest.mark.parametrize(("status", "exit_code"), [("SUCCESS", 0), ("FAILED", 1)])
def test_status_and_bounded_output(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], status: str, exit_code: int
) -> None:
    monkeypatch.setattr(
        inspector.codec, "read_m_core_v02_attempt_artifact_directory", lambda path: _decoded(status)
    )
    assert inspector.main(["worker", "--expected-attempt-identity", "a" * 64]) == exit_code
    raw = capsys.readouterr().out
    summary = json.loads(raw)
    assert summary["artifact_validation"] == "PASS"
    assert summary["model_status"] == status
    assert summary["evidence_level"] == "WORKER_ARTIFACT"
    assert summary["stdout_bytes"] == 10
    assert summary["stderr_bytes"] == 2
    assert "raw output" not in raw
    assert len(raw) < 2048
    if status == "FAILED":
        assert summary["failure"]["message_truncated"] is True
    else:
        assert summary["failure"] is None


def test_wrong_job_path_does_not_report_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        inspector.codec,
        "read_m_core_v02_attempt_artifact_directory",
        lambda path: _decoded("SUCCESS"),
    )
    with pytest.raises(ValueError, match="different expected attempt"):
        inspector.inspect_attempt(Path("worker"), expected_attempt_identity="c" * 64)


def test_missing_worker_files_are_inspection_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert inspector.main([str(tmp_path / "missing")]) == 2
    summary = json.loads(capsys.readouterr().out)
    assert summary["artifact_validation"] == "FAIL"
    assert "model_status" not in summary
