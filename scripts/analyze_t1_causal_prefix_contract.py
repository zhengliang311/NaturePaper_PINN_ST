#!/usr/bin/env python3
"""Independent server readout of exact causal-prefix supply calculations.

No constructor, prefix builder or traffic solver is imported. Local tests use
only manually specified affine curves and stubbed physical records.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
import json
import math
import os
from pathlib import Path
import platform
from time import monotonic

import analyze_t1_independent_supply_probability as probability
from analyze_t1_two_signal_supply_loss_reference import physics, reference_count, verify_reference_arm

ROOT = Path(__file__).resolve().parents[1]
finite, need, equal = probability.finite, probability.need, probability.equal
ISSUES = ["1270", "1470", "2170"]
DESIGNS = ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]
SUPPLIES = [("PREFIX_SUPPLY_0", "1200", "0", "1890", "1/4", "2410"),
            ("PREFIX_SUPPLY_1", "1200", "1/4", "1440", "1/2", "1880"),
            ("PREFIX_SUPPLY_2", "1200", "3/4", "2280", "9/10", "3140"),
            ("PREFIX_SUPPLY_3", "1200", "0", "1550", "1/4", "2270")]


def validate_config(config):
    need("canonical first tune only", config["event_id"] == "TUNE_00")
    need("inference input only, not a label partition", config["input_path"] == "dataset-results/inference-inputs.json")
    need("all original issues and observation schemes", config["issue_times_s"] == ISSUES
         and config["observation_designs"] == DESIGNS)
    budget = config["budget"]
    need("bounded independent 120 s/512 MiB single-thread readout",
         budget["maximum_independent_wall_seconds"] == 120
         and budget["maximum_peak_rss_mib"] == 512 and budget["threads"] == 1)
    need("sixteen new continuous records and zero CTM", budget["maximum_new_continuous_solutions"] == 16
         and budget["maximum_new_ctm_solutions"] == 0)


def declared_supplies(config):
    rows = config["supplies"]
    expected = [{"supply_id": sid, "parameters": {"onset_s": onset, "a0": a0,
                "t1_s": t1, "a1": a1, "t2_s": t2}}
                for sid, onset, a0, t1, a1, t2 in SUPPLIES]
    need("four predeclared distinct supply histories", rows == expected)
    return rows


def capacity_stages(parameters, horizon):
    """Independently clip the declared four-stage law, not the saved stages."""
    onset, first, second = (Q(parameters[k]) for k in ("onset_s", "t1_s", "t2_s"))
    initial, restored = Q(parameters["a0"]), Q(parameters["a1"])
    need("legal original supply law", onset == 1200 and 0 <= initial <= restored <= 1
         and 180 <= first - onset <= 1200 and 120 <= second - first <= 900)
    need("positive bounded physical horizon", 0 < horizon <= 5400)
    cuts = [Q(0), onset, first, second, Q(5400)]
    return [{"start_s": str(a), "end_s": str(min(b, horizon)), "capacity_fraction": str(fraction)}
            for a, b, fraction in zip(cuts[:-1], cuts[1:], [Q(1), initial, restored, Q(1)])
            if a < horizon]


def select_inputs(contents, config, population, base):
    """Only original inference fields; no dataset truth file is read."""
    visible = {}
    for row in contents["panels"]:
        if row["event_id"] != config["event_id"]:
            continue
        need("truth-free canonical input fields", set(row) == {
            "event_id", "role", "issue_time_s", "design_id", "observation_panel"} and row["role"] == "tune")
        key = (str(row["issue_time_s"]), row["design_id"])
        need("one panel per declared issue and scheme", key not in visible)
        panel, issue = row["observation_panel"], Q(key[0])
        need("only inference panel fields", set(panel) == {"issue_time_s", "design_id", "report",
             "observations", "phase_history", "known_fixed_timing_plan"})
        need("panel clock and scheme", panel["issue_time_s"] == float(issue) and panel["design_id"] == key[1])
        need("unchanged available incident report", panel["report"] == population["synthetic_report"]
             and Q(panel["report"]["available_at_s"]) <= issue)
        scheduled = [r for r in probability.schedule(population) if Q(str(r["available_at_s"])) <= issue
                     and (key[1] != "BOUNDARY_COUNTS" or r["kind"] == "COUNT_INCREMENT")]
        need("all and only original visible detector fields", len(panel["observations"]) == len(scheduled)
             and all({k: v for k, v in recorded.items() if k != "value"} == expected
                     for recorded, expected in zip(panel["observations"], scheduled)))
        for observation in panel["observations"]:
            need("finite issue-available observation", Q(str(observation["observed_at_s"])) <= issue
                 and Q(str(observation["available_at_s"])) <= issue and math.isfinite(float(observation["value"])))
        expected_phase = finite.phase_panel(base, Q(population["observations"]["start_s"]), issue - 5)
        need("original executed phase history only", panel["phase_history"] == expected_phase)
        signal = base["signals"]
        plan = {"cycle_seconds": signal["cycle_seconds"], "phase_durations_seconds": signal["phase_durations_seconds"],
                "movement_service_factors": signal["movement_service_factors"],
                "offset_seconds": [node["offset_seconds"] for node in base["nodes"][:2]],
                "assumption": "ISSUE_TIME_KNOWN_FIXED_PLAN_ASSUMED_UNCHANGED"}
        need("fixed known plan, not future executed phases", panel["known_fixed_timing_plan"] == plan)
        visible[key] = panel
    need("six unchanged canonical panels", set(visible) == {(t, d) for t in ISSUES for d in DESIGNS})
    for issue in ISSUES:
        first, second = (visible[(issue, design)] for design in DESIGNS)
        need("shared count observations across schemes", first["observations"] == [r for r in second["observations"]
             if r["kind"] == "COUNT_INCREMENT"])
    return visible


def prefix_horizons(visible):
    return {issue: max(Q(str(r["observed_at_s"])) for design in DESIGNS
                      for r in visible[(issue, design)]["observations"]) for issue in ISSUES}


def exact_means(curves, panel, base):
    """Exact passage integrals and footprint means from independent F/G curves."""
    v, w, jam, _capacity, _demand, lengths = physics(base)
    result = []
    for row in panel["observations"]:
        time = Q(str(row["observed_at_s"]))
        if row["kind"] == "COUNT_INCREMENT":
            start = Q(str(row["interval_start_s"]))
            need("positive count interval", 0 <= start < time)
            curve = curves[row["node_index"]]
            result.append(curve.value(time) - curve.value(start))
        else:
            need("registered density observation", row["kind"] == "SPATIAL_MEAN_DENSITY")
            i = row["segment_index"]
            left, right = Q(str(row["left_m"])), Q(str(row["right_m"]))
            need("positive spatial footprint inside segment", 0 <= left < right <= lengths[i])
            values = [reference_count(x, time, curves[i], curves[i + 1], lengths[i], v, w, jam)
                      for x in (left, right)]
            result.append((values[0] - values[1]) / (right - left))
    return result


def compare_curves(full, prefix, horizon, check=lambda: None):
    """Compare all affine pieces, including switches, without trajectory replay."""
    need("all five shared cumulative boundaries", len(full) == len(prefix) == 5)
    checked = 0
    for complete, truncated in zip(full, prefix):
        need("actual prefix/full horizons", truncated.horizon == horizon and complete.horizon >= horizon)
        cuts = sorted({Q(0), horizon, *[t for t in complete.starts if t < horizon], *truncated.starts})
        for time in cuts:
            check()
            need("exact causal cumulative equality", complete.value(time) == truncated.value(time))
        for left, right in zip(cuts[:-1], cuts[1:]):
            check()
            midpoint = (left + right) / 2
            need("exact causal affine-rate equality", complete.rate(midpoint) == truncated.rate(midpoint))
            checked += 1
    return checked


def likelihood_fields(panel, means, population, base):
    sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    value = probability.log_likelihood(panel["observations"], list(map(float, means)), sigma, jam)
    need("finite or hard-zero likelihood, not NaN", math.isfinite(value) or value == -math.inf)
    return value if math.isfinite(value) else None, value == -math.inf


def analyse(full, config, population, base, inference, forward_rows, check=lambda: None, progress=None):
    validate_config(config)
    specs = declared_supplies(config)
    visible = select_inputs(inference, config, population, base)
    horizons = prefix_horizons(visible)
    need("four requested histories completed", full["all_requested_checks_passed"] is True
         and full["new_exact_solution_count"] == 16 and full["new_ctm_solution_count"] == 0 and full["error"] is None)
    need("exactly four descriptors", len(full["supplies"]) == len(specs))
    result = progress if progress is not None else {}
    result.update(physical=[], panels=[], exact_boundary_piece_count=0)
    stream = iter(forward_rows)
    count = 0
    for descriptor, spec in zip(full["supplies"], specs):
        need("original fixed supply descriptor", descriptor["supply_id"] == spec["supply_id"]
             and descriptor["parameters"] == spec["parameters"])
        need("all three prefix descriptors", len(descriptor["prefixes"]) == 3)
        pairs = [(descriptor["full"], None, Q(base["horizon_seconds"]))]
        pairs += [(p, issue, horizons[issue]) for p, issue in zip(descriptor["prefixes"], ISSUES)]
        full_curves = None
        for description, issue, horizon in pairs:
            check()
            entry = next(stream, None)
            need("retained ordered new forward record", entry is not None and entry["forward_id"] == f"F{count:05d}")
            need("descriptor binds actual forward", entry["forward_id"] == description["forward_id"]
                 and entry["supply_id"] == spec["supply_id"] and entry["parameters"] == spec["parameters"]
                 and entry["issue_time_s"] == issue and Q(entry["horizon_s"]) == horizon
                 and Q(description["horizon_s"]) == horizon)
            need("full or causal-prefix record role", entry["kind"] == ("FULL_HORIZON" if issue is None else "CAUSAL_PREFIX"))
            if issue is not None:
                need("prefix descriptor issue", description["issue_time_s"] == issue)
            stages = capacity_stages(spec["parameters"], horizon)
            need("independent clipped capacity history", entry["capacity_stages"] == stages)
            record = entry["record"]
            need("completed bounded new physical record", record["status"] == "SERIAL_BOUNDARIES_CLOSED"
                 and record["error"] is None
                 and record["analytic_event_count"] <= 20000 and record["elapsed_seconds"] <= 15)
            for key in ("status", "error", "elapsed_seconds", "analytic_event_count"):
                need("descriptor matches actual forward " + key, description[key] == record[key])
            altered = deepcopy(base)
            altered["horizon_seconds"] = str(horizon)
            next(a for a in altered["arms"] if a["arm_id"] == "EVENT_INTERNAL_CLOSURE")["capacity_stages"] = stages
            physical = verify_reference_arm(record, altered, "EVENT_INTERNAL_CLOSURE", check)
            need("new interval physics independently passed", physical["summary"]["all_exact_interval_checks_passed"] is True)
            curves = physical["curves"]
            result["physical"].append({"forward_id": entry["forward_id"], "supply_id": spec["supply_id"],
                "kind": entry["kind"], "issue_time_s": issue, "horizon_s": str(horizon), **physical["summary"]})
            if issue is None:
                full_curves = curves
            else:
                result["exact_boundary_piece_count"] += compare_curves(full_curves, curves, horizon, check)
                need("both original schemes per prefix", len(description["panels"]) == 2)
                for row, design in zip(description["panels"], DESIGNS):
                    check()
                    panel = visible[(issue, design)]
                    need("unchanged original panel, no evaluation fields", row["issue_time_s"] == issue
                         and row["design_id"] == design and row["observation_panel"] == panel)
                    first, second = exact_means(full_curves, panel, base), exact_means(curves, panel, base)
                    need("independently projected exact visible means agree", first == second)
                    need("retained exact means match independently evaluated F/G",
                         row["full_means_exact"] == list(map(str, first))
                         and row["prefix_means_exact"] == list(map(str, second)))
                    for kind, means in (("full", first), ("prefix", second)):
                        value, zero = likelihood_fields(panel, means, population, base)
                        equal("independent original working likelihood", row[kind + "_log_likelihood"], value)
                        need("hard zero separate from finite likelihood", row[kind + "_zero_likelihood"] == zero)
                    need("saved comparisons follow independent equality", row["exact_means_equal"] is True
                         and row["original_likelihood_equal"] is True)
                    result["panels"].append({"supply_id": spec["supply_id"], "issue_time_s": issue,
                        "design_id": design, "prefix_horizon_s": str(horizon), "observation_count": len(first),
                        "exact_means_equal": True, "original_likelihood_equal": True,
                        "hard_zero_likelihood": likelihood_fields(panel, first, population, base)[1]})
            count += 1
            result["physical_readout_count"] = count
    need("no undeclared forward records", next(stream, None) is None)
    need("sixteen physical and twenty-four projection comparisons", count == 16 and len(result["panels"]) == 24)
    result.update(all_requested_checks_passed=True, scientific_status="CAUSAL_PREFIX_INDEPENDENT_COMPLETE",
                  all_independent_physical_checks_passed=True, new_ctm_solution_count=0,
                  old_physical_readouts_repeated=False, likelihoods_refitted=False, scores_computed=False)
    return result


def jsonl(path, check):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            check()
            yield json.loads(line)


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("causal-prefix readout requires its admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, readout, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        need("independent causal-prefix 120 s and 512 MiB budget", monotonic() - started <= 120 and peak() <= 512 * 1024)
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        validate_config(config)
        population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
        base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
        need("declared external dataset directory", args.dataset_dir.name == config["dataset_run_id"])
        inference = json.loads((args.dataset_dir / config["input_path"]).read_text(encoding="utf-8"))
        full = json.loads((args.input_dir / "prefix-readout.json").read_text(encoding="utf-8"))
        summary = json.loads((args.input_dir / "prefix-summary.json").read_text(encoding="utf-8"))
        for record in (full, summary):
            need("current source and same allocation", record["source_commit"] == args.source_commit
                 and record["environment"]["analysis_allocation_id"] == args.allocation_id)
            need("actual construction within fixed budget", record["elapsed_seconds"] <= 120 and record["peak_rss_mib"] <= 512)
        for key in ("all_requested_checks_passed", "scientific_status", "error", "new_exact_solution_count", "new_ctm_solution_count"):
            need("construction summary matches retained record " + key, summary[key] == full[key])
        for key in ("base_design_path", "population_design_path", "dataset_run_id", "input_path"):
            need("unchanged input binding " + key, full[key] == config[key])
        analyse(full, config, population, base, inference,
                jsonl(args.input_dir / "forward-records.jsonl", guard), guard, readout)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and readout.get("all_requested_checks_passed") is True
    metadata = {"source_commit": args.source_commit, "environment": finite.environment(args.allocation_id),
                "all_requested_checks_passed": complete, "scientific_status": "CAUSAL_PREFIX_INDEPENDENT_COMPLETE" if complete else "PARTIAL",
                "error": error, "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
                "formal_rplus_result_changed": False, "rw2700_enabled": False, "gp3_pinn_or_real_validation": False}
    if "config" in locals():
        metadata["scope"] = config["scope"]
    finite.write_new(args.output_dir / "independent-readout.json", {**readout, **metadata})
    small = {k: v for k, v in readout.items() if k != "physical"}
    finite.write_new(args.output_dir / "independent-summary.json", {**small, **metadata})
    print(json.dumps({"all_requested_checks_passed": complete, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-dir", "dataset-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
