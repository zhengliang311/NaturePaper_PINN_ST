#!/usr/bin/env python3
"""Merge one fixed whole-event closure evaluation from small server records.

No traffic solver, selector or parameter search is invoked. Large paired ledgers
remain on the merge server; only the aggregate and terminal identity table are
eligible for the fixed small-record return.
"""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction as Q
import json
import math
from pathlib import Path
import platform
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "configs/physics/t1_historical_closure_independent_evaluation_design.json"
SCOPE = "CONDITIONAL_PAST_INFORMATION_TO_SERVICE_ACTION_INDEPENDENT_EVALUATION"
ROLE = "NEW_INDEPENDENT_CONDITIONAL_ACTION_EVALUATION"
OLD_SOURCE = "2e0ef425b9d8698821d3faf7244d650336564c98"
COUNT, SMALL_LIMIT = 400, 262144
LOADS, GROUPS = ("LOW", "HIGH"), ("MAIN", "SIDE_J1", "SIDE_J2")
FIELDS = ("attempted_vehicles", "entered_vehicles", "completed_vehicles", "not_entered_vehicles",
          "unfinished_vehicles", "unentered_cohort_exposure_veh_s", "in_network_vehicle_time_veh_s",
          "total_cohort_vehicle_time_veh_s", "truncated_free_flow_exposure_veh_s",
          "finite_horizon_delay_lower_bound_veh_s", "delay_lower_bound_s_per_attempt")
HARM = (FIELDS[9], FIELDS[3], FIELDS[4])
NUMERIC = ("system", "machine", "python_version", "numpy_version", "float64_itemsize", "thread_environment")
THREADS = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
           "PYTHONNOUSERSITE": "1", "PYTHONHASHSEED": "0"}
FILES = {"preflight": "preflight.json", "host": "host-completion.json",
         "p0": "0-process.json", "p1": "1-process.json",
         "construction": "constructor-results/constructor-summary.json",
         "independent": "independent-analysis/independent-summary.json"}


class MergeConflict(ValueError):
    """An identity/attempt conflict must stop collection, not become missingness."""


def need(ok, message):
    if not ok:
        raise ValueError(message)


def consistent(ok, message):
    if not ok:
        raise MergeConflict(message)


def read_small(path):
    path = Path(path)
    need(path.stat().st_size <= SMALL_LIMIT, "record exceeds the small-record limit")
    return json.loads(path.read_text(encoding="utf-8"))


def event_identity(index):
    return {"event_id": f"CLOSURE_Q3_{index:04d}", "event_index": index, "role": ROLE}


def exact(value):
    need(isinstance(value, (str, int)) and not isinstance(value, bool), "ledger must contain exact fractions")
    return Q(value)


def ledger(values):
    need(set(values) == set(FIELDS), "all eleven ledger fields are required")
    row = {key: exact(values[key]) for key in FIELDS}
    a, f, e = (row[key] for key in FIELDS[:3])
    need(a > 0 and 0 <= e <= f <= a and all(v >= 0 for v in row.values()), "invalid demand ledger order")
    need(row[FIELDS[3]] == a - f and row[FIELDS[4]] == a - e, "demand endpoint identity differs")
    need(row[FIELDS[5]] + row[FIELDS[6]] == row[FIELDS[7]]
         == row[FIELDS[8]] + row[FIELDS[9]], "complete demand time identity differs")
    need(row[FIELDS[10]] == row[FIELDS[9]] / a, "per-attempt rate differs from the complete cohort")
    return row


def sum_ledgers(rows):
    rows = list(rows)
    need(bool(rows), "cannot sum no ledgers")
    result = {key: sum((row[key] for row in rows), Q(0)) for key in FIELDS[:-1]}
    result[FIELDS[-1]] = result[FIELDS[9]] / result[FIELDS[0]]
    return result


def strings(row):
    return {key: str(value) for key, value in row.items()}


