#!/usr/bin/env python3
"""Independent panel-by-panel readout of atom-stratified causal supply SMC.

No sampler, constructor or traffic solver is imported. The retained forward
curves, original visible likelihood, random transitions and branch evidence
are evaluated separately. Artificial tests never evolve traffic.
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

import numpy as np

import analyze_t1_causal_prefix_contract as prefix
import analyze_t1_independent_supply_probability as probability
import analyze_t1_tempered_supply_smc as numerical
from analyze_t1_two_signal_supply_loss_reference import verify_reference_arm

ROOT = Path(__file__).resolve().parents[1]
finite, need, equal = probability.finite, probability.need, probability.equal
BRANCHES, DIMENSIONS = ("ZERO", "POSITIVE"), {"ZERO": 3, "POSITIVE": 4}
PRIOR_MASS = {"ZERO": .25, "POSITIVE": .75}
COMPONENTS = {"state": 3, "severity": 1, "recovery": 3}


def parameters(branch, latent):
    need("branch latent dimension and unit domain", branch in DIMENSIONS and len(latent) == DIMENSIONS[branch]
         and all(math.isfinite(float(z)) and 0 <= float(z) <= 1 for z in latent))
    values = [Q.from_float(float(z)) for z in latent]
    a0 = Q(0) if branch == "ZERO" else values.pop(0)
    first, restored, second = values
    t1 = 1380 + 1020 * first
    return {"onset_s": "1200", "a0": str(a0), "t1_s": str(t1),
            "a1": str(a0 + (1 - a0) * restored), "t2_s": str(t1 + 120 + 780 * second)}


def supply_key(p):
    return tuple(p[k] for k in ("onset_s", "a0", "t1_s", "a1", "t2_s"))


def stages(p, horizon):
    return prefix.capacity_stages(p, Q(horizon))


def physical_key(kind, p, horizon):
    return (("FULL", *supply_key(p)) if kind == "FULL" else
            ("PREFIX", str(Q(horizon)), tuple(tuple(s[k] for k in ("start_s", "end_s", "capacity_fraction"))
                                           for s in stages(p, Q(horizon)))))


def diagnostics(branch, latents, weights, ancestors):
    positive = np.asarray(weights) > 0
    latent_values, ancestor_values = np.asarray(latents), np.asarray(ancestors)
    return {"ess": numerical.ess(weights), "unique_ancestors": len(set(map(int, ancestors))),
            "unique_latents": len(set(tuple(z) for z in latents)),
            "unique_supply_parameters": len({supply_key(parameters(branch, z)) for z in latents}),
            "positive_weight_particles": int(np.sum(positive)),
            "positive_weight_unique_ancestors": len(set(map(int, ancestor_values[positive]))),
            "positive_weight_unique_supply_parameters": len({supply_key(parameters(branch, z)) for z in latent_values[positive]})}


def log_increment(weights, values, delta):
    """Log integral of the incremental likelihood under the retained weights."""
    terms = [math.log(float(w)) + delta * float(v) for w, v in zip(weights, values)
             if w > 0 and math.isfinite(float(v))]
    need("positive weighted finite likelihood support", bool(terms))
    shift = max(terms)
    return shift + math.log(math.fsum(math.exp(t - shift) for t in terms))


def replay(transitions, calls, branch, n, initial, rng, evaluation_limit, check=lambda: None):
    """Replay the retained branch state and RNG, not a call to the sampler."""
    dimension = DIMENSIONS[branch]
    latents, weights, values = np.array(initial, copy=True), np.full(n, 1 / n), np.full(n, np.nan)
    ancestors, beta, log_z = np.arange(n), 0., 0.
    evaluations, attempted, accepted, index = 0, 0, 0, 0
    bridges, support, phase, failure, result = [], None, "start", None, None
    verified = 0

    def fields(event, expected):
        for key, value in expected.items():
            equal("independent " + event["event"] + "." + key, event[key], value)

    def callback(event, latent):
        nonlocal evaluations, failure
        before = evaluations
        if evaluations == evaluation_limit:
            fields(event, {"evaluation_count_before": before, "evaluation_count_after": before})
            failure = ("EvaluationLimit", "branch callback allocation exhausted")
            return None
        need("retained attempted branch callback", evaluations < len(calls))
        call = calls[evaluations]
        equal("callback latent follows retained proposal", call["latent"], list(map(float, latent)))
        evaluations += 1
        fields(event, {"evaluation_count_before": before, "evaluation_count_after": evaluations})
        if call["error"] is not None:
            failure = (call["error"]["type"], call["error"]["message"])
            return None
        value = -math.inf if call["zero_likelihood"] else call["log_likelihood"]
        need("finite or hard-zero callback value", isinstance(value, (int, float))
             and (math.isfinite(value) or value == -math.inf))
        return value

    for sequence, event in enumerate(transitions):
        check()
        need("ordered transitions with no events after finish", result is None and event["sequence"] == sequence)
        verified += 1
        kind = event["event"]
        if kind == "start":
            need("one branch start", phase == "start")
            fields(event, {"branch_id": branch, "n_particles": n, "dimension": dimension,
                "prior_branch_mass": PRIOR_MASS[branch], "initial_latents": initial.tolist(),
                "evaluation_limit": evaluation_limit, "conditional_ess_target_fraction": .8,
                "resampling_ess_fraction": .5, "tempering_bisections": 40, "maximum_tempering_bridges": 16,
                "moves_per_bridge": 1, "reflected_gaussian_sigma": .1,
                "independent_uniform_mixture_probability": .1, "log_prior_ratio": 0., "log_proposal_ratio": 0.})
            phase = "initial"
        elif kind == "initial":
            need("ordered initial branch particle", phase == "initial" and index < n)
            fields(event, {"index": index, "latent": latents[index].tolist()})
            value = callback(event, latents[index])
            if failure is not None:
                fields(event, {"status": "ERROR", "error": ": ".join(failure),
                               "log_likelihood": None, "zero_likelihood": False})
                phase = "failure"
            else:
                values[index] = value
                fields(event, {"status": "COMPLETE", "error": None,
                    "log_likelihood": value if math.isfinite(value) else None,
                    "zero_likelihood": value == -math.inf})
                index += 1
                if index == n:
                    phase = "support" if not np.all(np.isfinite(values)) else "bridge"
        elif kind == "support_conditioning":
            need("hard-zero support adjustment before tempering", phase == "support" and np.any(np.isfinite(values)))
            mask, before = np.isfinite(values), weights.tolist()
            weights = mask.astype(float) / int(np.sum(mask))
            increment = math.log(int(np.sum(mask)) / n)
            support = {"finite_flags": mask.tolist(), "zero_count": int(np.sum(~mask)),
                       "pre_ess": float(n), "post_weight_ess": numerical.ess(weights),
                       "log_evidence_before": log_z, "log_evidence_increment": increment,
                       "log_evidence_after": log_z + increment}
            log_z += increment
            fields(event, {"beta": 0., "weights_before": before, "weights_after": weights.tolist(), **support})
            phase = "resample_support"
        elif kind == "bridge":
            need("tempering bridge follows complete previous sweep", phase == "bridge" and beta < 1 and len(bridges) < 16)
            nxt = numerical.next_beta(beta, weights, values)
            need("positive retained temperature increment", nxt > beta)
            delta, before = nxt - beta, weights.tolist()
            increment = log_increment(weights, values, delta)
            row = {"beta_before": beta, "beta_after": nxt,
                   "conditional_ess": numerical.cess(weights, values, delta), "pre_weight_ess": numerical.ess(weights),
                   "log_evidence_before": log_z, "log_evidence_increment": increment, "log_evidence_after": log_z + increment}
            weights = numerical.weight_update(weights, values, delta)
            beta, log_z = nxt, log_z + increment
            row["post_weight_ess"] = numerical.ess(weights)
            fields(event, {"bridge_index": len(bridges), "weights_before": before, "weights_after": weights.tolist(),
                "log_likelihood": [float(v) if math.isfinite(v) else None for v in values],
                "zero_likelihood_flags": np.isneginf(values).tolist(), **row})
            row.update(moves_attempted=0, moves_accepted=0)
            bridges.append(row)
            phase = "resample_bridge"
        elif kind == "resample":
            need("resample follows support or bridge reweighting", phase in ("resample_support", "resample_bridge"))
            is_support, before, old_ancestors = phase == "resample_support", weights.tolist(), ancestors.tolist()
            pre_ess = numerical.ess(weights)
            resampled, uniform, indices = pre_ess < .5 * n, None, np.arange(n)
            if resampled:
                uniform = float(rng.random())
                cumulative = np.cumsum(weights)
                cumulative[-1] = 1.
                indices = np.searchsorted(cumulative, (np.arange(n) + uniform) / n, side="right")
                latents, values, ancestors = latents[indices], values[indices], ancestors[indices]
                weights = np.full(n, 1 / n)
            fields(event, {"context": "SUPPORT_CONDITIONING" if is_support else "BRIDGE",
                "bridge_index": None if is_support else len(bridges) - 1, "beta": beta, "resampled": resampled,
                "uniform": uniform, "indices": indices.tolist(), "weights_before": before,
                "weights_after": weights.tolist(), "ancestors_before": old_ancestors,
                "ancestors_after": ancestors.tolist(), "pre_ess": pre_ess, "post_ess": numerical.ess(weights)})
            if is_support:
                support.update(resampled=resampled, post_resample_ess=numerical.ess(weights))
                phase = "bridge"
            else:
                bridges[-1].update(resampled=resampled, post_resample_ess=numerical.ess(weights))
                phase, index = "move", 0
        elif kind == "move":
            need("one ordered independent-coordinate move per particle", phase == "move" and index < n)
            fields(event, {"bridge_index": len(bridges) - 1, "index": index, "beta": beta,
                "previous_latent": latents[index].tolist(),
                "previous_log_likelihood": float(values[index]) if math.isfinite(values[index]) else None,
                "previous_zero_likelihood": bool(np.isneginf(values[index])), "ancestor": int(ancestors[index]),
                "log_prior_ratio": 0., "log_proposal_ratio": 0.})
            if evaluations == evaluation_limit:
                fields(event, {"status": "BUDGET_NOT_ATTEMPTED", "error": "branch callback allocation exhausted",
                    "mixture_uniform": None, "proposal_raw": None, "proposal_latent": None,
                    "accept_uniform": None, "accepted": None, "log_ratio_kind": "UNCOMPUTED"})
                callback(event, latents[index])
                phase = "failure"
                continue
            mixture = float(rng.random())
            raw = rng.random(dimension) if mixture < .1 else rng.normal(0., .1, dimension)
            folded = np.mod(latents[index] + raw, 2.)
            proposed = raw if mixture < .1 else np.where(folded <= 1, folded, 2 - folded)
            fields(event, {"mixture_uniform": mixture, "kernel": "INDEPENDENT_UNIFORM" if mixture < .1 else "REFLECTED_GAUSSIAN",
                           "proposal_raw": raw.tolist(), "proposal_latent": proposed.tolist()})
            attempted += 1
            bridges[-1]["moves_attempted"] += 1
            value = callback(event, proposed)
            if failure is not None:
                fields(event, {"status": "ERROR", "error": ": ".join(failure), "accept_uniform": None})
                phase = "failure"
                continue
            ratio = beta * (value - values[index]) if math.isfinite(value) else -math.inf
            uniform = float(rng.random())
            take = bool(math.isfinite(value) and (uniform == 0 or math.log(uniform) <= min(0., ratio)))
            fields(event, {"status": "COMPLETE", "error": None,
                "proposal_log_likelihood": value if math.isfinite(value) else None,
                "proposal_zero_likelihood": value == -math.inf, "accept_uniform": uniform,
                "log_ratio": float(ratio) if math.isfinite(ratio) else None,
                "log_ratio_kind": "FINITE" if math.isfinite(ratio) else "POS_INF" if ratio > 0 else "NEG_INF",
                "accepted": take})
            if take:
                latents[index], values[index] = proposed, value
                accepted += 1
                bridges[-1]["moves_accepted"] += 1
            index += 1
            if index == n:
                bridges[-1].update(diagnostics(branch, latents, weights, ancestors))
                phase = "bridge"
        elif kind == "finish":
            status = event["status"]
            if status == "COMPLETE":
                need("complete branch includes beta one and closed move sweep", phase == "bridge" and beta == 1 and failure is None)
                expected_error = None
            elif status == "NO_SUPPORT":
                need("zero particle support is retained without evidence claim", phase == "support" and np.all(np.isneginf(values)))
                expected_error = "all initial particle likelihoods are zero; physical branch evidence unresolved"
            elif status == "UNRESOLVED_BRIDGE_LIMIT":
                need("unclosed temperature path reaches the declared bridge bound", phase == "bridge" and len(bridges) == 16 and beta < 1)
                expected_error = "temperature path did not reach one"
            elif status == "UNRESOLVED_CESS":
                need("unresolved positive numerical temperature increment", phase == "bridge" and numerical.next_beta(beta, weights, values) <= beta)
                expected_error = "no positive numerical temperature increment"
            else:
                need("unfinished callback or budget is retained", phase == "failure" and failure is not None)
                expected_status = "BUDGET_STOPPED" if failure[0] == "EvaluationLimit" else "UNRESOLVED_LIKELIHOOD"
                need("actual branch failure kind", status == expected_status)
                expected_error = failure[1] if expected_status == "BUDGET_STOPPED" else ": ".join(failure)
            final = {"branch_id": branch, "n_particles": n, "dimension": dimension,
                "status": status, "error": expected_error, "latents": latents.tolist(), "weights": weights.tolist(),
                "log_likelihood": [float(v) if math.isfinite(v) else None for v in values],
                "zero_likelihood_flags": np.isneginf(values).tolist(), "evaluated_flags": (~np.isnan(values)).tolist(),
                "ancestors": ancestors.tolist(), "beta": beta, "log_evidence": None if status == "NO_SUPPORT" else log_z,
                "evidence_estimable": status == "COMPLETE", "evaluation_count": evaluations,
                "moves_attempted": attempted, "moves_accepted": accepted, **diagnostics(branch, latents, weights, ancestors)}
            fields(event, final)
            result = {**final, "bridges": bridges, "support_conditioning": support}
        else:
            raise ValueError("unsupported retained branch transition " + kind)
    need("exactly the retained callback count", evaluations == len(calls))
    return {"finished": result is not None, "sampler": result, "verified_transition_count": verified}


def combine(branches):
    """Combine conditional-branch evidence; particle fractions are not masses."""
    logs = {b: branches.get(b, {}).get("log_evidence") for b in BRANCHES}
    if set(branches) != set(BRANCHES) or any(branches[b]["status"] != "COMPLETE" for b in BRANCHES):
        return {"status": "PARTIAL_BRANCH_SUPPORT_OR_TRANSITIONS", "branch_mass": None,
                "log_branch_evidence": logs, "weights": None}
    terms = [math.log(PRIOR_MASS[b]) + logs[b] for b in BRANCHES]
    maximum = max(terms)
    scaled = [math.exp(t - maximum) for t in terms]
    total = math.fsum(scaled)
    masses = {b: scaled[i] / total for i, b in enumerate(BRANCHES)}
    return {"status": "COMPLETE", "branch_mass": masses, "log_branch_evidence": logs,
            "weights": [masses[b] * float(w) for b in BRANCHES for w in branches[b]["weights"]]}


def validate_config(config):
    need("canonical inference-only six-panel task", config["event_id"] == "TUNE_00"
         and config["issue_times_s"] == prefix.ISSUES and config["observation_designs"] == prefix.DESIGNS
         and config["particle_counts"] == [32, 64] and config["input_path"] == "dataset-results/inference-inputs.json"
         and config["evaluation_labels_opened"] is False)
    need("fixed branch prior masses and dimensions", [(b["branch_id"], b["prior_mass"], b["dimension"])
         for b in config["branches"]] == [("ZERO", .25, 3), ("POSITIVE", .75, 4)])
    need("fixed branch initial and move seeds", config["initial_prior_seed"] == 619041
         and config["initial_draw_order"] == "ONE_GENERATOR_ZERO_64_BY_3_THEN_POSITIVE_64_BY_4"
         and config["initial_32_is_prefix_of_initial_64_in_each_branch"] is True
         and config["move_seed_components"] == [619201, "PARTICLE_COUNT", "ISSUE_INDEX", "DESIGN_INDEX", "BRANCH_INDEX"])
    method = config["method"]
    expected = {"conditional_ess_target_fraction": .8, "maximum_tempering_bridges": 16,
        "tempering_bisections": 40, "resampling_ess_fraction": .5, "moves_per_bridge": 1,
        "reflected_gaussian_sigma_per_latent": .1, "independent_uniform_mixture_probability": .1,
        "gaussian_coordinate_draws_are_independent": True, "branch_evidence_includes_initial_support_fraction": True,
        "each_panel_and_branch_starts_from_prior": True, "zero_sample_support_proves_zero_branch_evidence": False}
    for key, value in expected.items():
        equal("fixed stratified method " + key, method[key], value)
    expected = {"threads": 1, "maximum_likelihood_callback_evaluations": 19584,
        "maximum_new_prefix_solutions": 19584, "maximum_new_full_horizon_solutions": 1152,
        "maximum_new_continuous_solutions": 20736, "maximum_new_ctm_solutions": 0,
        "maximum_constructor_wall_seconds": 5400, "maximum_independent_wall_seconds": 5400,
        "maximum_wall_seconds_per_forward": 15, "maximum_segments_and_root_events_per_forward": 20000,
        "maximum_peak_rss_mib": 512, "maximum_small_record_transfer_bytes": 262144}
    for key, value in expected.items():
        equal("fixed stratified budget " + key, config["budget"][key], value)
    equal("fixed marginal W1 comparison", config["numerical_comparison"]["maximum_each_marginal_wasserstein_1_difference"], .02)
    equal("fixed marginal interval comparison", config["numerical_comparison"]["maximum_each_central_95_interval_endpoint_difference"], .05)


def verify_forwards(rows, cache, unique, visible, horizons, population, base, progress, check=lambda: None):
    """Discard each large record after its new physical and projection readout."""
    for entry in rows:
        check()
        identifier, kind, p = entry["forward_id"], entry["kind"], entry["supply_parameters"]
        need("new unique physical ID and known solve role", identifier not in cache and kind in ("PREFIX", "FULL"))
        horizon = Q(entry["horizon_s"])
        need("new prefix is one declared visible horizon; forecasts cover full horizon",
             horizon in set(horizons.values()) if kind == "PREFIX" else horizon == Q(base["horizon_seconds"]))
        expected_stages = stages(p, horizon)
        need("independently clipped legal physical history", entry["capacity_stages"] == expected_stages)
        key = physical_key(kind, p, horizon)
        need("physical cache does not solve the same tuple twice", key not in unique)
        expected_key = ([str(horizon), [list(row) for row in key[2]]] if kind == "PREFIX" else list(supply_key(p)))
        need("retained causal cache key matches actual stages or complete parameters", entry["cache_key"] == expected_key)
        unique.add(key)
        record = entry["record"]
        progress["new_forward_record_count"] += 1
        progress["new_prefix_record_count" if kind == "PREFIX" else "new_full_record_count"] += 1
        if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
            need("unfinished physical record keeps its error", record["error"] is not None)
            cache[identifier] = {"key": key, "kind": kind, "horizon": horizon, "error": record["error"]}
            progress["unresolved_physical_readout_count"] += 1
            continue
        need("closed physical record has no error", record["error"] is None)
        need("closed physical construction within declared bound", record["analytic_event_count"] <= 20000
             and record["elapsed_seconds"] <= 15)
        altered = deepcopy(base)
        altered["horizon_seconds"] = str(horizon)
        next(a for a in altered["arms"] if a["arm_id"] == "EVENT_INTERNAL_CLOSURE")["capacity_stages"] = expected_stages
        physical_started = monotonic()
        def physical_check():
            check()
            need("one independent forward within its 15 s bound", monotonic() - physical_started <= 15)
        report = verify_reference_arm(record, altered, "EVENT_INTERNAL_CLOSURE", physical_check)
        need("new exact physics independently passed", report["summary"]["all_exact_interval_checks_passed"] is True)
        curves = report["curves"]
        means = ({key: list(map(float, prefix.exact_means(curves, panel, base))) for key, panel in visible.items()
                  if horizons[key[0]] == horizon} if kind == "PREFIX" else {})
        targets = ({issue: finite.targets({"capacity_stages": expected_stages}, curves, issue, population, base)
                    for issue in config_issues(population)} if kind == "FULL" else {})
        cache[identifier] = {"key": key, "kind": kind, "horizon": horizon, "means": means, "targets": targets, "error": None}
        progress["completed_physical_readout_count"] += 1
        progress["checked_physical_interval_count"] += report["summary"]["joint_interval_count"]
        physical_check()


def config_issues(population):
    return population["issue_times_s"]


def verify_calls(rows, cache, branch, panel_key, panel, horizon, sigma, jam, progress, check=lambda: None):
    for index, row in enumerate(rows):
        check()
        need("ordered branch-local callback records", row["branch_id"] == branch and row["call_index"] == index)
        p = parameters(branch, row["latent"])
        equal("callback latent to exact branch supply", row["parameters"], p)
        progress["verified_callback_count"] += 1
        if row["error"] is not None:
            need("failed callback is not a numerical zero or scored likelihood", row["log_likelihood"] is None
                 and row["zero_likelihood"] is False)
            if row["forward_id"] is not None:
                need("failed callback physical ID retained", row["forward_id"] in cache)
            continue
        identifier = row["forward_id"]
        need("visible likelihood has a verified new physical prefix", identifier in cache and cache[identifier]["kind"] == "PREFIX"
             and cache[identifier]["error"] is None and cache[identifier]["key"] == physical_key("PREFIX", p, horizon))
        means = cache[identifier]["means"][panel_key]
        equal("independent projected callback means", row["means"], means)
        value = probability.log_likelihood(panel["observations"], means, sigma, jam)
        equal("original issue-visible likelihood", row["log_likelihood"], value if math.isfinite(value) else None)
        need("hard-zero likelihood remains explicit", row["zero_likelihood"] == (value == -math.inf))
    return rows


def verify_forecasts(row, branches, cache, issue, check=lambda: None):
    combined = combine(branches)
    forecasts, targets = row["forecasts"], []
    if combined["status"] != "COMPLETE":
        need("no complete forecasts from unresolved branches", not forecasts)
        return {**combined, "targets": []}
    expected_count = sum(len(branches[b]["latents"]) for b in BRANCHES)
    need("retained full forecast for every final particle", len(forecasts) <= expected_count)
    ordered = [(b, index, parameters(b, latent)) for b in BRANCHES for index, latent in enumerate(branches[b]["latents"])]
    for forecast, (branch, index, p) in zip(forecasts, ordered):
        check()
        need("ordered final particle forecast", forecast["branch_id"] == branch and forecast["index"] == index)
        equal("final particle to exact forecast supply", forecast["parameters"], p)
        identifier = forecast["forward_id"]
        need("retained full prediction physical ID", identifier in cache and cache[identifier]["kind"] == "FULL"
             and cache[identifier]["key"] == physical_key("FULL", p, Q(5400)))
        if cache[identifier]["error"] is not None:
            need("unfinished full prediction is not a target", forecast["targets"] is None)
            return {**combined, "status": "PARTIAL_FORECAST", "targets": []}
        predicted = cache[identifier]["targets"][issue]
        equal("independent complete prediction targets", forecast["targets"], predicted)
        need("all seven marginal targets remain in physical domain", all(len(predicted[c]) == size
             and all(math.isfinite(v) and 0 <= v <= 1 for v in predicted[c]) for c, size in COMPONENTS.items()))
        targets.append(predicted)
    if len(forecasts) != expected_count:
        return {**combined, "status": "PARTIAL_FORECAST", "targets": []}
    return {**combined, "targets": targets}


def compare_marginals(rows, config):
    compared = []
    for issue in config["issue_times_s"]:
        for design in config["observation_designs"]:
            selected = {r["n_particles"]: r for r in rows if r["issue_time_s"] == issue and r["design_id"] == design
                        and r["posterior"]["status"] == "COMPLETE"}
            if set(selected) != {32, 64}:
                compared.append({"issue_time_s": issue, "design_id": design, "status": "NOT_EVALUABLE", "targets": []})
                continue
            targets = []
            for component, size in COMPONENTS.items():
                for index in range(size):
                    atoms = [[t[component][index] for t in selected[n]["posterior"]["targets"]] for n in (32, 64)]
                    weights = [selected[n]["posterior"]["weights"] for n in (32, 64)]
                    intervals = [finite.cdf_interval(a, w) for a, w in zip(atoms, weights)]
                    w1 = numerical.wasserstein(atoms[0], weights[0], atoms[1], weights[1])
                    difference = [abs(a - b) for a, b in zip(*intervals)]
                    targets.append({"component": component, "target_index": index, "wasserstein_1": w1,
                        "central_95_intervals": intervals, "endpoint_differences": difference,
                        "agreement": w1 <= .02 and max(difference) <= .05})
            masses = {str(n): selected[n]["posterior"]["branch_mass"] for n in (32, 64)}
            compared.append({"issue_time_s": issue, "design_id": design, "status": "EVALUABLE", "targets": targets,
                "agreement": all(t["agreement"] for t in targets), "branch_masses_by_particle_count": masses,
                "absolute_zero_branch_mass_difference": abs(masses["32"]["ZERO"] - masses["64"]["ZERO"])})
    return compared


def jsonl(path, check):
    with path.open(encoding="utf-8") as stream:
        for row in stream:
            check()
            yield json.loads(row)


def range_rows(stream, bounds, cursor, panel_id, check=lambda: None):
    start, end = bounds
    need("contiguous half-open panel stream range", start == cursor and end >= start)
    rows = []
    for _ in range(start, end):
        check()
        row = next(stream, None)
        need("actual new panel stream row", row is not None and row["panel_id"] == panel_id)
        rows.append(row)
    return rows, end


def range_stream(stream, bounds, cursor, panel_id, check=lambda: None):
    """A physical panel may be large: retain one serialized curve at a time."""
    start, end = bounds
    need("contiguous half-open physical range", start == cursor and end >= start)
    for _ in range(start, end):
        check()
        row = next(stream, None)
        need("actual new physical panel row", row is not None and row["panel_id"] == panel_id)
        yield row


def panel_brief(row, branches, posterior):
    retained = {k: row[k] for k in ("panel_id", "issue_time_s", "design_id", "n_particles", "status", "error",
                "new_prefix_cost_seconds", "new_full_forecast_cost_seconds")}
    fields = ("status", "error", "beta", "log_evidence", "evidence_estimable", "evaluation_count", "ess",
              "unique_ancestors", "unique_latents", "unique_supply_parameters", "moves_attempted", "moves_accepted",
              "positive_weight_particles", "positive_weight_unique_ancestors", "positive_weight_unique_supply_parameters",
              "bridges", "support_conditioning")
    retained["branches"] = {b: {k: r[k] for k in fields} for b, r in branches.items()}
    retained.update(posterior_status=posterior["status"], branch_mass=posterior["branch_mass"],
                    log_branch_evidence=posterior["log_branch_evidence"], forecast_count=len(row["forecasts"]))
    if posterior["weights"] is not None:
        retained["combined_ess"] = numerical.ess(posterior["weights"])
    return retained


def analyse(full, config, visible, population, base, streams, progress, check=lambda: None):
    """Close each panel's physics, likelihood and transitions before the next."""
    need("bounded ordered panel prefix", len(full["panels"]) <= 12)
    rng = np.random.default_rng(619041)
    initial = {b: rng.random((64, DIMENSIONS[b])) for b in BRANCHES}
    horizons = prefix.prefix_horizons(visible)
    equal("independent causal measurement horizons", full["prefix_horizons_s"], {t: str(h) for t, h in horizons.items()})
    sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    cache, unique, cursors, rows = {}, set(), {k: 0 for k in streams}, []
    order = [(ii, di, issue, design, n) for ii, issue in enumerate(config["issue_times_s"])
             for di, design in enumerate(config["observation_designs"]) for n in (32, 64)]
    for index, (row, (ii, di, issue, design, n)) in enumerate(zip(full["panels"], order)):
        check()
        identifier, key = f"P{index:03d}", (issue, design)
        for name, value in (("panel_id", identifier), ("event_id", config["event_id"]), ("issue_time_s", issue),
                            ("design_id", design), ("n_particles", n), ("initial_seed", 619041),
                            ("initial_draw_order", list(BRANCHES))):
            equal("ordered panel " + name, row[name], value)
        bounds = row["stream_ranges"]
        verify_forwards(range_stream(streams["forward"], bounds["forward"], cursors["forward"], identifier, check),
                        cache, unique, visible, horizons, population, base, progress, check)
        cursors["forward"] = bounds["forward"][1]
        calls, cursors["likelihood"] = range_rows(streams["likelihood"], bounds["likelihood"],
                                                 cursors["likelihood"], identifier, check)
        traces, cursors["transition"] = range_rows(streams["transition"], bounds["transition"],
                                                  cursors["transition"], identifier, check)
        for global_index, call in enumerate(calls, bounds["likelihood"][0]):
            need("actual global callback ordering", call["global_callback_index"] == global_index)
        for group in (calls, traces):
            need("conditional branches in fixed order", all(r["branch_id"] in BRANCHES for r in group)
                 and [r["branch_id"] for r in group] == sorted([r["branch_id"] for r in group], key=BRANCHES.index))
        verified = {}
        for bi, branch in enumerate(BRANCHES):
            branch_calls = [r for r in calls if r["branch_id"] == branch]
            branch_trace = [r for r in traces if r["branch_id"] == branch]
            if not branch_trace:
                need("unstarted branch has no calls or saved result", not branch_calls and branch not in row["branches"])
                continue
            seed = [619201, n, ii, di, bi]
            equal("conditional branch move seed", row["move_seed"][branch], seed)
            verify_calls(branch_calls, cache, branch, key, visible[key], horizons[issue], sigma, jam, progress, check)
            replayed = replay(branch_trace, branch_calls, branch, n, initial[branch][:n],
                              np.random.default_rng(np.random.SeedSequence(seed)), 17 * n, check)
            progress["verified_transition_count"] += replayed["verified_transition_count"]
            if not replayed["finished"]:
                need("unfinished branch cannot save a final result", branch not in row["branches"])
                continue
            equal("independent conditional branch result", row["branches"][branch], replayed["sampler"])
            verified[branch] = replayed["sampler"]
        posterior = verify_forecasts(row, verified, cache, issue, check)
        if row["error"] is None:
            equal("independent evidence mixture and forecast", row["posterior"], posterior)
            need("panel completion follows all branches and all forecasts", (row["status"] == "COMPLETE")
                 == (posterior["status"] == "COMPLETE"))
        else:
            need("failed panel retains partial status", row["status"] == "PARTIAL"
                 and row["posterior"]["status"] == "PARTIAL_FORECAST_OR_EVIDENCE")
            for name in ("branch_mass", "log_branch_evidence", "weights"):
                if name in row["posterior"]:
                    equal("retained partial mixture " + name, row["posterior"][name], posterior[name])
            equal("retained completed forecast prefix", row["posterior"]["targets"], [r["targets"] for r in row["forecasts"]])
        rows.append({**row, "posterior": posterior})
        progress["panels"].append(panel_brief(row, verified, posterior))
        progress["verified_panel_count"] += 1
        progress["verified_partial"] = True
        check()
    for name, stream in streams.items():
        need("no unaccounted new " + name + " stream", next(stream, None) is None)
        equal("actual new " + name + " line count", cursors[name], full["stream_line_counts"][name])
    equal("actual retained callback count", progress["verified_callback_count"], full["likelihood_callback_count"])
    need("retained physical attempts do not exceed actual attempts",
         progress["new_prefix_record_count"] <= full["new_prefix_solution_count"]
         and progress["new_full_record_count"] <= full["new_full_horizon_solution_count"])
    progress["forward_records_not_retained_count"] = full["new_exact_solution_count"] - progress["new_forward_record_count"]
    if full["all_requested_checks_passed"]:
        need("complete constructor retains every actual physical record", progress["forward_records_not_retained_count"] == 0)
    comparison = compare_marginals(rows, config)
    progress.update(marginal_comparisons=comparison,
        compared_panel_count=sum(c["status"] == "EVALUABLE" for c in comparison),
        compared_marginal_count=sum(len(c["targets"]) for c in comparison),
        numerical_agreement=all(c["agreement"] for c in comparison) if all(c["status"] == "EVALUABLE" for c in comparison) else None)
    return rows


