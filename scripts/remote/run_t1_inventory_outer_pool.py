#!/usr/bin/env python3
"""Launch the fixed whole-event allocation for one server, without retries."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import signal
import subprocess

REPO = Path(__file__).resolve().parents[2]
CONFIG = "configs/physics/t1_inventory_outer_evaluation_design.json"
SCOPE = "FIRST_PAPER_INDEPENDENT_INVENTORY_OUTER_EVALUATION"
ROLE = "independent_inventory_evaluation"
NODES = ("node004", "node005", "node006")
PARENT = "scripts/remote/run_t1_inventory_outer_evaluation.py"
TECHNICAL_TIMEOUT_SECONDS = 240


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def write_new(path, document):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(document, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def source_state(root):
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    status = subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True)
    return {"commit": commit, "dirty": bool(status), "status_porcelain": status}


def validated_entries(manifest, node, commit):
    """Accept the fixed event partition, never a resource-dependent subset."""
    if (node not in NODES or manifest["scope"] != SCOPE or manifest["source_commit"] != commit
            or manifest["environment_group"] != "HPC_CPU_20261015_R2"
            or manifest["config"] != CONFIG or Path(manifest["source_root"]).resolve() != REPO):
        raise ValueError("fixed source, configuration, environment group or node differs")
    entries = manifest["entries"]
    if len(entries) != 256:
        raise ValueError("manifest must retain all 256 mother-event identities")
    seen, paths = set(), set()
    for row in entries:
        index = row["event_index"]
        if (type(index) is not int or index not in range(256) or index in seen
                or row["event_id"] != f"OUTER_{index:04d}" or row["role"] != ROLE
                or row["node"] != NODES[index % 3] or row["cpu"] != index // 3
                or row["expected_runtime"]["cpu_affinity"] != [index // 3]
                or row["origin_run_dir"] != row["run_dir"]):
            raise ValueError("event identity, role, fixed node/CPU partition or original path differs")
        seen.add(index)
        run, receipts = Path(row["run_dir"]), Path(row["parent_receipt_dir"])
        if (not run.is_absolute() or not receipts.is_absolute() or run.is_relative_to(REPO)
                or receipts.is_relative_to(REPO) or run.is_relative_to(receipts)
                or receipts.is_relative_to(run) or str(run) in paths or str(receipts) in paths):
            raise ValueError("event and receipt outputs must be distinct, isolated, unique absolute paths")
        paths.update((str(run), str(receipts)))
        profile = Path(row["runtime_profile"])
        if profile.is_absolute() or not (REPO / profile).resolve().is_relative_to(REPO):
            raise ValueError("runtime profile must be relative to the fixed source")
    return sorted((row for row in entries if row["node"] == node), key=lambda row: row["event_index"])


def command_for(manifest, row):
    return ["taskset", "-c", str(row["cpu"]), manifest["python_executable"], "-B", str(REPO / PARENT),
        "--config", str(REPO / manifest["config"]), "--runtime-profile", str(REPO / row["runtime_profile"]),
        "--event-index", str(row["event_index"]), "--cpu", str(row["cpu"]),
        "--source-commit", manifest["source_commit"], "--output-dir", row["run_dir"]]


def stop_own_group(process):
    """Stop only the new session created for this event and reap its real exit."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        return process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return process.wait()


def run_event(manifest, row):
    command = command_for(manifest, row)
    receipt = {key: row[key] for key in ("event_id", "event_index", "role", "node", "cpu", "run_dir")}
    receipt.update(source_commit=manifest["source_commit"], started_at=utc_now(), finished_at=None,
        parent_pid=None, actual_parent_exit_code=None, timed_out=False, command=command,
        status="NOT_STARTED", error=None)
    target = Path(row["parent_receipt_dir"])
    if target.exists():
        return {**receipt, "finished_at": utc_now(), "status": "REFUSED_EXISTING_OUTPUT",
                "error": {"type": "FileExistsError", "message": "parent receipt directory already exists"}}
    target.mkdir(parents=True, exist_ok=False)
    process = None
    try:
        if Path(row["run_dir"]).exists():
            raise FileExistsError("event run directory already exists; not restarted")
        environment = {**os.environ, **row["expected_runtime"]["thread_environment"]}
        with (target / "parent-stdout.log").open("xb") as stdout, (target / "parent-stderr.log").open("xb") as stderr:
            process = subprocess.Popen(command, cwd=REPO, env=environment, stdin=subprocess.DEVNULL,
                stdout=stdout, stderr=stderr, start_new_session=True)
            receipt["parent_pid"] = process.pid
            try:
                receipt["actual_parent_exit_code"] = process.wait(timeout=TECHNICAL_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                receipt["timed_out"] = True
                receipt["actual_parent_exit_code"] = stop_own_group(process)
            receipt["status"] = "TECHNICAL_TIMEOUT" if receipt["timed_out"] else "PARENT_EXITED"
    except Exception as exc:
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc)}
        receipt["status"] = "REFUSED_EXISTING_OUTPUT" if isinstance(exc, FileExistsError) else "LAUNCH_OR_WAIT_FAILED"
        if process is not None:
            receipt["actual_parent_exit_code"] = stop_own_group(process)
    receipt["finished_at"] = utc_now()
    write_new(target / "parent-exit.json", receipt)
    return receipt


