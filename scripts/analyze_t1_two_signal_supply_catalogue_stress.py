#!/usr/bin/env python3
"""Independent new-truth physical and fixed-catalogue measurement readout.

No traffic constructor or inference module is imported. Retained old candidates
are used without repeating their completed physical evaluation.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

import numpy as np

import analyze_t1_two_signal_finite_measurement as finite
from analyze_t1_two_signal_supply_loss_reference import (
    AffineCurve, grid_capacities, independent_godunov_arrays, physics,
    verify_reference_arm,
)

ROOT = Path(__file__).resolve().parents[1]
CASE = "INTERMEDIATE_LOSS_INTERMEDIATE_RESTORATION"
need, equal = finite.need, finite.equal


def truth_design(config, base):
    altered = deepcopy(base)
    stages = [{"start_s": a, "end_s": b, "capacity_fraction": fraction}
              for a, b, fraction in config["new_truth"]["capacity_fraction_stages"]]
    next(arm for arm in altered["arms"] if arm["arm_id"] == "EVENT_INTERNAL_CLOSURE")["capacity_stages"] = stages
    return altered, stages


def verify_new_ctm(data, grid, design, check=lambda: None):
    """Recalculate every saved new step, not a new traffic trajectory."""
    vq, wq, jamq, cq, dq, lengths = physics(design)
    v, w, jam, c, demand = map(float, (vq, wq, jamq, cq, dq))
    dxq, dtq = Q(grid["dx_m"]), Q(grid["dt_s"])
    dx, dt = float(dxq), float(dtq)
    horizon = Q(design["horizon_seconds"])
    tolerance = float(Q(design["numerics"]["physical_tolerance"]))
    need("unchanged fine grid and CFL", dxq == Q("25/4") and dtq == Q("1/4")
         and vq * dtq / dxq == Q(5, 9) and wq * dtq / dxq == Q(1, 6))
    counts = [int(length / dxq) for length in lengths]
    need("physical and internal cells tile segments", all(n * dxq == length for n, length in zip(counts, lengths)))
    offsets = np.array([0, *np.cumsum(counts)], dtype=int)
    time, states = data["time_s"], data["step_density_veh_per_m"]
    steps = int(horizon / dtq)
    need("complete step coordinates", steps * dtq == horizon
         and np.array_equal(time, np.arange(steps + 1) * dt)
         and np.array_equal(data["step_time_start_s"], time[:-1])
         and np.array_equal(data["step_time_end_s"], time[1:])
         and np.array_equal(data["segment_cell_offsets"], offsets)
         and states.shape == (steps + 1, int(offsets[-1]))
         and np.array_equal(data["segment_lengths_m"], list(map(float, lengths)))
         and float(data["dx_m"]) == dx and float(data["dt_s"]) == dt)
    need("finite new arrays", all(np.all(np.isfinite(value)) for value in data.values()))
    need("empty initial traffic and counts", np.all(states[0] == 0.)
         and np.all(data["node_cumulative_veh"][0] == 0.) and data["unadmitted_veh"][0] == 0.)
    need("density invariant domain", np.min(states) >= -tolerance and np.max(states) <= jam + tolerance)
    check()
    caps = grid_capacities(time, design, "EVENT_INTERNAL_CLOSURE")
    sending, receiving, nominal, flux, updated, all_flux = independent_godunov_arrays(
        states, offsets, v, w, jam, c, demand, caps, dt, dx)
    residuals = {}
    def close(name, recorded, expected):
        need(name + " dimensions", recorded.shape == expected.shape)
        error = float(np.max(np.abs(recorded - expected)))
        residuals[name] = error
        need(name, np.isfinite(error) and error <= tolerance)
    for key, expected in (("node_sending_veh_per_s", sending), ("node_receiving_veh_per_s", receiving),
                          ("node_nominal_service_veh_per_s", caps), ("node_nominal_permitted_sending_veh_per_s", nominal),
                          ("node_flux_veh_per_s", flux), ("node_receiving_reduction_veh_per_s", nominal - flux)):
        close("independent_" + key, data[key], expected)
    close("every_cell_conservative_update", states[1:], updated)
    need("all interface capacity bounds", np.min(all_flux) >= -tolerance and np.max(all_flux) <= c + tolerance)
    need("signal permission and clearances", np.all(np.abs(flux[:, 1:3][caps[:, 1:3] == 0.]) <= tolerance))
    cumulative = data["node_cumulative_veh"]
    close("actual_shared_cumulative_increments", np.diff(cumulative, axis=0), dt * flux)
    inventories = np.column_stack([dx * np.sum(states[:, a:b], axis=1) for a, b in zip(offsets, offsets[1:])])
    close("all_step_segment_inventory", data["segment_inventory_veh"], inventories)
    close("all_step_segment_ledger", inventories, cumulative[:, :-1] - cumulative[:, 1:])
    close("three_physical_road_inventory", data["road_inventory_veh"],
          np.column_stack((inventories[:, 0], inventories[:, 1], inventories[:, 2] + inventories[:, 3])))
    close("attempted_demand_ledger", cumulative[:, 0] + data["unadmitted_veh"], demand * time)
    close("unadmitted_step_increments", np.diff(data["unadmitted_veh"]), dt * (demand - flux[:, 0]))
    need("finite storage and nonnegative unadmitted demand", np.min(inventories) >= -tolerance
         and np.all(inventories <= np.array(list(map(float, lengths))) * jam + tolerance)
         and np.min(data["unadmitted_veh"]) >= -tolerance)
    snapshot_indices = np.rint(data["snapshot_time_s"] / dt).astype(int)
    need("actual snapshot coordinates", np.all(snapshot_indices >= 0) and np.all(snapshot_indices <= steps)
         and np.array_equal(data["snapshot_time_s"], time[snapshot_indices]))
    close("snapshot_matches_saved_step", data["density_veh_per_m"], states[snapshot_indices])
    close("final_density_matches_last_step", data["final_density_veh_per_m"], states[-1])
    centres = np.concatenate([(np.arange(n) + .5) * dx for n in counts])
    need("local cell centres", np.array_equal(data["cell_center_m"], centres))
    check()
    return {"all_new_ctm_physical_checks_passed": True, "step_count": steps, "cell_count": int(offsets[-1]),
            "maximum_independent_physical_residuals": residuals,
            "minimum_density_veh_per_m": float(np.min(states)), "maximum_density_veh_per_m": float(np.max(states)),
            "final_source_admitted_veh": float(cumulative[-1, 0]), "final_sink_discharged_veh": float(cumulative[-1, -1]),
            "final_inventory_veh": float(np.sum(inventories[-1])), "final_unadmitted_veh": float(data["unadmitted_veh"][-1])}


def bind_library(records, measurement):
    specs = finite.specifications(measurement)
    need("only original eight candidates", len(records) == len(specs))
    horizon = Q(5400)
    for record, spec in zip(records, specs):
        for key, expected in spec.items():
            equal("unchanged candidate " + key, record[key], expected)
    return [[AffineCurve(rows, horizon) for rows in record["boundaries"]] for record in records]


def analyse_study(study, truth_record, records, data, config, measurement, base, check=lambda: None):
    need("fixed case", config["new_truth"]["case_id"] == CASE)
    altered, stages = truth_design(config, base)
    curves = bind_library(records, measurement)
    need("new true capacity history absent from the eight-atom catalogue",
         all(record["capacity_stages"] != stages for record in records))
    equal("retained candidate IDs", study["candidate_ids"], config["frozen_candidate_origin"]["candidate_ids"])
    exact = verify_reference_arm(truth_record, altered, "EVENT_INTERNAL_CLOSURE", check)
    need("new continuous truth budget", truth_record["elapsed_seconds"] <= 15 and truth_record["analytic_event_count"] <= 20000)
    grid = study["grid_record"]
    need("one completed fixed fine CTM", grid["complete"] and grid["error"] is None
         and grid["npz_filename"] == "truth-fine.npz" and grid["elapsed_seconds"] <= 30
         and Q(str(grid["dx_m"])) == Q(config["new_truth"]["observation_grid"]["cell_length_m"])
         and Q(str(grid["dt_s"])) == Q(config["new_truth"]["observation_grid"]["time_step_s"]))
    ctm = verify_new_ctm(data, grid, altered, check)
    need("completed fine grid description", grid["step_count"] == ctm["step_count"] and grid["cell_count"] == ctm["cell_count"])
    primary = finite.evaluation_truth(data, measurement, altered)
    supply_record = {"capacity_stages": stages}
    secondary = {issue: finite.targets(supply_record, exact["curves"], issue, measurement, altered)
                 for issue in measurement["issue_times_s"]}
    equal("primary new fine CTM evaluation truth", study["primary_truth"], primary)
    equal("secondary continuous evaluation-only truth", study["secondary_truth"], secondary)
    order = [(issue, design) for issue in measurement["issue_times_s"] for design in measurement["observations"]["designs"]]
    need("six declared issue-design rows", len(study["measurements"]) == len(order))
    output, prefixes, nested = [], [], {}
    for saved, (issue, design) in zip(study["measurements"], order):
        check()
        equal("fixed issue", saved["issue_time_s"], issue)
        equal("fixed observation design", saved["design_id"], design)
        panel = finite.observation_panel(data, measurement, issue, design, base)
        equal("available input excludes new supply and future truth", saved["observation_panel"], panel)
        need("all observations and past phases available", all(row["available_at_s"] <= float(Q(issue))
             for row in panel["observations"] + panel["phase_history"]))
        if design in nested:
            need("nested observation prefix", panel["observations"][:len(nested[design])] == nested[design])
        nested[design] = panel["observations"]
        post = finite.posterior(records, curves, panel, measurement, base)
        equal("fixed-library independently recomputed posterior", saved["posterior"], post)
        atoms = post["targets_by_candidate"]
        equal("target atoms only from old eight records", saved["target_atoms"], atoms)
        score_rows = {}
        for truth_name, actual in (("primary", primary[issue]), ("secondary", secondary[issue])):
            for predictive, weights in (("prior", [1 / 8] * 8), ("posterior", post["posterior_weights"])):
                key = f"{truth_name}_{predictive}_score"
                score_rows[key] = finite.scores(atoms, weights, actual)
                equal("independent CDF integral " + key, saved[key], score_rows[key])
        if Q(issue) < 2100:
            for initial, conditional in post["conditional_recovery_weights"].items():
                indices = [i for i, r in enumerate(records) if r["initial_capacity_fraction"] == initial]
                predictions = [post["candidate_observation_predictions"][i] for i in indices]
                need("same initial-capacity candidates have exact equal available predictions", predictions == [predictions[0]] * 4)
                equal("early conditional restoration odds equal prior", conditional["weights"], [.25] * 4)
                prefixes.append({"issue_time_s": issue, "design_id": design, "initial_capacity_fraction": initial,
                                 "equal_available_prediction_prefix": True, "conditional_recovery_weights": conditional["weights"]})
        discrepancy = [a - b for a, b in zip(secondary[issue]["state"], primary[issue]["state"])]
        output.append({"issue_time_s": issue, "design_id": design, "observation_count": len(panel["observations"]),
                       "posterior_weights": post["posterior_weights"], "effective_support": post["effective_support"],
                       "conditional_recovery_weights": post["conditional_recovery_weights"],
                       "maximum_standardized_observation_discrepancy": post["maximum_observation_discrepancy"],
                       "maximum_raw_discrepancy_by_channel": post["maximum_raw_discrepancy_by_channel"],
                       "continuous_minus_ctm_normalized_state": discrepancy,
                       "continuous_minus_ctm_inventory_veh": [37.5 * value for value in discrepancy], **score_rows})
    return {"all_requested_checks_passed": True, "new_continuous_truth_physical_readout": exact["summary"],
            "new_fine_ctm_physical_readout": ctm, "measurements": output, "early_equal_prefix_readout": prefixes,
            "old_candidate_physics_repeated": False, "population_ood_or_calibration_validated": False}


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("new physical truth and actual catalogue evidence require the admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, report, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        need("60 s and 512 MiB independent budget", monotonic() - started <= 60 and peak() <= 512 * 1024)
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    origin_commit = None
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        need("fixed catalogue misspecification scope", config["scope"] == "T1_FIXED_SUPPLY_CATALOGUE_MISSPECIFICATION_DEVELOPMENT_ONLY")
        need("fixed independent budget", config["budget"]["maximum_independent_readout_wall_seconds_total"] == 60
             and config["budget"]["maximum_peak_rss_mib"] == 512 and config["budget"]["threads"] == 1)
        measurement = json.loads((ROOT / config["frozen_measurement_design"]).read_text(encoding="utf-8"))
        base = json.loads((ROOT / measurement["base_design_path"]).read_text(encoding="utf-8"))
        origin_commit = config["frozen_candidate_origin"]["source_commit"]
        need("fixed old candidate origin", args.input_run_dir.resolve() == Path(config["frozen_candidate_origin"]["run_dir"]).resolve())
        old = json.loads((args.input_run_dir / "measurement-results/measurement-readout.json").read_text(encoding="utf-8"))
        old_receipt = json.loads((args.input_run_dir / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
        need("old independent completion without repeating it", old["source_commit"] == old_receipt["source_commit"] == origin_commit
             and old["all_requested_candidates_completed"] and old_receipt["all_requested_checks_passed"] and old_receipt["error"] is None)
        summary = json.loads((args.study_run_dir / "study-summary.json").read_text(encoding="utf-8"))
        need("new study completed in this source allocation", summary["all_requested_study_completed"]
             and summary["source_commit"] == args.source_commit and summary["input_source_commit"] == origin_commit
             and summary["error"] is None and summary["environment"]["measurement_allocation_id"] == args.allocation_id
             and summary["new_exact_truth_solution_count"] == 1 and summary["new_ctm_solution_count"] == 1
             and summary["new_candidate_solution_count"] == 0)
        study = json.loads((args.study_run_dir / "study-readout.json").read_text(encoding="utf-8"))
        exact = json.loads((args.study_run_dir / "truth-boundaries.json").read_text(encoding="utf-8"))
        need("one declared new physical case", exact["case_id"] == CASE)
        with np.load(args.study_run_dir / "truth-fine.npz", allow_pickle=False) as archive:
            arrays = {key: archive[key] for key in archive.files}
        report = analyse_study(study, exact["record"], old["candidates"], arrays, config, measurement, base, guard)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and report.get("all_requested_checks_passed") is True
    metadata = {"source_commit": args.source_commit, "input_source_commit": origin_commit,
                "case_id": CASE, "scope": "T1_FIXED_SUPPLY_CATALOGUE_MISSPECIFICATION_DEVELOPMENT_ONLY",
                "environment": finite.environment(args.allocation_id), "error": error, "all_requested_checks_passed": complete,
                "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
                "formal_gp3_rplus_rw2700_or_real_validation": False}
    finite.write_new(args.output_dir / "independent-readout.json", {**metadata, **report})
    finite.write_new(args.output_dir / "independent-summary.json", {**metadata,
        "measurements": report.get("measurements", []), "early_equal_prefix_readout": report.get("early_equal_prefix_readout", []),
        "new_continuous_truth_physical_checks_passed": report.get("new_continuous_truth_physical_readout", {}).get("all_exact_interval_checks_passed", False),
        "new_fine_ctm_physical_checks_passed": report.get("new_fine_ctm_physical_readout", {}).get("all_new_ctm_physical_checks_passed", False),
        "old_candidate_physics_repeated": False, "population_ood_or_calibration_validated": False})
    print(json.dumps({"all_requested_checks_passed": complete, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-run-dir", "study-run-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
