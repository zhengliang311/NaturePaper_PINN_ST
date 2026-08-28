from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest


ROOT = Path(__file__).resolve().parents[2]
OPERATOR_PATH = (
    ROOT / "scripts" / "sumo" / "operator_server_runtime_capture_v05.py"
)
TAMPERED_RECEIPT = b'{"tampered":"first final receipt"}\n'
TAMPERED_SESSION = b'{"tampered":"first session audit"}\n'


def _operator() -> dict[str, Any]:
    return runpy.run_path(str(OPERATOR_PATH))


def _exercise_campaign_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    injected_failure: str,
) -> tuple[
    dict[str, Any],
    dict[str, Any],
    Path,
    list[str],
    list[dict[str, bytes]],
    dict[str, bytes],
    dict[str, bytes],
    Exception,
]:
    operator = _operator()
    globals_dict = operator["_execute_locked"].__globals__
    state_root = tmp_path / "state"
    run_id = f"runtime-{injected_failure.replace('_', '-')}"
    run_directory = state_root / "runs" / run_id
    captures = [
        {
            "capture_id": f"capture-{index}",
            "capture_sequence": index,
            "host_slot": slot,
            "role_id": role,
        }
        for index, (role, slot, _token) in enumerate(
            operator["_ROLE_ORDER"], start=1
        )
    ]
    campaign = {
        "captures": captures,
        "git_commit": "a" * 40,
        "policy_binding_sha256": "b" * 64,
        "run_id": run_id,
    }
    authority = {
        "fault_path_binding_sha256": "1" * 64,
        "head_path_binding_sha256": "2" * 64,
        "head_sha256": "3" * 64,
        "high_water": 3,
        "inventory_sha256": "4" * 64,
        "locator_path_binding_sha256": "5" * 64,
        "locator_sha256": "6" * 64,
        "lock_path_binding_sha256": "7" * 64,
        "namespace_id": "controlled-runtime-namespace",
        "state_root_binding_sha256": "8" * 64,
    }
    records = {operator["LOCK_RELATIVE_PATH"]: {"raw": b"runtime lock\n"}}
    bundle = b"controlled deployment bundle"
    manifest_raw = b'{"controlled":"deployment manifest"}\n'
    receipt_raws = {
        capture["capture_id"]: operator["_canonical_bytes"](
            {
                "capture_id": capture["capture_id"],
                "role_id": capture["role_id"],
                "status": "PASS",
            }
        )
        for capture in captures
    }
    session_raws: dict[str, bytes] = {}
    capture_calls: list[str] = []
    sv05_calls: list[dict[str, bytes]] = []
    final_state_tampered = False

    def base_write(path: Path, raw: bytes) -> None:
        with path.open("xb") as stream:
            stream.write(raw)
        assert path.read_bytes() == raw

    def write_exclusive(
        path: Path,
        raw: bytes,
        **_kwargs: object,
    ) -> None:
        if (
            injected_failure == "verification_persistence"
            and path == run_directory / "verification.json"
        ):
            raise operator["OperatorError"](
                "synthetic verification persistence failure"
            )
        base_write(path, raw)

    def prepare_run(*_args: object, **_kwargs: object) -> tuple[Any, ...]:
        run_directory.mkdir(parents=True)
        for name in ("attempts", "failures", "receipts", "sessions"):
            (run_directory / name).mkdir()
        return (
            run_directory,
            campaign,
            records,
            bundle,
            manifest_raw,
            "c" * 64,
        )

    def capture_remote(*_args: object, **kwargs: Any) -> tuple[bytes, dict[str, Any]]:
        reservation = kwargs["reservation"]
        capture_id = reservation["capture_id"]
        capture_calls.append(capture_id)
        session_id = f"session-{capture_id}"
        session_audit = {
            "capture_id": capture_id,
            "role_id": reservation["role_id"],
            "session_id": session_id,
            "status": "ACCEPTED",
        }
        session_raw = operator["_canonical_bytes"](session_audit)
        session_raws[session_id] = session_raw
        base_write(
            run_directory / "receipts" / f"{capture_id}.json",
            receipt_raws[capture_id],
        )
        base_write(
            run_directory / "sessions" / f"{session_id}.json",
            session_raw,
        )
        if len(capture_calls) == 2:
            first_capture = captures[0]["capture_id"]
            first_session = f"session-{first_capture}"
            if injected_failure == "first_receipt_drift":
                (run_directory / "receipts" / f"{first_capture}.json").write_bytes(
                    TAMPERED_RECEIPT
                )
            elif injected_failure == "first_session_drift":
                (run_directory / "sessions" / f"{first_session}.json").write_bytes(
                    TAMPERED_SESSION
                )
        if len(capture_calls) == 1:
            if injected_failure == "extra_regular":
                base_write(
                    run_directory / "receipts" / "unexpected-regular.bin",
                    b"unexpected bounded receipt artifact\n",
                )
            elif injected_failure == "extra_symlink":
                extra = run_directory / "sessions" / "unexpected-link"
                base_write(extra, b"mock symlink directory entry\n")
            elif injected_failure == "extra_unbounded":
                base_write(
                    run_directory / "receipts" / "unexpected-overbound.bin",
                    b"x" * (operator["MAX_RECEIPT_BYTES"] + 1),
                )
            elif injected_failure == "extra_many":
                for index in range(operator["MAX_UNEXPECTED_CAMPAIGN_ENTRIES"] + 3):
                    base_write(
                        run_directory / "receipts" / f"unexpected-{index:03d}.bin",
                        f"unexpected-{index}\n".encode("ascii"),
                    )
        return receipt_raws[capture_id], session_audit

    def verify_sv05(
        _records: dict[str, Any],
        _lock_raw: bytes,
        receipts: dict[str, bytes],
        *_args: object,
        **_kwargs: object,
    ) -> dict[str, Any]:
        sv05_calls.append(dict(receipts))
        if injected_failure == "sv05_verifier":
            raise operator["OperatorError"]("synthetic SV05 verifier failure")
        return {
            "complete_runtime_byte_identity_claim": False,
            "gate_id": "SV05",
            "identity_scope": "SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY",
            "is_authorization_capability": False,
            "run_id": run_id,
            "status": "PASS",
        }

    def snapshot(path: Path, **_kwargs: object) -> dict[str, Any]:
        raw = path.read_bytes()
        return {
            "byte_count": len(raw),
            "realpath": str(path.resolve()),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "raw": raw,
        }

    def observe_failure_file(
        path: Path,
        *,
        maximum: int,
        stage: str,
        secondary_errors: list[dict[str, Any]],
        expected_raw: bytes | None = None,
        durable: bool = False,
    ) -> tuple[bytes | None, dict[str, Any]]:
        if not path.exists() and not path.is_symlink():
            return None, {
                "available": False,
                "bounded": None,
                "byte_count": None,
                "file": path.name,
                "persisted": False,
                "sha256": None,
            }
        metadata = path.lstat()
        bounded = metadata.st_size <= maximum
        mock_symlink = (
            injected_failure == "extra_symlink"
            and path.name == "unexpected-link"
        )
        unavailable = mock_symlink or path.is_symlink() or not bounded
        if unavailable:
            secondary_errors.append(
                operator["_bounded_error_record"](
                    stage,
                    operator["OperatorError"](
                        "mock forensic artifact is not a bounded regular file"
                    ),
                )
            )
            return None, {
                "available": True,
                "bounded": bounded,
                "byte_count": metadata.st_size,
                "file": path.name,
                "persisted": False,
                "sha256": None,
            }
        raw = path.read_bytes()
        return raw, {
            "available": True,
            "bounded": bounded,
            "byte_count": len(raw),
            "file": path.name,
            "persisted": durable
            and bounded
            and (expected_raw is None or raw == expected_raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }

    def revalidate_state(*_args: object, **_kwargs: object) -> dict[str, Any]:
        nonlocal final_state_tampered
        verification = run_directory / "verification.json"
        if (
            injected_failure
            in {"final_state_receipt_drift", "final_state_session_drift"}
            and verification.exists()
            and not final_state_tampered
        ):
            final_state_tampered = True
            if injected_failure == "final_state_receipt_drift":
                first_capture = captures[0]["capture_id"]
                (run_directory / "receipts" / f"{first_capture}.json").write_bytes(
                    TAMPERED_RECEIPT
                )
            else:
                first_session = f"session-{captures[0]['capture_id']}"
                (run_directory / "sessions" / f"{first_session}.json").write_bytes(
                    TAMPERED_SESSION
                )
        return authority

    external_policy = {
        "clients": {"git": {"path": tmp_path / "git"}},
    }
    real_scandir = globals_dict["os"].scandir

    class ScandirEntryProxy:
        def __init__(self, entry: Any) -> None:
            self._entry = entry
            self.name = entry.name

        def stat(self, *, follow_symlinks: bool = True) -> Any:
            if (
                injected_failure == "extra_symlink"
                and self.name == "unexpected-link"
                and Path(self._entry.path).parent.name == "sessions"
                and not follow_symlinks
            ):
                observed = self._entry.stat(follow_symlinks=False)
                return SimpleNamespace(
                    st_file_attributes=0,
                    st_mode=globals_dict["stat"].S_IFLNK,
                    st_size=observed.st_size,
                )
            return self._entry.stat(follow_symlinks=follow_symlinks)

        def __getattr__(self, name: str) -> Any:
            return getattr(self._entry, name)

    class ScandirProxy:
        def __init__(self, path: Any) -> None:
            self._stream = real_scandir(path)

        def __enter__(self) -> ScandirProxy:
            return self

        def __exit__(self, *args: object) -> None:
            self._stream.close()

        def __iter__(self) -> Any:
            return (ScandirEntryProxy(entry) for entry in self._stream)

        def close(self) -> None:
            self._stream.close()

    if injected_failure == "extra_symlink":
        monkeypatch.setattr(
            globals_dict["os"],
            "scandir",
            lambda path: ScandirProxy(path),
        )
    monkeypatch.setitem(globals_dict, "_outside_repository", lambda path, _repo: path)
    monkeypatch.setitem(
        globals_dict,
        "_load_state_authority",
        lambda *_args, **_kwargs: authority,
    )
    monkeypatch.setitem(
        globals_dict,
        "_load_ssh_policy",
        lambda *_args, **_kwargs: external_policy,
    )
    monkeypatch.setitem(
        globals_dict,
        "_validate_ssh_policy",
        lambda _repo, _policy, slot: {"slot": slot},
    )
    monkeypatch.setitem(
        globals_dict,
        "_require_distinct_slot_targets",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setitem(
        globals_dict,
        "_policy_binding",
        lambda *_args, **_kwargs: {"policy": "controlled"},
    )
    monkeypatch.setitem(
        globals_dict,
        "_revalidate_all_policy_snapshots",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setitem(
        globals_dict,
        "_revalidate_state_authority",
        revalidate_state,
    )
    monkeypatch.setitem(globals_dict, "_prepare_run", prepare_run)
    monkeypatch.setitem(
        globals_dict,
        "_deploy_campaign",
        lambda *_args, **_kwargs: [],
    )
    monkeypatch.setitem(globals_dict, "_write_exclusive", write_exclusive)
    monkeypatch.setitem(globals_dict, "_capture_remote", capture_remote)
    monkeypatch.setitem(globals_dict, "_verify_sv05", verify_sv05)
    monkeypatch.setitem(globals_dict, "_regular_nofollow_snapshot", snapshot)
    monkeypatch.setitem(globals_dict, "_observe_failure_file", observe_failure_file)

    arguments = SimpleNamespace(
        state_root=state_root,
        ssh_policy_manifest=tmp_path / "policy.json",
    )
    with pytest.raises(operator["OperatorError"]) as caught:
        operator["_execute_locked"](arguments, ROOT)
    failure_path = run_directory / "campaign.failure.json"
    assert failure_path.exists(), (
        f"runtime campaign failed without manifest: {caught.value!r}; "
        f"cause={caught.value.__cause__!r}"
    )
    failure_raw = failure_path.read_bytes()
    manifest = json.loads(failure_raw)
    assert operator["_canonical_bytes"](manifest) == failure_raw
    return (
        operator,
        manifest,
        run_directory,
        capture_calls,
        sv05_calls,
        receipt_raws,
        session_raws,
        caught.value,
    )


def _assert_common_campaign_manifest(manifest: dict[str, Any]) -> None:
    assert manifest["operator_verification_written"] is False
    assert manifest["research_authorized"] is False
    assert manifest["verification_authoritative"] is False


def _exercise_deployment_campaign_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    injected_failure: str,
) -> tuple[dict[str, Any], dict[str, Any], Path, Exception]:
    operator = _operator()
    globals_dict = operator["_deploy_campaign"].__globals__
    run_directory = tmp_path / "deployment-run"
    run_directory.mkdir()
    (run_directory / "failures").mkdir()
    campaign = {
        "git_commit": "a" * 40,
        "policy_binding_sha256": "b" * 64,
        "run_id": "deployment-campaign-test",
    }
    per_slot = {
        slot: [
            {"session_id": f"{slot.lower()}-session-{index}", "stage": index}
            for index in range(1, 4)
        ]
        for slot in ("GPU1", "GPU2")
    }

    def base_write(path: Path, raw: bytes) -> None:
        with path.open("xb") as stream:
            stream.write(raw)
        assert path.read_bytes() == raw

    def write_exclusive(path: Path, raw: bytes, **_kwargs: object) -> None:
        if (
            injected_failure == "aggregate_persistence"
            and path == run_directory / "deployment_sessions.json"
        ):
            raise operator["OperatorError"](
                "synthetic deployment-session aggregate persistence failure"
            )
        base_write(path, raw)

    def snapshot(path: Path, **_kwargs: object) -> dict[str, Any]:
        raw = path.read_bytes()
        return {
            "byte_count": len(raw),
            "realpath": str(path.resolve()),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "raw": raw,
        }

    def observe(
        path: Path,
        *,
        maximum: int,
        stage: str,
        secondary_errors: list[dict[str, Any]],
        expected_raw: bytes | None = None,
        durable: bool = False,
    ) -> tuple[bytes | None, dict[str, Any]]:
        del maximum, stage, secondary_errors
        if not path.exists():
            return None, {
                "available": False,
                "bounded": None,
                "byte_count": None,
                "file": path.name,
                "persisted": False,
                "sha256": None,
            }
        raw = path.read_bytes()
        return raw, {
            "available": True,
            "bounded": True,
            "byte_count": len(raw),
            "file": path.name,
            "persisted": durable
            and (expected_raw is None or raw == expected_raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }

    def deploy(*_args: object, **kwargs: Any) -> list[dict[str, Any]]:
        slot = kwargs["slot_id"]
        if injected_failure == "gpu2_execution" and slot == "GPU2":
            raise operator["OperatorError"]("synthetic GPU2 deployment failure")
        return per_slot[slot]

    monkeypatch.setitem(globals_dict, "_deploy", deploy)
    monkeypatch.setitem(globals_dict, "_write_exclusive", write_exclusive)
    monkeypatch.setitem(globals_dict, "_regular_nofollow_snapshot", snapshot)
    monkeypatch.setitem(globals_dict, "_observe_failure_file", observe)
    with pytest.raises(operator["OperatorError"]) as caught:
        operator["_deploy_campaign"](
            repo=ROOT,
            run_directory=run_directory,
            external_policy={},
            policies={"GPU1": {}, "GPU2": {}},
            campaign=campaign,
            commit="a" * 40,
            bundle=b"bundle",
            manifest_sha="c" * 64,
            source_records={},
        )
    manifest_path = run_directory / "deployment_campaign.failure.json"
    assert manifest_path.exists()
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    assert operator["_canonical_bytes"](manifest) == raw
    return operator, manifest, run_directory, caught.value


def test_gpu2_deployment_failure_retains_all_three_gpu1_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator, manifest, run_directory, error = _exercise_deployment_campaign_failure(
        tmp_path,
        monkeypatch,
        injected_failure="gpu2_execution",
    )
    assert manifest["stage"] == "deployment_slot_execution:GPU2"
    assert "deployment_slot_execution:GPU2" in str(error)
    assert manifest["status"] == (
        "DEPLOYMENT_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    )
    assert manifest["diagnostics_complete"] is True
    assert manifest["successful_slots"] == ["GPU1"]
    assert len(manifest["successful_prior_sessions"]) == 3
    assert all(
        record["host_slot"] == "GPU1"
        for record in manifest["successful_prior_sessions"]
    )
    gpu1 = manifest["artifacts"]["successful_slot_sessions"]["GPU1"]
    assert gpu1["available"] is True
    assert gpu1["persisted"] is True
    assert gpu1["matches_expected"] is True
    assert manifest["operator_deployment_sessions_written"] is False
    assert not (run_directory / "deployment_sessions.json").exists()
    assert manifest["schema_version"] == operator[
        "DEPLOYMENT_CAMPAIGN_FAILURE_SCHEMA_VERSION"
    ]


def test_deployment_session_aggregate_write_failure_has_run_level_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _operator_namespace, manifest, run_directory, error = (
        _exercise_deployment_campaign_failure(
            tmp_path,
            monkeypatch,
            injected_failure="aggregate_persistence",
        )
    )
    assert manifest["stage"] == "deployment_session_aggregate_persistence"
    assert "deployment_session_aggregate_persistence" in str(error)
    assert manifest["diagnostics_complete"] is True
    assert manifest["successful_slots"] == ["GPU1", "GPU2"]
    assert len(manifest["successful_prior_sessions"]) == 6
    assert all(
        record["persisted"] is True
        for record in manifest["artifacts"]["successful_slot_sessions"].values()
    )
    assert manifest["artifacts"]["aggregate_deployment_sessions"][
        "available"
    ] is False
    assert manifest["operator_deployment_sessions_written"] is False
    assert not (run_directory / "deployment_sessions.json").exists()


@pytest.mark.parametrize(
    ("injected_failure", "artifact_group", "tampered_raw"),
    (
        ("first_receipt_drift", "final_receipts", TAMPERED_RECEIPT),
        ("first_session_drift", "session_audits", TAMPERED_SESSION),
    ),
)
def test_later_capture_cannot_hide_first_capture_artifact_drift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    injected_failure: str,
    artifact_group: str,
    tampered_raw: bytes,
) -> None:
    (
        operator,
        manifest,
        run_directory,
        capture_calls,
        sv05_calls,
        receipt_raws,
        session_raws,
        error,
    ) = _exercise_campaign_failure(
        tmp_path,
        monkeypatch,
        injected_failure=injected_failure,
    )
    _assert_common_campaign_manifest(manifest)
    assert manifest["diagnostics_complete"] is True
    assert manifest["secondary_errors"] == []
    assert manifest["status"] == "CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["stage"] == "campaign_post_capture_revalidation"
    assert "campaign_post_capture_revalidation" in str(error)
    assert capture_calls == ["capture-1", "capture-2"]
    assert sv05_calls == []
    assert not (run_directory / "verification.json").exists()
    verification = manifest["artifacts"]["verification"]
    assert verification["source_observation"]["available"] is False
    assert verification["expected_copy"]["available"] is False
    assert verification["observed_copy"]["available"] is False
    assert verification["matches_expected"] is None
    first_key = (
        "capture-1" if artifact_group == "final_receipts" else "session-capture-1"
    )
    artifact = manifest["artifacts"][artifact_group][first_key]
    expected_raw = (
        receipt_raws["capture-1"]
        if artifact_group == "final_receipts"
        else session_raws["session-capture-1"]
    )
    assert artifact["matches_expected"] is False
    assert artifact["source_observation"]["available"] is True
    assert artifact["source_observation"]["persisted"] is False
    assert artifact["source_observation"]["sha256"] == hashlib.sha256(
        tampered_raw
    ).hexdigest()
    assert artifact["expected_copy"]["persisted"] is True
    assert artifact["expected_copy"]["sha256"] == hashlib.sha256(
        expected_raw
    ).hexdigest()
    assert artifact["observed_copy"]["persisted"] is True
    assert artifact["observed_copy"]["sha256"] == hashlib.sha256(
        tampered_raw
    ).hexdigest()
    untouched_group = (
        "session_audits" if artifact_group == "final_receipts" else "final_receipts"
    )
    assert all(
        record["matches_expected"] is True
        and record["expected_copy"]["persisted"] is True
        and record["observed_copy"]["persisted"] is True
        for record in manifest["artifacts"][untouched_group].values()
    )
    assert manifest["original_error"]["stage"] == manifest["stage"]
    assert operator["CAMPAIGN_FAILURE_SCHEMA_VERSION"] == manifest["schema_version"]


@pytest.mark.parametrize(
    (
        "injected_failure",
        "directory_name",
        "entry_type",
        "bounded",
        "copy_persisted",
    ),
    (
        ("extra_regular", "receipts", "REGULAR_FILE", True, True),
        ("extra_symlink", "sessions", "SYMLINK", True, False),
        ("extra_unbounded", "receipts", "REGULAR_FILE", False, False),
    ),
)
def test_unexpected_campaign_entry_is_enumerated_and_forces_partial_diagnostics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    injected_failure: str,
    directory_name: str,
    entry_type: str,
    bounded: bool,
    copy_persisted: bool,
) -> None:
    (
        _operator_namespace,
        manifest,
        run_directory,
        capture_calls,
        sv05_calls,
        _receipt_raws,
        _session_raws,
        error,
    ) = _exercise_campaign_failure(
        tmp_path,
        monkeypatch,
        injected_failure=injected_failure,
    )
    assert manifest["stage"] == "campaign_post_capture_revalidation"
    assert "campaign_post_capture_revalidation" in str(error)
    assert manifest["diagnostics_complete"] is False
    assert manifest["status"] == (
        "PARTIAL_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    )
    assert capture_calls == ["capture-1"]
    assert sv05_calls == []
    inventory = manifest["artifacts"]["unexpected_entries"][directory_name]
    assert inventory["inventory_complete"] is True
    assert inventory["unexpected_entry_count_at_least"] == 1
    assert len(inventory["entries"]) == 1
    entry = inventory["entries"][0]
    assert entry["entry_type"] == entry_type
    assert entry["source_observation"]["available"] is True
    assert entry["source_observation"]["bounded"] is bounded
    assert entry["copy"]["persisted"] is copy_persisted
    assert any(
        row["stage"]
        == f"campaign_failure_unexpected_inventory:{directory_name}"
        for row in manifest["secondary_errors"]
    )
    assert manifest["verification_authoritative"] is False
    assert not (run_directory / "verification.json").exists()


def test_unexpected_inventory_scan_is_bounded_and_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (
        operator,
        manifest,
        _run_directory,
        capture_calls,
        sv05_calls,
        _receipt_raws,
        _session_raws,
        _error,
    ) = _exercise_campaign_failure(
        tmp_path,
        monkeypatch,
        injected_failure="extra_many",
    )
    inventory = manifest["artifacts"]["unexpected_entries"]["receipts"]
    assert len(inventory["entries"]) == operator[
        "MAX_UNEXPECTED_CAMPAIGN_ENTRIES"
    ]
    assert inventory["entry_limit"] == operator[
        "MAX_UNEXPECTED_CAMPAIGN_ENTRIES"
    ]
    assert inventory["inventory_complete"] is False
    assert inventory["unexpected_entry_count_at_least"] == (
        operator["MAX_UNEXPECTED_CAMPAIGN_ENTRIES"] + 1
    )
    assert manifest["diagnostics_complete"] is False
    assert manifest["status"] == (
        "PARTIAL_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    )
    assert capture_calls == ["capture-1"]
    assert sv05_calls == []


@pytest.mark.parametrize(
    ("injected_failure", "artifact_group", "tampered_raw"),
    (
        ("final_state_receipt_drift", "final_receipts", TAMPERED_RECEIPT),
        ("final_state_session_drift", "session_audits", TAMPERED_SESSION),
    ),
)
def test_final_state_callback_drift_is_rejected_by_final_artifact_check(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    injected_failure: str,
    artifact_group: str,
    tampered_raw: bytes,
) -> None:
    (
        _operator_namespace,
        manifest,
        run_directory,
        capture_calls,
        sv05_calls,
        _receipt_raws,
        _session_raws,
        error,
    ) = _exercise_campaign_failure(
        tmp_path,
        monkeypatch,
        injected_failure=injected_failure,
    )
    assert manifest["stage"] == "campaign_final_artifact_revalidation"
    assert "campaign_final_artifact_revalidation" in str(error)
    assert capture_calls == ["capture-1", "capture-2", "capture-3"]
    assert len(sv05_calls) == 1
    assert manifest["diagnostics_complete"] is True
    assert manifest["status"] == "CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    assert manifest["operator_verification_written"] is True
    assert manifest["verification_authoritative"] is False
    verification = manifest["artifacts"]["verification"]
    assert verification["matches_expected"] is True
    assert verification["source_observation"]["persisted"] is True
    assert verification["expected_copy"]["persisted"] is True
    assert verification["observed_copy"]["persisted"] is True
    first_key = (
        "capture-1" if artifact_group == "final_receipts" else "session-capture-1"
    )
    drifted = manifest["artifacts"][artifact_group][first_key]
    assert drifted["matches_expected"] is False
    assert drifted["source_observation"]["sha256"] == hashlib.sha256(
        tampered_raw
    ).hexdigest()
    assert (run_directory / "verification.json").exists()


@pytest.mark.parametrize(
    ("injected_failure", "expected_stage", "message", "verification_expected"),
    (
        (
            "sv05_verifier",
            "campaign_sv05_aggregation",
            "synthetic SV05 verifier failure",
            False,
        ),
        (
            "verification_persistence",
            "campaign_verification_persistence",
            "synthetic verification persistence failure",
            True,
        ),
    ),
)
def test_sv05_and_verification_persistence_failures_have_campaign_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    injected_failure: str,
    expected_stage: str,
    message: str,
    verification_expected: bool,
) -> None:
    (
        _operator_namespace,
        manifest,
        run_directory,
        capture_calls,
        sv05_calls,
        _receipt_raws,
        _session_raws,
        error,
    ) = _exercise_campaign_failure(
        tmp_path,
        monkeypatch,
        injected_failure=injected_failure,
    )
    _assert_common_campaign_manifest(manifest)
    assert manifest["diagnostics_complete"] is (not verification_expected)
    assert manifest["status"] == (
        "PARTIAL_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
        if verification_expected
        else "CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
    )
    assert manifest["stage"] == expected_stage
    assert expected_stage in str(error)
    assert message in manifest["original_error"]["message"]
    assert capture_calls == ["capture-1", "capture-2", "capture-3"]
    assert len(sv05_calls) == 1
    assert all(
        record["matches_expected"] is True
        and record["expected_copy"]["persisted"] is True
        and record["observed_copy"]["persisted"] is True
        for group in ("final_receipts", "session_audits")
        for record in manifest["artifacts"][group].values()
    )
    verification = manifest["artifacts"]["verification"]
    assert verification["source_observation"]["available"] is False
    assert verification["source_observation"]["persisted"] is False
    assert verification["observed_copy"]["available"] is False
    assert verification["observed_copy"]["persisted"] is False
    assert verification["expected_copy"]["available"] is verification_expected
    assert verification["expected_copy"]["persisted"] is verification_expected
    assert (
        verification["expected_copy"]["sha256"] is not None
    ) is verification_expected
    if verification_expected:
        assert any(
            row["stage"] == "campaign_failure_observed_copy:verification"
            for row in manifest["secondary_errors"]
        )
    else:
        assert manifest["secondary_errors"] == []
    assert not (run_directory / "verification.json").exists()