def compare(groups, baseline):
    total, base_total = sum_ledgers(groups.values()), sum_ledgers(baseline.values())
    need(all(groups[g][FIELDS[0]] == baseline[g][FIELDS[0]]
             and groups[g][FIELDS[8]] == baseline[g][FIELDS[8]] for g in GROUPS),
         "paired arms differ in attempted demand or free-travel cohort")
    deltas = {g: {key: groups[g][key] - baseline[g][key] for key in HARM} for g in GROUPS}
    nonharm = all(value <= 0 for row in deltas.values() for value in row.values())
    delta = total[FIELDS[9]] - base_total[FIELDS[9]]
    return {"groups": groups, "network": total, "directional_changes": deltas,
            "delay_change_veh_s": delta, "delay_change_s_per_attempt": delta / total[FIELDS[0]],
            "directional_nonharm": nonharm, "strict_benefit": delta < 0 and nonharm}


def clopper_pearson(successes, total):
    """Equal-tail exact binomial interval; numerical inversion, no new dependency."""
    need(type(total) is int and type(successes) is int and 0 <= successes <= total, "invalid binomial counts")
    if total == 0:
        return None
    def cdf(k, p):
        if p == 0:
            return 1.0
        if p == 1:
            return float(k == total)
        logs = [math.lgamma(total + 1) - math.lgamma(i + 1) - math.lgamma(total - i + 1)
                + i * math.log(p) + (total - i) * math.log1p(-p) for i in range(k + 1)]
        top = max(logs)
        return min(1.0, math.exp(top) * sum(math.exp(v - top) for v in logs))
    def inverse(k, target):
        low, high = 0.0, 1.0
        for _ in range(64):
            mid = (low + high) / 2
            if cdf(k, mid) > target:
                low = mid
            else:
                high = mid
        return (low + high) / 2
    return [0.0 if successes == 0 else inverse(successes - 1, .975),
            1.0 if successes == total else inverse(successes, .025)]


def validate_manifest(manifest, config, commit, expected_count=COUNT):
    need(config["scope"] == SCOPE and manifest["source_commit"] == commit and manifest["role"] == ROLE,
         "manifest source, role or scope differs")
    need(config["sampling"]["event_count"] == COUNT and config["budget"]["maximum_new_continuous_solutions"] == 802,
         "fixed population or forward budget differs")
    need(config["budget"]["maximum_merge_seconds_total"] == 120
         and config["budget"]["maximum_peak_rss_mib_per_worker"] == 512,
         "fixed merge budget differs")
    entries = manifest["events"]
    need(len(entries) == expected_count, "manifest must retain every assigned mother event")
    equivalence = manifest["environment_equivalence"]
    need(equivalence["status"] == "EXPLICITLY_ADMITTED_FOR_THIS_BATCH", "numeric environment equivalence not established")
    common = equivalence["numeric_runtime"]
    need(set(common) == set(NUMERIC) and common["system"] == "Linux", "incomplete numeric environment declaration")
    indexes, directories, receipts, allocations, run_ids = set(), set(), set(), set(), set()
    collected_directories, collected_receipts = set(), set()
    for entry in [*entries, manifest["sides"]]:
        mode = entry["mode"]
        need(mode in ("event", "sides"), "unrecognized run mode")
        if mode == "event":
            index = entry["event_index"]
            need(type(index) is int and 0 <= index < expected_count, "event index outside assigned population")
            consistent(index not in indexes, "duplicate event ID/index")
            indexes.add(index)
            consistent(all(entry.get(k) == v for k, v in event_identity(index).items()), "event identity differs")
        else:
            consistent(entry is manifest["sides"], "side run substituted for a mother event")
            need(entry["role"] == ROLE, "side component role differs")
        consistent(entry["run_dir"] == entry["origin_run_dir"]
                   and entry["parent_exit_path"] == entry["origin_parent_exit_path"],
                   "origin execution path differs from its command provenance")
        for key, seen in (("run_dir", directories), ("parent_exit_path", receipts),
                          ("collected_run_dir", collected_directories), ("collected_parent_exit_path", collected_receipts),
                          ("allocation_id", allocations), ("run_id", run_ids)):
            value = str(Path(entry[key])) if key.endswith(("dir", "path")) else entry[key]
            consistent(bool(value) and value not in seen, "duplicate " + key + " across assigned attempts")
            seen.add(value)
        observed = entry["expected_runtime"]
        need({k: observed[k] for k in NUMERIC} == common, "different numerical runtime cannot be pooled")
        need(len(observed["cpu_affinity"]) == 1 and observed["thread_environment"] == THREADS,
             "fixed single CPU/thread and Python environment required")
        need(entry.get("node") not in ("cpu1", "cpu2"), "excluded node assigned")
    need(indexes == set(range(expected_count)), "missing fixed event identities")
    need(manifest["old_sides"]["source_commit"] == OLD_SOURCE
         and manifest["old_sides"]["run_dir"] == config["reuse_and_independence"]["old_side_only_run_dir"],
         "old deterministic side source differs")
    return sorted(entries, key=lambda row: row["event_index"])


