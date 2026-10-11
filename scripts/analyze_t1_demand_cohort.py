#!/usr/bin/env python3
"""Independent attempted-demand accounting from completed cumulative boundaries.

No traffic, control, probability, or former physical checks are rerun.  The
integrals below use rate-increment time moments, not the constructor's joint
breakpoint trapezoids.  Actual reference files are read only on the server.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

from run_t1_two_signal_supply_loss_reference import environment, write_new


ARMS = ("NO_EVENT", "D060", "D180", "D300", "D420")
DURATIONS = (0, 60, 180, 300, 420)
BUDGET = {"maximum_seconds_per_child": 20, "maximum_peak_rss_mib": 512,
          "threads": 1, "new_continuous_solutions": 0, "new_ctm_solutions": 0,
          "maximum_local_small_records_bytes": 131072, "automatic_retry_or_extension": False}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _segments(rows, horizon):
    require(isinstance(rows, list) and bool(rows), "empty cumulative boundary")
    parsed = []
    end, count = Q(0), Q(0)
    for row in rows:
        a, b, initial, rate = (Q(row[key]) for key in
            ("start_s", "end_s", "initial_count_veh", "rate_veh_per_s"))
        require(a == end and a < b <= horizon, "boundary intervals must tile the horizon")
        require(initial == count and initial >= 0 and rate >= 0,
                "boundary must start empty and remain continuous and nonnegative")
        parsed.append((a, b, initial, rate))
        end, count = b, initial + rate * (b - a)
    require(end == horizon, "boundary horizon incomplete")
    return parsed


def independent_ledger(boundaries, horizon=Q(5400), demand=Q(75, 416), free_time=Q(54)):
    """Exact cohort endpoints from five continuous recorded node boundaries."""
    horizon, demand, free_time = Q(horizon), Q(demand), Q(free_time)
    require(horizon > 0 and demand > 0 and free_time >= 0,
            "positive horizon and demand, nonnegative free-flow time required")
    require(isinstance(boundaries, list) and len(boundaries) == 5,
            "five cumulative node boundaries required")
    curves = [_segments(rows, horizon) for rows in boundaries]
    starts = [[row[0] for row in curve] for curve in curves]

    def value(index, time):
        a, _, initial, rate = curves[index][bisect_right(starts[index], time) - 1]
        return initial + rate * (time - a)

    cuts = {Q(0), horizon}
    cuts.update(row[0] for curve in curves for row in curve)
    if 0 < free_time < horizon:
        cuts.add(free_time)
    # Every checked inequality is affine between these exact breakpoints.
    for time in sorted(cuts):
        entered, exited = value(0, time), value(4, time)
        require(0 <= exited <= entered <= demand * time,
                "cohort order requires exited <= entered <= attempted")
        require(exited <= demand * max(Q(0), time - free_time),
                "exit precedes attempted departure plus free-flow travel")

    def integral(index):
        # Each infinitesimal increment remains in N(t) for H minus its time.
        return sum((rate * (b - a) * (horizon - (a + b) / 2)
                    for a, b, _, rate in curves[index]), Q(0))

    attempts = demand * horizon
    area_attempts = demand * horizon ** 2 / 2
    area_free_departures = demand * max(Q(0), horizon - free_time) ** 2 / 2
    area_entered, area_exited = integral(0), integral(4)
    delay = area_free_departures - area_exited
    return {
        "attempted_vehicles": attempts,
        "entered_vehicles": value(0, horizon),
        "completed_vehicles": value(4, horizon),
        "not_entered_vehicles": attempts - value(0, horizon),
        "unfinished_vehicles": attempts - value(4, horizon),
        "unentered_cohort_exposure_veh_s": area_attempts - area_entered,
        "in_network_vehicle_time_veh_s": area_entered - area_exited,
        "total_cohort_vehicle_time_veh_s": area_attempts - area_exited,
        "truncated_free_flow_exposure_veh_s": area_attempts - area_free_departures,
        "finite_horizon_delay_lower_bound_veh_s": delay,
        "delay_lower_bound_s_per_attempt": delay / attempts,
    }


def read_config(path):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    require((Q(config["horizon_s"]), Q(config["demand_veh_per_s"]),
             Q(config["free_flow_time_s"])) == (Q(5400), Q(75, 416), Q(54)),
            "fixed cohort horizon, demand or free-flow time changed")
    origins = config["origins"]
    require(set(origins) == {"baseline", "duration"}
            and origins["baseline"]["arms"] == ["NO_EVENT"]
            and origins["duration"]["arms"] == list(ARMS[1:]),
            "all five previously completed cases must be retained")
    require(config["budget"] == BUDGET, "fixed zero-traffic readout budget changed")
    return config


def read_boundaries(origin, arm):
    directory = Path(origin["run_dir"])
    # Original completion is bound by the parent and constructor.  Only the
    # cumulative fields needed for this new endpoint are read independently.
    record = json.loads((directory / "traffic-results" /
                         (arm + "_reference-boundaries.json")).read_text(encoding="utf-8"))
    require(record["status"] == "SERIAL_BOUNDARIES_CLOSED"
            and record["error"] is None and Q(record["completed_until_s"]) == 5400,
            "original cumulative boundaries are incomplete")
    return record["boundaries"]


def scientific_rows(rows):
    """Keep exact and decimal quantities; subtract the reference exactly once."""
    require(tuple(row["arm_id"] for row in rows) == ARMS, "five ordered cohort results required")
    reference = rows[0]["ledger"]

    def quantity(value):
        return {"value": float(value), "exact_fraction": str(value)}

    output = []
    for row, duration in zip(rows, DURATIONS):
        values = row["ledger"]
        output.append({
            "scenario": "No closure" if duration == 0 else f"{duration} s closure",
            "closure_duration_s": duration,
            "cohort": {key: quantity(value) for key, value in values.items()},
            "event_minus_no_event": {
                key: quantity(values[key] - reference[key]) for key in
                ("finite_horizon_delay_lower_bound_veh_s", "delay_lower_bound_s_per_attempt",
                 "unfinished_vehicles", "not_entered_vehicles")},
        })
    return output


def run(args):
    require(platform.system() == "Linux" and bool(os.environ.get("T1_REFERENCE_ALLOCATION_ID")),
            "actual demand-cohort readout requires the allocated Linux server")
    import resource
    import signal

    args.output_dir.mkdir(parents=True, exist_ok=False)
    started = monotonic()
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    rows, error = [], None

    def guard(_signum=None, _frame=None):
        require(monotonic() - started <= 20 and peak() <= 512,
                "independent demand-cohort readout exceeded 20 s or 512 MiB")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = read_config(args.config)
        saved = json.loads((args.input_dir / "cohort-readout.json").read_text(encoding="utf-8"))
        constructed = json.loads((args.input_dir / "cohort-summary.json").read_text(encoding="utf-8"))
        require(saved["source_commit"] == constructed["source_commit"] == args.source_commit
                and constructed["error"] is None and constructed["all_requested_checks_passed"] is True
                and constructed["environment"]["t1_reference_allocation_id"] ==
                    os.environ["T1_REFERENCE_ALLOCATION_ID"],
                "same-source completed cohort construction and allocation required")
        require(tuple(row["arm_id"] for row in saved["rows"]) == ARMS,
                "constructed cohort rows must retain all five cases in order")
        for arm, duration, retained in zip(ARMS, DURATIONS, saved["rows"]):
            guard()
            origin = config["origins"]["baseline" if arm == "NO_EVENT" else "duration"]
            ledger = independent_ledger(read_boundaries(origin, arm))
            require(retained["closure_duration_s"] == duration,
                    "constructed closure duration differs")
            require(retained["ledger"] == {key: str(value) for key, value in ledger.items()},
                    "independent rate-moment integral differs from recorded cohort ledger")
            rows.append({"arm_id": arm, "closure_duration_s": duration, "ledger": ledger})
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    passed = error is None and len(rows) == 5
    summary = {
        "source_commit": args.source_commit, "all_requested_checks_passed": passed,
        "all_five_cases_analyzed": len(rows) == 5, "row_count": len(rows), "error": error,
        "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak(),
        "environment": environment(), "new_traffic_solutions": 0,
        "original_physical_readout_repeated": False,
        "rows": [{**row, "ledger": {key: str(value) for key, value in row["ledger"].items()}}
                 for row in rows],
    }
    write_new(args.output_dir / "independent-summary.json", summary)
    if passed:
        write_new(args.output_dir / "scientific-source-data.json", {
            "title": "Attempted-demand accounting across fixed road-closure durations",
            "units": {"time": "s", "vehicles": "veh", "vehicle_time": "veh s",
                      "normalized_delay": "s per attempted vehicle"},
            "observation_horizon_s": 5400, "free_flow_travel_time_s": 54,
            "semantics": "Finite-horizon lower bound for every attempted trip; unentered demand is not a simulated external queue.",
            "rows": scientific_rows(rows),
        })
    print(json.dumps({"all_requested_checks_passed": passed, "analyzed_case_count": len(rows), "error": error}))
    return 0 if passed else 2


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-dir", "output-dir"):
        result.add_argument("--" + name, type=Path, required=True)
    result.add_argument("--source-commit", required=True)
    return result


if __name__ == "__main__":
    raise SystemExit(run(parser().parse_args()))
