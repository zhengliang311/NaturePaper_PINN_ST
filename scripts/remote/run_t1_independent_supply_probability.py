#!/usr/bin/env python3
"""One current server allocation for new supply-population development evidence."""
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

DESIGN = REPO / "configs/physics/t1_independent_supply_probability_development_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
ACK = "ACK_SERVER_ONLY_T1_INDEPENDENT_SUPPLY_PROBABILITY"


def child_completed(summary, exit_code, source_commit):
    return (summary is not None and exit_code == 0 and summary.get("source_commit") == source_commit
            and summary.get("error") is None and summary.get("all_requested_checks_passed") is True)


def attempt_completed(admitted, records, summaries, matches, unchanged, failure, source_commit):
    return (admitted and len(records) == len(summaries) == len(matches) == 2
            and all(matches) and unchanged and failure is None
            and all(inputs_unchanged(record) and child_completed(summary, record["exit_code"], source_commit)
                    for record, summary in zip(records, summaries)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if platform.system() != "Linux" or config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO):
        raise ValueError("this development study requires its fixed server design and a new external directory")
    design = json.loads(config.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=False)
    allocation = "pinned-cpu-supply-probability-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    expected = profile["expected_runtime"]
    keys = list(expected["thread_environment"])
    observed, initial_source = runtime(keys), source()
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = not mismatch and initial_source["commit"] == args.source_commit and not initial_source["dirty"]
    common = {"run_id": "t1-supply-probability-" + uuid.uuid4().hex, "allocation_id": allocation,
              "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "scientific_config": str(config),
              "runtime_profile": str(profile_path), "evidence_scope": design["scope"], "budget": design["budget"],
              "maximum_new_continuous_solutions": design["budget"]["maximum_new_continuous_solutions"],
              "maximum_new_ctm_solutions": design["budget"]["maximum_new_ctm_solutions"],
              "not_applicable": {"gpu": "NOT_USED", "checkpoint": "NO_TRAINING"},
              "full_t1_gp2_gp3_pinn_or_real_validation": False}
    write(output / "preflight.json", {**common, "source": initial_source, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    inputs = {"design": config, "base_design": REPO / design["base_design_path"], "runtime_profile": profile_path}
    measurement, independent = output / "measurement-results", output / "independent-analysis"
    commands = [
        ("run_t1_independent_supply_probability.py", ["--output-dir", str(measurement),
          "--server-execution-ack", ACK], measurement / "measurement-summary.json",
         "measurement_allocation_id", "NEW_SUPPLY_POPULATION_DEVELOPMENT"),
        ("analyze_t1_independent_supply_probability.py", ["--input-dir", str(measurement),
          "--output-dir", str(independent)], independent / "independent-summary.json",
         "analysis_allocation_id", "INDEPENDENT_SUPPLY_PROBABILITY_READOUT")]
    records, summaries, matches, failure = [], [], [], None
    try:
        if not admitted:
            raise ValueError("current source or runtime is not admitted")
        for index, (script, extra, summary_path, allocation_key, role) in enumerate(commands):
            if index:
                inputs = {**inputs, "measurement_readout": measurement / "measurement-readout.json",
                          "measurement_summary": measurement / "measurement-summary.json"}
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script), "--config", str(config),
                           "--source-commit", args.source_commit, "--allocation-id", allocation, *extra],
                cwd=REPO, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / f"{index}-stdout.log", stderr_path=output / f"{index}-stderr.log",
                metadata_path=output / f"{index}-process.json", process_role=role,
                input_paths=inputs, input_root=Path(os.path.commonpath([str(path.parent) for path in inputs.values()])),
                output_paths={"summary": summary_path,
                              "readout": (measurement / "measurement-readout.json" if index == 0
                                          else independent / "independent-readout.json")})
            records.append(record)
            summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
            summaries.append(summary)
            match = child_matches(summary, observed, allocation, allocation_key)
            matches.append(match)
            if (not child_completed(summary, record["exit_code"], args.source_commit)
                    or not inputs_unchanged(record) or not match
                    or runtime(keys) != observed or source() != initial_source):
                raise RuntimeError("child, inputs or current allocation incomplete; no follow-up child started")
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, final_source = runtime(keys), source()
    unchanged = (after == observed and final_source == initial_source
                 and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation)
    complete = attempt_completed(admitted, records, summaries, matches, unchanged, failure, args.source_commit)
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": final_source, "runtime_and_source_unchanged": unchanged,
        "child_runtime_and_allocation_match": matches, "child_inputs_unchanged": [inputs_unchanged(row) for row in records],
        "actual_child_exit_code": records[0]["exit_code"] if records else None,
        "actual_independent_exit_code": records[1]["exit_code"] if len(records) == 2 else None,
        "process_record_failure": failure, "all_requested_checks_passed": complete,
        "scientific_status": summaries[-1].get("scientific_status", "DEVELOPMENT_READOUT_COMPLETED")
            if complete else "PARTIAL_OR_NOT_RUN",
        "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