def check_conflicts(entry, docs, commit):
    ident = {"mode": entry["mode"], "role": ROLE}
    if entry["mode"] == "event":
        ident.update(event_identity(entry["event_index"]))
    for name, doc in docs.items():
        for key, value in {**ident, "source_commit": commit}.items():
            if key in doc:
                consistent(doc[key] == value, f"{name}: {key} belongs to another event/source")
        if "source" in doc:
            consistent(doc["source"]["commit"] == commit, f"{name}: different parent source")
        for key in ("run_id", "allocation_id"):
            if key in doc:
                consistent(doc[key] == entry[key], f"{name}: different {key}")
        env = doc.get("environment", {})
        for key in ("measurement_allocation_id", "analysis_allocation_id"):
            if key in env:
                consistent(env[key] == entry["allocation_id"], f"{name}: different child allocation")
        if entry["mode"] == "event":
            for key in ("record_stream_id", "observation_stream_id"):
                if key in doc:
                    consistent(doc[key] == f"OBS_627201_{entry['event_index']:04d}", name + ": record stream differs")
    pre = docs.get("preflight", {})
    for name in ("host", "parent"):
        if "parent_pid" in docs.get(name, {}) and "parent_pid" in pre:
            consistent(docs[name]["parent_pid"] == pre["parent_pid"], "different actual parent")
    for name in ("construction", "independent", "scientific"):
        env = docs.get(name, {}).get("environment", {})
        if "ppid" in env and "parent_pid" in pre:
            consistent(env["ppid"] == pre["parent_pid"], name + " belongs to another parent")
    for name in ("p0", "p1"):
        if name not in docs:
            continue
        args = docs[name].get("arguments", [])
        destination = Path(entry["origin_run_dir"]) / ("constructor-results" if name == "p0" else "independent-analysis")
        for flag, value in (("--source-commit", commit), ("--mode", entry["mode"]),
                            ("--allocation-id", entry["allocation_id"]), ("--output-dir", str(destination))):
            if flag in args:
                consistent(args.count(flag) == 1 and args[args.index(flag) + 1] == value,
                           name + " command belongs to another attempt")
        if entry["mode"] == "event" and "--event-index" in args:
            consistent(args.count("--event-index") == 1
                       and args[args.index("--event-index") + 1] == str(entry["event_index"]), "process event differs")


def child_matches(doc, expected, allocation, parent, allocation_key="analysis_allocation_id"):
    env = doc["environment"]
    mapping = {"hostname": "hostname", "machine": "machine", "kernel_release": "kernel",
               "python_executable": "python_executable", "numpy": "numpy_version",
               "numpy_module_file": "numpy_file", "cpu_affinity": "cpu_affinity",
               "thread_environment": "thread_environment"}
    need(all(env[k] == expected[v] for k, v in mapping.items())
         and env["python"].split()[0] == expected["python_version"]
         and env[allocation_key] == allocation and env["ppid"] == parent,
         "child runtime or actual parent/allocation differs")


