#!/usr/bin/env python3
"""Run fixed whole-event allocations once, sequentially on each physical CPU."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "configs/physics/t1_historical_closure_independent_evaluation_design.json"
PARENT = "scripts/remote/run_t1_historical_closure_evaluation.py"
ROLE = "NEW_INDEPENDENT_CONDITIONAL_ACTION_EVALUATION"
THREAD_ENV = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
              "PYTHONNOUSERSITE": "1", "PYTHONHASHSEED": "0"}
NODES = {"node002", "node003", "node006"}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_new(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)


def now():
    return datetime.now(timezone.utc).isoformat()


def source_path(row, field):
    path = PurePosixPath(row[field])
    return str(path if path.is_absolute() else PurePosixPath(row["source_root"]) / path)


def check_command(row, commit):
    """Accept the declared supervisor only, with this whole event's identity."""
    argv = row["argv"]
    expected_prefix = ["taskset", "-c", str(row["cpu"]), row["python_executable"], "-B",
                       str(PurePosixPath(row["source_root"]) / PARENT)]
    if argv[:6] != expected_prefix:
        raise ValueError("allocation must use taskset and the current supervised parent")
    options, i = {}, 6
    while i < len(argv):
        key = argv[i]
        if key in options:
            raise ValueError("duplicate parent option")
        if key == "--supervise":
            options[key], i = True, i + 1
        else:
            if i + 1 == len(argv):
                raise ValueError("parent option lacks its value")
            options[key], i = argv[i + 1], i + 2
    expected = {"--config": str(PurePosixPath(row["source_root"]) / CONFIG),
        "--runtime-profile": source_path(row, "runtime_profile"), "--output-dir": row["run_dir"],
        "--source-commit": commit, "--run-id": row["run_id"], "--allocation-id": row["allocation_id"],
        "--mode": row["mode"], "--cpu": str(row["cpu"]), "--supervise": True,
        "--parent-receipt-dir": row["parent_receipt_dir"]}
    if row["mode"] == "event":
        expected["--event-index"] = str(row["event_index"])
    if options != expected or row["environment"] != THREAD_ENV:
        raise ValueError("parent options or single-thread allocation differ from the fixed row")


def validate_layout(manifest, commit):
    if manifest["source_commit"] != commit or manifest["role"] != ROLE:
        raise ValueError("manifest source or role differs")
    events, pools = manifest["events"], manifest["node_pools"]
    if len(events) != 400 or {p["node"] for p in pools} != NODES or len(pools) != 3:
        raise ValueError("400 mother events and the three declared pools are required")
    by_id = {}
    for row in events:
        index = row["event_index"]
        if (type(index) is not int or not 0 <= index < 400
                or row["event_id"] != f"CLOSURE_Q3_{index:04d}" or row["role"] != ROLE
                or row["mode"] != "event" or row["node"] not in NODES):
            raise ValueError("mother-event identity differs")
        if row["event_id"] in by_id:
            raise ValueError("duplicate mother event")
        by_id[row["event_id"]] = row
    sides = manifest["sides"]
    if sides["mode"] != "sides" or sides["node"] != "gpu2" or sides["role"] != ROLE:
        raise ValueError("shared sides are one separate GPU2 unit, not mother events")
    rows = [*events, sides]
    for key in ("run_id", "allocation_id", "run_dir", "parent_receipt_dir", "parent_exit_path"):
        if len({r[key] for r in rows}) != 401:
            raise ValueError(f"duplicate {key}")
    for row in rows:
        if (row["run_dir"] != row["origin_run_dir"] or row["parent_exit_path"] != row["origin_parent_exit_path"]
                or row["parent_exit_path"] != str(PurePosixPath(row["parent_receipt_dir"]) / "parent-exit.json")
                or row["cwd"] != row["source_root"]):
            raise ValueError("origin allocation paths differ from the supervised row")
        source, run, receipt = (PurePosixPath(row[key]) for key in
                                ("source_root", "run_dir", "parent_receipt_dir"))
        if (not all(p.is_absolute() for p in (source, run, receipt)) or run.is_relative_to(source)
                or receipt.is_relative_to(source) or receipt.is_relative_to(run) or run.is_relative_to(receipt)):
            raise ValueError("source, scientific output and parent receipt must be separate")
        check_command(row, commit)
    assigned = []
    for pool in pools:
        slots = pool["slots"]
        if not slots or len({s["cpu"] for s in slots}) != len(slots):
            raise ValueError("one worker per distinct physical CPU required")
        out = PurePosixPath(pool["pool_output_dir"])
        if not out.is_absolute() or out.is_relative_to(PurePosixPath(pool["source_root"])):
            raise ValueError("pool metadata must be outside source")
        for slot in slots:
            ids, indices = slot["event_ids"], slot["event_indices"]
            if not ids or len(ids) != len(indices) or type(slot["cpu"]) is not int or slot["cpu"] < 0:
                raise ValueError("a CPU slot needs ordered event identities")
            for event_id, index in zip(ids, indices):
                row = by_id.get(event_id)
                if (row is None or row["event_index"] != index or row["node"] != pool["node"]
                        or row["cpu"] != slot["cpu"] or any(row[k] != pool[k] for k in
                           ("source_root", "python_executable"))
                        or source_path(row, "runtime_profile") != source_path(pool, "runtime_profile")):
                    raise ValueError("pool slot splices a different identity or environment")
            assigned.extend(ids)
    if len(assigned) != 400 or len(set(assigned)) != 400 or set(assigned) != set(by_id):
        raise ValueError("pool slots must cover each mother event exactly once")
    return by_id


