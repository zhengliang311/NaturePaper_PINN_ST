from __future__ import annotations

import copy
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import compute_trusted_run_common_v03 as common
from scripts.remote import verify_compute_trusted_run_v03 as verifier
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    sha256_bytes,
)

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/compute_trusted_launcher_contract_v0.3.json"


def _contract() -> dict[str, Any]:
    contract, _ = common.load_contract(CONTRACT_PATH)
    return contract


def _environment() -> dict[str, str]:
    return {
        "BLIS_NUM_THREADS": "1",
        "CUBLAS_WORKSPACE_CONFIG": ":4096:8",
        "CUDA_VISIBLE_DEVICES": "",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "MKL_DYNAMIC": "FALSE",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "OMP_DYNAMIC": "FALSE",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "PYTHONHASHSEED": "12345",
        "TZ": "UTC",
        "VECLIB_MAXIMUM_THREADS": "1",
    }


def _spec() -> dict[str, Any]:
    return {
        "environment": _environment(),
        "host_alias": "synthetic-host",
        "profile": "STRICT_CPU_REF",
        "results": {
            "forbid_undeclared_outputs": True,
            "required_relative_paths": ["metrics/result.json"],
        },
        "run_id": "synthetic-run",
        "scheduler_job_id": None,
        "schema_version": common.SPEC_SCHEMA,
        "source_commit": "a" * 40,
        "workload": {
            "argv": ["--synthetic-canary"],
            "cwd_relative_path": ".",
            "entrypoint_relative_path": "tests/fixtures/compute_v03_synthetic_canary.py",
            "kind": "PYTHON_RUNPY_MAIN",
            "timeout_seconds": 30,
        },
        "workload_id": "synthetic-workload",
    }


def _challenge(spec_raw: bytes) -> dict[str, Any]:
    return {
        "challenge_id": "synthetic-challenge",
        "issued_at_utc": "2026-08-29T00:00:00Z",
        "nonce_hex": "b" * 64,
        "schema_version": common.CHALLENGE_SCHEMA,
        "source_commit": "a" * 40,
        "workload_spec_sha256": sha256_bytes(spec_raw),
    }


def test_contract_keeps_descendants_and_scientific_inputs_fail_closed() -> None:
    contract = _contract()
    assert contract["process_binding"]["descendant_process_os_closure"] == (
        "UNIMPLEMENTED_FAIL_CLOSED"
    )
    assert set(contract["scientific_input_binding"].values()) == {"UNIMPLEMENTED_FAIL_CLOSED"}
    weakened = copy.deepcopy(contract)
    weakened["process_binding"]["descendant_process_os_closure"] = "PROC_POLL"
    with pytest.raises(ComputeAuditError, match="descendant-process"):
        common.validate_contract(weakened)


def test_spec_and_external_challenge_bind_exact_raw_bytes() -> None:
    contract = _contract()
    spec_raw = canonical_json_bytes(_spec())
    spec = common.load_spec(spec_raw, contract)
    challenge_raw = canonical_json_bytes(_challenge(spec_raw))
    common.load_challenge(challenge_raw, spec=spec, spec_raw=spec_raw)
    altered = spec_raw.replace(b"synthetic-run", b"synthetic-ruN", 1)
    altered_spec = common.load_spec(altered, contract)
    with pytest.raises(ComputeAuditError, match="does not bind"):
        common.load_challenge(challenge_raw, spec=altered_spec, spec_raw=altered)


def test_spec_rejects_shell_and_uncontrolled_numeric_environment() -> None:
    contract = _contract()
    shell = _spec()
    shell["workload"]["kind"] = "SHELL"
    with pytest.raises(ComputeAuditError, match="unsupported workload kind"):
        common.load_spec(canonical_json_bytes(shell), contract)
    threaded = _spec()
    threaded["environment"]["OMP_NUM_THREADS"] = "8"
    with pytest.raises(ComputeAuditError, match="OMP_NUM_THREADS"):
        common.load_spec(canonical_json_bytes(threaded), contract)
    locale_missing = _spec()
    del locale_missing["environment"]["LC_ALL"]
    with pytest.raises(ComputeAuditError, match="allowlist"):
        common.load_spec(canonical_json_bytes(locale_missing), contract)


