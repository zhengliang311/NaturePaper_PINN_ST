"""Same-process supervisor for a v0.3 urban-traffic/PINN workload.

This module intentionally supports only Python ``runpy`` entrypoints.  A
separate native executable, shell command, container, or scheduler wrapper is
outside the implemented identity model and therefore cannot receive formal
admission from v0.3.
"""

from __future__ import annotations

import argparse
import os
import runpy
import sys
import threading
import time
from pathlib import Path, PurePosixPath
from typing import Any

if __package__:
    from scripts.remote import collect_compute_environment_v02 as env_collector
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from scripts.remote.compute_trusted_run_common_v03 import (
        REQUEST_SCHEMA,
        EventChainWriter,
        capture_result_manifest,
        collect_linux_process_observation,
        load_challenge,
        load_contract,
        load_spec,
    )
else:  # pragma: no cover - direct-path CLI smoke coverage
    import collect_compute_environment_v02 as env_collector
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from compute_trusted_run_common_v03 import (
        REQUEST_SCHEMA,
        EventChainWriter,
        capture_result_manifest,
        collect_linux_process_observation,
        load_challenge,
        load_contract,
        load_spec,
    )


def _sanitized_failure(exc: BaseException) -> dict[str, str]:
    return {
        "error_message_sha256": sha256_bytes(str(exc).encode("utf-8", errors="replace")),
        "error_type": type(exc).__name__,
    }


def _load_request(raw: bytes) -> dict[str, Any]:
    request = load_json_bytes(raw, name="launch request", require_canonical=True)
    expected = {
        "challenge_sha256",
        "contract_sha256",
        "created_monotonic_ns",
        "environment_contract_sha256",
        "implementation_manifest_sha256",
        "launcher_pid",
        "output_root_sha256",
        "repository_root_sha256",
        "schema_version",
        "source_identity",
        "threat_model",
        "workload_spec_sha256",
    }
    if set(request) != expected or request.get("schema_version") != REQUEST_SCHEMA:
        raise ComputeAuditError("launch request schema differs from v0.3")
    return request


def _self_observation() -> dict[str, Any]:
    if sys.platform.startswith("linux") and Path("/proc/self/stat").is_file():
        observation, _ = collect_linux_process_observation(os.getpid())
        return observation
    return {
        "formal_linux_procfs": False,
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "reason_code": "NON_LINUX_DIAGNOSTIC_PROCESS_ADAPTER",
    }


def _wait_for_go(path: Path, *, timeout_seconds: int = 30) -> bytes:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            return path.read_bytes()
        except FileNotFoundError:
            time.sleep(0.02)
    raise ComputeAuditError("parent GO record was not observed before timeout")


def _system_exit_code(value: object) -> int:
    if value is None:
        return 0
    if type(value) is int and 0 <= value <= 255:
        return value
    return 1


