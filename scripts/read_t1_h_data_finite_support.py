#!/usr/bin/env python3
"""Server-only finite ranges of retained predictions; no traffic or weight calculation."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import sys
from time import monotonic

import numpy as np

ACK = "ACK_SERVER_ONLY_T1_H_DATA_FINITE_SUPPORT"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")
COMPONENTS = {"state": 3, "severity": 1, "recovery": 3}
CATEGORIES = {
    "OUTSIDE_A_RANGE": "Outside the range of completed candidate targets",
    "OUTSIDE_L_RANGE": "Within completed range but outside finite-log candidate range",
    "OUTSIDE_W_RANGE": "Within finite-log range but outside recorded positive-weight range",
    "OUTSIDE_ORIGINAL_CENTRAL_INTERVAL": "Within positive-weight range but outside original central 95% interval",
    "CONTAINED_IN_ORIGINAL_CENTRAL_INTERVAL": "Contained in original central 95% interval",
    "UNRESOLVED": "Finite-range diagnostic unavailable",
}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def finite(value):
    return isinstance(value, (float, int)) and math.isfinite(value)


def span(proposals, indices, component, target):
    try:
        values = [p["targets"][component][target] for i, p in enumerate(proposals) if i in indices]
        need(all(finite(v) and 0 <= v <= 1 for v in values), "invalid retained target")
        return {"count": len(indices), "range": [min(values), max(values)] if values else None}
    except (KeyError, IndexError, TypeError, ValueError):
        return {"count": len(indices), "range": None}


def marginal_row(panel, component, target, proposal_count=32):
    row = {key: panel[key] for key in ("panel_id", "event_id", "issue_time_s", "design_id")}
    row.update(component=component, target_index=target, truth=None, central_95_interval=None,
               classification="UNRESOLVED", error=None)
    proposals = panel.get("proposals", [])
    weights = panel.get("posterior", {}).get("weights") or []
    a = {i for i, p in enumerate(proposals)
         if p.get("error") is None and p.get("forward_id") is not None and p.get("targets") is not None}
    l = {i for i in a if all(finite(proposals[i].get(k))
                            for k in ("log_prior", "log_proposal", "log_likelihood"))
         and proposals[i].get("zero_likelihood") is False}
    w = {i for i in a if i < len(weights) and finite(weights[i]) and weights[i] > 0}
    row.update({key: span(proposals, indices, component, target)
                for key, indices in (("A", a), ("L", l), ("W", w))})
    row["hard_zero_likelihood_count"] = sum(p.get("zero_likelihood") is True for p in proposals)
    row["finite_log_zero_weight_count"] = sum(i < len(weights) and weights[i] == 0 for i in l)
    invalid = False
    try:
        recorded = panel["score"]["h"]["component_scores"][component]["targets"][target]
        row["truth"], row["central_95_interval"] = recorded["truth"], recorded["central_95_interval"]
        truth, interval = row["truth"], row["central_95_interval"]
        need(finite(truth) and 0 <= truth <= 1 and len(interval) == 2
             and all(finite(v) and 0 <= v <= 1 for v in interval)
             and interval[0] <= interval[1], "invalid truth or original interval")
        need(recorded["truth_in_interval"] == (interval[0] <= truth <= interval[1]), "inconsistent original containment")
        need(len(proposals) == len(weights) == len(a) == proposal_count
             and panel.get("error") is None and panel["posterior"]["status"] == "EVALUABLE"
             and all(finite(v) and v >= 0 for v in weights), "incomplete retained panel")
        for i, p in enumerate(proposals):
            need(finite(p.get("log_prior")) and finite(p.get("log_proposal")), "invalid retained density")
            need((p.get("zero_likelihood") is True and p.get("log_likelihood") is None and weights[i] == 0)
                 or (p.get("zero_likelihood") is False and finite(p.get("log_likelihood"))), "inconsistent likelihood support")
    except (KeyError, IndexError, TypeError, ValueError):
        invalid = True
        if not finite(row["truth"]):
            row["truth"] = None
        retained_interval = row["central_95_interval"]
        if (not isinstance(retained_interval, (list, tuple)) or len(retained_interval) != 2
                or not all(finite(v) for v in retained_interval)):
            row["central_95_interval"] = None
    if any(row[key]["count"] and row[key]["range"] is None for key in ("A", "L", "W")):
        row["error"] = "INVALID_RETAINED_RECORD"
    elif any(not row[key]["count"] for key in ("A", "L", "W")):
        key = next(key for key in ("A", "L", "W") if not row[key]["count"])
        row["error"] = {"A": "EMPTY_COMPLETED_RANGE", "L": "EMPTY_FINITE_LOG_RANGE",
                        "W": "EMPTY_POSITIVE_WEIGHT_RANGE"}[key]
    elif invalid or not row["W"]["range"][0] <= interval[0] <= interval[1] <= row["W"]["range"][1]:
        row["error"] = "INVALID_RETAINED_RECORD"
    else:
        for key in ("A", "L", "W"):
            if not row[key]["range"][0] <= truth <= row[key]["range"][1]:
                row["classification"] = f"OUTSIDE_{key}_RANGE"
                break
        else:
            row["classification"] = ("CONTAINED_IN_ORIGINAL_CENTRAL_INTERVAL"
                if interval[0] <= truth <= interval[1] else "OUTSIDE_ORIGINAL_CENTRAL_INTERVAL")
    return row


def retained_rows(full, config, check=lambda: None):
    selection = config["panels"]
    keys = [(event, selection["issue_time_s"], design) for event in selection["event_ids"]
            for design in selection["design_ids"]]
    selected = [p for p in full["panels"] if str(p["issue_time_s"]) == selection["issue_time_s"]]
    mapping = {(p["event_id"], str(p["issue_time_s"]), p["design_id"]): p for p in selected}
    need(len(selected) == len(mapping) == len(keys) == 8 and set(mapping) == set(keys), "eight original late panels required")
    for key in keys:
        for component, count in COMPONENTS.items():
            for target in range(count):
                check()
                yield marginal_row(mapping[key], component, target, selection["proposals_per_panel"])


def scientific_rows(rows):
    names = {"state": ["Road A inventory fraction", "Road B inventory fraction", "Road C inventory fraction"],
             "severity": ["Current local supply loss"],
             "recovery": ["Local supply loss at 2250 s", "Local supply loss at 2450 s", "Local supply loss at 2650 s"]}
    result = []
    for row in rows:
        result.append({"event": f"Synthetic event {int(row['event_id'].split('_')[1]) + 1}",
            "issue_time_s": float(row["issue_time_s"]),
            "observations": ("Boundary passage counts" if row["design_id"] == "BOUNDARY_COUNTS" else
                             "Boundary passage counts and two spatial density measurements"),
            "component": row["component"], "target": names[row["component"]][row["target_index"]],
            "truth": row["truth"], "original_central_95_interval": row["central_95_interval"],
            "completed_candidate_targets": row["A"], "finite_log_candidate_targets": row["L"],
            "recorded_positive_weight_candidate_targets": row["W"],
            "hard_zero_likelihood_candidates": row["hard_zero_likelihood_count"],
            "finite_log_zero_recorded_weight_candidates": row["finite_log_zero_weight_count"],
            "finite_range_classification": CATEGORIES[row["classification"]]})
    return result


def environment(allocation):
    return {"hostname": platform.node(), "machine": platform.machine(), "kernel_release": platform.release(),
        "python_executable": sys.executable, "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
        "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
        "analysis_allocation_id": allocation, "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS}}


def run(args):
    need(platform.system() == "Linux" and args.server_execution_ack == ACK
         and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == args.allocation_id, "declared server allocation required")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    selection, budget = config["panels"], config["budget"]
    need(selection == {"event_ids": [f"TUNE_{i:02d}" for i in range(4)], "issue_time_s": "2170",
         "design_ids": ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"],
         "proposals_per_panel": 32, "target_lengths": COMPONENTS}
         and budget["maximum_construction_wall_seconds"] == 60 and budget["maximum_peak_rss_mib"] == 512,
         "finite-range design differs")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, rows, error = monotonic(), [], None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 60 or peak() > 512:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise RuntimeError("finite-range 60 s/512 MiB budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            origin = Path(config["origin_run_dir"])
            inputs = {name: json.loads((origin / path).read_text(encoding="utf-8"))
                      for name, path in config["inputs"].items()}
            full, independent, completion = (inputs[k] for k in ("readout", "independent_summary", "host_completion"))
            need(full["source_commit"] == independent["source_commit"] == completion["source"]["commit"]
                 == config["origin_source_commit"] and all(r["all_requested_checks_passed"] for r in inputs.values())
                 and full["error"] is None and independent["error"] is None
                 and completion["status"] == "COMPLETED" and completion["actual_child_exit_code"] == 0
                 and completion["actual_independent_exit_code"] == 0, "original completion records differ")
            for row in retained_rows(full, config, guard):
                rows.append(row)
                log.write(f"{datetime.now(timezone.utc).isoformat()} {row['panel_id']} {row['component']}:{row['target_index']} {row['classification']}\n")
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        unresolved = sum(row["classification"] == "UNRESOLVED" for row in rows)
        complete = error is None and len(rows) == 56 and unresolved == 0
        if error is None and not complete:
            error = {"type": "UnresolvedFiniteRanges", "message": "retained marginal diagnostic incomplete"}
        metadata = {"scope": config["scope"], "source_commit": args.source_commit,
            "origin_source_commit": config["origin_source_commit"], "environment": environment(args.allocation_id),
            "all_requested_checks_passed": complete, "selected_panel_count": len({r["panel_id"] for r in rows}),
            "marginal_row_count": len(rows), "unresolved_row_count": unresolved, "error": error,
            "scientific_status": "FINITE_SUPPORT_CONSTRUCTED_PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
            "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak(),
            "new_continuous_solution_count": 0, "new_ctm_solution_count": 0,
            "new_likelihood_count": 0, "new_fit_count": 0, "new_score_count": 0}
        for filename, value in (("finite-support-readout.json", {**metadata, "rows": rows}),
                                ("finite-support-summary.json", metadata),
                                ("scientific-source-data.json", scientific_rows(rows))):
            with (args.output_dir / filename).open("x", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        log.write(f"{datetime.now(timezone.utc).isoformat()} {metadata['scientific_status']}\n")
    print(json.dumps({"all_requested_checks_passed": complete, "marginal_row_count": len(rows), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
