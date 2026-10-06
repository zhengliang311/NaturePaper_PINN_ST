#!/usr/bin/env python3
"""Independent server-only finite-candidate measurement readout.

Reads retained curves and observations; imports neither the new constructor nor
the inference module. Local tests use only hand-set finite curves and arrays.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
import json
import math
import os
from pathlib import Path
import platform
import sys
from time import monotonic

import numpy as np

from analyze_t1_two_signal_supply_loss_reference import (
    AffineCurve, physics, reference_count, verify_reference_arm,
)

ROOT = Path(__file__).resolve().parents[1]
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")
ARRAY_KEYS = ("time_s", "node_cumulative_veh", "step_density_veh_per_m",
              "road_inventory_veh", "segment_cell_offsets", "dx_m")
COMPONENTS = ("state", "severity", "recovery")


def need(name, condition):
    if not condition:
        raise ValueError(name)


def equal(name, recorded, expected):
    """Roundoff-only comparison, not a changed physical or scientific criterion."""
    if isinstance(expected, dict):
        need(name + " fields", isinstance(recorded, dict) and recorded.keys() == expected.keys())
        for key, value in expected.items():
            equal(name + "." + key, recorded[key], value)
    elif isinstance(expected, (list, tuple)):
        need(name + " length", isinstance(recorded, (list, tuple)) and len(recorded) == len(expected))
        for index, value in enumerate(expected):
            equal(name + f"[{index}]", recorded[index], value)
    elif isinstance(expected, float):
        tolerance = 128 * sys.float_info.epsilon
        need(name + " finite arithmetic", isinstance(recorded, (float, int)) and not isinstance(recorded, bool)
             and math.isfinite(recorded) and math.isclose(recorded, expected, rel_tol=tolerance, abs_tol=tolerance))
    else:
        need(name, recorded == expected)


def specifications(config):
    """Independent enumeration of exactly the predeclared eight trajectories."""
    library, result = config["candidate_library"], []
    for si, initial in enumerate(library["initial_capacity_fractions"]):
        for profile in library["recovery_profiles"]:
            stages = [{"start_s": "0", "end_s": library["onset_s"], "capacity_fraction": "1"},
                      {"start_s": library["onset_s"], "end_s": "2100", "capacity_fraction": initial}]
            stages += [{"start_s": a, "end_s": b, "capacity_fraction": initial if fraction == "INITIAL" else fraction}
                       for a, b, fraction in profile["stages"]]
            result.append({"candidate_id": f"S{si}_{profile['id']}",
                           "initial_capacity_fraction": initial, "capacity_stages": stages})
    need("eight distinct full capacity trajectories", len(result) == 8
         and len({tuple((Q(s["start_s"]), Q(s["end_s"]), Q(s["capacity_fraction"]))
                        for s in item["capacity_stages"]) for item in result}) == 8)
    return result


def state_index(arrays, time):
    index = int(np.searchsorted(arrays["time_s"], float(time)))
    need("observed time has retained actual state", index < len(arrays["time_s"])
         and float(arrays["time_s"][index]) == float(time))
    return index


def phase_panel(base, start, end):
    signal = base["signals"]
    durations = [Q(str(value)) for value in signal["phase_durations_seconds"]]
    edges, result = [Q(0)], []
    for duration in durations:
        edges.append(edges[-1] + duration)
    cycle = Q(signal["cycle_seconds"])
    for node in base["nodes"][:2]:
        offset = Q(node["offset_seconds"])
        cuts = {start, end}
        for n in range(math.floor((start - offset) / cycle) - 1,
                       math.floor((end - offset) / cycle) + 2):
            cuts.update(offset + n * cycle + edge for edge in edges if start < offset + n * cycle + edge < end)
        ordered = sorted(cuts)
        for a, b in zip(ordered[:-1], ordered[1:]):
            local = ((a + b) / 2 - offset) % cycle
            phase = next(i for i in range(len(durations)) if edges[i] <= local < edges[i + 1])
            result.append({"node_id": node["node_id"], "start_s": float(a), "end_s": float(b),
                           "phase_index": phase, "movement_permitted": phase == 0,
                           "observed_at_s": float(b), "available_at_s": float(b + 5)})
    return result


def observation_panel(arrays, config, issue, design_id, base):
    issue = Q(str(issue))
    schedule, rows = config["observations"], []
    need("declared observation design", design_id in schedule["designs"])
    start, interval = Q(schedule["start_s"]), Q(schedule["interval_s"])
    channels = [(channel, "COUNT_INCREMENT") for channel in schedule["counts"]]
    if design_id == "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES":
        channels += [(channel, "SPATIAL_MEAN_DENSITY") for channel in schedule["densities"]]
    observed, index = start + interval, 0
    while observed <= issue:
        for channel, kind in channels:
            available = observed + Q(channel["available_delay_s"])
            if index % schedule["temporal_retention_every_n"] != channel["retain_remainder"] or available > issue:
                continue
            row = {"channel_id": channel["id"], "kind": kind, "observed_at_s": float(observed),
                   "available_at_s": float(available), "revised_at_s": None}
            at = state_index(arrays, observed)
            if kind == "COUNT_INCREMENT":
                before, node = state_index(arrays, observed - interval), channel["node_index"]
                row.update(node_index=node, interval_start_s=float(observed - interval),
                           working_sigma=float(Q(channel["working_sigma_veh"])),
                           value=float(arrays["node_cumulative_veh"][at, node] - arrays["node_cumulative_veh"][before, node]))
            else:
                segment = channel["segment_index"]
                first, last = map(int, arrays["segment_cell_offsets"][segment:segment + 2])
                left, right, dx = Q(channel["left_m"]), Q(channel["right_m"]), Q(str(float(arrays["dx_m"])))
                overlaps = [max(Q(0), min((cell + 1) * dx, right) - max(cell * dx, left))
                            for cell in range(last - first)]
                need("density footprint fully covered", sum(overlaps, Q(0)) == right - left)
                value = math.fsum(float(overlap) * float(arrays["step_density_veh_per_m"][at, first + cell])
                                  for cell, overlap in enumerate(overlaps)) / float(right - left)
                row.update(segment_index=segment, left_m=float(left), right_m=float(right),
                           working_sigma=float(Q(channel["working_sigma_veh_per_m"])), value=value)
            rows.append(row)
        observed += interval
        index += 1
    report = dict(config["synthetic_report"])
    need("available synthetic initial report", Q(report["available_at_s"]) <= issue)
    signal = base["signals"]
    return {"issue_time_s": float(issue), "design_id": design_id, "report": report, "observations": rows,
            "phase_history": phase_panel(base, start, max(start, issue - 5)),
            "known_fixed_timing_plan": {"cycle_seconds": signal["cycle_seconds"],
                "phase_durations_seconds": signal["phase_durations_seconds"],
                "movement_service_factors": signal["movement_service_factors"],
                "offset_seconds": [node["offset_seconds"] for node in base["nodes"][:2]],
                "assumption": "ISSUE_TIME_KNOWN_FIXED_PLAN_ASSUMED_UNCHANGED"}}


def predict(curves, row, base):
    time = Q(str(row["observed_at_s"]))
    if row["kind"] == "COUNT_INCREMENT":
        curve = curves[row["node_index"]]
        return float(curve.value(time) - curve.value(Q(str(row["interval_start_s"]))))
    v, w, jam, _capacity, _demand, lengths = physics(base)
    segment = row["segment_index"]
    left, right = Q(str(row["left_m"])), Q(str(row["right_m"]))
    values = [reference_count(x, time, curves[segment], curves[segment + 1], lengths[segment], v, w, jam)
              for x in (left, right)]
    return float((values[0] - values[1]) / (right - left))


def capacity(record, time):
    time = Q(str(time))
    stage = next(s for s in record["capacity_stages"] if Q(s["start_s"]) <= time < Q(s["end_s"]))
    return Q(stage["capacity_fraction"])


def targets(record, curves, issue, config, base):
    _v, _w, jam, _capacity, _demand, lengths = physics(base)
    counts = [curve.value(Q(str(issue))) for curve in curves]
    return {"state": [float((counts[a] - counts[b]) / (jam * length))
                      for a, b, length in ((0, 1, lengths[0]), (1, 2, lengths[1]), (2, 4, lengths[2] + lengths[3]))],
            "severity": [float(1 - capacity(record, issue))],
            "recovery": [float(1 - capacity(record, time)) for time in config["targets"]["future_times_s"]]}


def posterior(records, curves, panel, config, base):
    predictions = [[predict(curve, row, base) for row in panel["observations"]] for curve in curves]
    log_likelihood = [-.5 * math.fsum(((prediction - row["value"]) / row["working_sigma"]) ** 2
                      for prediction, row in zip(values, panel["observations"])) for values in predictions]
    def weights(indices):
        largest = max(log_likelihood[i] for i in indices)
        terms = [math.exp(log_likelihood[i] - largest) for i in indices]
        total = math.fsum(terms)
        return [term / total for term in terms]
    probabilities = weights(range(len(records)))
    conditional, standardized, raw = {}, [], {}
    for initial in sorted({r["initial_capacity_fraction"] for r in records}):
        indices = [i for i, r in enumerate(records) if r["initial_capacity_fraction"] == initial]
        conditional[initial] = {"candidate_ids": [records[i]["candidate_id"] for i in indices], "weights": weights(indices)}
    for values in predictions:
        for prediction, row in zip(values, panel["observations"]):
            error = abs(prediction - row["value"])
            standardized.append(error / row["working_sigma"])
            raw[row["channel_id"]] = max(raw.get(row["channel_id"], 0.), error)
    return {"candidate_ids": [r["candidate_id"] for r in records], "prior_weights": [1 / len(records)] * len(records),
            "posterior_weights": probabilities, "log_likelihood": log_likelihood,
            "candidate_observation_predictions": predictions,
            "effective_support": 1 / math.fsum(p * p for p in probabilities), "conditional_recovery_weights": conditional,
            "maximum_observation_discrepancy": max(standardized, default=0.), "maximum_raw_discrepancy_by_channel": raw,
            "targets_by_candidate": [targets(r, c, panel["issue_time_s"], config, base) for r, c in zip(records, curves)]}


def cdf_score(atoms, weights, truth):
    """Integrate (predictive CDF minus observed step CDF)^2, without pair formula."""
    cuts = sorted(set(atoms) | {truth})
    pieces = []
    for left, right in zip(cuts[:-1], cuts[1:]):
        probability = math.fsum(weight for atom, weight in zip(atoms, weights) if atom <= left)
        pieces.append((right - left) * (probability - float(truth <= left)) ** 2)
    return math.fsum(pieces)


def cdf_interval(atoms, weights):
    pairs = sorted(zip(atoms, weights))
    result = []
    for level in (.025, .975):
        running = 0.
        for atom, weight in pairs:
            running += weight
            if running >= level:
                result.append(float(atom))
                break
        else:
            result.append(float(pairs[-1][0]))
    return result


def scores(atoms, weights, truth):
    result = {}
    for component in COMPONENTS:
        values = truth.get(component)
        size = len(atoms[0][component])
        if values is None or len(values) != size or any(value is None for value in values):
            result[component] = {"status": "NOT_EVALUABLE", "mean_crps": None, "targets": []}
            continue
        rows = []
        for index, actual in enumerate(values):
            support = [record[component][index] for record in atoms]
            interval = cdf_interval(support, weights)
            rows.append({"target_index": index, "truth": float(actual), "crps": cdf_score(support, weights, actual),
                         "central_95_interval": interval, "truth_in_interval": bool(interval[0] <= actual <= interval[1]),
                         "predictive_mean": math.fsum(a * p for a, p in zip(support, weights))})
        result[component] = {"status": "EVALUABLE", "mean_crps": math.fsum(r["crps"] for r in rows) / size, "targets": rows}
    complete = all(r["status"] == "EVALUABLE" for r in result.values())
    return {"status": "EVALUABLE" if complete else "NOT_EVALUABLE", "component_scores": result,
            "semantic_component_weights": [1 / 3] * 3,
            "three_component_crps": math.fsum(r["mean_crps"] for r in result.values()) / 3 if complete else None}


def evaluation_truth(arrays, config, base):
    arm = next(a for a in base["arms"] if a["arm_id"] == config["origin"]["arm_id"])
    stages = arm["capacity_stages"]
    result = {}
    for issue in config["issue_times_s"]:
        storage = [Q("37.5")] * 3
        result[issue] = {"state": [float(value) / float(scale) for value, scale in
                                   zip(arrays["road_inventory_veh"][state_index(arrays, issue)], storage)],
                         "severity": [float(1 - capacity({"capacity_stages": stages}, issue))],
                         "recovery": [float(1 - capacity({"capacity_stages": stages}, t)) for t in config["targets"]["future_times_s"]]}
    return result


def analyse_measurement(full, origin, arrays, config, base, check=lambda: None):
    specs, records = specifications(config), full["candidates"]
    need("eight prescribed completed candidates", len(records) == len(specs) and full["all_requested_candidates_completed"]
         and full["new_exact_solution_count"] == 7 and full["new_ctm_solution_count"] == 0 and full["error"] is None)
    curves, physical = [], []
    for record, spec in zip(records, specs):
        check()
        for key, value in spec.items():
            equal("declared candidate " + key, record[key], value)
        reused = record["candidate_id"] == config["origin"]["reuse_original_exact_candidate"]
        need("only original candidate reused", record["new_exact_solution"] == (not reused))
        if reused:
            for key, value in origin.items():
                equal("original completed record reused " + key, record[key], value)
            curves.append([AffineCurve(rows, Q(base["horizon_seconds"])) for rows in record["boundaries"]])
        else:
            altered = deepcopy(base)
            next(a for a in altered["arms"] if a["arm_id"] == config["origin"]["arm_id"])["capacity_stages"] = spec["capacity_stages"]
            report = verify_reference_arm(record, altered, config["origin"]["arm_id"], check)
            curves.append(report["curves"])
            physical.append({"candidate_id": record["candidate_id"], **report["summary"]})
            need("per-candidate prospective event and time budgets", record["analytic_event_count"] <= 20000 and record["elapsed_seconds"] <= 15)
    truth = evaluation_truth(arrays, config, base)
    equal("independent evaluation-only truth", full["evaluation_truth"], truth)
    expected_order = [(issue, design) for issue in config["issue_times_s"] for design in config["observations"]["designs"]]
    need("six fixed issue-design panels", len(full["results"]) == len(expected_order))
    output, prefixes, previous = [], [], {}
    for recorded, (issue, design) in zip(full["results"], expected_order):
        check()
        equal("issue", recorded["issue_time_s"], issue)
        equal("observation design", recorded["design_id"], design)
        panel = observation_panel(arrays, config, issue, design, base)
        equal("available observations, past phase history and known plan only", recorded["observation_panel"], panel)
        need("all input records actually available", all(row["available_at_s"] <= float(Q(issue)) for row in
             panel["observations"] + panel["phase_history"]))
        if design in previous:
            old_rows = previous[design]
            need("nested observation panels without resampling", panel["observations"][:len(old_rows)] == old_rows)
        previous[design] = panel["observations"]
        conditioned = posterior(records, curves, panel, config, base)
        equal("independent finite working posterior", recorded["posterior"], conditioned)
        atoms = conditioned["targets_by_candidate"]
        equal("separate target atoms", recorded["target_atoms"], atoms)
        need("fixed recovery targets have nonconstant prior support", all(
            len({atom["recovery"][index] for atom in atoms}) > 1
            for index in range(len(config["targets"]["future_times_s"]))))
        prior = scores(atoms, [1 / 8] * 8, truth[issue])
        scored = scores(atoms, conditioned["posterior_weights"], truth[issue])
        equal("independent weighted CDF prior scores", recorded["prior_score"], prior)
        equal("independent weighted CDF posterior scores", recorded["posterior_score"], scored)
        if Q(issue) < 2100:
            for initial, group in conditioned["conditional_recovery_weights"].items():
                indices = [i for i, r in enumerate(records) if r["initial_capacity_fraction"] == initial]
                equal("same initial supply has exactly equal available predicted prefix",
                      [conditioned["candidate_observation_predictions"][i] for i in indices],
                      [conditioned["candidate_observation_predictions"][indices[0]]] * 4)
                equal("recovery conditional odds remain prior", group["weights"], [.25] * 4)
                prefixes.append({"issue_time_s": issue, "design_id": design, "initial_capacity_fraction": initial,
                                 "equal_available_observation_prefix": True, "conditional_recovery_weights": group["weights"]})
        output.append({"issue_time_s": issue, "design_id": design, "observation_count": len(panel["observations"]),
                       "effective_support": conditioned["effective_support"],
                       "maximum_standardized_observation_discrepancy": conditioned["maximum_observation_discrepancy"],
                       "maximum_raw_discrepancy_by_channel": conditioned["maximum_raw_discrepancy_by_channel"],
                       "prior_score": prior, "posterior_score": scored,
                       "conditional_recovery_weights": conditioned["conditional_recovery_weights"]})
    return {"new_candidate_physical_readout": physical, "measurements": output, "early_equal_prefix_readout": prefixes,
            "all_requested_checks_passed": True, "original_physical_readout_repeated": False,
            "population_calibration_or_gp3_validated": False}


def environment(allocation):
    return {"hostname": platform.node(), "machine": platform.machine(), "kernel_release": platform.release(),
            "python_executable": sys.executable, "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
            "analysis_allocation_id": allocation, "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS}}


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("real finite measurement readout requires its admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, readout, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        need("independent readout 60 s and 512 MiB budget", monotonic() - started <= 60 and peak() <= 512 * 1024)
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        budget = config["budget"]
        need("fixed independent budget", budget["maximum_independent_readout_wall_seconds_total"] == 60
             and budget["maximum_peak_rss_mib"] == 512 and budget["threads"] == 1)
        base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
        need("fixed original input directory", args.input_run_dir.resolve() == Path(config["origin"]["run_dir"]).resolve())
        receipt = json.loads((args.input_run_dir / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
        old = json.loads((args.input_run_dir / "traffic-results/reference-boundaries.json").read_text(encoding="utf-8"))
        need("original independent completion retained", old["source_commit"] == receipt["source_commit"] == config["origin"]["source_commit"]
             and receipt["all_independent_physical_checks_passed"] and receipt["all_requested_cells_analyzed"])
        full = json.loads((args.measurement_run_dir / "measurement-readout.json").read_text(encoding="utf-8"))
        summary = json.loads((args.measurement_run_dir / "measurement-summary.json").read_text(encoding="utf-8"))
        need("same new source and allocation", full["source_commit"] == summary["source_commit"] == args.source_commit
             and full["input_source_commit"] == config["origin"]["source_commit"]
             and full["environment"]["measurement_allocation_id"] == args.allocation_id)
        for key in ("all_requested_candidates_completed", "new_exact_solution_count", "new_ctm_solution_count", "error"):
            equal("construction summary " + key, summary[key], full[key])
        traffic = args.input_run_dir / "traffic-results"
        filename = f"{config['origin']['arm_id']}_{config['origin']['observation_grid_id']}.npz"
        with np.load(traffic / filename, allow_pickle=False) as archive:
            arrays = {key: archive[key] for key in ARRAY_KEYS}
        readout = analyse_measurement(full, old["arms"][config["origin"]["arm_id"]], arrays, config, base, guard)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and readout.get("all_requested_checks_passed") is True
    metadata = {"source_commit": args.source_commit, "input_source_commit": "e743580820edb0c12d6a3b7a648a22d3dbd4be4b",
                "scope": "T1_TWO_SIGNAL_FINITE_CANDIDATE_MEASUREMENT_DEVELOPMENT_ONLY", "environment": environment(args.allocation_id),
                "all_requested_checks_passed": complete, "error": error, "elapsed_seconds": monotonic() - started,
                "peak_rss_mib": peak() / 1024, "formal_rplus_result_changed": False, "rw2700_enabled": False,
                "gp3_pinn_or_real_validation": False}
    write_new(args.output_dir / "independent-readout.json", {**metadata, **readout})
    small = [{"issue_time_s": r["issue_time_s"], "design_id": r["design_id"], "observation_count": r["observation_count"],
              "effective_support": r["effective_support"], "maximum_standardized_observation_discrepancy": r["maximum_standardized_observation_discrepancy"],
              "maximum_raw_discrepancy_by_channel": r["maximum_raw_discrepancy_by_channel"],
              "prior_three_component_crps": r["prior_score"]["three_component_crps"],
              "posterior_three_component_crps": r["posterior_score"]["three_component_crps"],
              "prior_score": r["prior_score"], "posterior_score": r["posterior_score"],
              "conditional_recovery_weights": r["conditional_recovery_weights"]} for r in readout.get("measurements", [])]
    write_new(args.output_dir / "independent-summary.json", {**metadata, "measurements": small,
              "new_candidate_physical_readout_count": len(readout.get("new_candidate_physical_readout", [])),
              "early_equal_prefix_readout": readout.get("early_equal_prefix_readout", []),
              "original_physical_readout_repeated": False, "population_calibration_or_gp3_validated": False})
    print(json.dumps({"all_requested_checks_passed": complete, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-run-dir", "measurement-run-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
