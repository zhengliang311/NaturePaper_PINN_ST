#!/usr/bin/env python3
"""One current CPU allocation for the fixed four-duration mechanism comparison."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

# Load remote helpers before their imports prepend the generic scripts directory.
from run_t1_two_signal_supply_loss_reference import child_matches, inputs_unchanged
from run_t1_signal_reference_attempt import REPO, _process_evidence, _utc_now, runtime, source, write

DESIGN = REPO / "configs/physics/t1_closure_duration_development_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
CONSTRUCTOR = REPO / "scripts/run_t1_two_signal_closure_duration.py"
ANALYZER = REPO / "scripts/analyze_t1_two_signal_closure_duration.py"
ACK = "ACK_SERVER_ONLY_T1_CLOSURE_DURATION"
ARM_IDS = ("D060", "D180", "D300", "D420")


def construction_complete(summary, exit_code, commit):
    if not summary or exit_code != 0 or summary.get("source_commit") != commit or summary.get("error") is not None:
        return False
    arms = summary.get("arms", {})
    return (summary.get("all_requested_construction_completed") is True
            and summary.get("actual_new_reference_count") == summary.get("actual_new_ctm_count") == 4
            and set(arms) == set(ARM_IDS)
            and all(row.get("complete") is True and len(row.get("grid_results", [])) == 1
                    and row["grid_results"][0].get("complete") is True for row in arms.values()))


def independent_complete(summary, exit_code, commit):
    # Agreement or disagreement of a predictor is a scientific result, not a process status.
    return bool(summary and exit_code == 0 and summary.get("source_commit") == commit
                and summary.get("error") is None and summary.get("all_requested_checks_passed") is True
                and summary.get("all_requested_cells_analyzed") is True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime-profile", "config", "input-run-dir", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("actual traffic evidence is processed only on the server")
    config, profile_path = args.config.resolve(), args.runtime_profile.resolve()
    original, output = args.input_run_dir.resolve(), args.output_dir.resolve()
    if config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO) or output.is_relative_to(original):
        raise ValueError("fixed duration comparison requires its own new output directory")
    design = json.loads(config.read_text(encoding="utf-8"))
    if (original != Path(design["origin"]["run_dir"]).resolve()
            or REPO / design["runtime_profile"] != PROFILE):
        raise ValueError("current study input and environment association differ")
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    keys = list(profile["expected_runtime"]["thread_environment"])
    output.mkdir(parents=True, exist_ok=False)
    allocation = "t1-duration-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    observed, before = runtime(keys), source()
    expected = profile["expected_runtime"]
    mismatch = {k: {"expected": expected.get(k), "actual": observed.get(k)}
                for k in set(expected) | set(observed) if expected.get(k) != observed.get(k)}
    admitted = not mismatch and before["commit"] == args.source_commit and not before["dirty"]
    common = {"run_id": "t1-closure-" + uuid.uuid4().hex, "allocation_id": allocation,
        "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "scientific_config": str(config),
        "runtime_profile": str(profile_path), "runtime_reuse_basis": "CURRENT_SCIENTIFIC_CONFIG_ASSOCIATION_AND_OBSERVED_MATCH",
        "input_run_dir": str(original), "input_source_commit": design["origin"]["source_commit"],
        "not_applicable": {"gpu": profile["gpu"], "checkpoint": profile["traffic_training_checkpoint"]}}
    write(output / "preflight.json", {**common, "runtime": observed, "source": before,
        "runtime_mismatch": mismatch, "admitted": admitted})
    traffic, independent_dir = output / "traffic-results", output / "independent-analysis"
    constructor, readout, simulation, independent, failure = None, None, None, None, None
    construction_ok, construction_match = False, False
    try:
        if not admitted:
            raise RuntimeError("current source or CPU runtime does not satisfy the fixed study")
        inputs = {"scientific_design": config, "runtime_profile": profile_path,
            "base_design": REPO / design["base_design_path"],
            "origin_completion": original / "host-completion.json",
            "origin_independent_summary": original / "independent-analysis/independent-summary.json",
            "no_event_boundaries": original / design["origin"]["boundary_file"]}
        constructor = _process_evidence(arguments=[sys.executable, "-B", str(CONSTRUCTOR), "--config", str(config),
            "--input-run-dir", str(original), "--output-dir", str(traffic), "--source-commit", args.source_commit,
            "--server-execution-ack", ACK], cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "stdout.log", stderr_path=output / "stderr.log", metadata_path=output / "process.json",
            process_role="FOUR_NEW_DURATION_ARMS_AND_PRECOMPUTED_PREDICTIONS", input_paths=inputs,
            input_root=Path(os.path.commonpath([str(p.parent) for p in inputs.values()])),
            output_paths={"summary": traffic / "simulation-summary.json", "predictions": traffic / "predictions.json",
                          "log": traffic / "run.log"})
        if (traffic / "simulation-summary.json").is_file():
            simulation = json.loads((traffic / "simulation-summary.json").read_text(encoding="utf-8"))
        construction_ok = construction_complete(simulation, constructor["exit_code"], args.source_commit)
        construction_match = child_matches(simulation, observed, allocation, "t1_reference_allocation_id")
        if not (construction_ok and construction_match and inputs_unchanged(constructor)
                and runtime(keys) == observed and source() == before):
            raise RuntimeError("incomplete construction or allocation mismatch; independent process not started")
        new_inputs = {**inputs, "simulation_summary": traffic / "simulation-summary.json",
                      "predictions": traffic / "predictions.json"}
        for arm in ARM_IDS:
            new_inputs[arm + "_reference"] = traffic / (arm + "_reference-boundaries.json")
            new_inputs[arm + "_ctm"] = traffic / (arm + "_CTM_6_25M_0_25S.npz")
        readout = _process_evidence(arguments=[sys.executable, "-B", str(ANALYZER), "--config", str(config),
            "--input-run-dir", str(original), "--run-dir", str(traffic), "--output-dir", str(independent_dir),
            "--source-commit", args.source_commit, "--allocation-id", allocation], cwd=REPO,
            environment=dict(os.environ), evidence_root=output, stdout_path=output / "independent-stdout.log",
            stderr_path=output / "independent-stderr.log", metadata_path=output / "independent-process.json",
            process_role="NEW_DURATION_PHYSICS_AND_INDEPENDENT_PREDICTOR_READOUT", input_paths=new_inputs,
            input_root=Path(os.path.commonpath([str(p.parent) for p in new_inputs.values()])),
            output_paths={"summary": independent_dir / "independent-summary.json",
                          "science": independent_dir / "scientific-source-data.json"})
        if (independent_dir / "independent-summary.json").is_file():
            independent = json.loads((independent_dir / "independent-summary.json").read_text(encoding="utf-8"))
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, source_after = runtime(keys), source()
    unchanged = after == observed and source_after == before and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation
    child_exit = constructor["exit_code"] if constructor else None
    independent_exit = readout["exit_code"] if readout else None
    independent_match = child_matches(independent, observed, allocation, "analysis_allocation_id")
    complete = (admitted and failure is None and unchanged and construction_ok and construction_match and independent_match
                and inputs_unchanged(constructor) and inputs_unchanged(readout)
                and independent_complete(independent, independent_exit, args.source_commit))
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": source_after, "runtime_and_source_unchanged": unchanged,
        "constructor_runtime_and_allocation_match": construction_match,
        "independent_runtime_and_allocation_match": independent_match,
        "constructor_inputs_unchanged": inputs_unchanged(constructor), "independent_inputs_unchanged": inputs_unchanged(readout),
        "actual_child_exit_code": child_exit, "actual_independent_exit_code": independent_exit,
        "process_record_failure": failure, "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE",
        "all_requested_construction_completed": construction_ok, "full_t1_or_gp2_validated": False})
    return 0 if complete else child_exit if child_exit not in (None, 0) else independent_exit if independent_exit not in (None, 0) else 3


if __name__ == "__main__":
    raise SystemExit(main())
