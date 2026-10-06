#!/usr/bin/env python3
"""Server-only independent early recovery integration of completed evidence.

Old traffic, likelihoods and sampled scores are read, never recalculated.
Restoration probabilities use clipped rectangle areas rather than convolution
positive-part formulas. Local tests use finite artificial distributions only.
"""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import math
import os
from pathlib import Path
import platform
from time import monotonic

from analyze_t1_two_signal_finite_measurement import environment, need, write_new


def equal(name, recorded, expected, tolerance=1e-11):
    if isinstance(expected, dict):
        need(name + " fields", isinstance(recorded, dict) and recorded.keys() == expected.keys())
        for key, value in expected.items():
            equal(name + "." + key, recorded[key], value, tolerance)
    elif isinstance(expected, (list, tuple)):
        need(name + " length", isinstance(recorded, (list, tuple)) and len(recorded) == len(expected))
        for index, value in enumerate(expected):
            equal(name + f"[{index}]", recorded[index], value, tolerance)
    elif isinstance(expected, bool):
        need(name, isinstance(recorded, bool) and recorded is expected)
    elif isinstance(expected, float):
        need(name + " finite arithmetic", isinstance(recorded, (float, int)) and not isinstance(recorded, bool)
             and math.isfinite(recorded) and abs(recorded - expected) <= tolerance)
    else:
        need(name, recorded == expected)


def restoration_probabilities(delta, law):
    """Exact area below D1+D2=delta in the uniform rectangle."""
    delta = Q(delta)
    a, b = map(Q, law["first_delay_s"])
    c, d = map(Q, law["second_delay_s"])
    need("positive independent restoration intervals", a < b and c < d)
    first = max(Q(0), min(delta, b) - a) / (b - a)
    cuts = sorted({a, b, *(point for point in (delta - c, delta - d) if a < point < b)})
    height = lambda point: max(Q(0), min(d - c, delta - point - c))
    area = sum(((right - left) * (height(left) + height(right)) / 2
                for left, right in zip(cuts[:-1], cuts[1:])), Q(0))
    full = area / ((b - a) * (d - c))
    need("ordered restoration probabilities", 0 <= full <= first <= 1)
    return Q(1) - first, first - full, full


class MarginalCDF:
    """Atoms plus finite uniform intervals with exact input proportions."""
    def __init__(self, initial_losses, weights, restoration_weights):
        need("parallel nonempty loss and weight arrays", len(initial_losses) == len(weights) and bool(weights))
        masses = [Q.from_float(value) if isinstance(value, float) else Q(value) for value in weights]
        need("finite nonnegative probability weights", all(mass >= 0 for mass in masses) and sum(masses) > 0)
        total, grouped = sum(masses), {}
        for loss, mass in zip(initial_losses, masses):
            loss = Q(loss)
            need("physical initial loss", 0 <= loss <= 1)
            grouped[loss] = grouped.get(loss, Q(0)) + mass / total
        pending, intermediate, complete = map(Q, restoration_weights)
        need("unit restoration mixture", min(pending, intermediate, complete) >= 0
             and pending + intermediate + complete == 1)
        self.atoms, self.uniforms = {}, []
        for loss, mass in grouped.items():
            if loss == 0:
                self.atoms[Q(0)] = self.atoms.get(Q(0), Q(0)) + mass
            else:
                self.atoms[Q(0)] = self.atoms.get(Q(0), Q(0)) + mass * complete
                self.atoms[loss] = self.atoms.get(loss, Q(0)) + mass * pending
                if mass * intermediate:
                    self.uniforms.append((loss, mass * intermediate / loss))
        self.points = sorted({Q(0), Q(1), *self.atoms, *(loss for loss, _density in self.uniforms)})

    def trace(self, point, side):
        point = Q(point)
        atom_mass = sum((mass for value, mass in self.atoms.items()
                         if value < point or side == "right" and value == point), Q(0))
        return atom_mass + sum((density * max(Q(0), min(point, loss))
                               for loss, density in self.uniforms), Q(0))

    def quantile(self, probability):
        probability = Q(probability)
        need("interior quantile probability", 0 < probability < 1)
        if self.trace(self.points[0], "right") >= probability:
            return self.points[0]
        for left, right in zip(self.points[:-1], self.points[1:]):
            lower, upper = self.trace(left, "right"), self.trace(right, "left")
            if upper >= probability and upper > lower:
                return left + (right - left) * (probability - lower) / (upper - lower)
            if self.trace(right, "right") >= probability:
                return right
        raise ArithmeticError("unit CDF did not reach the requested quantile")

    def crps(self, truth):
        truth = Q(truth)
        need("physical future loss truth", 0 <= truth <= 1)
        cuts = sorted({*self.points, truth})
        score = Q(0)
        for left, right in zip(cuts[:-1], cuts[1:]):
            observed_step = Q(int(left >= truth))
            lower = self.trace(left, "right") - observed_step
            upper = self.trace(right, "left") - observed_step
            score += (right - left) * (lower * lower + lower * upper + upper * upper) / 3
        return score

    def mean(self):
        return sum((point * mass for point, mass in self.atoms.items()), Q(0)) + sum(
            (density * loss * loss / 2 for loss, density in self.uniforms), Q(0))


