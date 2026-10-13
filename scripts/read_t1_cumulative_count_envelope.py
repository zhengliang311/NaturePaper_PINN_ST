#!/usr/bin/env python3
"""Server-only cumulative-count outer intervals without new traffic solutions."""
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
from cascade_pinn.observations.cumulative_count_envelope import build_graph, solve_graph
from run_t1_two_signal_finite_measurement import environment
from run_t1_two_signal_supply_loss_reference import write_new

ACK = "ACK_SERVER_ONLY_T1_CUMULATIVE_COUNT_ENVELOPE"
ISSUES = ("1270", "1470", "2170")
METHODS = (("CAPACITY_STORAGE_COUNTS", False), ("CAUSAL_COUNTS", True))
BUDGET = {"threads": 1, "maximum_wall_seconds_per_child": 60, "maximum_peak_rss_mib": 512,
    "maximum_vertices_per_graph": 3000, "maximum_edges_per_graph": 30000, "maximum_graphs": 6,
    "maximum_new_continuous_solutions": 0, "maximum_new_ctm_solutions": 0,
    "maximum_small_record_transfer_bytes": 131072}


def read_config(path):
    config = json.loads(path.read_text(encoding="utf-8"))
    confidence = config["confidence"]
    if (config["budget"] != BUDGET or config["methods"] != [row[0] for row in METHODS]
            or config["count_rows_per_issue"] != [15, 23, 51]
            or confidence["poisson_tail_exponent"] != 8
            or confidence["unique_individual_records"] != 51
            or confidence["pooled_channel_issue_sums"] != 9
            or confidence["maximum_poisson_quantities"] != 60
            or Q(confidence["sqrt_outward_quantum"]) != Q(1, 1000000)
            or Q(confidence["mean_float_conversion_padding_per_record"]) != Q(1, 2**40)
            or Q(confidence["zero_count_upper_mean"]) != 8):
        raise ValueError("fixed count-envelope comparison, confidence family or budget differs")
    return config


