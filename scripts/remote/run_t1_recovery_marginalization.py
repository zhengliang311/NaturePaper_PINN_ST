#!/usr/bin/env python3
"""Current server allocation for recovery-law integration of completed evidence."""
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

DESIGN = REPO / "configs/physics/t1_recovery_marginalization_development_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
ACK = "ACK_SERVER_ONLY_T1_RECOVERY_MARGINALIZATION"


def origin_completed(host, independent, measurement, source_commit):
    return (host.get("status") == "COMPLETED" and host.get("source", {}).get("commit") == source_commit
            and host.get("actual_child_exit_code") == host.get("actual_independent_exit_code") == 0
            and all(row.get("source_commit") == source_commit and row.get("error") is None
                    and row.get("all_requested_checks_passed") is True for row in (independent, measurement)))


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
    for key in ("config", "runtime-profile", "origin-run-dir", "output-dir"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    config, profile_path = args.config.resolve(), args.runtime_profile.resolve()
    original, output = args.origin_run_dir.resolve(), args.output_dir.resolve()
    if (platform.system() != "Linux" or config != DESIGN or profile_path != PROFILE
            or output.is_relative_to(REPO) or output.is_relative_to(original)):
        raise ValueError("recovery integration requires its fixed server design and a separate new directory")
    design = json.loads(config.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if original != Path(design["origin"]["run_dir"]).resolve():
        raise ValueError("the origin must match the fixed completed evidence")
    output.mkdir(parents=True, exist_ok=False)
    allocation = "pinned-cpu-recovery-integration-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    expected = profile["expected_runtime"]
    keys = list(expected["thread_environment"])
    observed, initial_source = runtime(keys), source()
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = not mismatch and initial_source["commit"] == args.source_commit and not initial_source["dirty"]
    common = {"run_id": "t1-recovery-integration-" + uuid.uuid4().hex, "allocation_id": allocation,
              "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "scientific_config": str(config),
              "runtime_profile": str(profile_path), "evidence_scope": design["scope"], "budget": design["budget"],
              "origin_run_dir": str(original), "input_source_commit": design["origin"]["source_commit"],
              "new_traffic_solutions": 0, "new_training_runs": 0,
              "not_applicable": {"gpu": "NOT_USED", "checkpoint": "NO_TRAINING"},
              "full_t1_gp2_gp3_pinn_or_real_validation": False}
    write(output / "preflight.json", {**common, "source": initial_source, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    inputs = {"design": config, "runtime_profile": profile_path,
              "origin_completion": original / "host-completion.json",
              "origin_independent_summary": original / "independent-analysis/independent-summary.json",
              "origin_measurement_summary": original / "measurement-results/measurement-summary.json",
              "origin_measurement_readout": original / "measurement-results/measurement-readout.json"}
    recovery, independent = output / "recovery-results", output / "independent-analysis"
    commands = [
        ("run_t1_recovery_marginalization.py", ["--output-dir", str(recovery), "--server-execution-ack", ACK],
         recovery / "recovery-summary.json", "measurement_allocation_id", "RECOVERY_LAW_INTEGRATION"),
        ("analyze_t1_recovery_marginalization.py", ["--input-dir", str(recovery), "--output-dir", str(independent)],
         independent / "independent-summary.json", "analysis_allocation_id", "INDEPENDENT_RECOVERY_INTEGRATION")]
    records, summaries, matches, failure = [], [], [], None
    try:
        if not admitted:
            raise ValueError("current source or runtime is not admitted")
        old = {key: json.loads(inputs[key].read_text(encoding="utf-8"))
               for key in ("origin_completion", "origin_independent_summary", "origin_measurement_summary")}
        if not origin_completed(old["origin_completion"], old["origin_independent_summary"],
                                old["origin_measurement_summary"], design["origin"]["source_commit"]):
            raise ValueError("the origin does not have its actual completed independent evidence")
        for index, (script, extra, summary_path, allocation_key, role) in enumerate(commands):
            if index:
                inputs = {**inputs, "recovery_readout": recovery / "recovery-readout.json",
                          "recovery_summary": recovery / "recovery-summary.json"}
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script), "--config", str(config),
                           "--origin-run-dir", str(original), "--source-commit", args.source_commit,
                           "--allocation-id", allocation, *extra],
                cwd=REPO, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / f"{index}-stdout.log", stderr_path=output / f"{index}-stderr.log",
                metadata_path=output / f"{index}-process.json", process_role=role,
                input_paths=inputs, input_root=Path(os.path.commonpath([str(path.parent) for path in inputs.values()])),
                output_paths={"summary": summary_path,
                              "readout": (recovery / "recovery-readout.json" if index == 0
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
        "scientific_status": summaries[-1].get("scientific_status", "DEVELOPMENT_INTEGRATION_COMPLETED")
            if complete else "PARTIAL_OR_NOT_RUN", "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
