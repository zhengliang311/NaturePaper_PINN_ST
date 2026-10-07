#!/usr/bin/env python3
"""Independent streaming server readout of bounded traffic-supply SMC.

Neither the SMC sampler nor the new constructor is imported. Old dataset
physics is not rechecked. New forward curves and every random transition are
read independently; incomplete evidence and numerical disagreement remain.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
from itertools import groupby
import json
import math
import os
from pathlib import Path
import platform
from time import monotonic

import numpy as np

import analyze_t1_independent_supply_probability as probability
from analyze_t1_two_signal_supply_loss_reference import verify_reference_arm

ROOT = Path(__file__).resolve().parents[1]
finite, need, equal = probability.finite, probability.need, probability.equal


def parameters(latent, onset="1200"):
    gate, a0, d1, u, d2 = [Q.from_float(float(v)) for v in latent]
    atom = gate < Q(1, 4)
    initial, start = Q(0) if atom else a0, Q(onset)
    first = start + 180 + 1020 * d1
    return {"onset_s": str(start), "t1_s": str(first), "t2_s": str(first + 120 + 780 * d2),
            "a0": str(initial), "a1": str(initial + (1 - initial) * u), "initial_zero_atom": atom,
            "sampling_rule": "UNIT_CUBE_BINARY64_APPROXIMATION_TO_IDEAL_UNIFORM_PRIOR"}


def key_of(p):
    return tuple(p[k] for k in ("onset_s", "a0", "t1_s", "a1", "t2_s"))


def ess(weights):
    return 1 / math.fsum(float(w) ** 2 for w in weights)


def cess(weights, values, delta):
    if delta == 0:
        return float(len(weights))
    selected = [(w, v) for w, v in zip(weights, values) if w > 0 and math.isfinite(v)]
    if not selected:
        return 0.
    maximum = max(v for _, v in selected)
    factors = np.exp(delta * (np.array([v for _, v in selected]) - maximum))
    first = math.fsum(float(w * g) for (w, _), g in zip(selected, factors))
    second = math.fsum(float(w * g * g) for (w, _), g in zip(selected, factors))
    return len(weights) * first ** 2 / second


def next_beta(beta, weights, values):
    remaining, target = 1 - beta, .8 * len(weights)
    if cess(weights, values, remaining) >= target:
        return 1.
    left, right = 0., remaining
    for _ in range(40):
        middle = (left + right) / 2
        if cess(weights, values, middle) >= target:
            left = middle
        else:
            right = middle
    return beta + left


def weight_update(weights, values, delta):
    with np.errstate(divide="ignore"):
        log_values = np.log(weights) + delta * np.array(values)
    mask = np.isfinite(log_values)
    need("nonempty weighted finite likelihood support", bool(np.any(mask)))
    result = np.zeros(len(weights))
    result[mask] = np.exp(log_values[mask] - max(log_values[mask]))
    return result / math.fsum(map(float, result))


def diagnostics(latents, weights, ancestors):
    atom = [z[0] < .25 for z in latents]
    return {"ess": ess(weights), "unique_ancestors": len(set(map(int, ancestors))),
            "unique_latents": len(set(tuple(z) for z in latents)),
            "unique_supply_parameters": len({key_of(parameters(z)) for z in latents}),
            "atom_occupancy": sum(atom),
            "atom_probability": math.fsum(float(w) for w, a in zip(weights, atom) if a)}


def select_inputs(contents, config):
    result = {}
    for row in contents["panels"]:
        if row["event_id"] != config["event_id"]:
            continue
        need("truth-free canonical tune inputs", set(row) == {"event_id", "role", "issue_time_s", "design_id", "observation_panel"}
             and row["role"] == "tune")
        key, panel = (str(row["issue_time_s"]), row["design_id"]), row["observation_panel"]
        need("no duplicate canonical input", key not in result)
        need("only registered input panel fields", set(panel) == {"issue_time_s", "design_id", "report", "observations", "phase_history", "known_fixed_timing_plan"})
        issue = float(Q(key[0]))
        need("input time and scheme", panel["issue_time_s"] == issue and panel["design_id"] == key[1])
        need("visible report", float(Q(panel["report"]["available_at_s"])) <= issue
             and panel["report"]["severity"] == "UNKNOWN" and panel["report"]["clearance_or_recovery"] == "UNKNOWN")
        need("visible detector and executed phase records", all(r["observed_at_s"] <= issue and r["available_at_s"] <= issue
             for r in panel["observations"]) and all(r["end_s"] <= issue and r["available_at_s"] <= issue for r in panel["phase_history"]))
        result[key] = panel
    need("six canonical input panels", set(result) == {(t, d) for t in config["issue_times_s"] for d in config["observation_designs"]})
    return result


def jsonl(path, check=lambda: None):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            check()
            yield json.loads(line)


def verify_forwards(rows, visible, population, base, check=lambda: None, emit=lambda row: None):
    """One complete new record in memory; retain only small prediction arrays."""
    cache, physical_keys, completed, unresolved = {}, set(), 0, 0
    for entry in rows:
        check()
        identifier, p, record = entry["forward_id"], entry["parameters"], entry["record"]
        need("ordered new forward IDs", identifier == f"F{len(cache):05d}" and len(cache) < 9792)
        equal("forward parameters retained separately", record["parameters"], p)
        cuts = ["0", p["onset_s"], p["t1_s"], p["t2_s"], base["horizon_seconds"]]
        stages = [{"start_s": a, "end_s": b, "capacity_fraction": c}
                  for a, b, c in zip(cuts[:-1], cuts[1:], ["1", p["a0"], p["a1"], "1"])]
        equal("independent capacity stages", record["capacity_stages"], stages)
        need("new exact forward retained", record["new_exact_solution"] is True)
        if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
            need("unresolved physical output retains its failure", record["error"] is not None)
            cache[identifier] = {"parameters": p, "error": record["error"]}
            unresolved += 1
            emit({"forward_id": identifier, "physical_checks_passed": False, "error": record["error"]})
            continue
        need("completed forward within fixed individual budget", record["elapsed_seconds"] <= 15
             and record["analytic_event_count"] <= 20000 and record["error"] is None)
        need("physical cache never resolves the same tuple twice", key_of(p) not in physical_keys)
        physical_keys.add(key_of(p))
        altered = deepcopy(base)
        next(a for a in altered["arms"] if a["arm_id"] == "EVENT_INTERNAL_CLOSURE")["capacity_stages"] = stages
        report = verify_reference_arm(record, altered, "EVENT_INTERNAL_CLOSURE", check)
        curves = report["curves"]
        cache[identifier] = {"parameters": p, "error": None,
            "means": {key: [finite.predict(curves, row, base) for row in panel["observations"]] for key, panel in visible.items()},
            "targets": {issue: finite.targets(record, curves, issue, population, base) for issue in population["issue_times_s"]}}
        completed += 1
        emit({"forward_id": identifier, "physical_checks_passed": True, "error": None, **report["summary"]})
        del report, curves, record, entry
    return cache, {"new_forward_record_count": len(cache), "completed_physical_readout_count": completed,
                   "unresolved_forward_record_count": unresolved, "all_independent_physical_checks_passed": unresolved == 0}


def verify_calls(rows, cache, panel, key, sigma, jam, check=lambda: None):
    result = []
    for index, call in enumerate(rows, 1):
        check()
        need("ordered callback records", call["call_index"] == index)
        if call["error"] is None:
            identifier = call["forward_id"]
            need("callback has a completed new forward", identifier in cache and cache[identifier]["error"] is None)
            equal("latent to physical supply mapping", cache[identifier]["parameters"], parameters(call["latent"]))
            means = cache[identifier]["means"][key]
            equal("independent callback physical means", call["means"], means)
            value = probability.log_likelihood(panel["observations"], means, sigma, jam)
            equal("independent observation likelihood", call["log_likelihood"], value if math.isfinite(value) else None)
            need("exact zero likelihood retained", call["zero_likelihood"] == (value == -math.inf))
        else:
            need("failed callback not replaced with a numerical likelihood", call["log_likelihood"] is None
                 and call["zero_likelihood"] is False)
        result.append(call)
    return result


def replay(transitions, calls, n, initial, rng, evaluation_limit, check=lambda: None):
    """Trace-driven independent state/RNG replay, never a call to the sampler."""
    latents, weights, values = np.array(initial, copy=True), np.full(n, 1 / n), np.full(n, np.nan)
    ancestors, beta, evaluations, attempted, accepted = np.arange(n), 0., 0, 0, 0
    bridges, support, phase, index, failure = [], None, "start", 0, None
    finished, recorded_finish = False, None

    def fields(event, expected):
        for key, value in expected.items():
            equal("independent " + event["event"] + "." + key, event[key], value)

    def callback(event, latent):
        nonlocal evaluations
        before = evaluations
        if evaluations == evaluation_limit:
            fields(event, {"evaluation_count_before": before, "evaluation_count_after": before,
                           "likelihood_status": "NOT_EVALUATED"})
            return None, "likelihood callback evaluation limit reached"
        need("retained callback for attempted likelihood", evaluations < len(calls))
        call = calls[evaluations]
        equal("callback latent follows exact proposal", call["latent"], list(map(float, latent)))
        evaluations += 1
        fields(event, {"evaluation_count_before": before, "evaluation_count_after": evaluations})
        if call["error"] is not None:
            error = call["error"]["type"] + ": " + call["error"]["message"]
            fields(event, {"likelihood_status": "ERROR", "error": error})
            return None, error
        value = -math.inf if call["zero_likelihood"] else call["log_likelihood"]
        fields(event, {"likelihood_status": "ZERO" if value == -math.inf else "FINITE", "error": None})
        return value, None

    for sequence, event in enumerate(transitions):
        check()
        need("no events after finish and ordered sequence", not finished and event["sequence"] == sequence)
        kind = event["event"]
        if kind == "start":
            need("one initial start", phase == "start")
            fields(event, {"n_particles": n, "evaluation_limit": evaluation_limit, "bridge_limit": 16,
                "global_mixture_probability": .1, "initial_latents": initial.tolist(), "conditional_ess_target_fraction": .8,
                "resampling_ess_fraction": .5, "tempering_bisections": 40, "reflected_gaussian_sigma": .1, "moves_per_bridge": 1})
            phase = "initial"
        elif kind == "initial":
            need("ordered initial callback", phase == "initial" and index < n)
            fields(event, {"index": index, "latent": latents[index].tolist()})
            value, failure = callback(event, latents[index])
            if failure is None:
                values[index] = value
                fields(event, {"log_likelihood": value if math.isfinite(value) else None, "zero_likelihood": value == -math.inf})
                index += 1
                if index == n:
                    phase = "support" if not np.all(np.isfinite(values)) else "bridge"
            else:
                phase = "failure"
        elif kind == "support_conditioning":
            need("hard support update only after initial likelihoods", phase == "support" and np.any(np.isfinite(values)))
            finite_flags, before = np.isfinite(values), weights.tolist()
            weights = finite_flags.astype(float) / int(np.sum(finite_flags))
            support = {"pre_ess": float(n), "post_weight_ess": ess(weights), "zero_count": int(np.sum(~finite_flags))}
            fields(event, {"beta": 0., "weights_before": before, "weights_after": weights.tolist(),
                           "finite_flags": finite_flags.tolist(), **support})
            phase = "resample_support"
        elif kind == "bridge":
            need("bridge follows complete previous sweep", phase == "bridge" and beta < 1 and len(bridges) < 16)
            nxt, before = next_beta(beta, weights, values), weights.tolist()
            need("positive next bridge", nxt > beta)
            row = {"beta_before": beta, "beta_after": nxt, "conditional_ess": cess(weights, values, nxt - beta), "pre_weight_ess": ess(weights)}
            weights = weight_update(weights, values, nxt - beta)
            beta = nxt
            row["post_weight_ess"] = ess(weights)
            fields(event, {"bridge_index": len(bridges), "weights_before": before, "weights_after": weights.tolist(),
                           "log_likelihood": [float(v) if math.isfinite(v) else None for v in values],
                           "zero_likelihood_flags": np.isneginf(values).tolist(), **row})
            row.update(moves_attempted=0, moves_accepted=0)
            bridges.append(row)
            phase = "resample_bridge"
        elif kind == "resample":
            need("resampling follows weight update", phase in ("resample_support", "resample_bridge"))
            is_support, before, old_ancestors = phase == "resample_support", weights.tolist(), ancestors.tolist()
            resampled, uniform, indices = ess(weights) < .5 * n, None, np.arange(n)
            if resampled:
                uniform = float(rng.random())
                cumulative = np.cumsum(weights)
                cumulative[-1] = 1.
                indices = np.searchsorted(cumulative, (np.arange(n) + uniform) / n, side="right")
                latents, values, ancestors = latents[indices], values[indices], ancestors[indices]
                weights = np.full(n, 1 / n)
            fields(event, {"context": "SUPPORT_CONDITIONING" if is_support else "BRIDGE",
                           "bridge_index": None if is_support else len(bridges) - 1, "beta": beta,
                           "resampled": resampled, "uniform": uniform, "indices": indices.tolist(),
                           "ancestors_before": old_ancestors, "ancestors_after": ancestors.tolist(),
                           "weights_before": before, "weights_after": weights.tolist(), "post_ess": ess(weights)})
            if is_support:
                support.update(resampled=resampled, post_resample_ess=ess(weights), unique_ancestors=len(set(ancestors)))
                phase = "bridge"
            else:
                bridges[-1].update(resampled=resampled, post_resample_ess=ess(weights))
                phase, index = "move", 0
        elif kind == "move":
            need("one ordered MH move per particle and bridge", phase == "move" and index < n)
            fields(event, {"bridge_index": len(bridges) - 1, "index": index, "beta": beta,
                "previous_latent": latents[index].tolist(), "previous_log_likelihood": float(values[index]) if math.isfinite(values[index]) else None,
                "previous_zero_likelihood": bool(np.isneginf(values[index])), "ancestor": int(ancestors[index])})
            if evaluations == evaluation_limit:
                need("budget stops before any proposal draw", event["status"] == "BUDGET_NOT_ATTEMPTED")
                fields(event, {"mixture_uniform": None, "proposal_raw": None, "proposal_latent": None, "accept_uniform": None})
                _, failure = callback(event, latents[index])
                phase = "failure"
                continue
            mixture = float(rng.random())
            raw = rng.random(5) if mixture < .1 else rng.normal(0., .1, 5)
            folded = np.mod(latents[index] + raw, 2.)
            proposal = raw if mixture < .1 else np.where(folded <= 1, folded, 2 - folded)
            fields(event, {"mixture_uniform": mixture, "kernel": "INDEPENDENT_UNIFORM" if mixture < .1 else "REFLECTED_GAUSSIAN",
                           "proposal_raw": raw.tolist(), "proposal_latent": proposal.tolist()})
            attempted += 1
            bridges[-1]["moves_attempted"] += 1
            value, failure = callback(event, proposal)
            if failure is not None:
                need("failed MH callback is retained", event["status"] == "ERROR" and event["accept_uniform"] is None)
                phase = "failure"
                continue
            log_ratio = beta * (value - values[index]) if math.isfinite(value) else -math.inf
            uniform = float(rng.random())
            take = math.isfinite(value) and (uniform == 0 or math.log(uniform) <= min(0., log_ratio))
            fields(event, {"status": "COMPLETE", "proposal_log_likelihood": value if math.isfinite(value) else None,
                           "proposal_zero_likelihood": value == -math.inf, "accept_uniform": uniform,
                           "log_ratio": float(log_ratio) if math.isfinite(log_ratio) else None,
                           "log_ratio_kind": "FINITE" if math.isfinite(log_ratio) else "POS_INF" if log_ratio > 0 else "NEG_INF",
                           "accepted": bool(take)})
            if take:
                latents[index], values[index] = proposal, value
                accepted += 1
                bridges[-1]["moves_accepted"] += 1
            index += 1
            if index == n:
                bridges[-1].update(diagnostics(latents, weights, ancestors))
                phase = "bridge"
        elif kind == "finish":
            status = event["status"]
            if status == "COMPLETE":
                need("complete means beta one and completed sweep", phase == "bridge" and beta == 1 and failure is None)
            elif status == "NO_SUPPORT":
                need("no support means all initial likelihoods zero", phase == "support" and np.all(np.isneginf(values)))
            elif status == "UNRESOLVED_BRIDGE_LIMIT":
                need("bridge limit reached without beta one", phase == "bridge" and len(bridges) == 16 and beta < 1)
            elif status == "UNRESOLVED_CESS":
                need("no positive CESS bridge retained", phase == "bridge" and next_beta(beta, weights, values) <= beta)
            else:
                need("unfinished callback or budget failure retained", phase == "failure" and failure is not None
                     and status in ("BUDGET_STOPPED", "UNRESOLVED_LIKELIHOOD"))
                if status == "BUDGET_STOPPED" and bridges:
                    bridges[-1].update(diagnostics(latents, weights, ancestors))
            final = {"latents": latents.tolist(), "weights": weights.tolist(), "ancestors": ancestors.tolist(),
                "log_likelihood": [float(v) if math.isfinite(v) else None for v in values],
                "zero_likelihood_flags": np.isneginf(values).tolist(), "evaluated_flags": (~np.isnan(values)).tolist(),
                "beta": beta, "evaluation_count": evaluations, "moves_attempted": attempted, "moves_accepted": accepted,
                **diagnostics(latents, weights, ancestors)}
            fields(event, final)
            need("callback failure message retained", failure is None or event["error"] == failure)
            recorded_finish = {"status": status, "error": event["error"], **final, "bridges": bridges, "support_conditioning": support}
            finished = True
        else:
            raise ValueError("unknown transition event " + kind)
    need("replay consumes exactly all recorded callback calls", evaluations == len(calls))
    return {"finished": finished, "sampler": recorded_finish, "verified_transition_count": sequence + 1 if 'sequence' in locals() else 0}


def wasserstein(atoms_a, weights_a, atoms_b, weights_b):
    cuts = sorted(set(atoms_a + atoms_b))
    return math.fsum((b - a) * abs(math.fsum(w for x, w in zip(atoms_a, weights_a) if x <= a)
        - math.fsum(w for x, w in zip(atoms_b, weights_b) if x <= a)) for a, b in zip(cuts[:-1], cuts[1:]))


def compare_marginals(rows, config):
    comparisons = []
    for issue in config["issue_times_s"]:
        for design in config["observation_designs"]:
            selected = {r["n_particles"]: r for r in rows if r["issue_time_s"] == issue and r["design_id"] == design
                        and r["sampler"]["status"] == "COMPLETE"}
            if set(selected) != {32, 64}:
                comparisons.append({"issue_time_s": issue, "design_id": design, "status": "NOT_EVALUABLE", "targets": []})
                continue
            targets = []
            for component in config["numerical_comparison"]["components"]:
                for index in range(len(selected[32]["targets"][0][component])):
                    atoms = [[t[component][index] for t in selected[n]["targets"]] for n in (32, 64)]
                    weights = [selected[n]["sampler"]["weights"] for n in (32, 64)]
                    intervals = [finite.cdf_interval(a, w) for a, w in zip(atoms, weights)]
                    w1 = wasserstein(*[item for pair in zip(atoms, weights) for item in pair])
                    difference = [abs(a - b) for a, b in zip(*intervals)]
                    targets.append({"component": component, "target_index": index, "wasserstein_1": w1,
                        "central_95_intervals": intervals, "endpoint_differences": difference,
                        "agreement": w1 <= .02 and max(difference) <= .05})
            comparisons.append({"issue_time_s": issue, "design_id": design, "status": "EVALUABLE", "targets": targets,
                                "agreement": all(t["agreement"] for t in targets)})
    return comparisons


def check_design(config):
    need("fixed canonical SMC allocation", config["event_id"] == "TUNE_00" and config["particle_counts"] == [32, 64]
         and config["initial_prior_seed"] == 619041 and config["issue_times_s"] == ["1270", "1470", "2170"]
         and config["move_seed_components"] == [619201, "PARTICLE_COUNT", "ISSUE_INDEX", "DESIGN_INDEX"])
    method = config["method"]
    for key, value in (("conditional_ess_target_fraction", .8), ("maximum_tempering_bridges", 16), ("tempering_bisections", 40),
                       ("resampling_ess_fraction", .5), ("moves_per_bridge", 1), ("reflected_gaussian_sigma_per_latent", .1),
                       ("independent_uniform_mixture_probability", .1)):
        equal("fixed method " + key, method[key], value)
    budget = config["budget"]
    for key, value in (("maximum_likelihood_callback_evaluations", 9792), ("maximum_new_continuous_solutions", 9792),
                       ("maximum_new_ctm_solutions", 0), ("maximum_constructor_wall_seconds", 2700),
                       ("maximum_independent_wall_seconds", 2700), ("maximum_wall_seconds_per_forward", 15),
                       ("maximum_segments_and_root_events_per_forward", 20000), ("maximum_peak_rss_mib", 512), ("threads", 1)):
        equal("fixed budget " + key, budget[key], value)
    equal("fixed marginal W1 comparison", config["numerical_comparison"]["maximum_each_marginal_wasserstein_1_difference"], .02)
    equal("fixed marginal interval comparison", config["numerical_comparison"]["maximum_each_central_95_interval_endpoint_difference"], .05)


def analyse_panels(full, config, visible, labels, cache, call_groups, trace_groups, base, population, check=lambda: None):
    order = [(issue, design, n) for issue in config["issue_times_s"] for design in config["observation_designs"] for n in (32, 64)]
    need("bounded ordered panel prefix", len(full["panels"]) <= 12)
    initial = np.random.default_rng(619041).random((64, 5))
    sigma, jam = float(Q(population["observation_model"]["density_sigma_veh_per_m"])), float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    rows, total_calls, transitions_checked = [], 0, 0
    for row, (issue, design, n) in zip(full["panels"], order):
        check()
        panel_id = f"{config['event_id']}:{issue}:{design}:N{n}"
        for name, value in (("panel_id", panel_id), ("event_id", "TUNE_00"), ("issue_time_s", issue), ("design_id", design), ("n_particles", n)):
            equal("ordered panel " + name, row[name], value)
        key, issue_index, design_index = (issue, design), config["issue_times_s"].index(issue), config["observation_designs"].index(design)
        for name, value in (("issue_index", issue_index), ("design_index", design_index), ("initial_seed", 619041),
                            ("move_seed", [619201, n, issue_index, design_index])):
            equal("actual panel random allocation " + name, row[name], value)
        calls_id, calls = next(call_groups, (None, []))
        trace_id, trace = next(trace_groups, (None, []))
        need("same panel callback/transition groups", calls_id == trace_id == panel_id)
        calls = verify_calls(calls, cache, visible[key], key, sigma, jam, check)
        evaluated = replay(trace, calls, n, initial[:n], np.random.default_rng(np.random.SeedSequence([619201, n, issue_index, design_index])),
                           min(n * 17, 9792 - total_calls), check)
        total_calls += len(calls)
        transitions_checked += evaluated["verified_transition_count"]
        need("retained panel has its finish transition", evaluated["finished"])
        equal("independently replayed complete sampler state", row["sampler"], evaluated["sampler"])
        if row["sampler"]["status"] == "COMPLETE":
            ids = []
            physical_map = {key_of(v["parameters"]): k for k, v in cache.items() if v["error"] is None}
            for z in row["sampler"]["latents"]:
                need("final particle has an actual new forward", key_of(parameters(z)) in physical_map)
                ids.append(physical_map[key_of(parameters(z))])
            atoms = [cache[identifier]["targets"][issue] for identifier in ids]
            equal("actual final particle forward IDs", row["forward_ids"], ids)
            equal("independent final target atoms", row["targets"], atoms)
            if row["score"] is not None:
                equal("evaluation separate after inference", row["score"], finite.scores(atoms, row["sampler"]["weights"], labels[key]))
        else:
            need("incomplete sampler has no pretend target or score", row["forward_ids"] == row["targets"] == [] and row["score"] is None)
        rows.append(row)
    need("callback count matches retained panels", total_calls == full["likelihood_callback_count"])
    need("no unaccounted transition or callback panel", next(call_groups, None) is None and next(trace_groups, None) is None)
    return rows, total_calls, transitions_checked


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("SMC independent readout requires its admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, output, error = monotonic(), {"new_forward_record_count": 0, "completed_physical_readout_count": 0,
        "unresolved_forward_record_count": 0, "verified_partial": False}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 2700 or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise RuntimeError("independent SMC 2700 s/512 MiB budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        check_design(config)
        population = json.loads((ROOT / "configs/physics/t1_independent_supply_probability_development_design.json").read_text(encoding="utf-8"))
        base = json.loads((ROOT / population["base_design_path"]).read_text(encoding="utf-8"))
        dataset = Path(config["dataset_run_dir"])
        source = json.loads((dataset / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
        need("only completed fixed dataset receipt, no old physics replay", source["source_commit"] == config["dataset_source_commit"]
             and source["all_requested_checks_passed"] is True and source["error"] is None)
        visible = select_inputs(json.loads((dataset / config["input_path"]).read_text(encoding="utf-8")), config)
        full = json.loads((args.input_dir / "smc-readout.json").read_text(encoding="utf-8"))
        summary = json.loads((args.input_dir / "smc-summary.json").read_text(encoding="utf-8"))
        for record in (full, summary):
            need("current source/allocation/scope", record["source_commit"] == args.source_commit
                 and record["environment"]["measurement_allocation_id"] == args.allocation_id and record["scope"] == config["scope"])
        for name in ("all_requested_panels_completed", "likelihood_callback_count", "new_exact_solution_count", "new_ctm_solution_count", "error"):
            equal("actual constructor receipt " + name, summary[name], full[name])
        need("no extra traffic or callback allocation", full["new_ctm_solution_count"] == 0
             and full["new_exact_solution_count"] <= 9792 and full["likelihood_callback_count"] <= 9792)
        output.update(constructor_error=full["error"], constructor_forward_attempt_count=full["new_exact_solution_count"])
        with (args.output_dir / "independent-forwards.jsonl").open("x", encoding="utf-8") as handle:
            def save_physical(row):
                handle.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
                handle.flush()
                output["new_forward_record_count"] += 1
                output["completed_physical_readout_count" if row["physical_checks_passed"] else "unresolved_forward_record_count"] += 1
                output["verified_partial"] = True
            cache, physical = verify_forwards(jsonl(args.input_dir / "forward-records.jsonl", guard), visible, population, base, guard,
                                             save_physical)
        output.update(physical)
        need("retained forward records cannot exceed attempted solutions", physical["new_forward_record_count"] <= full["new_exact_solution_count"])
        missing_forwards = full["new_exact_solution_count"] - physical["new_forward_record_count"]
        if full["all_requested_panels_completed"]:
            need("complete constructor has every attempted forward record", missing_forwards == 0)
        output["forward_records_not_retained_count"] = missing_forwards
        targets = json.loads((dataset / config["evaluation_path"]).read_text(encoding="utf-8"))["targets"]
        labels = {(str(r["issue_time_s"]), r["design_id"]): r["evaluation_truth"] for r in targets if r["event_id"] == "TUNE_00" and r["role"] == "tune"}
        rows, calls, transitions = analyse_panels(full, config, visible, labels, cache,
            iter(groupby(jsonl(args.input_dir / "likelihood-calls.jsonl", guard), key=lambda row: row["panel_id"])),
            iter(groupby(jsonl(args.input_dir / "transitions.jsonl", guard), key=lambda row: row["panel_id"])), base, population, guard)
        comparison = compare_marginals(rows, config)
        complete = full["all_requested_panels_completed"] is True and full["error"] is None and len(rows) == 12
        constructor_budget = full["elapsed_seconds"] <= 2700 and full["peak_rss_mib"] <= 512
        complete = complete and constructor_budget and physical["all_independent_physical_checks_passed"] and all(
            r["score"] is not None and r["score"]["status"] == "EVALUABLE" for r in rows)
        agreement = all(r["agreement"] for r in comparison) if all(r["status"] == "EVALUABLE" for r in comparison) else None
        output.update({**physical, "verified_partial": True, "all_requested_checks_passed": complete and missing_forwards == 0,
                  "constructor_error": full["error"], "constructor_within_budget": constructor_budget,
                  "verified_callback_count": calls, "verified_transition_count": transitions,
                  "numerical_agreement": agreement, "marginal_comparisons": comparison,
                  "panels": [{k: r[k] for k in ("panel_id", "issue_time_s", "design_id", "n_particles", "score")}
                      | {k: r["sampler"][k] for k in ("status", "beta", "ess", "unique_ancestors", "unique_latents",
                          "unique_supply_parameters", "atom_occupancy", "atom_probability", "evaluation_count",
                          "moves_attempted", "moves_accepted", "bridges", "support_conditioning", "error")} for r in rows]})
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    metadata = {"source_commit": args.source_commit, "environment": finite.environment(args.allocation_id),
                "scope": "T1_SAME_INFORMATION_R_NUMERICAL_PROTOTYPE_ONLY", "error": error,
                "all_requested_checks_passed": error is None and output.get("all_requested_checks_passed") is True,
                "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
                "formal_rplus_result_changed": False, "rw2700_enabled": False, "strong_r_calibration_pinn_or_real_validation": False}
    metadata["scientific_status"] = "SMC_INDEPENDENT_COMPLETE" if metadata["all_requested_checks_passed"] else "PARTIAL"
    finite.write_new(args.output_dir / "independent-readout.json", {**output, **metadata})
    finite.write_new(args.output_dir / "independent-summary.json", {**output, **metadata})
    print(json.dumps({"all_requested_checks_passed": metadata["all_requested_checks_passed"],
                      "verified_partial": output.get("verified_partial", False), "numerical_agreement": output.get("numerical_agreement"), "error": error}))
    return 0 if metadata["all_requested_checks_passed"] else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
