#!/usr/bin/env python3
"""Independently evaluate the new propagation-memory comparison, not old physics."""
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
    evaluate_decomposition, independent_propagation_memory_readout,
)
from run_t1_two_signal_supply_loss_reference import environment, write_new

ARMS = ("D060", "D180", "D300", "D420")
NODES = ("J2", "J1")
METHODS = ("mean_demand_storage", "phase_causal_storage")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def comparison(arm, node, predicted, observed):
    p = None if predicted["first_interval_s"] is None else Q(predicted["first_interval_s"][0])
    t = None if observed is None else Q(observed[0])
    require(predicted["predicted_receiving_loss"] == (p is not None), "new occurrence/first interval mismatch")
    error = None if p is None or t is None else abs(p - t)
    return {"arm_id": arm, "node_id": node, "duration_s": str(int(arm[1:])),
            "observed_receiving_loss": t is not None, "observed_first_time_s": None if t is None else str(t),
            "predicted_receiving_loss": p is not None, "predicted_first_time_s": None if p is None else str(p),
            "occurrence_match": (t is None) == (p is None),
            "first_time_absolute_error_s": None if error is None else str(error),
            "first_time_within_tolerance": None if error is None else error <= 1}


def pattern(times):
    a, b = times
    if a is None and b is None:
        return "NONE"
    if a is None:
        return "J1_ONLY"
    if b is None:
        return "J2_ONLY"
    return "J2_BEFORE_J1" if Q(a) < Q(b) else "J1_BEFORE_J2" if Q(a) > Q(b) else "SIMULTANEOUS"


def ordering(rows):
    result = []
    for arm in ARMS:
        pair = [next(row for row in rows if row["arm_id"] == arm and row["node_id"] == node) for node in NODES]
        observed = pattern([row["observed_first_time_s"] for row in pair])
        predicted = pattern([row["predicted_first_time_s"] for row in pair])
        result.append({"duration_s": str(int(arm[1:])), "observed_pattern": observed,
                       "predicted_pattern": predicted, "match": observed == predicted})
    return result


def scientific_rows(rows, predictions):
    output = []
    fields = ("predicted_receiving_loss", "predicted_first_time_s", "occurrence_match",
              "first_time_absolute_error_s", "first_time_within_tolerance")
    for row in rows:
        arm, node = row["arm_id"], row["node_id"]
        output.append({"closure_duration_s": int(row["duration_s"]), "junction": node,
            "reference": {"receiving_loss": row["observed_receiving_loss"], "first_time_s": row["observed_first_time_s"]},
            "mean_demand_storage": {key: row["legacy"][METHODS[0]][key] for key in fields},
            "phase_causal_storage": {key: row["legacy"][METHODS[1]][key] for key in fields},
            "phase_instant_storage": {key: row[key] for key in fields},
            "pressure_terms_at_selected_times": predictions[arm]["decomposition"][node]["probes"]})
    return output