def verify_run(entry, docs, commit):
    check_conflicts(entry, docs, commit)
    pre, host, parent = (docs[k] for k in ("preflight", "host", "parent"))
    ident = {"mode": entry["mode"], "role": ROLE}
    if entry["mode"] == "event":
        ident.update(event_identity(entry["event_index"]))
    for doc in (pre, host):
        need(all(doc[k] == v for k, v in ident.items())
             and all(doc[k] == entry[k] for k in ("run_id", "allocation_id")), "parent identity absent or differs")
        need(doc["source"]["commit"] == commit and doc["source"]["dirty"] is False
             and doc["runtime"] == entry["expected_runtime"], "source/runtime not admitted for this attempt")
    need(pre["admitted"] is True and pre["runtime_mismatch"] == {}, "run was not admitted")
    need(host["source"] == pre["source"] and host["status"] == "COMPLETED"
         and host["allocation_id_after"] == entry["allocation_id"] and host["process_record_failure"] is None
         and host["all_requested_checks_passed"] is True and host["runtime_and_source_unchanged"] is True
         and host["child_runtime_and_allocation_match"] == [True, True]
         and host["child_inputs_unchanged"] == [True, True]
         and host["actual_child_exit_codes"] == {"construction": 0, "independent": 0}
         and host["actual_construction_exit_code"] == host["actual_independent_exit_code"] == 0,
         "actual parent/child completion incomplete")
    need(parent["actual_parent_exit_code"] == 0 and parent["status"] == "PARENT_EXITED"
         and parent["error"] is None and parent["source_commit"] == commit
         and all(parent[k] == v for k, v in ident.items())
         and all(parent[k] == entry[k] for k in ("run_id", "allocation_id")), "actual parent exit not zero or identity absent")
    limits = (90, 120) if entry["mode"] == "event" else (60, 90)
    for i, stage in enumerate(("construction", "independent")):
        process, summary = docs[f"p{i}"], docs[stage]
        need(process["exit_code"] == 0 and process["launch_error"] is None, "actual child exit not zero")
        before = process["input_state_before"]
        need(before and before == process["input_state_after"]
             and all(row["state"] == "REGULAR_FILE" for row in before.values()), "child inputs absent or changed")
        args = process["arguments"]
        need(all(args.count(flag) == 1 for flag in ("--source-commit", "--mode", "--allocation-id", "--output-dir")), "child command identity absent")
        if entry["mode"] == "event":
            need(args.count("--event-index") == 1, "child event index absent")
        need(summary["source_commit"] == commit and summary["status"] == "COMPLETE"
             and all(summary[k] == v for k, v in ident.items())
             and summary["all_requested_checks_passed"] is True and summary["error"] is None, "child independent checks incomplete")
        need(summary["environment_before"] == summary["environment_after"] == summary["environment"],
             "child before/after environment changed")
        for key, limit in (("elapsed_seconds", limits[i]), ("peak_rss_mib", 512)):
            need(isinstance(summary[key], (int, float)) and math.isfinite(summary[key])
                 and 0 <= summary[key] <= limit, "child exceeded fixed budget")
        child_matches(summary, entry["expected_runtime"], entry["allocation_id"], pre["parent_pid"],
                      "measurement_allocation_id" if i == 0 else "analysis_allocation_id")
    need(docs["construction"]["actual_new_reference_count"] == 2
         and docs["construction"]["new_ctm_solutions"] == 0
         and docs["construction"]["completed_components"] == 2,
         "construction must close exactly two new continuous components and no CTM")
    need(docs["independent"]["actual_physical_readout_count"] == 2
         and docs["independent"]["new_traffic_solutions"] == 0
         and docs["independent"]["all_independent_physical_checks_passed"] is True,
         "independent component readout incomplete or new traffic added")
    scientific = docs["scientific"]
    need(scientific["source_commit"] == commit and all(scientific[k] == v for k, v in ident.items())
         and scientific["all_requested_checks_passed"] is True and scientific["error"] is None,
         "scientific result not independently closed")
    child_matches(scientific, entry["expected_runtime"], entry["allocation_id"], pre["parent_pid"])
    need(scientific["environment"] == docs["independent"]["environment"], "scientific result belongs to another independent process")
    for key in ("selection", "complete_main_cumulative_flow_equal"):
        if entry["mode"] == "event":
            consistent(scientific[key] == docs["independent"][key], "independent summary and scientific result differ: " + key)
    return {**scientific, "verified_costs": {stage: {key: docs[stage][key] for key in ("elapsed_seconds", "peak_rss_mib")}
                                            for stage in ("construction", "independent")}}


