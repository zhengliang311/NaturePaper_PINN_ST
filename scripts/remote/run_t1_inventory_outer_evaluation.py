#!/usr/bin/env python3
"""Run one whole inventory-evaluation event and its independent readout."""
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

DESIGN = REPO / "configs/physics/t1_inventory_outer_evaluation_design.json"
ACK = "ACK_SERVER_ONLY_T1_INVENTORY_OUTER_EVALUATION"
ROLE = "independent_inventory_evaluation"
ISSUES = ("1270", "1470", "2170")
METHODS = ("STORAGE", "CAUSAL_COUNTS", "CAUSAL_COUNTS_PLUS_DENSITY")


def event_identity(index):
    if type(index) is not int or not 0 <= index < 256:
        raise ValueError("event-index must select one of the 256 fixed whole events")
    return {"event_id": f"OUTER_{index:04d}", "event_index": index, "role": ROLE}


def summary_complete(summary, stage, identity, commit):
    if (not isinstance(summary, dict) or summary.get("source_commit") != commit
            or any(summary.get(key) != value for key, value in identity.items())
            or summary.get("all_requested_checks_passed") is not True
            or summary.get("error") is not None):
        return False
    if stage == "generation":
        return summary.get("event_status") == "SERIAL_BOUNDARIES_CLOSED"
    if stage == "inference":
        panels = summary.get("panel_statuses", [])
        expected = {(issue, method) for issue in ISSUES for method in METHODS}
        return (summary.get("evaluation_labels_read") is False and summary.get("graph_count") == 3
                and len(panels) == 9
                and {(p.get("issue_time_s"), p.get("method_id")) for p in panels} == expected
                and all(p.get("status") in ("FEASIBLE", "INFEASIBLE") for p in panels))
    return (summary.get("status") == "COMPLETE"
            and summary.get("all_independent_physical_checks_passed") is True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--event-index", type=int, required=True)
    parser.add_argument("--cpu", type=int, required=True)
    args = parser.parse_args()
    identity = event_identity(args.event_index)
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if (platform.system() != "Linux" or config != DESIGN or output.is_relative_to(REPO)
            or not profile_path.is_relative_to(REPO) or args.cpu < 0):
        raise ValueError("fixed inventory evaluation requires Linux, its source profile and a new external output")
    design = json.loads(config.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if (profile["design_path"] != config.relative_to(REPO).as_posix()
            or design["sampling"]["event_count"] != 256 or design["sampling"]["role"] != ROLE):
        raise ValueError("runtime profile or fixed event allocation differs")
    output.mkdir(parents=True, exist_ok=False)
    allocation = "t1-inventory-outer-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    expected = {**profile["expected_runtime"], "cpu_affinity": [args.cpu]}
    thread_keys = list(expected["thread_environment"])
    observed, source_pre = runtime(thread_keys), source()
    mismatch = {k: {"expected": expected.get(k), "actual": observed.get(k)}
                for k in set(expected) | set(observed) if expected.get(k) != observed.get(k)}
    admitted = not mismatch and source_pre["commit"] == args.source_commit and not source_pre["dirty"]
    common = {**identity, "run_id": "t1-inventory-outer-" + uuid.uuid4().hex,
        "allocation_id": allocation, "parent_pid": os.getpid(), "started_at_utc": _utc_now(),
        "scientific_config": str(config), "runtime_profile": str(profile_path),
        "evidence_scope": design["scope"], "scientific_budget": design["budget"],
        "scientific_auto_retry": 0}
    write(output / "preflight.json", {**common, "source": source_pre, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    generation, inference, independent = (output / name for name in
        ("generation-results", "inference-results", "independent-analysis"))
    base_inputs = {"design": config, "runtime_profile": profile_path,
        "base_design": REPO / design["base_design_path"],
        "population_design": REPO / design["population_design_path"]}
    stages = [
        ("generation", "run_t1_inventory_outer_evaluation.py",
         ["--mode", "generate", "--output-dir", str(generation), "--server-execution-ack", ACK],
         {**base_inputs}, {"summary": generation / "generation-summary.json",
             "event": generation / "event-record.json", "inference_inputs": generation / "inference-inputs.json"},
         "measurement_allocation_id"),
        ("inference", "run_t1_inventory_outer_evaluation.py",
         ["--mode", "infer", "--input-dir", str(generation), "--output-dir", str(inference),
          "--server-execution-ack", ACK],
         {**base_inputs, "generation_summary": generation / "generation-summary.json",
          "inference_inputs": generation / "inference-inputs.json"},
         {"summary": inference / "inference-summary.json", "readout": inference / "envelope-readout.json"},
         "measurement_allocation_id"),
        ("independent", "analyze_t1_inventory_outer_evaluation.py",
         ["--generation-dir", str(generation), "--inference-dir", str(inference), "--output-dir", str(independent)],
         {**base_inputs, "generation_summary": generation / "generation-summary.json",
          "event": generation / "event-record.json", "inference_inputs": generation / "inference-inputs.json",
          "inference_summary": inference / "inference-summary.json", "readout": inference / "envelope-readout.json"},
         {"summary": independent / "independent-summary.json", "readout": independent / "independent-readout.json",
          "scientific_event": independent / "scientific-event.json"}, "analysis_allocation_id")]
    records, summaries, matches, failure = [], [], [], None
    try:
        if not admitted:
            raise ValueError("current source or runtime not admitted")
        for index, (stage, script, extra, inputs, outputs, allocation_key) in enumerate(stages):
            if not all(path.is_file() for path in inputs.values()):
                raise RuntimeError(f"{stage} input is absent; child not started")
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script), "--config", str(config),
                    "--event-index", str(args.event_index), "--source-commit", args.source_commit,
                    "--allocation-id", allocation, *extra], cwd=REPO, environment=dict(os.environ),
                evidence_root=output, stdout_path=output / f"{index}-stdout.log",
                stderr_path=output / f"{index}-stderr.log", metadata_path=output / f"{index}-process.json",
                process_role=stage.upper(), input_paths=inputs,
                input_root=Path(os.path.commonpath([str(path.parent) for path in inputs.values()])),
                output_paths=outputs)
            records.append(record)
            summary = json.loads(outputs["summary"].read_text(encoding="utf-8")) if outputs["summary"].is_file() else None
            summaries.append(summary)
            match = child_matches(summary, observed, allocation, allocation_key)
            matches.append(match)
            if (record["exit_code"] != 0 or not inputs_unchanged(record) or not match
                    or not summary_complete(summary, stage, identity, args.source_commit)
                    or not all(path.is_file() for path in outputs.values())
                    or runtime(thread_keys) != observed or source() != source_pre):
                raise RuntimeError(f"{stage} incomplete or actual source/input/allocation changed; later stages not started")
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, source_post = runtime(thread_keys), source()
    unchanged = (after == observed and source_post == source_pre
                 and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation)
    complete = admitted and len(records) == 3 and failure is None and unchanged and all(matches)
    exits = {stage[0]: records[i]["exit_code"] if i < len(records) else None for i, stage in enumerate(stages)}
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": source_post, "runtime_and_source_unchanged": unchanged,
        "allocation_id_after": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
        "child_runtime_and_allocation_match": matches,
        "child_inputs_unchanged": [inputs_unchanged(r) for r in records],
        "actual_generation_exit_code": exits["generation"], "actual_inference_exit_code": exits["inference"],
        "actual_independent_exit_code": exits["independent"], "actual_child_exit_codes": exits,
        "process_record_failure": failure, "all_requested_checks_passed": complete,
        "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE",
        "scientific_status": summaries[-1].get("status", summaries[-1].get("scientific_status"))
            if summaries and summaries[-1] is not None else "NOT_RUN"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
