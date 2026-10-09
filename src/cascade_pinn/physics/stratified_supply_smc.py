"""Separate uniform-prior SMC branches for zero and positive initial capacity.

Only scalar visible likelihood callbacks are accepted here. Reflected Gaussian
coordinates are independent; their product kernel and the prior-uniform
mixture are symmetric on the unit cube. Binary64 draws approximate the declared
uniform prior. Finite-particle zero support is retained as incompleteness.
"""
from __future__ import annotations

from fractions import Fraction as Q
import math

import numpy as np

from .tempered_supply_smc import (
    conditional_ess, effective_sample_size, next_tempering_beta,
    normalized_log_weights, reflect_unit_cube,
)

BRANCHES = ("ZERO", "POSITIVE")
DIMENSIONS = {"ZERO": 3, "POSITIVE": 4}
PRIOR_MASS = {"ZERO": .25, "POSITIVE": .75}


def supply_from_branch_latents(branch_id, latent, onset=1200):
    values = np.asarray(latent, dtype=float)
    if (branch_id not in DIMENSIONS or values.shape != (DIMENSIONS[branch_id],)
            or not np.all(np.isfinite(values)) or np.any((values < 0) | (values > 1))):
        raise ValueError("supply coordinates must match their three/four-dimensional prior branch")
    coordinates = list(map(lambda x: Q.from_float(float(x)), values))
    a0 = Q(0) if branch_id == "ZERO" else coordinates.pop(0)
    first, restored, second = coordinates
    start = Q(str(onset))
    t1 = start + 180 + 1020 * first
    return {"onset_s": str(start), "a0": str(a0), "t1_s": str(t1),
            "a1": str(a0 + (1 - a0) * restored), "t2_s": str(t1 + 120 + 780 * second)}


def log_normalizing_increment(weights, log_likelihood, delta):
    finite = [(float(w), float(v)) for w, v in zip(weights, log_likelihood)
              if w > 0 and math.isfinite(float(v))]
    if not finite:
        raise ValueError("no finite weighted likelihood support")
    maximum = max(delta * value for _w, value in finite)
    return maximum + math.log(math.fsum(w * math.exp(delta * value - maximum) for w, value in finite))


def combine_branch_evidence(branches):
    """Estimate mixed posterior mass from prior branch mass times branch evidence."""
    if set(branches) != set(BRANCHES) or any(branches[b]["status"] != "COMPLETE" for b in BRANCHES):
        return {"status": "PARTIAL_BRANCH_SUPPORT_OR_TRANSITIONS", "branch_mass": None,
                "log_branch_evidence": {b: branches.get(b, {}).get("log_evidence") for b in BRANCHES},
                "weights": None}
    logs = [math.log(PRIOR_MASS[b]) + branches[b]["log_evidence"] for b in BRANCHES]
    maximum = max(logs)
    scaled = [math.exp(v - maximum) for v in logs]
    total = math.fsum(scaled)
    masses = {b: scaled[i] / total for i, b in enumerate(BRANCHES)}
    return {"status": "COMPLETE", "branch_mass": masses,
            "log_branch_evidence": {b: branches[b]["log_evidence"] for b in BRANCHES},
            "weights": [masses[b] * float(w) for b in BRANCHES for w in branches[b]["weights"]]}


class EvaluationLimit(RuntimeError):
    pass


