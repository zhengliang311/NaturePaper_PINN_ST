#!/usr/bin/env python3
"""Independent server readout of the bounded model-matched probability pilot.

No traffic constructor, new event sampler or probability estimator is imported.
Local tests exercise hand-set arithmetic and stubbed records only.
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
from statistics import NormalDist
from time import monotonic

import numpy as np

import analyze_t1_two_signal_finite_measurement as finite
from analyze_t1_two_signal_supply_loss_reference import verify_reference_arm

ROOT = Path(__file__).resolve().parents[1]
need, equal = finite.need, finite.equal


def specifications(config, horizon):
    """Independent replay of U53 draws and exact affine supply parameters."""
    result = []
    sampling, population = config["sampling"], config["population"]
    for role, prefix, seed, count in (
        ("PRIOR_PARTICLE", "P", sampling["prior_seed"], sampling["prior_particle_count"]),
        ("DEV_TRUTH", "DEV", sampling["development_seed"], sampling["development_event_count"]),
    ):
        rng = np.random.default_rng(seed)
        uniform = lambda: Q.from_float(float(rng.random()))
        for index in range(count):
            atom = uniform() < Q(population["initial_zero_probability"])
            initial = Q(0) if atom else uniform()
            d1, d2 = list(map(Q, population["first_recovery_delay_s"])), list(map(Q, population["second_recovery_delay_s"]))
            first = Q(population["onset_s"]) + d1[0] + (d1[1] - d1[0]) * uniform()
            restored = initial + (1 - initial) * uniform()
            second = first + d2[0] + (d2[1] - d2[0]) * uniform()
            parameters = {"onset_s": population["onset_s"], "t1_s": str(first), "t2_s": str(second),
                          "a0": str(initial), "a1": str(restored), "initial_zero_atom": atom,
                          "sampling_rule": "U53_UNIT_UNIFORMS_EXACT_AFFINE_FRACTIONS"}
            edges = ["0", population["onset_s"], str(first), str(second), str(horizon)]
            stages = [{"start_s": a, "end_s": b, "capacity_fraction": fraction}
                      for a, b, fraction in zip(edges[:-1], edges[1:], ["1", str(initial), str(restored), "1"])]
            result.append({"candidate_id": f"{prefix}_{index:02d}", "role": role,
                           "parameters": parameters, "capacity_stages": stages})
    return result


def schedule(config):
    settings, rows = config["observations"], []
    step, time = Q(settings["interval_s"]), Q(settings["first_interval_end_s"])
    maximum, index = max(map(Q, config["issue_times_s"])), 0
    channels = [(row, "COUNT_INCREMENT") for row in settings["counts"]]
    channels += [(row, "SPATIAL_MEAN_DENSITY") for row in settings["densities"]]
    while time <= maximum:
        for channel, kind in channels:
            available = time + Q(channel["available_delay_s"])
            if index % settings["temporal_retention_every_n"] != channel["retain_remainder"] or available > maximum:
                continue
            row = {"channel_id": channel["id"], "kind": kind, "observed_at_s": float(time),
                   "available_at_s": float(available), "revised_at_s": None}
            if kind == "COUNT_INCREMENT":
                row.update(node_index=channel["node_index"], interval_start_s=float(time - step),
                           sampling_model="POISSON_INTERVAL_EXPECTED_PASSAGE")
            else:
                row.update(segment_index=channel["segment_index"], left_m=float(Q(channel["left_m"])),
                           right_m=float(Q(channel["right_m"])), sampling_model="TRUNCATED_NORMAL")
            rows.append(row)
        time += step
        index += 1
    return rows


def sample_density(rng, mean, sigma, jam):
    """Replay the specified finite inverse-CDF rule, without calling its code."""
    scale = math.sqrt(2) * sigma
    lower_tail = math.erfc(mean / scale) / 2
    upper_tail = math.erfc((jam - mean) / scale) / 2
    mass = 1 - lower_tail - upper_tail
    for _ in range(16):
        u = float(rng.random())
        left, right = lower_tail + u * mass, upper_tail + (1 - u) * mass
        probability = min(left, right)
        if probability <= 0:
            continue
        quantile = NormalDist().inv_cdf(probability)
        value = mean + sigma * (quantile if left <= right else -quantile)
        if 0 <= value <= jam:
            return value
    raise ArithmeticError("independent truncated-density endpoint redraw limit reached")


def panel(stream, config, issue, design, base):
    available = [row for row in stream if row["available_at_s"] <= float(Q(issue))
                 and (design != "BOUNDARY_COUNTS" or row["kind"] == "COUNT_INCREMENT")]
    signal = base["signals"]
    return {"issue_time_s": float(Q(issue)), "design_id": design, "report": dict(config["synthetic_report"]),
            "observations": available,
            "phase_history": finite.phase_panel(base, Q(config["observations"]["start_s"]), Q(issue) - 5),
            "known_fixed_timing_plan": {"cycle_seconds": signal["cycle_seconds"],
                "phase_durations_seconds": signal["phase_durations_seconds"],
                "movement_service_factors": signal["movement_service_factors"],
                "offset_seconds": [node["offset_seconds"] for node in base["nodes"][:2]],
                "assumption": "ISSUE_TIME_KNOWN_FIXED_PLAN_ASSUMED_UNCHANGED"}}


def log_likelihood(rows, means, sigma, jam):
    """Poisson masses and truncated-normal density using an independent CDF."""
    need("one finite physical prediction per observation", len(rows) == len(means))
    terms, normal = [], NormalDist()
    for row, mean in zip(rows, means):
        value = float(row["value"])
        need("finite sampled value and physical mean", math.isfinite(value) and math.isfinite(mean))
        if row["kind"] == "COUNT_INCREMENT":
            need("legal Poisson record", value >= 0 and value.is_integer() and mean >= 0)
            if mean == 0:
                if value > 0:
                    return -math.inf
                terms.append(0.)
            else:
                terms.append(value * math.log(mean) - mean - math.lgamma(value + 1))
        else:
            need("bounded density and declared sigma", 0 <= value <= jam and 0 <= mean <= jam and sigma > 0)
            mass = normal.cdf((jam - mean) / sigma) - normal.cdf(-mean / sigma)
            need("positive truncation mass", mass > 0)
            terms.append(-((value - mean) / sigma) ** 2 / 2 - math.log(sigma)
                         - math.log(2 * math.pi) / 2 - math.log(mass))
    return math.fsum(terms)


def posterior(records, predictions, atoms, visible, config, base, check=lambda: None):
    sigma = float(Q(config["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    likelihoods = []
    for means in predictions:
        check()
        likelihoods.append(log_likelihood(visible["observations"], means, sigma, jam))
    finite_values = [value for value in likelihoods if math.isfinite(value)]
    weights = None
    if finite_values:
        shift = max(finite_values)
        unscaled = [math.exp(value - shift) if math.isfinite(value) else 0. for value in likelihoods]
        total = math.fsum(unscaled)
        weights = [weight / total for weight in unscaled]
    return {"candidate_ids": [r["candidate_id"] for r in records], "prior_weights": [1 / len(records)] * len(records),
            "posterior_weights": weights, "log_likelihood": [value if math.isfinite(value) else None for value in likelihoods],
            "zero_likelihood_flags": [not math.isfinite(value) for value in likelihoods],
            "candidate_observation_predictions": predictions,
            "effective_support": 1 / math.fsum(weight ** 2 for weight in weights) if weights is not None else None,
            "targets_by_candidate": atoms,
            "status": "EVALUABLE" if weights is not None else "ZERO_FINITE_SUPPORT"}


def aggregate(rows, config):
    """Never reweight around a missing conditioned result."""
    ids = list(dict.fromkeys(row["development_event_id"] for row in rows))
    expected = len(config["issue_times_s"]) * len(config["observations"]["designs"])
    output = {}
    for model, key in (("prior", "prior_score"), ("conditioned", "posterior_score")):
        events = []
        for event in ids:
            selected = [row[key] for row in rows if row["development_event_id"] == event]
            complete = len(selected) == expected and all(score is not None and score["status"] == "EVALUABLE" for score in selected)
            events.append({"development_event_id": event, "status": "EVALUABLE" if complete else "NOT_EVALUABLE",
                           "mean_three_component_crps": math.fsum(s["three_component_crps"] for s in selected) / expected if complete else None,
                           "component_mean_crps": {c: math.fsum(s["component_scores"][c]["mean_crps"] for s in selected) / expected
                                                   for c in finite.COMPONENTS} if complete else None})
        complete = len(events) == config["sampling"]["development_event_count"] and all(e["status"] == "EVALUABLE" for e in events)
        output[model] = {"status": "EVALUABLE" if complete else "NOT_EVALUABLE", "events": events,
                         "mean_three_component_crps": math.fsum(e["mean_three_component_crps"] for e in events) / len(events) if complete else None,
                         "component_mean_crps": {c: math.fsum(e["component_mean_crps"][c] for e in events) / len(events)
                                                 for c in finite.COMPONENTS} if complete else None}
    return output


def analyse(full, config, base, check=lambda: None):
    records = full["candidates"] + full["development_events"]
    specs = specifications(config, base["horizon_seconds"])
    need("36 new solutions and 24 prescribed panels completed", len(records) == len(specs) == 36
         and full["all_requested_candidates_completed"] and full["new_exact_solution_count"] == 36
         and full["new_ctm_solution_count"] == 0 and full["error"] is None)
    need("new particles and development histories disjoint", len({tuple((s["start_s"], s["end_s"], s["capacity_fraction"])
         for s in spec["capacity_stages"]) for spec in specs}) == 36)
    curves, physical = {}, []
    for record, spec in zip(records, specs):
        check()
        for key, value in spec.items():
            equal("independent parameter draws " + key, record[key], value)
        need("only new bounded reference solutions", record["new_exact_solution"] is True
             and record["analytic_event_count"] <= 20000 and record["elapsed_seconds"] <= 15)
        altered = deepcopy(base)
        next(a for a in altered["arms"] if a["arm_id"] == "EVENT_INTERNAL_CLOSURE")["capacity_stages"] = spec["capacity_stages"]
        report = verify_reference_arm(record, altered, "EVENT_INTERNAL_CLOSURE", check)
        curves[record["candidate_id"]] = report["curves"]
        physical.append({"candidate_id": record["candidate_id"], **report["summary"]})
    candidates, developments = full["candidates"], full["development_events"]
    candidate_curves = [curves[record["candidate_id"]] for record in candidates]
    template, rng = schedule(config), np.random.default_rng(config["sampling"]["observation_seed"])
    candidate_means = []
    for curve in candidate_curves:
        check()
        candidate_means.append([finite.predict(curve, row, base) for row in template])
    candidate_targets = {issue: [finite.targets(record, curve, issue, config, base)
                                for record, curve in zip(candidates, candidate_curves)] for issue in config["issue_times_s"]}
    sigma = float(Q(config["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    visible_streams = {}
    for event in developments:
        check()
        event_id, stream, means = event["candidate_id"], [], []
        for row in template:
            mean = finite.predict(curves[event_id], row, base)
            value = int(rng.poisson(mean)) if row["kind"] == "COUNT_INCREMENT" else sample_density(rng, mean, sigma, jam)
            stream.append({**row, "value": value})
            means.append(mean)
        equal("single seeded noisy stream " + event_id, full["observation_streams"][event_id], stream)
        equal("separate evaluation-only generating means " + event_id, full["evaluation_observation_means"][event_id], means)
        visible_streams[event_id] = stream
    need("only four declared event streams", set(full["observation_streams"]) == set(visible_streams)
         and set(full["evaluation_observation_means"]) == set(visible_streams))
    order = [(event, issue, design) for event in developments for issue in config["issue_times_s"]
             for design in config["observations"]["designs"]]
    need("24 ordered event-issue-design results", len(full["results"]) == len(order) == 24)
    rows = []
    for recorded, (event, issue, design) in zip(full["results"], order):
        check()
        event_id = event["candidate_id"]
        for key, value in (("development_event_id", event_id), ("issue_time_s", issue), ("design_id", design)):
            equal("ordered result " + key, recorded[key], value)
        visible = panel(visible_streams[event_id], config, issue, design, base)
        equal("only issue-available panel inputs", recorded["observation_panel"], visible)
        need("all observations and phases available", all(row["available_at_s"] <= float(Q(issue))
             for row in visible["observations"] + visible["phase_history"]))
        selected = [i for i, row in enumerate(template) if row["available_at_s"] <= float(Q(issue))
                    and (design != "BOUNDARY_COUNTS" or row["kind"] == "COUNT_INCREMENT")]
        predictions = [[values[i] for i in selected] for values in candidate_means]
        conditioned = posterior(candidates, predictions, candidate_targets[issue], visible, config, base, check)
        equal("independent normalized probability measurement", recorded["posterior"], conditioned)
        atoms = conditioned["targets_by_candidate"]
        truth = finite.targets(event, curves[event_id], issue, config, base)
        equal("separate predictive target atoms", recorded["target_atoms"], atoms)
        equal("separate evaluation-only truth", recorded["evaluation_truth"], truth)
        prior = finite.scores(atoms, [1 / len(candidates)] * len(candidates), truth)
        scored = finite.scores(atoms, conditioned["posterior_weights"], truth) if conditioned["posterior_weights"] is not None else None
        equal("independent prior CDF scores and quantiles", recorded["prior_score"], prior)
        equal("independent conditioned CDF scores and quantiles", recorded["posterior_score"], scored)
        support = {c: [{"target_index": index, "minimum": min(a[c][index] for a in atoms),
                       "maximum": max(a[c][index] for a in atoms),
                       "truth_in_particle_range": min(a[c][index] for a in atoms) <= actual <= max(a[c][index] for a in atoms)}
                       for index, actual in enumerate(truth[c])] for c in finite.COMPONENTS}
        rows.append({"development_event_id": event_id, "issue_time_s": issue, "design_id": design,
                     "observation_count": len(visible["observations"]), "posterior_status": conditioned["status"],
                     "effective_support": conditioned["effective_support"],
                     "positive_weight_particle_count": sum(w > 0 for w in conditioned["posterior_weights"]) if scored is not None else 0,
                     "zero_likelihood_particle_count": sum(conditioned["zero_likelihood_flags"]),
                     "prior_score": prior, "posterior_score": scored, "particle_range": support})
    return {"all_requested_checks_passed": True, "all_independent_physical_checks_passed": True,
            "new_reference_physical_readout": physical, "measurements": rows, "aggregation": aggregate(rows, config),
            "zero_finite_support_count": sum(row["posterior_status"] == "ZERO_FINITE_SUPPORT" for row in rows)}


def compact_score(score):
    if score is None:
        return None
    return {"status": score["status"], "three_component_crps": score["three_component_crps"],
            "components": {c: {"mean_crps": value["mean_crps"],
                               "interval_contains_truth_count": sum(t["truth_in_interval"] for t in value["targets"]),
                               "target_count": len(value["targets"])} for c, value in score["component_scores"].items()}}


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("probability readout requires its admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, readout, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        need("independent probability 60 s and 512 MiB budget", monotonic() - started <= 60 and peak() <= 512 * 1024)
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        need("fixed pilot budget", config["budget"]["maximum_independent_readout_wall_seconds_total"] == 60
             and config["budget"]["maximum_peak_rss_mib"] == 512 and config["budget"]["threads"] == 1)
        base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
        guard()
        full = json.loads((args.input_dir / "measurement-readout.json").read_text(encoding="utf-8"))
        receipt = json.loads((args.input_dir / "measurement-summary.json").read_text(encoding="utf-8"))
        need("actual source and allocation match", full["source_commit"] == receipt["source_commit"] == args.source_commit
             and full["environment"]["measurement_allocation_id"] == receipt["environment"]["measurement_allocation_id"] == args.allocation_id)
        for key in ("all_requested_candidates_completed", "new_exact_solution_count", "new_ctm_solution_count", "error"):
            equal("actual construction summary " + key, receipt[key], full[key])
        need("constructor remained within its declared shared budget", full["elapsed_seconds"] <= 60 and full["peak_rss_mib"] <= 512)
        readout = analyse(full, config, base, guard)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and readout.get("all_requested_checks_passed") is True
    metadata = {"source_commit": args.source_commit, "environment": finite.environment(args.allocation_id),
                "scope": "T1_NEW_SYNTHETIC_SUPPLY_PROBABILITY_TECHNICAL_DEVELOPMENT_ONLY", "error": error,
                "all_requested_checks_passed": complete,
                "all_independent_physical_checks_passed": complete and readout.get("all_independent_physical_checks_passed") is True,
                "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
                "formal_rplus_result_changed": False, "rw2700_enabled": False, "gp3_pinn_or_real_validation": False}
    finite.write_new(args.output_dir / "independent-readout.json", {**readout, **metadata})
    small = [{**{k: v for k, v in row.items() if k not in ("prior_score", "posterior_score", "particle_range")},
              "prior_score": compact_score(row["prior_score"]), "posterior_score": compact_score(row["posterior_score"])}
             for row in readout.get("measurements", [])]
    finite.write_new(args.output_dir / "independent-summary.json", {**metadata, "measurements": small,
                     "physical_readout_count": len(readout.get("new_reference_physical_readout", [])),
                     "zero_finite_support_count": readout.get("zero_finite_support_count"), "aggregation": readout.get("aggregation")})
    finite.write_new(args.output_dir / "source-data.json", {"measurements": readout.get("measurements", []),
                     "aggregation": readout.get("aggregation"), "units": "dimensionless normalized inventories and capacity-loss fractions",
                     "observation_population": "assumed synthetic supply and observation laws"})
    print(json.dumps({"all_requested_checks_passed": complete, "physical_readout_count": len(readout.get("new_reference_physical_readout", [])),
                      "zero_finite_support_count": readout.get("zero_finite_support_count"), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-dir", "output-dir"):
        parser.add_argument("--" + key, required=True, type=Path)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
