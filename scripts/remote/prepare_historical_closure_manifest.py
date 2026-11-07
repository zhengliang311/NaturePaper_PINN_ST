#!/usr/bin/env python3
"""Assign the fixed closure evaluation to explicitly admitted physical slots.

This writes a manifest only. It never probes a host, installs an environment,
reads scientific outcomes, submits a task, or replaces an existing manifest.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path, PurePosixPath
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from merge_t1_historical_closure_evaluation import (
    COUNT, NUMERIC, OLD_SOURCE, ROLE, SCOPE, THREADS, event_identity, validate_manifest,
)

CONFIG = "configs/physics/t1_historical_closure_independent_evaluation_design.json"
RUNNER = "scripts/remote/run_t1_historical_closure_evaluation.py"
OLD_RUN = "/home/erzhu419/NaturePaper_PINN_ST_runs/t1_competing_2e0ef42_r1"
OLD_PARENT = "/home/erzhu419/NaturePaper_PINN_ST_runs/t1_competing_2e0ef42_stage/parent-exit.json"
REQUIRED_CHECKS = ("source", "runtime", "scipy", "blas_single_thread", "entry_imports")
COLLECTION_FILES = ("preflight.json", "host-completion.json", "0-process.json", "1-process.json",
                    "constructor-results/constructor-summary.json", "independent-analysis/independent-summary.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def absolute(value, label):
    path = PurePosixPath(value)
    require(path.is_absolute() and ".." not in path.parts and str(path) != "/", label + " must be an explicit absolute server path")
    return path


def cpus(values, label):
    require(isinstance(values, list) and all(type(v) is int and v >= 0 for v in values), label + " must list physical CPU IDs")
    require(len(values) == len(set(values)), label + " contains duplicate CPU slots")
    return values


def admitted_nodes(plan, commit, load):
    require(isinstance(plan["nodes"], list) and bool(plan["nodes"]), "explicit admitted node list required")
    nodes, common = {}, None
    for item in plan["nodes"]:
        node = item["node"]
        require(node in {"node001", "node002", "node003", "node004", "node005", "node006", "node007", "gpu1", "gpu2", "311linux"},
                "unknown or excluded node")
        require(node not in nodes, "duplicate node allocation")
        profile = load(item["profile_path"])
        admission = load(item["admission_receipt_path"])
        expected = profile["expected_runtime"]
        require(profile["design_path"] == CONFIG, "runtime profile belongs to another design")
        require(admission["node"] == node and admission["source_commit"] == commit and admission["dirty"] is False
                and admission["admitted"] is True and admission["scientific_result"] is False
                and admission["new_traffic_solutions"] == 0, "current source/runtime admission not supplied")
        require(all(admission["checks"].get(key) is True for key in REQUIRED_CHECKS), "a required readiness check failed")
        require(admission["runtime"] == expected and expected["system"] == "Linux"
                and expected["thread_environment"] == THREADS, "actual admission and declared runtime differ")
        physical = cpus(profile["physical_cpu_ids"], node + " physical CPUs")
        require(bool(physical) and admission["physical_cpu_ids"] == physical, "current physical-core evidence differs")
        assigned = cpus(item["event_cpus"], node + " assigned CPUs")
        require(set(assigned) <= set(physical), "assigned CPU not in the admitted physical-core list")
        source = absolute(item["source_root"], "source root")
        runtime_path = PurePosixPath(item["runtime_profile"])
        require(not runtime_path.is_absolute() and ".." not in runtime_path.parts
                and runtime_path.parts[:2] == ("configs", "environments"), "runtime profile must be inside the staged source")
        readiness = absolute(item["readiness_path"], "server readiness receipt")
        require(admission["source_root"] == str(source)
                and admission["python_executable"] == expected["python_executable"]
                and admission["runtime_profile"] == str(runtime_path), "readiness belongs to another deployment")
        batch_path = item["batch_path"]
        require(isinstance(batch_path, str) and bool(batch_path)
                and all(PurePosixPath(p).is_absolute() for p in batch_path.split(":")),
                "explicit server command PATH required")
        numeric = {key: expected[key] for key in NUMERIC}
        if common is None:
            common = numeric
        require(numeric == common, "provided admissions have different numerical runtime; no implicit pooling")
        nodes[node] = {**item, "source_root": str(source), "runtime_profile": str(runtime_path),
                       "readiness_path": str(readiness), "expected_runtime": deepcopy(expected),
                       "physical_cpu_ids": physical, "event_cpus": assigned}
    return nodes, common


def build_manifest(plan, commit, batch_base_path, config, load=read_json, batch_id=None):
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit), "fixed full source commit required")
    require(config["scope"] == SCOPE and config["sampling"]["event_count"] == COUNT, "fixed 400-event design required")
    base = absolute(batch_base_path, "HPC batch root")
    nodes, numeric = admitted_nodes(plan, commit, load)
    side_plan = plan["sides"]
    require(side_plan["node"] == "gpu2" and "gpu2" in nodes, "the shared new side task must use admitted GPU2")
    side_node = nodes["gpu2"]
    side_cpu = cpus([side_plan["cpu"]], "side CPU")[0]
    require(side_cpu in side_node["physical_cpu_ids"] and side_cpu not in side_node["event_cpus"],
            "side CPU must be admitted and reserved from concurrent event work")
    side_root = absolute(side_plan["output_root"], "GPU2 batch root")
    require(side_root.name == base.name, "HPC and GPU2 batch roots must have the same batch stem")
    for node in nodes.values():
        source = PurePosixPath(node["source_root"])
        output = side_root if node["node"] == "gpu2" else base
        require(source != output and source not in output.parents and output not in source.parents,
                "source and result roots must be separate")
    slots = [(name, cpu) for name, node in nodes.items() for cpu in node["event_cpus"]]
    require(bool(slots), "no event worker slots explicitly assigned")
    token = uuid.uuid4().hex if batch_id is None else batch_id
    require(isinstance(token, str) and bool(token) and all(c.isalnum() or c in "-_" for c in token), "invalid batch attempt identifier")

    def entry(node_name, cpu, mode, index=None):
        node = nodes[node_name]
        source = PurePosixPath(node["source_root"])
        root = side_root if node_name == "gpu2" else base
        name = f"CLOSURE_Q3_{index:04d}" if mode == "event" else "SHARED_SIDES"
        branch = "events" if mode == "event" else "sides"
        run = root / branch / name
        receipt = root / "receipts" / name
        collected = side_root / "collected" / node_name / branch / name
        collected_parent = side_root / "collected" / node_name / "receipts" / name / "parent-exit.json"
        if mode == "sides":
            collected, collected_parent = run, receipt / "parent-exit.json"
        run_id, allocation = f"closure-{token}-{name}", f"closure-allocation-{token}-{name}"
        profile = str(source / node["runtime_profile"])
        argv = ["taskset", "-c", str(cpu), node["expected_runtime"]["python_executable"], "-B", str(source / RUNNER),
                "--config", str(source / CONFIG), "--runtime-profile", profile, "--output-dir", str(run),
                "--source-commit", commit, "--run-id", run_id, "--allocation-id", allocation,
                "--mode", mode, "--cpu", str(cpu), "--supervise", "--parent-receipt-dir", str(receipt)]
        if mode == "event":
            argv += ["--event-index", str(index)]
        result = {"mode": mode, "role": ROLE, "source_commit": commit, "node": node_name, "cpu": cpu,
                  "run_id": run_id, "allocation_id": allocation, "source_root": str(source), "cwd": str(source),
                  "python_executable": node["expected_runtime"]["python_executable"], "runtime_profile": node["runtime_profile"],
                  "runtime_profile_relative": node["runtime_profile"], "expected_runtime": {**deepcopy(node["expected_runtime"]), "cpu_affinity": [cpu]},
                  "readiness_path": node["readiness_path"],
                  "readiness_local_path": str(Path(node["admission_receipt_path"]).resolve()), "batch_path": node["batch_path"],
                  "run_dir": str(run), "origin_run_dir": str(run), "collected_run_dir": str(collected),
                  "parent_receipt_dir": str(receipt), "parent_exit_path": str(receipt / "parent-exit.json"),
                  "origin_parent_exit_path": str(receipt / "parent-exit.json"), "collected_parent_exit_path": str(collected_parent),
                  "argv": argv, "environment": dict(THREADS), "scientific_auto_retry": 0}
        if mode == "event":
            result.update(event_identity(index), record_stream_id=f"OBS_627201_{index:04d}")
        return result

    events = [entry(*slots[index % len(slots)], "event", index) for index in range(COUNT)]
    pools = []
    for name, node in nodes.items():
        if not node["event_cpus"]:
            continue
        root = side_root if name == "gpu2" else base
        pool_slots = []
        for cpu in node["event_cpus"]:
            assigned = [row for row in events if row["node"] == name and row["cpu"] == cpu]
            if assigned:
                pool_slots.append({"cpu": cpu, "event_ids": [row["event_id"] for row in assigned],
                                   "event_indices": [row["event_index"] for row in assigned]})
        if not pool_slots:
            continue
        pools.append({"node": name, "source_root": node["source_root"], "cwd": node["source_root"],
            "python_executable": node["expected_runtime"]["python_executable"], "environment": dict(THREADS),
            "runtime_profile": node["runtime_profile"], "batch_path": node["batch_path"],
            "pool_output_dir": str(root / "pools" / name), "manifest_path": str(root / "manifest.json"),
            "readiness_path": node["readiness_path"], "readiness_local_path": str(Path(node["admission_receipt_path"]).resolve()),
            "slots": pool_slots, "concurrency": len(pool_slots),
            "slot_rule": "SERIAL_WITHIN_EACH_ASSIGNED_CPU_NO_REASSIGNMENT_OR_RETRY"})
    manifest = {"scope": SCOPE, "role": ROLE, "source_commit": commit, "batch_id": token, "config": CONFIG,
        "batch_base_path": str(base), "gpu2_batch_base_path": str(side_root),
        "status": "PREPARED_FROM_PROVIDED_ADMISSIONS_NOT_SUBMITTED", "scientific_result": False,
        "new_traffic_solutions": 0, "current_resource_and_readiness_check_required_at_dispatch": True,
        "environment_equivalence": {"status": "EXPLICITLY_ADMITTED_FOR_THIS_BATCH", "numeric_runtime": numeric,
            "basis": "PROVIDED_CURRENT_SOURCE_AND_RUNTIME_ADMISSION_RECEIPTS_NOT_INFERRED_FROM_VERSION_STRINGS_ALONE"},
        "events": events, "sides": entry("gpu2", side_cpu, "sides"), "node_pools": pools,
        "old_sides": {"source_commit": OLD_SOURCE, "run_dir": OLD_RUN, "parent_exit_path": OLD_PARENT},
        "collection": {"destination_node": "gpu2", "preserve_original_node_identity": True,
            "run_relative_files": list(COLLECTION_FILES), "event_scientific_file": "independent-analysis/scientific-event.json",
            "sides_scientific_file": "independent-analysis/scientific-sides.json", "separate_parent_receipt": "parent-exit.json",
            "copy_curves_full_readouts_or_checkpoints": False},
        "sampling_unit": "WHOLE_MOTHER_EVENT_BOTH_ARMS_AND_BOTH_LOAD_FACTORS",
        "mother_event_count": COUNT, "maximum_new_continuous_solutions": 802,
        "node_event_counts": dict(Counter(row["node"] for row in events))}
    validate_manifest(manifest, config, commit)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allocation-plan", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--batch-base-path", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = build_manifest(read_json(args.allocation_plan), args.source_commit, args.batch_base_path, read_json(ROOT / CONFIG))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(json.dumps({"status": manifest["status"], "event_count": COUNT, "node_event_counts": manifest["node_event_counts"],
                      "event_worker_slots": sum(row["concurrency"] for row in manifest["node_pools"]),
                      "side_node": "gpu2", "side_cpu": manifest["sides"]["cpu"], "submitted": False}))


if __name__ == "__main__":
    main()