def run_branch_smc(log_likelihood, *, branch_id, n_particles, rng, evaluation_limit,
                   initial_latents, trace_callback=None):
    """Temper one full issue-visible likelihood from its conditional unit prior."""
    dimension = DIMENSIONS[branch_id]
    latents = np.array(initial_latents, dtype=float, copy=True)
    if (n_particles < 2 or evaluation_limit < 0 or latents.shape != (n_particles, dimension)
            or not np.all(np.isfinite(latents)) or np.any((latents < 0) | (latents > 1))):
        raise ValueError("invalid declared branch size, evaluation limit or initial unit coordinates")
    values = np.full(n_particles, np.nan)
    weights = np.full(n_particles, 1. / n_particles)
    ancestors = np.arange(n_particles)
    beta, log_z, evaluations, attempted, accepted, sequence = 0., 0., 0, 0, 0, 0
    bridges, support = [], None
    def scalar(value):
        return float(value) if math.isfinite(value) else None
    def emit(event, **fields):
        nonlocal sequence
        if trace_callback:
            trace_callback({"event": event, "sequence": sequence, **fields})
            sequence += 1
    def evaluate(latent):
        nonlocal evaluations
        if evaluations >= evaluation_limit:
            raise EvaluationLimit("branch callback allocation exhausted")
        evaluations += 1
        value = float(log_likelihood(np.array(latent, copy=True)))
        if math.isnan(value) or value == math.inf:
            raise ValueError("likelihood must be finite or negative infinity")
        return value
    def diagnostics():
        tuples = [tuple(supply_from_branch_latents(branch_id, z).values()) for z in latents]
        positive = np.flatnonzero(weights > 0)
        return {"ess": effective_sample_size(weights), "unique_ancestors": len(np.unique(ancestors)),
                "unique_latents": len(np.unique(latents, axis=0)), "unique_supply_parameters": len(set(tuples)),
                "positive_weight_particles": len(positive),
                "positive_weight_unique_ancestors": len(set(int(ancestors[i]) for i in positive)),
                "positive_weight_unique_supply_parameters": len(set(tuples[i] for i in positive))}
    def finish(status, error=None):
        result = {"branch_id": branch_id, "n_particles": n_particles, "dimension": dimension,
            "status": status, "latents": latents.tolist(), "weights": weights.tolist(),
            "log_likelihood": [scalar(v) for v in values], "zero_likelihood_flags": np.isneginf(values).tolist(),
            "evaluated_flags": (~np.isnan(values)).tolist(), "ancestors": ancestors.tolist(),
            "beta": beta, "log_evidence": log_z if status != "NO_SUPPORT" else None,
            "evidence_estimable": status == "COMPLETE", "evaluation_count": evaluations,
            "moves_attempted": attempted, "moves_accepted": accepted, "bridges": bridges,
            "support_conditioning": support, "error": error, **diagnostics()}
        emit("finish", **{k: v for k, v in result.items() if k not in ("bridges", "support_conditioning")})
        return result
    def resample(context, bridge_index=None):
        nonlocal latents, values, weights, ancestors
        before_weights, before_ancestors = weights.tolist(), ancestors.tolist()
        before_ess = effective_sample_size(weights)
        resampled = before_ess < .5 * n_particles
        indices, uniform = np.arange(n_particles), None
        if resampled:
            uniform = float(rng.random())
            cumulative = np.cumsum(weights)
            cumulative[-1] = 1.
            indices = np.searchsorted(cumulative, (np.arange(n_particles) + uniform) / n_particles, side="right")
            latents, values, ancestors = latents[indices], values[indices], ancestors[indices]
            weights = np.full(n_particles, 1. / n_particles)
        emit("resample", context=context, bridge_index=bridge_index, beta=beta, resampled=resampled,
             uniform=uniform, indices=indices.tolist(), weights_before=before_weights, weights_after=weights.tolist(),
             ancestors_before=before_ancestors, ancestors_after=ancestors.tolist(), pre_ess=before_ess,
             post_ess=effective_sample_size(weights))
        return resampled
    emit("start", branch_id=branch_id, n_particles=n_particles, dimension=dimension,
        prior_branch_mass=PRIOR_MASS[branch_id], initial_latents=latents.tolist(), evaluation_limit=evaluation_limit,
        conditional_ess_target_fraction=.8, resampling_ess_fraction=.5, tempering_bisections=40,
        maximum_tempering_bridges=16, moves_per_bridge=1, reflected_gaussian_sigma=.1,
        independent_uniform_mixture_probability=.1, log_prior_ratio=0., log_proposal_ratio=0.)
    try:
        for index in range(n_particles):
            before = evaluations
            try:
                values[index] = evaluate(latents[index])
            except Exception as exc:
                emit("initial", index=index, latent=latents[index].tolist(), log_likelihood=None,
                     zero_likelihood=False, evaluation_count_before=before, evaluation_count_after=evaluations,
                     status="ERROR", error=f"{type(exc).__name__}: {exc}")
                raise
            emit("initial", index=index, latent=latents[index].tolist(), log_likelihood=scalar(values[index]),
                 zero_likelihood=bool(np.isneginf(values[index])), status="COMPLETE", error=None,
                 evaluation_count_before=before, evaluation_count_after=evaluations)
        finite = np.isfinite(values)
        if not np.any(finite):
            return finish("NO_SUPPORT", "all initial particle likelihoods are zero; physical branch evidence unresolved")
        if not np.all(finite):
            before_weights = weights.tolist()
            fraction = int(np.sum(finite)) / n_particles
            increment = math.log(fraction)
            weights = finite.astype(float) / int(np.sum(finite))
            before_z, log_z = log_z, log_z + increment
            support = {"finite_flags": finite.tolist(), "zero_count": int(np.sum(~finite)),
                "pre_ess": float(n_particles), "post_weight_ess": effective_sample_size(weights),
                "log_evidence_before": before_z, "log_evidence_increment": increment, "log_evidence_after": log_z}
            emit("support_conditioning", beta=0., weights_before=before_weights, weights_after=weights.tolist(), **support)
            support["resampled"] = resample("SUPPORT_CONDITIONING")
            support["post_resample_ess"] = effective_sample_size(weights)
        while beta < 1.:
            if len(bridges) == 16:
                return finish("UNRESOLVED_BRIDGE_LIMIT", "temperature path did not reach one")
            new_beta = next_tempering_beta(beta, weights, values)
            if not new_beta > beta:
                return finish("UNRESOLVED_CESS", "no positive numerical temperature increment")
            delta = new_beta - beta
            increment = log_normalizing_increment(weights, values, delta)
            row = {"beta_before": beta, "beta_after": new_beta, "conditional_ess": conditional_ess(weights, values, delta),
                "pre_weight_ess": effective_sample_size(weights), "log_evidence_before": log_z,
                "log_evidence_increment": increment, "log_evidence_after": log_z + increment}
            before_weights = weights.tolist()
            with np.errstate(divide="ignore"):
                weights = normalized_log_weights(np.log(weights) + delta * values)
            beta, log_z = new_beta, log_z + increment
            row["post_weight_ess"] = effective_sample_size(weights)
            index_bridge = len(bridges)
            emit("bridge", bridge_index=index_bridge, weights_before=before_weights, weights_after=weights.tolist(),
                 log_likelihood=[scalar(v) for v in values], zero_likelihood_flags=np.isneginf(values).tolist(), **row)
            row["resampled"] = resample("BRIDGE", index_bridge)
            row.update(post_resample_ess=effective_sample_size(weights), moves_attempted=0, moves_accepted=0)
            bridges.append(row)
            for index in range(n_particles):
                before = evaluations
                event = {"bridge_index": index_bridge, "index": index, "beta": beta,
                    "previous_latent": latents[index].tolist(), "previous_log_likelihood": scalar(values[index]),
                    "previous_zero_likelihood": bool(np.isneginf(values[index])), "ancestor": int(ancestors[index]),
                    "mixture_uniform": None, "kernel": None, "proposal_raw": None, "proposal_latent": None,
                    "proposal_log_likelihood": None, "proposal_zero_likelihood": False,
                    "accept_uniform": None, "log_ratio": None, "log_ratio_kind": "UNCOMPUTED",
                    "log_prior_ratio": 0., "log_proposal_ratio": 0., "accepted": None}
                if evaluations >= evaluation_limit:
                    emit("move", **event, status="BUDGET_NOT_ATTEMPTED", error="branch callback allocation exhausted",
                         evaluation_count_before=before, evaluation_count_after=evaluations)
                    raise EvaluationLimit("branch callback allocation exhausted")
                uniform_mix = float(rng.random())
                is_uniform = uniform_mix < .1
                raw = rng.random(dimension) if is_uniform else rng.normal(0., .1, dimension)
                proposal = raw if is_uniform else reflect_unit_cube(latents[index] + raw)
                event.update(mixture_uniform=uniform_mix, proposal_raw=raw.tolist(), proposal_latent=proposal.tolist(),
                             kernel="INDEPENDENT_UNIFORM" if is_uniform else "REFLECTED_GAUSSIAN")
                attempted += 1
                row["moves_attempted"] += 1
                try:
                    proposed = evaluate(proposal)
                except Exception as exc:
                    emit("move", **event, status="ERROR", error=f"{type(exc).__name__}: {exc}",
                         evaluation_count_before=before, evaluation_count_after=evaluations)
                    raise
                ratio = beta * (proposed - values[index]) if math.isfinite(proposed) else -math.inf
                uniform_accept = float(rng.random())
                accept = bool(math.isfinite(proposed) and (uniform_accept == 0. or math.log(uniform_accept) <= min(0., ratio)))
                event.update(proposal_log_likelihood=scalar(proposed), proposal_zero_likelihood=bool(np.isneginf(proposed)),
                    accept_uniform=uniform_accept, log_ratio=scalar(ratio),
                    log_ratio_kind="FINITE" if math.isfinite(ratio) else ("POS_INF" if ratio > 0 else "NEG_INF"), accepted=accept)
                if accept:
                    latents[index], values[index] = proposal, proposed
                    accepted += 1
                    row["moves_accepted"] += 1
                emit("move", **event, status="COMPLETE", error=None,
                     evaluation_count_before=before, evaluation_count_after=evaluations)
            row.update(diagnostics())
        return finish("COMPLETE")
    except EvaluationLimit as exc:
        return finish("BUDGET_STOPPED", str(exc))
    except Exception as exc:
        return finish("UNRESOLVED_LIKELIHOOD", f"{type(exc).__name__}: {exc}")
