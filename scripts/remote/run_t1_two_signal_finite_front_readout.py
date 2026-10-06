#!/usr/bin/env python3
"""One bounded server readout of existing two-signal finite-front profiles."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

from run_t1_signal_reference_attempt import REPO, _process_evidence, _utc_now, runtime, source, write

DESIGN = REPO / "configs/physics/t1_two_signal_finite_front_readout_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
ORIGIN_DESIGN = REPO / "configs/physics/t1_two_signal_internal_supply_loss_development_design.json"
ANALYZER = REPO / "scripts/analyze_t1_two_signal_finite_front_readout.py"
INPUT_SOURCE_COMMIT = "e743580820edb0c12d6a3b7a648a22d3dbd4be4b"


def child_matches(summary, observed, allocation):
    child = summary.get("environment", {}) if summary is not None else {}
    return bool(child) and all((
        child.get("hostname") == observed["hostname"], child.get("machine") == observed["machine"],
        child.get("kernel_release") == observed["kernel"], child.get("python_executable") == observed["python_executable"],
        str(child.get("python", "")).split()[0:1] == [observed["python_version"]],
        child.get("numpy") == observed["numpy_version"], child.get("numpy_module_file") == observed["numpy_file"],
        child.get("cpu_affinity") == observed["cpu_affinity"], child.get("thread_environment") == observed["thread_environment"],
        child.get("analysis_allocation_id") == allocation, child.get("ppid") == os.getpid()))


def readout_completed(summary, actual_exit, failure, unchanged, inputs_unchanged, allocation_match, source_commit):
    """Numerical front resolution is a scientific result, not an execution condition."""
    return bool(actual_exit == 0 and failure is None and unchanged and inputs_unchanged and allocation_match
                and summary is not None and summary.get("source_commit") == source_commit
                and summary.get("input_source_commit") == INPUT_SOURCE_COMMIT
                and summary.get("all_requested_profiles_analyzed") is True
                and summary.get("all_local_continuous_fronts_certified") is True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime-profile", "config", "input-run-dir", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("actual finite-front evidence is read only on the server")
    config, profile_path = args.config.resolve(), args.runtime_profile.resolve()
    original, output = args.input_run_dir.resolve(), args.output_dir.resolve()
    if config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO) or output.is_relative_to(original):
        raise ValueError("the finite-front readout requires its fixed design/profile and a separate new output")
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    design = json.loads(config.read_text(encoding="utf-8"))
    expected = profile["expected_runtime"]
    keys = list(expected["thread_environment"])
    output.mkdir(parents=True, exist_ok=False)
    analysis = output / "analysis-results"
    allocation = "pinned-cpu-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    observed, source_before = runtime(keys), source()
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = not mismatch and source_before["commit"] == args.source_commit and not source_before["dirty"]
    common = {"run_id": "t1-two-signal-finite-front-" + uuid.uuid4().hex,
              "allocation_id": allocation, "parent_pid": os.getpid(), "started_at_utc": _utc_now(),
              "scientific_config": str(config), "runtime_profile": str(profile_path),
              "input_run_dir": str(original), "input_source_commit": INPUT_SOURCE_COMMIT,
              "evidence_scope": design["scope"], "traffic_evolution_executed": False,
              "not_applicable": {"gpu": profile["gpu"], "checkpoint": profile["traffic_training_checkpoint"]}}
    write(output / "preflight.json", {**common, "runtime": observed, "runtime_mismatch": mismatch,
                                      "source": source_before, "admitted_for_this_readout": admitted})
    record, summary, failure = None, None, None
    try:
        if not admitted:
            raise ValueError("current finite-front source or environment is not admitted")
        if (design["origin"]["source_commit"] != INPUT_SOURCE_COMMIT
                or original != Path(design["origin"]["run_dir"]).resolve()
                or (REPO / design["base_design_path"]).resolve() != ORIGIN_DESIGN):
            raise ValueError("the local profile readout must retain its fixed completed source and physical inputs")
        prior = json.loads((original / "host-completion.json").read_text(encoding="utf-8"))
        old_summary = json.loads((original / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
        if (prior["status"] != "COMPLETED" or prior["source"]["commit"] != INPUT_SOURCE_COMMIT
                or prior["actual_child_exit_code"] != 0 or prior["actual_independent_exit_code"] != 0
                or old_summary["source_commit"] != INPUT_SOURCE_COMMIT
                or old_summary["all_independent_physical_checks_passed"] is not True):
            raise ValueError("the readout does not point to the completed original physical evidence")
        traffic = original / "traffic-results"
        inputs = {"runtime_profile": profile_path, "scientific_design": config, "origin_design": ORIGIN_DESIGN,
                  "origin_completion": original / "host-completion.json",
                  "origin_independent_summary": original / "independent-analysis/independent-summary.json",
                  "simulation_summary": traffic / "simulation-summary.json", "exact_boundaries": traffic / "reference-boundaries.json"}
        for grid in ("CTM_25M_1S", "CTM_12_5M_0_5S", "CTM_6_25M_0_25S"):
            inputs[grid] = traffic / f"EVENT_INTERNAL_CLOSURE_{grid}.npz"
        record = _process_evidence(
            arguments=[sys.executable, "-B", str(ANALYZER), "--config", str(config),
                       "--input-run-dir", str(original), "--output-dir", str(analysis),
                       "--source-commit", args.source_commit, "--allocation-id", allocation],
            cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "stdout.log", stderr_path=output / "stderr.log",
            metadata_path=output / "process.json", process_role="EXISTING_TWO_SIGNAL_FINITE_FRONT_READOUT_ONLY",
            input_paths=inputs, input_root=Path(os.path.commonpath([str(path.parent) for path in inputs.values()])),
            output_paths={"summary": analysis / "finite-front-summary.json", "readout": analysis / "finite-front-readout.json"})
        if (analysis / "finite-front-summary.json").is_file():
            summary = json.loads((analysis / "finite-front-summary.json").read_text(encoding="utf-8"))
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        after, source_after = runtime(keys), source()
        unchanged = after == observed and source_after == source_before and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation
        allocation_match = child_matches(summary, observed, allocation)
        actual_exit = record["exit_code"] if record is not None else None
        inputs_unchanged = record is not None and record["input_state_before"] == record["input_state_after"]
        completed = admitted and readout_completed(summary, actual_exit, failure, unchanged, inputs_unchanged,
                                                  allocation_match, args.source_commit)
        write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
            "source": source_after, "runtime_and_source_unchanged": unchanged,
            "allocation_id_after": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "child_runtime_and_allocation_match": allocation_match, "recorded_inputs_unchanged": inputs_unchanged,
            "actual_child_exit_code": actual_exit, "process_record_failure": failure,
            "status": "COMPLETED" if completed else "FAILED_OR_INCOMPLETE",
            "readout_status": summary.get("status") if summary is not None else "NOT_READ",
            "numerical_position_status": summary.get("numerical_position_status") if summary is not None else "NOT_READ",
            "full_t1_or_gp2_validated": False})
    return 0 if completed else actual_exit if actual_exit not in (0, None) else 3


if __name__ == "__main__":
    raise SystemExit(main())
