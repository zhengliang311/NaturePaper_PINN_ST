"""Trusted-parent launcher for reproducible urban-traffic/PINN workloads v0.3."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        sha256_bytes,
        write_exclusive,
    )
    from scripts.remote.compute_trusted_run_common_v03 import (
        OUTCOME_SCHEMA,
        REQUEST_SCHEMA,
        capture_implementation_closure,
        collect_linux_process_observation,
        collect_source_material,
        load_challenge,
        load_contract,
        load_spec,
        parse_nul_argv,
        parse_nul_environment,
        path_is_within,
        write_process_material,
        write_source_material,
    )
else:  # pragma: no cover - direct-path CLI smoke coverage
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        sha256_bytes,
        write_exclusive,
    )
    from compute_trusted_run_common_v03 import (
        OUTCOME_SCHEMA,
        REQUEST_SCHEMA,
        capture_implementation_closure,
        collect_linux_process_observation,
        collect_source_material,
        load_challenge,
        load_contract,
        load_spec,
        parse_nul_argv,
        parse_nul_environment,
        path_is_within,
        write_process_material,
        write_source_material,
    )


def _wait_for_ready(
    path: Path, process: subprocess.Popen[bytes], *, timeout_seconds: int = 30
) -> bytes:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            return path.read_bytes()
        except FileNotFoundError:
            if process.poll() is not None:
                raise ComputeAuditError(
                    "supervisor exited before the parent observation barrier"
                ) from None
            time.sleep(0.02)
    raise ComputeAuditError("supervisor ready barrier timed out")


def _write_stream_target(path: Path) -> tuple[Any, int]:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    return os.fdopen(descriptor, "wb"), descriptor


def _diagnostic_process_observation(
    process: subprocess.Popen[bytes], command: list[str]
) -> dict[str, Any]:
    return {
        "command_sha256": sha256_bytes(canonical_json_bytes(command)),
        "formal_linux_procfs": False,
        "pid": process.pid,
        "ppid": os.getpid(),
        "reason_code": "NON_LINUX_DIAGNOSTIC_PROCESS_ADAPTER",
    }


def _source_same(pre: dict[str, Any], post: dict[str, Any]) -> bool:
    comparable = ("clean", "commit", "object_format", "status_sha256", "tree_sha256")
    return all(pre[key] == post[key] for key in comparable)


def launch(
    *,
    repo: Path,
    contract_path: Path,
    environment_contract_path: Path,
    spec_path: Path,
    challenge_path: Path,
    run_dir: Path,
    output_root: Path,
) -> int:
    repo = repo.resolve()
    contract_path = contract_path.resolve()
    environment_contract_path = environment_contract_path.resolve()
    run_dir = run_dir.resolve()
    output_root = output_root.resolve()
    if not repo.is_dir():
        raise ComputeAuditError("repository path is not a directory")
    if path_is_within(run_dir, repo) or path_is_within(output_root, repo):
        raise ComputeAuditError(
            "formal evidence and workload output roots must be outside the repository"
        )
    if path_is_within(run_dir, output_root) or path_is_within(output_root, run_dir):
        raise ComputeAuditError("evidence and workload output roots must not contain one another")
    run_dir.mkdir(parents=True, exist_ok=False)
    output_root.mkdir(parents=True, exist_ok=False)
    try:
        os.chmod(run_dir, 0o700)
        os.chmod(output_root, 0o700)
    except OSError:
        pass
    contract, contract_raw = load_contract(contract_path)
    spec_raw = spec_path.read_bytes()
    spec = load_spec(spec_raw, contract)
    challenge_raw = challenge_path.read_bytes()
    load_challenge(challenge_raw, spec=spec, spec_raw=spec_raw)
    environment_contract_raw = environment_contract_path.read_bytes()
    if (
        sha256_bytes(environment_contract_raw)
        != contract["environment_evidence"]["contract_sha256"]
    ):
        raise ComputeAuditError("v0.2 environment contract differs from the pinned v0.3 dependency")
    pre_identity, pre_raws = collect_source_material(repo, spec["source_commit"])
    write_source_material(run_dir / "source_pre", pre_raws)
    write_exclusive(run_dir / "contract_v0.3.raw", contract_raw)
    write_exclusive(run_dir / "environment_contract_v0.2.raw", environment_contract_raw)
    write_exclusive(run_dir / "workload_spec.raw", spec_raw)
    write_exclusive(run_dir / "operator_challenge.raw", challenge_raw)
    implementation = capture_implementation_closure(
        repo=repo,
        run_dir=run_dir,
        contract=contract,
        entrypoint=spec["workload"]["entrypoint_relative_path"],
        source_raws=pre_raws,
    )
    implementation_raw = (run_dir / "implementation_manifest.json").read_bytes()
    request = {
        "challenge_sha256": sha256_bytes(challenge_raw),
        "contract_sha256": sha256_bytes(contract_raw),
        "created_monotonic_ns": time.monotonic_ns(),
        "environment_contract_sha256": sha256_bytes(environment_contract_raw),
        "implementation_manifest_sha256": sha256_bytes(implementation_raw),
        "launcher_pid": os.getpid(),
        "output_root_sha256": sha256_bytes((os.fspath(output_root) + "\n").encode("utf-8")),
        "repository_root_sha256": sha256_bytes(pre_raws["top_level.raw"]),
        "schema_version": REQUEST_SCHEMA,
        "source_identity": pre_identity,
        "threat_model": contract["formal_scope"]["threat_model"],
        "workload_spec_sha256": sha256_bytes(spec_raw),
    }
    request_raw = canonical_json_bytes(request)
    request_path = run_dir / "launch_request.json"
    write_exclusive(request_path, request_raw)
    supervisor = repo / "scripts/remote/compute_trusted_supervisor_v03.py"
    command = [
        os.fspath(Path(sys.executable).resolve()),
        os.fspath(supervisor.resolve()),
        "--repo",
        os.fspath(repo),
        "--run-dir",
        os.fspath(run_dir),
        "--output-root",
        os.fspath(output_root),
        "--contract",
        os.fspath(run_dir / "contract_v0.3.raw"),
        "--spec",
        os.fspath(run_dir / "workload_spec.raw"),
        "--challenge",
        os.fspath(run_dir / "operator_challenge.raw"),
        "--request",
        os.fspath(request_path),
    ]
    launch_command = {
        "argv": command,
        "schema_version": "COMPUTE_TRUSTED_SUPERVISOR_COMMAND-v0.3",
        "shell": False,
    }
    write_exclusive(run_dir / "launch_command.json", canonical_json_bytes(launch_command))
    child_environment = dict(spec["environment"])
    child_environment[contract["numeric_prelaunch_environment"]["reserved_output_root_key"]] = (
        os.fspath(output_root)
    )
    non_linux_bootstrap: list[str] = []
    if not sys.platform.startswith("linux"):
        for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
            if key in os.environ and key not in child_environment:
                child_environment[key] = os.environ[key]
                non_linux_bootstrap.append(key)
    write_exclusive(
        run_dir / "declared_child_environment.json",
        canonical_json_bytes(
            {
                "environment": dict(sorted(child_environment.items())),
                "non_linux_bootstrap_keys": non_linux_bootstrap,
                "schema_version": "COMPUTE_TRUSTED_CHILD_ENVIRONMENT-v0.3",
            }
        ),
    )
    stdout_handle, _ = _write_stream_target(run_dir / "workload_stdout.raw")
    stderr_handle, _ = _write_stream_target(run_dir / "workload_stderr.raw")
    process: subprocess.Popen[bytes] | None = None
    timed_out = False
    parent_observation: dict[str, Any] | None = None
    process_material_captured = False
    try:
        process = subprocess.Popen(
            command,
            cwd=repo,
            env=child_environment,
            stdin=subprocess.DEVNULL,
            stdout=stdout_handle,
            stderr=stderr_handle,
            shell=False,
        )
        ready_raw = _wait_for_ready(run_dir / "ready.json", process)
        ready = load_json_bytes(ready_raw, name="supervisor ready record", require_canonical=True)
        if (
            set(ready) != {"event_sha256", "request_sha256", "schema_version", "supervisor_pid"}
            or ready.get("schema_version") != "COMPUTE_TRUSTED_READY-v0.3"
            or ready.get("request_sha256") != sha256_bytes(request_raw)
            or ready.get("supervisor_pid") != process.pid
        ):
            raise ComputeAuditError("supervisor ready record differs from the launched process")
        if sys.platform.startswith("linux") and Path(f"/proc/{process.pid}/stat").is_file():
            parent_observation, process_raws = collect_linux_process_observation(process.pid)
            write_process_material(run_dir / "process_parent_observation", process_raws)
            process_material_captured = True
            if parent_observation["ppid"] != os.getpid():
                raise ComputeAuditError("observed supervisor parent PID differs from the launcher")
            if parse_nul_argv(process_raws["cmdline.raw"]) != command:
                raise ComputeAuditError("observed supervisor command line differs from exact argv")
            if parse_nul_environment(process_raws["environ.raw"]) != child_environment:
                raise ComputeAuditError(
                    "observed supervisor environment differs from the minimal launch environment"
                )
        else:
            parent_observation = _diagnostic_process_observation(process, command)
        observation_raw = canonical_json_bytes(parent_observation)
        write_exclusive(run_dir / "parent_process_observation.json", observation_raw)
        go = {
            "child_pid": process.pid,
            "observed_monotonic_ns": time.monotonic_ns(),
            "parent_process_observation_sha256": sha256_bytes(observation_raw),
            "ready_sha256": sha256_bytes(ready_raw),
            "request_sha256": sha256_bytes(request_raw),
            "schema_version": "COMPUTE_TRUSTED_GO-v0.3",
        }
        write_exclusive(run_dir / "go.json", canonical_json_bytes(go))
        try:
            child_exit_code = process.wait(timeout=spec["workload"]["timeout_seconds"] + 30)
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            child_exit_code = process.wait(timeout=30)
    finally:
        stdout_handle.flush()
        stderr_handle.flush()
        os.fsync(stdout_handle.fileno())
        os.fsync(stderr_handle.fileno())
        stdout_handle.close()
        stderr_handle.close()
    if process is None:
        raise ComputeAuditError("supervisor process was not created")
    post_identity, post_raws = collect_source_material(repo, spec["source_commit"])
    write_source_material(run_dir / "source_post", post_raws)
    stdout_raw = (run_dir / "workload_stdout.raw").read_bytes()
    stderr_raw = (run_dir / "workload_stderr.raw").read_bytes()
    outcome = {
        "child_exit_code": child_exit_code,
        "child_pid": process.pid,
        "completed_monotonic_ns": time.monotonic_ns(),
        "event_stream_present": (run_dir / "event_stream.jsonl").is_file(),
        "formal_linux_procfs_observation": bool(
            parent_observation and parent_observation.get("formal_linux_procfs") is True
        ),
        "implementation_entry_count": len(implementation["entries"]),
        "process_material_captured": process_material_captured,
        "schema_version": OUTCOME_SCHEMA,
        "source_pre_post_equal": _source_same(pre_identity, post_identity),
        "stderr_sha256": sha256_bytes(stderr_raw),
        "stdout_sha256": sha256_bytes(stdout_raw),
        "timed_out": timed_out,
    }
    write_exclusive(run_dir / "launcher_outcome.json", canonical_json_bytes(outcome))
    return child_exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument(
        "--contract",
        type=Path,
        default=Path("configs/environments/compute_trusted_launcher_contract_v0.3.json"),
    )
    parser.add_argument(
        "--environment-contract",
        type=Path,
        default=Path("configs/environments/compute_runtime_contract_v0.2.json"),
    )
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--challenge", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        return launch(
            repo=args.repo,
            contract_path=args.contract,
            environment_contract_path=args.environment_contract,
            spec_path=args.spec,
            challenge_path=args.challenge,
            run_dir=args.run_dir,
            output_root=args.output_root,
        )
    except (ComputeAuditError, OSError, subprocess.SubprocessError) as exc:
        failure = {
            "error_message_sha256": sha256_bytes(str(exc).encode("utf-8", errors="replace")),
            "error_type": type(exc).__name__,
        }
        sys.stderr.write(canonical_json_bytes(failure).decode("ascii"))
        return 70


if __name__ == "__main__":
    raise SystemExit(main())