def small_summary(output):
    """Keep each temperature/ESS/evidence diagnostic without repeating keys."""
    summary = deepcopy(output)
    columns = ["beta_before", "beta_after", "conditional_ess", "pre_weight_ess", "post_weight_ess",
        "post_resample_ess", "resampled", "log_evidence_before", "log_evidence_increment", "log_evidence_after",
        "moves_attempted", "moves_accepted", "ess", "unique_ancestors", "unique_latents", "unique_supply_parameters",
        "positive_weight_particles", "positive_weight_unique_ancestors", "positive_weight_unique_supply_parameters"]
    summary["bridge_diagnostic_columns"] = columns
    for panel in summary["panels"]:
        for branch in panel["branches"].values():
            branch["bridge_diagnostics"] = [[row.get(k) for k in columns] for row in branch.pop("bridges")]
    return summary


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("stratified independent readout requires its admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, error = monotonic(), None
    output = {k: 0 for k in ("new_forward_record_count", "new_prefix_record_count", "new_full_record_count",
        "unresolved_physical_readout_count", "completed_physical_readout_count", "checked_physical_interval_count",
        "verified_callback_count", "verified_transition_count", "verified_panel_count")}
    output.update(panels=[], verified_partial=False, numerical_agreement=None)
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 5400 or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise RuntimeError("independent stratified SMC 5400 s/512 MiB budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        validate_config(config)
        population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
        base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
        need("declared fixed inference dataset directory", args.dataset_dir.name == Path(config["dataset_run_dir"]).name)
        visible = prefix.select_inputs(json.loads((args.dataset_dir / config["input_path"]).read_text(encoding="utf-8")),
                                       config, population, base)
        full = json.loads((args.input_dir / "smc-readout.json").read_text(encoding="utf-8"))
        summary = json.loads((args.input_dir / "smc-summary.json").read_text(encoding="utf-8"))
        for record in (full, summary):
            need("current source allocation and scope", record["source_commit"] == args.source_commit
                 and record["environment"]["measurement_allocation_id"] == args.allocation_id and record["scope"] == config["scope"])
            need("inference labels not opened", record["evaluation_labels_opened"] is False)
        for key in ("all_requested_checks_passed", "scientific_status", "error", "likelihood_callback_count",
                    "new_prefix_solution_count", "new_full_horizon_solution_count", "new_exact_solution_count",
                    "new_ctm_solution_count", "stream_line_counts", "prefix_horizons_s"):
            equal("same actual constructor receipt " + key, summary[key], full[key])
        for name in ("input_path", "population_design_path", "base_design_path", "event_id"):
            equal("fixed inference binding " + name, full[name], config[name])
        need("only bounded new causal prefixes and full forecasts", full["new_ctm_solution_count"] == 0
             and full["likelihood_callback_count"] <= 19584 and full["new_prefix_solution_count"] <= 19584
             and full["new_full_horizon_solution_count"] <= 1152
             and full["new_exact_solution_count"] == full["new_prefix_solution_count"] + full["new_full_horizon_solution_count"])
        output.update(constructor_error=full["error"], constructor_new_exact_solution_count=full["new_exact_solution_count"],
            constructor_elapsed_seconds=full["elapsed_seconds"], constructor_peak_rss_mib=full["peak_rss_mib"],
            prefix_physical_cost_seconds=full["prefix_physical_cost_seconds"], full_physical_cost_seconds=full["full_physical_cost_seconds"])
        streams = {k: jsonl(args.input_dir / name, guard) for k, name in
                   {"forward": "forward-records.jsonl", "likelihood": "likelihood-calls.jsonl", "transition": "transitions.jsonl"}.items()}
        rows = analyse(full, config, visible, population, base, streams, output, guard)
        within_budget = full["elapsed_seconds"] <= 5400 and full["peak_rss_mib"] <= 512
        output.update(constructor_within_budget=within_budget,
            all_requested_checks_passed=full["all_requested_checks_passed"] is True and full["error"] is None and within_budget
            and len(rows) == 12 and all(r["posterior"]["status"] == "COMPLETE" for r in rows)
            and output["unresolved_physical_readout_count"] == 0 and output["compared_marginal_count"] == 42)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    environment = finite.environment(args.allocation_id)
    complete = error is None and output.get("all_requested_checks_passed") is True
    metadata = {"source_commit": args.source_commit, "environment": environment, "error": error,
                "all_requested_checks_passed": complete, "scientific_status": "STRATIFIED_SMC_INDEPENDENT_COMPLETE" if complete else "PARTIAL",
                "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
                "evaluation_labels_opened": False, "scores_computed": False, "old_physical_readouts_repeated": False,
                "new_ctm_solution_count": 0, "formal_rplus_result_changed": False, "rw2700_enabled": False,
                "strong_r_calibration_or_pinn_claim": False}
    if "config" in locals():
        metadata["scope"] = config["scope"]
    finite.write_new(args.output_dir / "independent-readout.json", {**output, **metadata})
    with (args.output_dir / "independent-summary.json").open("x", encoding="utf-8") as handle:
        json.dump({**small_summary(output), **metadata}, handle, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    print(json.dumps({"all_requested_checks_passed": complete, "numerical_agreement": output["numerical_agreement"], "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "dataset-dir", "input-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
