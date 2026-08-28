from __future__ import annotations

import json
import runpy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from cascade_pinn.sumo import tls_sv01_server_v05


ROOT = Path(__file__).resolve().parents[2]
OPERATOR_PATH = ROOT / "scripts" / "sumo" / "operator_server_tls_sv01_v05.py"
ROLE_ID = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
RUN_ID = "tlssv01-local-acceptance-test"


def _operator() -> dict[str, Any]:
    return runpy.run_path(str(OPERATOR_PATH))


def _paths(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    run_dir = tmp_path / "run"
    attempt_path = run_dir / "attempts" / f"{ROLE_ID}.tar"
    failure_dir = run_dir / "attempts" / "failures"
    final_path = run_dir / "evidence" / f"{ROLE_ID}.tar"
    attempt_path.parent.mkdir(parents=True)
    failure_dir.mkdir()
    final_path.parent.mkdir()
    return run_dir, attempt_path, failure_dir, final_path


def _manifest(operator: dict[str, Any], failure_dir: Path) -> dict[str, Any]:
    path = failure_dir / f"{ROLE_ID}.failure.json"
    raw = path.read_bytes()
    value = json.loads(raw.decode("utf-8", errors="strict"))
    assert raw == operator["_canonical_json"](value)
    return value


def _invoke(
    operator: dict[str, Any],
    *,
    attempt_path: Path,
    failure_dir: Path,
    final_path: Path,
    tls_server: Any,
    verified_input: Any = object(),
) -> Any:
    return operator["_accept_tls_sv01_role_evidence"](
        controls={},
        role_id=ROLE_ID,
        run_id=RUN_ID,
        attempt_path=attempt_path,
        final_path=final_path,
        failure_dir=failure_dir,
        verified_input=verified_input,
        tls_server=tls_server,
        sessions=({"session_id": "session-1", "slot_id": "GPU1"},),
    )


def _assert_not_accepted(run_dir: Path, manifest: dict[str, Any]) -> None:
    assert manifest["operator_result_written"] is False
    assert manifest["role_accepted"] is False
    assert manifest["sessions"] == [
        {"session_id": "session-1", "slot_id": "GPU1"}
    ]
    assert not (run_dir / "operator_result.json").exists()


def test_production_verifier_rejection_persists_damaged_attempt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    helper_globals = operator["_accept_tls_sv01_role_evidence"].__globals__
    monkeypatch.setitem(helper_globals, "_revalidate_controls", lambda **_kwargs: None)
    run_dir, attempt_path, failure_dir, final_path = _paths(tmp_path)
    damaged = b"not-a-valid-ustar-role-evidence-archive"
    attempt_path.write_bytes(damaged)
    verifier_issued_input = object.__new__(
        tls_sv01_server_v05.VerifiedTLSInputBundle
    )

    with pytest.raises(
        operator["OperatorError"],
        match="production_evidence_verification",
    ):
        _invoke(
            operator,
            attempt_path=attempt_path,
            failure_dir=failure_dir,
            final_path=final_path,
            tls_server=tls_sv01_server_v05,
            verified_input=verifier_issued_input,
        )

    manifest = _manifest(operator, failure_dir)
    assert manifest["stage"] == "production_evidence_verification"
    assert manifest["status"] == "LOCAL_ACCEPTANCE_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["original_error"]["error_type"] == "TLSSV01ServerError"
    assert manifest["attempt_artifact"] == {
        "available": True,
        "byte_count": len(damaged),
        "file": f"{ROLE_ID}.local_acceptance_attempt.tar",
        "persisted": True,
        "sha256": operator["_sha256"](damaged),
        "source_file": attempt_path.name,
    }
    assert (
        failure_dir / f"{ROLE_ID}.local_acceptance_attempt.tar"
    ).read_bytes() == damaged
    assert manifest["final_artifact"]["available"] is False
    assert not final_path.exists()
    _assert_not_accepted(run_dir, manifest)


def test_final_copy_failure_persists_complete_local_diagnostics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    helper_globals = operator["_accept_tls_sv01_role_evidence"].__globals__
    monkeypatch.setitem(helper_globals, "_revalidate_controls", lambda **_kwargs: None)
    run_dir, attempt_path, failure_dir, final_path = _paths(tmp_path)
    evidence = b"production-verified-role-archive"
    attempt_path.write_bytes(evidence)
    original_write = helper_globals["_write_durable"]

    def fail_final_copy(path: Path, raw: bytes) -> None:
        if path == final_path:
            raise operator["OperatorError"]("injected final copy failure")
        original_write(path, raw)

    monkeypatch.setitem(helper_globals, "_write_durable", fail_final_copy)
    tls_server = SimpleNamespace(
        verify_tls_sv01_role_evidence_bytes=lambda _raw, _input: object()
    )

    with pytest.raises(
        operator["OperatorError"],
        match="final_evidence_persistence",
    ):
        _invoke(
            operator,
            attempt_path=attempt_path,
            failure_dir=failure_dir,
            final_path=final_path,
            tls_server=tls_server,
        )

    manifest = _manifest(operator, failure_dir)
    assert manifest["stage"] == "final_evidence_persistence"
    assert manifest["status"] == "LOCAL_ACCEPTANCE_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["original_error"] == {
        "error_type": "OperatorError",
        "message": "injected final copy failure",
        "stage": "final_evidence_persistence",
    }
    assert manifest["attempt_artifact"]["persisted"] is True
    assert manifest["final_artifact"]["available"] is False
    assert not final_path.exists()
    _assert_not_accepted(run_dir, manifest)


