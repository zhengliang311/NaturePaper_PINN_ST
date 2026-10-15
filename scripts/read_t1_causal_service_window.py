#!/usr/bin/env python3
"""Read a past-only causal service-window certificate; never evolve traffic."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

ACK = "ACK_SERVER_ONLY_T1_CAUSAL_SERVICE_WINDOW"
ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("attempted_vehicles", "entered_vehicles", "completed_vehicles", "not_entered_vehicles",
          "unfinished_vehicles", "unentered_cohort_exposure_veh_s", "in_network_vehicle_time_veh_s",
          "total_cohort_vehicle_time_veh_s", "truncated_free_flow_exposure_veh_s",
          "finite_horizon_delay_lower_bound_veh_s", "delay_lower_bound_s_per_attempt")
HARM = (FIELDS[9], FIELDS[3], FIELDS[4])


def value_from_past(rows, time):
    """Use the segment ending at a cut, never a future segment starting there."""
    time = Q(time)
    for row in rows:
        start = Q(row["start_s"])
        if start >= time:
            break
        end = Q(row["end_s"])
        if start < time <= end:
            return Q(row["initial_count_veh"]) + (time-start)*Q(row["rate_veh_per_s"])
    raise ValueError("past cumulative segment does not reach the requested time")


def clipped_past_pieces(rows, left, right, maximum_pieces):
    """Copy only positive-length past intersections and their exact coefficients."""
    left, right = Q(left), Q(right)
    result, previous_end, previous_value = [], left, None
    for row in rows:
        start = Q(row["start_s"])
        if start >= right:
            break
        end = Q(row["end_s"])
        if end <= left:
            continue
        a, b = max(start, left), min(end, right)
        if a != previous_end or b <= a:
            raise ValueError("past exit pieces do not tile the retarded window")
        rate = Q(row["rate_veh_per_s"])
        count = Q(row["initial_count_veh"]) + (a-start)*rate
        if rate < 0 or count < 0 or (previous_value is not None and count != previous_value):
            raise ValueError("past exit coefficients are negative or discontinuous")
        result.append({"start_s": str(a), "end_s": str(b),
                       "initial_count_veh": str(count), "rate_veh_per_s": str(rate)})
        if len(result) > maximum_pieces:
            raise RuntimeError("fixed prefix-piece budget exhausted")
        previous_end, previous_value = b, count+(b-a)*rate
    if previous_end != right or not result:
        raise ValueError("past exit pieces do not cover the complete retarded window")
    return result


def prefix_certificate(record, decision_s, length_m, backward_speed_mps, jam_vehpm,
                       maximum_pieces=256):
    decision, delay = Q(decision_s), Q(length_m)/Q(backward_speed_mps)
    storage = Q(length_m)*Q(jam_vehpm)
    if decision-delay <= 0 or delay <= 0 or storage <= 0:
        raise ValueError("positive physical retarded window required")
    boundaries = record["boundaries"]
    entering = value_from_past(boundaries[2], decision)
    exit_before = value_from_past(boundaries[3], decision-delay)
    exit_now = value_from_past(boundaries[3], decision)
    pieces = clipped_past_pieces(boundaries[3], decision-delay, decision, maximum_pieces)
    last = pieces[-1]
    last_value = Q(last["initial_count_veh"]) + (Q(last["end_s"])-Q(last["start_s"]))*Q(last["rate_veh_per_s"])
    if Q(pieces[0]["initial_count_veh"]) != exit_before or last_value != exit_now:
        raise ValueError("past clipped coefficients disagree with their cumulative endpoints")
    gamma = exit_before + storage - entering
    if entering < 0 or exit_before < 0 or gamma < 0:
        raise ValueError("past boundary values violate the receiving storage margin")
    return {"decision_s": str(decision), "backward_delay_s": str(delay), "storage_veh": str(storage),
            "entering_at_decision_veh": str(entering), "exit_at_retarded_s_veh": str(exit_before),
            "exit_at_decision_veh": str(exit_now), "gamma_veh": str(gamma),
            "exit_segment_count": len(pieces), "past_exit_pieces": pieces,
            "zero_past_exit": all(Q(p["rate_veh_per_s"]) == 0 for p in pieces),
            "zero_storage_margin": gamma == 0}


def effective_windows(origin, decision_s, backward_delay_s):
    """Compile the two fixed actions from their displayed phases and startup loss."""
    signal, action = origin["signals"], origin["intervention"]
    beginning = Q(action["start_s"])
    startup = Q(signal["startup_no_entry_s"])
    transition = Q(signal["yellow_s"]) + Q(signal["all_red_s"])
    by_name = {row["id"]: row for row in action["actions"]}
    def movement_windows(name):
        row = by_name[name]
        main, side = Q(row["main_green_s"]), Q(row["side_green_s"])
        if main+side+2*transition != Q(signal["cycle_s"]):
            raise ValueError("service transfer changes cycle duration")
        return (beginning+startup, beginning+main), (beginning+main+transition+startup,
                                                    beginning+main+transition+side)
    bm, bs = movement_windows("KEEP")
    tm, ts = movement_windows("TO_SIDE")
    if not (bm[0] == tm[0] < tm[1] < bm[1] and ts[0] < bs[0] < ts[1] == bs[1]):
        raise ValueError("the specified action is not the fixed nested service transfer")
    horizon = (Q(decision_s), Q(decision_s)+Q(backward_delay_s))
    pairs = {"baseline_main": bm, "baseline_side": bs, "transfer_main": tm,
             "transfer_side": ts, "removed_main": (tm[1], bm[1]),
             "added_side": (ts[0], bs[0]), "causal_horizon": horizon}
    return {key: list(map(str, values)) for key, values in pairs.items()}


def side_ledger_differences(table, loads=("LOW", "HIGH"), clearance="2100"):
    """Reuse four independently evaluated side-movement rows, never MAIN outcomes."""
    columns = table["group_columns"]
    result = []
    for load in loads:
        values = {}
        for action in ("KEEP", "TO_SIDE"):
            matches = [row for row in table["group_rows"]
                       if row[:4] == [load, str(clearance), action, "SIDE_J2"]]
            if len(matches) != 1:
                raise ValueError("original side-movement ledger row is not unique")
            saved = dict(zip(columns, matches[0]))
            values[action] = {field: Q(saved[field]) for field in FIELDS}
        delta = {field: values["TO_SIDE"][field]-values["KEEP"][field] for field in FIELDS}
        result.append({"load": load, "baseline": {k: str(v) for k, v in values["KEEP"].items()},
                       "transfer": {k: str(v) for k, v in values["TO_SIDE"].items()},
                       "difference": {k: str(v) for k, v in delta.items()},
                       "strict_delay_improvement": delta[FIELDS[9]] < 0,
                       "no_harm": all(delta[field] <= 0 for field in HARM)})
    return result


def combine_certificate(prefix, windows, comparisons):
    removed = list(map(Q, windows["removed_main"]))
    causal = list(map(Q, windows["causal_horizon"]))
    contained = causal[0] <= removed[0] < removed[1] <= causal[1]
    past_supported = prefix["zero_storage_margin"] and prefix["zero_past_exit"] and contained
    return {"removed_window_within_causal_horizon": contained,
            "main_flow_unchanged_for_all_continuations": past_supported,
            "certificate_supported": past_supported and bool(comparisons) and all(
                row["strict_delay_improvement"] and row["no_harm"] for row in comparisons)}


def environment():
    import numpy as np
    return {"hostname": platform.node(), "machine": platform.machine(),
            "kernel_release": platform.release(), "python_executable": sys.executable,
            "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
            "t1_reference_allocation_id": os.environ["T1_REFERENCE_ALLOCATION_ID"],
            "thread_environment": {key: os.environ.get(key) for key in ("OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "PYTHONNOUSERSITE", "PYTHONHASHSEED")}}


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def validate_config(config):
    budget = config["budget"]
    if (Q(config["decision_s"]) != 1517 or config["entry_boundary_index"] != 2
            or config["exit_boundary_index"] != 3 or config["link_index"] != 2
            or config["loads"] != ["LOW", "HIGH"] or config["actions"] != ["KEEP", "TO_SIDE"]
            or config["side_ledger_provenance_clearance_s"] != "2100"
            or config["prefix_file"] != "service-results/components/M_2100_KEEP_boundaries.json"
            or config["origin_source_commit"] != "2e0ef425b9d8698821d3faf7244d650336564c98"
            or [budget[k] for k in ("new_continuous_solutions", "new_ctm_solutions", "new_training_or_posterior_runs")] != [0, 0, 0]
            or budget["maximum_constructor_seconds_total"] != 20
            or budget["maximum_independent_seconds_total"] != 20
            or budget["maximum_prefix_pieces"] != 256 or budget["maximum_peak_rss_mib"] != 512
            or budget["threads"] != 1 or budget["cpu_affinity"] != [23]
            or budget["automatic_retry_or_extension"] is not False):
        raise ValueError("fixed past-only service-window inputs or budget differ")


def load_origin(config):
    root = Path(config["origin_run_dir"])
    host_path, independent_path, table_path = config["origin_required_files"]
    host = json.loads((root/host_path).read_text(encoding="utf-8"))
    independent = json.loads((root/independent_path).read_text(encoding="utf-8"))
    commit = config["origin_source_commit"]
    if (host["status"] != "COMPLETED" or host["source"]["commit"] != commit
            or host["actual_child_exit_code"] != 0 or host["actual_independent_exit_code"] != 0
            or host["all_requested_checks_passed"] is not True
            or host["runtime_and_source_unchanged"] is not True
            or not all(host["child_inputs_unchanged"]) or not all(host["child_runtime_and_allocation_match"])
            or independent["source_commit"] != commit or independent["error"] is not None
            or independent["all_requested_checks_passed"] is not True):
        raise ValueError("specified original independent completion is not established")
    origin = json.loads((ROOT/config["origin_config"]).read_text(encoding="utf-8"))
    prefix = json.loads((root/config["prefix_file"]).read_text(encoding="utf-8"))
    table = json.loads((root/table_path).read_text(encoding="utf-8"))
    return origin, prefix, table


def readout_from_records(config, origin, prefix_record, table, guard=lambda: None, result=None):
    if result is None:
        result = {}
    fd = origin["fundamental_diagram"]
    result["prefix"] = prefix_certificate(prefix_record, config["decision_s"],
        origin["main_lengths_m"][config["link_index"]], fd["w_mps"], fd["jam_vehpm"],
        config["budget"]["maximum_prefix_pieces"])
    guard()
    result["windows"] = effective_windows(origin, config["decision_s"], result["prefix"]["backward_delay_s"])
    result["side_comparisons"] = side_ledger_differences(table, config["loads"],
        config["side_ledger_provenance_clearance_s"])
    result.update(combine_certificate(result["prefix"], result["windows"], result["side_comparisons"]))
    result["interpretation"] = {"new_readout": "Past-only delayed receiving and service-window arithmetic",
        "reused_side_evidence": "Existing independently evaluated side-movement eleven-field ledgers",
        "exact_past_required": True, "future_main_outcomes_used": False,
        "new_independent_policy_evaluation": False, "real_world_safety": False}
    guard()
    return result


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or not os.environ.get("T1_REFERENCE_ALLOCATION_ID")):
        raise RuntimeError("actual service-window evidence reading requires the declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    validate_config(config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, result, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    def guard(_signum=None, _frame=None):
        if monotonic()-start > 20 or peak() > 512:
            raise RuntimeError("fixed service-window 20 s/512 MiB budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir/"run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            origin, record, table = load_origin(config)
            guard()
            readout_from_records(config, origin, record, table, guard, result)
            log.write("PAST_ONLY_PREFIX_AND_REUSED_SIDE_LEDGER_READ\n")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and "certificate_supported" in result
        summary = {"source_commit": args.source_commit, "environment": environment(),
            "all_requested_checks_passed": complete, "error": error,
            "elapsed_seconds": monotonic()-start, "peak_rss_mib": peak(),
            "prefix_piece_count": result.get("prefix", {}).get("exit_segment_count", 0),
            "side_load_count": len(result.get("side_comparisons", [])),
            "certificate_supported": result.get("certificate_supported") if complete else None,
            "new_continuous_solutions": 0, "new_ctm_solutions": 0,
            "new_training_or_posterior_runs": 0,
            "scientific_status": ("SUPPORTED" if result.get("certificate_supported") else "UNSUPPORTED")
                if complete else "PARTIAL"}
        write_new(args.output_dir/"causal-window-readout.json", {**result, **summary,
            "origin_source_commit": config["origin_source_commit"], "prefix_file": config["prefix_file"]})
        write_new(args.output_dir/"causal-window-summary.json", summary)
        log.write(summary["scientific_status"]+"\n")
    print(json.dumps({"complete": complete, "certificate_supported": summary["certificate_supported"], "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir"):
        parser.add_argument("--"+name, type=Path, required=True)
    for name in ("source-commit", "server-execution-ack"):
        parser.add_argument("--"+name, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
