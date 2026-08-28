"""Replay a v0.3 trusted local scientific-workload evidence directory."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path, PurePosixPath
from typing import Any

if __package__:
    from scripts.remote import verify_compute_environment_v02 as environment_verifier
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from scripts.remote.compute_trusted_run_common_v03 import (
        OUTCOME_SCHEMA,
        REPORT_SCHEMA,
        REQUEST_SCHEMA,
        load_challenge,
        load_contract,
        load_spec,
        parse_nul_argv,
        parse_nul_environment,
        read_process_material,
        read_source_material,
        replay_event_chain,
        replay_implementation_closure,
        replay_linux_process_observation,
        replay_result_manifest,
        replay_source_material,
    )
else:  # pragma: no cover - direct-path CLI smoke coverage
    import verify_compute_environment_v02 as environment_verifier
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from compute_trusted_run_common_v03 import (
        OUTCOME_SCHEMA,
        REPORT_SCHEMA,
        REQUEST_SCHEMA,
        load_challenge,
        load_contract,
        load_spec,
        parse_nul_argv,
        parse_nul_environment,
        read_process_material,
        read_source_material,
        replay_event_chain,
        replay_implementation_closure,
        replay_linux_process_observation,
        replay_result_manifest,
        replay_source_material,
    )


def _exact(value: object, keys: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise ComputeAuditError(f"{name} has unexpected keys")
    return value


def _load_request(raw: bytes) -> dict[str, Any]:
    request = load_json_bytes(raw, name="launch request", require_canonical=True)
    return _exact(
        request,
        {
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
        },
        name="launch request",
    )


def _event_payloads(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for index, event in enumerate(events):
        payload = event["payload"]
        if type(payload) is not dict:
            raise ComputeAuditError(f"event {index} payload is not an object")
        result.append(payload)
    return result


def _replay_environment_evidence(
    *, pre_raw: bytes, post_raw: bytes, contract_raw: bytes
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    contract = load_json_bytes(
        contract_raw, name="v0.2 environment contract", require_canonical=False
    )
    pair = environment_verifier.verify_pair(
        pre_raw=pre_raw,
        post_raw=post_raw,
        contract=contract,
        contract_raw=contract_raw,
    )
    pre = environment_verifier.verify_receipt(
        pre_raw,
        contract=contract,
        contract_raw=contract_raw,
        expected_phase="ENV_PRE",
    )
    post = environment_verifier.verify_receipt(
        post_raw,
        contract=contract,
        contract_raw=contract_raw,
        expected_phase="ENV_POST",
    )
    return pre, post, pair


def _formal_reason_codes(
    *,
    linux_proc: bool,
    outcome: dict[str, Any],
    result_event: dict[str, Any],
    receipt_reasons: set[str],
    allowed_environment_reasons: set[str],
    observed_environment: dict[str, str],
    specified_environment: dict[str, str],
) -> tuple[list[str], list[str]]:
    """Return unconditional and runtime formal blockers.

    Keeping this decision separate makes the two unimplemented scientific
    closures impossible to omit accidentally during report construction.
    """

    reason_codes = [
        "DESCENDANT_PROCESS_OS_CLOSURE_UNIMPLEMENTED",
        "SCIENTIFIC_INPUT_CONSUMPTION_BINDING_UNIMPLEMENTED",
    ]
    if not linux_proc or outcome.get("formal_linux_procfs_observation") is not True:
        reason_codes.append("FORMAL_LINUX_PROCFS_IDENTITY_UNAVAILABLE")
    if outcome.get("process_material_captured") is not True:
        reason_codes.append("PARENT_RAW_PROCESS_MATERIAL_UNAVAILABLE")
    if outcome.get("timed_out") is not False:
        reason_codes.append("WORKLOAD_TIMEOUT")
    if result_event.get("exit_code") != 0:
        reason_codes.append("WORKLOAD_EXIT_CODE_NOT_ZERO")
    if result_event.get("live_thread_set_changed") is not False:
        reason_codes.append("WORKLOAD_LIVE_THREAD_SET_CHANGED")
    remaining_environment_reasons = sorted(receipt_reasons - allowed_environment_reasons)
    reason_codes.extend(f"ENVIRONMENT_{reason}" for reason in remaining_environment_reasons)
    if "TRUSTED_LAUNCHER_ATTESTATION_UNAVAILABLE" in receipt_reasons and not linux_proc:
        reason_codes.append("TRUSTED_LAUNCHER_REASON_NOT_CLOSED")
    if "PYTHONHASHSEED_PRELAUNCH_ATTESTATION_UNAVAILABLE" in receipt_reasons:
        if observed_environment.get("PYTHONHASHSEED") != specified_environment.get(
            "PYTHONHASHSEED"
        ):
            reason_codes.append("PYTHONHASHSEED_PRELAUNCH_REASON_NOT_CLOSED")
    return sorted(set(reason_codes)), remaining_environment_reasons


def verify_run(
    *,
    run_dir: Path,
    repo: Path,
    authoritative_contract_path: Path,
    authoritative_environment_contract_path: Path,
) -> dict[str, Any]:
    run_dir = run_dir.resolve()
    repo = repo.resolve()
    authoritative_contract, authoritative_contract_raw = load_contract(
        authoritative_contract_path.resolve()
    )
    captured_contract_raw = (run_dir / "contract_v0.3.raw").read_bytes()
    if captured_contract_raw != authoritative_contract_raw:
        raise ComputeAuditError("captured v0.3 contract differs from verifier authority")
    contract = authoritative_contract
    spec_raw = (run_dir / "workload_spec.raw").read_bytes()
    spec = load_spec(spec_raw, contract)
    challenge_raw = (run_dir / "operator_challenge.raw").read_bytes()
    challenge = load_challenge(challenge_raw, spec=spec, spec_raw=spec_raw)
    request_raw = (run_dir / "launch_request.json").read_bytes()
    request = _load_request(request_raw)
    if request["schema_version"] != REQUEST_SCHEMA:
        raise ComputeAuditError("unexpected launch request schema")
    captured_environment_contract_raw = (run_dir / "environment_contract_v0.2.raw").read_bytes()
    authoritative_environment_contract_raw = (
        authoritative_environment_contract_path.resolve().read_bytes()
    )
    if captured_environment_contract_raw != authoritative_environment_contract_raw:
        raise ComputeAuditError("captured v0.2 contract differs from verifier authority")
    implementation_manifest_raw = (run_dir / "implementation_manifest.json").read_bytes()
    if (
        request["contract_sha256"] != sha256_bytes(captured_contract_raw)
        or request["environment_contract_sha256"] != sha256_bytes(captured_environment_contract_raw)
        or request["environment_contract_sha256"]
        != contract["environment_evidence"]["contract_sha256"]
        or request["workload_spec_sha256"] != sha256_bytes(spec_raw)
        or request["challenge_sha256"] != sha256_bytes(challenge_raw)
        or request["implementation_manifest_sha256"] != sha256_bytes(implementation_manifest_raw)
        or request["threat_model"] != contract["formal_scope"]["threat_model"]
    ):
        raise ComputeAuditError("launch request does not bind all authoritative raw inputs")
    pre_source_raws = read_source_material(run_dir / "source_pre")
    post_source_raws = read_source_material(run_dir / "source_post")
    pre_source = replay_source_material(pre_source_raws, expected_commit=spec["source_commit"])
    post_source = replay_source_material(post_source_raws, expected_commit=spec["source_commit"])
    if pre_source != request["source_identity"] or post_source != pre_source:
        raise ComputeAuditError("source identity changed across the supervised workload")
    if request["repository_root_sha256"] != sha256_bytes(pre_source_raws["top_level.raw"]):
        raise ComputeAuditError("launch request repository-root binding mismatch")
    if Path(pre_source["top_level"]).resolve() != repo:
        raise ComputeAuditError("verifier repository differs from the raw source top level")
    replay_implementation_closure(
        run_dir=run_dir,
        manifest_raw=implementation_manifest_raw,
        contract=contract,
        entrypoint=spec["workload"]["entrypoint_relative_path"],
        tree_raw=pre_source_raws["tree.raw"],
    )
    implementation_root = run_dir / "implementation_raw"
    captured_contract_from_git = (
        implementation_root / "configs/environments/compute_trusted_launcher_contract_v0.3.json"
    ).read_bytes()
    captured_environment_contract_from_git = (
        implementation_root / "configs/environments/compute_runtime_contract_v0.2.json"
    ).read_bytes()
    if captured_contract_from_git != captured_contract_raw:
        raise ComputeAuditError("runtime v0.3 contract differs from its tracked Git blob")
    if captured_environment_contract_from_git != captured_environment_contract_raw:
        raise ComputeAuditError("runtime v0.2 contract differs from its tracked Git blob")
    launch_command = load_json_bytes(
        (run_dir / "launch_command.json").read_bytes(),
        name="supervisor command",
        require_canonical=True,
    )
    _exact(launch_command, {"argv", "schema_version", "shell"}, name="supervisor command")
    if (
        launch_command["schema_version"] != "COMPUTE_TRUSTED_SUPERVISOR_COMMAND-v0.3"
        or launch_command["shell"] is not False
        or type(launch_command["argv"]) is not list
        or not all(type(value) is str for value in launch_command["argv"])
    ):
        raise ComputeAuditError("supervisor command semantics are invalid")
    command_argv = launch_command["argv"]
    expected_flags = [
        "--repo",
        "--run-dir",
        "--output-root",
        "--contract",
        "--spec",
        "--challenge",
        "--request",
    ]
    if len(command_argv) != 16 or command_argv[2::2] != expected_flags:
        raise ComputeAuditError("supervisor command flag order differs from v0.3")
    command_values = dict(zip(expected_flags, command_argv[3::2], strict=True))
    expected_paths = {
        "--repo": repo,
        "--run-dir": run_dir,
        "--contract": run_dir / "contract_v0.3.raw",
        "--spec": run_dir / "workload_spec.raw",
        "--challenge": run_dir / "operator_challenge.raw",
        "--request": run_dir / "launch_request.json",
    }
    if (
        Path(command_argv[1]).resolve()
        != (repo / "scripts/remote/compute_trusted_supervisor_v03.py").resolve()
    ):
        raise ComputeAuditError("supervisor command does not execute the tracked supervisor")
    for flag, expected_path in expected_paths.items():
        if Path(command_values[flag]).resolve() != expected_path.resolve():
            raise ComputeAuditError(f"supervisor command path differs for {flag}")
    output_root = Path(command_values["--output-root"]).resolve()
    if request["output_root_sha256"] != sha256_bytes((str(output_root) + "\n").encode("utf-8")):
        raise ComputeAuditError("launch request output-root binding mismatch")
    declared_environment_raw = (run_dir / "declared_child_environment.json").read_bytes()
    declared_environment = load_json_bytes(
        declared_environment_raw, name="declared child environment", require_canonical=True
    )
    _exact(
        declared_environment,
        {"environment", "non_linux_bootstrap_keys", "schema_version"},
        name="declared child environment",
    )
    if declared_environment["schema_version"] != "COMPUTE_TRUSTED_CHILD_ENVIRONMENT-v0.3":
        raise ComputeAuditError("unexpected declared child-environment schema")
    parent_observation_raw = (run_dir / "parent_process_observation.json").read_bytes()
    parent_observation = load_json_bytes(
        parent_observation_raw, name="parent process observation", require_canonical=True
    )
    linux_proc = parent_observation.get("formal_linux_procfs") is True
    if linux_proc:
        process_raws = read_process_material(run_dir / "process_parent_observation")
        replayed_process = replay_linux_process_observation(
            process_raws, expected_pid=parent_observation.get("pid")
        )
        if replayed_process != parent_observation:
            raise ComputeAuditError("parent process observation differs from raw Linux proc replay")
        if parse_nul_argv(process_raws["cmdline.raw"]) != launch_command["argv"]:
            raise ComputeAuditError("raw Linux command line differs from launch argv")
        if (
            parse_nul_environment(process_raws["environ.raw"])
            != declared_environment["environment"]
        ):
            raise ComputeAuditError(
                "raw Linux environment differs from the declared minimal environment"
            )
    event_raw = (run_dir / "event_stream.jsonl").read_bytes()
    events = replay_event_chain(
        event_raw,
        request_raw=request_raw,
        expected_types=contract["event_chain"]["strict_sequence"],
    )
    payloads = _event_payloads(events)
    hello, go_event, pre_event, start_event, result_event, post_event, finish_event = payloads
    child_pid = parent_observation.get("pid")
    if (
        hello.get("request_sha256") != sha256_bytes(request_raw)
        or hello.get("contract_sha256") != sha256_bytes(captured_contract_raw)
        or hello.get("supervisor_pid") != child_pid
        or hello.get("parent_pid") != request["launcher_pid"]
    ):
        raise ComputeAuditError("supervisor HELLO does not bind the launch request and parent")
    if linux_proc and hello.get("process_observation") != parent_observation:
        raise ComputeAuditError("child and parent Linux process observations differ")
    go_raw = (run_dir / "go.json").read_bytes()
    go = load_json_bytes(go_raw, name="parent GO record", require_canonical=True)
    _exact(
        go,
        {
            "child_pid",
            "observed_monotonic_ns",
            "parent_process_observation_sha256",
            "ready_sha256",
            "request_sha256",
            "schema_version",
        },
        name="parent GO record",
    )
    ready_raw = (run_dir / "ready.json").read_bytes()
    ready = load_json_bytes(ready_raw, name="supervisor ready record", require_canonical=True)
    _exact(
        ready,
        {"event_sha256", "request_sha256", "schema_version", "supervisor_pid"},
        name="supervisor ready record",
    )
    first_event_raw = event_raw.splitlines(keepends=True)[0]
    if (
        ready.get("schema_version") != "COMPUTE_TRUSTED_READY-v0.3"
        or ready.get("supervisor_pid") != child_pid
        or ready.get("request_sha256") != sha256_bytes(request_raw)
        or ready.get("event_sha256") != sha256_bytes(first_event_raw)
        or go.get("schema_version") != "COMPUTE_TRUSTED_GO-v0.3"
        or go.get("child_pid") != child_pid
        or go.get("request_sha256") != sha256_bytes(request_raw)
        or go.get("ready_sha256") != sha256_bytes(ready_raw)
        or go.get("parent_process_observation_sha256") != sha256_bytes(parent_observation_raw)
        or go_event.get("go_sha256") != sha256_bytes(go_raw)
        or go_event.get("parent_process_observation_sha256") != sha256_bytes(parent_observation_raw)
    ):
        raise ComputeAuditError("parent GO barrier replay failed")
    for value, name in (
        (request.get("created_monotonic_ns"), "request monotonic time"),
        (go.get("observed_monotonic_ns"), "GO observation monotonic time"),
    ):
        if type(value) is not int or value < 0:
            raise ComputeAuditError(f"{name} must be a non-negative integer")
    if not (
        request["created_monotonic_ns"]
        < events[0]["monotonic_ns"]
        < go["observed_monotonic_ns"]
        < events[1]["monotonic_ns"]
    ):
        raise ComputeAuditError(
            "request, HELLO, parent observation, and GO monotonic order differs"
        )
    environment = declared_environment["environment"]
    if (
        pre_event.get("environment") != environment
        or pre_event.get("environment_sha256") != sha256_value(environment)
        or post_event.get("environment") != environment
        or post_event.get("environment_sha256") != sha256_value(environment)
        or finish_event.get("environment_stable") is not True
    ):
        raise ComputeAuditError(
            "supervisor ENV_PRE/POST differs from the declared prelaunch environment"
        )
    if any(payload.get("supervisor_pid") != child_pid for payload in payloads):
        raise ComputeAuditError("one or more supervisor events changed process PID")
    entrypoint_relative = spec["workload"]["entrypoint_relative_path"]
    entrypoint_raw = (
        run_dir / "implementation_raw" / Path(*PurePosixPath(entrypoint_relative).parts)
    ).read_bytes()
    semantic_argv = [entrypoint_relative, *spec["workload"]["argv"]]
    if (
        start_event.get("semantic_argv") != semantic_argv
        or start_event.get("semantic_argv_sha256") != sha256_value(semantic_argv)
        or start_event.get("entrypoint_sha256") != sha256_bytes(entrypoint_raw)
        or type(start_event.get("runtime_argv")) is not list
        or start_event["runtime_argv"][1:] != spec["workload"]["argv"]
    ):
        raise ComputeAuditError(
            "workload entrypoint or argv semantics differ from the raw specification"
        )
    manifest_raw = (run_dir / "result_manifest.json").read_bytes()
    replay_result_manifest(
        manifest_raw=manifest_raw,
        raw_copy_root=run_dir / "raw_results",
        spec=spec,
        spec_raw_sha256=sha256_bytes(spec_raw),
    )
    manifest_sha256 = sha256_bytes(manifest_raw)
    if (
        result_event.get("result_manifest_sha256") != manifest_sha256
        or finish_event.get("result_manifest_sha256") != manifest_sha256
        or finish_event.get("exit_code") != result_event.get("exit_code")
    ):
        raise ComputeAuditError("result manifest or exit status differs across events")
    pre_raw = (run_dir / "environment_pre_v0.2.json").read_bytes()
    post_raw = (run_dir / "environment_post_v0.2.json").read_bytes()
    pre_receipt, post_receipt, environment_pair = _replay_environment_evidence(
        pre_raw=pre_raw,
        post_raw=post_raw,
        contract_raw=captured_environment_contract_raw,
    )
    if (
        pre_event.get("receipt_sha256") != sha256_bytes(pre_raw)
        or post_event.get("receipt_sha256") != sha256_bytes(post_raw)
        or environment_pair["internal_consistency"] is not True
        or pre_receipt["process_binding"]["context_pid"] != child_pid
        or post_receipt["process_binding"]["context_pid"] != child_pid
        or pre_receipt["process_binding"]["collector_pid"] != child_pid
        or post_receipt["process_binding"]["collector_pid"] != child_pid
        or pre_receipt["process_binding"]["workload_spec_sha256"] != sha256_bytes(spec_raw)
        or (
            linux_proc
            and pre_receipt["stable_identity"]["python_runtime"]["executable_sha256"]
            != parent_observation["executable_sha256"]
        )
        or post_receipt["workload_result"]["result_manifest_sha256"] != manifest_sha256
        or post_receipt["workload_result"]["exit_code"] != result_event.get("exit_code")
    ):
        raise ComputeAuditError("raw ENV_PRE/POST replay does not bind this supervised workload")
    if not (
        events[1]["monotonic_ns"]
        < pre_receipt["process_binding"]["monotonic_ns"]
        < events[2]["monotonic_ns"]
        < events[3]["monotonic_ns"]
        < events[4]["monotonic_ns"]
        < post_receipt["process_binding"]["monotonic_ns"]
        < events[5]["monotonic_ns"]
        < events[6]["monotonic_ns"]
    ):
        raise ComputeAuditError("ENV_PRE/workload/ENV_POST monotonic nesting differs")
    outcome_raw = (run_dir / "launcher_outcome.json").read_bytes()
    outcome = load_json_bytes(outcome_raw, name="launcher outcome", require_canonical=True)
    _exact(
        outcome,
        {
            "child_exit_code",
            "child_pid",
            "completed_monotonic_ns",
            "event_stream_present",
            "formal_linux_procfs_observation",
            "implementation_entry_count",
            "process_material_captured",
            "schema_version",
            "source_pre_post_equal",
            "stderr_sha256",
            "stdout_sha256",
            "timed_out",
        },
        name="launcher outcome",
    )
    if (
        outcome.get("schema_version") != OUTCOME_SCHEMA
        or outcome.get("child_pid") != child_pid
        or outcome.get("child_exit_code") != result_event.get("exit_code")
        or outcome.get("stdout_sha256")
        != sha256_bytes((run_dir / "workload_stdout.raw").read_bytes())
        or outcome.get("stderr_sha256")
        != sha256_bytes((run_dir / "workload_stderr.raw").read_bytes())
        or outcome.get("source_pre_post_equal") is not True
        or outcome.get("event_stream_present") is not True
        or outcome.get("completed_monotonic_ns") <= events[-1]["monotonic_ns"]
    ):
        raise ComputeAuditError("launcher outcome differs from replayed raw materials")
    implemented_evidence_replay_complete = True
    # A same-PID runpy wrapper does not prove that the workload avoided fork,
    # multiprocessing, subprocess, or short-lived native descendants.  A
    # complete OS-level cgroup/PID-namespace closure is not implemented.
    # Likewise, v0.3 has no tracer-level proof that preregistered scientific
    # inputs, method configuration, seeds, or checkpoints were the bytes
    # actually consumed.  Both omissions are unconditional formal blockers.
    launcher_replay_complete = False
    allowed_environment_reasons = set(
        contract["environment_evidence"]["formal_reason_codes_closed_by_launcher"]
    )
    receipt_reasons = set(pre_receipt["profile_assessment"]["reason_codes"]) | set(
        post_receipt["profile_assessment"]["reason_codes"]
    )
    reason_codes, remaining_environment_reasons = _formal_reason_codes(
        linux_proc=linux_proc,
        outcome=outcome,
        result_event=result_event,
        receipt_reasons=receipt_reasons,
        allowed_environment_reasons=allowed_environment_reasons,
        observed_environment=environment,
        specified_environment=spec["environment"],
    )
    report: dict[str, Any] = {
        "challenge_id": challenge["challenge_id"],
        "environment_pair_internal_consistency": environment_pair["internal_consistency"],
        "environment_remaining_reason_codes": remaining_environment_reasons,
        "formal_admission": launcher_replay_complete and not reason_codes,
        "implemented_evidence_replay_complete": implemented_evidence_replay_complete,
        "launcher_replay_complete": launcher_replay_complete,
        "reason_codes": reason_codes,
        "result_artifact_manifest_sha256": manifest_sha256,
        "result_artifact_replay_complete": True,
        "run_id": spec["run_id"],
        "schema_version": REPORT_SCHEMA,
        "source_commit": spec["source_commit"],
        "threat_model": contract["formal_scope"]["threat_model"],
        "workload_id": spec["workload_id"],
        "workload_spec_sha256": sha256_bytes(spec_raw),
    }
    report["report_sha256"] = sha256_value(report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, required=True)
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
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = verify_run(
            run_dir=args.run_dir,
            repo=args.repo,
            authoritative_contract_path=args.contract,
            authoritative_environment_contract_path=args.environment_contract,
        )
    except (ComputeAuditError, OSError, ValueError) as exc:
        failure = {
            "error_message_sha256": sha256_bytes(str(exc).encode("utf-8", errors="replace")),
            "error_type": type(exc).__name__,
        }
        sys.stderr.write(canonical_json_bytes(failure).decode("ascii"))
        return 2
    raw = canonical_json_bytes(report)
    if args.output is None:
        sys.stdout.buffer.write(raw)
    else:
        write_exclusive(args.output, raw)
        sys.stdout.write(f"{report['report_sha256']}\n")
    return 0 if report["formal_admission"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
