#!/usr/bin/env python3
"""Independent four-duration endpoint and open-loop predictor readout."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from copy import deepcopy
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
from analyze_t1_two_signal_supply_catalogue_stress import verify_new_ctm
from analyze_t1_two_signal_supply_loss_reference import (
    AffineCurve, analyze_ctm, equal_before_event, need, verify_reference_arm, write_new,
)

ARM_IDS = ("D060", "D180", "D300", "D420")
METHODS = ("mean_demand_storage", "phase_causal_storage")
NODES = ("J2", "J1")
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


def arm_design(config, base, duration):
    """Overlay one prescribed duration on the unchanged completed base design."""
    duration, onset, horizon = Q(duration), Q(config["event_start_s"]), Q(config["horizon_s"])
    altered = deepcopy(base)
    event = deepcopy(next(row for row in base["arms"] if row["arm_id"] != "NO_EVENT"))
    event["arm_id"] = "EVENT_INTERNAL_CLOSURE"
    event["capacity_stages"] = [
        {"start_s": "0", "end_s": str(onset), "capacity_fraction": "1"},
        {"start_s": str(onset), "end_s": str(onset + duration), "capacity_fraction": "0"},
        {"start_s": str(onset + duration), "end_s": str(horizon), "capacity_fraction": "1"},
    ]
    altered["arms"] = [event]
    altered["grids"] = [deepcopy(config["grid"])]
    altered["readout"]["fixed_comparison_windows_s"] = deepcopy(config["readout"]["continuous_windows_s"])
    return altered


def _curve(rows, horizon):
    return AffineCurve([{"start_s": a, "end_s": b, "initial_count_veh": count,
                         "rate_veh_per_s": rate} for a, b, count, rate in rows], horizon)


def independent_service_curve(arrivals, stages):
    """Evaluate the scalar min-plus service relation without predictor code."""
    stages = [tuple(map(Q, row)) for row in stages]
    previous = Q(0)
    for start, end, rate in stages:
        need("contiguous nonnegative independent service", start == previous and end > start and rate >= 0)
        previous = end
    need("service and arrival horizons agree", previous == arrivals.horizon)
    service_starts = [row[0] for row in stages]
    cuts = sorted(set(arrivals.starts + service_starts + [arrivals.horizon]))
    rows, departed = [], Q(0)
    for start, end in zip(cuts, cuts[1:]):
        incoming = arrivals.rate(start)
        capacity = stages[bisect_right(service_starts, start) - 1][2]
        backlog = arrivals.value(start) - departed
        need("nonnegative independent scalar backlog", backlog >= 0)
        if backlog > 0 and capacity > incoming:
            empty = start + backlog / (capacity - incoming)
        else:
            empty = end
        cut = min(empty, end)
        rate = capacity if backlog > 0 else min(capacity, incoming)
        if cut > start:
            rows.append((start, cut, departed, rate))
            departed += (cut - start) * rate
        if cut < end:
            rows.append((cut, end, departed, incoming))
            departed += (end - cut) * incoming
    return _curve(rows, arrivals.horizon)


def independent_positive_intervals(left, right, *, lag, storage, eligibility,
                                   offset, start, end, cycle, green):
    """Intersect a strict affine pressure inequality with recorded green service."""
    lag, storage, offset, start, end, cycle, green = map(
        Q, (lag, storage, offset, start, end, cycle, green))
    cuts = {start, end}
    cuts.update(t for t in left.starts + eligibility.starts if start < t < end)
    cuts.update(t + lag for t in right.starts if start < t + lag < end)
    for k in range(int((start - offset) // cycle) - 1, int((end - offset) // cycle) + 2):
        cuts.update(t for t in (offset + k * cycle, offset + k * cycle + green) if start < t < end)
    intervals = []
    ordered = sorted(cuts)
    for lower, upper in zip(ordered, ordered[1:]):
        middle = (lower + upper) / 2
        if (middle - offset) % cycle >= green or eligibility.rate(middle) <= 0:
            continue
        e0 = left.value(lower) - right.value(lower - lag) - storage
        e1 = left.value(upper) - right.value(upper - lag) - storage
        if max(e0, e1) <= 0:
            continue
        a, b = lower, upper
        if e0 <= 0:
            a = lower - e0 * (upper - lower) / (e1 - e0)
        if e1 <= 0:
            b = lower - e0 * (upper - lower) / (e1 - e0)
        if b > a:
            if intervals and intervals[-1][1] == a:
                intervals[-1][1] = b
            else:
                intervals.append([a, b])
    return intervals


def independent_predictions(base_curves, config, base, duration):
    """Recalculate both frozen formulas from old curves and prescribed exposure."""
    horizon, onset, duration = Q(config["horizon_s"]), Q(config["event_start_s"]), Q(duration)
    need("one of four prescribed durations", str(duration) in config["closure_durations_s"])
    need("five complete old no-event boundaries", len(base_curves) == 5
         and all(curve.horizon == horizon for curve in base_curves))
    capacity = Q(base["fundamental_diagram"]["capacity_veh_per_s"])
    demand = Q(base["source"]["demand_veh_per_s"])
    service = [(Q(0), onset, capacity), (onset, onset + duration, Q(0)),
               (onset + duration, horizon, capacity)]
    point = base_curves[config["comparators"]["baseline_point_arrival_boundary_index"]]
    phase_departure = independent_service_curve(point, service)
    mean_arrival = _curve([(Q(0), horizon, Q(0), demand)], horizon)
    mean_departure = independent_service_curve(mean_arrival, service)
    cycle = Q(base["signals"]["cycle_seconds"])
    green = Q(base["signals"]["permitted_local_interval_seconds"][1])
    result = {name: {} for name in METHODS}
    for prefix in config["prefixes"]:
        node, index = prefix["node_id"], prefix["baseline_boundary_index"]
        initial = base_curves[index].value(onset) - point.value(onset)
        need("fixed event-time baseline prefix inventory", initial == Q(prefix["initial_inventory_veh"]))
        specifications = (
            (METHODS[0], mean_arrival, mean_departure, Q(0), Q(prefix["storage_veh"]) - initial),
            (METHODS[1], base_curves[index], phase_departure,
             Q(prefix["backward_time_s"]), Q(prefix["storage_veh"])),
        )
        for name, left, right, lag, storage in specifications:
            intervals = independent_positive_intervals(
                left, right, lag=lag, storage=storage, eligibility=base_curves[index],
                offset=prefix["signal_offset_s"], start=onset, end=horizon,
                cycle=cycle, green=green)
            result[name][node] = {
                "predicted_receiving_loss": bool(intervals),
                "first_interval_s": list(map(str, intervals[0])) if intervals else None,
                "positive_pressure_intervals_s": [list(map(str, row)) for row in intervals],
                "exact_physical_receiving_equivalence_claimed": False,
            }
    return result


def node_pattern(first_times):
    j2, j1 = (first_times[node] for node in NODES)
    if j2 is None and j1 is None:
        return "NONE"
    if j1 is None:
        return "J2_ONLY"
    if j2 is None:
        return "J1_ONLY"
    if j2 < j1:
        return "J2_BEFORE_J1"
    if j1 < j2:
        return "J1_BEFORE_J2"
    return "SIMULTANEOUS"


def compare_predictions(predictions, references, tolerance):
    """Return 16 raw occurrence/timing rows and separate aggregate judgments."""
    tolerance = Q(tolerance)
    rows, summaries = [], {}
    for method in METHODS:
        pattern_rows, timing = [], []
        for arm_id in ARM_IDS:
            observed = {node: references[arm_id]["summary"]["nodes"][node]["first_positive_loss_interval_s"]
                        for node in NODES}
            observed_times = {node: None if observed[node] is None else Q(observed[node][0]) for node in NODES}
            predicted_times = {}
            for node in NODES:
                prediction = predictions[arm_id][method][node]
                predicted_times[node] = (None if prediction["first_interval_s"] is None
                                         else Q(prediction["first_interval_s"][0]))
                both = observed_times[node] is not None and predicted_times[node] is not None
                error = abs(predicted_times[node] - observed_times[node]) if both else None
                within = None if error is None else error <= tolerance
                if error is not None:
                    timing.append(within)
                rows.append({
                    "arm_id": arm_id, "duration_s": str(int(arm_id[1:])), "comparator": method,
                    "node_id": node, "observed_receiving_loss": observed_times[node] is not None,
                    "predicted_receiving_loss": predicted_times[node] is not None,
                    "occurrence_match": (observed_times[node] is None) == (predicted_times[node] is None),
                    "observed_first_time_s": None if observed_times[node] is None else str(observed_times[node]),
                    "predicted_first_time_s": None if predicted_times[node] is None else str(predicted_times[node]),
                    "first_time_absolute_error_s": None if error is None else str(error),
                    "first_time_within_tolerance": within,
                })
            observed_pattern, predicted_pattern = node_pattern(observed_times), node_pattern(predicted_times)
            pattern_rows.append({"arm_id": arm_id, "observed_node_pattern": observed_pattern,
                                 "predicted_node_pattern": predicted_pattern,
                                 "ordering_or_missing_pattern_match": observed_pattern == predicted_pattern})
        method_rows = [row for row in rows if row["comparator"] == method]
        occurrence = all(row["occurrence_match"] for row in method_rows)
        ordering = all(row["ordering_or_missing_pattern_match"] for row in pattern_rows)
        timing_judgment = None if not timing else all(timing)
        summaries[method] = {
            "occurrence_agreement_all_eight": occurrence,
            "ordering_or_missing_pattern_agreement_all_four": ordering,
            "common_occurrence_timing_count": len(timing),
            "all_common_first_times_within_tolerance": timing_judgment,
            "timing_sufficiency": occurrence and ordering and timing_judgment is True,
            "ordering_rows": pattern_rows,
        }
    need("exactly two comparators by four durations by two nodes", len(rows) == 16)
    return rows, summaries


def _exact_cell(arm_id, duration, reference, baseline_curves, design):
    horizon = Q(design["horizon_seconds"])
    demand = Q(design["source"]["demand_veh_per_s"])
    curves = reference["curves"]
    counts = [curve.value(horizon) for curve in curves]
    inventories = [counts[0] - counts[1], counts[1] - counts[2], counts[2] - counts[4]]
    times = {node: (None if reference["summary"]["nodes"][node]["first_positive_loss_interval_s"] is None
                    else Q(reference["summary"]["nodes"][node]["first_positive_loss_interval_s"][0])) for node in NODES}
    return {
        "arm_id": arm_id, "duration_s": str(duration), "cell_type": "CONTINUOUS_REFERENCE",
        "primary_physical_endpoint": True, "node_pattern": node_pattern(times),
        "nodes": reference["summary"]["nodes"],
        "final_node_cumulative_veh": list(map(str, counts)),
        "final_physical_road_inventory_veh": list(map(str, inventories)),
        "final_total_inventory_veh": str(counts[0] - counts[-1]),
        "final_unadmitted_veh": str(demand * horizon - counts[0]),
        "final_cumulative_exit_deficit_from_no_event_veh": str(baseline_curves[-1].value(horizon) - counts[-1]),
        "minimum_delayed_queue_margin_veh": reference["summary"]["minimum_delayed_queue_margin_veh"],
        "minimum_delayed_storage_margin_veh": reference["summary"]["minimum_delayed_storage_margin_veh"],
    }


def _ctm_cell(arm_id, duration, physical, analysis, data):
    times = {node: (None if analysis["nodes"][node]["earliest_micro_gap_diagnostic_s"] is None
                    else Q(str(analysis["nodes"][node]["earliest_micro_gap_diagnostic_s"]))) for node in NODES}
    return {
        "arm_id": arm_id, "duration_s": str(duration), "cell_type": "FINE_CTM_DIAGNOSTIC",
        "primary_physical_endpoint": False, "micro_gap_is_finite_front_arrival": False,
        "node_micro_gap_pattern": node_pattern(times), "nodes": analysis["nodes"],
        "maximum_independent_physical_residuals": physical["maximum_independent_physical_residuals"],
        "maximum_common_1s_node_cumulative_error_veh": analysis["maximum_common_1s_node_cumulative_error_veh"],
        "final_node_cumulative_veh": data["node_cumulative_veh"][-1].tolist(),
        "final_physical_road_inventory_veh": data["road_inventory_veh"][-1].tolist(),
        "final_total_inventory_veh": physical["final_inventory_veh"],
        "final_unadmitted_veh": physical["final_unadmitted_veh"],
        "step_count": physical["step_count"], "cell_count": physical["cell_count"],
    }


def _environment(allocation):
    return {"hostname": platform.node(), "machine": platform.machine(), "kernel_release": platform.release(),
            "python_executable": sys.executable, "python": sys.version,
            "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)),
            "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS},
            "ppid": os.getppid(), "analysis_allocation_id": allocation}


def run(args):
    if platform.system() != "Linux":
        raise RuntimeError("actual closure-duration readout requires the Linux server")
    import resource
    import signal

    args.output_dir.mkdir(parents=True, exist_ok=False)
    started = monotonic()
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    arms, cells, references, prediction_rows, comparison = {}, [], {}, [], {}
    analyzed_cells, reused_old_completion, error = 0, False, None

    def guard(_signum=None, _frame=None):
        if monotonic() - started > 120 or peak() > 512 * 1024:
            raise RuntimeError("independent duration readout exceeded 120 s or 512 MiB")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        need("same requested analysis allocation",
             os.environ.get("T1_REFERENCE_ALLOCATION_ID") == args.allocation_id)
        config = json.loads(args.config.read_text(encoding="utf-8"))
        budget = config["budget"]
        need("fixed four-duration independent budget", config["closure_durations_s"] == ["60", "180", "300", "420"]
             and budget["maximum_independent_seconds_total"] == 120
             and budget["maximum_peak_rss_mib"] == 512 and budget["threads"] == 1)
        base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
        need("fixed horizon and one fine grid", Q(config["horizon_s"]) == Q(base["horizon_seconds"]) == 5400
             and (Q(config["grid"]["dx_m"]), Q(config["grid"]["dt_s"])) == (Q(25, 4), Q(1, 4)))
        origin = config["origin"]
        need("specified completed no-event directory", args.input_run_dir.resolve() == Path(origin["run_dir"]).resolve())
        host = json.loads((args.input_run_dir / "host-completion.json").read_text(encoding="utf-8"))
        old_done = json.loads((args.input_run_dir / "independent-analysis" / "independent-summary.json").read_text(encoding="utf-8"))
        need("old completed physical evidence is referenced, not repeated",
             host["status"] == "COMPLETED" and host["source"]["commit"] == origin["source_commit"]
             and host["actual_child_exit_code"] == host["actual_independent_exit_code"] == 0
             and old_done["source_commit"] == origin["source_commit"] and old_done["error"] is None
             and old_done["all_requested_cells_analyzed"] and old_done["all_independent_physical_checks_passed"])
        old_record = json.loads((args.input_run_dir / origin["boundary_file"]).read_text(encoding="utf-8"))
        need("old no-event boundary is complete", old_record["status"] == "SERIAL_BOUNDARIES_CLOSED"
             and Q(old_record["completed_until_s"]) == Q(config["horizon_s"]))
        baseline_curves = [AffineCurve(rows, Q(config["horizon_s"])) for rows in old_record["boundaries"]]
        reused_old_completion = True

        construction = json.loads((args.run_dir / "simulation-summary.json").read_text(encoding="utf-8"))
        saved_predictions = json.loads((args.run_dir / "predictions.json").read_text(encoding="utf-8"))
        need("four new solutions completed under this source and allocation",
             construction["source_commit"] == saved_predictions["source_commit"] == args.source_commit
             and construction["input_source_commit"] == saved_predictions["input_source_commit"] == origin["source_commit"]
             and construction["environment"]["t1_reference_allocation_id"] == args.allocation_id
             and construction["error"] is None and construction["all_requested_construction_completed"]
             and construction["actual_new_reference_count"] == construction["actual_new_ctm_count"] == 4
             and not construction["old_traffic_resolved_again"]
             and saved_predictions["new_traffic_solutions_before_prediction_write"] == 0
             and list(construction["arms"]) == list(saved_predictions["predictions"]) == list(ARM_IDS))
        independently_recalculated = {}
        for arm_id, duration in zip(ARM_IDS, config["closure_durations_s"]):
            guard()
            independently_recalculated[arm_id] = independent_predictions(baseline_curves, config, base, duration)
            need("saved pre-traffic predictions equal independent formulas",
                 saved_predictions["predictions"][arm_id] == independently_recalculated[arm_id])
            design = arm_design(config, base, duration)
            record = json.loads((args.run_dir / f"{arm_id}_reference-boundaries.json").read_text(encoding="utf-8"))
            registered = construction["arms"][arm_id]
            need("registered completed event reference", registered["complete"] is True
                 and registered["reference"]["status"] == record["status"] == "SERIAL_BOUNDARIES_CLOSED"
                 and registered["reference"]["error"] == record["error"] is None
                 and Q(registered["reference"]["completed_until_s"]) == Q(record["completed_until_s"]) == 5400)
            reference = verify_reference_arm(record, design, "EVENT_INTERNAL_CLOSURE", guard)
            equal_before_event(baseline_curves, reference["curves"], Q(config["event_start_s"]), guard)
            references[arm_id] = reference
            exact_cell = _exact_cell(arm_id, duration, reference, baseline_curves, design)
            cells.append(exact_cell)
            analyzed_cells += 1

            grid_rows = registered["grid_results"]
            need("one registered completed fine CTM", len(grid_rows) == 1 and grid_rows[0]["complete"] is True
                 and grid_rows[0]["error"] is None and grid_rows[0]["grid_id"] == config["grid"]["grid_id"])
            grid = grid_rows[0]
            with np.load(args.run_dir / grid["npz_filename"], allow_pickle=False) as archive:
                data = {key: archive[key] for key in archive.files}
            physical = verify_new_ctm(data, config["grid"], design, guard)
            need("registered fine-grid dimensions", grid["step_count"] == physical["step_count"]
                 and grid["cell_count"] == physical["cell_count"])
            common = np.asarray([[float(curve.value(Q(t))) for curve in reference["curves"]]
                                 for t in range(5401)])
            numerical = analyze_ctm(data, config["grid"], design, "EVENT_INTERNAL_CLOSURE",
                                    reference, common, guard)
            ctm_cell = _ctm_cell(arm_id, duration, physical, numerical, data)
            cells.append(ctm_cell)
            analyzed_cells += 1
            arms[arm_id] = {"duration_s": duration, "continuous_reference": exact_cell,
                            "fine_ctm_diagnostic": ctm_cell}
            del data, common
        prediction_rows, comparison = compare_predictions(
            independently_recalculated, references, config["readout"]["first_time_absolute_error_tolerance_s"])
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)

    cells_complete = analyzed_cells == 8
    passed = error is None and cells_complete and len(prediction_rows) == 16
    summary = {
        "scope": "INDEPENDENT_T1_TWO_SIGNAL_CLOSURE_DURATION_READOUT",
        "source_commit": args.source_commit, "input_source_commit": config["origin"]["source_commit"] if "config" in locals() else None,
        "input_run_dir": str(args.input_run_dir), "run_dir": str(args.run_dir),
        "all_requested_checks_passed": passed, "all_requested_cells_analyzed": cells_complete,
        "all_independent_physical_checks_passed": cells_complete, "analyzed_cell_count": analyzed_cells,
        "old_no_event_completed_evidence_reused": reused_old_completion,
        "old_no_event_physical_readout_repeated": False,
        "continuous_reference_is_primary_endpoint": True,
        "fine_ctm_micro_gap_is_diagnostic_only": True,
        "predictor_occurrence_and_timing_rows": prediction_rows,
        "predictor_comparison": comparison, "arms": arms, "error": error,
        "actual_readout_wall_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
        "scientific_status": "FOUR_DURATION_ENDPOINTS_AND_COMPARATORS_READ_OUT" if passed else "PARTIAL_DURATION_READOUT_UNRESOLVED",
        "full_t1_or_gp2_validated": False,
        "environment": _environment(args.allocation_id),
    }
    source = {
        "scope": summary["scope"], "source_commit": args.source_commit,
        "units": {"time": "s", "count": "veh", "flow": "veh/s", "density": "veh/m"},
        "continuous_reference_is_primary_endpoint": True,
        "fine_ctm_micro_gap_is_diagnostic_only": True,
        "cells": cells, "predictor_occurrence_and_timing_rows": prediction_rows,
        "predictor_comparison": comparison, "error": error,
    }
    write_new(args.output_dir / "independent-summary.json", summary)
    write_new(args.output_dir / "scientific-source-data.json", source)
    print(json.dumps({"scientific_status": summary["scientific_status"], "error": error,
                      "analyzed_cell_count": analyzed_cells}))
    return 0 if passed else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-run-dir", "run-dir", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--allocation-id", required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
