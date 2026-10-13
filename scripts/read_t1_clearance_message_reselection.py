#!/usr/bin/env python3
"""Replay a single visible clearance message against fixed model-conditional outcomes."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

from run_t1_two_signal_supply_loss_reference import environment, write_new

ACK = "ACK_SERVER_ONLY_T1_CLEARANCE_MESSAGE_RESELECTION"
GROUPS = ("MAIN", "SIDE_J1", "SIDE_J2")
ACTIONS = ("TO_SIDE", "TO_MAIN")
HARM = ("finite_horizon_delay_lower_bound_veh_s", "not_entered_vehicles", "unfinished_vehicles")


def visible_message(message, decision_s):
    """Only the delivered record is passed on; missing/late is not CLOSED."""
    if message is None:
        return None
    if set(message) != {"observed_at", "available_at", "status"}:
        raise ValueError("message contains fields outside the visible status interface")
    if Q(message["available_at"]) > Q(decision_s):
        return None
    if Q(message["observed_at"]) > Q(message["available_at"]):
        raise ValueError("a status cannot be observed after its delivery")
    if message["status"] not in ("CLOSED", "RESTORED"):
        raise ValueError("unknown supply status")
    return dict(message)


def select_action(known_load, candidate_histories, message, outcome_table):
    """No actual future, evaluation row, or trajectory is an input to selection."""
    compatible = [str(t) for t in candidate_histories if message is None or
        ("RESTORED" if Q(message["observed_at"]) >= Q(t) else "CLOSED") == message["status"]]
    comparisons = {tuple(r[:3]): dict(zip(outcome_table["comparison_columns"], r))
                   for r in outcome_table["comparison_rows"]}
    support, checks = {}, 0
    for action in ACTIONS:
        supported = bool(compatible)
        for history in compatible:
            row = comparisons[known_load, history, action]
            checks += 1
            safe = (Q(row["total_delay_change_veh_s"]) < 0 and all(
                Q(row[group + "_" + field + "_change"]) <= 0 for group in GROUPS for field in HARM))
            supported = supported and safe
        support[action] = supported
    chosen = next((a for a in ACTIONS if support[a]), "KEEP")
    reason = ("INCOMPATIBLE" if not compatible else
              "NO_SUPPORTED_TRANSFER" if chosen == "KEEP" else "SUPPORTED_TRANSFER")
    return compatible, support, chosen, reason, checks


def original_rows(table, load, actual_history, action):
    """Associate outcomes only after an action has been selected."""
    def find(key, predicate):
        matches = [(i, r) for i, r in enumerate(table[key]) if predicate(r)]
        if len(matches) != 1:
            raise ValueError("original table lacks a unique requested outcome row")
        return matches[0]
    groups = [find("group_rows", lambda r, g=g: r[:4] == [load, actual_history, action, g])
              for g in GROUPS]
    total = find("total_rows", lambda r: r[:3] == [load, actual_history, action])
    comparison = (None if action == "KEEP" else
                  find("comparison_rows", lambda r: r[:3] == [load, actual_history, action]))
    names = [f"M_{actual_history}_{action}", f"S1_{load}", f"S2_{load}_{action}"]
    components = [find("component_rows", lambda r, n=n: r[0] == n) for n in names]
    return {"source_row_ids": {"groups": [i for i, _ in groups], "total": total[0],
                "comparison": None if comparison is None else comparison[0],
                "components": [i for i, _ in components]},
            "group_rows": [r for _, r in groups], "total_row": total[1],
            "comparison_row": None if comparison is None else comparison[1],
            "component_rows": [r for _, r in components]}


def replay(config, original, guard=lambda: None, result=None):
    if result is None:
        result = {}
    result.update(origin_columns={k: v for k, v in original.items() if k.endswith("_columns")},
                  fixed_comparators=original, decision_rows=[], action_history_checks=0)
    rows = result["decision_rows"]
    for regime in config["regimes"]:
        for load in config["loads"]:
            for actual in config["finite_clearance_histories_s"]:
                # Synthetic message generation/evaluation can see the actual history.
                delivered = None
                if regime["new_message"] == "exact_status":
                    delivered = {"observed_at": regime["observed_at_s"],
                        "available_at": regime["available_at_s"],
                        "status": "RESTORED" if Q(regime["observed_at_s"]) >= Q(actual) else "CLOSED"}
                message = visible_message(delivered, regime["decision_s"])
                histories, supported, chosen, reason, count = select_action(
                    load, config["finite_clearance_histories_s"], message, original)
                result["action_history_checks"] += count
                if result["action_history_checks"] > config["budget"]["maximum_action_history_checks_per_child"]:
                    raise RuntimeError("fixed action-history budget exhausted")
                # The actual history first enters the outcome association here.
                rows.append({"regime": regime["id"], "load": load, "actual_clearance_s": actual,
                    "decision_s": regime["decision_s"], "visible_message": message,
                    "compatible_histories": histories, "action_support": supported,
                    "selected_action": chosen, "reason": reason,
                    **original_rows(original, load, actual, chosen)})
                guard()
    return result


def load_origin(config):
    root = Path(config["origin_run_dir"])
    host, independent, table = [json.loads((root / name).read_text(encoding="utf-8"))
                               for name in config["origin_required_files"]]
    commit = config["origin_source_commit"]
    if (host["status"] != "COMPLETED" or host["source"]["commit"] != commit or
            host["actual_child_exit_code"] != 0 or host["actual_independent_exit_code"] != 0 or
            independent["source_commit"] != commit or independent["error"] is not None or
            independent["all_requested_checks_passed"] is not True):
        raise ValueError("specified original completed evidence is not available")
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("source-commit", "server-execution-ack"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    if (platform.system() != "Linux" or args.server_execution_ack != ACK or
            not os.environ.get("T1_REFERENCE_ALLOCATION_ID")):
        raise RuntimeError("actual message replay requires the declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    budget = config["budget"]
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, result, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - start > budget["maximum_constructor_seconds_total"] or peak() > budget["maximum_peak_rss_mib"]:
            raise RuntimeError("fixed message replay time or memory budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            replay(config, load_origin(config), guard, result)
            guard()
            log.write("ALL_MESSAGE_DECISIONS_ASSOCIATED\n")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(result.get("decision_rows", [])) == config["readout"]["decision_rows"]
        summary = {"source_commit": args.source_commit, "environment": environment(),
            "all_requested_checks_passed": complete, "error": error,
            "row_count": len(result.get("decision_rows", [])),
            "action_history_checks": result.get("action_history_checks", 0),
            "elapsed_seconds": monotonic() - start, "peak_rss_mib": peak(),
            "new_continuous_solutions": 0, "new_ctm_solutions": 0,
            "new_training_or_posterior_runs": 0,
            "scientific_status": "PENDING_INDEPENDENT_MESSAGE_READOUT" if complete else "PARTIAL"}
        write_new(args.output_dir / "message-readout.json", {**result, "source_commit": args.source_commit})
        write_new(args.output_dir / "message-summary.json", summary)
        log.write(summary["scientific_status"] + "\n")
    print(json.dumps({"complete": complete, "error": error}))
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