def run(args):
    require(platform.system() == "Linux" and bool(os.environ.get("T1_REFERENCE_ALLOCATION_ID")),
            "actual independent readout requires the allocated Linux server")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, results, contexts, rows, error = monotonic(), {}, {}, [], None
    cuts = {"used": 0, "limit": 20000}
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        require(monotonic() - start <= 20 and peak() <= 512 and cuts["used"] <= cuts["limit"],
                "independent readout exceeded 20 s/512 MiB/20000-cut budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            config = json.loads(args.config.read_text(encoding="utf-8"))
            budget = config["budget"]
            require(config["closure_durations_s"] == ["60", "180", "300", "420"] and config["node_ids"] == list(NODES)
                and Q(config["readout"]["first_time_absolute_error_tolerance_s"]) == 1
                and (budget["maximum_seconds_per_child"], budget["maximum_peak_rss_mib"], budget["threads"],
                     budget["maximum_joint_cut_and_root_events_per_child"]) == (20, 512, 1, 20000)
                and (budget["new_continuous_traffic_solutions"], budget["new_ctm_solutions"], budget["new_training"]) == (0, 0, 0)
                and budget["automatic_retry_or_extension"] is False,
                "fixed eight-cell zero-traffic comparison and budget required")
            design = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
            for origin in config["origins"].values():
                host = json.loads((Path(origin["run_dir"]) / "host-completion.json").read_text(encoding="utf-8"))
                require(host["status"] == "COMPLETED" and host["source"]["commit"] == origin["source_commit"]
                        and host["actual_child_exit_code"] == host["actual_independent_exit_code"] == 0,
                        "specified original completion and source required")
            origin = config["origins"]["baseline"]
            directory = Path(origin["run_dir"])
            old_base = json.loads((directory / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
            require(old_base["source_commit"] == origin["source_commit"] and old_base["error"] is None
                    and old_base["all_requested_cells_analyzed"] and old_base["all_independent_physical_checks_passed"],
                    "completed original baseline required without repeating its physical analysis")
            record = json.loads((directory / origin["boundary_file"]).read_text(encoding="utf-8"))
            require(record["status"] == "SERIAL_BOUNDARIES_CLOSED" and record["error"] is None
                    and Q(record["completed_until_s"]) == 5400, "complete no-event boundaries required")
            for arm, duration in zip(ARMS, config["closure_durations_s"]):
                results[arm], contexts[arm] = independent_propagation_memory_readout(record["boundaries"], design, duration, cut_budget=cuts)
                guard()
                log.write(arm + " INDEPENDENT_INTERMEDIATE_COMPLETE\n")
            saved = json.loads((args.input_dir / "propagation-readout.json").read_text(encoding="utf-8"))
            constructed = json.loads((args.input_dir / "propagation-summary.json").read_text(encoding="utf-8"))
            initial = json.loads((args.input_dir / "predictions.json").read_text(encoding="utf-8"))
            require(saved["source_commit"] == constructed["source_commit"] == initial["source_commit"] == args.source_commit
                    and constructed["all_requested_checks_passed"] is True and constructed["error"] is None
                    and constructed["environment"]["t1_reference_allocation_id"] == os.environ["T1_REFERENCE_ALLOCATION_ID"],
                    "completed current-source constructor on the same allocation required")
            require(initial["event_endpoints_read"] is False and initial["predictions"] == results,
                    "independent predictions or exact identities differ before endpoint use")
            origin = config["origins"]["duration"]
            old = json.loads((Path(origin["run_dir"]) / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
            require(old["source_commit"] == origin["source_commit"] and old["error"] is None
                    and old["all_requested_checks_passed"] and old["all_requested_cells_analyzed"] and tuple(old["arms"]) == ARMS,
                    "completed original duration summary required")
            legacy = {(r["arm_id"], r["node_id"], r["comparator"]): r for r in old["predictor_occurrence_and_timing_rows"]}
            require(len(old["predictor_occurrence_and_timing_rows"]) == 16
                    and set(legacy) == {(a, n, m) for a in ARMS for n in NODES for m in METHODS},
                    "sixteen legacy comparisons are referenced, not regenerated")
            for arm in ARMS:
                times = {}
                for node in NODES:
                    observed = old["arms"][arm]["continuous_reference"]["nodes"][node]["first_positive_loss_interval_s"]
                    row = comparison(arm, node, results[arm]["nodes"][node], observed)
                    require(all(legacy[(arm, node, m)]["observed_first_time_s"] == row["observed_first_time_s"]
                                and legacy[(arm, node, m)]["observed_receiving_loss"] == row["observed_receiving_loss"] for m in METHODS),
                            "old comparator reference differs from old physical endpoint")
                    rows.append({**row, "legacy": {m: legacy[(arm, node, m)] for m in METHODS}})
                    times[node] = sorted({Q(t) for t in (row["observed_first_time_s"], row["predicted_first_time_s"]) if t is not None})
                probes = evaluate_decomposition(contexts[arm], times)
                for node in NODES:
                    results[arm]["decomposition"][node]["probes"] = probes[node]
                guard()
            require(saved["predictions"] == results and saved["rows"] == rows,
                    "independent new pressure intervals, identities, probes or eight comparisons differ")
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        passed = error is None and len(rows) == 8
        order = ordering(rows) if passed else []
        summary = {"source_commit": args.source_commit, "environment": environment(),
            "all_requested_checks_passed": passed, "all_eight_comparisons_analyzed": passed,
            "row_count": len(rows), "error": error, "elapsed_seconds": monotonic() - start,
            "peak_rss_mib": peak(), "cut_and_root_events": cuts["used"], "new_traffic_solutions": 0,
            "legacy_predictions_regenerated": False, "original_physical_readout_repeated": False,
            "comparison_rows": [{k: v for k, v in row.items() if k != "legacy"} for row in rows],
            "ordering_rows": order,
            "occurrence_agreement_count": sum(row["occurrence_match"] for row in rows),
            "scientific_status": "BOUNDED_POSTHOC_COMPARISON_COMPLETE" if passed else "PARTIAL"}
        write_new(args.output_dir / "independent-summary.json", summary)
        if passed:
            write_new(args.output_dir / "scientific-source-data.json", {
                "title": "Signal-service storage pressure with and without propagation memory",
                "units": {"time": "s", "pressure_and_decomposition": "veh"},
                "scope": "Four fixed closure histories; post-hoc explanation, not online prediction or independent confirmation.",
                "rows": scientific_rows(rows, results)})
        log.write(summary["scientific_status"] + "\n")
    print(json.dumps({"all_requested_checks_passed": passed, "row_count": len(rows), "error": error}))
    return 0 if passed else 2


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-dir", "output-dir"):
        result.add_argument("--" + name, type=Path, required=True)
    result.add_argument("--source-commit", required=True)
    return result


if __name__ == "__main__":
    raise SystemExit(run(parser().parse_args()))