def supervise(
    *,
    repo: Path,
    run_dir: Path,
    output_root: Path,
    contract_path: Path,
    spec_path: Path,
    challenge_path: Path,
    request_path: Path,
) -> int:
    contract, contract_raw = load_contract(contract_path)
    spec_raw = spec_path.read_bytes()
    spec = load_spec(spec_raw, contract)
    challenge_raw = challenge_path.read_bytes()
    load_challenge(challenge_raw, spec=spec, spec_raw=spec_raw)
    request_raw = request_path.read_bytes()
    request = _load_request(request_raw)
    env_contract_raw = (run_dir / "environment_contract_v0.2.raw").read_bytes()
    implementation_manifest_raw = (run_dir / "implementation_manifest.json").read_bytes()
    if (
        request["contract_sha256"] != sha256_bytes(contract_raw)
        or request["environment_contract_sha256"] != sha256_bytes(env_contract_raw)
        or request["workload_spec_sha256"] != sha256_bytes(spec_raw)
        or request["challenge_sha256"] != sha256_bytes(challenge_raw)
        or request["implementation_manifest_sha256"] != sha256_bytes(implementation_manifest_raw)
    ):
        raise ComputeAuditError("launch request raw-byte binding mismatch")
    event_descriptor = os.open(
        run_dir / "event_stream.jsonl", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
    )
    with os.fdopen(event_descriptor, "wb") as event_handle:
        chain = EventChainWriter(event_handle, sha256_bytes(request_raw))
        self_observation = _self_observation()
        hello = chain.emit(
            "SUPERVISOR_HELLO",
            {
                "contract_sha256": sha256_bytes(contract_raw),
                "parent_pid": os.getppid(),
                "process_observation": self_observation,
                "request_sha256": sha256_bytes(request_raw),
                "supervisor_pid": os.getpid(),
            },
        )
        ready = {
            "event_sha256": chain.previous_sha256,
            "request_sha256": sha256_bytes(request_raw),
            "schema_version": "COMPUTE_TRUSTED_READY-v0.3",
            "supervisor_pid": os.getpid(),
        }
        write_exclusive(run_dir / "ready.json", canonical_json_bytes(ready))
        go_raw = _wait_for_go(run_dir / "go.json")
        go = load_json_bytes(go_raw, name="parent GO record", require_canonical=True)
        if (
            set(go)
            != {
                "child_pid",
                "observed_monotonic_ns",
                "parent_process_observation_sha256",
                "ready_sha256",
                "request_sha256",
                "schema_version",
            }
            or go.get("schema_version") != "COMPUTE_TRUSTED_GO-v0.3"
            or go.get("child_pid") != os.getpid()
            or go.get("request_sha256") != sha256_bytes(request_raw)
            or go.get("ready_sha256") != sha256_bytes(canonical_json_bytes(ready))
        ):
            raise ComputeAuditError("parent GO record does not bind this supervisor")
        chain.emit(
            "GO_ACCEPTED",
            {
                "go_sha256": sha256_bytes(go_raw),
                "parent_process_observation_sha256": go["parent_process_observation_sha256"],
                "supervisor_pid": os.getpid(),
            },
        )
        context = env_collector.begin_formal_evidence(
            repo=repo,
            profile=spec["profile"],
            host_alias=spec["host_alias"],
            run_id=spec["run_id"],
            workload_id=spec["workload_id"],
            workload_spec_sha256=sha256_bytes(spec_raw),
            preregistered_source_commit=spec["source_commit"],
            scheduler_job_id=spec["scheduler_job_id"],
            contract_path=run_dir / "environment_contract_v0.2.raw",
            configure_numeric_policy=True,
        )
        pre = env_collector.collect_in_process_receipt(context, phase="ENV_PRE")
        pre_raw = canonical_json_bytes(pre)
        write_exclusive(run_dir / "environment_pre_v0.2.json", pre_raw)
        environment = dict(sorted(os.environ.items()))
        chain.emit(
            "ENV_PRE",
            {
                "active_thread_count": threading.active_count(),
                "environment": environment,
                "environment_sha256": sha256_value(environment),
                "receipt_sha256": sha256_bytes(pre_raw),
                "supervisor_pid": os.getpid(),
            },
        )
        workload = spec["workload"]
        entrypoint = repo.joinpath(*PurePosixPath(workload["entrypoint_relative_path"]).parts)
        working_directory = repo.joinpath(*PurePosixPath(workload["cwd_relative_path"]).parts)
        semantic_argv = [workload["entrypoint_relative_path"], *workload["argv"]]
        runtime_argv = [os.fspath(entrypoint), *workload["argv"]]
        chain.emit(
            "WORKLOAD_START",
            {
                "entrypoint_sha256": sha256_bytes(entrypoint.read_bytes()),
                "runtime_argv": runtime_argv,
                "semantic_argv": semantic_argv,
                "semantic_argv_sha256": sha256_value(semantic_argv),
                "supervisor_pid": os.getpid(),
            },
        )
        before_threads = {thread.ident for thread in threading.enumerate()}
        old_argv = sys.argv
        old_cwd = Path.cwd()
        old_path = list(sys.path)
        exit_code = 0
        workload_failure: dict[str, str] | None = None
        try:
            os.chdir(working_directory)
            sys.path.insert(0, os.fspath(repo))
            sys.argv = runtime_argv
            runpy.run_path(os.fspath(entrypoint), run_name="__main__")
        except SystemExit as exc:
            exit_code = _system_exit_code(exc.code)
            if exit_code:
                workload_failure = {
                    "error_message_sha256": sha256_bytes(repr(exc.code).encode("utf-8")),
                    "error_type": "SystemExit",
                }
        except BaseException as exc:  # fail closed while retaining sanitized evidence
            exit_code = 1
            workload_failure = _sanitized_failure(exc)
        finally:
            sys.argv = old_argv
            sys.path[:] = old_path
            os.chdir(old_cwd)
        after_threads = {thread.ident for thread in threading.enumerate()}
        leaked_threads = sorted(item for item in after_threads - before_threads if item is not None)
        if leaked_threads and exit_code == 0:
            exit_code = 1
            workload_failure = {
                "error_message_sha256": sha256_value(leaked_threads),
                "error_type": "LiveThreadSetChanged",
            }
        _, manifest_raw = capture_result_manifest(
            output_root=output_root,
            raw_copy_root=run_dir / "raw_results",
            spec=spec,
            spec_raw_sha256=sha256_bytes(spec_raw),
        )
        write_exclusive(run_dir / "result_manifest.json", manifest_raw)
        chain.emit(
            "RESULT_CAPTURED",
            {
                "exit_code": exit_code,
                "live_thread_set_changed": bool(leaked_threads),
                "result_manifest_sha256": sha256_bytes(manifest_raw),
                "supervisor_pid": os.getpid(),
                "workload_failure": workload_failure,
            },
        )
        post = env_collector.collect_in_process_receipt(
            context,
            phase="ENV_POST",
            result_exit_code=exit_code,
            result_manifest_sha256=sha256_bytes(manifest_raw),
        )
        post_raw = canonical_json_bytes(post)
        write_exclusive(run_dir / "environment_post_v0.2.json", post_raw)
        post_environment = dict(sorted(os.environ.items()))
        chain.emit(
            "ENV_POST",
            {
                "active_thread_count": threading.active_count(),
                "environment": post_environment,
                "environment_sha256": sha256_value(post_environment),
                "receipt_sha256": sha256_bytes(post_raw),
                "supervisor_pid": os.getpid(),
            },
        )
        chain.emit(
            "SUPERVISOR_FINISH",
            {
                "environment_stable": environment == post_environment,
                "exit_code": exit_code,
                "result_manifest_sha256": sha256_bytes(manifest_raw),
                "supervisor_pid": os.getpid(),
            },
        )
        del hello
        return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--challenge", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        return supervise(
            repo=args.repo.resolve(),
            run_dir=args.run_dir.resolve(),
            output_root=args.output_root.resolve(),
            contract_path=args.contract.resolve(),
            spec_path=args.spec.resolve(),
            challenge_path=args.challenge.resolve(),
            request_path=args.request.resolve(),
        )
    except BaseException as exc:
        failure = _sanitized_failure(exc)
        sys.stderr.write(canonical_json_bytes(failure).decode("ascii"))
        return 70


if __name__ == "__main__":
    raise SystemExit(main())
