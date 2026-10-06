#!/usr/bin/env python3
"""Current server allocation for one fixed supply-catalogue misspecification study."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

# Resolve the existing remote helper before generic runtime imports prepend scripts.
from run_t1_two_signal_supply_loss_reference import child_matches, inputs_unchanged
from run_t1_signal_reference_attempt import REPO, _process_evidence, _utc_now, runtime, source, write

DESIGN = REPO / "configs/physics/t1_two_signal_supply_catalogue_stress_development_design.json"
PROFILE = REPO / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
CONSTRUCTOR = REPO / "scripts/run_t1_two_signal_supply_catalogue_stress.py"
ANALYZER = REPO / "scripts/analyze_t1_two_signal_supply_catalogue_stress.py"
ACK = "ACK_SERVER_ONLY_T1_SUPPLY_CATALOGUE_STRESS"
INPUT_SOURCE_COMMIT = "ae2f8a8d3e1690078a2f6347b4d2a68a5c1abdd8"


def construction_completed(summary, actual_exit, source_commit):
    return bool(actual_exit == 0 and summary is not None and summary.get("source_commit") == source_commit
                and summary.get("input_source_commit") == INPUT_SOURCE_COMMIT and summary.get("error") is None
                and summary.get("all_requested_study_completed") is True)


def study_completed(summary, actual_exit, failure, unchanged, construction_ok, input_match, allocation_match, source_commit):
    """Score deterioration or missed intervals remain scientific outcomes."""
    return bool(actual_exit == 0 and failure is None and unchanged and construction_ok and input_match and allocation_match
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
        raise RuntimeError("actual supply-catalogue evidence is processed only on the server")
    config, profile_path = args.config.resolve(), args.runtime_profile.resolve()
    original, output = args.input_run_dir.resolve(), args.output_dir.resolve()
    if config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO) or output.is_relative_to(original):
        raise ValueError("the fixed catalogue study requires its new design and a separate new output")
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
    common = {"run_id": "t1-supply-catalogue-stress-" + uuid.uuid4().hex,
              "allocation_id": allocation, "parent_pid": os.getpid(), "started_at_utc": _utc_now(),
              "scientific_config": str(config), "runtime_profile": str(profile_path),
              "input_run_dir": str(original), "input_source_commit": INPUT_SOURCE_COMMIT,
              "evidence_scope": design["scope"], "new_ctm_solutions_requested": 1,
              "new_exact_truth_solutions_requested": 1, "frozen_candidates_resolved_again": False,
              "not_applicable": {"gpu": profile["gpu"], "checkpoint": profile["traffic_training_checkpoint"]}}
    write(output / "preflight.json", {**common, "runtime": observed, "runtime_mismatch": mismatch,
                                      "source": source_before, "admitted_for_this_catalogue_study": admitted})
    study, independent_dir = output / "study-results", output / "independent-analysis"
    constructor, readout, constructed, independent, failure = None, None, None, None, None
    construction_ok, construction_match = False, False
    try:
        if not admitted:
            raise ValueError("current study source or environment is not admitted")
        origin = design["frozen_candidate_origin"]
        if origin["source_commit"] != INPUT_SOURCE_COMMIT or original != Path(origin["run_dir"]).resolve():
            raise ValueError("the study must retain the completed frozen candidate source")
        prior = json.loads((original / "host-completion.json").read_text(encoding="utf-8"))
        old_summary = json.loads((original / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
        if (prior["status"] != "COMPLETED" or prior["source"]["commit"] != INPUT_SOURCE_COMMIT
                or prior["actual_child_exit_code"] != 0 or prior["actual_independent_exit_code"] != 0
                or old_summary["source_commit"] != INPUT_SOURCE_COMMIT or old_summary["all_requested_checks_passed"] is not True):
            raise ValueError("the frozen catalogue does not point to its completed independent study")
        frozen_path = (REPO / design["frozen_measurement_design"]).resolve()
        frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
        inputs = {"runtime_profile": profile_path, "scientific_design": config, "frozen_measurement_design": frozen_path,
                  "physical_base_design": (REPO / frozen["base_design_path"]).resolve(),
                  "origin_completion": original / "host-completion.json",
                  "origin_independent_summary": original / "independent-analysis/independent-summary.json",
                  "frozen_candidate_readout": original / "measurement-results/measurement-readout.json",
                  "frozen_candidate_summary": original / "measurement-results/measurement-summary.json"}
        constructor = _process_evidence(
            arguments=[sys.executable, "-B", str(CONSTRUCTOR), "--config", str(config), "--input-run-dir", str(original),
                       "--output-dir", str(study), "--source-commit", args.source_commit, "--allocation-id", allocation,
                       "--server-execution-ack", ACK],
            cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "stdout.log", stderr_path=output / "stderr.log",
            metadata_path=output / "process.json", process_role="ONE_NEW_SUPPLY_HISTORY_AND_FROZEN_CATALOGUE_MEASUREMENT",
            input_paths=inputs, input_root=Path(os.path.commonpath([str(path.parent) for path in inputs.values()])),
            output_paths={"summary": study / "study-summary.json", "readout": study / "study-readout.json",
                          "exact_truth": study / "truth-boundaries.json", "fine_truth": study / "truth-fine.npz",
                          "log": study / "run.log"})
        if (study / "study-summary.json").is_file():
            constructed = json.loads((study / "study-summary.json").read_text(encoding="utf-8"))
        construction_match = child_matches(constructed, observed, allocation, "measurement_allocation_id")
        construction_ok = construction_completed(constructed, constructor["exit_code"], args.source_commit)
        if not (construction_ok and construction_match and inputs_unchanged(constructor)
                and runtime(keys) == observed and source() == source_before
                and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") == allocation):
            raise RuntimeError("new truth construction or current allocation incomplete; independent readout not started")
        independent_inputs = {**inputs, "study_summary": study / "study-summary.json",
                              "study_readout": study / "study-readout.json", "new_exact_truth": study / "truth-boundaries.json",
                              "new_fine_truth": study / "truth-fine.npz"}
        readout = _process_evidence(
            arguments=[sys.executable, "-B", str(ANALYZER), "--config", str(config), "--input-run-dir", str(original),
                       "--study-run-dir", str(study), "--output-dir", str(independent_dir),
                       "--source-commit", args.source_commit, "--allocation-id", allocation],
            cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "independent-stdout.log", stderr_path=output / "independent-stderr.log",
            metadata_path=output / "independent-process.json", process_role="NEW_TRUTH_PHYSICS_AND_CATALOGUE_SCORE_INDEPENDENT_READOUT",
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
                     and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") == allocation)
        constructor_exit = constructor["exit_code"] if constructor is not None else None
        readout_exit = readout["exit_code"] if readout is not None else None
        independent_match = child_matches(independent, observed, allocation, "analysis_allocation_id")
        completed = admitted and study_completed(independent, readout_exit, failure, unchanged,
            construction_ok and construction_match, inputs_unchanged(constructor) and inputs_unchanged(readout), independent_match,
            args.source_commit)
        write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
            "source": source_after, "runtime_and_source_unchanged": unchanged,
            "allocation_id_after": os.environ.get("T1_MEASUREMENT_ALLOCATION_ID"),
            "constructor_runtime_and_allocation_match": construction_match,
            "independent_runtime_and_allocation_match": independent_match,
            "constructor_inputs_unchanged": inputs_unchanged(constructor), "independent_inputs_unchanged": inputs_unchanged(readout),
            "actual_child_exit_code": constructor_exit, "actual_independent_exit_code": readout_exit,
            "process_record_failure": failure, "status": "COMPLETED" if completed else "FAILED_OR_INCOMPLETE",
            "all_requested_study_completed": construction_ok,
            "all_requested_checks_passed": independent.get("all_requested_checks_passed", False) if independent is not None else False,
            "population_ood_calibration_or_formal_rplus_validated": False})
    return 0 if completed else constructor_exit if constructor_exit not in (0, None) else readout_exit if readout_exit not in (0, None) else 3


if __name__ == "__main__":
    raise SystemExit(main())