def check_readiness(pool, receipt, commit, profile):
    if (receipt.get("admitted") is not True or receipt.get("dirty") is not False
            or receipt.get("source_commit") != commit or receipt.get("scientific_result") is not False
            or receipt.get("new_traffic_solutions") != 0 or not receipt.get("checks")
            or not all(value is True for value in receipt["checks"].values())):
        raise ValueError("actual clean-source readiness is missing or failed")
    if any(receipt.get(k) != pool[k] for k in ("node", "source_root", "python_executable", "runtime_profile")):
        raise ValueError("readiness belongs to another deployment")
    cpus = {s["cpu"] for s in pool["slots"]}
    if (receipt["runtime"] != profile["expected_runtime"]
            or receipt["physical_cpu_ids"] != profile["physical_cpu_ids"]
            or not cpus <= set(receipt["physical_cpu_ids"])):
        raise ValueError("declared CPUs or runtime do not match actual readiness")


def receipt_matches(row, receipt, commit):
    expected = {"mode": "event", "role": ROLE, "event_id": row["event_id"],
        "event_index": row["event_index"], "source_commit": commit,
        "run_id": row["run_id"], "allocation_id": row["allocation_id"]}
    return (all(receipt.get(k) == v for k, v in expected.items())
            and receipt.get("status") == "PARENT_EXITED" and receipt.get("actual_parent_exit_code") == 0
            and receipt.get("error") is None and type(receipt.get("parent_pid")) is int)


def run_one(row, commit, pool_output, batch_path):
    record = {k: row[k] for k in ("event_id", "event_index", "node", "cpu", "run_id", "allocation_id")}
    record.update(started_at_utc=now(), supervisor_exit_code=None, actual_parent_exit_code=None,
                  status="NOT_STARTED", error=None, parent_exit_path=row["parent_exit_path"],
                  supported_main_equality_failure=None)
    try:
        if Path(row["run_dir"]).exists() or Path(row["parent_receipt_dir"]).exists():
            raise FileExistsError("existing original output or receipt; no second attempt")
        env = {**os.environ, **row["environment"], "PATH": batch_path}
        prefix = Path(pool_output) / row["event_id"]
        with prefix.with_suffix(".stdout.log").open("xb") as out, prefix.with_suffix(".stderr.log").open("xb") as err:
            # The current --supervise parent owns the bounded lifetime and real-parent receipt.
            result = subprocess.run(row["argv"], cwd=row["cwd"], env=env,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=err, check=False)
        record["supervisor_exit_code"] = result.returncode
        receipt = read_json(row["parent_exit_path"])
        record["actual_parent_exit_code"] = receipt.get("actual_parent_exit_code")
        record["status"] = ("PARENT_COMPLETED" if result.returncode == 0 and receipt_matches(row, receipt, commit)
                            else "FAILED_OR_INCOMPLETE")
        small_path = Path(row["run_dir"]) / "independent-analysis/independent-summary.json"
        if small_path.is_file():
            small = read_json(small_path)
            expected = {"source_commit": commit, "mode": "event", "role": ROLE,
                        "event_id": row["event_id"], "event_index": row["event_index"]}
            if (all(small.get(k) == v for k, v in expected.items())
                    and small.get("environment", {}).get("analysis_allocation_id") == row["allocation_id"]):
                record["supported_main_equality_failure"] = small.get("supported_main_equality_failure")
                if record["supported_main_equality_failure"] is True:
                    record["status"] = "SUPPORTED_MAIN_EQUALITY_FAILURE"
    except Exception as exc:
        record["status"] = "REFUSED_EXISTING_OUTPUT" if isinstance(exc, FileExistsError) else "FAILED_OR_INCOMPLETE"
        record["error"] = {"type": type(exc).__name__, "message": str(exc)}
    record["finished_at_utc"] = now()
    write_new(Path(pool_output) / f"{row['event_id']}-pool-attempt.json", record)
    return record