def test_event_chain_replays_and_detects_raw_tampering(tmp_path: Path) -> None:
    request_raw = canonical_json_bytes({"synthetic": True})
    event_path = tmp_path / "events.jsonl"
    with event_path.open("xb") as handle:
        writer = common.EventChainWriter(handle, sha256_bytes(request_raw))
        for event_type in _contract()["event_chain"]["strict_sequence"]:
            writer.emit(event_type, {"synthetic": True})
    raw = event_path.read_bytes()
    events = common.replay_event_chain(
        raw,
        request_raw=request_raw,
        expected_types=_contract()["event_chain"]["strict_sequence"],
    )
    assert len(events) == 7
    altered = raw.replace(b"SUPERVISOR_HELLO", b"SUPERVISOR_HELLX", 1)
    with pytest.raises(ComputeAuditError):
        common.replay_event_chain(
            altered,
            request_raw=request_raw,
            expected_types=_contract()["event_chain"]["strict_sequence"],
        )


def test_complete_result_manifest_replays_original_bytes_and_rejects_change(
    tmp_path: Path,
) -> None:
    spec = _spec()
    spec_raw = canonical_json_bytes(spec)
    output = tmp_path / "output"
    raw_copy = tmp_path / "raw-copy"
    (output / "metrics").mkdir(parents=True)
    (output / "metrics/result.json").write_bytes(b'{"value":1}\n')
    _, manifest_raw = common.capture_result_manifest(
        output_root=output,
        raw_copy_root=raw_copy,
        spec=spec,
        spec_raw_sha256=sha256_bytes(spec_raw),
    )
    common.replay_result_manifest(
        manifest_raw=manifest_raw,
        raw_copy_root=raw_copy,
        spec=spec,
        spec_raw_sha256=sha256_bytes(spec_raw),
    )
    (raw_copy / "metrics/result.json").write_bytes(b'{"value":2}\n')
    with pytest.raises(ComputeAuditError, match="raw replay hash"):
        common.replay_result_manifest(
            manifest_raw=manifest_raw,
            raw_copy_root=raw_copy,
            spec=spec,
            spec_raw_sha256=sha256_bytes(spec_raw),
        )


def test_git_blob_and_tree_raw_replay() -> None:
    raw = b"synthetic scientific canary\n"
    object_id = common.git_blob_id(raw, object_format="sha1")
    tree_raw = f"100644 blob {object_id}\ttests/fixtures/canary.py\0".encode()
    records = common.parse_git_tree(tree_raw, object_format="sha1")
    assert records["tests/fixtures/canary.py"]["object_id"] == object_id
    with pytest.raises(ComputeAuditError, match="malformed"):
        common.parse_git_tree(tree_raw.replace(b" blob ", b" blobx "), object_format="sha1")


def test_formal_reasons_can_never_omit_unimplemented_closures() -> None:
    reasons, remaining = verifier._formal_reason_codes(
        linux_proc=True,
        outcome={
            "formal_linux_procfs_observation": True,
            "process_material_captured": True,
            "timed_out": False,
        },
        result_event={"exit_code": 0, "live_thread_set_changed": False},
        receipt_reasons={
            "PYTHONHASHSEED_PRELAUNCH_ATTESTATION_UNAVAILABLE",
            "TRUSTED_LAUNCHER_ATTESTATION_UNAVAILABLE",
        },
        allowed_environment_reasons={
            "PYTHONHASHSEED_PRELAUNCH_ATTESTATION_UNAVAILABLE",
            "TRUSTED_LAUNCHER_ATTESTATION_UNAVAILABLE",
        },
        observed_environment=_environment(),
        specified_environment=_environment(),
    )
    assert remaining == []
    assert reasons == [
        "DESCENDANT_PROCESS_OS_CLOSURE_UNIMPLEMENTED",
        "SCIENTIFIC_INPUT_CONSUMPTION_BINDING_UNIMPLEMENTED",
    ]


@pytest.mark.parametrize(
    "script",
    [
        "compute_trusted_launcher_v03.py",
        "compute_trusted_supervisor_v03.py",
        "verify_compute_trusted_run_v03.py",
    ],
)
def test_v03_cli_help_smoke(script: str) -> None:
    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts/remote" / script), "--help"],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
