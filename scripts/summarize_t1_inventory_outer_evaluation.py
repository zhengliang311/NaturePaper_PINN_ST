#!/usr/bin/env python3
"""Merge fixed whole-event inventory results from their small server records."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import math
from pathlib import Path
import platform
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "FIRST_PAPER_INDEPENDENT_INVENTORY_OUTER_EVALUATION"
GROUP = "HPC_CPU_20261015_R2"
ROLE = "independent_inventory_evaluation"
METHODS = ("STORAGE", "CAUSAL_COUNTS", "CAUSAL_COUNTS_PLUS_DENSITY")
ISSUES = ("1270", "1470", "2170")
ROADS = ("R1", "R2", "R3")
STORAGE, COUNT = Q(75, 2), 256
KEYS = {(m, t, r) for m in METHODS for t in ISSUES for r in ROADS}
FILES = {
    "preflight": "preflight.json", "host": "host-completion.json",
    "p0": "0-process.json", "p1": "1-process.json", "p2": "2-process.json",
    "generation": "generation-results/generation-summary.json",
    "inference": "inference-results/inference-summary.json",
    "independent": "independent-analysis/independent-summary.json",
    "scientific": "independent-analysis/scientific-event.json",
}


class MergeConflict(ValueError):
    """Records were assigned to conflicting events or attempts; repair collection."""


def consistent(condition, message):
    if not condition:
        raise MergeConflict("MERGE_CONFLICT: " + message)


def need(condition, message):
    if not condition:
        raise ValueError(message)


def identity(index):
    return {"event_index": index, "event_id": f"OUTER_{index:04d}", "role": ROLE}


def read_small(path):
    path = Path(path)
    need(path.stat().st_size <= 262144, "expected small record exceeds 262144 bytes")
    return json.loads(path.read_text(encoding="utf-8"))


def validate_manifest(manifest, config, commit):
    need(config["scope"] == manifest["scope"] == SCOPE, "scope differs")
    need(manifest["source_commit"] == commit, "manifest source differs")
    need(manifest["environment_group"] == GROUP, "undeclared environment group")
    need(config["sampling"]["event_count"] == COUNT and config["sampling"]["role"] == ROLE,
         "fixed 256-event population differs")
    need(config["methods"] == list(METHODS) and config["issue_times_s"] == list(ISSUES),
         "fixed methods or issue times differ")
    need(config["budget"]["maximum_aggregation_wall_seconds"] == 60
         and config["budget"]["maximum_aggregation_peak_rss_mib"] == 512,
         "fixed aggregation budget differs")
    entries = manifest["entries"]
    need(len(entries) == COUNT, "manifest must retain all 256 preassigned slots")
    indexes, directories, origins = set(), set(), set()
    profiles, common = {}, None
    for entry in entries:
        index = entry["event_index"]
        need(type(index) is int and 0 <= index < COUNT, "event index outside fixed population")
        need(index not in indexes, "duplicate or conflicting event identity")
        indexes.add(index)
        need(all(entry.get(k) == v for k, v in identity(index).items()), "event ID or role differs")
        for key, observed in (("run_dir", directories), ("origin_run_dir", origins)):
            need(entry[key] not in observed, "one run directory assigned to multiple events")
            observed.add(entry[key])
        need(type(entry["cpu"]) is int and entry["cpu"] >= 0, "invalid assigned CPU")
        need(entry["node"] not in ("cpu1", "cpu2"), "excluded node in event manifest")
        need(bool(entry["parent_receipt_dir"]), "event parent receipt directory is absent")
        if "expected_runtime" in entry:
            expected = entry["expected_runtime"]
        elif "expected_runtime" in manifest:
            expected = manifest["expected_runtime"][entry["node"]]
        else:
            path = Path(entry["runtime_profile"])
            profile = read_small(path if path.is_absolute() else ROOT / path)
            need(profile["design_path"] == "configs/physics/t1_inventory_outer_evaluation_design.json",
                 "runtime profile belongs to another design")
            expected = profile["expected_runtime"]
        expected = {**expected, "cpu_affinity": [entry["cpu"]]}
        comparable = {k: expected[k] for k in ("system", "machine", "kernel", "python_version",
            "numpy_version", "float64_itemsize", "thread_environment")}
        if common is None:
            common = comparable
        need(comparable == common, "different runtime versions cannot be pooled in this environment group")
        need(expected["system"] == "Linux", "server runtime must be Linux")
        profiles[index] = expected
    need(indexes == set(range(COUNT)), "manifest lacks preassigned identities")
    return sorted(entries, key=lambda row: row["event_index"]), profiles


def child_environment(summary, observed, allocation, parent_pid, allocation_key):
    env = summary["environment"]
    mapping = {"hostname": "hostname", "machine": "machine", "kernel_release": "kernel",
        "python_executable": "python_executable", "numpy": "numpy_version",
        "numpy_module_file": "numpy_file", "cpu_affinity": "cpu_affinity",
        "thread_environment": "thread_environment"}
    need(all(env[k] == observed[v] for k, v in mapping.items())
         and env["python"].split()[0] == observed["python_version"]
         and env[allocation_key] == allocation and env["ppid"] == parent_pid,
         "child runtime, parent or allocation differs")


def check_conflicts(entry, documents, commit):
    ident = identity(entry["event_index"])
    for name, doc in documents.items():
        if name.startswith("p") and name[1:].isdigit():
            continue
        for key, value in ident.items():
            if key in doc:
                consistent(doc[key] == value, f"{name} {key} belongs to another event")
        if "source_commit" in doc:
            consistent(doc["source_commit"] == commit, f"{name} source commit differs")
        if "source" in doc:
            consistent(doc["source"]["commit"] == commit, f"{name} parent source differs")
    pre, host, parent = (documents.get(k, {}) for k in ("preflight", "host", "parent"))
    for key in ("run_id", "allocation_id", "parent_pid", "scientific_config", "runtime_profile"):
        if key in pre and key in host:
            consistent(pre[key] == host[key], "preflight and host " + key + " differ")
    if "allocation_id" in pre and "allocation_id_after" in host:
        consistent(pre["allocation_id"] == host["allocation_id_after"], "parent allocation changed")
    if "parent_pid" in parent and "parent_pid" in pre:
        consistent(parent["parent_pid"] == pre["parent_pid"], "receipt belongs to another parent")
    for key, value in (("run_dir", entry["origin_run_dir"]), ("node", entry["node"]), ("cpu", entry["cpu"])):
        if key in parent:
            consistent(parent[key] == value, "parent receipt " + key + " differs from assigned attempt")
    for stage in ("generation", "inference", "independent", "scientific"):
        doc = documents.get(stage, {})
        env = doc.get("environment", {})
        for key in ("measurement_allocation_id", "analysis_allocation_id"):
            if key in env and "allocation_id" in pre:
                consistent(env[key] == pre["allocation_id"], stage + " belongs to another allocation")
        if "ppid" in env and "parent_pid" in pre:
            consistent(env["ppid"] == pre["parent_pid"], stage + " belongs to another parent")
        for row in doc.get("rows", []):
            consistent(all(row.get(k) == value for k, value in ident.items()), "scientific row belongs to another event")


def verify_rows(rows, ident):
    need(len(rows) == 27, "expected exactly 27 scientific target rows")
    found, truth = {}, {}
    empty_by_issue = {}
    for row in rows:
        need(all(row[k] == value for k, value in ident.items()), "scientific row event identity differs")
        key = row["method_id"], row["issue_time_s"], row["road"]
        need(key in KEYS and key not in found, "duplicate or mislabeled scientific target")
        actual = Q(row["reference_inventory_exact"])
        need(0 <= actual <= STORAGE and row["reference_inventory_vehicles"] == float(actual),
             "reference inventory exact/float or storage mismatch")
        target = key[1:]
        need(target not in truth or truth[target] == actual, "paired methods use different reference inventories")
        truth[target] = actual
        status = row["status"]
        need(status in ("FEASIBLE", "EMPTY"), "unrecognized scientific range status")
        panel = key[:2]
        need(panel not in empty_by_issue or empty_by_issue[panel] == (status == "EMPTY"),
             "one issue's empty set must apply to all three roads")
        empty_by_issue[panel] = status == "EMPTY"
        if status == "EMPTY":
            need(all(row[k] is None for k in ("lower_exact", "upper_exact", "lower_vehicles",
                 "upper_vehicles", "width_fraction_of_storage_exact", "width_fraction_of_storage", "full_storage"))
                 and row["reference_contained"] is False, "empty set must be noncontainment with null width")
            lo, hi, width, contained = None, None, None, False
        else:
            lo, hi = Q(row["lower_exact"]), Q(row["upper_exact"])
            need(0 <= lo <= hi <= STORAGE, "range is not inside physical storage")
            width, contained = (hi - lo) / STORAGE, lo <= actual <= hi
            need(row["lower_vehicles"] == float(lo) and row["upper_vehicles"] == float(hi)
                 and Q(row["width_fraction_of_storage_exact"]) == width
                 and row["width_fraction_of_storage"] == float(width)
                 and row["reference_contained"] is contained
                 and row["full_storage"] is (lo == 0 and hi == STORAGE),
                 "range aliases, containment or width differ from exact endpoints")
        if key[0] == "STORAGE":
            need(lo == 0 and hi == STORAGE, "storage comparison must retain the full physical range")
        found[key] = {"lower": lo, "upper": hi, "width": width, "contained": contained,
                      "empty": status == "EMPTY", "full_storage": lo == 0 and hi == STORAGE}
    need(set(found) == KEYS, "scientific target set differs")
    for issue in ISSUES:
        for road in ROADS:
            outer, inner = found[METHODS[1], issue, road], found[METHODS[2], issue, road]
            need(inner["empty"] or (not outer["empty"] and outer["lower"] <= inner["lower"]
                 <= inner["upper"] <= outer["upper"]), "density intersection is not nested")
    return found


def verify_event(entry, documents, expected, commit):
    check_conflicts(entry, documents, commit)
    ident = identity(entry["event_index"])
    pre, host, parent = documents["preflight"], documents["host"], documents["parent"]
    for doc in (pre, host):
        need(all(doc[k] == v for k, v in ident.items()) and doc["evidence_scope"] == SCOPE,
             "parent identity or scope differs")
        need(doc["source"]["commit"] == commit and doc["source"]["dirty"] is False,
             "source is different or dirty")
        need(doc["runtime"] == expected, "actual runtime differs from prospective per-host profile")
    need(pre["admitted"] is True and pre["runtime_mismatch"] == {}, "event was not admitted")
    allocation = pre["allocation_id"]
    need(all(host[k] == pre[k] for k in ("run_id", "allocation_id", "parent_pid", "scientific_config", "runtime_profile"))
         and host["allocation_id_after"] == allocation and host["source"] == pre["source"],
         "parent run identity or before/after state differs")
    need(parent["actual_parent_exit_code"] == 0 and parent["timed_out"] is False
         and parent["source_commit"] == commit and all(parent[k] == v for k, v in ident.items())
         and parent["node"] == entry["node"] and parent["cpu"] == entry["cpu"]
         and parent["run_dir"] == entry["origin_run_dir"] and parent["parent_pid"] == host["parent_pid"],
         "actual parent exit or identity differs")
    need(host["status"] == "COMPLETED" and host["all_requested_checks_passed"] is True
         and host["runtime_and_source_unchanged"] is True
         and host["child_runtime_and_allocation_match"] == [True] * 3
         and host["child_inputs_unchanged"] == [True] * 3
         and host["process_record_failure"] is None, "parent reports incomplete event")
    need(host["actual_child_exit_codes"] == dict.fromkeys(("generation", "inference", "independent"), 0)
         and all(host["actual_" + stage + "_exit_code"] == 0 for stage in ("generation", "inference", "independent")),
         "a child did not actually exit zero")
    for i, (stage, seconds) in enumerate((("generation", 30), ("inference", 60), ("independent", 90))):
        process, summary = documents[f"p{i}"], documents[stage]
        need(process["exit_code"] == 0 and process["launch_error"] is None
             and process["process_role"] == stage.upper(), "actual stage exit or role differs")
        before = process["input_state_before"]
        need(before and before == process["input_state_after"]
             and all(value["state"] == "REGULAR_FILE" for value in before.values()), "stage inputs changed or were absent")
        args = process["arguments"]
        for flag, value in (("--event-index", str(ident["event_index"])), ("--source-commit", commit),
                            ("--allocation-id", allocation)):
            need(args.count(flag) == 1 and args[args.index(flag) + 1] == value, "stage command belongs to another attempt")
        need(all(summary[k] == value for k, value in ident.items())
             and summary["source_commit"] == commit and summary["scope"] == SCOPE
             and summary["error"] is None and summary["all_requested_checks_passed"] is True,
             "stage summary identity or completion differs")
        for key, limit in (("elapsed_seconds", seconds), ("peak_rss_mib", 512)):
            need(math.isfinite(summary[key]) and 0 <= summary[key] <= limit, "stage exceeded fixed budget")
        child_environment(summary, expected, allocation, host["parent_pid"],
                          "analysis_allocation_id" if i == 2 else "measurement_allocation_id")
    need(documents["generation"]["event_status"] == "SERIAL_BOUNDARIES_CLOSED", "generation incomplete")
    need(documents["generation"]["new_continuous_solutions"] == 1
         and documents["generation"]["new_ctm_solutions"] == 0, "generation traffic count differs")
    inferred = documents["inference"]
    panels = inferred["panel_statuses"]
    need(inferred["evaluation_labels_read"] is False and inferred["graph_count"] == 3
         and inferred["new_continuous_solutions"] == inferred["new_ctm_solutions"] == 0
         and len(panels) == 9 and {(p["method_id"], p["issue_time_s"]) for p in panels}
         == {(m, t) for m in METHODS for t in ISSUES}
         and all(p["status"] in ("FEASIBLE", "INFEASIBLE") for p in panels), "inference incomplete or label access changed")
    independent, scientific = documents["independent"], documents["scientific"]
    need(independent["status"] == "COMPLETE" and independent["all_independent_physical_checks_passed"] is True
         and independent["physical_readout_count"] == 1
         and independent["inference_certificate_checks_completed"] is True, "independent readout incomplete")
    consistent(all(independent.get(k) == value for k, value in scientific.items()),
               "scientific event differs from its independent summary")
    need(scientific["fit_or_calibration"] is False and scientific["action_selection"] is False
         and scientific["new_traffic_solutions"] == 0
         and scientific["current_supply_loss_interval"] == ["0", "1"]
         and scientific["future_recovery_intervals"] == [["0", "1"]] * 3
         and scientific["joint_history_or_control_guarantee"] is False, "scientific scope changed")
    rows = verify_rows(scientific["rows"], ident)
    for panel in panels:
        emptiness = rows[panel["method_id"], panel["issue_time_s"], "R1"]["empty"]
        need(emptiness == (panel["status"] == "INFEASIBLE"), "inference and independent set status differ")
    return rows


def clopper_pearson(successes, total):
    from scipy.stats import beta
    return [0.0 if successes == 0 else float(beta.ppf(.025, successes, total - successes + 1)),
            1.0 if successes == total else float(beta.ppf(.975, successes + 1, total - successes))]


def mean(values):
    return float(sum(values, Q(0)) / len(values)) if values else None


def aggregate(valid, statuses, commit, ci=clopper_pearson):
    available, missing = len(valid), COUNT - len(valid)
    methods, target_rows, pairs = [], [], []
    for method in METHODS:
        event_rows = [[event[method, t, r] for t in ISSUES for r in ROADS] for event in valid]
        successes = sum(all(row["contained"] for row in rows) for rows in event_rows)
        widths = [row["width"] for rows in event_rows for row in rows if not row["empty"]]
        methods.append({"method_id": method, "joint_contained_event_count": successes,
            "assigned_event_count": COUNT, "evaluable_event_count": available,
            "not_evaluable_event_count": missing, "joint_coverage": successes / COUNT if missing == 0 else None,
            "joint_coverage_cp95": ci(successes, COUNT) if missing == 0 else None,
            "joint_coverage_missingness_range": [successes / COUNT, (successes + missing) / COUNT],
            "empty_event_count": sum(any(row["empty"] for row in rows) for rows in event_rows),
            "empty_event_rate_among_evaluable": sum(any(row["empty"] for row in rows) for rows in event_rows) / available if available else None,
            "evaluable_target_count": available * 9,
            "empty_target_count": available * 9 - len(widths), "conditional_width_target_count": len(widths),
            "conditional_mean_normalized_width": mean(widths),
            "full_storage_target_count": sum(row["full_storage"] for rows in event_rows for row in rows)})
        for issue in ISSUES:
            for road in ROADS:
                rows = [event[method, issue, road] for event in valid]
                widths = [row["width"] for row in rows if not row["empty"]]
                successes = sum(row["contained"] for row in rows)
                target_rows.append({"method_id": method, "issue_time_s": issue, "road": road,
                    "assigned_event_count": COUNT, "evaluable_event_count": available,
                    "contained_event_count": successes, "empty_event_count": available - len(widths),
                    "coverage_missingness_range": [successes / COUNT, (successes + missing) / COUNT],
                    "conditional_width_event_count": len(widths), "conditional_mean_normalized_width": mean(widths),
                    "full_storage_event_count": sum(row["full_storage"] for row in rows)})
    for outer, inner in ((METHODS[0], METHODS[1]), (METHODS[1], METHODS[2]), (METHODS[0], METHODS[2])):
        differences = []
        for event in valid:
            paired = [(event[outer, t, r]["width"], event[inner, t, r]["width"]) for t in ISSUES for r in ROADS]
            if all(a is not None and b is not None for a, b in paired):
                differences.append(sum((a - b for a, b in paired), Q(0)) / 9)
        pairs.append({"outer_method": outer, "inner_method": inner, "assigned_event_count": COUNT,
            "eligible_event_count": len(differences), "mean_event_normalized_width_reduction": mean(differences)})
    costs = {}
    for stage in ("generation", "inference", "independent"):
        observed = [s["observed_costs"][stage] for s in statuses if stage in s.get("observed_costs", {})]
        costs[stage] = {"observed_event_count": len(observed), "unobserved_event_count": COUNT-len(observed)}
        for field in ("elapsed_seconds", "peak_rss_mib"):
            numbers = [row[field] for row in observed]
            costs[stage][field] = {"sum": sum(numbers) if numbers else None,
                "mean": sum(numbers)/len(numbers) if numbers else None, "maximum": max(numbers) if numbers else None}
    generation_counts = [s["observed_new_continuous_solutions"] for s in statuses if "observed_new_continuous_solutions" in s]
    return {"scope": SCOPE, "source_commit": commit, "environment_group": GROUP,
        "status": "COMPLETE" if missing == 0 else "PARTIAL_FIXED_DENOMINATOR",
        "assigned_event_count": COUNT, "evaluable_event_count": available, "not_evaluable_event_count": missing,
        "methods": methods, "target_aggregates": target_rows, "paired_width_reduction": pairs,
        "events": statuses, "observed_stage_costs": costs,
        "elapsed_cost_interpretation": "SUM_OF_REPORTED_SINGLE_THREAD_STAGE_ELAPSED_TIMES_NOT_BATCH_WALL_TIME",
        "observed_generation_event_count": len(generation_counts),
        "observed_generated_continuous_solutions": sum(generation_counts) if generation_counts else None,
        "unobserved_generation_event_count": COUNT-len(generation_counts),
        "new_traffic_solutions": 0, "fit_or_calibration": False,
        "action_selection": False, "joint_history_or_control_guarantee": False,
        "data_role": ROLE, "sampling_unit": "WHOLE_MOTHER_EVENT"}


def collect(manifest, config, commit, load=read_small, guard=lambda: None, ci=clopper_pearson):
    entries, profiles = validate_manifest(manifest, config, commit)
    valid, statuses = [], []
    for entry in entries:
        guard()
        status = {**identity(entry["event_index"]), "node": entry["node"], "cpu": entry["cpu"], "status": "NOT_EVALUABLE"}
        documents, missing = {}, []
        paths = {key: Path(entry["run_dir"]) / relative for key, relative in FILES.items()}
        paths["parent"] = Path(entry["parent_receipt_dir"]) / "parent-exit.json"
        for key, path in paths.items():
            try:
                documents[key] = load(path)
            except (OSError, ValueError) as exc:
                missing.append(f"{key}: {type(exc).__name__}")
        check_conflicts(entry, documents, commit)
        costs = {}
        for stage in ("generation", "inference", "independent"):
            summary = documents.get(stage, {})
            fields = ("elapsed_seconds", "peak_rss_mib")
            if all(isinstance(summary.get(k), (int, float)) and math.isfinite(summary[k]) and summary[k] >= 0 for k in fields):
                costs[stage] = {k: summary[k] for k in fields}
        if costs:
            status["observed_costs"] = costs
        count = documents.get("generation", {}).get("new_continuous_solutions")
        if type(count) is int and count >= 0:
            status["observed_new_continuous_solutions"] = count
        try:
            need(not missing, "missing or unreadable small records: " + "; ".join(missing))
            rows = verify_event(entry, documents, profiles[entry["event_index"]], commit)
            valid.append(rows)
            status["method_metrics"] = []
            for method in METHODS:
                targets = [rows[method, t, r] for t in ISSUES for r in ROADS]
                widths = [row["width"] for row in targets if not row["empty"]]
                status["method_metrics"].append({"method_id": method,
                    "all_nine_contained": all(row["contained"] for row in targets),
                    "mean_normalized_width_all_nine": mean(widths) if len(widths) == 9 else None,
                    "nonempty_target_count": len(widths)})
            status["status"] = "EVALUABLE"
        except MergeConflict:
            raise
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            status["reason"] = f"{type(exc).__name__}: {exc}"[:250]
        statuses.append(status)
    guard()
    return aggregate(valid, statuses, commit, ci)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("manifest", "config", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("scientific aggregation runs on the server only")
    import resource
    import signal
    started = monotonic()
    def guard(*_):
        need(monotonic() - started <= 60 and resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 <= 512,
             "aggregation exceeded 60 s / 512 MiB")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        result = collect(json.loads(args.manifest.read_text(encoding="utf-8")), read_small(args.config),
                         args.source_commit, guard=guard)
        guard()
        result.update(elapsed_seconds=monotonic() - started,
                      peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
        data = (json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
        need(len(data) <= 262144, "small aggregate exceeds transfer budget")
        args.output_dir.mkdir(parents=True, exist_ok=False)
        with (args.output_dir / "inventory-outer-summary.json").open("xb") as handle:
            handle.write(data)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    print(json.dumps({k: result[k] for k in ("status", "evaluable_event_count", "not_evaluable_event_count")}))
    return 0 if result["status"] == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
