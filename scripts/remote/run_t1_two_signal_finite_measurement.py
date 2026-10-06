#!/usr/bin/env python3
"""One current server allocation for bounded finite-candidate measurement."""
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

DESIGN = REPO / "configs/physics/t1_two_signal_finite_measurement_development_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
CONSTRUCTOR = REPO / "scripts/run_t1_two_signal_finite_measurement.py"
ANALYZER = REPO / "scripts/analyze_t1_two_signal_finite_measurement.py"
ACK = "ACK_SERVER_ONLY_T1_TWO_SIGNAL_FINITE_MEASUREMENT"
INPUT_SOURCE_COMMIT = "e743580820edb0c12d6a3b7a648a22d3dbd4be4b"


def construction_completed(summary, actual_exit, source_commit):
    return bool(actual_exit == 0 and summary is not None and summary.get("source_commit") == source_commit
                and summary.get("input_source_commit") == INPUT_SOURCE_COMMIT and summary.get("error") is None
                and summary.get("all_requested_candidates_completed") is True)


def measurement_completed(summary, actual_exit, failure, unchanged, constructor_ok, input_match, allocation_match, source_commit):
    """Unfavourable scores or unresolved recovery need not be execution failures."""
    return bool(actual_exit == 0 and failure is None and unchanged and constructor_ok and input_match and allocation_match
                and summary is not None and summary.get("source_commit") == source_commit
                and summary.get("input_source_commit") == INPUT_SOURCE_COMMIT and summary.get("error") is None
                and summary.get("all_requested_checks_passed") is True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime-profile", "config", "input-run-dir", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("finite-candidate traffic evidence is processed only on the server")
    config, profile_path = args.config.resolve(), args.runtime_profile.resolve()
    original, output = args.input_run_dir.resolve(), args.output_dir.resolve()
    if config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO) or output.is_relative_to(original):
        raise ValueError("measurement requires its fixed design/profile and a separate new output")
    design = json.loads(config.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    expected = profile["expected_runtime"]
    keys = list(expected["thread_environment"])
    output.mkdir(parents=True, exist_ok=False)
    allocation = "pinned-measurement-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    os.environ["T1_MEASUREMENT_ALLOCATION_ID"] = allocation
    observed, source_before = runtime(keys), source()
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = not mismatch and source_before["commit"] == args.source_commit and not source_before["dirty"]
    common = {"run_id": "t1-two-signal-finite-measurement-" + uuid.uuid4().hex,
              "allocation_id": allocation, "parent_pid": os.getpid(), "started_at_utc": _utc_now(),
              "scientific_config": str(config), "runtime_profile": str(profile_path),
              "input_run_dir": str(original), "input_source_commit": INPUT_SOURCE_COMMIT,
              "evidence_scope": design["scope"], "new_ctm_solutions": 0, "training_executed": False,
              "not_applicable": {"gpu": profile["gpu"], "checkpoint": profile["traffic_training_checkpoint"]}}
    write(output / "preflight.json", {**common, "runtime": observed, "runtime_mismatch": mismatch,
                                      "source": source_before, "admitted_for_this_measurement_attempt": admitted})
    measurement, independent_dir = output / "measurement-results", output / "independent-analysis"
    constructor, readout, constructed, independent, failure = None, None, None, None, None
    constructor_ok, construction_match = False, False
    try:
        if not admitted:
            raise ValueError("current measurement source or environment is not admitted")
        if design["origin"]["source_commit"] != INPUT_SOURCE_COMMIT or original != Path(design["origin"]["run_dir"]).resolve():
            raise ValueError("measurement must retain its original completed source and fixed observation record")
        prior = json.loads((original / "host-completion.json").read_text(encoding="utf-8"))
        old_summary = json.loads((original / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
        if (prior["status"] != "COMPLETED" or prior["source"]["commit"] != INPUT_SOURCE_COMMIT
                or prior["actual_child_exit_code"] != 0 or prior["actual_independent_exit_code"] != 0
                or old_summary["source_commit"] != INPUT_SOURCE_COMMIT
                or old_summary["all_independent_physical_checks_passed"] is not True):
            raise ValueError("the observation record does not point to completed original physical evidence")
        traffic = original / "traffic-results"
        inputs = {"runtime_profile": profile_path, "scientific_design": config,
                  "base_design": (REPO / design["base_design_path"]).resolve(),
                  "origin_completion": original / "host-completion.json",
                  "origin_independent_summary": original / "independent-analysis/independent-summary.json",
                  "origin_simulation_summary": traffic / "simulation-summary.json",
                  "origin_exact_boundaries": traffic / "reference-boundaries.json",
                  "origin_fine_observations": traffic / f"{design['origin']['arm_id']}_{design['origin']['observation_grid_id']}.npz"}
        input_root = Path(os.path.commonpath([str(path.parent) for path in inputs.values()]))
        constructor = _process_evidence(
            arguments=[sys.executable, "-B", str(CONSTRUCTOR), "--config", str(config), "--input-run-dir", str(original),
                       "--output-dir", str(measurement), "--source-commit", args.source_commit, "--allocation-id", allocation,
                       "--server-execution-ack", ACK],
            cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "stdout.log", stderr_path=output / "stderr.log",
            metadata_path=output / "process.json", process_role="FINITE_EXACT_CANDIDATES_AND_AVAILABLE_OBSERVATIONS",
            input_paths=inputs, input_root=input_root,
            output_paths={"summary": measurement / "measurement-summary.json",
                          "readout": measurement / "measurement-readout.json", "log": measurement / "run.log"})
        if (measurement / "measurement-summary.json").is_file():
            constructed = json.loads((measurement / "measurement-summary.json").read_text(encoding="utf-8"))
        construction_match = child_matches(constructed, observed, allocation, "measurement_allocation_id")
        constructor_ok = construction_completed(constructed, constructor["exit_code"], args.source_commit)
        if not (constructor_ok and construction_match and inputs_unchanged(constructor)
                and runtime(keys) == observed and source() == source_before
                and os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") == allocation):
            raise RuntimeError("construction or current allocation incomplete; independent measurement not started")
        independent_inputs = {**inputs, "measurement_summary": measurement / "measurement-summary.json",
                              "measurement_readout": measurement / "measurement-readout.json"}
        readout = _process_evidence(
            arguments=[sys.executable, "-B", str(ANALYZER), "--config", str(config), "--input-run-dir", str(original),
                       "--measurement-run-dir", str(measurement), "--output-dir", str(independent_dir),
                       "--source-commit", args.source_commit, "--allocation-id", allocation],
            cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "independent-stdout.log", stderr_path=output / "independent-stderr.log",
            metadata_path=output / "independent-process.json", process_role="FINITE_MEASUREMENT_INDEPENDENT_READOUT",
            input_paths=independent_inputs,
            input_root=Path(os.path.commonpath([str(path.parent) for path in independent_inputs.values()])),
            output_paths={"summary": independent_dir / "independent-summary.json",
                          "readout": independent_dir / "independent-readout.json"})
        if (independent_dir / "independent-summary.json").is_file():
            independent = json.loads((independent_dir / "independent-summary.json").read_text(encoding="utf-8"))
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        after, source_after = runtime(keys), source()
        unchanged = (after == observed and source_after == source_before
                     and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation
                     and os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") == allocation)
        constructor_exit = constructor["exit_code"] if constructor is not None else None
        readout_exit = readout["exit_code"] if readout is not None else None
        independent_match = child_matches(independent, observed, allocation, "analysis_allocation_id")
        input_match = inputs_unchanged(constructor) and inputs_unchanged(readout)
        completed = admitted and measurement_completed(independent, readout_exit, failure, unchanged,
            constructor_ok and construction_match, input_match, independent_match, args.source_commit)
        write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
            "source": source_after, "runtime_and_source_unchanged": unchanged,
            "allocation_id_after": os.environ.get("T1_MEASUREMENT_ALLOCATION_ID"),
            "constructor_runtime_and_allocation_match": construction_match,
            "independent_runtime_and_allocation_match": independent_match,
            "constructor_inputs_unchanged": inputs_unchanged(constructor),
            "independent_inputs_unchanged": inputs_unchanged(readout),
            "actual_child_exit_code": constructor_exit, "actual_independent_exit_code": readout_exit,
            "process_record_failure": failure, "status": "COMPLETED" if completed else "FAILED_OR_INCOMPLETE",
            "all_requested_candidates_completed": constructor_ok,
            "all_requested_checks_passed": independent.get("all_requested_checks_passed", False) if independent is not None else False,
            "full_t1_gp2_gp3_pinn_or_real_validation": False})
    return 0 if completed else constructor_exit if constructor_exit not in (0, None) else readout_exit if readout_exit not in (0, None) else 3


if __name__ == "__main__":
    raise SystemExit(main())
