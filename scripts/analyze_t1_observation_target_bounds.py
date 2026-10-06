#!/usr/bin/env python3
"""Independent algebraic readout of two-point target bounds; no traffic solver."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

from analyze_t1_two_signal_finite_measurement import environment

SCOPE = "T1_OBSERVATION_EQUIVALENCE_TARGET_BOUNDS_DEVELOPMENT_ONLY"
TARGETS = ("CURRENT_SUPPLY_LOSS", "ROAD_A_INVENTORY_FRACTION",
           "ROAD_B_INVENTORY_FRACTION", "ROAD_C_INVENTORY_FRACTION")
MODELS = ("CONTINUOUS", "FINE_CTM")


def need(condition, message):
    if not condition:
        raise ValueError(message)


def verify(source, bounds, storage):
    """Check eight scalar pairs directly from their retained endpoint values."""
    storage = tuple(Q(value) for value in storage)
    need(len(storage) == 3 and all(value > 0 for value in storage), "three positive physical-road storages required")
    need(Q(bounds["issue_time_s"]) == Q(source["issue_time_s"]), "issue time mismatch")
    need(bounds["interpretation"] == "PAIRWISE_DETERMINISTIC_LOWER_BOUNDS", "interpretation mismatch")
    closed_duration = Q(source["continuous_closed_window"]["positive_receiving_loss_duration_s"])
    released_duration = Q(source["continuous_released_window"]["positive_receiving_loss_duration_s"])
    labels = ["RECEIVING_BLOCKED", "RECEIVING_CLEAR"]
    need(closed_duration > 0 and released_duration == 0, "retained continuous categories do not support the labels")
    need(bounds["continuous_current_J2_labels"] == labels, "continuous label mismatch")
    expected = {}
    for model in MODELS:
        convert = Q if model == "CONTINUOUS" else lambda value: Q.from_float(float(value))
        loss = source["current_supply_loss_at_issue"]
        expected[model, TARGETS[0]] = (convert(loss["closed"]), convert(loss["released"]))
        for index, target in enumerate(TARGETS[1:]):
            if model == "CONTINUOUS":
                inventories = source["continuous_physical_road_inventory_veh_at_issue"]
                pair = (inventories["closed"][index], inventories["released"][index])
            else:
                pair = (source["fine_ctm_closed_window"]["road_inventory_veh_at_issue"][index],
                        source["fine_ctm_released_window"]["road_inventory_veh_at_issue"][index])
            expected[model, target] = tuple(convert(value) / storage[index] for value in pair)
    rows = bounds["scalar_targets"]
    need(len(rows) == 8, "exactly eight scalar target rows required")
    seen = set()
    for row in rows:
        key = row["model_id"], row["target_id"]
        need(key in expected and key not in seen, "unknown or duplicate scalar target")
        seen.add(key)
        closed, released = expected[key]
        diameter, midpoint = abs(closed - released), (closed + released) / 2
        radius = diameter / 2
        values = {"closed_target": closed, "released_target": released,
                  "target_pair_diameter": diameter, "worst_case_absolute_error_lower_bound": radius,
                  "pair_midpoint": midpoint}
        for name, value in values.items():
            need(isinstance(row[name], str) and Q(row[name]) == value, "incorrect exact field: " + name)
            decimal = row[name + "_decimal"]
            need(type(decimal) in (int, float) and decimal == float(value), "incorrect decimal field: " + name)
        need(2 * Q(row["worst_case_absolute_error_lower_bound"]) == Q(row["target_pair_diameter"]), "half-diameter relation")
        need(abs(midpoint - closed) == abs(midpoint - released) == radius, "midpoint endpoint errors")
        need(max(closed, released) - min(closed, released) == diameter, "pair covering diameter")
    need(seen == set(expected), "missing scalar target")
    return {"all_requested_checks_passed": True, "verified_scalar_target_count": len(seen),
            "continuous_current_J2_labels": labels, "interpretation": bounds["interpretation"]}


def run(args):
    allocation = os.environ.get("T1_REFERENCE_ALLOCATION_ID")
    if platform.system() != "Linux" or not allocation:
        raise RuntimeError("actual target bounds are read only in the current server allocation")
    import resource
    import signal
    started, report, error, config = monotonic(), {}, None, {}
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    def guard(_signum=None, _frame=None):
        need(monotonic() - started <= 10 and peak() <= 512, "independent 10 s / 512 MiB budget exceeded")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .1, .1)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        budget = config["budget"]
        need(config["scope"] == SCOPE and budget["maximum_independent_wall_seconds"] == 10
             and budget["maximum_peak_rss_mib"] == 512 and budget["maximum_scalar_targets"] == 8
             and budget["threads"] == 1, "fixed target-bounds scope and budget required")
        origin = config["origin"]
        need(args.input_path.resolve() == (Path(origin["run_dir"]) / origin["source_data_relative_path"]).resolve(), "origin source data mismatch")
        source = json.loads(args.input_path.read_text(encoding="utf-8"))
        bounds = json.loads(args.bounds_path.read_text(encoding="utf-8"))
        need(Q(config["issue_time_s"]) == Q(source["issue_time_s"]), "design issue time mismatch")
        report = verify(source, bounds, config["jam_storage_veh_per_physical_road"])
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and report.get("all_requested_checks_passed") is True
    summary = {**report, "scope": SCOPE, "source_commit": args.source_commit,
               "input_source_commit": config.get("origin", {}).get("source_commit"),
               "environment": environment(allocation), "error": error, "all_requested_checks_passed": complete,
               "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak()}
    args.output_path.parent.mkdir(parents=True, exist_ok=True)
    with args.output_path.open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2, ensure_ascii=False, allow_nan=False)
    print(json.dumps({"all_requested_checks_passed": complete, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-path", "bounds-path", "output-path"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
