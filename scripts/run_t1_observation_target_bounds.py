#!/usr/bin/env python3
"""Exact pairwise target separation from a retained small scientific record."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

from run_t1_two_signal_supply_loss_reference import environment


def derive(source, storage):
    """Compute deterministic two-history bounds separately within each model."""
    rows = []
    supply = source["current_supply_loss_at_issue"]
    continuous = source["continuous_physical_road_inventory_veh_at_issue"]
    ctm = {case: source[f"fine_ctm_{case}_window"]["road_inventory_veh_at_issue"]
           for case in ("closed", "released")}
    for model, inventories, convert in (("CONTINUOUS", continuous, lambda x: Q(str(x))),
                                        ("FINE_CTM", ctm, Q.from_float)):
        pairs = [("CURRENT_SUPPLY_LOSS", Q(str(supply["closed"])), Q(str(supply["released"])))]
        for index, road in enumerate(("A", "B", "C")):
            jam = Q(str(storage[index]))
            pairs.append((f"ROAD_{road}_INVENTORY_FRACTION",
                          convert(inventories["closed"][index]) / jam,
                          convert(inventories["released"][index]) / jam))
        for target, closed, released in pairs:
            diameter = abs(closed - released)
            quantities = {"closed_target": closed, "released_target": released,
                          "target_pair_diameter": diameter,
                          "worst_case_absolute_error_lower_bound": diameter / 2,
                          "pair_midpoint": (closed + released) / 2}
            rows.append({"model_id": model, "target_id": target,
                         **{key: str(value) for key, value in quantities.items()},
                         **{key + "_decimal": float(value) for key, value in quantities.items()}})
    return {"issue_time_s": source["issue_time_s"], "scalar_targets": rows,
            "interpretation": "PAIRWISE_DETERMINISTIC_LOWER_BOUNDS",
            "continuous_current_J2_labels": [
                "RECEIVING_BLOCKED" if Q(str(source[f"continuous_{case}_window"]["positive_receiving_loss_duration_s"])) > 0
                else "RECEIVING_CLEAR" for case in ("closed", "released")]}


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def run(args):
    if platform.system() != "Linux" or not os.environ.get("T1_REFERENCE_ALLOCATION_ID"):
        raise RuntimeError("target-bound readout requires its declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, result, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    def guard(_signum=None, _frame=None):
        if monotonic() - started > 10 or peak() > 512 * 1024:
            raise RuntimeError("target-bound readout exceeded 10 s or 512 MiB")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .1, .1)
    try:
        budget = config["budget"]
        if (config["scope"] != "T1_OBSERVATION_EQUIVALENCE_TARGET_BOUNDS_DEVELOPMENT_ONLY"
                or budget["maximum_readout_wall_seconds"] != 10
                or budget["maximum_independent_wall_seconds"] != 10
                or budget["maximum_peak_rss_mib"] != 512 or budget["maximum_scalar_targets"] != 8
                or budget["threads"] != 1
                or config["jam_storage_veh_per_physical_road"] != ["75/2"] * 3):
            raise ValueError("fixed target-bound scope, units or budget changed")
        expected = Path(config["origin"]["run_dir"]) / config["origin"]["source_data_relative_path"]
        if args.input_path.resolve() != expected.resolve():
            raise ValueError("input scientific record differs from the fixed existing run")
        guard()
        source = json.loads(args.input_path.read_text(encoding="utf-8"))
        result = derive(source, config["jam_storage_veh_per_physical_road"])
        guard()
        write_new(args.output_dir / "bounds-source-data.json", result)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and len(result.get("scalar_targets", [])) == 8
    summary = {"scope": config["scope"], "source_commit": args.source_commit,
               "environment": environment(), "elapsed_seconds": monotonic() - started,
               "peak_rss_mib": peak() / 1024, "error": error,
               "all_requested_checks_passed": complete,
               "scalar_target_count": len(result.get("scalar_targets", [])),
               "new_traffic_solution_count": 0}
    write_new(args.output_dir / "summary.json", summary)
    print(json.dumps({key: summary[key] for key in ("all_requested_checks_passed", "scalar_target_count", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-path", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