def load_inputs(config):
    """Read only existing completion receipts and the inference-only dataset."""
    origin = Path(config["origin_run_dir"])
    host = json.loads((origin / "host-completion.json").read_text(encoding="utf-8"))
    independent = json.loads((origin / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
    commit = config["origin_source_commit"]
    if (host.get("status") != "COMPLETED" or host.get("source", {}).get("commit") != commit
            or host.get("actual_child_exit_code") != 0 or host.get("actual_independent_exit_code") != 0
            or host.get("all_requested_checks_passed") is not True
            or independent.get("source_commit") != commit or independent.get("error") is not None
            or independent.get("all_requested_checks_passed") is not True
            or independent.get("all_independent_physical_checks_passed") is not True):
        raise ValueError("specified training/tuning origin has not completed independently")
    document = json.loads((origin / "dataset-results/inference-inputs.json").read_text(encoding="utf-8"))
    return select_panels(document, config)


def observation_key(row):
    return (row["channel_id"], row["node_index"], str(Q(str(row["interval_start_s"]))),
            str(Q(str(row["observed_at_s"]))), str(Q(str(row["available_at_s"]))))


def select_panels(document, config):
    if (config["event_id"] != "TUNE_00" or config["design_id"] != "BOUNDARY_COUNTS"
            or tuple(config["issue_times_s"]) != ISSUES):
        raise ValueError("canonical first tune and all three issue times must remain fixed")
    wrappers = [row for row in document["panels"]
                if row["event_id"] == config["event_id"] and row["design_id"] == config["design_id"]]
    if len(wrappers) != 3 or {str(Q(str(row["issue_time_s"]))) for row in wrappers} != set(ISSUES):
        raise ValueError("the canonical event must have exactly three count panels")
    ordered = sorted(wrappers, key=lambda row: Q(str(row["issue_time_s"])))
    observed = {}
    panels = []
    for wrapper, issue, count in zip(ordered, ISSUES, (15, 23, 51)):
        panel = wrapper["observation_panel"]
        if (wrapper["role"] != "tune" or "evaluation_truth" in wrapper or "evaluation_truth" in panel
                or Q(str(panel["issue_time_s"])) != Q(issue) or panel["design_id"] != "BOUNDARY_COUNTS"
                or len(panel["observations"]) != count):
            raise ValueError("inference-only canonical panel or issue clock differs")
        keys = set()
        for row in panel["observations"]:
            if (row["kind"] != "COUNT_INCREMENT" or row["sampling_model"] != "POISSON_INTERVAL_EXPECTED_PASSAGE"
                    or Q(str(row["available_at_s"])) > Q(issue)
                    or Q(str(row["observed_at_s"])) > Q(str(row["available_at_s"]))):
                raise ValueError("observation is not an issue-time visible count")
            key = observation_key(row)
            if key in keys or (key in observed and observed[key] != row):
                raise ValueError("duplicate or revised observation across the three panels")
            keys.add(key)
            observed[key] = row
        if not set(observed).issubset(keys):
            raise ValueError("later issue panel dropped an earlier visible count")
        panels.append(panel)
    if len(observed) != 51:
        raise ValueError("the three panels must contain 51 distinct visible count quantities")
    return panels


def run(args):
    allocation = os.environ.get("T1_REFERENCE_ALLOCATION_ID")
    if platform.system() != "Linux" or args.server_execution_ack != ACK or not allocation:
        raise RuntimeError("actual count-envelope analysis requires its declared server allocation")
    import resource
    import signal
    config = read_config(args.config)
    base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, results, error = monotonic(), [], None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - start > 60 or peak() > 512:
            raise RuntimeError("fixed count-envelope 60 s/512 MiB budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            panels = load_inputs(config)
            quantities, pool_count = set(), 0
            for panel, issue in zip(panels, ISSUES):
                methods = []
                results.append({"event_id": config["event_id"], "issue_time_s": issue,
                    "design_id": config["design_id"], "observation_panel": panel, "methods": methods})
                for name, delays in METHODS:
                    guard()
                    graph = build_graph(base, panel, with_delays=delays)
                    if len(graph["vertices"]) > 3000 or len(graph["edges"]) > 30000:
                        raise RuntimeError("fixed count-envelope graph budget exhausted")
                    for interval in graph["intervals"]:
                        quantities.add((interval["kind"], interval["channel_id"], interval["start_s"], interval["end_s"]))
                    if len(quantities) > 60:
                        raise RuntimeError("fixed count-envelope Poisson quantity budget exhausted")
                    if not delays:
                        pool_count += sum(row["kind"] == "POOL" for row in graph["intervals"])
                    method = {"method_id": name, "graph": graph, "solution": {"status": "PARTIAL"}}
                    methods.append(method)
                    solution = solve_graph(graph, guard)
                    if solution["status"] not in ("FEASIBLE", "INFEASIBLE"):
                        raise RuntimeError("graph solver returned an incomplete result")
                    method["solution"] = solution
                    log.write(issue + " " + name + " " + solution["status"] + "\n")
                guard()
            if pool_count != 9 or len(quantities) != 60:
                raise ValueError("three-panel count family must comprise 51 counts and nine pooled quantities")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(results) == 3
        summary = {"source_commit": args.source_commit, "environment": environment(allocation),
            "all_requested_checks_passed": complete, "error": error, "panel_count": len(results),
            "elapsed_seconds": monotonic() - start, "peak_rss_mib": peak(),
            "new_continuous_solutions": 0, "new_ctm_solutions": 0,
            "evaluation_labels_read": False,
            "method_statuses": [{"issue_time_s": row["issue_time_s"], "method_id": method["method_id"],
                                  "status": method["solution"]["status"]}
                                 for row in results for method in row["methods"]],
            "scientific_status": "PENDING_INDEPENDENT_ENVELOPE_READOUT" if complete else "PARTIAL"}
        write_new(args.output_dir / "envelope-readout.json", {**summary, "results": results})
        write_new(args.output_dir / "envelope-summary.json", summary)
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
