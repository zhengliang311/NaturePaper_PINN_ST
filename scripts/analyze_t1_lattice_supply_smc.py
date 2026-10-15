#!/usr/bin/env python3
"""Independently read one finite-lattice causal supply SMC panel.

The physical curves, visible likelihood, integer proposals, random transitions
and evidence correction are recomputed without importing a sampler or solver.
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

import analyze_t1_stratified_supply_smc as previous

ROOT = Path(__file__).resolve().parents[1]
finite, need, equal = previous.finite, previous.need, previous.equal
prefix, numerical = previous.prefix, previous.numerical
BRANCHES, DIMENSIONS = previous.BRANCHES, previous.DIMENSIONS
M = 2 ** 53
K = (13 * M + 84) // 85


def bounds_for(branch, issue):
    need("known lattice branch and issue", branch in DIMENSIONS and str(issue) in prefix.ISSUES)
    bounds = [M] * DIMENSIONS[branch]
    if branch == "ZERO" and str(issue) == "2170":
        bounds[0] = K
    return np.asarray(bounds, dtype=np.int64)


def domain_mass(bounds):
    mass = Q(math.prod(map(int, bounds)), M ** len(bounds))
    return {"numerator": mass.numerator, "denominator": mass.denominator,
            "value": float(mass), "log_value": math.log(float(mass))}


def initial_lattice(issue):
    rng = np.random.default_rng(619041)
    return {branch: np.column_stack([rng.integers(0, int(bound), size=64, dtype=np.int64)
                                    for bound in bounds_for(branch, issue)]) for branch in BRANCHES}


def exact_lattice(name, recorded, expected):
    """Integer proposals must agree exactly, not within relative float error."""
    need(name, recorded == np.asarray(expected, dtype=np.int64).tolist())


def verify_restriction(visible, base, issue, design):
    if str(issue) != "2170":
        return
    rows = visible[(str(issue), design)]["observations"]
    candidates = [r for r in rows if r["kind"] == "COUNT_INCREMENT"
                  and r.get("channel_id") == "COUNT_SINK"
                  and r.get("node_index") == len(base["computational_links"])
                  and Q(str(r["interval_start_s"])) == 1530
                  and Q(str(r["observed_at_s"])) == 1545]
    need("visible positive sink count justifies excluded ZERO histories", len(candidates) == 1)
    observed = candidates[0]
    need("strictly positive count available before current issue", observed["value"] > 0
         and Q(str(observed["available_at_s"])) <= Q(str(issue))
         and (observed.get("revised_at_s") is None
              or Q(str(observed["revised_at_s"])) <= Q(str(issue))))
    links = {row["link_id"]: row for row in base["computational_links"]}
    need("nine-second empty final link with unrestricted sink",
         Q(links["C_DOWN"]["length_m"]) == 125
         and Q(base["fundamental_diagram"]["free_flow_speed_m_per_s"]) == Q(125, 9)
         and Q(links["C_DOWN"]["free_flow_time_s"]) == 9
         and base["initial_state"] == "EMPTY_ALL_COMPUTATIONAL_LINKS"
         and Q(base["sink"]["supply_capacity_fraction"]) == 1
         and not any(n["upstream_link"] == "C_DOWN" for n in base["nodes"]))
    need("internal point controls the final-link inflow",
         any(n["node_id"] == "I_INTERNAL" and n["type"] == "INTERNAL_POINT_CAPACITY"
             and n["downstream_link"] == "C_DOWN" for n in base["nodes"]))
    need("strict t1 bound and exact original prior lattice mass",
         Q(1545) - 9 == 1536 and (Q(1536) - 1380) / 1020 == Q(13, 85)
         and Q(K - 1, M) < Q(13, 85) <= Q(K, M))


def replay(transitions, calls, branch, n, initial, rng, evaluation_limit, issue,
           check=lambda: None):
    """Regenerate every retained integer/RNG transition independently."""
    dimension, bounds = DIMENSIONS[branch], bounds_for(branch, issue)
    lattice = np.asarray(initial, dtype=np.int64).copy()
    need("in-domain integer initial population", lattice.shape == (n, dimension)
         and np.all(lattice >= 0) and np.all(lattice < bounds))
    mass = domain_mass(bounds)
    latents, weights, values = lattice / M, np.full(n, 1 / n), np.full(n, np.nan)
    ancestors, beta, log_z = np.arange(n), 0., mass["log_value"]
    evaluations = attempted = accepted = outside = index = coordinate = 0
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
        need("retained branch callback", evaluations < len(calls))
        call = calls[evaluations]
        need("exact U53 callback coordinates", call["latent"] == list(map(float, latent)))
        evaluations += 1
        fields(event, {"evaluation_count_before": before, "evaluation_count_after": evaluations})
        if call["error"] is not None:
            failure = (call["error"]["type"], call["error"]["message"])
            return None
        value = -math.inf if call["zero_likelihood"] else call["log_likelihood"]
        need("finite or hard-zero callback", isinstance(value, (int, float))
             and (math.isfinite(value) or value == -math.inf))
        return value

    def advance_move():
        nonlocal coordinate, index, phase
        bridges[-1]["moves_completed"] += 1
        coordinate += 1
        if coordinate == dimension:
            coordinate, index = 0, index + 1
        if index == n:
            bridges[-1].update(previous.diagnostics(branch, latents, weights, ancestors))
            phase = "bridge"

    for sequence, event in enumerate(transitions):
        check()
        need("ordered retained trace with one finish", result is None and event["sequence"] == sequence)
        verified += 1
        kind = event["event"]
        if kind == "start":
            need("one branch start", phase == "start")
            exact_lattice("exact declared bounds", event["bounds"], bounds)
            exact_lattice("exact initial lattice", event["initial_lattice"], lattice)
            fields(event, {"branch_id": branch, "n_particles": n, "dimension": dimension,
                "prior_branch_mass": previous.PRIOR_MASS[branch], "initial_latents": latents.tolist(),
                "domain_mass": mass, "evaluation_limit": evaluation_limit,
                "lattice_denominator": M, "maximum_callbacks": n * (1 + 16 * dimension),
                "coordinate_sweeps_per_bridge": 1, "integer_step_halfwidth": (bounds // 10).tolist(),
                "independent_uniform_mixture_probability": .1,
                "conditional_ess_target_fraction": .8, "resampling_ess_fraction": .5,
                "tempering_bisections": 40, "maximum_tempering_bridges": 16,
                "log_prior_ratio": 0., "log_proposal_ratio": 0.})
            phase = "initial"
        elif kind == "initial":
            need("ordered initial particle", phase == "initial" and index < n)
            exact_lattice("initial integer particle", event["lattice"], lattice[index])
            fields(event, {"index": index, "latent": latents[index].tolist()})
            value = callback(event, latents[index])
            if failure is not None:
                fields(event, {"status": "BUDGET_NOT_ATTEMPTED" if failure[0] == "EvaluationLimit" else "ERROR",
                               "error": ": ".join(failure),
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
            need("remaining hard-zero support adjustment", phase == "support" and np.any(np.isfinite(values)))
            mask, before = np.isfinite(values), weights.tolist()
            weights = mask.astype(float) / int(np.sum(mask))
            increment = math.log(int(np.sum(mask)) / n)
            support = {"finite_flags": mask.tolist(), "zero_count": int(np.sum(~mask)),
                "pre_ess": float(n), "post_weight_ess": numerical.ess(weights),
                "log_evidence_before": log_z, "log_evidence_increment": increment,
                "log_evidence_after": log_z + increment}
            fields(event, {"beta": 0., "weights_before": before, "weights_after": weights.tolist(), **support})
            log_z += increment
            phase = "resample_support"
        elif kind == "bridge":
            need("new bridge after a completed coordinate sweep", phase == "bridge" and beta < 1 and len(bridges) < 16)
            nxt = numerical.next_beta(beta, weights, values)
            need("positive retained temperature step", nxt > beta)
            delta, before = nxt - beta, weights.tolist()
            increment = previous.log_increment(weights, values, delta)
            row = {"beta_before": beta, "beta_after": nxt,
                "conditional_ess": numerical.cess(weights, values, delta),
                "pre_weight_ess": numerical.ess(weights), "log_evidence_before": log_z,
                "log_evidence_increment": increment, "log_evidence_after": log_z + increment}
            weights = numerical.weight_update(weights, values, delta)
            beta, log_z = nxt, log_z + increment
            row["post_weight_ess"] = numerical.ess(weights)
            fields(event, {"bridge_index": len(bridges), "weights_before": before,
                "weights_after": weights.tolist(), "log_likelihood": [float(v) if math.isfinite(v) else None for v in values],
                "zero_likelihood_flags": np.isneginf(values).tolist(), **row})
            row.update(moves_attempted=0, moves_accepted=0, moves_expected=n * dimension, moves_completed=0,
                       out_of_bounds_rejections=0)
            bridges.append(row)
            phase = "resample_bridge"
        elif kind == "resample":
            need("resampling follows reweighting", phase in ("resample_support", "resample_bridge"))
            is_support, before, old_ancestors = phase == "resample_support", weights.tolist(), ancestors.tolist()
            pre_ess = numerical.ess(weights)
            resampled, uniform, indices = pre_ess < .5 * n, None, np.arange(n)
            if resampled:
                uniform = float(rng.random())
                cumulative = np.cumsum(weights)
                cumulative[-1] = 1.
                indices = np.searchsorted(cumulative, (np.arange(n) + uniform) / n, side="right")
                lattice, values, ancestors = lattice[indices], values[indices], ancestors[indices]
                latents, weights = lattice / M, np.full(n, 1 / n)
            fields(event, {"context": "SUPPORT_CONDITIONING" if is_support else "BRIDGE",
                "bridge_index": None if is_support else len(bridges) - 1, "beta": beta,
                "resampled": resampled, "uniform": uniform, "indices": indices.tolist(),
                "weights_before": before, "weights_after": weights.tolist(), "ancestors_before": old_ancestors,
                "ancestors_after": ancestors.tolist(), "pre_ess": pre_ess, "post_ess": numerical.ess(weights)})
            if is_support:
                support.update(resampled=resampled, post_resample_ess=numerical.ess(weights))
                phase = "bridge"
            else:
                bridges[-1].update(resampled=resampled, post_resample_ess=numerical.ess(weights))
                phase, index, coordinate = "move", 0, 0
        elif kind == "move":
            need("ordered particle-coordinate proposal", phase == "move" and index < n and coordinate < dimension)
            exact_lattice("previous integer state", event["previous_lattice"], lattice[index])
            fields(event, {"bridge_index": len(bridges) - 1, "index": index, "coordinate_index": coordinate,
                "beta": beta, "previous_latent": latents[index].tolist(),
                "previous_log_likelihood": float(values[index]) if math.isfinite(values[index]) else None,
                "previous_zero_likelihood": bool(np.isneginf(values[index])), "ancestor": int(ancestors[index]),
                "log_prior_ratio": 0., "log_proposal_ratio": 0.})
            mixture = float(rng.random())
            if mixture < .1:
                proposal = np.asarray([rng.integers(0, int(b)) for b in bounds], dtype=np.int64)
                delta, kernel = None, "CONDITIONAL_PRIOR_UNIFORM"
            else:
                radius = int(bounds[coordinate]) // 10
                delta = int(rng.integers(-radius, radius + 1))
                proposal, kernel = lattice[index].copy(), "COORDINATE_INTEGER"
                proposal[coordinate] += delta
            out = bool(np.any(proposal < 0) or np.any(proposal >= bounds))
            exact_lattice("independently regenerated integer proposal", event["proposal_lattice"], proposal)
            fields(event, {"mixture_uniform": mixture, "kernel": kernel, "integer_delta": delta,
                "proposal_latent": (proposal / M).tolist(), "out_of_bounds": out})
            attempted += 1
            bridges[-1]["moves_attempted"] += 1
            if out:
                fields(event, {"status": "OUT_OF_BOUNDS", "accepted": False, "accept_uniform": None,
                    "evaluation_count_before": evaluations, "evaluation_count_after": evaluations})
                outside += 1
                bridges[-1]["out_of_bounds_rejections"] += 1
                advance_move()
                continue
            if evaluations == evaluation_limit:
                fields(event, {"status": "BUDGET_NOT_ATTEMPTED", "error": "EvaluationLimit: branch callback allocation exhausted",
                    "accepted": None, "accept_uniform": None, "log_ratio_kind": "UNCOMPUTED"})
                callback(event, proposal / M)
                phase = "failure"
                continue
            value = callback(event, proposal / M)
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
                lattice[index], latents[index], values[index] = proposal, proposal / M, value
                accepted += 1
                bridges[-1]["moves_accepted"] += 1
            advance_move()
        elif kind == "finish":
            status = event["status"]
            if status == "COMPLETE":
                need("complete beta one with closed coordinate sweep", phase == "bridge" and beta == 1 and failure is None)
                expected_error = None
            elif status == "NO_SUPPORT":
                need("empty sample support is unresolved", phase == "support" and np.all(np.isneginf(values)))
                expected_error = "all conditional-prior particles have zero likelihood; evidence unresolved"
            elif status == "UNRESOLVED_BRIDGE_LIMIT":
                need("retained bridge bound", phase == "bridge" and len(bridges) == 16 and beta < 1)
                expected_error = "temperature path did not reach one"
            elif status == "UNRESOLVED_CESS":
                need("unresolved numerical temperature step", phase == "bridge" and numerical.next_beta(beta, weights, values) <= beta)
                expected_error = "no positive numerical temperature increment"
            else:
                need("retained callback/budget failure", phase == "failure" and failure is not None)
                expected_status = "BUDGET_STOPPED" if failure[0] == "EvaluationLimit" else "UNRESOLVED_LIKELIHOOD"
                need("actual failure status", status == expected_status)
                expected_error = failure[1] if expected_status == "BUDGET_STOPPED" else ": ".join(failure)
                if bridges:
                    bridges[-1].update(previous.diagnostics(branch, latents, weights, ancestors))
            final = {"branch_id": branch, "n_particles": n, "dimension": dimension,
                "bounds": bounds.tolist(), "domain_mass": mass, "lattice": lattice.tolist(),
                "status": status, "error": expected_error, "latents": latents.tolist(), "weights": weights.tolist(),
                "log_likelihood": [float(v) if math.isfinite(v) else None for v in values],
                "zero_likelihood_flags": np.isneginf(values).tolist(), "evaluated_flags": (~np.isnan(values)).tolist(),
                "ancestors": ancestors.tolist(), "beta": beta, "log_evidence": None if status == "NO_SUPPORT" else log_z,
                "evidence_estimable": status == "COMPLETE", "evaluation_count": evaluations,
                "moves_attempted": attempted, "moves_accepted": accepted, "out_of_bounds_rejections": outside,
                **previous.diagnostics(branch, latents, weights, ancestors)}
            exact_lattice("exact final lattice", event["lattice"], lattice)
            fields(event, final)
            result = {**final, "bridges": bridges, "support_conditioning": support}
        else:
            raise ValueError("unsupported lattice transition " + kind)
    need("exact retained callback count", evaluations == len(calls))
    return {"finished": result is not None, "sampler": result, "verified_transition_count": verified}


def panel_identity(index):
    need("one of the twelve declared panels", isinstance(index, int) and 0 <= index < 12)
    ii, rem = divmod(index, 4)
    di, ni = divmod(rem, 2)
    return ii, di, prefix.ISSUES[ii], prefix.DESIGNS[di], (32, 64)[ni]


def analyse(full, config, visible, population, base, streams, progress, panel_index, check=lambda: None):
    ii, di, issue, design, n = panel_identity(panel_index)
    need("exactly one assigned panel", full["panel_index"] == panel_index and len(full["panels"]) == 1)
    row, identifier = full["panels"][0], f"P{panel_index:03d}"
    for name, value in (("panel_id", identifier), ("event_id", "TUNE_00"), ("issue_time_s", issue),
                        ("design_id", design), ("n_particles", n), ("initial_seed", 619041),
                        ("initial_draw_order", list(BRANCHES))):
        equal("fixed assigned panel " + name, row[name], value)
    verify_restriction(visible, base, issue, design)
    initial, horizons = initial_lattice(issue), prefix.prefix_horizons(visible)
    equal("unchanged causal visible horizons", full["prefix_horizons_s"], {t: str(h) for t, h in horizons.items()})
    sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    cache, bounds = {}, row["stream_ranges"]
    previous.verify_forwards(previous.range_stream(streams["forward"], bounds["forward"], 0, identifier, check),
                             cache, set(), visible, horizons, population, base, progress, check)
    calls, _ = previous.range_rows(streams["likelihood"], bounds["likelihood"], 0, identifier, check)
    traces, _ = previous.range_rows(streams["transition"], bounds["transition"], 0, identifier, check)
    for index, call in enumerate(calls):
        need("actual panel callback ordering", call["global_callback_index"] == index)
    for group in (calls, traces):
        need("fixed conditional branch order", all(r["branch_id"] in BRANCHES for r in group)
             and [r["branch_id"] for r in group] == sorted([r["branch_id"] for r in group], key=BRANCHES.index))
    verified = {}
    for bi, branch in enumerate(BRANCHES):
        branch_calls = [r for r in calls if r["branch_id"] == branch]
        branch_trace = [r for r in traces if r["branch_id"] == branch]
        if not branch_trace:
            need("unstarted branch has no saved result", not branch_calls and branch not in row["branches"])
            continue
        seed = [619201, n, ii, di, bi]
        equal("fixed branch RNG identity", row["move_seed"][branch], seed)
        previous.verify_calls(branch_calls, cache, branch, (issue, design), visible[(issue, design)],
                              horizons[issue], sigma, jam, progress, check)
        replayed = replay(branch_trace, branch_calls, branch, n, initial[branch][:n],
                          np.random.default_rng(np.random.SeedSequence(seed)), n * (1 + 16 * DIMENSIONS[branch]),
                          issue, check)
        progress["verified_transition_count"] += replayed["verified_transition_count"]
        if replayed["finished"]:
            equal("independently replayed conditional result", row["branches"][branch], replayed["sampler"])
            verified[branch] = replayed["sampler"]
        else:
            need("unfinished trace cannot have final result", branch not in row["branches"])
    posterior = previous.verify_forecasts(row, verified, cache, issue, check)
    if row["error"] is None:
        equal("independent evidence mixture and forecasts", row["posterior"], posterior)
        need("panel completion requires both branches and all forecasts",
             (row["status"] == "COMPLETE") == (posterior["status"] == "COMPLETE"))
    else:
        need("failed panel remains partial", row["status"] == "PARTIAL"
             and row["posterior"]["status"] == "PARTIAL_FORECAST_OR_EVIDENCE")
        for name in ("branch_mass", "log_branch_evidence", "weights"):
            if name in row["posterior"]:
                equal("partial evidence " + name, row["posterior"][name], posterior[name])
        equal("retained forecast prefix", row["posterior"]["targets"], [r["targets"] for r in row["forecasts"]])
    for name, stream in streams.items():
        need("no extra " + name + " records", next(stream, None) is None)
        equal("actual stream count " + name, bounds[name][1], full["stream_line_counts"][name])
    equal("retained callback count", progress["verified_callback_count"], full["likelihood_callback_count"])
    need("retained physical attempts bounded by actual attempts",
         progress["new_prefix_record_count"] <= full["new_prefix_solution_count"]
         and progress["new_full_record_count"] <= full["new_full_horizon_solution_count"])
    progress["forward_records_not_retained_count"] = full["new_exact_solution_count"] - progress["new_forward_record_count"]
    if full["all_requested_checks_passed"]:
        need("complete run retains every forward", progress["forward_records_not_retained_count"] == 0)
    brief = previous.panel_brief(row, verified, posterior)
    for branch, record in verified.items():
        brief["branches"][branch].update({k: record[k] for k in ("domain_mass", "bounds", "out_of_bounds_rejections")})
    progress["panels"].append(brief)
    progress.update(verified_panel_count=1, verified_partial=True)
    return {k: row[k] for k in ("panel_id", "panel_index", "issue_time_s", "design_id", "n_particles")} | {"posterior": posterior}


def validate_config(config):
    need("fixed original inference information", config["event_id"] == "TUNE_00"
         and config["issue_times_s"] == prefix.ISSUES and config["observation_designs"] == prefix.DESIGNS
         and config["particle_counts"] == [32, 64] and config["input_path"] == "dataset-results/inference-inputs.json"
         and config["evaluation_labels_opened"] is False)
    need("fixed atom prior", [(b["branch_id"], b["prior_mass"], b["dimension"]) for b in config["branches"]]
         == [("ZERO", .25, 3), ("POSITIVE", .75, 4)])
    need("original fixed seed numbers", config["initial_prior_seed"] == 619041
         and config["move_seed_components"] == [619201, "PARTICLE_COUNT", "ISSUE_INDEX", "DESIGN_INDEX", "BRANCH_INDEX"])
    need("fixed column-wise initial lattice draws", config["initial_draw_order"]
         == "ONE_GENERATOR_ZERO_THEN_POSITIVE_COORDINATE_COLUMNS_OF_64"
         and config["initial_32_is_prefix_of_initial_64_in_each_branch"] is True)
    method = {"id": "CONDITIONED_U53_COORDINATE_RESAMPLE_MOVE_SMC", "lattice_size": M,
        "each_panel_and_branch_starts_from_prior": True, "conditional_ess_target_fraction": .8,
        "maximum_tempering_bridges": 16, "tempering_bisections": 40, "resampling_ess_fraction": .5,
        "coordinate_sweeps_per_bridge": 1, "coordinate_step_width_fraction": "1/10",
        "independent_uniform_mixture_probability": .1, "sweep_order": "PARTICLE_THEN_COORDINATE",
        "out_of_domain_proposal": "REJECT_WITHOUT_LIKELIHOOD_OR_ACCEPTANCE_DRAW",
        "branch_evidence_includes_domain_mass_once": True,
        "branch_evidence_includes_initial_support_fraction": True,
        "zero_sample_support_proves_zero_branch_evidence": False}
    for key, value in method.items():
        equal("fixed lattice method " + key, config["method"][key], value)
    budget = {"threads": 1, "panel_count": 12, "panel_cb_per_particle": 114,
        "panel_forecast_per_particle": 2, "panel_new_continuous_per_particle": 116,
        "constructor_wall_seconds_by_particle_count": {"32": 900, "64": 1800},
        "independent_wall_seconds_by_particle_count": {"32": 900, "64": 1800},
        "maximum_likelihood_callback_evaluations": 65664, "maximum_new_prefix_solutions": 65664,
        "maximum_new_full_horizon_solutions": 1152, "maximum_new_continuous_solutions": 66816,
        "maximum_new_ctm_solutions": 0, "maximum_constructor_wall_seconds": 16200,
        "maximum_independent_wall_seconds": 16200, "maximum_wall_seconds_per_forward": 15,
        "maximum_segments_and_root_events_per_forward": 20000, "maximum_peak_rss_mib": 512}
    for key, value in budget.items():
        equal("fixed lattice budget " + key, config["budget"][key], value)
    domain = {"branch": "ZERO", "issue_time_s": "2170", "channel_id": "COUNT_SINK",
        "interval_start_s": "1530", "observed_at_s": "1545", "latest_available_at_s": "1550",
        "positive_visible_count_required": True, "strict_first_restoration_before_s": "1536",
        "maximum_first_coordinate_numerator": 13, "maximum_first_coordinate_denominator": 85,
        "lattice_count_formula": "CEIL_13_TIMES_2_POW_53_OVER_85", "complete_support_characterization": False}
    equal("fixed necessary domain, not complete support", config["necessary_domain"], domain)
    need("fixed original comparison tolerances",
         config["numerical_comparison"]["maximum_each_marginal_wasserstein_1_difference"] == .02
         and config["numerical_comparison"]["maximum_each_central_95_interval_endpoint_difference"] == .05)


def small_summary(output):
    summary = deepcopy(output)
    columns = ["beta_before", "beta_after", "conditional_ess", "pre_weight_ess", "post_weight_ess",
        "post_resample_ess", "resampled", "log_evidence_before", "log_evidence_increment", "log_evidence_after",
        "moves_attempted", "moves_accepted", "moves_expected", "moves_completed", "ess", "unique_ancestors",
        "out_of_bounds_rejections",
        "unique_latents", "unique_supply_parameters", "positive_weight_particles",
        "positive_weight_unique_ancestors", "positive_weight_unique_supply_parameters"]
    summary["bridge_diagnostic_columns"] = columns
    for panel in summary["panels"]:
        for branch in panel["branches"].values():
            branch["bridge_diagnostics"] = [[row.get(k) for k in columns] for row in branch.pop("bridges")]
    return summary


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("lattice readout requires its admitted server allocation")
    import resource
    import signal
    _, _, issue, design, n = panel_identity(args.panel_index)
    wall = 900 if n == 32 else 1800
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, error, verified = monotonic(), None, None
    output = {k: 0 for k in ("new_forward_record_count", "new_prefix_record_count", "new_full_record_count",
        "unresolved_physical_readout_count", "completed_physical_readout_count", "checked_physical_interval_count",
        "verified_callback_count", "verified_transition_count", "verified_panel_count")}
    output.update(panels=[], verified_partial=False, numerical_agreement=None)
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > wall or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise RuntimeError(f"independent lattice panel {wall} s/512 MiB budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        validate_config(config)
        population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
        need("unchanged initial supply loss time", Q(population["population"]["onset_s"]) == 1200)
        base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
        need("declared dataset", args.dataset_dir.name == Path(config["dataset_run_dir"]).name)
        visible = prefix.select_inputs(json.loads((args.dataset_dir / config["input_path"]).read_text(encoding="utf-8")),
                                       config, population, base)
        full = json.loads((args.input_dir / "smc-readout.json").read_text(encoding="utf-8"))
        summary = json.loads((args.input_dir / "smc-summary.json").read_text(encoding="utf-8"))
        for record in (full, summary):
            need("current source allocation and panel identity", record["source_commit"] == args.source_commit
                 and record["environment"]["measurement_allocation_id"] == args.allocation_id
                 and record["scope"] == config["scope"] and record["panel_index"] == args.panel_index)
            need("no evaluation labels", record["evaluation_labels_opened"] is False)
        for key in ("all_requested_checks_passed", "scientific_status", "error", "likelihood_callback_count",
                    "new_prefix_solution_count", "new_full_horizon_solution_count", "new_exact_solution_count",
                    "new_ctm_solution_count", "stream_line_counts", "prefix_horizons_s", "necessary_domain_observation"):
            equal("same constructor receipt " + key, summary[key], full[key])
        for name in ("input_path", "population_design_path", "base_design_path", "event_id"):
            equal("fixed inference binding " + name, full[name], config[name])
        need("bounded per-panel new prefixes and forecasts", full["new_ctm_solution_count"] == 0
             and full["likelihood_callback_count"] <= 114 * n and full["new_prefix_solution_count"] <= 114 * n
             and full["new_full_horizon_solution_count"] <= 2 * n
             and full["new_exact_solution_count"] == full["new_prefix_solution_count"] + full["new_full_horizon_solution_count"])
        output.update(constructor_error=full["error"], constructor_new_exact_solution_count=full["new_exact_solution_count"],
            constructor_elapsed_seconds=full["elapsed_seconds"], constructor_peak_rss_mib=full["peak_rss_mib"],
            prefix_physical_cost_seconds=full["prefix_physical_cost_seconds"], full_physical_cost_seconds=full["full_physical_cost_seconds"])
        streams = {k: previous.jsonl(args.input_dir / filename, guard) for k, filename in
                   {"forward": "forward-records.jsonl", "likelihood": "likelihood-calls.jsonl", "transition": "transitions.jsonl"}.items()}
        verified = analyse(full, config, visible, population, base, streams, output, args.panel_index, guard)
        within = full["elapsed_seconds"] <= wall and full["peak_rss_mib"] <= 512
        output.update(constructor_within_budget=within, all_requested_checks_passed=within
            and full["all_requested_checks_passed"] is True and full["error"] is None
            and verified["posterior"]["status"] == "COMPLETE" and output["unresolved_physical_readout_count"] == 0)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and output.get("all_requested_checks_passed") is True
    metadata = {"source_commit": args.source_commit, "allocation_id": args.allocation_id,
        "panel_index": args.panel_index, "issue_time_s": issue,
        "design_id": design, "n_particles": n, "environment": finite.environment(args.allocation_id), "error": error,
        "all_requested_checks_passed": complete, "scientific_status": "LATTICE_SMC_INDEPENDENT_COMPLETE" if complete else "PARTIAL",
        "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024, "evaluation_labels_opened": False,
        "scores_computed": False, "old_physical_readouts_repeated": False, "new_ctm_solution_count": 0,
        "formal_rplus_result_changed": False, "rw2700_enabled": False, "strong_r_calibration_or_pinn_claim": False}
    if "config" in locals():
        metadata["scope"] = config["scope"]
    finite.write_new(args.output_dir / "verified-panel.json", {**metadata, "panel": verified})
    finite.write_new(args.output_dir / "independent-readout.json", {**output, **metadata})
    with (args.output_dir / "independent-summary.json").open("x", encoding="utf-8") as handle:
        json.dump({**small_summary(output), **metadata}, handle, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    print(json.dumps({"all_requested_checks_passed": complete, "panel_index": args.panel_index, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "dataset-dir", "input-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--panel-index", type=int, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