def load_run(entry, commit, load):
    paths = {key: Path(entry["collected_run_dir"]) / name for key, name in FILES.items()}
    paths["scientific"] = Path(entry["collected_run_dir"]) / "independent-analysis" / f"scientific-{entry['mode']}.json"
    paths["parent"] = Path(entry["collected_parent_exit_path"])
    docs, errors = {}, []
    for key, path in paths.items():
        try:
            docs[key] = load(path)
        except (OSError, ValueError) as exc:
            errors.append(key + ":" + type(exc).__name__)
    check_conflicts(entry, docs, commit)
    need(not errors, "missing/unreadable records " + ",".join(errors))
    return verify_run(entry, docs, commit)


def old_side_ledgers(entry, load):
    """Use only already checked side rows and their original small completion records."""
    base = Path(entry["run_dir"])
    pre, host, independent, parent = (load(path) for path in (
        base / "preflight.json", base / "host-completion.json",
        base / "independent-analysis/independent-summary.json", Path(entry["parent_exit_path"])))
    need(pre["source"]["commit"] == host["source"]["commit"] == independent["source_commit"] == OLD_SOURCE,
         "old side completed source differs")
    need(pre["admitted"] is True and pre["runtime_mismatch"] == {}
         and host["status"] == "COMPLETED" and host["all_requested_checks_passed"] is True
         and host["runtime_and_source_unchanged"] is True
         and host["child_runtime_and_allocation_match"] == [True, True]
         and host["child_inputs_unchanged"] == [True, True]
         and host["actual_child_exit_code"] == host["actual_independent_exit_code"] == 0
         and independent["all_requested_checks_passed"] is True and independent["error"] is None,
         "old deterministic side completion is not established")
    need(parent["actual_exit_code"] == 0 and parent["parent_pid"] == pre["parent_pid"] == host["parent_pid"],
         "old actual parent exit or process identity differs")
    need(pre["source"] == host["source"] and pre["runtime"] == host["runtime"]
         and pre["run_id"] == host["run_id"] and pre["source"]["dirty"] is False,
         "old completed source/runtime/run changed")
    need(host["allocation_id"] == pre["allocation_id"]
         == independent["environment"]["t1_reference_allocation_id"], "old side allocation differs")
    product = load(base / "independent-analysis/scientific-source-data.json")
    need(product["group_columns"] == ["load", "clearance_s", "action", "group", *FIELDS], "old side ledger columns differ")
    found = {}
    for values in product["group_rows"]:
        row = dict(zip(product["group_columns"], values, strict=True))
        if row["action"] != "KEEP" or row["group"] not in ("SIDE_J1", "SIDE_J2"):
            continue
        need(row["load"] in LOADS, "old side load differs")
        name = ("S1_" if row["group"] == "SIDE_J1" else "S2_") + row["load"]
        if row["group"] == "SIDE_J2":
            name += "_KEEP"
        value = ledger({key: row[key] for key in FIELDS})
        consistent(name not in found or found[name] == value, "repeated deterministic side ledger differs")
        found[name] = value
    need(set(found) == {"S1_LOW", "S1_HIGH", "S2_LOW_KEEP", "S2_HIGH_KEEP"}, "old four side ledgers missing")
    return found


