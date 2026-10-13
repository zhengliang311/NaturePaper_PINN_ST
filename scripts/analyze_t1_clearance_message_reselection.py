#!/usr/bin/env python3
"""Independently read finite clearance-message choices from completed outcome tables.

No constructor selector, traffic solver, curve integration, fitting or likelihood
is used.  Exact original directional levels provide the independent support test.
"""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

from run_t1_two_signal_supply_loss_reference import environment, write_new


GROUPS = ("MAIN", "SIDE_J1", "SIDE_J2")
FIELDS = ("attempted_vehicles", "entered_vehicles", "completed_vehicles",
          "not_entered_vehicles", "unfinished_vehicles", "unentered_cohort_exposure_veh_s",
          "in_network_vehicle_time_veh_s", "total_cohort_vehicle_time_veh_s",
          "truncated_free_flow_exposure_veh_s", "finite_horizon_delay_lower_bound_veh_s",
          "delay_lower_bound_s_per_attempt")
HARM_FIELDS = (FIELDS[9], FIELDS[3], FIELDS[4])
ACTIONS = ("KEEP", "TO_SIDE", "TO_MAIN")
COLUMN_KEYS = ("group_columns", "total_columns", "comparison_columns", "component_columns")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def expected_message(regime, actual_clearance):
    """Generate a status, never a clearance time or future identifier."""
    if regime["new_message"] != "exact_status":
        return None
    observed, available, decision = map(Q, (regime["observed_at_s"],
        regime["available_at_s"], regime["decision_s"]))
    if available > decision or observed > available:
        return None
    return {"observed_at": regime["observed_at_s"], "available_at": regime["available_at_s"],
            "status": "RESTORED" if observed >= Q(actual_clearance) else "CLOSED"}


def compatible(histories, message):
    if message is None:
        return list(histories)
    observed = Q(message["observed_at"])
    return [history for history in histories
            if ("RESTORED" if observed >= Q(history) else "CLOSED") == message["status"]]


def _index(rows, key_size):
    index = {tuple(row[:key_size]): (position, row) for position, row in enumerate(rows)}
    require(len(index) == len(rows), "duplicate original outcome keys")
    return index


