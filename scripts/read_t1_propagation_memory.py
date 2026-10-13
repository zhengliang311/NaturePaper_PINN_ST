#!/usr/bin/env python3
"""Read one intermediate storage criterion from completed no-event curves."""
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
from cascade_pinn.physics.propagation_memory_readout import (
    evaluate_decomposition, read_propagation_memory,
)
from run_t1_two_signal_supply_loss_reference import environment, write_new

ACK = "ACK_SERVER_ONLY_T1_PROPAGATION_MEMORY"
ARMS = ("D060", "D180", "D300", "D420")
NODES = ("J2", "J1")
METHODS = ("mean_demand_storage", "phase_causal_storage")
BUDGET = {"maximum_seconds_per_child": 20, "maximum_peak_rss_mib": 512,
          "threads": 1, "maximum_joint_cut_and_root_events_per_child": 20000,
          "new_continuous_traffic_solutions": 0, "new_ctm_solutions": 0,
          "new_training": 0, "maximum_local_small_records_bytes": 65536,
          "automatic_retry_or_extension": False}


def read_config(path):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    if (config["closure_durations_s"] != ["60", "180", "300", "420"]
            or config["node_ids"] != list(NODES) or config["budget"] != BUDGET
            or Q(config["readout"]["first_time_absolute_error_tolerance_s"]) != 1):
        raise ValueError("fixed four-duration/eight-comparison readout or budget changed")
    return config


def completed_host(origin):
    host = json.loads((Path(origin["run_dir"]) / "host-completion.json").read_text(encoding="utf-8"))
    if not (host["status"] == "COMPLETED" and host["source"]["commit"] == origin["source_commit"]
            and host["actual_child_exit_code"] == host["actual_independent_exit_code"] == 0):
        raise ValueError("original completed source and actual exits required")


def read_baseline(config):
    # The duration host receipt contains no event endpoints or old predictions.
    for origin in config["origins"].values():
        completed_host(origin)
    origin = config["origins"]["baseline"]
    directory = Path(origin["run_dir"])
    done = json.loads((directory / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
    if not (done["source_commit"] == origin["source_commit"] and done["error"] is None
            and done["all_requested_cells_analyzed"] and done["all_independent_physical_checks_passed"]):
        raise ValueError("completed original no-event reference required")
    record = json.loads((directory / origin["boundary_file"]).read_text(encoding="utf-8"))
    if not (record["status"] == "SERIAL_BOUNDARIES_CLOSED" and record["error"] is None
            and Q(record["completed_until_s"]) == 5400 and len(record["boundaries"]) == 5):
        raise ValueError("complete five-boundary no-event record required")
    return record["boundaries"]


def read_endpoints(config):
    origin = config["origins"]["duration"]
    saved = json.loads((Path(origin["run_dir"]) / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
    if not (saved["source_commit"] == origin["source_commit"] and saved["error"] is None
            and saved["all_requested_checks_passed"] and saved["all_requested_cells_analyzed"]
            and tuple(saved["arms"]) == ARMS):
        raise ValueError("original complete duration endpoints required; no regeneration")
    legacy = {(row["arm_id"], row["node_id"], row["comparator"]): row
              for row in saved["predictor_occurrence_and_timing_rows"]}
    if (len(saved["predictor_occurrence_and_timing_rows"]) != 16
            or set(legacy) != {(arm, node, method) for arm in ARMS for node in NODES for method in METHODS}):
        raise ValueError("all sixteen original comparator rows required")
    intervals = {arm: {node: saved["arms"][arm]["continuous_reference"]["nodes"][node]["first_positive_loss_interval_s"]
                       for node in NODES} for arm in ARMS}
    return intervals, legacy


def compare(arm, node, prediction, observed, legacy):
    predicted = prediction["first_interval_s"]
    if prediction["predicted_receiving_loss"] != (predicted is not None):
        raise ValueError("new occurrence and first interval disagree")
    actual_time = None if observed is None else str(Q(observed[0]))
    predicted_time = None if predicted is None else str(Q(predicted[0]))
    for method in METHODS:
        old = legacy[(arm, node, method)]
        if old["observed_first_time_s"] != actual_time or old["observed_receiving_loss"] != (observed is not None):
            raise ValueError("original endpoint and comparator reference differ")
    error = abs(Q(actual_time) - Q(predicted_time)) if actual_time is not None and predicted_time is not None else None
    return {"arm_id": arm, "node_id": node, "duration_s": str(int(arm[1:])),
            "observed_receiving_loss": observed is not None, "observed_first_time_s": actual_time,
            "predicted_receiving_loss": predicted is not None, "predicted_first_time_s": predicted_time,
            "occurrence_match": (observed is None) == (predicted is None),
            "first_time_absolute_error_s": None if error is None else str(error),
            "first_time_within_tolerance": None if error is None else error <= 1}


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or not os.environ.get("T1_REFERENCE_ALLOCATION_ID")):
        raise RuntimeError("actual propagation readout requires the declared Linux server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, results, contexts, rows, error = monotonic(), {}, {}, [], None
    cuts = {"used": 0, "limit": 20000}
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 20 or peak() > 512 or cuts["used"] > cuts["limit"]:
            raise RuntimeError("fixed 20 s/512 MiB/20000-cut budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            config = read_config(args.config)
            design = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
            baseline = read_baseline(config)
            for arm, duration in zip(ARMS, config["closure_durations_s"]):
                results[arm], contexts[arm] = read_propagation_memory(baseline, design, duration, cut_budget=cuts)
                guard()
                log.write(arm + " INTERMEDIATE_PREDICTION_COMPLETE\n")
            write_new(args.output_dir / "predictions.json", {"source_commit": args.source_commit,
                "event_endpoints_read": False, "predictions": results})
            # No duration outcome file is opened before all new predictions are saved.
            observed, legacy = read_endpoints(config)
            for arm in ARMS:
                probe_times = {}
                for node in NODES:
                    row = compare(arm, node, results[arm]["nodes"][node], observed[arm][node], legacy)
                    probe_times[node] = sorted({Q(t) for t in (row["observed_first_time_s"], row["predicted_first_time_s"]) if t is not None})
                    rows.append({**row, "legacy": {method: legacy[(arm, node, method)] for method in METHODS}})
                probes = evaluate_decomposition(contexts[arm], probe_times)
                for node in NODES:
                    results[arm]["decomposition"][node]["probes"] = probes[node]
                guard()
                log.write(arm + " OLD_ENDPOINT_COMPARISON_COMPLETE\n")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(rows) == 8 and tuple(results) == ARMS
        summary = {"source_commit": args.source_commit, "environment": environment(),
            "all_requested_checks_passed": complete, "error": error, "row_count": len(rows),
            "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak(), "cut_and_root_events": cuts["used"],
            "new_traffic_solutions": 0, "legacy_predictions_regenerated": False,
            "comparison_rows": [{k: v for k, v in row.items() if k != "legacy"} for row in rows],
            "scientific_status": "PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL"}
        write_new(args.output_dir / "propagation-readout.json", {**summary, "predictions": results, "rows": rows})
        write_new(args.output_dir / "propagation-summary.json", summary)
        log.write(summary["scientific_status"] + "\n")
    print(json.dumps({"complete": complete, "error": error, "row_count": len(rows)}))
    return 0 if complete else 2


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir"):
        result.add_argument("--" + name, type=Path, required=True)
    for name in ("source-commit", "server-execution-ack"):
        result.add_argument("--" + name, required=True)
    return result


if __name__ == "__main__":
    raise SystemExit(run(parser().parse_args()))
