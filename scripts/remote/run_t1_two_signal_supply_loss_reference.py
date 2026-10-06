#!/usr/bin/env python3
"""One admitted server allocation for serial reference, CTM and independent readout."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

from run_t1_signal_reference_attempt import (
    REPO, _process_evidence, _utc_now, runtime, source, write,
)

DESIGN = REPO / "configs/physics/t1_two_signal_internal_supply_loss_development_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
CONSTRUCTOR = REPO / "scripts/run_t1_two_signal_supply_loss_reference.py"
ANALYZER = REPO / "scripts/analyze_t1_two_signal_supply_loss_reference.py"
ACK = "ACK_SERVER_ONLY_T1_TWO_SIGNAL_INTERNAL_SUPPLY_LOSS"


def child_matches(summary, observed, allocation, allocation_key):
    child = summary.get("environment", {}) if summary is not None else {}
    return bool(child) and all((
        child.get("hostname") == observed["hostname"],
        child.get("machine") == observed["machine"],
        child.get("kernel_release") == observed["kernel"],
        child.get("python_executable") == observed["python_executable"],
        str(child.get("python", "")).split()[0:1] == [observed["python_version"]],
        child.get("numpy") == observed["numpy_version"],
        child.get("numpy_module_file") == observed["numpy_file"],
        child.get("cpu_affinity") == observed["cpu_affinity"],
        child.get("thread_environment") == observed["thread_environment"],
        child.get(allocation_key) == allocation,
        child.get("ppid") == os.getpid(),
    ))


def inputs_unchanged(record):
    return (record is not None and record["input_state_before"] == record["input_state_after"]
            and all(row["state"] == "REGULAR_FILE" for row in record["input_state_before"].values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-profile", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("physical reference and evidence analysis are server-only")
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO):
        raise ValueError("this attempt requires its fixed design/profile and separate new result directory")
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    design = json.loads(config.read_text(encoding="utf-8"))
    expected = profile["expected_runtime"]
    keys = list(expected["thread_environment"])
    output.mkdir(parents=True, exist_ok=False)
    allocation = "pinned-cpu-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    observed, source_pre = runtime(keys), source()
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = (not mismatch and source_pre["commit"] == args.source_commit
                and not source_pre["dirty"] and profile["design_path"] == config.relative_to(REPO).as_posix())
    common = {"run_id": "t1-two-signal-" + uuid.uuid4().hex, "allocation_id": allocation,
              "parent_pid": os.getpid(), "started_at_utc": _utc_now(),
              "scientific_config": str(config), "runtime_profile": str(profile_path),
              "evidence_scope": design["scope"],
              "not_applicable": {"gpu": profile["gpu"], "checkpoint": profile["traffic_training_checkpoint"]}}
    write(output / "preflight.json", {**common, "runtime": observed, "runtime_mismatch": mismatch,
                                      "source": source_pre, "admitted_for_this_t1_attempt": admitted})
    traffic, independent_dir = output / "traffic-results", output / "independent-analysis"
    constructor, readout, simulation, independent, failure = None, None, None, None, None
    try:
        if not admitted:
            raise ValueError("current serial reference source or environment is not admitted")
        constructor = _process_evidence(
            arguments=[sys.executable, "-B", str(CONSTRUCTOR), "--config", str(config),
                       "--output-dir", str(traffic), "--source-commit", args.source_commit,
                       "--server-execution-ack", ACK],
            cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "stdout.log", stderr_path=output / "stderr.log",
            metadata_path=output / "process.json", process_role="T1_SERIAL_REFERENCE_AND_SIX_CTM_CELLS",
            input_paths={"runtime_profile": profile_path, "scientific_design": config}, input_root=REPO,
            output_paths={"summary": traffic / "simulation-summary.json", "log": traffic / "run.log",
                          "reference": traffic / "reference-boundaries.json"})
        if (traffic / "simulation-summary.json").is_file():
            simulation = json.loads((traffic / "simulation-summary.json").read_text(encoding="utf-8"))
        construction_complete = (constructor["exit_code"] == 0 and simulation is not None
            and simulation["source_commit"] == args.source_commit and simulation["error"] is None
            and simulation["scientific_status"] == "EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT"
            and len(simulation["arms"]) == 2
            and all(row["complete"] and len(row["grid_results"]) == 3
                    and all(grid["complete"] for grid in row["grid_results"])
                    for row in simulation["arms"].values()))
        if not (construction_complete and inputs_unchanged(constructor)
                and child_matches(simulation, observed, allocation, "t1_reference_allocation_id")
                and runtime(keys) == observed and source() == source_pre):
            raise RuntimeError("constructor incomplete or current allocation changed; independent readout not started")
        inputs = {"runtime_profile": profile_path, "scientific_design": config,
                  "simulation_summary": traffic / "simulation-summary.json",
                  "exact_boundaries": traffic / "reference-boundaries.json"}
        inputs.update({arm + "_" + grid["grid_id"]: traffic / grid["npz_filename"]
                       for arm, row in simulation["arms"].items() for grid in row["grid_results"]})
        if not all(path.is_file() for path in inputs.values()):
            raise RuntimeError("a constructed grid or exact reference is absent; independent readout not started")
        readout = _process_evidence(
            arguments=[sys.executable, "-B", str(ANALYZER), "--run-dir", str(traffic),
                       "--config", str(config), "--output-dir", str(independent_dir),
                       "--source-commit", args.source_commit, "--allocation-id", allocation],
            cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "independent-stdout.log", stderr_path=output / "independent-stderr.log",
            metadata_path=output / "independent-process.json", process_role="T1_SERIAL_INDEPENDENT_READOUT",
            input_paths=inputs, input_root=Path(os.path.commonpath([str(path.parent) for path in inputs.values()])),
            output_paths={"summary": independent_dir / "independent-summary.json",
                          "readout": independent_dir / "independent-readout.json"})
        if (independent_dir / "independent-summary.json").is_file():
            independent = json.loads((independent_dir / "independent-summary.json").read_text(encoding="utf-8"))
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        post, source_post = runtime(keys), source()
        unchanged = (post == observed and source_post == source_pre
                     and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation)
        construction_match = child_matches(simulation, observed, allocation, "t1_reference_allocation_id")
        readout_match = child_matches(independent, observed, allocation, "analysis_allocation_id")
        constructor_exit = constructor["exit_code"] if constructor is not None else None
        readout_exit = readout["exit_code"] if readout is not None else None
        completed = (admitted and failure is None and constructor_exit == 0 and readout_exit == 0
                     and unchanged and construction_match and readout_match
                     and inputs_unchanged(constructor) and inputs_unchanged(readout)
                     and independent is not None and independent["source_commit"] == args.source_commit
                     and independent["all_requested_cells_analyzed"]
                     and independent["all_independent_physical_checks_passed"])
        write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(),
            "runtime": post, "source": source_post, "runtime_and_source_unchanged": unchanged,
            "allocation_id_after": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "constructor_runtime_and_allocation_match": construction_match,
            "independent_runtime_and_allocation_match": readout_match,
            "constructor_inputs_unchanged": inputs_unchanged(constructor),
            "independent_inputs_unchanged": inputs_unchanged(readout),
            "actual_child_exit_code": constructor_exit, "actual_independent_exit_code": readout_exit,
            "process_record_failure": failure, "status": "COMPLETED" if completed else "FAILED_OR_INCOMPLETE",
            "scientific_status": independent["scientific_status"] if independent is not None
                else simulation["scientific_status"] if simulation is not None else "NOT_RUN",
            "traffic_process_started": constructor is not None and constructor["launch_error"] is None,
            "traffic_evolution_executed": simulation is not None
                and any(row["grid_results"] for row in simulation["arms"].values()),
            "full_t1_or_gp2_validated": False})
    return 0 if completed else constructor_exit if constructor_exit not in (0, None) else readout_exit if readout_exit not in (0, None) else 3


if __name__ == "__main__":
    raise SystemExit(main())