def verify_replay(config, original, saved, guard=lambda: None, result=None):
    """Verify new choices and copied associations; usable with artificial fixtures."""
    if result is None:
        result = {"rows": [], "action_history_checks": 0, "row_count": 0}
    require(saved["fixed_comparators"] == original, "original fixed comparators changed or dropped")
    require(saved["origin_columns"] == {key: original[key] for key in COLUMN_KEYS},
            "original ledger columns changed")
    require(original["group_columns"] == ["load", "clearance_s", "action", "group", *FIELDS]
            and original["total_columns"] == ["load", "clearance_s", "action", *FIELDS],
            "original directional or total ledger schema changed")
    groups = _index(original["group_rows"], 4)
    totals = _index(original["total_rows"], 3)
    comparisons = _index(original["comparison_rows"], 3)
    components = _index(original["component_rows"], 1)
    histories, loads = config["finite_clearance_histories_s"], config["loads"]
    base_keys = {(load, history, action) for load in loads for history in histories for action in ACTIONS}
    require(set(totals) == base_keys
            and set(groups) == {(*key, group) for key in base_keys for group in GROUPS}
            and set(comparisons) == {key for key in base_keys if key[2] != "KEEP"},
            "original finite comparison cases are incomplete")
    expected_keys = [(regime["id"], load, history) for regime in config["regimes"]
                     for load in loads for history in histories]
    retained = saved["decision_rows"]
    require([(row["regime"], row["load"], row["actual_clearance_s"]) for row in retained]
            == expected_keys and len(retained) == config["readout"]["decision_rows"],
            "all ordered decision rows must be retained exactly once")
    regimes = {regime["id"]: regime for regime in config["regimes"]}
    count, scientific, identical_inputs = 0, result["rows"], {}
    for row in retained:
        guard()
        regime, load, actual = regimes[row["regime"]], row["load"], row["actual_clearance_s"]
        message = expected_message(regime, actual)
        candidates = compatible(histories, message)
        require(row["decision_s"] == regime["decision_s"] and row["visible_message"] == message,
                "message clock, visibility, right continuity or fields differ")
        require(row["compatible_histories"] == candidates and actual in candidates,
                "message compatibility differs or excludes the actual history")
        support = {}
        for action in config["selector"]["supported_action_order"]:
            each_history = []
            for history in candidates:
                count += 1
                result["action_history_checks"] = count
                require(count <= config["budget"]["maximum_action_history_checks_per_child"],
                        "action-history budget exceeded")
                action_total, keep_total = totals[(load, history, action)][1], totals[(load, history, "KEEP")][1]
                total_better = Q(action_total[3 + 9]) < Q(keep_total[3 + 9])
                harms = [Q(groups[(load, history, action, group)][1][4 + FIELDS.index(field)])
                         <= Q(groups[(load, history, "KEEP", group)][1][4 + FIELDS.index(field)])
                         for group in GROUPS for field in HARM_FIELDS]
                each_history.append(total_better and all(harms))
            support[action] = bool(candidates) and all(each_history)
        selected = next((action for action, supported in support.items() if supported), "KEEP")
        reason = ("INCOMPATIBLE" if not candidates else
                  "NO_SUPPORTED_TRANSFER" if selected == "KEEP" else "SUPPORTED_TRANSFER")
        require(row["action_support"] == support and row["selected_action"] == selected
                and row["reason"] == reason, "independent raw-level support or action differs")
        visible_key = (load, regime["decision_s"], json.dumps(message, sort_keys=True))
        if visible_key in identical_inputs:
            require(identical_inputs[visible_key] == selected, "same visible inputs selected different actions")
        identical_inputs[visible_key] = selected
        key = (load, actual, selected)
        group_entries = [groups[(*key, group)] for group in GROUPS]
        total_entry = totals[key]
        comparison_entry = None if selected == "KEEP" else comparisons[key]
        component_entries = [components[(name,)] for name in
                             (f"M_{actual}_{selected}", f"S1_{load}", f"S2_{load}_{selected}")]
        ids = {"groups": [entry[0] for entry in group_entries], "total": total_entry[0],
               "comparison": None if comparison_entry is None else comparison_entry[0],
               "components": [entry[0] for entry in component_entries]}
        require(row["source_row_ids"] == ids
                and row["group_rows"] == [entry[1] for entry in group_entries]
                and row["total_row"] == total_entry[1]
                and row["comparison_row"] == (None if comparison_entry is None else comparison_entry[1])
                and row["component_rows"] == [entry[1] for entry in component_entries],
                "selected ledger, original difference, inventory or source row association differs")
        # The difference is computed once from raw levels, not differenced from
        # the constructor's copied difference or a second baseline adjustment.
        total_delta = Q(total_entry[1][12]) - Q(totals[(load, actual, "KEEP")][1][12])
        normalized_delta = Q(total_entry[1][13]) - Q(totals[(load, actual, "KEEP")][1][13])
        differences = [Q(groups[(*key, group)][1][4 + FIELDS.index(field)])
                       - Q(groups[(load, actual, "KEEP", group)][1][4 + FIELDS.index(field)])
                       for group in GROUPS for field in HARM_FIELDS]
        if comparison_entry is not None:
            require(comparison_entry[1][3:-1] == [str(total_delta), str(normalized_delta),
                                                *map(str, differences)],
                    "original paired differences do not match original directional levels")
        scientific.append([row["regime"], load, actual, row["decision_s"], message, candidates,
                           support, selected, reason, str(total_delta), str(normalized_delta),
                           *map(str, differences), ids])
        result["row_count"] = len(scientific)
    require(saved["action_history_checks"] == count, "recorded action-history count differs")
    return result


def read_config(path):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    require(config["loads"] == ["LOW", "HIGH"]
            and config["finite_clearance_histories_s"] == ["1500", "2100"]
            and config["readout"]["decision_rows"] == 16
            and config["selector"]["supported_action_order"] == ["TO_SIDE", "TO_MAIN"],
            "fixed finite comparison changed")
    require(config["regimes"] == [
        {"id": "ORIGINAL_COMMIT", "decision_s": "1470", "new_message": "none"},
        {"id": "CURRENT_STATUS", "decision_s": "1517", "observed_at_s": "1517", "available_at_s": "1517", "new_message": "exact_status"},
        {"id": "ONE_CYCLE_OLD", "decision_s": "1517", "observed_at_s": "1457", "available_at_s": "1517", "new_message": "exact_status"},
        {"id": "UNAVAILABLE", "decision_s": "1517", "new_message": "missing"}],
        "fixed information regimes changed")
    budget = config["budget"]
    require(budget["maximum_constructor_seconds_total"] == budget["maximum_independent_seconds_total"] == 20
            and budget["maximum_peak_rss_mib"] == 512
            and budget["maximum_action_history_checks_per_child"] == 64
            and budget["threads"] == 1 and budget["cpu_affinity"] == [23]
            and budget["maximum_local_small_records_bytes"] == 65536
            and budget["automatic_retry_or_extension"] is False
            and all(budget[key] == 0 for key in
                    ("new_continuous_solutions", "new_ctm_solutions", "new_training_or_posterior_runs")),
            "fixed zero-traffic readout budget changed")
    return config