def integrated_score(losses, weights, truth, config):
    need("three existing future loss truths", len(truth) == len(config["future_times_s"]) == 3)
    rows = []
    for time, actual in zip(config["future_times_s"], truth):
        distribution = MarginalCDF(losses, weights, restoration_probabilities(Q(time) - Q(config["onset_s"]), config["restoration_law"]))
        actual_q = Q.from_float(float(actual))
        bounds = [distribution.quantile(level) for level in config["comparison"]["quantile_probabilities"]]
        rows.append({"crps": float(distribution.crps(actual_q)), "central_95_interval": list(map(float, bounds)),
                     "truth_in_interval": bool(bounds[0] <= actual_q <= bounds[1]), "predictive_mean": float(distribution.mean())})
    return {"targets": rows, "mean_crps": math.fsum(row["crps"] for row in rows) / len(rows)}


def expected_rows(origin, config, check=lambda: None):
    need("only early causal issue selected", Q(config["issue_time_s"]) == 1270
         and Q(config["issue_time_s"]) < Q(config["earliest_first_restoration_s"]))
    candidates = origin["candidates"]
    need("unchanged initial-capacity particle order", len(candidates) == config["origin"]["prior_particle_count"] == 32
         and [candidate["candidate_id"] for candidate in candidates] == [f"P_{index:02d}" for index in range(32)])
    losses = [str(1 - Q(candidate["parameters"]["a0"])) for candidate in candidates]
    order = [(event, design) for event in config["origin"]["development_events"] for design in config["observation_designs"]]
    existing = [row for row in origin["results"] if row["issue_time_s"] == config["issue_time_s"]]
    need("eight completed early panels", len(existing) == len(order) == 8)
    rows = []
    for old, (event, design) in zip(existing, order):
        check()
        need("fixed early panel order", old["development_event_id"] == event and old["design_id"] == design)
        need("completed weights bind the same particle order", old["posterior"]["candidate_ids"] == [c["candidate_id"] for c in candidates])
        results, unchanged = {}, {}
        for model, score_key, weight_key in (("prior", "prior_score", "prior_weights"),
                                             ("conditioned", "posterior_score", "posterior_weights")):
            weights, score = old["posterior"][weight_key], old[score_key]
            if weights is None:
                need("missing conditioned score retained", model == "conditioned" and score is None)
                results[model], unchanged[model] = None, None
                continue
            recovery = integrated_score(losses, weights, old["evaluation_truth"]["recovery"], config)
            unchanged[model] = {component: score["component_scores"][component]["mean_crps"] for component in ("state", "severity")}
            results[model] = {"sampled_recovery_score": score["component_scores"]["recovery"],
                              "integrated_recovery_score": recovery, "sampled_composite_crps": score["three_component_crps"],
                              "integrated_composite_crps": (unchanged[model]["state"] + unchanged[model]["severity"] + recovery["mean_crps"]) / 3}
        rows.append({"development_event_id": event, "issue_time_s": config["issue_time_s"], "design_id": design,
                     "observation_count": len(old["observation_panel"]["observations"]),
                     "effective_support": old["posterior"]["effective_support"], **results,
                     "unchanged_component_scores": unchanged})
    return losses, rows


AGGREGATE_FIELDS = ("sampled_mean_recovery_crps", "integrated_mean_recovery_crps",
                    "sampled_mean_composite_crps", "integrated_mean_composite_crps")


def aggregation(rows, config):
    result = {}
    for model in ("prior", "conditioned"):
        events = []
        for event in config["origin"]["development_events"]:
            selected = [row[model] for row in rows if row["development_event_id"] == event]
            complete = len(selected) == len(config["observation_designs"]) == 2 and all(row is not None for row in selected)
            values = [math.fsum(row[variant + "_recovery_score"]["mean_crps"] for row in selected) / 2 if complete else None
                      for variant in ("sampled", "integrated")]
            values += [math.fsum(row[variant + "_composite_crps"] for row in selected) / 2 if complete else None
                       for variant in ("sampled", "integrated")]
            events.append({"development_event_id": event, "status": "EVALUABLE" if complete else "NOT_EVALUABLE",
                           **dict(zip(AGGREGATE_FIELDS, values))})
        complete = all(event[AGGREGATE_FIELDS[0]] is not None for event in events)
        result[model] = {"status": "EVALUABLE" if complete else "NOT_EVALUABLE", "events": events,
                         **{field: math.fsum(event[field] for event in events) / len(events) if complete else None for field in AGGREGATE_FIELDS}}
    return result


