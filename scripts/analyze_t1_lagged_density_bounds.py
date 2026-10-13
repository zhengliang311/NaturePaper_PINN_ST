#!/usr/bin/env python3
"""Independent delayed-density arithmetic and post-inference boundary projections."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from run_t1_two_signal_finite_measurement import environment
from run_t1_two_signal_supply_loss_reference import write_new

ISSUES = ("1270", "1470", "2170")
DESIGN = "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"
CLOCKS = ((1260, 1200), (1410, 1425), (2160, 2100))
ZONES = (("DENSITY_B", 1, 100, 125, 8, 0, 18),
         ("DENSITY_C_UP", 2, 75, 100, 11, 18, None))
JAM, STORAGE, CAPACITY = Q(3, 20), Q(75, 2), Q(25, 52)
PADDING = Q(1, 2**40)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact(value):
    return Q.from_float(value) if isinstance(value, float) else Q(value)


def service(start, end, offset):
    """Sum overlap with green windows, independent of the constructor primitive."""
    start, end = exact(start), exact(end)
    if start >= end:
        return Q(0)
    if offset is None:
        return (end - start) * CAPACITY
    total = Q(0)
    for cycle in range((start-offset)//60, (end-offset)//60 + 1):
        left, right = offset + cycle*60, offset + cycle*60 + 26
        total += max(Q(0), min(end, right)-max(start, left))
    return CAPACITY * total


def interval_from_density(lo, hi, observed, issue, zone):
    _, _, a, b, _, upstream, downstream = zone
    first_vehicle = observed + Q(250 - b) / Q(125, 9)
    first_vacancy = observed + Q(a) / Q(25, 6)
    outgoing = service(first_vehicle, issue, downstream)
    incoming = service(first_vacancy, issue, upstream)
    return [max(Q(0), 25 * lo - outgoing),
            min(STORAGE, STORAGE - 25 * (JAM - hi) + incoming)], (
                first_vehicle, first_vacancy, outgoing, incoming)


def expected_transport(row, issue, zone):
    channel, road, a, b, delay, _, _ = zone
    observed, available, issue = exact(row["observed_at_s"]), exact(row["available_at_s"]), exact(issue)
    require(row["channel_id"] == channel and row["kind"] == "SPATIAL_MEAN_DENSITY"
            and row["segment_index"] == road and exact(row["left_m"]) == a
            and exact(row["right_m"]) == b and row["sampling_model"] == "TRUNCATED_NORMAL"
            and row.get("revised_at_s") is None and available == observed + delay
            and available <= issue, "density footprint or visibility differs")
    y = exact(row["value"])
    require(Q(0) <= y <= JAM, "density observation outside declared support")
    lo, hi = max(Q(0), y - Q(1, 50) - PADDING), min(JAM, y + Q(1, 50) + PADDING)
    bounds, details = interval_from_density(lo, hi, observed, issue, zone)
    first_vehicle, first_vacancy, outgoing, incoming = details
    return {"channel_id": channel, "road_index": road, "observed_at_s": str(observed),
            "available_at_s": str(available), "age_s": str(issue - observed),
            "density_interval": [str(lo), str(hi)],
            "earliest_vehicle_exit_s": str(first_vehicle), "earliest_vacancy_exit_s": str(first_vacancy),
            "outflow_allowance_veh": str(outgoing), "inflow_allowance_veh": str(incoming),
            "inventory_interval_veh": list(map(str, bounds))}


def verify_inference(readout, inputs, old_counts, config, source_commit, guard=lambda: None):
    """Check all six new intervals and nine intersections without truth access."""
    require(readout["source_commit"] == source_commit and readout["all_requested_checks_passed"]
            and readout["error"] is None and readout["evaluation_labels_read"] is False,
            "new inference is incomplete or accessed evaluation labels")
    require(old_counts["source_commit"] == config["count_source_commit"]
            and old_counts["all_requested_checks_passed"] and old_counts["error"] is None,
            "specified completed count intervals are absent")
    records = readout["results"]
    require([r["issue_time_s"] for r in records] == list(ISSUES), "three fixed issues required")
    wrappers = [p for p in inputs["panels"] if p["event_id"] == "TUNE_00" and p["design_id"] == DESIGN]
    require(len(wrappers) == 3 and len(old_counts["results"]) == 3, "three immutable input panels required")
    prepared = []
    for index, (issue, record) in enumerate(zip(ISSUES, records)):
        guard()
        matches = [p for p in wrappers if exact(p["issue_time_s"]) == Q(issue)]
        old_matches = [p for p in old_counts["results"] if exact(p["issue_time_s"]) == Q(issue)]
        require(len(matches) == len(old_matches) == 1, "issue selection is not unique")
        wrapper, old = matches[0], old_matches[0]
        panel = wrapper["observation_panel"]
        require(wrapper["role"] == "tune" and "evaluation_truth" not in wrapper
                and "evaluation_truth" not in panel and exact(panel["issue_time_s"]) == Q(issue)
                and panel["design_id"] == DESIGN and record["event_id"] == "TUNE_00"
                and record["design_id"] == DESIGN, "inference-only input or event identity differs")
        count_panel = {**panel, "design_id": "BOUNDARY_COUNTS", "observations":
                       [r for r in panel["observations"] if r["kind"] == "COUNT_INCREMENT"]}
        require(old["event_id"] == "TUNE_00" and old["design_id"] == "BOUNDARY_COUNTS"
                and count_panel == old["observation_panel"], "completed count inputs are not the same information")
        method = [m for m in old["methods"] if m["method_id"] == "CAUSAL_COUNTS"]
        require(len(method) == 1 and method[0]["solution"]["status"] == "FEASIBLE",
                "the completed causal count intervals are unavailable")
        counts = method[0]["solution"]["inventory_intervals_veh"]
        require(len(counts) == 3 and all(len(p) == 2 and exact(p[0]) <= exact(p[1]) for p in counts)
                and record["count_intervals_veh"] == counts, "recorded count bounds differ")
        selected, transports = [], []
        for zone, clock in zip(ZONES, CLOCKS[index]):
            eligible = [r for r in panel["observations"] if r["channel_id"] == zone[0]
                        and exact(r["available_at_s"]) <= Q(issue)]
            require(bool(eligible), "density channel unavailable")
            last = max(exact(r["observed_at_s"]) for r in eligible)
            choice = [r for r in eligible if exact(r["observed_at_s"]) == last]
            require(last == clock and len(choice) == 1, "preselected last-visible density clock differs")
            selected.append(choice[0])
            transports.append(expected_transport(choice[0], issue, zone))
        require(record["selected_observations"] == selected and record["transport"] == transports,
                "new density interval or transport calculation differs")
        combined = [[exact(v) for v in pair] for pair in counts]
        for row in transports:
            road = row["road_index"]
            lo, hi = map(exact, row["inventory_interval_veh"])
            combined[road] = [max(combined[road][0], lo), min(combined[road][1], hi)]
        status = "FEASIBLE" if all(lo <= hi for lo, hi in combined) else "INFEASIBLE"
        require(record["combined_intervals_veh"] == [list(map(str, p)) for p in combined]
                and record["status"] == status, "density/count intersection differs")
        prepared.append({"issue_time_s": issue, "selected": selected, "transports": transports,
                         "counts": counts, "combined": combined, "status": status})
    return prepared


def curve_values(boundaries):
    """Only evaluate retained exact coefficients; negative-time counts are zero."""
    require(len(boundaries) == 5, "five original boundaries required")
    curves = [[tuple(Q(r[k]) for k in ("start_s", "end_s", "initial_count_veh", "rate_veh_per_s"))
               for r in curve] for curve in boundaries]
    starts = [[row[0] for row in curve] for curve in curves]
    def value(node, time):
        time = exact(time)
        if time < 0:
            return Q(0)
        index = bisect_right(starts[node], time) - 1
        require(index >= 0, "projection precedes original boundary")
        a, b, initial, rate = curves[node][index]
        require(a <= time <= b, "projection exceeds existing interval")
        return initial + rate * (time - a)
    return value


def zone_density(value, row):
    segment, s = row["segment_index"], exact(row["observed_at_s"])
    length = Q(250) if segment == 1 else Q(125)
    def cumulative(x):
        return min(value(segment, s - x / Q(125, 9)),
                   value(segment + 1, s - (length - x) / Q(25, 6)) + JAM * (length - x))
    return (cumulative(exact(row["left_m"])) - cumulative(exact(row["right_m"]))) / 25


def evaluate(original, prepared, config, guard=lambda: None):
    require(original["source_commit"] == config["origin_source_commit"], "original source differs")
    events = [e for e in original["events"] if e["candidate_id"] == "TUNE_00"]
    require(len(events) == 1, "one original canonical event required")
    value = curve_values(events[0]["boundaries"])
    stream = original["observation_streams"]["TUNE_00"]
    means = original["evaluation_observation_means"]["TUNE_00"]
    require(len(stream) == len(means), "original observation/mean ordering differs")
    density_rows, scientific = [], []
    for item in prepared:
        issue = Q(item["issue_time_s"])
        current = [value(a, issue) - value(b, issue) for a, b in ((0, 1), (1, 2), (2, 4))]
        contains_by_road = {0: True}
        for row, zone, inferred in zip(item["selected"], ZONES, item["transports"]):
            guard()
            matches = [i for i, old in enumerate(stream) if old == row]
            require(len(matches) == 1, "selected density does not match original observation stream")
            mu = zone_density(value, row)
            sampled = exact(means[matches[0]])
            require(Q(0) <= mu <= JAM and abs(mu - sampled) <= PADDING,
                    "original density location conversion exceeds fixed allowance")
            true_bound, _ = interval_from_density(mu, mu, exact(row["observed_at_s"]), issue, zone)
            actual = current[zone[1]]
            require(true_bound[0] <= actual <= true_bound[1],
                    "new transport bound with exact local density excludes current inventory")
            lo, hi = map(exact, inferred["density_interval"])
            contains = lo <= mu <= hi
            contains_by_road[zone[1]] = contains
            dlo, dhi = map(exact, inferred["inventory_interval_veh"])
            if contains:
                require(dlo <= actual <= dhi, "covered local density excludes current inventory")
            density_rows.append({"issue_time_s": str(issue), "channel_id": zone[0],
                "observed_at_s": inferred["observed_at_s"], "available_at_s": inferred["available_at_s"],
                "age_s": inferred["age_s"], "exact_density_veh_per_m": str(mu),
                "sampled_location_veh_per_m": str(sampled), "location_conversion_error": str(abs(mu-sampled)),
                "density_interval": inferred["density_interval"], "density_contained": contains,
                "exact_density_inventory_bound_veh": list(map(str, true_bound)),
                "exact_density_transport_valid": True})
        for road, actual in enumerate(current):
            clo, chi = map(exact, item["counts"][road])
            lo, hi = item["combined"][road]
            nonempty, count_contains = lo <= hi, clo <= actual <= chi
            contained = nonempty and lo <= actual <= hi
            if count_contains and contains_by_road[road]:
                require(contained, "covered count and density bounds exclude current inventory")
            scientific.append({"issue_time_s": float(issue), "road": ("R1", "R2", "R3")[road],
                "count_lower_exact": str(clo), "count_upper_exact": str(chi),
                "density_count_lower_exact": str(lo), "density_count_upper_exact": str(hi),
                "count_width_vehicles": float(chi-clo),
                "density_count_width_vehicles": float(hi-lo) if nonempty else None,
                "width_reduction_vehicles": float((chi-clo)-(hi-lo)) if nonempty else None,
                "nonempty": nonempty, "reference_inventory_exact": str(actual),
                "reference_inventory_vehicles": float(actual), "count_reference_contained": count_contains,
                "density_count_reference_contained": contained})
    return density_rows, scientific


def validate_config(config, base):
    require(config["event_id"] == "TUNE_00" and config["role"] == "tune"
            and config["design_id"] == DESIGN and config["issue_times_s"] == list(ISSUES)
            and config["selected_observed_times_s"] == [list(map(str, row)) for row in CLOCKS]
            and config["count_method_id"] == "CAUSAL_COUNTS", "fixed density comparison differs")
    conf, budget = config["confidence"], config["budget"]
    require(Q(conf["density_sigma_veh_per_m"]) == Q(1, 200)
            and Q(conf["density_radius_veh_per_m"]) == Q(1, 50)
            and Q(conf["density_location_conversion_padding"]) == PADDING
            and conf["unique_density_records"] == 6 and conf["old_poisson_quantities"] == 60,
            "fixed density confidence family differs")
    require(budget["maximum_wall_seconds_per_child"] == 20 and budget["maximum_peak_rss_mib"] == 512
            and budget["maximum_density_records"] == 6 and budget["maximum_inventory_targets"] == 9
            and budget["maximum_new_continuous_solutions"] == budget["maximum_new_ctm_solutions"] == 0,
            "fixed density readout budget differs")
    fd = base["fundamental_diagram"]
    require([Q(fd[k]) for k in ("free_flow_speed_m_per_s", "backward_wave_speed_m_per_s",
              "jam_density_veh_per_m", "capacity_veh_per_s")] == [Q(125, 9), Q(25, 6), JAM, CAPACITY]
            and [Q(r["length_m"]) for r in base["computational_links"]] == [250, 250, 125, 125]
            and [Q(r["length_m"]) for r in base["physical_links"]] == [250, 250, 250]
            and base["initial_state"] == "EMPTY_ALL_COMPUTATIONAL_LINKS"
            and [Q(n["offset_seconds"]) for n in base["nodes"][:2]] == [0, 18]
            and Q(base["sink"]["supply_capacity_fraction"]) == 1
            and Q(base["signals"]["cycle_seconds"]) == 60
            and list(map(Q, base["signals"]["phase_durations_seconds"])) == [26, 3, 1, 26, 3, 1]
            and list(map(Q, base["signals"]["movement_service_factors"])) == [1, 0, 0, 0, 0, 0],
            "fixed physical geometry or signal service differs")


def run(args):
    allocation = os.environ.get("T1_REFERENCE_ALLOCATION_ID")
    require(platform.system() == "Linux" and allocation, "allocated server required")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
    validate_config(config, base)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, density_rows, scientific, error = monotonic(), [], [], None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - start > 20 or peak() > 512:
            raise RuntimeError("fixed independent density 20 s/512 MiB budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            origin = Path(config["origin_run_dir"]) / "dataset-results"
            readout = json.loads((args.input_dir / "density-readout.json").read_text(encoding="utf-8"))
            inputs = json.loads((origin / "inference-inputs.json").read_text(encoding="utf-8"))
            old = json.loads((Path(config["count_run_dir"]) / "envelope-results/envelope-readout.json").read_text(encoding="utf-8"))
            prepared = verify_inference(readout, inputs, old, config, args.source_commit, guard)
            log.write("All six density intervals and nine intersections independently checked\n")
            # The original continuous event and generating locations are not read
            # until every new inference output has been checked without truth.
            original = json.loads((origin / "dataset-readout.json").read_text(encoding="utf-8"))
            density_rows, scientific = evaluate(original, prepared, config, guard)
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(density_rows) == 6 and len(scientific) == 9
        summary = {"source_commit": args.source_commit, "environment": environment(allocation),
            "all_requested_checks_passed": complete, "error": error,
            "elapsed_seconds": monotonic()-start, "peak_rss_mib": peak(),
            "new_continuous_solutions": 0, "new_ctm_solutions": 0, "new_graph_solutions": 0,
            "density_records_checked": len(density_rows), "inventory_targets_checked": len(scientific),
            "density_containment_count": sum(r["density_contained"] for r in density_rows),
            "inventory_containment_count": sum(r["density_count_reference_contained"] for r in scientific),
            "nonempty_inventory_count": sum(r["nonempty"] for r in scientific),
            "strictly_narrower_inventory_count": sum(r["nonempty"] and r["width_reduction_vehicles"] > 0 for r in scientific),
            "density_records": density_rows, "inventory_rows": scientific,
            "scientific_status": "LAGGED_DENSITY_INVENTORY_BOUNDS_CHECKED" if complete else "PARTIAL",
            "full_history_or_control_feasibility": False, "empirical_calibration_established": False}
        write_new(args.output_dir / "independent-readout.json", summary)
        write_new(args.output_dir / "scientific-source-data.json", scientific)
        write_new(args.output_dir / "independent-summary.json", summary)
        log.write(summary["scientific_status"] + "\n")
    print(json.dumps({"complete": complete, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-dir", "output-dir"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
