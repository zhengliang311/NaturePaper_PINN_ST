from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.remote import fh1_finite_cluster_replay_common_v01 as replay_common
from scripts.remote import run_fh1_finite_cluster_power_v01 as runner


def _fixed_argv(tmp_path: Path) -> list[str]:
    return [
        "--repo",
        os.fspath(tmp_path / "repo"),
        "--replay-plan",
        os.fspath(tmp_path / "plan.json"),
        "--expected-replay-plan-sha256",
        "0" * 64,
        "--reference-projection",
        os.fspath(tmp_path / "reference.json"),
        "--output-dir",
        os.fspath(tmp_path / "bundle"),
    ]


def test_public_cli_has_only_the_fixed_replay_surface(tmp_path: Path) -> None:
    options = {
        option
        for action in runner._parser()._actions
        for option in action.option_strings
        if option.startswith("--") and option != "--help"
    }
    assert options == {
        "--repo",
        "--replay-plan",
        "--expected-replay-plan-sha256",
        "--reference-projection",
        "--output-dir",
    }

    with pytest.raises(runner.FH1FixedRunnerError, match="arguments are invalid"):
        runner._parser().parse_args([*_fixed_argv(tmp_path), "--command", "echo unsafe"])


def test_sanitized_error_retains_no_message_or_path() -> None:
    secret = "credential C:/private/research/path must not escape"
    payload = runner._sanitized_error(RuntimeError(secret))
    encoded = json.dumps(payload, sort_keys=True)

    assert secret not in encoded
    assert set(payload) == {
        "error_message_sha256",
        "error_schema_version",
        "error_type",
    }
    assert payload["error_type"] == "RuntimeError"
    assert len(payload["error_message_sha256"]) == 64


def test_child_environment_and_worker_runtime_flags_are_fixed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYTHONPATH", "injected-python-path")
    monkeypatch.setenv("PYTHONHOME", "injected-python-home")
    monkeypatch.setenv("PYTHONINTMAXSTRDIGITS", "0")
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "7")
    monkeypatch.setenv("UNRELATED_SECRET", "must-not-propagate")
    monkeypatch.setenv("SLURM_JOB_ID", "12345")

    child = runner._child_environment()

    assert child[runner._INTERNAL_WORKER_ENVIRONMENT] == "1"
    assert child["SLURM_JOB_ID"] == "12345"
    assert child["PYTHONINTMAXSTRDIGITS"] == "4300"
    assert "PYTHONHOME" not in child
    assert "UNRELATED_SECRET" not in child
    for name, value in replay_common.FIXED_CPU_ENVIRONMENT.items():
        assert child[name] == value

    for name, value in replay_common.FIXED_CPU_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    admitted = SimpleNamespace(
        dont_write_bytecode=True,
        flags=SimpleNamespace(**runner._FIXED_PYTHON_FLAGS),
        get_int_max_str_digits=lambda: 4300,
        platform="linux",
    )
    runner._require_worker_runtime(admitted)

    drifted_flags = dict(runner._FIXED_PYTHON_FLAGS)
    drifted_flags["hash_randomization"] = 1
    drifted = SimpleNamespace(
        dont_write_bytecode=True,
        flags=SimpleNamespace(**drifted_flags),
        get_int_max_str_digits=lambda: 4300,
        platform="linux",
    )
    with pytest.raises(runner.FH1FixedRunnerError, match="startup flags"):
        runner._require_worker_runtime(drifted)

    effective_drifted = SimpleNamespace(
        dont_write_bytecode=True,
        flags=SimpleNamespace(**runner._FIXED_PYTHON_FLAGS),
        get_int_max_str_digits=lambda: 0,
        platform="linux",
    )
    with pytest.raises(runner.FH1FixedRunnerError, match="startup flags"):
        runner._require_worker_runtime(effective_drifted)


