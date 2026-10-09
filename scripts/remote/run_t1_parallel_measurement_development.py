#!/usr/bin/env python3
"""One admitted allocation for either new density-update or stratified R task."""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--dataset-dir", type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    density = REPO / "configs/physics/t1_conservative_density_update_development_design.json"
    stratified = REPO / "configs/physics/t1_stratified_supply_smc_development_design.json"
    if platform.system() != "Linux" or config not in (density, stratified) or output.is_relative_to(REPO):
        raise ValueError("fixed development requires Linux and a new external output directory")
    design = json.loads(config.read_text(encoding="utf-8"))
    is_smc = config == stratified
    if is_smc != (args.dataset_dir is not None) or REPO / design["runtime_profile_path"] != profile_path:
        raise ValueError("task input or committed runtime profile differs")
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=False)
    allocation = "t1-measurement-development-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    expected = profile["expected_runtime"]
    keys = list(expected["thread_environment"])
    observed, initial_source = runtime(keys), source()
    mismatch = {k: {"expected": expected.get(k), "actual": observed.get(k)}
                for k in set(expected) | set(observed) if expected.get(k) != observed.get(k)}
    admitted = not mismatch and initial_source["commit"] == args.source_commit and not initial_source["dirty"]
    common = {"run_id": "t1-density-r-" + uuid.uuid4().hex, "allocation_id": allocation,
        "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "scientific_config": str(config),
        "runtime_profile": str(profile_path), "evidence_scope": design["scope"], "budget": design["budget"],
        "scheduler_job_id": os.environ.get("SLURM_JOB_ID"),
        "full_t1_gp2_gp3_pinn_performance_or_real_validation": False}
    write(output / "preflight.json", {**common, "source": initial_source, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    inputs = {"design": config, "runtime_profile": profile_path,
              "base_design": REPO / design["base_design_path" if is_smc else "base_config_path"]}
    independent = output / "independent-analysis"
    if is_smc:
        dataset = args.dataset_dir.resolve()
        inputs.update({"inference_inputs": dataset / design["input_path"],
                       "population_design": REPO / design["population_design_path"]})
        construction = output / "smc-results"
        shared = ["--dataset-dir", str(dataset)]
        commands = [
            ("run_t1_stratified_supply_smc.py", shared + ["--output-dir", str(construction),
             "--server-execution-ack", "ACK_SERVER_ONLY_T1_STRATIFIED_SUPPLY_SMC"],
             construction / "smc-summary.json", construction / "smc-readout.json", "measurement_allocation_id"),
            ("analyze_t1_stratified_supply_smc.py", shared + ["--input-dir", str(construction),
             "--output-dir", str(independent)], independent / "independent-summary.json",
             independent / "independent-readout.json", "analysis_allocation_id")]
    else:
        construction = output / "conservative-density-results"
        commands = [
            ("read_t1_conservative_density_update.py", ["--output-dir", str(construction),
             "--server-execution-ack", "ACK_SERVER_ONLY_T1_CONSERVATIVE_DENSITY_UPDATE"],
             construction / "conservative-density-summary.json", construction / "conservative-density-readout.json",
             "analysis_allocation_id"),
            ("analyze_t1_conservative_density_update.py", ["--construction-dir", str(construction),
             "--output-dir", str(independent)], independent / "independent-summary.json",
             independent / "independent-readout.json", "analysis_allocation_id")]
    records, summaries, matches, failure = [], [], [], None
    try:
        if not admitted:
            raise ValueError("current source or runtime is not admitted")
        for index, (script, extra, summary_path, readout_path, allocation_key) in enumerate(commands):
            if index:
                inputs.update({"constructor_summary": commands[0][2], "constructor_readout": commands[0][3]})
                if is_smc:
                    for name in ("forward-records.jsonl", "likelihood-calls.jsonl", "transitions.jsonl"):
                        inputs[name] = construction / name
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script), "--config", str(config),
                           "--source-commit", args.source_commit, "--allocation-id", allocation, *extra],
                cwd=REPO, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / f"{index}-stdout.log", stderr_path=output / f"{index}-stderr.log",
                metadata_path=output / f"{index}-process.json", process_role="CONSTRUCTION" if not index else "INDEPENDENT_READOUT",
                input_paths=inputs, input_root=Path(os.path.commonpath([str(p.parent) for p in inputs.values()])),
                output_paths={"summary": summary_path, "readout": readout_path})
            records.append(record)
            summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
            summaries.append(summary)
            match = child_matches(summary, observed, allocation, allocation_key)
            matches.append(match)
            if (not match or record["exit_code"] not in (0, 2) or not inputs_unchanged(record)
                    or summary.get("source_commit") != args.source_commit
                    or runtime(keys) != observed or source() != initial_source):
                raise RuntimeError("child exit, current inputs/source or same-allocation environment unavailable")
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, final_source = runtime(keys), source()
    unchanged = (after == observed and final_source == initial_source
                 and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation)
    complete = (admitted and len(records) == len(summaries) == 2 and all(matches) and unchanged and failure is None
                and all(r["exit_code"] == 0 and inputs_unchanged(r) for r in records)
                and all(s.get("all_requested_checks_passed") is True and s.get("error") is None for s in summaries))
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": final_source, "runtime_and_source_unchanged": unchanged,
        "child_runtime_and_allocation_match": matches, "child_inputs_unchanged": [inputs_unchanged(r) for r in records],
        "actual_child_exit_code": records[0]["exit_code"] if records else None,
        "actual_independent_exit_code": records[1]["exit_code"] if len(records) == 2 else None,
        "process_record_failure": failure, "all_requested_checks_passed": complete,
        "scientific_status": next((s.get("scientific_status", "PARTIAL") for s in reversed(summaries) if s), "NOT_RUN"),
        "numerical_agreement": summaries[-1].get("numerical_agreement") if len(summaries) == 2 and is_smc else None,
        "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