def test_post_copy_revalidation_failure_records_existing_final_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    helper_globals = operator["_accept_tls_sv01_role_evidence"].__globals__
    calls = 0

    def fail_after_copy(**_kwargs: Any) -> None:
        nonlocal calls
        calls += 1
        if calls >= 3:
            raise operator["OperatorError"]("injected control drift")

    monkeypatch.setitem(helper_globals, "_revalidate_controls", fail_after_copy)
    run_dir, attempt_path, failure_dir, final_path = _paths(tmp_path)
    evidence = b"production-verified-role-archive"
    attempt_path.write_bytes(evidence)
    tls_server = SimpleNamespace(
        verify_tls_sv01_role_evidence_bytes=lambda _raw, _input: object()
    )

    with pytest.raises(
        operator["OperatorError"],
        match="post_copy_control_revalidation",
    ):
        _invoke(
            operator,
            attempt_path=attempt_path,
            failure_dir=failure_dir,
            final_path=final_path,
            tls_server=tls_server,
        )

    manifest = _manifest(operator, failure_dir)
    assert manifest["stage"] == "post_copy_control_revalidation"
    assert (
        manifest["status"]
        == "PARTIAL_LOCAL_ACCEPTANCE_FAILURE_DIAGNOSTICS_PERSISTED"
    )
    assert manifest["final_artifact"] == {
        "available": True,
        "byte_count": len(evidence),
        "file": final_path.name,
        "forensic_file": f"{ROLE_ID}.local_acceptance_final.tar",
        "forensic_persisted": True,
        "matches_attempt": True,
        "persisted": True,
        "sha256": operator["_sha256"](evidence),
    }
    assert final_path.read_bytes() == evidence
    assert any(
        row["stage"] == "failure_diagnostic_control_revalidation"
        for row in manifest["secondary_errors"]
    )
    _assert_not_accepted(run_dir, manifest)