def test_parent_uses_fixed_shell_free_child_and_rereads_inputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    plan = tmp_path / "plan.json"
    reference = tmp_path / "reference.json"
    output = tmp_path / "bundle"
    plan_raw = b"plan bytes\n"
    reference_raw = b"reference bytes\n"
    plan_signature = (1, 2, 3)
    reference_signature = (4, 5, 6)
    digest = "0" * 64
    observed: dict[str, object] = {}
    stable_calls: list[tuple[Path, bytes, tuple[int, ...]]] = []

    monkeypatch.setenv("PYTHONHOME", "must-not-propagate")
    monkeypatch.setenv("UNRELATED_SECRET", "must-not-propagate")
    monkeypatch.setattr(
        runner,
        "_load_inputs",
        lambda **_: (
            plan_raw,
            plan_signature,
            {},
            reference_raw,
            reference_signature,
        ),
    )

    def require_stable(
        path: Path,
        *,
        name: str,
        expected_raw: bytes,
        expected_signature: tuple[int, ...],
    ) -> None:
        del name
        stable_calls.append((path, expected_raw, expected_signature))

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        observed["command"] = command
        observed.update(kwargs)
        return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(replay_common, "require_stable_regular_file_v01", require_stable)
    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    monkeypatch.setattr(
        runner,
        "_verify_published_bundle",
        lambda **_: ({}, "a" * 64),
    )

    result = runner.run_fh1_finite_cluster_power_v01(
        repo=repo,
        replay_plan_path=plan,
        expected_replay_plan_sha256=digest,
        reference_path=reference,
        output_dir=output,
    )

    command = observed["command"]
    assert isinstance(command, list)
    assert command[:3] == [
        os.fspath(Path(sys.executable).resolve(strict=True)),
        "-B",
        os.fspath(Path(runner.__file__).resolve(strict=True)),
    ]
    assert observed["shell"] is False
    assert observed["stdin"] is subprocess.DEVNULL
    assert observed["capture_output"] is True
    assert observed["check"] is False
    environment = observed["env"]
    assert isinstance(environment, dict)
    assert environment[runner._INTERNAL_WORKER_ENVIRONMENT] == "1"
    assert "PYTHONHOME" not in environment
    assert "UNRELATED_SECRET" not in environment
    assert environment["PYTHONPYCACHEPREFIX"] == os.fspath(tmp_path / ".bundle.python-cache-v01")
    assert stable_calls == [
        (plan.absolute(), plan_raw, plan_signature),
        (reference.absolute(), reference_raw, reference_signature),
    ]
    assert result == {
        "bundle_manifest_sha256": "a" * 64,
        "schema_version": runner._SUCCESS_SCHEMA_VERSION,
    }


def test_preexisting_output_is_rejected_without_mutation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    output = tmp_path / "historical-bundle"
    output.mkdir()
    marker = output / replay_common.BUNDLE_MANIFEST_FILE_NAME
    marker.write_bytes(b"historical completion marker\n")
    sentinel = output / "sentinel.raw"
    sentinel.write_bytes(b"historical evidence\n")
    before = {path.name: path.read_bytes() for path in output.iterdir()}

    monkeypatch.setattr(
        runner.subprocess,
        "run",
        lambda *args, **kwargs: pytest.fail("child must not start for an existing output"),
    )
    with pytest.raises(runner.FH1FixedRunnerError, match="must not already exist"):
        runner.run_fh1_finite_cluster_power_v01(
            repo=repo,
            replay_plan_path=tmp_path / "plan.json",
            expected_replay_plan_sha256="0" * 64,
            reference_path=tmp_path / "reference.json",
            output_dir=output,
        )

    assert {path.name: path.read_bytes() for path in output.iterdir()} == before