def run(args):
    require(platform.system() == "Linux" and bool(os.environ.get("T1_REFERENCE_ALLOCATION_ID")),
            "actual message replay requires the allocated Linux server")
    import resource
    import signal

    args.output_dir.mkdir(parents=True, exist_ok=False)
    started = monotonic()
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    result, error = {"rows": [], "action_history_checks": 0, "row_count": 0}, None

    def guard(_signum=None, _frame=None):
        require(monotonic() - started <= 20 and peak() <= 512,
                "independent message replay exceeded 20 s or 512 MiB")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            config = read_config(args.config)
            origin = Path(config["origin_run_dir"])
            completed = json.loads((origin / "host-completion.json").read_text(encoding="utf-8"))
            independent = json.loads((origin / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
            require(completed["source"]["commit"] == independent["source_commit"] == config["origin_source_commit"]
                    and completed["status"] == "COMPLETED"
                    and completed["actual_child_exit_code"] == completed["actual_independent_exit_code"] == 0
                    and completed["all_requested_checks_passed"] is True
                    and independent["all_requested_checks_passed"] is True and independent["error"] is None,
                    "original completed independent outcome record required")
            original = json.loads((origin / "independent-analysis/scientific-source-data.json").read_text(encoding="utf-8"))
            saved = json.loads((args.input_dir / "message-readout.json").read_text(encoding="utf-8"))
            constructed = json.loads((args.input_dir / "message-summary.json").read_text(encoding="utf-8"))
            require(saved["source_commit"] == constructed["source_commit"] == args.source_commit
                    and constructed["error"] is None and constructed["all_requested_checks_passed"] is True
                    and constructed["environment"]["t1_reference_allocation_id"] == os.environ["T1_REFERENCE_ALLOCATION_ID"],
                    "same-source completed construction and allocation required")
            verify_replay(config, original, saved, guard, result)
            guard()
            log.write(f"COMPLETE rows={result['row_count']} action_history_checks={result['action_history_checks']}\n")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
            log.write(f"PARTIAL {type(exc).__name__}: {exc}\n")
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
    passed = error is None and result["row_count"] == 16
    summary = {"source_commit": args.source_commit, "all_requested_checks_passed": passed,
        "error": error, "environment": environment(), "elapsed_seconds": monotonic() - started,
        "peak_rss_mib": peak(), "row_count": result["row_count"],
        "action_history_checks": result["action_history_checks"],
        "verified_decisions": [row[:3] for row in result["rows"]],
        "new_traffic_solutions": 0, "original_physical_readout_repeated": False,
        "scientific_status": "FINITE_MESSAGE_REPLAY_COMPLETE" if passed else "PARTIAL"}
    write_new(args.output_dir / "independent-summary.json", summary)
    if passed:
        write_new(args.output_dir / "scientific-source-data.json", {
            "title": "Supply-status message timing and finite service-redistribution choices",
            "comparison_class": "Two specified clearance histories and three specified actions; exact synthetic messages",
            "units": {"time": "s", "vehicle_time": "veh s", "counts": "veh"},
            "columns": ["information_regime", "load", "actual_clearance_s", "decision_s",
                "visible_message", "compatible_clearance_histories_s", "action_support", "selected_action", "reason",
                "total_delay_change_veh_s", "delay_change_s_per_attempt",
                *[group + "_" + field + "_change" for group in GROUPS for field in HARM_FIELDS], "source_row_ids"],
            "rows": result["rows"],
            "limitations": config["scientific_limits"]})
    print(json.dumps({"all_requested_checks_passed": passed, "row_count": summary["row_count"], "error": error}))
    return 0 if passed else 2


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-dir", "output-dir"):
        result.add_argument("--" + name, type=Path, required=True)
    result.add_argument("--source-commit", required=True)
    return result


if __name__ == "__main__":
    raise SystemExit(run(parser().parse_args()))
