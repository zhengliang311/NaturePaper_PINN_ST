#!/usr/bin/env python3
"""Independent whole-event inventory-envelope evaluation; no traffic solver.

Inference certificates are checked before opening the separate physical record.
Artificial tests replace physical readouts; actual evidence requires a server.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

import numpy as np

import analyze_t1_independent_supply_probability as probability
import analyze_t1_lagged_density_bounds as density
from analyze_t1_cumulative_count_envelope import projection_readout
from analyze_t1_two_signal_supply_loss_reference import verify_reference_arm
from cascade_pinn.observations.cumulative_count_envelope_check import check_graph, check_solution

ROOT = Path(__file__).resolve().parents[1]
ISSUES = ("1270", "1470", "2170")
METHODS = ("STORAGE", "CAUSAL_COUNTS", "CAUSAL_COUNTS_PLUS_DENSITY")
ROLE = "independent_inventory_evaluation"
STORAGE = Q(75, 2)
DESIGNS = ("BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES")
SCOPE = "FIRST_PAPER_INDEPENDENT_INVENTORY_OUTER_EVALUATION"
need, finite = probability.need, probability.finite


def exact(name, actual, expected):
    need(name, actual == expected)


def validate_config(config):
    exact("scope", config["scope"], SCOPE)
    sampling = config["sampling"]
    for key, value in (("event_count", 256), ("event_id_prefix", "OUTER"), ("role", ROLE),
                       ("event_seed", 624101), ("observation_seed", 624201)):
        exact("fixed sampling " + key, sampling[key], value)
    exact("fixed issue times", config["issue_times_s"], list(ISSUES))
    exact("fixed methods", config["methods"], list(METHODS))
    for key, value in (("maximum_independent_wall_seconds_per_event", 90),
                       ("maximum_peak_rss_mib", 512), ("threads", 1),
                       ("maximum_graphs_per_event", 3), ("maximum_vertices_per_graph", 3000),
                       ("maximum_edges_per_graph", 30000)):
        exact("fixed budget " + key, config["budget"][key], value)
    confidence = config["confidence"]
    for key, value in (("poisson_tail_exponent", 8), ("unique_count_records", 51),
                       ("pooled_count_quantities", 9), ("selected_density_records", 6),
                       ("density_sigma_veh_per_m", "1/200"), ("density_radius_veh_per_m", "1/50"),
                       ("outward_conversion_padding", "1/1099511627776")):
        exact("fixed confidence family " + key, confidence[key], value)
    need("no fitting calibration actions or reused Q3 events",
         config["evaluation"]["fit_or_calibration"] is False
         and config["evaluation"]["action_selection"] is False
         and sampling["old_train_tune_events_reused"] is False
         and sampling["q3_reuse_allowed"] is False)
    exact("unidentified supply range", config["evaluation"]["supply_loss_output"], ["0", "1"])


def identity(index):
    need("one preassigned event index", type(index) is int and 0 <= index < 256)
    return {"event_id": f"OUTER_{index:04d}", "event_index": index, "role": ROLE}


def specification(index, population, horizon):
    """Replay the declared event seed and five U53 draws, without its sampler."""
    info = identity(index)
    domain = population["population"]
    rng = np.random.default_rng(np.random.SeedSequence([624101, index]))
    uniform = lambda: Q.from_float(float(rng.random()))
    atom = uniform() < Q(domain["initial_zero_probability"])
    initial = Q(0) if atom else uniform()
    d1, d2 = map(lambda xs: list(map(Q, xs)),
                 (domain["first_recovery_delay_s"], domain["second_recovery_delay_s"]))
    first = Q(domain["onset_s"]) + d1[0] + (d1[1] - d1[0]) * uniform()
    restored = initial + (1 - initial) * uniform()
    second = first + d2[0] + (d2[1] - d2[0]) * uniform()
    parameters = {"onset_s": domain["onset_s"], "t1_s": str(first), "t2_s": str(second),
                  "a0": str(initial), "a1": str(restored), "initial_zero_atom": atom,
                  "sampling_rule": "U53_UNIT_UNIFORMS_EXACT_AFFINE_FRACTIONS"}
    cuts = ["0", domain["onset_s"], str(first), str(second), str(horizon)]
    stages = [{"start_s": a, "end_s": b, "capacity_fraction": fraction}
              for a, b, fraction in zip(cuts[:-1], cuts[1:], ["1", str(initial), str(restored), "1"])]
    return {"candidate_id": info["event_id"], "role": ROLE,
            "parameters": parameters, "capacity_stages": stages}


def check_identity(record, index):
    for key, value in identity(index).items():
        exact("event identity " + key, record[key], value)


def check_metadata(record, source, allocation, wall_limit):
    exact("current source", record["source_commit"], source)
    exact("current scope", record["scope"], SCOPE)
    exact("current allocation", record["environment"]["measurement_allocation_id"], allocation)
    need("completed bounded predecessor", record["all_requested_checks_passed"] is True
         and record["error"] is None and 0 <= record["elapsed_seconds"] <= wall_limit
         and 0 <= record["peak_rss_mib"] <= 512)


def verify_inference(readout, inputs, config, base, index, guard=lambda: None):
    """Only observations and retained arithmetic certificates are read here."""
    validate_config(config)
    check_identity(readout, index)
    need("inference completed without labels", readout["all_requested_checks_passed"] is True
         and readout["error"] is None and readout["evaluation_labels_read"] is False)
    exact("inference document has no sibling truth", set(inputs), {"panels"})
    panels = inputs["panels"]
    need("six complete issue and scheme panels", len(panels) == 6)
    by_key = {}
    for wrapper in panels:
        guard()
        exact("truth-free input wrapper fields", set(wrapper),
              {"event_id", "event_index", "role", "issue_time_s", "design_id", "observation_panel"})
        check_identity(wrapper, index)
        key = (str(wrapper["issue_time_s"]), wrapper["design_id"])
        need("unique fixed issue and scheme", key in {(t, d) for t in ISSUES for d in DESIGNS}
             and key not in by_key)
        panel = wrapper["observation_panel"]
        exact("truth-free observation fields", set(panel),
              {"issue_time_s", "design_id", "report", "observations", "phase_history", "known_fixed_timing_plan"})
        exact("same input issue", Q(str(panel["issue_time_s"])), Q(key[0]))
        exact("same input scheme", panel["design_id"], key[1])
        need("only available observations and phases", all(Q(str(row["available_at_s"])) <= Q(key[0])
             and (row.get("revised_at_s") is None or Q(str(row["revised_at_s"])) <= Q(key[0]))
             for row in panel["observations"] + panel["phase_history"]))
        by_key[key] = panel
    results = readout["results"]
    exact("three ordered results", [r["issue_time_s"] for r in results], list(ISSUES))
    prepared, unique_counts = [], set()
    for item in results:
        guard()
        issue = item["issue_time_s"]
        counts, combined = by_key[issue, DESIGNS[0]], by_key[issue, DESIGNS[1]]
        exact("count inference input", item["count_panel"], counts)
        exact("density inference input", item["combined_panel"], combined)
        projected = {**combined, "design_id": DESIGNS[0], "observations":
                     [r for r in combined["observations"] if r["kind"] == "COUNT_INCREMENT"]}
        exact("shared count information", projected, counts)
        for row in counts["observations"]:
            unique_counts.add((row["channel_id"], row["interval_start_s"], row["observed_at_s"]))
        graph, solution = item["graph"], item["graph_solution"]
        need("bounded graph", len(graph["vertices"]) <= 3000 and len(graph["edges"]) <= 30000)
        graph_check = check_graph(base, counts, graph, True)
        certificate = check_solution(graph, solution)
        chosen, transports = [], []
        for zone, clock in zip(density.ZONES, density.CLOCKS[ISSUES.index(issue)]):
            eligible = [r for r in combined["observations"] if r["channel_id"] == zone[0]
                        and Q(str(r["available_at_s"])) <= Q(issue)]
            need("available predefined density channel", bool(eligible))
            latest = max(Q(str(r["observed_at_s"])) for r in eligible)
            selected = [r for r in eligible if Q(str(r["observed_at_s"])) == latest]
            need("exact latest-visible density clock", latest == clock and len(selected) == 1)
            chosen.append(selected[0])
            transports.append(density.expected_transport(selected[0], issue, zone))
        exact("density selected by clocks", item["selected_density_observations"], chosen)
        exact("independent density transport", item["transported_density_bounds"], transports)
        intervals = solution.get("inventory_intervals_veh") if solution["status"] == "FEASIBLE" else None
        combined_intervals = None
        if intervals is not None:
            combined_intervals = [list(map(Q, pair)) for pair in intervals]
            for transport in transports:
                road = transport["road_index"]
                lo, hi = map(Q, transport["inventory_interval_veh"])
                combined_intervals[road] = [max(combined_intervals[road][0], lo),
                                            min(combined_intervals[road][1], hi)]
            if any(lo > hi for lo, hi in combined_intervals):
                combined_intervals = None
        expected = ([["0", str(STORAGE)]] * 3, intervals,
                    [list(map(str, pair)) for pair in combined_intervals] if combined_intervals is not None else None)
        exact("three fixed methods", [m["method_id"] for m in item["methods"]], list(METHODS))
        for method, limits in zip(item["methods"], expected):
            exact("method status", method["status"], "FEASIBLE" if limits is not None else "INFEASIBLE")
            exact("method intervals", method["inventory_intervals_veh"], limits)
            exact("unidentified severity", method["severity_interval"], ["0", "1"])
            exact("unidentified future recovery", method["future_recovery_intervals"], [["0", "1"]] * 3)
        prepared.append({"issue_time_s": issue, "graph": graph, "count_panel": counts,
                         "graph_check": graph_check, "certificate": certificate,
                         "selected": chosen, "transports": transports, "methods": item["methods"]})
    exact("fixed unique count family", len(unique_counts), 51)
    return prepared


def verify_generation(original, inputs, population, base, index, guard=lambda: None):
    """New physical and stochastic replay after inference is fully checked."""
    check_identity(original, index)
    event = original["event"]
    spec = specification(index, population, base["horizon_seconds"])
    for key, value in spec.items():
        exact("independent event draw " + key, event[key], value)
    need("bounded new continuous solution", event["new_exact_solution"] is True
         and event["analytic_event_count"] <= 20000 and event["elapsed_seconds"] <= 15)
    altered = deepcopy(base)
    next(a for a in altered["arms"] if a["arm_id"] == "EVENT_INTERNAL_CLOSURE")["capacity_stages"] = spec["capacity_stages"]
    report = verify_reference_arm(event, altered, "EVENT_INTERNAL_CLOSURE", guard)
    need("independent new physics", report["summary"]["all_exact_interval_checks_passed"] is True)
    rng = np.random.default_rng(np.random.SeedSequence([624201, index]))
    sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    stream, means = [], []
    for row in probability.schedule(population):
        guard()
        mean = finite.predict(report["curves"], row, base)
        value = int(rng.poisson(mean)) if row["kind"] == "COUNT_INCREMENT" else probability.sample_density(rng, mean, sigma, jam)
        stream.append({**row, "value": value})
        means.append(mean)
    exact("independent event observation stream", original["observation_stream"], stream)
    exact("evaluation-only observation means", original["evaluation_observation_means"], means)
    expected = []
    for issue in ISSUES:
        for design in DESIGNS:
            expected.append({**identity(index), "issue_time_s": issue, "design_id": design,
                             "observation_panel": probability.panel(stream, population, issue, design, base)})
    exact("ordered independent inference-only panels", inputs["panels"], expected)
    return report


def event_metrics(rows):
    metrics = {}
    for method in METHODS:
        selected = [r for r in rows if r["method_id"] == method]
        need("complete scientific target identities", len(selected) == 9
             and {(r["issue_time_s"], r["road"]) for r in selected}
             == {(t, road) for t in ISSUES for road in ("R1", "R2", "R3")})
        finite_rows = [r for r in selected if r["status"] == "FEASIBLE"]
        widths = [Q(r["width_fraction_of_storage_exact"]) for r in finite_rows]
        total = sum(widths, Q(0))
        metrics[method] = {"simultaneous_all_nine_contained": all(r["reference_contained"] for r in selected),
            "empty_issue_count": len({r["issue_time_s"] for r in selected if r["status"] == "EMPTY"}),
            "nonempty_target_count": len(finite_rows), "target_count": 9,
            "full_storage_target_count": sum(r["full_storage"] is True for r in selected),
            "mean_normalized_width_all_nine": float(total / 9) if len(widths) == 9 else None,
            "mean_normalized_width_all_nine_exact": str(total / 9) if len(widths) == 9 else None,
            "conditional_mean_normalized_width": float(total / len(widths)) if widths else None,
            "conditional_mean_normalized_width_exact": str(total / len(widths)) if widths else None}
    paired = []
    for first, second in ((METHODS[0], METHODS[1]), (METHODS[1], METHODS[2]), (METHODS[0], METHODS[2])):
        a, b = metrics[first]["mean_normalized_width_all_nine_exact"], metrics[second]["mean_normalized_width_all_nine_exact"]
        difference = Q(a) - Q(b) if a is not None and b is not None else None
        need("nonempty paired ranges remain nested", difference is None or difference >= 0)
        paired.append({"first_method": first, "second_method": second, "eligible": difference is not None,
                       "event_mean_normalized_width_reduction": float(difference) if difference is not None else None,
                       "event_mean_normalized_width_reduction_exact": str(difference) if difference is not None else None})
    return metrics, paired


def evaluate(original, prepared, index, guard=lambda: None):
    """Project independently valid new curves, keeping statistical misses legal."""
    value = density.curve_values(original["event"]["boundaries"])
    stream, means = original["observation_stream"], original["evaluation_observation_means"]
    rows, projections, density_rows = [], [], []
    for item in prepared:
        guard()
        issue = item["issue_time_s"]
        projected = projection_readout(item["graph"], item["count_panel"], value)
        current = list(map(Q, projected["inventory_truth_veh"]))
        projections.append({"issue_time_s": issue, **projected})
        local_contains = True
        for selected, zone, transported in zip(item["selected"], density.ZONES, item["transports"]):
            guard()
            matches = [j for j, row in enumerate(stream) if row == selected]
            need("density record matches unique event stream", len(matches) == 1)
            mu = density.zone_density(value, selected)
            sampled = density.exact(means[matches[0]])
            need("density conversion within original allowance", 0 <= mu <= density.JAM
                 and abs(mu - sampled) <= density.PADDING)
            exact_bound, _ = density.interval_from_density(mu, mu, density.exact(selected["observed_at_s"]), Q(issue), zone)
            need("physical density transport contains exact inventory", exact_bound[0] <= current[zone[1]] <= exact_bound[1])
            lo, hi = map(Q, transported["density_interval"])
            included = lo <= mu <= hi
            local_contains &= included
            if included:
                lower, upper = map(Q, transported["inventory_interval_veh"])
                need("covered density interval contains physical inventory", lower <= current[zone[1]] <= upper)
            density_rows.append({"issue_time_s": issue, "channel_id": zone[0],
                "exact_density_veh_per_m": str(mu), "sampled_location_veh_per_m": str(sampled),
                "density_contained": included, "exact_transport_valid": True})
        for method in item["methods"]:
            intervals = method["inventory_intervals_veh"]
            if method["method_id"] == "CAUSAL_COUNTS" and projected["all_mean_intervals_contain_truth"]:
                need("covered count family cannot yield empty or false inventory range", intervals is not None
                     and all(Q(lo) <= actual <= Q(hi) for (lo, hi), actual in zip(intervals, current)))
            if method["method_id"] == "CAUSAL_COUNTS_PLUS_DENSITY" and projected["all_mean_intervals_contain_truth"] and local_contains:
                need("covered joint observation family contains inventories", intervals is not None
                     and all(Q(lo) <= actual <= Q(hi) for (lo, hi), actual in zip(intervals, current)))
            for road, actual in enumerate(current):
                need("actual inventory in physical storage", 0 <= actual <= STORAGE)
                bounds = list(map(Q, intervals[road])) if intervals is not None else None
                if bounds is not None:
                    need("nonempty bounds inside storage", 0 <= bounds[0] <= bounds[1] <= STORAGE)
                width = (bounds[1] - bounds[0]) / STORAGE if bounds is not None else None
                rows.append({**identity(index), "method_id": method["method_id"], "issue_time_s": issue,
                    "road": f"R{road+1}", "status": "FEASIBLE" if bounds is not None else "EMPTY",
                    "lower_exact": str(bounds[0]) if bounds is not None else None,
                    "upper_exact": str(bounds[1]) if bounds is not None else None,
                    "lower_vehicles": float(bounds[0]) if bounds is not None else None,
                    "upper_vehicles": float(bounds[1]) if bounds is not None else None,
                    "reference_inventory_exact": str(actual), "reference_inventory_vehicles": float(actual),
                    "reference_contained": bounds is not None and bounds[0] <= actual <= bounds[1],
                    "width_fraction_of_storage_exact": str(width) if width is not None else None,
                    "width_fraction_of_storage": float(width) if width is not None else None,
                    "full_storage": bounds == [Q(0), STORAGE] if bounds is not None else None})
    metrics, paired = event_metrics(rows)
    return {"rows": rows, "event_metrics": metrics, "paired_width_reduction": paired,
            "count_projection_checks": projections, "density_projection_checks": density_rows,
            "observation_family_contains_means": all(p["all_mean_intervals_contain_truth"] for p in projections)
                and all(r["density_contained"] for r in density_rows)}


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("independent inventory evaluation requires its admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, readout, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        need("independent 90 s and 512 MiB budget", monotonic() - start <= 90 and peak() <= 512)
    def load(path):
        guard()
        return json.loads(path.read_text(encoding="utf-8"))
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = load(args.config)
        validate_config(config)
        population = load(ROOT / config["population_design_path"])
        base = load(ROOT / config["base_design_path"])
        inputs = load(args.generation_dir / "inference-inputs.json")
        inferred = load(args.inference_dir / "envelope-readout.json")
        inference_summary = load(args.inference_dir / "inference-summary.json")
        for document in (inferred, inference_summary):
            check_identity(document, args.event_index)
            check_metadata(document, args.source_commit, args.allocation_id, 60)
        prepared = verify_inference(inferred, inputs, config, base, args.event_index, guard)
        readout["inference_certificate_checks_completed"] = True
        readout["inference_certificate_checks"] = [
            {"issue_time_s": row["issue_time_s"], "graph_check": row["graph_check"],
             "solution_certificate": row["certificate"]} for row in prepared]
        # No generation truth, mean, supply draw or curve has been opened above.
        original = load(args.generation_dir / "event-record.json")
        generation_summary = load(args.generation_dir / "generation-summary.json")
        for document in (original, generation_summary):
            check_identity(document, args.event_index)
            check_metadata(document, args.source_commit, args.allocation_id, 30)
        physical = verify_generation(original, inputs, population, base, args.event_index, guard)
        readout["physical_readout"] = physical["summary"]
        readout.update(evaluate(original, prepared, args.event_index, guard))
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and len(readout.get("rows", [])) == 27
    metadata = {**identity(args.event_index), "source_commit": args.source_commit, "scope": SCOPE,
        "environment": finite.environment(args.allocation_id), "error": error,
        "all_requested_checks_passed": complete, "all_independent_physical_checks_passed": complete,
        "status": "COMPLETE" if complete else "NOT_EVALUABLE",
        "elapsed_seconds": monotonic() - start, "peak_rss_mib": peak(),
        "new_traffic_solutions": 0, "fit_or_calibration": False, "action_selection": False,
        "current_supply_loss_interval": ["0", "1"], "future_recovery_intervals": [["0", "1"]] * 3,
        "joint_history_or_control_guarantee": False}
    full = {**readout, **metadata}
    finite.write_new(args.output_dir / "independent-readout.json", full)
    scientific = {**metadata, **{k: readout[k] for k in ("rows", "event_metrics", "paired_width_reduction") if k in readout}}
    finite.write_new(args.output_dir / "scientific-event.json", scientific)
    small = {**scientific, "physical_readout_count": int("physical_readout" in readout),
             "inference_certificate_checks_completed": readout.get("inference_certificate_checks_completed", False),
             "observation_family_contains_means": readout.get("observation_family_contains_means")}
    finite.write_new(args.output_dir / "independent-summary.json", small)
    print(json.dumps({"event_id": metadata["event_id"], "status": metadata["status"], "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "generation-dir", "inference-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--event-index", type=int, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