def paired_event(scientific, old_sides, new_sides):
    selection = scientific["selection"]
    need(selection["saved_before_counterfactual"] is True, "visible choice was not saved before counterfactual association")
    need(selection["status"] in ("MAIN_PROTECTED", "KEEP", "NOT_EVALUABLE", "INCOMPATIBLE"), "unknown selection status")
    need(selection["status"] in ("MAIN_PROTECTED", "KEEP"), "selection " + selection["status"] + ":" + selection["reason"])
    support = selection["status"] == "MAIN_PROTECTED"
    need(selection["action"] == ("CUTOFF1536" if support else "KEEP"), "saved action differs from the fixed rule")
    need(bool(scientific["record_stream_id"]) and type(scientific["complete_main_cumulative_flow_equal"]) is bool,
         "record stream or cumulative equality result absent")
    need(set(scientific["components"]) == {"KEEP", "CUTOFF1536"}, "main arm set differs")
    main = {a: ledger(row["ledger"]) for a, row in scientific["components"].items()}
    need(exact(scientific["decision_to_execution_slack_s"]) >= 0, "negative decision-to-execution slack")
    results = {}
    for load in LOADS:
        base = {"MAIN": main["KEEP"], "SIDE_J1": old_sides[f"S1_{load}"], "SIDE_J2": old_sides[f"S2_{load}_KEEP"]}
        transfer = {"MAIN": main["CUTOFF1536"], "SIDE_J1": base["SIDE_J1"], "SIDE_J2": new_sides[f"S2_{load}_CUTOFF1536"]}
        results[load] = {"KEEP": compare(base, base),
                         "FIXED_PAST_INFORMATION_RULE": compare(transfer if support else base, base),
                         "REALIZED_FUTURE_FIXED_TRANSFER": compare(transfer, base)}
    failures = []
    if support and not scientific["complete_main_cumulative_flow_equal"]:
        failures.append("SUPPORTED_MAIN_CUMULATIVE_FLOW_NOT_EQUAL")
    if support and any(not rows["FIXED_PAST_INFORMATION_RULE"]["directional_nonharm"] for rows in results.values()):
        failures.append("SUPPORTED_DIRECTIONAL_HARM")
    return {"event_id": scientific["event_id"], "support": support, "reason": selection["reason"],
            "record_stream_id": scientific["record_stream_id"], "scientific_failures": failures,
            "main_maximum_link_inventory_veh": {a: scientific["components"][a]["maximum_link_inventory_veh"] for a in main},
            "decision_to_execution_slack_s": scientific["decision_to_execution_slack_s"], "loads": results}


def rate(successes, assigned, missing, ci):
    return {"count": successes, "assigned_denominator": assigned, "not_evaluable": missing,
            "rate": successes / assigned if assigned and missing == 0 else None,
            "clopper_pearson_95": ci(successes, assigned) if assigned and missing == 0 else None,
            "missingness_range": [successes / assigned, (successes + missing) / assigned] if assigned else None}