def run_slot(rows, commit, output, batch_path, stop_path, runner=run_one):
    # Failure consumes that event's one attempt; independent later events are not replacements.
    records = []
    for row in rows:
        if Path(stop_path).exists():
            record = {k: row[k] for k in ("event_id", "event_index", "node", "cpu", "run_id", "allocation_id")}
            record.update(status="NOT_STARTED_SCIENTIFIC_STOP", supervisor_exit_code=None,
                          actual_parent_exit_code=None, stop_path=str(stop_path), finished_at_utc=now())
            write_new(Path(output) / f"{row['event_id']}-pool-attempt.json", record)
        else:
            record = runner(row, commit, output, batch_path)
            if record.get("supported_main_equality_failure") is True:
                record["status"] = "SUPPORTED_MAIN_EQUALITY_FAILURE"
                try:
                    Path(stop_path).mkdir()
                except FileExistsError:
                    pass
                else:
                    write_new(Path(stop_path) / "first-failure.json", {
                        "source_commit": commit, "event_id": row["event_id"], "event_index": row["event_index"],
                        "node": row["node"], "allocation_id": row["allocation_id"], "observed_at_utc": now(),
                        "reason": "INDEPENDENT_SUPPORTED_MAIN_EQUALITY_FAILURE",
                        "independent_summary_path": str(Path(row["run_dir"]) / "independent-analysis/independent-summary.json")})
        records.append(record)
    return records


def run(args):
    manifest = read_json(args.manifest)
    by_id = validate_layout(manifest, args.source_commit)
    pool = next(p for p in manifest["node_pools"] if p["node"] == args.node)
    profile = read_json(source_path(pool, "runtime_profile"))
    check_readiness(pool, read_json(pool["readiness_path"]), args.source_commit, profile)
    cpus = {s["cpu"] for s in pool["slots"]}
    if (platform.system() != "Linux" or str(ROOT) != pool["source_root"]
            or sys.executable != pool["python_executable"] or platform.node() != profile["expected_runtime"]["hostname"]
            or not cpus <= set(os.sched_getaffinity(0)) or str(args.manifest.resolve()) != pool["manifest_path"]):
        raise ValueError("pool must run on its deployed host, interpreter, manifest and allocated CPUs")
    assigned = [by_id[eid] for slot in pool["slots"] for eid in slot["event_ids"]]
    if any(Path(row[key]).exists() for row in assigned for key in ("run_dir", "parent_receipt_dir")):
        raise FileExistsError("at least one original allocation already exists; do not restart this pool")
    output = Path(pool["pool_output_dir"])
    output.mkdir(parents=True, exist_ok=False)
    common = {"node": args.node, "source_commit": args.source_commit, "role": ROLE,
        "scientific_auto_retry": 0, "worker_cpu_ids": sorted(cpus),
        "expected_event_ids": [r["event_id"] for r in sorted(assigned, key=lambda r: r["event_index"])],
        "readiness_path": pool["readiness_path"], "started_at_utc": now(),
        "scientific_stop_path": str(PurePosixPath(manifest["batch_base_path"]) / "STOP_SUPPORTED_MAIN_FAILURE")}
    write_new(output / "pool-start.json", common)
    records = []
    with ThreadPoolExecutor(max_workers=len(pool["slots"])) as workers:
        futures = [workers.submit(run_slot, [by_id[eid] for eid in slot["event_ids"]],
                   args.source_commit, output, pool["batch_path"], common["scientific_stop_path"]) for slot in pool["slots"]]
        for future in futures:
            records.extend(future.result())
    records.sort(key=lambda row: row["event_index"])
    complete = (len(records) == len(assigned) and all(r["status"] == "PARENT_COMPLETED" for r in records))
    write_new(output / "pool-summary.json", {**common, "finished_at_utc": now(), "events": records,
        "status": "COMPLETE" if complete else "PARTIAL", "all_parent_exits_zero": complete,
        "scientific_acceptance": "REQUIRES_SERVER_SIDE_IDENTITY_AND_INDEPENDENT_MERGE"})
    return 0 if complete else 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--node", choices=sorted(NODES), required=True)
    parser.add_argument("--source-commit", required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
