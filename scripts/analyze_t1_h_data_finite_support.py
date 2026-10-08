#!/usr/bin/env python3
"""Independent finite-range classification of retained late H predictions.

This readout does not recompute physics, likelihoods, weights, intervals or
scores. The original recorded proposal targets and weights are the only arrays
used, and no dataset labels or finite-range constructor are imported.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
from time import monotonic

from analyze_t1_two_signal_finite_measurement import environment

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ("state", "severity", "recovery")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact(recorded, expected, name):
    require(recorded == expected, "independent retained finite-range mismatch: " + name)


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def closed_range(values):
    if not values or not all(number(value) and 0 <= value <= 1 for value in values):
        return None
    return [min(values), max(values)]


def marginal(panel, component, index):
    """Directly form the three nested recorded sets and classify one truth."""
    proposals = panel.get("proposals", [])
    posterior = panel.get("posterior") or {}
    weights = posterior.get("weights")
    score = (panel.get("score") or {}).get("h")
    scored = (score or {}).get("component_scores", {}).get(component, {}).get("targets", [])
    target = scored[index] if index < len(scored) else {}
    truth, interval = target.get("truth"), target.get("central_95_interval")
    flag = target.get("truth_in_interval")
    a, l, w = [], [], []
    hard_zero, underflow = 0, 0
    valid = len(proposals) == 32 and isinstance(weights, list) and len(weights) == len(proposals)
    valid = valid and panel.get("error") is None and posterior.get("status") == "EVALUABLE"
    for i, proposal in enumerate(proposals):
        hard = proposal.get("zero_likelihood") is True
        hard_zero += int(hard)
        completed = (proposal.get("error") is None and proposal.get("forward_id") is not None
                     and isinstance(proposal.get("targets"), dict))
        if not completed:
            valid = False
            continue
        values = proposal["targets"].get(component, [])
        value = values[index] if index < len(values) else None
        a.append(value)
        weight = weights[i] if isinstance(weights, list) and i < len(weights) else None
        prior, density, likelihood = (proposal.get(k) for k in ("log_prior", "log_proposal", "log_likelihood"))
        live = all(number(v) for v in (prior, density, likelihood))
        if live:
            l.append(value)
        if not number(weight) or weight < 0:
            valid = False
        else:
            if weight > 0:
                w.append(value)
                valid = valid and live
            if live and weight == 0:
                underflow += 1
        valid = valid and (not hard or (likelihood is None and weight == 0))
        valid = valid and (hard or number(likelihood))
        valid = valid and number(prior) and number(density)
    ranges = {key: {"count": len(values), "range": closed_range(values)}
              for key, values in (("A", a), ("L", l), ("W", w))}
    error = None
    if any(row["count"] > 0 and row["range"] is None for row in ranges.values()):
        error = "INVALID_RETAINED_RECORD"
    elif not a:
        error = "EMPTY_COMPLETED_RANGE"
    elif not l:
        error = "EMPTY_FINITE_LOG_RANGE"
    elif not w:
        error = "EMPTY_POSITIVE_WEIGHT_RANGE"
    else:
        valid = valid and all(row["range"] is not None for row in ranges.values())
        valid = valid and number(truth) and 0 <= truth <= 1
        valid = valid and isinstance(interval, list) and len(interval) == 2
        if valid:
            valid = all(number(v) and 0 <= v <= 1 for v in interval) and interval[0] <= interval[1]
        if valid:
            within = interval[0] <= truth <= interval[1]
            valid = isinstance(flag, bool) and flag == within
            valid = valid and ranges["W"]["range"][0] <= interval[0] <= interval[1] <= ranges["W"]["range"][1]
        if not valid:
            error = "INVALID_RETAINED_RECORD"
    classification = "UNRESOLVED"
    if error is None:
        if not ranges["A"]["range"][0] <= truth <= ranges["A"]["range"][1]:
            classification = "OUTSIDE_A_RANGE"
        elif not ranges["L"]["range"][0] <= truth <= ranges["L"]["range"][1]:
            classification = "OUTSIDE_L_RANGE"
        elif not ranges["W"]["range"][0] <= truth <= ranges["W"]["range"][1]:
            classification = "OUTSIDE_W_RANGE"
        elif not interval[0] <= truth <= interval[1]:
            classification = "OUTSIDE_ORIGINAL_CENTRAL_INTERVAL"
        else:
            classification = "CONTAINED_IN_ORIGINAL_CENTRAL_INTERVAL"
    # Unresolved non-JSON numbers remain absent diagnostic fields, not invented predictions.
    truth = None if isinstance(truth, (int, float)) and not math.isfinite(truth) else truth
    if isinstance(interval, list) and any(isinstance(value, (int, float)) and not math.isfinite(value) for value in interval):
        interval = None
    return {"panel_id": panel["panel_id"], "event_id": panel["event_id"], "issue_time_s": panel["issue_time_s"],
        "design_id": panel["design_id"], "component": component, "target_index": index,
        "truth": truth, "central_95_interval": interval, **ranges,
        "hard_zero_likelihood_count": hard_zero, "finite_log_zero_weight_count": underflow,
        "classification": classification, "error": error}


def rows_from_original(original, config, check=lambda: None):
    settings = config["panels"]
    selected = {}
    for panel in original["panels"]:
        if str(panel["issue_time_s"]) != settings["issue_time_s"]:
            continue
        key = panel["event_id"], panel["design_id"]
        require(key not in selected, "duplicate retained late panel")
        selected[key] = panel
    order = [(event, design) for event in settings["event_ids"] for design in settings["design_ids"]]
    require(set(selected) == set(order), "the eight original late panels are not retained")
    result = []
    for key in order:
        for component in COMPONENTS:
            for index in range(settings["target_lengths"][component]):
                check()
                result.append(marginal(selected[key], component, index))
    return result


def design_check(config):
    p, budget, readout = config["panels"], config["budget"], config["readout"]
    require(p["event_ids"] == [f"TUNE_{i:02d}" for i in range(4)] and p["issue_time_s"] == "2170"
        and p["design_ids"] == ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]
        and p["proposals_per_panel"] == 32 and p["target_lengths"] == {"state": 3, "severity": 1, "recovery": 3},
        "the finite original panel allocation differs")
    require(budget["threads"] == 1 and budget["maximum_panels"] == 8 and budget["maximum_marginal_rows"] == 56
        and budget["maximum_construction_wall_seconds"] == budget["maximum_independent_wall_seconds"] == 60
        and budget["maximum_peak_rss_mib"] == 512
        and budget["maximum_new_continuous_solutions"] == budget["maximum_new_ctm_solutions"] == 0,
        "the fixed zero-new-solution readout budget differs")
    require(readout["comparison"] == "EXACT_RECORDED_BINARY64_INCLUSIVE_ENDPOINTS"
        and readout["recompute_weights_likelihood_physics_or_scores"] is False
        and readout["dataset_evaluation_labels_reopened"] is False, "the new diagnostic scope differs")


def completed_origin(original, summary, host, config):
    source = config["origin_source_commit"]
    require(original["source_commit"] == summary["source_commit"] == host["source"]["commit"] == source,
        "the completed original source differs")
    require(original["all_requested_checks_passed"] is True and original["error"] is None
        and summary["all_requested_checks_passed"] is True and summary["error"] is None,
        "the original H/data independent completion is not available")
    require(host["status"] == "COMPLETED" and host["actual_child_exit_code"] == host["actual_independent_exit_code"] == 0
        and host["runtime_and_source_unchanged"] is True and host["child_runtime_and_allocation_match"] == [True, True]
        and host["child_inputs_unchanged"] == [True, True] and host["all_requested_checks_passed"] is True
        and host["process_record_failure"] is None, "the original actual-exit completion is not available")


def write_new(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False, allow_nan=False)


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("finite-range independent readout requires its current server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, rows, error, constructor_error = monotonic(), [], None, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 60 or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise RuntimeError("finite-range independent 60 s/512 MiB budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            config = json.loads(args.config.read_text(encoding="utf-8"))
            design_check(config)
            origin = Path(config["origin_run_dir"])
            original = json.loads((origin / config["inputs"]["readout"]).read_text(encoding="utf-8"))
            receipt = json.loads((origin / config["inputs"]["independent_summary"]).read_text(encoding="utf-8"))
            host = json.loads((origin / config["inputs"]["host_completion"]).read_text(encoding="utf-8"))
            completed_origin(original, receipt, host, config)
            current = json.loads((args.input_dir / "finite-support-readout.json").read_text(encoding="utf-8"))
            small = json.loads((args.input_dir / "finite-support-summary.json").read_text(encoding="utf-8"))
            for record in (current, small):
                require(record["source_commit"] == args.source_commit and record["scope"] == config["scope"]
                    and record["environment"]["analysis_allocation_id"] == args.allocation_id,
                    "current finite-range source or allocation differs")
            constructor_error = current["error"]
            expected = rows_from_original(original, config, guard)
            require(len(current["rows"]) <= len(expected), "the new diagnostic has additional marginal rows")
            for index, row in enumerate(current["rows"]):
                guard()
                exact(row, expected[index], f"marginal {index + 1}")
                rows.append(expected[index])
                log.write(f"{datetime.now(timezone.utc).isoformat()} M{index + 1:02d} {row['classification']}\n")
            unresolved = sum(row["classification"] == "UNRESOLVED" for row in rows)
            for key in ("selected_panel_count", "marginal_row_count", "unresolved_row_count", "error"):
                exact(small[key], current[key], "constructor summary " + key)
            exact(current["marginal_row_count"], len(rows), "retained marginal count")
            exact(current["unresolved_row_count"], unresolved, "unresolved marginal count")
            require(len(rows) == 56 and current["selected_panel_count"] == 8 and unresolved == 0
                and current["error"] is None and current["all_requested_checks_passed"] is True,
                "the new diagnostic is partial or retains unresolved marginals")
            require(current["elapsed_seconds"] <= 60 and current["peak_rss_mib"] <= 512,
                "the original new diagnostic exceeded its fixed resource budget")
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        unresolved = sum(row["classification"] == "UNRESOLVED" for row in rows)
        complete = error is None and len(rows) == 56 and unresolved == 0
        metadata = {"scope": "T1_H_DATA_RETAINED_FINITE_SUPPORT_DEVELOPMENT_ONLY", "source_commit": args.source_commit,
            "environment": environment(args.allocation_id), "all_requested_checks_passed": complete,
            "scientific_status": "FINITE_SUPPORT_INDEPENDENT_COMPLETE" if complete else "PARTIAL",
            "selected_panel_count": len({row["panel_id"] for row in rows}), "marginal_row_count": len(rows),
            "unresolved_row_count": unresolved, "classification_counts": dict(Counter(row["classification"] for row in rows)),
            "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024, "error": error,
            "constructor_error": constructor_error, "new_physics_likelihood_fit_or_score_count": 0,
            "formal_rplus_result_changed": False, "rw2700_enabled": False,
            "pinn_calibration_or_real_validation": False}
        write_new(args.output_dir / "independent-readout.json", {**metadata, "rows": rows})
        write_new(args.output_dir / "independent-summary.json", metadata)
        log.write(f"{datetime.now(timezone.utc).isoformat()} {metadata['scientific_status']}\n")
    print(json.dumps({"all_requested_checks_passed": complete, "marginal_row_count": len(rows), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-dir", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("source-commit", "allocation-id"):
        parser.add_argument("--" + name, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
