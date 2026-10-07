#!/usr/bin/env python3
"""One admitted server allocation for same-information H/data and its readout."""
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

DESIGN = REPO / "configs/physics/t1_h_data_development_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
ACK = "ACK_SERVER_ONLY_T1_H_DATA"


def child_observed(summary, record, observed, allocation, allocation_key, source_commit):
    return (summary is not None and record["exit_code"] in (0, 2)
            and summary.get("source_commit") == source_commit
            and inputs_unchanged(record) and child_matches(summary, observed, allocation, allocation_key))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if platform.system() != "Linux" or config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO):
        raise ValueError("H/data requires its fixed server design and a new external directory")
    design = json.loads(config.read_text(encoding="utf-8"))
    population_path = REPO / design["population_design_path"]
    population = json.loads(population_path.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if REPO / design["runtime_profile_path"] != profile_path:
        raise ValueError("the H/data design selects a different runtime profile")
    output.mkdir(parents=True, exist_ok=False)
    allocation = "pinned-cpu-h-data-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    expected = profile["expected_runtime"]
    keys = list(expected["thread_environment"])
    observed, initial_source = runtime(keys), source()
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = not mismatch and initial_source["commit"] == args.source_commit and not initial_source["dirty"]
    common = {"run_id": "t1-h-data-" + uuid.uuid4().hex, "allocation_id": allocation,
        "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "scientific_config": str(config),
        "runtime_profile": str(profile_path), "evidence_scope": design["scope"], "budget": design["budget"],
        "not_applicable": {"gpu": "NOT_USED", "checkpoint": "NO_CHECKPOINT_STRUCTURED_MODEL_RECORD"},
        "full_t1_gp2_gp3_pinn_or_real_validation": False}
    write(output / "preflight.json", {**common, "source": initial_source, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    dataset = Path(design["dataset_run_dir"])
    info = design["information"]
    inputs = {"design": config, "population_design": population_path,
        "base_design": REPO / population["base_design_path"], "runtime_profile": profile_path,
        "inference_inputs": dataset / info["input_path"],
        "train_supervision": dataset / info["train_target_path"],
        "tune_evaluation": dataset / info["tune_target_path"],
        "training_supply_source": dataset / "dataset-results/dataset-readout.json",
        "dataset_receipt": dataset / "independent-analysis/independent-summary.json"}
    construction, independent = output / "h-data-results", output / "independent-analysis"
    commands = [
        ("run_t1_h_data.py", ["--output-dir", str(construction), "--server-execution-ack", ACK],
         construction / "h-data-summary.json", "measurement_allocation_id", "NEW_SAME_INFORMATION_H_DATA"),
        ("analyze_t1_h_data.py", ["--input-dir", str(construction), "--output-dir", str(independent)],
         independent / "independent-summary.json", "analysis_allocation_id", "INDEPENDENT_H_DATA_READOUT")]
    records, summaries, matches, failure = [], [], [], None
    try:
        if not admitted:
            raise ValueError("current source or runtime is not admitted")
        for index, (script, extra, summary_path, allocation_key, role) in enumerate(commands):
            if index:
                inputs = {**inputs, **{name: construction / name for name in (
                    "h-data-readout.json", "h-data-summary.json", "model-record.json",
                    "train-supply-supervision.json", "forward-records.jsonl")}}
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script), "--config", str(config),
                           "--source-commit", args.source_commit, "--allocation-id", allocation, *extra],
                cwd=REPO, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / f"{index}-stdout.log", stderr_path=output / f"{index}-stderr.log",
                metadata_path=output / f"{index}-process.json", process_role=role,
                input_paths=inputs, input_root=Path(os.path.commonpath([str(path.parent) for path in inputs.values()])),
                output_paths={"summary": summary_path,
                    "readout": construction / "h-data-readout.json" if index == 0 else independent / "independent-readout.json"})
            records.append(record)
            summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
            summaries.append(summary)
            matches.append(child_matches(summary, observed, allocation, allocation_key))
            # A scientific/budget partial result is retained and independently read
            # once. Unavailable outputs or changed inputs/environment cannot qualify.
            if (not child_observed(summary, record, observed, allocation, allocation_key, args.source_commit)
                    or runtime(keys) != observed or source() != initial_source):
                raise RuntimeError("child evidence or same-allocation inputs/runtime unavailable")
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, final_source = runtime(keys), source()
    unchanged = (after == observed and final_source == initial_source
                 and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation)
    complete = (admitted and len(records) == len(summaries) == 2 and all(matches) and unchanged
                and failure is None and all(r["exit_code"] == 0 and inputs_unchanged(r) for r in records)
                and all(s.get("all_requested_checks_passed") is True and s.get("error") is None for s in summaries))
    scientific = next((s.get("scientific_status", "PARTIAL") for s in reversed(summaries) if s is not None), "NOT_RUN")
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": final_source, "runtime_and_source_unchanged": unchanged,
        "child_runtime_and_allocation_match": matches, "child_inputs_unchanged": [inputs_unchanged(row) for row in records],
        "actual_child_exit_code": records[0]["exit_code"] if records else None,
        "actual_independent_exit_code": records[1]["exit_code"] if len(records) == 2 else None,
        "process_record_failure": failure, "all_requested_checks_passed": complete,
        "scientific_status": scientific, "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