def execute_pool(manifest, node, commit):
    if platform.system() != "Linux":
        raise RuntimeError("inventory event pools are server-only")
    entries = validated_entries(manifest, node, commit)
    output = Path(manifest["pool_output_root"]) / node
    if not output.is_absolute() or output.is_relative_to(REPO):
        raise ValueError("pool records require a new isolated external directory")
    output.mkdir(parents=True, exist_ok=False)
    started, before, after, error, results = utc_now(), None, None, None, []
    try:
        before = source_state(REPO)
        if before["commit"] != commit or before["dirty"]:
            raise ValueError("current pool source is not the fixed clean commit")
        if not Path(manifest["python_executable"]).is_file():
            raise ValueError("the fixed interpreter is absent")
        if not (REPO / CONFIG).is_file() or not (REPO / PARENT).is_file():
            raise ValueError("scientific configuration or parent entry is absent")
        available = os.sched_getaffinity(0)
        profiles = {}
        for row in entries:
            expected = row["expected_runtime"]
            if (expected["hostname"] != platform.node() or row["cpu"] not in available
                    or expected["python_executable"] != manifest["python_executable"]
                    or any(expected["thread_environment"].get(key) != "1"
                           for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))
                    or not (REPO / row["runtime_profile"]).is_file()):
                raise ValueError("current host, CPU allocation, dependency or single-thread environment differs")
            name = row["runtime_profile"]
            if name not in profiles:
                profiles[name] = json.loads((REPO / name).read_text(encoding="utf-8"))
            if (profiles[name]["design_path"] != CONFIG
                    or {**profiles[name]["expected_runtime"], "cpu_affinity": [row["cpu"]]} != expected):
                raise ValueError("manifest runtime differs from the fixed per-host parent profile")
        with ThreadPoolExecutor(max_workers=len(entries)) as workers:
            jobs = {workers.submit(run_event, manifest, row): row for row in entries}
            for future in as_completed(jobs):
                row = jobs[future]
                try:
                    results.append(future.result())
                except Exception as exc:
                    results.append({**{k: row[k] for k in ("event_id", "event_index", "role", "node", "cpu", "run_dir")},
                        "status": "RECEIPT_WRITE_FAILED", "actual_parent_exit_code": None, "timed_out": False,
                        "error": {"type": type(exc).__name__, "message": str(exc)}})
        after = source_state(REPO)
        if after != before:
            raise RuntimeError("pool source changed during execution")
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    by_index = {row["event_index"]: row for row in results}
    for row in entries:
        if row["event_index"] not in by_index:
            results.append({**{k: row[k] for k in ("event_id", "event_index", "role", "node", "cpu", "run_dir")},
                "status": "PRE_RUN_REFUSED", "actual_parent_exit_code": None, "timed_out": False})
    results.sort(key=lambda row: row["event_index"])
    exited_zero = (error is None and len(results) == len(entries)
        and all(row["status"] == "PARENT_EXITED" and row["actual_parent_exit_code"] == 0
                and not row["timed_out"] and row["error"] is None for row in results))
    summary = {"scope": SCOPE, "environment_group": manifest["environment_group"], "node": node,
        "source_commit": commit, "source_before": before, "source_after": after,
        "started_at": started, "finished_at": utc_now(), "expected_event_count": len(entries),
        "expected_event_ids": [row["event_id"] for row in entries], "events": results, "error": error,
        "scientific_auto_retry": 0, "technical_parent_timeout_seconds": TECHNICAL_TIMEOUT_SECONDS,
        "all_parent_exits_zero": exited_zero, "scientific_success_evaluated": False,
        "status": "ALL_PARENTS_EXITED_ZERO" if exited_zero else "PARENTS_FAILED_OR_NOT_STARTED"}
    write_new(output / "pool-summary.json", summary)
    return 0 if exited_zero else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--node", choices=NODES, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    return execute_pool(manifest, args.node, args.source_commit)


if __name__ == "__main__":
    raise SystemExit(main())
