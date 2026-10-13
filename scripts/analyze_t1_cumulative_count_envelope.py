#!/usr/bin/env python3
"""Independent count-envelope certificates and post-inference inventory readout."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.observations.cumulative_count_envelope_check import check_graph, check_solution
from run_t1_two_signal_finite_measurement import environment
from run_t1_two_signal_supply_loss_reference import write_new


def require(condition, message):
    if not condition:
        raise ValueError(message)


def curve_values(boundaries):
    """Read the old rational curves only to project onto this new graph."""
    require(len(boundaries) == 5, "five existing cumulative boundaries required")
    curves = [[tuple(Q(row[key]) for key in
        ("start_s", "end_s", "initial_count_veh", "rate_veh_per_s")) for row in curve]
        for curve in boundaries]
    starts = [[row[0] for row in curve] for curve in curves]
    cache = {}
    def value(boundary, time):
        time = Q(str(time))
        key = boundary, time
        if key not in cache:
            index = bisect_right(starts[boundary], time) - 1
            require(index >= 0, "projection precedes existing curve")
            a, b, initial, rate = curves[boundary][index]
            require(a <= time <= b, "projection outside existing segment")
            cache[key] = initial + rate * (time - a)
        return cache[key]
    return value


def projection_readout(graph, panel, value):
    """No old solution is revalidated: only this graph's new necessary edges."""
    projected = [value(boundary, time) for boundary, time in graph["vertices"]]
    physical = [e for e in graph["edges"] if e["kind"] not in ("COUNT", "POOL")]
    excess = max([Q(0)] + [projected[e["v"]] - projected[e["u"]] - Q(e["bound"])
                           for e in physical])
    require(excess == 0, "new physical outer constraint excludes existing exact truth")
    observation_rows = []
    for interval in graph["intervals"]:
        means = []
        for index in interval["members"]:
            row = panel["observations"][index]
            means.append(value(row["node_index"], row["observed_at_s"])
                         - value(row["node_index"], row["interval_start_s"]))
        mean = sum(means, Q(0))
        # The declared generator passes each exact mean through binary64 once.
        sampled_mean = sum((Q.from_float(float(x)) for x in means), Q(0))
        lower, upper = Q(interval["lower_veh"]), Q(interval["upper_veh"])
        observation_rows.append({"kind": interval["kind"], "channel_id": interval["channel_id"],
            "start_s": interval["start_s"], "end_s": interval["end_s"],
            "exact_mean_veh": str(mean), "sampled_mean_veh": str(sampled_mean),
            "mean_contained": lower <= mean <= upper,
            "conversion_margin_valid": abs(mean - sampled_mean) <= Q(len(means), 2**40)})
    require(all(row["conversion_margin_valid"] for row in observation_rows),
            "predeclared count-mean conversion margin violated")
    return {"physical_edge_count": len(physical), "maximum_physical_excess_veh": str(excess),
        "mean_intervals": observation_rows,
        "all_mean_intervals_contain_truth": all(row["mean_contained"] for row in observation_rows),
        "inventory_truth_veh": [str(projected[a] - projected[b]) for a, b in graph["target_nodes"]]}


def paired_rows(base, record, checked):
    first, second = record["methods"]
    def edges(method):
        return Counter((e["u"], e["v"], Q(e["bound"])) for e in method["graph"]["edges"])
    require(first["graph"]["vertices"] == second["graph"]["vertices"]
            and not (edges(first) - edges(second)), "causal comparison changed common information")
    rows, differences = [], []
    for index, method in enumerate(record["methods"]):
        solution = method["solution"]
        truth = list(map(Q, checked[index]["projection"]["inventory_truth_veh"]))
        for road, actual in enumerate(truth):
            storage = Q(base["physical_links"][road]["length_m"]) * Q(base["fundamental_diagram"]["jam_density_veh_per_m"])
            interval = solution["inventory_intervals_veh"][road] if solution["status"] == "FEASIBLE" else None
            lo, hi = map(Q, interval) if interval else (None, None)
            rows.append({"issue_time_s": float(Q(record["issue_time_s"])),
                "method": "Signal service and storage" if index == 0 else "Signal service, storage and propagation delays",
                "road": base["physical_links"][road]["physical_link_id"],
                "nonempty": interval is not None, "lower_vehicles": float(lo) if interval else None,
                "upper_vehicles": float(hi) if interval else None,
                "lower_exact": str(lo) if interval else None, "upper_exact": str(hi) if interval else None,
                "width_fraction_of_storage": float((hi-lo)/storage) if interval else None,
                "reference_inventory_vehicles": float(actual), "reference_inventory_exact": str(actual),
                "reference_contained": lo <= actual <= hi if interval else False})
    if first["solution"]["status"] == "INFEASIBLE":
        require(second["solution"]["status"] == "INFEASIBLE", "nested outer set became nonempty")
    elif second["solution"]["status"] == "FEASIBLE":
        for a, b in zip(first["solution"]["inventory_intervals_veh"], second["solution"]["inventory_intervals_veh"]):
            al, au, bl, bu = *map(Q, a), *map(Q, b)
            require(al <= bl <= bu <= au, "causal interval is not nested in capacity-storage interval")
            differences.append(str((au-al)-(bu-bl)))
    return rows, differences