def aggregate(valid, terminals, commit, ci=clopper_pearson):
    assigned, available = len(terminals), len(valid)
    missing = assigned - available
    supported = [row for row in valid if row["support"]]
    failures = [row["event_id"] for row in valid if row["scientific_failures"]]
    result = {"scope": SCOPE, "source_commit": commit, "role": ROLE, "sampling_unit": "MOTHER_EVENT",
              "status": "SCIENTIFIC_FAILURE" if failures else ("PARTIAL_FIXED_DENOMINATOR" if missing else "COMPLETE"),
              "assigned_event_count": assigned, "evaluable_event_count": available, "not_evaluable_event_count": missing,
              "support": rate(len(supported), assigned, missing, ci),
              "support_reasons": dict(Counter(row["reason"] for row in valid)), "scientific_failure_event_ids": failures,
              "load_conditions": {}, "deterministic_side_components_are_replicates": False,
              "new_solutions_during_merge": 0, "real_validation": False,
              "hindsight_scope": "ONE_REALIZED_FUTURE_FIXED_EXECUTION_ONLY_NOT_ROBUST_OR_IMPLEMENTABLE",
              "probability_calibration_or_best_control_claim": False}
    for load in LOADS:
        conditions = {}
        for subset_name, events in (("all_evaluable", valid), ("supported", supported)):
            methods = {}
            denominator = assigned if subset_name == "all_evaluable" else len(supported)
            unknown = missing if subset_name == "all_evaluable" else 0
            for method in ("KEEP", "FIXED_PAST_INFORMATION_RULE", "REALIZED_FUTURE_FIXED_TRANSFER"):
                rows = [event["loads"][load][method] for event in events]
                groups = {}
                for group in (*GROUPS, "NETWORK"):
                    ledgers = [row["network"] if group == "NETWORK" else row["groups"][group] for row in rows]
                    total = sum_ledgers(ledgers) if ledgers else None
                    groups[group] = {"ledger_totals": strings(total) if total else None,
                                     "ledger_means_per_evaluable_event":
                                     {k: str(total[k] if k == FIELDS[-1] else total[k] / len(rows)) for k in FIELDS} if total else None}
                delay_sum = sum((row["delay_change_veh_s"] for row in rows), Q(0))
                attempts = sum((row["network"][FIELDS[0]] for row in rows), Q(0))
                methods[method] = {"evaluable_event_count": len(rows), "complete_demand": groups,
                    "strict_benefit": rate(sum(row["strict_benefit"] for row in rows), denominator, unknown, ci),
                    "directional_nonharm": rate(sum(row["directional_nonharm"] for row in rows), denominator, unknown, ci),
                    "delay_change_veh_s_sum": str(delay_sum),
                    "delay_change_veh_s_mean": str(delay_sum / len(rows)) if rows else None,
                    "delay_change_s_per_attempt_pooled": str(delay_sum / attempts) if attempts else None,
                    "directional_harm_event_count": {g: {key: sum(row["directional_changes"][g][key] > 0 for row in rows)
                                                        for key in HARM} for g in GROUPS}}
                if subset_name == "supported" and missing:
                    for key in ("strict_benefit", "directional_nonharm"):
                        methods[method][key]["clopper_pearson_95"] = None
                methods[method]["rates_are_conditional_on_observed_support"] = subset_name == "supported"
            conditions[subset_name] = {"observed_event_count": len(events),
                "unknown_support_among_technical_missing": missing if subset_name == "supported" else None,
                "methods": methods}
        result["load_conditions"][load] = conditions
    return result


def collect(manifest, config, commit, load=read_small, guard=lambda: None,
            emit=lambda row: None, ci=clopper_pearson, expected_count=COUNT):
    entries = validate_manifest(manifest, config, commit, expected_count)
    dependency_error, old_sides, new_sides = None, None, None
    try:
        old_sides = old_side_ledgers(manifest["old_sides"], load)
        side = load_run(manifest["sides"], commit, load)
        expected = {f"S2_{x}_CUTOFF1536" for x in LOADS}
        need(set(side["components"]) == expected, "two new side components incomplete")
        new_sides = {k: ledger(v["ledger"]) for k, v in side["components"].items()}
    except MergeConflict:
        raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        dependency_error = f"{type(exc).__name__}: {exc}"
    valid, terminals, streams = [], [], set()
    for entry in entries:
        guard()
        terminal = {"event_id": entry["event_id"], "run_id": entry["run_id"], "status": "NOT_EVALUABLE"}
        try:
            scientific = load_run(entry, commit, load)
            terminal["verified_costs"] = scientific["verified_costs"]
            consistent(scientific["record_stream_id"] not in streams, "duplicate record stream across mother events")
            streams.add(scientific["record_stream_id"])
            need(dependency_error is None, "side dependency not complete: " + str(dependency_error))
            paired = paired_event(scientific, old_sides, new_sides)
            valid.append(paired)
            emit(paired)
            terminal.update(status="SCIENTIFIC_FAILURE" if paired["scientific_failures"] else "EVALUABLE",
                            support=paired["support"], reason=paired["reason"])
        except MergeConflict:
            raise
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            terminal["reason"] = f"{type(exc).__name__}: {exc}"[:200]
        terminals.append(terminal)
    guard()
    result = aggregate(valid, terminals, commit, ci)
    costs = {}
    for stage in ("construction", "independent"):
        rows = [row["verified_costs"][stage] for row in terminals if "verified_costs" in row]
        costs[stage] = {"verified_event_count": len(rows), "unverified_event_count": len(entries)-len(rows),
                        "elapsed_seconds_sum": sum(row["elapsed_seconds"] for row in rows),
                        "peak_rss_mib_maximum": max((row["peak_rss_mib"] for row in rows), default=None)}
    result["verified_event_stage_costs"] = costs
    result["verified_side_stage_costs"] = side["verified_costs"] if new_sides is not None else None
    result["verified_new_continuous_solutions"] = 2 * costs["construction"]["verified_event_count"] + (2 if new_sides is not None else 0)
    result["cost_scope"] = "VERIFIED_RECEIPTS_ONLY_SUM_OF_SINGLE_THREAD_TIMES_NOT_BATCH_WALL_TIME"
    return result, terminals


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
                       default=lambda x: str(x) if isinstance(x, Q) else x) + "\n").encode("utf-8")