def test_post_copy_control_revalidation_silent_tamper_is_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    helper_globals = operator["_accept_tls_sv01_role_evidence"].__globals__
    calls = 0
    run_dir, attempt_path, failure_dir, final_path = _paths(tmp_path)
    evidence = b"production-verified-role-archive"
    tampered = b"tampered-during-post-copy-control-revalidation"
    attempt_path.write_bytes(evidence)

    def tamper_without_failing(**_kwargs: Any) -> None:
        nonlocal calls
        calls += 1
        if calls == 3:
            final_path.write_bytes(tampered)

    monkeypatch.setitem(
        helper_globals,
        "_revalidate_controls",
        tamper_without_failing,
    )
    tls_server = SimpleNamespace(
        verify_tls_sv01_role_evidence_bytes=lambda _raw, _input: object()
    )

    with pytest.raises(
        operator["OperatorError"],
        match="post_copy_evidence_readback",
    ):
        _invoke(
            operator,
            attempt_path=attempt_path,
            failure_dir=failure_dir,
            final_path=final_path,
            tls_server=tls_server,
        )

    manifest = _manifest(operator, failure_dir)
    assert manifest["stage"] == "post_copy_evidence_readback"
    assert manifest["role_accepted"] is False
    assert manifest["attempt_artifact"]["persisted"] is True
    assert manifest["final_artifact"] == {
        "available": True,
        "byte_count": len(tampered),
        "file": final_path.name,
        "forensic_file": f"{ROLE_ID}.local_acceptance_final.tar",
        "forensic_persisted": True,
        "matches_attempt": False,
        "persisted": False,
        "sha256": operator["_sha256"](tampered),
    }
    assert final_path.read_bytes() == tampered
    _assert_not_accepted(run_dir, manifest)


def test_complete_final_write_followed_by_error_is_not_reported_persisted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    helper_globals = operator["_accept_tls_sv01_role_evidence"].__globals__
    monkeypatch.setitem(helper_globals, "_revalidate_controls", lambda **_kwargs: None)
    run_dir, attempt_path, failure_dir, final_path = _paths(tmp_path)
    evidence = b"production-verified-role-archive"
    attempt_path.write_bytes(evidence)
    original_write = helper_globals["_write_durable"]

    def write_complete_then_fail(path: Path, raw: bytes) -> None:
        if path == final_path:
            path.write_bytes(raw)
            raise operator["OperatorError"](
                "injected durability failure after complete final write"
            )
        original_write(path, raw)

    monkeypatch.setitem(helper_globals, "_write_durable", write_complete_then_fail)
    tls_server = SimpleNamespace(
        verify_tls_sv01_role_evidence_bytes=lambda _raw, _input: object()
    )

    with pytest.raises(
        operator["OperatorError"],
        match="final_evidence_persistence",
    ):
        _invoke(
            operator,
            attempt_path=attempt_path,
            failure_dir=failure_dir,
            final_path=final_path,
            tls_server=tls_server,
        )

    manifest = _manifest(operator, failure_dir)
    assert manifest["stage"] == "final_evidence_persistence"
    assert manifest["original_error"]["message"] == (
        "injected durability failure after complete final write"
    )
    assert manifest["attempt_artifact"]["persisted"] is True
    assert manifest["final_artifact"] == {
        "available": True,
        "byte_count": len(evidence),
        "file": final_path.name,
        "forensic_file": f"{ROLE_ID}.local_acceptance_final.tar",
        "forensic_persisted": True,
        "matches_attempt": True,
        "persisted": False,
        "sha256": operator["_sha256"](evidence),
    }
    assert final_path.read_bytes() == evidence
    _assert_not_accepted(run_dir, manifest)