def test_closed_bundle_accepts_only_the_two_empty_clean_status_members(
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "bundle"
    (bundle / "source_pre").mkdir(parents=True)
    (bundle / "source_post").mkdir()
    (bundle / "source_pre" / "status.raw").write_bytes(b"")
    (bundle / "source_post" / "status.raw").write_bytes(b"")
    (bundle / "result.json").write_bytes(b"{}\n")
    relative_paths = (
        "source_pre/status.raw",
        "source_post/status.raw",
        "result.json",
    )

    with pytest.raises(replay_common.ComputeAuditError, match="is empty"):
        replay_common.read_stable_regular_file_v01(
            bundle / "source_pre" / "status.raw",
            name="direct common read",
        )

    assert runner._closed_bundle_bytes(bundle, required_relative_paths=relative_paths) == {
        "source_pre/status.raw": b"",
        "source_post/status.raw": b"",
        "result.json": b"{}\n",
    }


@pytest.mark.parametrize(
    "relative_path",
    ("source_pre/commit.raw", "other/status.raw"),
)
def test_closed_bundle_rejects_other_empty_members(tmp_path: Path, relative_path: str) -> None:
    bundle = tmp_path / "bundle"
    member = bundle.joinpath(*relative_path.split("/"))
    member.parent.mkdir(parents=True)
    member.write_bytes(b"")

    with pytest.raises(replay_common.ComputeAuditError, match="is empty"):
        runner._closed_bundle_bytes(bundle, required_relative_paths=(relative_path,))


def test_closed_bundle_rejects_empty_status_inode_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle = tmp_path / "bundle"
    member = bundle / "source_pre" / "status.raw"
    member.parent.mkdir(parents=True)
    member.write_bytes(b"")
    replacement = tmp_path / "replacement-status.raw"
    replacement.write_bytes(b"")
    real_open = runner.os.open
    member_open_count = 0

    def swap_on_closed_read(path: object, flags: int) -> int:
        nonlocal member_open_count
        if Path(path) == member:
            member_open_count += 1
            if member_open_count == 2:
                return real_open(replacement, flags)
        return real_open(path, flags)

    monkeypatch.setattr(runner.os, "open", swap_on_closed_read)

    with pytest.raises(runner.FH1FixedRunnerError, match="changed before"):
        runner._closed_bundle_bytes(bundle, required_relative_paths=("source_pre/status.raw",))
    assert member_open_count == 2


def test_main_writes_only_the_canonical_success_anchor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsysbinary: pytest.CaptureFixture[bytes],
) -> None:
    anchor = {
        "bundle_manifest_sha256": "a" * 64,
        "schema_version": runner._SUCCESS_SCHEMA_VERSION,
    }
    monkeypatch.delenv(runner._INTERNAL_WORKER_ENVIRONMENT, raising=False)
    monkeypatch.setattr(runner, "run_fh1_finite_cluster_power_v01", lambda **_: anchor)

    assert runner.main(_fixed_argv(tmp_path)) == 0
    captured = capsysbinary.readouterr()
    assert captured.out == runner.canonical_json_bytes(anchor)
    assert captured.err == b""


def test_main_failure_writes_only_a_sanitized_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsysbinary: pytest.CaptureFixture[bytes],
) -> None:
    secret = "credential-and-private-path-must-not-escape"

    def fail(**_: object) -> dict[str, str]:
        raise RuntimeError(secret)

    monkeypatch.delenv(runner._INTERNAL_WORKER_ENVIRONMENT, raising=False)
    monkeypatch.setattr(runner, "run_fh1_finite_cluster_power_v01", fail)

    assert runner.main(_fixed_argv(tmp_path)) == 2
    captured = capsysbinary.readouterr()
    assert captured.out == b""
    assert secret.encode() not in captured.err
    assert set(json.loads(captured.err)) == {
        "error_message_sha256",
        "error_schema_version",
        "error_type",
    }


def test_worker_replay_timing_and_completion_publication_order_are_fixed() -> None:
    worker_source = inspect.getsource(runner._worker_run)
    primary_run = worker_source.index("result = power.run_fh1_finite_cluster_power_lab_v01(")
    replay = worker_source.index(
        "replay_common.replay_fh1_finite_cluster_scientific_artifacts_v01("
    )
    source_post = worker_source.index("source_post = _collect_source_post(")
    workload_end = worker_source.index("workload_end = time.monotonic_ns()")
    receipt = worker_source.index(
        "runner_receipt = replay_common.build_fh1_runner_receipt_from_scientific_replay_v01("
    )
    stage = worker_source.index("replay_common.write_fh1_bundle_payload_exclusive_v01(")
    closed_read = worker_source.index("staged = _closed_bundle_bytes(")
    final_source = worker_source.index("final_source_post = _collect_source_post(")
    equality = worker_source.index("if final_source_post != source_post:")
    completion = worker_source.index("_publish_completion_marker(")

    assert worker_source.count("_collect_source_post(") == 2
    assert primary_run < replay < source_post < workload_end < receipt
    assert receipt < stage < closed_read < final_source < equality < completion
    assert "final live source differs from the bound source evidence" in worker_source