def analyse(origin, readout, config, check=lambda: None):
    losses, rows = expected_rows(origin, config, check)
    tolerance = config["comparison"]["comparison_absolute_tolerance"]
    equal("unchanged exact initial losses", readout["initial_loss_values"], losses, tolerance)
    equal("independent integrated rows and unchanged sampled values", readout["rows"], rows, tolerance)
    aggregate = aggregation(rows, config)
    equal("event-first comparison aggregation", readout["aggregation"], aggregate, tolerance)
    return {"rows": rows, "aggregation": aggregate, "all_requested_checks_passed": True}


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("recovery integration readout requires its admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, output, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        need("independent integration 60 s and 512 MiB budget", monotonic() - started <= 60 and peak() <= 512 * 1024)
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        budget = config["budget"]
        need("fixed integration budget and no new traffic", budget["maximum_independent_readout_wall_seconds_total"] == 60
             and budget["maximum_peak_rss_mib"] == 512 and budget["threads"] == 1
             and budget["maximum_new_continuous_solutions"] == budget["maximum_new_ctm_solutions"] == 0)
        need("fixed completed origin directory", args.origin_run_dir.resolve() == Path(config["origin"]["run_dir"]).resolve())
        paths = {"host": args.origin_run_dir / "host-completion.json",
                 "old_independent": args.origin_run_dir / "independent-analysis/independent-summary.json",
                 "old_summary": args.origin_run_dir / "measurement-results/measurement-summary.json",
                 "old_readout": args.origin_run_dir / "measurement-results/measurement-readout.json",
                 "new_summary": args.input_dir / "recovery-summary.json", "new_readout": args.input_dir / "recovery-readout.json"}
        guard()
        need("bounded server source records", sum(path.stat().st_size for path in paths.values()) <= budget["maximum_source_bytes"])
        records = {key: json.loads(path.read_text(encoding="utf-8")) for key, path in paths.items()}
        commit, host = config["origin"]["source_commit"], records["host"]
        need("actual completed origin retained", host["status"] == "COMPLETED" and host["source"]["commit"] == commit
             and host["actual_child_exit_code"] == host["actual_independent_exit_code"] == 0)
        for key in ("old_independent", "old_summary", "old_readout"):
            need("completed origin " + key, records[key]["source_commit"] == commit and records[key]["error"] is None
                 and records[key]["all_requested_checks_passed"] is True)
        for key in ("new_summary", "new_readout"):
            record = records[key]
            need("current completed integration " + key, record["source_commit"] == args.source_commit
                 and record["environment"]["measurement_allocation_id"] == args.allocation_id
                 and record["error"] is None and record["all_requested_checks_passed"] is True
                 and record["new_exact_solution_count"] == record["new_ctm_solution_count"] == 0
                 and record["elapsed_seconds"] <= 60 and record["peak_rss_mib"] <= 512)
        output = analyse(records["old_readout"], records["new_readout"], config, guard)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and output.get("all_requested_checks_passed") is True
    metadata = {"source_commit": args.source_commit, "environment": environment(args.allocation_id), "error": error,
                "all_requested_checks_passed": complete, "elapsed_seconds": monotonic() - started,
                "peak_rss_mib": peak() / 1024, "scope": "T1_EARLY_RECOVERY_MARGINALIZATION_DEVELOPMENT_ONLY",
                "new_exact_solution_count": 0, "new_ctm_solution_count": 0,
                "scientific_status": "EARLY_IDEAL_RECOVERY_MARGINALIZATION_DEVELOPMENT_COMPLETED" if complete else "PARTIAL",
                "old_traffic_likelihood_and_sampled_scores_recalculated": False, "gp3_pinn_or_real_validation": False}
    scientific = {"rows": output.get("rows", []), "aggregation": output.get("aggregation"),
                  "future_times_s": ["2250", "2450", "2650"], "units": "dimensionless capacity-loss fractions and CRPS",
                  "restoration_distribution": "ideal continuous uniform law conditional on the completed initial-capacity approximation",
                  "evaluation_population": "four already used development histories sampled using U53 numerical-grid uniforms"}
    documents = {"independent-readout.json": {**output, **metadata}, "independent-summary.json": {**output, **metadata},
                 "source-data.json": scientific}
    need("small independent record package", sum(len(json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8"))
         for doc in documents.values()) <= 262144)
    for filename, document in documents.items():
        write_new(args.output_dir / filename, document)
    print(json.dumps({"all_requested_checks_passed": complete, "row_count": len(output.get("rows", [])), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "origin-run-dir", "input-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
