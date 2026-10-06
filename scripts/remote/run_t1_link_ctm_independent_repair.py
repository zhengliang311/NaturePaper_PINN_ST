#!/usr/bin/env python3
"""Read the six preserved CTM arrays after the NumPy-bool summary failure."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

from run_t1_signal_reference_attempt import (
    REPO, CTM_COMPARISON_DESIGN, _process_evidence, _utc_now, runtime, source, write,
)

CONSTRUCTED_COMMIT = "6519b05d1552be43c3491b32e49e0e221f97a59b"


def recovered_manifest(config, run_log, original_traffic):
    """Restore only grid identities supported by the completed original log."""
    arms = {}
    for arm in config["arms"]:
        arm_id = arm["arm_id"]
        grids = []
        for grid in config["grids"]:
            marker = f"{arm_id} {grid['grid_id']} EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT"
            if sum(marker in line for line in run_log.splitlines()) != 1:
                raise ValueError("the original six-grid completion log is incomplete")
            filename = f"{arm_id}_{grid['grid_id']}.npz"
            if not (original_traffic / filename).is_file():
                raise ValueError("a completed original grid array is absent")
            grids.append({"grid_id": grid["grid_id"], "npz_filename": filename,
                          "complete": True, "completion_basis": "ORIGINAL_LOG_PENDING_INDEPENDENT_ARRAY_CHECK"})
        arms[arm_id] = {"grid_results": grids}
    return {"scope": config["scope"], "source_commit": CONSTRUCTED_COMMIT, "arms": arms,
            "reconstructed_metadata_only": True, "original_traffic_dir": str(original_traffic),
            "original_constructor_actual_exit_code": 1, "constructor_diagnostics_recovered": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime-profile", "config", "constructed-run-dir", "origin-run-dir",
                 "coverage-readout-dir", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("the preserved CTM readout is server-only")
    config, profile_path = args.config.resolve(), args.runtime_profile.resolve()
    original, output = args.constructed_run_dir.resolve(), args.output_dir.resolve()
    origin, coverage = args.origin_run_dir.resolve(), args.coverage_readout_dir.resolve()
    if output.is_relative_to(REPO) or output.is_relative_to(original):
        raise ValueError("recovery requires a new directory outside the source and original attempt")
    expected = json.loads(profile_path.read_text(encoding="utf-8"))["expected_runtime"]
    keys = list(expected["thread_environment"])
    output.mkdir(parents=True, exist_ok=False)
    allocation = "pinned-cpu-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    observed, source_pre = runtime(keys), source()
    mismatch = {k: {"expected": expected.get(k), "actual": observed.get(k)}
                for k in set(expected) | set(observed) if expected.get(k) != observed.get(k)}
    admitted = not mismatch and source_pre["commit"] == args.source_commit and not source_pre["dirty"] and config == CTM_COMPARISON_DESIGN
    common = {"run_id": "t1-link-ctm-repair-" + uuid.uuid4().hex, "allocation_id": allocation,
              "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "constructed_run_dir": str(original),
              "traffic_evolution_executed": False, "scientific_config": str(config),
              "evidence_scope": "PRESERVED_SIX_CTM_ARRAYS_INDEPENDENT_READOUT_ONLY"}
    write(output / "preflight.json", {**common, "runtime": observed, "runtime_mismatch": mismatch,
                                      "source": source_pre, "admitted_for_this_independent_repair": admitted})
    record, independent, failure, inputs = None, None, None, {}
    try:
        if not admitted:
            raise ValueError("independent recovery failed current environment/source admission")
        prior = json.loads((original / "host-completion.json").read_text(encoding="utf-8"))
        preflight = json.loads((original / "preflight.json").read_text(encoding="utf-8"))
        stderr = (original / "stderr.log").read_text(encoding="utf-8")
        traffic = original / "traffic-results"
        if (prior["source"]["commit"] != CONSTRUCTED_COMMIT or prior["actual_child_exit_code"] != 1
                or preflight["admitted_for_this_t1_attempt"] is not True
                or preflight["runtime"] != observed
                or "TypeError: Object of type bool is not JSON serializable" not in stderr
                or (traffic / "independent-process.json").exists()):
            raise ValueError("recovery is restricted to the preserved summary serialization failure")
        design = json.loads(config.read_text(encoding="utf-8"))
        manifest = recovered_manifest(design, (traffic / "run.log").read_text(encoding="utf-8"), traffic)
        manifest_path = output / "recovered-simulation-summary.json"
        write(manifest_path, manifest)
        inputs = {"runtime_profile": profile_path, "comparison_design": config,
                  "original_preflight": original / "preflight.json", "original_completion": original / "host-completion.json",
                  "original_error": original / "stderr.log", "original_log": traffic / "run.log",
                  "recovered_manifest": manifest_path, "boundary_summary": origin / "run-summary.json",
                  "boundary_evidence": origin / "boundary-evidence.json",
                  "coverage_completion": coverage / "host-completion.json",
                  "coverage_independent_summary": coverage / "independent-summary.json"}
        inputs.update({arm + "_" + grid["grid_id"]: traffic / grid["npz_filename"]
                       for arm, row in manifest["arms"].items() for grid in row["grid_results"]})
        record = _process_evidence(
            arguments=[sys.executable, "-B", str(REPO / "scripts/analyze_t1_signalized_link_ctm_comparison.py"),
                       "--run-dir", str(traffic), "--config", str(config), "--origin-run-dir", str(origin),
                       "--coverage-readout-dir", str(coverage), "--simulation-summary", str(manifest_path),
                       "--output-dir", str(output)], cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "independent-stdout.log", stderr_path=output / "independent-stderr.log",
            metadata_path=output / "independent-process.json", process_role="PRESERVED_SIX_CTM_ARRAYS_INDEPENDENT_READOUT",
            input_paths=inputs, input_root=Path(os.path.commonpath([str(p.parent) for p in inputs.values()])),
            output_paths={"readout": output / "independent-readout.json", "summary": output / "independent-summary.json"})
        if (output / "independent-summary.json").is_file():
            independent = json.loads((output / "independent-summary.json").read_text(encoding="utf-8"))
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        post, source_post = runtime(keys), source()
        child = independent["environment"] if independent is not None else {}
        matches = bool(child) and all((child["analysis_allocation_id"] == allocation,
            child["ppid"] == os.getpid(), child["hostname"] == observed["hostname"],
            child["machine"] == observed["machine"], child["kernel_release"] == observed["kernel"],
            child["python_executable"] == observed["python_executable"], child["python"].split()[0] == observed["python_version"],
            child["numpy"] == observed["numpy_version"], child["numpy_module_file"] == observed["numpy_file"],
            child["cpu_affinity"] == observed["cpu_affinity"], child["thread_environment"] == observed["thread_environment"]))
        exit_code = record["exit_code"] if record is not None else None
        inputs_unchanged = record is not None and record["input_state_before"] == record["input_state_after"]
        unchanged = post == observed and source_post == source_pre
        completed = exit_code == 0 and failure is None and matches and unchanged and inputs_unchanged and independent["all_six_cells_analyzed"]
        write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": post,
            "source": source_post, "runtime_and_source_unchanged": unchanged,
            "child_runtime_and_allocation_match": matches, "allocation_id_after": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "recorded_inputs_unchanged": inputs_unchanged, "actual_child_exit_code": exit_code,
            "process_record_failure": failure, "status": "COMPLETED" if completed else "FAILED_OR_INCOMPLETE",
            "scientific_status": independent["scientific_status"] if independent is not None else "NOT_READ",
            "input_paths": {k: str(p) for k, p in inputs.items()}})
    return 0 if completed else exit_code if exit_code not in (0, None) else 3


if __name__ == "__main__":
    raise SystemExit(main())
