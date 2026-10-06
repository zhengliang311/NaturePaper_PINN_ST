#!/usr/bin/env python3
"""Current server allocation for algebraic target bounds from a completed pair."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

from run_t1_two_signal_supply_loss_reference import child_matches, inputs_unchanged
from run_t1_signal_reference_attempt import REPO, _process_evidence, _utc_now, runtime, source, write

DESIGN = REPO / "configs/physics/t1_observation_target_bounds_development_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if platform.system() != "Linux" or config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO):
        raise ValueError("this algebraic readout requires the fixed server design and a new external directory")
    design = json.loads(config.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    original = Path(design["origin"]["run_dir"])
    if output.is_relative_to(original):
        raise ValueError("the completed pair must remain unchanged")
    output.mkdir(parents=True, exist_ok=False)
    allocation = "pinned-cpu-bounds-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    keys = list(profile["expected_runtime"]["thread_environment"])
    observed, initial_source = runtime(keys), source()
    expected = profile["expected_runtime"]
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = not mismatch and initial_source["commit"] == args.source_commit and not initial_source["dirty"]
    common = {"run_id": "t1-target-bounds-" + uuid.uuid4().hex, "allocation_id": allocation,
              "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "scientific_config": str(config),
              "runtime_profile": str(profile_path), "evidence_scope": design["scope"],
              "new_traffic_solutions": 0, "completed_pair_reanalyzed": False,
              "not_applicable": {"gpu": "NOT_USED", "checkpoint": "NO_TRAINING", "traffic_solver": "NOT_INVOKED"}}
    write(output / "preflight.json", {**common, "source": initial_source, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    records, summaries, matches, failure = [], [], [], None
    try:
        if not admitted:
            raise ValueError("current source or runtime is not admitted")
        old_receipt = original / "host-completion.json"
        prior = json.loads(old_receipt.read_text(encoding="utf-8"))
        if (prior["status"] != "COMPLETED" or prior["source"]["commit"] != design["origin"]["source_commit"]
                or prior["actual_child_exit_code"] != 0 or prior["actual_independent_exit_code"] != 0
                or prior["continuous_witness_established"] is not True or prior["all_requested_checks_passed"] is not True):
            raise ValueError("the supplied pair lacks its actual completed witness readout")
        input_path = original / design["origin"]["source_data_relative_path"]
        inputs = {"design": config, "runtime_profile": profile_path,
                  "completed_pair_receipt": old_receipt, "pair_scientific_source_data": input_path}
        root = Path(os.path.commonpath([str(path.parent) for path in inputs.values()]))
        commands = [
            ("run_t1_observation_target_bounds.py", ["--output-dir", str(output / "algebraic-results")],
             output / "algebraic-results/summary.json", "t1_reference_allocation_id", "PAIR_TARGET_ALGEBRA"),
            ("analyze_t1_observation_target_bounds.py", ["--bounds-path", str(output / "algebraic-results/bounds-source-data.json"),
             "--output-path", str(output / "independent-summary.json")], output / "independent-summary.json",
             "analysis_allocation_id", "INDEPENDENT_PAIR_TARGET_ALGEBRA")]
        for index, (script, extra, summary_path, allocation_key, role) in enumerate(commands):
            if index:
                inputs = {**inputs, "derived_bounds": output / "algebraic-results/bounds-source-data.json"}
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script), "--config", str(config),
                           "--input-path", str(input_path), "--source-commit", args.source_commit, *extra],
                cwd=REPO, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / f"{index}-stdout.log", stderr_path=output / f"{index}-stderr.log",
                metadata_path=output / f"{index}-process.json", process_role=role,
                input_paths=inputs, input_root=root, output_paths={"summary": summary_path})
            records.append(record)
            summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
            summaries.append(summary)
            match = child_matches(summary, observed, allocation, allocation_key)
            matches.append(match)
            if (record["exit_code"] != 0 or not inputs_unchanged(record) or not match or summary is None
                    or summary.get("source_commit") != args.source_commit or summary.get("error") is not None
                    or summary.get("all_requested_checks_passed") is not True
                    or runtime(keys) != observed or source() != initial_source):
                raise RuntimeError("algebraic child, inputs or allocation incomplete; no follow-up child started")
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, final_source = runtime(keys), source()
    unchanged = (after == observed and final_source == initial_source
                 and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation)
    complete = admitted and len(records) == 2 and all(matches) and unchanged and failure is None
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": final_source, "runtime_and_source_unchanged": unchanged,
        "child_runtime_and_allocation_match": matches, "child_inputs_unchanged": [inputs_unchanged(row) for row in records],
        "actual_child_exit_code": records[0]["exit_code"] if records else None,
        "actual_independent_exit_code": records[1]["exit_code"] if len(records) == 2 else None,
        "process_record_failure": failure, "all_requested_checks_passed": complete,
        "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
