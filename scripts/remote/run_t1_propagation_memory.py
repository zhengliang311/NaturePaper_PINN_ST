#!/usr/bin/env python3
"""One admitted CPU allocation for the bounded propagation-memory readout."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

# Remote helpers must precede their insertion of the general scripts directory.
from run_t1_two_signal_supply_loss_reference import child_matches, inputs_unchanged
from run_t1_signal_reference_attempt import REPO, _process_evidence, _utc_now, runtime, source, write

DESIGN = REPO / "configs/physics/t1_propagation_memory_readout_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
ACK = "ACK_SERVER_ONLY_T1_PROPAGATION_MEMORY"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if platform.system() != "Linux" or config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO):
        raise ValueError("fixed propagation readout requires a new external server directory")
    design = json.loads(config.read_text(encoding="utf-8"))
    if REPO / design["runtime_profile"] != PROFILE:
        raise ValueError("current propagation design selects a different runtime")
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    expected = profile["expected_runtime"]
    keys = list(expected["thread_environment"])
    output.mkdir(parents=True, exist_ok=False)
    allocation = "t1-propagation-memory-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    observed, before = runtime(keys), source()
    mismatch = {k: {"expected": expected.get(k), "actual": observed.get(k)}
                for k in set(expected) | set(observed) if expected.get(k) != observed.get(k)}
    admitted = not mismatch and before["commit"] == args.source_commit and not before["dirty"]
    common = {"run_id": "t1-propagation-memory-" + uuid.uuid4().hex, "allocation_id": allocation,
        "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "scientific_config": str(config),
        "runtime_profile": str(profile_path), "evidence_scope": design["scope"], "budget": design["budget"],
        "new_continuous_solutions": 0, "new_ctm_solutions": 0,
        "not_applicable": {"gpu": "NOT_USED", "checkpoint": "NO_TRAINING"}}
    write(output / "preflight.json", {**common, "source": before, "runtime": observed,
        "runtime_mismatch": mismatch, "admitted": admitted})
    constructor, independent = output / "propagation-results", output / "independent-analysis"
    tasks = [
        ("read_t1_propagation_memory.py", ["--output-dir", str(constructor), "--server-execution-ack", ACK],
         constructor / "propagation-summary.json", constructor / "propagation-readout.json"),
        ("analyze_t1_propagation_memory.py", ["--input-dir", str(constructor), "--output-dir", str(independent)],
         independent / "independent-summary.json", independent / "scientific-source-data.json")]
    records, matches, failure = [], [], None
    try:
        if not admitted:
            raise RuntimeError("current source or runtime not admitted")
        duration_config = REPO / design["base_design_path"]
        duration = json.loads(duration_config.read_text(encoding="utf-8"))
        inputs = {"design": config, "runtime_profile": profile_path, "duration_design": duration_config,
                  "two_signal_design": REPO / duration["base_design_path"]}
        for name, origin in design["origins"].items():
            path = Path(origin["run_dir"])
            inputs[name + "_completion"] = path / "host-completion.json"
            inputs[name + "_independent"] = path / "independent-analysis/independent-summary.json"
        baseline = design["origins"]["baseline"]
        inputs["baseline_no_event_boundaries"] = Path(baseline["run_dir"]) / baseline["boundary_file"]
        for index, (script, extra, summary_path, product) in enumerate(tasks):
            if index:
                inputs.update(constructor_summary=constructor / "propagation-summary.json",
                              constructor_readout=constructor / "propagation-readout.json",
                              constructor_predictions=constructor / "predictions.json")
            products = {"summary": summary_path, "readout": product}
            if index == 0:
                products["predictions"] = constructor / "predictions.json"
            record = _process_evidence(arguments=[sys.executable, "-B", str(REPO / "scripts" / script),
                "--config", str(config), "--source-commit", args.source_commit, *extra], cwd=REPO,
                environment=dict(os.environ), evidence_root=output, stdout_path=output / f"{index}-stdout.log",
                stderr_path=output / f"{index}-stderr.log", metadata_path=output / f"{index}-process.json",
                process_role="PROPAGATION_MEMORY_PRESSURE_READOUT" if index == 0 else "INDEPENDENT_MIN_PLUS_PRESSURE_READOUT",
                input_paths=inputs, input_root=Path(os.path.commonpath([str(p.parent) for p in inputs.values()])),
                output_paths=products)
            records.append(record)
            summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
            match = child_matches(summary, observed, allocation, "t1_reference_allocation_id")
            matches.append(match)
            if not (summary and record["exit_code"] == 0 and summary.get("source_commit") == args.source_commit
                    and summary.get("all_requested_checks_passed") is True and summary.get("error") is None
                    and match and inputs_unchanged(record) and runtime(keys) == observed and source() == before):
                raise RuntimeError("incomplete readout or child/input/allocation mismatch")
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, final_source = runtime(keys), source()
    unchanged = (after == observed and final_source == before
                 and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation)
    complete = admitted and failure is None and unchanged and len(records) == 2 and all(matches)
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": final_source, "runtime_and_source_unchanged": unchanged,
        "child_runtime_and_allocation_match": matches,
        "child_inputs_unchanged": [inputs_unchanged(row) for row in records],
        "actual_child_exit_code": records[0]["exit_code"] if records else None,
        "actual_independent_exit_code": records[1]["exit_code"] if len(records) == 2 else None,
        "process_record_failure": failure, "all_requested_checks_passed": complete,
        "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