def compact_summary(summary):
    """Display aggregates approximately; exact decisions and ledgers stay intact."""
    result = {k: v for k, v in summary.items() if k != "load_conditions"}
    result.update(aggregate_number_representation="APPROXIMATE_BINARY64_EXACT_RATIONALS_RETAINED_SERVER_SIDE",
                  exact_aggregate_file="closure-evaluation-exact.json",
                  exact_paired_ledger_file="paired-event-ledgers.jsonl", load_conditions={})
    for load, subsets in summary["load_conditions"].items():
        result["load_conditions"][load] = {}
        for name, subset in subsets.items():
            small_subset = {k: v for k, v in subset.items() if k != "methods"}
            small_subset["methods"] = {}
            for method, values in subset["methods"].items():
                small = {k: v for k, v in values.items() if k != "complete_demand" and not k.startswith("delay_change_")}
                for key in ("delay_change_veh_s_sum", "delay_change_veh_s_mean", "delay_change_s_per_attempt_pooled"):
                    small[key + "_approx"] = float(Q(values[key])) if values[key] is not None else None
                small["complete_demand_approx"] = {
                    group: {label: {key: float(Q(value)) for key, value in row.items()} if row is not None else None
                            for label, row in ledgers.items()}
                    for group, ledgers in values["complete_demand"].items()}
                small_subset["methods"][method] = small
            result["load_conditions"][load][name] = small_subset
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("manifest", "config", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    need(platform.system() == "Linux", "scientific merge runs only on a server")
    need(args.config.resolve() == DESIGN, "fixed design path required")
    # The fixed 400 rational ledgers can have mutually prime denominators.
    # Allow their exact server-side sum, bounded by the unchanged time/RSS cap.
    sys.set_int_max_str_digits(1_000_000)
    import resource
    import signal
    started = monotonic()
    def guard(*_):
        need(monotonic() - started <= 120 and resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 <= 512,
             "merge exceeded fixed 120 s / 512 MiB budget")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    summary, terminals = None, []
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        with (args.output_dir / "paired-event-ledgers.jsonl").open("xb") as handle:
            summary, terminals = collect(manifest, read_small(args.config), args.source_commit,
                guard=guard, emit=lambda row: handle.write(json_bytes(row)))
        guard()
        summary.update(elapsed_seconds=monotonic() - started,
                       peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
        with (args.output_dir / "closure-evaluation-exact.json").open("xb") as handle:
            handle.write(json_bytes(summary))
        outputs = {"closure-evaluation-summary.json": compact_summary(summary), "terminal-identities.json": terminals}
        encoded = {name: json_bytes(value) for name, value in outputs.items()}
        need(sum(map(len, encoded.values())) <= SMALL_LIMIT, "compact return exceeds fixed 262144 bytes")
        for name, data in encoded.items():
            with (args.output_dir / name).open("xb") as handle:
                handle.write(data)
    except Exception as exc:
        with (args.output_dir / "merge-failure.json").open("xb") as handle:
            handle.write(json_bytes({"status": "MERGE_CONFLICT" if isinstance(exc, MergeConflict) else "PARTIAL",
                "source_commit": args.source_commit, "error": {"type": type(exc).__name__, "message": str(exc)},
                "elapsed_seconds": monotonic() - started}))
        raise
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    print(json.dumps({k: summary[k] for k in ("status", "assigned_event_count", "evaluable_event_count", "not_evaluable_event_count")}))
    return 0 if summary["status"] == "COMPLETE" else (4 if summary["status"] == "SCIENTIFIC_FAILURE" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
