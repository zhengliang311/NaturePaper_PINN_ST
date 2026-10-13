#!/usr/bin/env python3
"""Transport six existing local density intervals and intersect count bounds."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.observations.lagged_density_bounds import latest_rows, transported_interval
from run_t1_two_signal_finite_measurement import environment
from run_t1_two_signal_supply_loss_reference import write_new

ACK = "ACK_SERVER_ONLY_T1_LAGGED_DENSITY_BOUNDS"
ISSUES = ("1270", "1470", "2170")
DESIGN_ID = "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"
BUDGET = {"threads": 1, "maximum_wall_seconds_per_child": 20, "maximum_peak_rss_mib": 512,
    "maximum_density_records": 6, "maximum_inventory_targets": 9,
    "maximum_new_continuous_solutions": 0, "maximum_new_ctm_solutions": 0,
    "maximum_small_record_transfer_bytes": 131072}


def read_config(path):
    config = json.loads(path.read_text(encoding="utf-8"))
    confidence = config["confidence"]
    if (config["budget"] != BUDGET or config["count_method_id"] != "CAUSAL_COUNTS"
            or config["selected_observed_times_s"] != [["1260", "1200"], ["1410", "1425"], ["2160", "2100"]]
            or config["channel_order"] != ["DENSITY_B", "DENSITY_C_UP"]
            or Q(confidence["density_sigma_veh_per_m"]) != Q(1, 200)
            or Q(confidence["density_radius_veh_per_m"]) != Q(1, 50)
            or Q(confidence["density_location_conversion_padding"]) != Q(1, 2**40)
            or confidence["unique_density_records"] != 6 or confidence["old_poisson_quantities"] != 60):
        raise ValueError("fixed density records, confidence family or budget differs")
    return config


def completed_origin(path, commit, dataset=False):
    host = json.loads((path / "host-completion.json").read_text(encoding="utf-8"))
    independent = json.loads((path / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
    if (host.get("status") != "COMPLETED" or host.get("source", {}).get("commit") != commit
            or host.get("actual_child_exit_code") != 0 or host.get("actual_independent_exit_code") != 0
            or host.get("all_requested_checks_passed") is not True
            or independent.get("source_commit") != commit or independent.get("error") is not None
            or independent.get("all_requested_checks_passed") is not True
            or (dataset and independent.get("all_independent_physical_checks_passed") is not True)):
        raise ValueError("specified existing input has not completed independently")


def select_inputs(document, old_counts, config):
    if (config["event_id"] != "TUNE_00" or config["role"] != "tune"
            or config["design_id"] != DESIGN_ID or tuple(config["issue_times_s"]) != ISSUES):
        raise ValueError("canonical first tune and the three combined observation panels are fixed")
    wrappers = [row for row in document["panels"]
                if row["event_id"] == "TUNE_00" and row["design_id"] == DESIGN_ID]
    if (len(wrappers) != 3 or {str(Q(str(row["issue_time_s"]))) for row in wrappers} != set(ISSUES)
            or len(old_counts["results"]) != 3
            or old_counts.get("source_commit") != config["count_source_commit"]
            or old_counts.get("all_requested_checks_passed") is not True or old_counts.get("error") is not None):
        raise ValueError("the original complete count envelopes or canonical panels differ")
    count_rows = {str(Q(str(row["issue_time_s"]))): row for row in old_counts["results"]}
    if set(count_rows) != set(ISSUES):
        raise ValueError("all three original count issues are required")
    result = []
    for wrapper in sorted(wrappers, key=lambda row: Q(str(row["issue_time_s"]))):
        issue = str(Q(str(wrapper["issue_time_s"])))
        panel, old = wrapper["observation_panel"], count_rows[issue]
        if (wrapper["role"] != "tune" or "evaluation_truth" in wrapper or "evaluation_truth" in panel
                or Q(str(panel["issue_time_s"])) != Q(issue) or panel["design_id"] != DESIGN_ID
                or old["event_id"] != "TUNE_00" or old["design_id"] != "BOUNDARY_COUNTS"):
            raise ValueError("inference-only event or issue clocks differ")
        counts = [row for row in panel["observations"] if row["kind"] == "COUNT_INCREMENT"]
        if counts != old["observation_panel"]["observations"]:
            raise ValueError("combined panel count observations differ from the completed count bounds")
        methods = [row for row in old["methods"] if row["method_id"] == "CAUSAL_COUNTS"]
        if len(methods) != 1 or methods[0]["solution"]["status"] != "FEASIBLE":
            raise ValueError("the specified completed causal count intervals are unavailable")
        intervals = methods[0]["solution"]["inventory_intervals_veh"]
        if len(intervals) != 3 or any(len(pair) != 2 or Q(pair[0]) > Q(pair[1]) for pair in intervals):
            raise ValueError("three ordered original inventory intervals required")
        result.append((panel, intervals))
    return result


def load_inputs(config):
    origin, counts = Path(config["origin_run_dir"]), Path(config["count_run_dir"])
    completed_origin(origin, config["origin_source_commit"], dataset=True)
    completed_origin(counts, config["count_source_commit"])
    document = json.loads((origin / "dataset-results/inference-inputs.json").read_text(encoding="utf-8"))
    old = json.loads((counts / "envelope-results/envelope-readout.json").read_text(encoding="utf-8"))
    return select_inputs(document, old, config)


def intersect_intervals(counts, transported):
    combined = [[Q(value) for value in pair] for pair in counts]
    if [row["road_index"] for row in transported] != [1, 2]:
        raise ValueError("the two transported bounds must correspond to physical roads B and C")
    for row in transported:
        index = row["road_index"]
        lo, hi = map(Q, row["inventory_interval_veh"])
        combined[index] = [max(combined[index][0], lo), min(combined[index][1], hi)]
    return [[str(value) for value in pair] for pair in combined], (
        "FEASIBLE" if all(lo <= hi for lo, hi in combined) else "INFEASIBLE")


def run(args):
    allocation = os.environ.get("T1_REFERENCE_ALLOCATION_ID")
    if platform.system() != "Linux" or args.server_execution_ack != ACK or not allocation:
        raise RuntimeError("actual lagged-density analysis requires the declared server allocation")
    import resource
    import signal
    config = read_config(args.config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, results, error = monotonic(), [], None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - start > 20 or peak() > 512:
            raise RuntimeError("fixed density interval 20 s/512 MiB budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            for panel, counts in load_inputs(config):
                guard()
                issue = str(Q(str(panel["issue_time_s"])))
                selected = latest_rows(panel)
                transported = [transported_interval(row, issue) for row in selected]
                combined, status = intersect_intervals(counts, transported)
                results.append({"event_id": config["event_id"], "issue_time_s": issue,
                    "design_id": DESIGN_ID, "selected_observations": selected, "transport": transported,
                    "count_intervals_veh": counts, "combined_intervals_veh": combined, "status": status})
                guard()
                log.write(issue + " " + status + "\n")
            if len(results) != 3 or sum(len(row["selected_observations"]) for row in results) != 6:
                raise ValueError("all three issues and six predetermined density records required")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(results) == 3
        summary = {"source_commit": args.source_commit, "environment": environment(allocation),
            "all_requested_checks_passed": complete, "error": error, "panel_count": len(results),
            "elapsed_seconds": monotonic() - start, "peak_rss_mib": peak(),
            "new_continuous_solutions": 0, "new_ctm_solutions": 0, "new_graph_solutions": 0,
            "evaluation_labels_read": False,
            "panel_statuses": [{"issue_time_s": row["issue_time_s"], "status": row["status"]} for row in results],
            "scientific_status": "PENDING_INDEPENDENT_DENSITY_READOUT" if complete else "PARTIAL"}
        write_new(args.output_dir / "density-readout.json", {**summary, "results": results})
        write_new(args.output_dir / "density-summary.json", summary)
        log.write(summary["scientific_status"] + "\n")
    print(json.dumps({"complete": complete, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("source-commit", "server-execution-ack"):
        parser.add_argument("--" + name, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