def run(args):
    allocation = os.environ.get("T1_REFERENCE_ALLOCATION_ID")
    require(platform.system() == "Linux" and allocation, "allocated server required")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    require(config["budget"]["maximum_wall_seconds_per_child"] == 60
            and config["budget"]["maximum_peak_rss_mib"] == 512, "fixed independent budget changed")
    base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, checked, scientific, error = monotonic(), [], [], None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - start > 60 or peak() > 512:
            raise RuntimeError("fixed independent 60 s/512 MiB budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            readout = json.loads((args.input_dir / "envelope-readout.json").read_text(encoding="utf-8"))
            require(readout["source_commit"] == args.source_commit and readout["all_requested_checks_passed"]
                    and readout["error"] is None and readout["evaluation_labels_read"] is False,
                    "all inference must complete before reference access")
            records = readout["results"]
            require([r["issue_time_s"] for r in records] == ["1270", "1470", "2170"], "three fixed issues required")
            origin = Path(config["origin_run_dir"]) / "dataset-results"
            inputs = json.loads((origin / "inference-inputs.json").read_text(encoding="utf-8"))["panels"]
            for record in records:
                matched = [p for p in inputs if p["event_id"] == "TUNE_00" and p["design_id"] == "BOUNDARY_COUNTS"
                           and Q(str(p["issue_time_s"])) == Q(record["issue_time_s"])]
                require(len(matched) == 1 and record["observation_panel"] == matched[0]["observation_panel"],
                        "recorded inference panel differs from immutable input")
                require([m["method_id"] for m in record["methods"]] == ["CAPACITY_STORAGE_COUNTS", "CAUSAL_COUNTS"],
                        "fixed paired methods required")
                results = []
                for index, method in enumerate(record["methods"]):
                    guard()
                    graph_check = check_graph(base, record["observation_panel"], method["graph"], bool(index))
                    solution_check = check_solution(method["graph"], method["solution"])
                    results.append({"method_id": method["method_id"], "graph": graph_check, "solution": solution_check})
                checked.append({"issue_time_s": record["issue_time_s"], "methods": results})
            # These old physical curves are first opened after all six independent
            # graph certificates have been checked; no evaluation label affects inference.
            original = json.loads((origin / "dataset-readout.json").read_text(encoding="utf-8"))
            events = [e for e in original["events"] if e["candidate_id"] == "TUNE_00"]
            require(len(events) == 1 and original["source_commit"] == config["origin_source_commit"],
                    "specified original continuous event absent")
            value = curve_values(events[0]["boundaries"])
            for record, result in zip(records, checked):
                for method, verified in zip(record["methods"], result["methods"]):
                    guard()
                    projection = projection_readout(method["graph"], record["observation_panel"], value)
                    verified["projection"] = projection
                    if projection["all_mean_intervals_contain_truth"]:
                        require(method["solution"]["status"] == "FEASIBLE", "covered truth excluded by outer graph")
                rows, differences = paired_rows(base, record, result["methods"])
                if all(m["projection"]["all_mean_intervals_contain_truth"] for m in result["methods"]):
                    require(all(r["reference_contained"] for r in rows), "covered truth excluded by inventory image")
                scientific.extend(rows)
                result["inventory_width_reduction_veh"] = differences
                log.write(record["issue_time_s"] + " independently checked\n")
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(scientific) == 18
        summary = {"source_commit": args.source_commit, "environment": environment(allocation),
            "all_requested_checks_passed": complete, "error": error,
            "elapsed_seconds": monotonic()-start, "peak_rss_mib": peak(),
            "new_continuous_solutions": 0, "new_ctm_solutions": 0,
            "graph_count_checked": sum(len(r["methods"]) for r in checked),
            "scientific_status": "FINITE_COUNT_OUTER_INTERVALS_CHECKED" if complete else "PARTIAL",
            "inventory_rows": scientific, "inventory_containment_count": sum(r["reference_contained"] for r in scientific),
            "mean_intervals_all_contain": all(m.get("projection", {}).get("all_mean_intervals_contain_truth", False)
                for r in checked for m in r["methods"]),
            "width_reductions_veh": [{"issue_time_s": r["issue_time_s"], "values": r.get("inventory_width_reduction_veh")}
                                      for r in checked],
            "current_and_future_supply_loss_outer_range": [0, 1],
            "full_history_or_control_feasibility": False, "empirical_calibration_established": False}
        write_new(args.output_dir / "independent-readout.json", {**summary, "checks": checked})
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
