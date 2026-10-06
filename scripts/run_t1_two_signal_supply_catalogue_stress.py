#!/usr/bin/env python3
"""Server-only one new supply history against the unchanged eight-atom model."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.serial_signal_reference import (
    RateProfile, RateSegment, SerialBudget, SerialDesign, serial_boundary_record,
    solve_serial_reference, UnresolvedSerialReference,
)
from cascade_pinn.physics.serial_signal_ctm import SerialArmBudget, run_grid
from cascade_pinn.observations.finite_supply_measurement import (
    extract_observation_panel, candidate_targets, condition_candidates, score_predictions,
)
from run_t1_two_signal_supply_loss_reference import load_design, write_new

ACK = "ACK_SERVER_ONLY_T1_SUPPLY_CATALOGUE_STRESS"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


def environment(allocation):
    return {"hostname": platform.node(), "machine": platform.machine(), "kernel_release": platform.release(),
            "python_executable": sys.executable, "python": sys.version,
            "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
            "measurement_allocation_id": allocation,
            "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS}}


def prepare_study(config):
    """Read fixed documents and prepare profiles, without solving any traffic."""
    budget, truth = config["budget"], config["new_truth"]
    if (config["scope"] != "T1_FIXED_SUPPLY_CATALOGUE_MISSPECIFICATION_DEVELOPMENT_ONLY"
            or budget["threads"] != 1 or budget["maximum_new_cases"] != 1
            or budget["maximum_exact_truth_wall_seconds"] != 15
            or budget["maximum_exact_truth_segments_and_root_events"] != 20000
            or budget["maximum_fine_ctm_wall_seconds"] != 30
            or budget["maximum_construction_wall_seconds_total"] != 60
            or budget["maximum_peak_rss_mib"] != 512
            or truth["add_true_supply_to_candidate_library"] or truth["add_noise"]
            or truth["new_ctm_solutions"] != 1 or truth["new_exact_truth_solutions"] != 1
            or truth["new_undisturbed_baseline"]
            or list(map(tuple, truth["capacity_fraction_stages"])) != [
                ("0", "1200", "1"), ("1200", "2100", "1/8"),
                ("2100", "2550", "3/8"), ("2550", "5400", "1")]
            or truth["observation_grid"] != {"cell_length_m": "25/4", "time_step_s": "1/4"}
            or config["frozen_candidate_origin"]["resolve_candidates_again"]
            or config["frozen_candidate_origin"]["recheck_completed_candidate_physics"]):
        raise ValueError("registered single-history scope, physical inputs or budget changed")
    measurement = json.loads((ROOT / config["frozen_measurement_design"]).read_text(encoding="utf-8"))
    base, parameters, references = load_design(ROOT / measurement["base_design_path"])
    reference = references[measurement["origin"]["arm_id"]]
    stages = [{"start_s": a, "end_s": b, "capacity_fraction": fraction}
              for a, b, fraction in truth["capacity_fraction_stages"]]
    caps = list(reference.node_caps)
    caps[3] = RateProfile(tuple(RateSegment(Q(stage["start_s"]), Q(stage["end_s"]),
        reference.links[0].capacity * Q(stage["capacity_fraction"])) for stage in stages))
    new_design = SerialDesign(reference.links, tuple(caps), reference.horizon, reference.signal_nodes)
    return measurement, base, parameters, new_design, stages


def read_candidates(input_dir, config):
    """Read the already completed candidate catalogue, not its old physical data."""
    origin = config["frozen_candidate_origin"]
    if input_dir.resolve() != Path(origin["run_dir"]).resolve():
        raise ValueError("candidate origin differs from the fixed completed run")
    summary = json.loads((input_dir / "measurement-results/measurement-summary.json").read_text(encoding="utf-8"))
    receipt = json.loads((input_dir / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
    readout = json.loads((input_dir / "measurement-results/measurement-readout.json").read_text(encoding="utf-8"))
    if (summary["source_commit"] != origin["source_commit"] or receipt["source_commit"] != origin["source_commit"]
            or readout["source_commit"] != origin["source_commit"]
            or not summary["all_requested_candidates_completed"] or not receipt["all_requested_checks_passed"]
            or summary["error"] is not None or receipt["error"] is not None
            or [row["candidate_id"] for row in readout["candidates"]] != origin["candidate_ids"]):
        raise ValueError("fixed candidate catalogue lacks its recorded completion and independent readout")
    return readout["candidates"]


def road_storages(base):
    jam = Q(base["fundamental_diagram"]["jam_density_veh_per_m"])
    lengths = [Q(link["length_m"]) for link in base["computational_links"]]
    return np.asarray(list(map(float, (jam * lengths[0], jam * lengths[1], jam * (lengths[2] + lengths[3])))))


def evaluation_truth(arrays, record, stages, measurement, base):
    """Separate actual CTM inventories and continuous targets from measured input."""
    secondary, primary, discrepancies = {}, {}, {}
    truth_record = {**record, "capacity_stages": stages}
    storages = road_storages(base)
    for issue in measurement["issue_times_s"]:
        indices = np.flatnonzero(arrays["time_s"] == float(Q(issue)))
        if len(indices) != 1:
            raise ValueError("new fine CTM truth is missing an actual issue-time state")
        secondary[issue] = candidate_targets(truth_record, Q(issue), measurement, base)
        state = arrays["road_inventory_veh"][indices[0]] / storages
        primary[issue] = {"state": state.tolist(), "severity": secondary[issue]["severity"],
                          "recovery": secondary[issue]["recovery"]}
        difference = np.asarray(secondary[issue]["state"]) - state
        discrepancies[issue] = {"normalized_road_inventory": difference.tolist(),
                                "road_inventory_veh": (difference * storages).tolist()}
    return primary, secondary, discrepancies


def construct_measurements(candidates, arrays, measurement, base, primary, secondary, guard, rows):
    """Condition the unchanged atoms only on the new available observations."""
    for issue in measurement["issue_times_s"]:
        atoms = [candidate_targets(candidate, Q(issue), measurement, base) for candidate in candidates]
        for design_id in measurement["observations"]["designs"]:
            guard()
            panel = extract_observation_panel(arrays, measurement, Q(issue), design_id, base)
            posterior = condition_candidates(candidates, panel, measurement, base)
            weights = posterior["posterior_weights"]
            rows.append({"issue_time_s": issue, "design_id": design_id, "observation_panel": panel,
                         "posterior": posterior, "target_atoms": atoms,
                         "primary_prior_score": score_predictions(atoms, [1 / 8] * 8, primary[issue]),
                         "primary_posterior_score": score_predictions(atoms, weights, primary[issue]),
                         "secondary_prior_score": score_predictions(atoms, [1 / 8] * 8, secondary[issue]),
                         "secondary_posterior_score": score_predictions(atoms, weights, secondary[issue])})
    return rows


def grid_record(result, budget, peak):
    return {"grid_id": "CTM_6_25M_0_25S", "dx_m": "25/4", "dt_s": "1/4",
            "npz_filename": "truth-fine.npz", "complete": result.complete, "status": result.status,
            "error": result.error, "step_count": int(len(result.arrays["step_time_start_s"])),
            "cell_count": int(result.arrays["step_density_veh_per_m"].shape[1]),
            "step_density_bytes": int(result.arrays["step_density_veh_per_m"].nbytes),
            "physical_checks": result.physical_checks, "diagnostics": result.diagnostics,
            "completed_until_s": float(result.arrays["time_s"][-1]),
            "elapsed_seconds": budget.elapsed_seconds, "process_peak_rss_mib": peak() / 1024}


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("supply catalogue stress requires its admitted server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    measurement, base, parameters, design, stages = prepare_study(config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started = monotonic()
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    primary, secondary, discrepancies, measurements = {}, {}, {}, []
    record, grid, candidates, error = None, None, [], None
    exact_count, ctm_count = 0, 0

    def guard(_signum=None, _frame=None):
        if monotonic() - started > 60 or peak() > 512 * 1024:
            raise UnresolvedSerialReference("supply stress construction exceeded 60 s or 512 MiB")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            candidates = read_candidates(args.input_run_dir, config)
            guard()
            exact_count += 1
            solution = solve_serial_reference(design, SerialBudget(20000, 15., 512., peak))
            record = serial_boundary_record(solution)
            write_new(args.output_dir / "truth-boundaries.json", {"case_id": config["new_truth"]["case_id"], "record": record})
            log.write(f"{datetime.now(timezone.utc).isoformat()} new continuous truth {record['status']}\n")
            if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
                raise RuntimeError("new continuous truth unresolved: " + str(record["error"]))
            guard()
            ctm_count += 1
            fine_budget = SerialArmBudget(30., 512., peak)
            point_stages = tuple(tuple(float(Q(value)) for value in stage)
                                 for stage in config["new_truth"]["capacity_fraction_stages"])
            result = run_grid(parameters, config["new_truth"]["case_id"], 6.25, .25, float(design.horizon),
                              np.arange(0, float(design.horizon) + 1, 10), fine_budget,
                              float(Q(base["numerics"]["physical_tolerance"])), point_capacity_stages=point_stages)
            np.savez_compressed(args.output_dir / "truth-fine.npz", **result.arrays)
            grid = grid_record(result, fine_budget, peak)
            log.write(f"{datetime.now(timezone.utc).isoformat()} new fine CTM truth {grid['status']}\n")
            if not result.complete or not all(result.physical_checks.values()):
                raise RuntimeError("new fine CTM truth prefix failed: " + str(result.error))
            fine_budget.check()
            guard()
            primary, secondary, discrepancies = evaluation_truth(result.arrays, record, stages, measurement, base)
            construct_measurements(candidates, result.arrays, measurement, base, primary, secondary, guard, measurements)
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and exact_count == ctm_count == 1 and len(measurements) == 6
        summary = {"scope": config["scope"], "source_commit": args.source_commit,
                   "input_source_commit": config["frozen_candidate_origin"]["source_commit"],
                   "input_run_dir": str(args.input_run_dir), "config_path": str(args.config),
                   "environment": environment(args.allocation_id),
                   "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
                   "error": error, "all_requested_study_completed": complete,
                   "new_exact_truth_solution_count": exact_count, "new_ctm_solution_count": ctm_count,
                   "new_candidate_solution_count": 0, "measurement_panel_count": len(measurements),
                   "scientific_status": "SUPPLY_CATALOGUE_STRESS_CONSTRUCTED_PENDING_INDEPENDENT_READOUT" if complete
                                        else "SUPPLY_CATALOGUE_STRESS_UNRESOLVED",
                   "formal_rplus_result_changed": False, "rw2700_enabled": False,
                   "gp3_pinn_or_real_validation": False}
        write_new(args.output_dir / "study-readout.json", {**summary,
            "candidate_ids": [candidate["candidate_id"] for candidate in candidates],
            "measurements": measurements, "primary_truth": primary, "secondary_truth": secondary,
            "continuous_minus_ctm_state_discrepancy": discrepancies, "grid_record": grid})
        small_reference = ({key: record[key] for key in ("status", "error", "completed_until_s",
                           "analytic_event_count", "elapsed_seconds")} if record is not None else None)
        write_new(args.output_dir / "study-summary.json", {**summary, "truth_reference": small_reference, "grid_record": grid})
        log.write(f"{datetime.now(timezone.utc).isoformat()} {summary['scientific_status']}\n")
    print(json.dumps({key: summary[key] for key in ("all_requested_study_completed", "new_exact_truth_solution_count",
                                                  "new_ctm_solution_count", "new_candidate_solution_count", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-run-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