def test_attempt_read_failure_still_writes_partial_canonical_diagnostics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    helper_globals = operator["_accept_tls_sv01_role_evidence"].__globals__
    monkeypatch.setitem(helper_globals, "_revalidate_controls", lambda **_kwargs: None)
    run_dir, attempt_path, failure_dir, final_path = _paths(tmp_path)
    attempt_path.write_bytes(b"unreadable-through-controlled-reader")
    original_read = helper_globals["_regular_bytes"]

    def fail_attempt_read(path: Path, **kwargs: Any) -> bytes:
        if path == attempt_path:
            raise operator["OperatorError"]("injected safe attempt read failure")
        return original_read(path, **kwargs)

    monkeypatch.setitem(helper_globals, "_regular_bytes", fail_attempt_read)
    tls_server = SimpleNamespace(
        verify_tls_sv01_role_evidence_bytes=lambda _raw, _input: object()
    )

    with pytest.raises(
        operator["OperatorError"],
        match="attempt_evidence_read",
    ):
        _invoke(
            operator,
            attempt_path=attempt_path,
            failure_dir=failure_dir,
            final_path=final_path,
            tls_server=tls_server,
        )

    manifest = _manifest(operator, failure_dir)
    assert manifest["stage"] == "attempt_evidence_read"
    assert (
        manifest["status"]
        == "PARTIAL_LOCAL_ACCEPTANCE_FAILURE_DIAGNOSTICS_PERSISTED"
    )
    assert manifest["attempt_artifact"]["available"] is False
    assert manifest["attempt_artifact"]["persisted"] is False
    assert any(
        row["stage"] == "failure_diagnostic_attempt_read"
        for row in manifest["secondary_errors"]
    )
    assert not (
        failure_dir / f"{ROLE_ID}.local_acceptance_attempt.tar"
    ).exists()
    _assert_not_accepted(run_dir, manifest)


@pytest.mark.parametrize(
    ("failure_call", "expected_stage"),
    (
        (1, "post_remote_control_revalidation"),
        (2, "post_verify_control_revalidation"),
    ),
)
def test_each_pre_promotion_revalidation_failure_is_diagnosed(
    failure_call: int,
    expected_stage: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    helper_globals = operator["_accept_tls_sv01_role_evidence"].__globals__
    calls = 0

    def controlled_revalidation(**_kwargs: Any) -> None:
        nonlocal calls
        calls += 1
        if calls == failure_call:
            raise operator["OperatorError"]("injected revalidation failure")

    monkeypatch.setitem(
        helper_globals,
        "_revalidate_controls",
        controlled_revalidation,
    )
    run_dir, attempt_path, failure_dir, final_path = _paths(tmp_path)
    evidence = b"production-verified-role-archive"
    attempt_path.write_bytes(evidence)
    tls_server = SimpleNamespace(
        verify_tls_sv01_role_evidence_bytes=lambda _raw, _input: object()
    )

    with pytest.raises(operator["OperatorError"], match=expected_stage):
        _invoke(
            operator,
            attempt_path=attempt_path,
            failure_dir=failure_dir,
            final_path=final_path,
            tls_server=tls_server,
        )

    manifest = _manifest(operator, failure_dir)
    assert manifest["stage"] == expected_stage
    assert manifest["attempt_artifact"]["persisted"] is True
    assert not final_path.exists()
    _assert_not_accepted(run_dir, manifest)


def test_existing_remote_failure_manifest_is_never_overwritten(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator()
    helper_globals = operator["_accept_tls_sv01_role_evidence"].__globals__
    monkeypatch.setitem(helper_globals, "_revalidate_controls", lambda **_kwargs: None)
    _run_dir, attempt_path, failure_dir, final_path = _paths(tmp_path)
    attempt_path.write_bytes(b"rejected-role-archive")
    existing = b'{"origin":"remote_failure"}\n'
    manifest_path = failure_dir / f"{ROLE_ID}.failure.json"
    manifest_path.write_bytes(existing)
    tls_server = SimpleNamespace(
        verify_tls_sv01_role_evidence_bytes=lambda _raw, _input: (_ for _ in ()).throw(
            ValueError("rejected")
        )
    )

    with pytest.raises(
        operator["OperatorError"],
        match="canonical diagnostics could not be persisted",
    ):
        _invoke(
            operator,
            attempt_path=attempt_path,
            failure_dir=failure_dir,
            final_path=final_path,
            tls_server=tls_server,
        )

    assert manifest_path.read_bytes() == existing
