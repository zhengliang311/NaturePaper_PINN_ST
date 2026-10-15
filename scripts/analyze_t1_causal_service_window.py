#!/usr/bin/env python3
"""Independently read the finite-delay service certificate from old evidence.

Only a bounded pre-decision cumulative-flow prefix and the completed side-road
ledger levels are inspected.  No traffic solver, constructor, future main-road
trace, or new ledger integration is used.
"""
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

FIELDS = ("attempted_vehicles", "entered_vehicles", "completed_vehicles",
          "not_entered_vehicles", "unfinished_vehicles", "unentered_cohort_exposure_veh_s",
          "in_network_vehicle_time_veh_s", "total_cohort_vehicle_time_veh_s",
          "truncated_free_flow_exposure_veh_s", "finite_horizon_delay_lower_bound_veh_s",
          "delay_lower_bound_s_per_attempt")
HARM_FIELDS = (FIELDS[9], FIELDS[3], FIELDS[4])


def environment():
    import numpy as np
    return {"hostname": platform.node(), "machine": platform.machine(), "kernel_release": platform.release(),
            "python_executable": sys.executable, "python": sys.version, "numpy": np.__version__,
            "numpy_module_file": np.__file__, "cpu_affinity": sorted(os.sched_getaffinity(0)),
            "pid": os.getpid(), "ppid": os.getppid(),
            "t1_reference_allocation_id": os.environ["T1_REFERENCE_ALLOCATION_ID"],
            "thread_environment": {key: os.environ.get(key) for key in ("OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "PYTHONNOUSERSITE", "PYTHONHASHSEED")}}


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def left_value(rows, time):
    """Read an endpoint from a segment ending there, never its future segment."""
    time = Q(time)
    for row in rows:
        start = Q(row["start_s"])
        if start >= time:
            break
        end = Q(row["end_s"])
        if start < time <= end:
            count, rate = Q(row["initial_count_veh"]), Q(row["rate_veh_per_s"])
            require(count >= 0 and rate >= 0, "negative pre-decision cumulative flow")
            return count + rate * (time - start)
    raise ValueError("pre-decision endpoint is not covered")


def independent_prefix(boundaries, decision=Q(1517), delay=Q(30), storage=Q(75, 4), maximum=256):
    """Clip B3 to [s-b,s] and independently integrate its nonnegative rates."""
    decision, delay, storage = Q(decision), Q(delay), Q(storage)
    require(len(boundaries) == 5 and decision > delay > 0 and storage > 0,
            "five boundaries and valid prefix domain required")
    lo, hi = decision - delay, decision
    entering = left_value(boundaries[2], hi)
    exit_start = left_value(boundaries[3], lo)
    position, expected_count, increment, pieces = lo, exit_start, Q(0), []
    for row in boundaries[3]:
        start = Q(row["start_s"])
        if start >= hi:
            break
        end = Q(row["end_s"])
        if end <= lo:
            continue
        a, b = max(start, lo), min(end, hi)
        require(a == position and a < b, "past exit pieces overlap or leave a gap")
        rate, initial = Q(row["rate_veh_per_s"]), Q(row["initial_count_veh"])
        value = initial + rate * (a - start)
        require(rate >= 0 and value == expected_count,
                "past exit prefix is discontinuous or decreasing")
        pieces.append({"start_s": str(a), "end_s": str(b),
                       "initial_count_veh": str(value), "rate_veh_per_s": str(rate)})
        require(len(pieces) <= maximum, "past exit piece budget exceeded")
        increment += rate * (b - a)
        position, expected_count = b, value + rate * (b - a)
    require(position == hi, "past exit prefix does not reach the decision time")
    exit_stop = left_value(boundaries[3], hi)
    require(exit_stop == exit_start + increment, "independent exit increment differs")
    gamma = exit_start + storage - entering
    require(gamma >= 0, "negative receiving storage margin in original prefix")
    return {"decision_s": str(decision), "backward_delay_s": str(delay),
            "storage_veh": str(storage), "entering_at_decision_veh": str(entering),
            "exit_at_retarded_s_veh": str(exit_start), "exit_at_decision_veh": str(exit_stop),
            "gamma_veh": str(gamma), "exit_segment_count": len(pieces),
            "past_exit_pieces": pieces, "zero_past_exit": increment == 0,
            "zero_storage_margin": gamma == 0}


def independent_windows(origin, decision=Q(1517), delay=Q(30)):
    """Derive service windows directly from displayed greens and lost times."""
    signal, intervention = origin["signals"], origin["intervention"]
    start, stop = Q(intervention["start_s"]), Q(intervention["end_s"])
    cycle, startup = Q(signal["cycle_s"]), Q(signal["startup_no_entry_s"])
    clearance = Q(signal["yellow_s"]) + Q(signal["all_red_s"])
    require(start == 1518 and stop == 1578 and cycle == 60 and startup == 2
            and clearance == 5 and intervention["junction"] == "J2"
            and intervention["outside_window"] == "baseline" and intervention["J1"] == "unchanged",
            "fixed action period, clearance or unaffected junction differs")
    rows = {row["id"]: row for row in intervention["actions"]}
    require(len(rows) == len(intervention["actions"]), "duplicate action definitions")
    windows = {}
    for key, action in (("baseline", "KEEP"), ("transfer", "TO_SIDE")):
        main, side = Q(rows[action]["main_green_s"]), Q(rows[action]["side_green_s"])
        require(main + side + 2 * clearance == cycle
                and all(Q(signal["minimum_displayed_green_s"]) <= g
                        <= Q(signal["maximum_displayed_green_s"]) for g in (main, side)),
                "displayed greens violate the fixed model constraints")
        windows[key + "_main"] = [str(start + startup), str(start + main)]
        windows[key + "_side"] = [str(start + main + clearance + startup),
                                  str(start + main + clearance + side)]
    require(windows == {"baseline_main": ["1520", "1543"], "baseline_side": ["1550", "1573"],
                        "transfer_main": ["1520", "1535"], "transfer_side": ["1542", "1573"]},
            "the fixed eight-second transfer changed")
    windows.update(removed_main=[windows["transfer_main"][1], windows["baseline_main"][1]],
                   added_side=[windows["transfer_side"][0], windows["baseline_side"][0]],
                   causal_horizon=[str(Q(decision)), str(Q(decision) + Q(delay))])
    return windows


def independent_side_rows(scientific, loads=("LOW", "HIGH")):
    """Subtract eleven original levels once; do not reintegrate old curves."""
    require(scientific["group_columns"] == ["load", "clearance_s", "action", "group", *FIELDS],
            "original side ledger schema differs")
    output = []
    for load in loads:
        levels = {}
        for name, action in (("baseline", "KEEP"), ("transfer", "TO_SIDE")):
            matches = [row for row in scientific["group_rows"]
                       if row[:4] == [load, "2100", action, "SIDE_J2"]]
            require(len(matches) == 1 and len(matches[0]) == 4 + len(FIELDS),
                    "one original side ledger per load and action required")
            levels[name] = {field: str(Q(value)) for field, value in zip(FIELDS, matches[0][4:])}
        difference = {field: str(Q(levels["transfer"][field]) - Q(levels["baseline"][field]))
                      for field in FIELDS}
        output.append({"load": load, **levels, "difference": difference,
                       "strict_delay_improvement": Q(difference[FIELDS[9]]) < 0,
                       "no_harm": all(Q(difference[field]) <= 0 for field in HARM_FIELDS)})
    return output


def verify_readout(config, origin, boundaries, scientific, saved, guard=lambda: None, result=None):
    """Independent prefix and raw-ledger comparison, also for finite fixtures."""
    if result is None:
        result = {}
    guard()
    index = config["link_index"]
    length = Q(origin["main_lengths_m"][index])
    delay = length / Q(origin["fundamental_diagram"]["w_mps"])
    storage = length * Q(origin["fundamental_diagram"]["jam_vehpm"])
    decision = Q(config["decision_s"])
    prefix = independent_prefix(boundaries, decision, delay, storage,
                                config["budget"]["maximum_prefix_pieces"])
    require(saved["prefix"] == prefix, "saved prefix premises or clipped pieces differ")
    result["prefix"] = prefix
    guard()
    windows = independent_windows(origin, decision, delay)
    require(saved["windows"] == windows, "saved signal or causal windows differ")
    result["windows"] = windows
    guard()
    side = independent_side_rows(scientific, config["loads"])
    require(saved["side_comparisons"] == side, "saved original side levels or differences differ")
    result["side_comparisons"] = side
    start, stop = map(Q, windows["removed_main"])
    causal_start, causal_stop = map(Q, windows["causal_horizon"])
    window_contained = causal_start <= start < stop <= causal_stop
    main_unchanged = prefix["zero_storage_margin"] and prefix["zero_past_exit"] and window_contained
    supported = main_unchanged and all(row["strict_delay_improvement"] and row["no_harm"] for row in side)
    require(saved["certificate_supported"] is supported, "saved certificate differs from its premises")
    require(saved["removed_window_within_causal_horizon"] is window_contained
            and saved["main_flow_unchanged_for_all_continuations"] is main_unchanged,
            "saved main-path implication differs from its premises")
    result.update(certificate_supported=supported, main_path_unchanged=main_unchanged,
                  removed_window_within_causal_horizon=window_contained, side_row_count=len(side))
    return result


def read_config(path):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    require(config["decision_s"] == "1517" and config["entry_boundary_index"] == 2
            and config["exit_boundary_index"] == 3 and config["link_index"] == 2
            and config["loads"] == ["LOW", "HIGH"] and config["actions"] == ["KEEP", "TO_SIDE"]
            and config["side_ledger_provenance_clearance_s"] == "2100"
            and config["prefix_file"] == "service-results/components/M_2100_KEEP_boundaries.json"
            and config["information"]["main_future_rows_used"] is False
            and config["information"]["same_future_in_each_action_pair"] is True,
            "fixed prefix, actions, or paired-history information changed")
    budget = config["budget"]
    require(budget["maximum_constructor_seconds_total"] == budget["maximum_independent_seconds_total"] == 20
            and budget["maximum_peak_rss_mib"] == 512 and budget["threads"] == 1
            and budget["maximum_prefix_pieces"] == 256
            and budget["automatic_retry_or_extension"] is False
            and all(budget[key] == 0 for key in
                    ("new_continuous_solutions", "new_ctm_solutions", "new_training_or_posterior_runs")),
            "the fixed zero-traffic prefix budget changed")
    return config


def scientific_record(result):
    return {"title": "Causal receiving delay and a nonbinding main-road service window",
            "units": {"time": "s", "vehicles": "veh", "vehicle_time": "veh s"},
            "information_condition": "An exact receiving-storage margin and zero passage over the entire preceding backward-travel interval are known at 1517 s.",
            "future_class": "Every right-continuous capacity fraction in [0,1] with finitely many subsequent changes, sharing the stated past and paired exogenous histories.",
            "prefix": result["prefix"], "service_windows_s": result["windows"],
            "main_path_unchanged_for_all_common_continuations": result["main_path_unchanged"],
            "conditional_transfer_supported": result["certificate_supported"],
            "side_direction_comparisons": result["side_comparisons"],
            "limitations": ["The exact past-information condition is not established by a current CLOSED message or the noisy inventory ranges.",
                "This conditional reading of completed synthetic evidence is not an independent event evaluation or real-world safety result.",
                "The endpoint is a finite-horizon delay lower bound; unentered attempts are not readmitted."]}


def run(args):
    require(platform.system() == "Linux" and os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "actual independent prefix readout requires an allocated Linux server")
    import resource
    import signal

    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, result, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    def guard(_signum=None, _frame=None):
        require(monotonic() - started <= 20 and peak() <= 512,
                "independent prefix readout exceeded 20 s or 512 MiB")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            config = read_config(args.config)
            origin = json.loads((ROOT / config["origin_config"]).read_text(encoding="utf-8"))
            root = Path(config["origin_run_dir"])
            host = json.loads((root / "host-completion.json").read_text(encoding="utf-8"))
            old = json.loads((root / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
            require(host["source"]["commit"] == old["source_commit"] == config["origin_source_commit"]
                    and host["status"] == "COMPLETED"
                    and host["actual_child_exit_code"] == host["actual_independent_exit_code"] == 0
                    and host["all_requested_checks_passed"] is True
                    and old["all_requested_checks_passed"] is True and old["error"] is None,
                    "original completed independent evidence required")
            # The helper evaluates only B2(s), B3(s-b), B3(s), and pieces before s.
            # No main-road future coefficient enters the mathematical decision.
            raw = json.loads((root / config["prefix_file"]).read_text(encoding="utf-8"))
            require(raw["status"] == "SERIAL_BOUNDARIES_CLOSED" and raw["error"] is None,
                    "original prefix boundary file was not completed")
            scientific = json.loads((root / "independent-analysis/scientific-source-data.json").read_text(encoding="utf-8"))
            saved = json.loads((args.input_dir / "causal-window-readout.json").read_text(encoding="utf-8"))
            constructed = json.loads((args.input_dir / "causal-window-summary.json").read_text(encoding="utf-8"))
            require(saved["source_commit"] == constructed["source_commit"] == args.source_commit
                    and saved["error"] is None and constructed["error"] is None
                    and saved["all_requested_checks_passed"] is True
                    and constructed["all_requested_checks_passed"] is True
                    and saved["environment"]["t1_reference_allocation_id"]
                    == constructed["environment"]["t1_reference_allocation_id"]
                    == os.environ["T1_REFERENCE_ALLOCATION_ID"],
                    "same-source complete construction in this allocation required")
            verify_readout(config, origin, raw["boundaries"], scientific, saved, guard, result)
            require(constructed["certificate_supported"] is result["certificate_supported"],
                    "constructor summary certificate differs")
            guard()
            log.write(f"COMPLETE certificate_supported={result['certificate_supported']}\n")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
            log.write(f"PARTIAL {type(exc).__name__}: {exc}\n")
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
    passed = error is None and result.get("side_row_count") == 2
    summary = {"source_commit": args.source_commit, "all_requested_checks_passed": passed,
               "scientific_status": "CONDITIONAL_READOUT_COMPLETE" if passed else "PARTIAL",
               "error": error, "environment": environment(), "elapsed_seconds": monotonic() - started,
               "peak_rss_mib": peak(), "new_traffic_solutions": 0,
               "original_physical_readout_repeated": False, **result}
    write_new(args.output_dir / "independent-summary.json", summary)
    if passed:
        write_new(args.output_dir / "scientific-source-data.json", scientific_record(result))
    print(json.dumps({"all_requested_checks_passed": passed,
                      "certificate_supported": result.get("certificate_supported"), "error": error}))
    return 0 if passed else 2


def parser():
    value = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-dir", "output-dir"):
        value.add_argument("--" + name, type=Path, required=True)
    value.add_argument("--source-commit", required=True)
    return value


if __name__ == "__main__":
    raise SystemExit(run(parser().parse_args()))
