"""Bounded branch SMC on the original U53 prior with coordinate-wise moves.

Callbacks receive original prior coordinates k / 2**53, not coordinates
rescaled to the conditional domain. The late ZERO restriction is necessary,
not sufficient; its prior mass and remaining zero likelihoods both count.
"""
from __future__ import annotations

from fractions import Fraction
import math

import numpy as np

from .stratified_supply_smc import (
    BRANCHES, DIMENSIONS, PRIOR_MASS, EvaluationLimit,
    combine_branch_evidence as combine_branch_evidence,
    log_normalizing_increment, supply_from_branch_latents,
)
from .tempered_supply_smc import (
    conditional_ess, effective_sample_size, next_tempering_beta, normalized_log_weights,
)

M = 2**53


def lattice_bounds(branch_id, issue_s):
    """Exclusive integer bounds; the adapter must verify observation visibility."""
    if branch_id not in DIMENSIONS or issue_s not in (1270, 1470, 2170):
        raise ValueError("unknown branch or issue in the fixed six-panel design")
    result = np.full(DIMENSIONS[branch_id], M, dtype=np.int64)
    if branch_id == "ZERO" and issue_s == 2170:
        result[0] = (13 * M + 84) // 85
    return result


def initial_branch_lattice(issue_s, seed=619041):
    """Generate both 64-particle branches once; 32 particles use their prefix."""
    rng = np.random.default_rng(seed)
    return {
        branch: np.column_stack([
            rng.integers(0, int(bound), size=64, dtype=np.int64)
            for bound in lattice_bounds(branch, issue_s)
        ])
        for branch in BRANCHES
    }


def domain_mass(bounds):
    mass = Fraction(math.prod(map(int, bounds)), M ** len(bounds))
    return {"numerator": mass.numerator, "denominator": mass.denominator,
            "value": float(mass), "log_value": math.log(float(mass))}


def run_lattice_branch(callback, *, branch_id, n_particles, rng, evaluation_limit,
                       initial_lattice, bounds, trace_callback=None):
    """One fixed coordinate sweep per bridge, with no acceptance-driven repeats."""
    dimension = DIMENSIONS.get(branch_id)
    limits = np.asarray(bounds)
    lattice = np.asarray(initial_lattice)
    if (dimension is None or n_particles < 2 or evaluation_limit < 0
            or limits.shape != (dimension,) or lattice.shape != (n_particles, dimension)
            or not np.issubdtype(limits.dtype, np.integer)
            or not np.issubdtype(lattice.dtype, np.integer)
            or np.any(limits <= 0) or np.any(limits > M)
            or np.any(lattice < 0) or np.any(lattice >= limits)):
        raise ValueError("invalid U53 branch domain, initial lattice or callback budget")
    limits = limits.astype(np.int64, copy=True)
    lattice = lattice.astype(np.int64, copy=True)
    mass = domain_mass(limits)
    values = np.full(n_particles, np.nan)
    weights = np.full(n_particles, 1. / n_particles)
    ancestors = np.arange(n_particles)
    beta, log_z = 0., mass["log_value"]
    evaluations = attempted = accepted = rejected_bounds = sequence = 0
    bridges, support = [], None

    def scalar(value):
        return float(value) if math.isfinite(value) else None

    def latent(points):
        return np.asarray(points, dtype=float) / M

    def emit(event, **fields):
        nonlocal sequence
        if trace_callback is not None:
            trace_callback({"event": event, "sequence": sequence, **fields})
            sequence += 1

    def evaluate(points):
        nonlocal evaluations
        if evaluations >= evaluation_limit:
            raise EvaluationLimit("branch callback allocation exhausted")
        evaluations += 1
        value = float(callback(latent(points)))
        if math.isnan(value) or value == math.inf:
            raise ValueError("likelihood must be finite or negative infinity")
        return value

    def diagnostics():
        tuples = [tuple(supply_from_branch_latents(branch_id, z).values())
                  for z in latent(lattice)]
        positive = np.flatnonzero(weights > 0)
        return {"ess": effective_sample_size(weights),
                "unique_ancestors": len(np.unique(ancestors)),
                "unique_latents": len(np.unique(lattice, axis=0)),
                "unique_supply_parameters": len(set(tuples)),
                "positive_weight_particles": len(positive),
                "positive_weight_unique_ancestors": len(set(int(ancestors[i]) for i in positive)),
                "positive_weight_unique_supply_parameters": len(set(tuples[i] for i in positive))}

    def finish(status, error=None):
        result = {
            "branch_id": branch_id, "n_particles": n_particles, "dimension": dimension,
            "status": status, "lattice": lattice.tolist(), "bounds": limits.tolist(),
            "domain_mass": mass, "latents": latent(lattice).tolist(), "weights": weights.tolist(),
            "log_likelihood": [scalar(v) for v in values],
            "zero_likelihood_flags": np.isneginf(values).tolist(),
            "evaluated_flags": (~np.isnan(values)).tolist(), "ancestors": ancestors.tolist(),
            "beta": beta, "log_evidence": log_z if status != "NO_SUPPORT" else None,
            "evidence_estimable": status == "COMPLETE", "evaluation_count": evaluations,
            "moves_attempted": attempted, "moves_accepted": accepted,
            "out_of_bounds_rejections": rejected_bounds,
            "bridges": bridges, "support_conditioning": support, "error": error,
            **diagnostics(),
        }
        emit("finish", **{k: v for k, v in result.items()
                          if k not in ("bridges", "support_conditioning")})
        return result

    def resample(context, bridge_index=None):
        nonlocal lattice, values, weights, ancestors
        before_weights, before_ancestors = weights.tolist(), ancestors.tolist()
        before_ess = effective_sample_size(weights)
        resampled = before_ess < .5 * n_particles
        indices, uniform = np.arange(n_particles), None
        if resampled:
            uniform = float(rng.random())
            cumulative = np.cumsum(weights)
            cumulative[-1] = 1.
            indices = np.searchsorted(cumulative, (np.arange(n_particles) + uniform) / n_particles,
                                      side="right")
            lattice, values, ancestors = lattice[indices], values[indices], ancestors[indices]
            weights = np.full(n_particles, 1. / n_particles)
        emit("resample", context=context, bridge_index=bridge_index, beta=beta,
             resampled=resampled, uniform=uniform, indices=indices.tolist(),
             weights_before=before_weights, weights_after=weights.tolist(),
             ancestors_before=before_ancestors, ancestors_after=ancestors.tolist(),
             pre_ess=before_ess, post_ess=effective_sample_size(weights))
        return resampled

    emit("start", branch_id=branch_id, n_particles=n_particles, dimension=dimension,
         lattice_denominator=M, bounds=limits.tolist(), domain_mass=mass,
         prior_branch_mass=PRIOR_MASS[branch_id], initial_lattice=lattice.tolist(),
         initial_latents=latent(lattice).tolist(), evaluation_limit=evaluation_limit,
         maximum_callbacks=n_particles * (1 + 16 * dimension),
         conditional_ess_target_fraction=.8, resampling_ess_fraction=.5,
         tempering_bisections=40, maximum_tempering_bridges=16,
         coordinate_sweeps_per_bridge=1, integer_step_halfwidth=(limits // 10).tolist(),
         independent_uniform_mixture_probability=.1, log_prior_ratio=0., log_proposal_ratio=0.)
    try:
        for index in range(n_particles):
            before = evaluations
            event = {"index": index, "lattice": lattice[index].tolist(),
                     "latent": latent(lattice[index]).tolist()}
            try:
                values[index] = evaluate(lattice[index])
            except Exception as exc:
                emit("initial", **event, log_likelihood=None, zero_likelihood=False,
                     evaluation_count_before=before, evaluation_count_after=evaluations,
                     status="BUDGET_NOT_ATTEMPTED" if isinstance(exc, EvaluationLimit) else "ERROR",
                     error=f"{type(exc).__name__}: {exc}")
                raise
            emit("initial", **event, log_likelihood=scalar(values[index]),
                 zero_likelihood=bool(np.isneginf(values[index])), status="COMPLETE", error=None,
                 evaluation_count_before=before, evaluation_count_after=evaluations)
        finite = np.isfinite(values)
        if not np.any(finite):
            return finish("NO_SUPPORT", "all conditional-prior particles have zero likelihood; evidence unresolved")
        if not np.all(finite):
            before_weights = weights.tolist()
            fraction = int(np.sum(finite)) / n_particles
            increment = math.log(fraction)
            weights = finite.astype(float) / int(np.sum(finite))
            before_z, log_z = log_z, log_z + increment
            support = {"finite_flags": finite.tolist(), "zero_count": int(np.sum(~finite)),
                       "pre_ess": float(n_particles), "post_weight_ess": effective_sample_size(weights),
                       "log_evidence_before": before_z, "log_evidence_increment": increment,
                       "log_evidence_after": log_z}
            emit("support_conditioning", beta=0., weights_before=before_weights,
                 weights_after=weights.tolist(), **support)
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
            row = {"beta_before": beta, "beta_after": new_beta,
                   "conditional_ess": conditional_ess(weights, values, delta),
                   "pre_weight_ess": effective_sample_size(weights), "log_evidence_before": log_z,
                   "log_evidence_increment": increment, "log_evidence_after": log_z + increment}
            before_weights = weights.tolist()
            with np.errstate(divide="ignore"):
                weights = normalized_log_weights(np.log(weights) + delta * values)
            beta, log_z = new_beta, log_z + increment
            row["post_weight_ess"] = effective_sample_size(weights)
            index_bridge = len(bridges)
            emit("bridge", bridge_index=index_bridge, weights_before=before_weights,
                 weights_after=weights.tolist(), log_likelihood=[scalar(v) for v in values],
                 zero_likelihood_flags=np.isneginf(values).tolist(), **row)
            row["resampled"] = resample("BRIDGE", index_bridge)
            row.update(post_resample_ess=effective_sample_size(weights), moves_attempted=0,
                       moves_accepted=0, moves_completed=0, moves_expected=n_particles * dimension,
                       out_of_bounds_rejections=0)
            bridges.append(row)
            for index in range(n_particles):
                for coordinate in range(dimension):
                    before = evaluations
                    event = {
                        "bridge_index": index_bridge, "index": index, "coordinate_index": coordinate,
                        "beta": beta, "previous_lattice": lattice[index].tolist(),
                        "previous_latent": latent(lattice[index]).tolist(),
                        "previous_log_likelihood": scalar(values[index]),
                        "previous_zero_likelihood": bool(np.isneginf(values[index])),
                        "ancestor": int(ancestors[index]), "proposal_log_likelihood": None,
                        "proposal_zero_likelihood": False, "accept_uniform": None, "log_ratio": None,
                        "log_ratio_kind": "UNCOMPUTED", "log_prior_ratio": 0., "log_proposal_ratio": 0.,
                        "accepted": None,
                    }
                    uniform_mix = float(rng.random())
                    is_uniform = uniform_mix < .1
                    integer_delta = None
                    if is_uniform:
                        proposal = np.array([rng.integers(0, int(b)) for b in limits], dtype=np.int64)
                    else:
                        halfwidth = int(limits[coordinate] // 10)
                        integer_delta = int(rng.integers(-halfwidth, halfwidth + 1))
                        proposal = lattice[index].copy()
                        proposal[coordinate] += integer_delta
                    out_of_bounds = bool(np.any(proposal < 0) or np.any(proposal >= limits))
                    event.update(mixture_uniform=uniform_mix, integer_delta=integer_delta,
                                 proposal_lattice=proposal.tolist(), proposal_latent=latent(proposal).tolist(),
                                 out_of_bounds=out_of_bounds,
                                 kernel="CONDITIONAL_PRIOR_UNIFORM" if is_uniform else "COORDINATE_INTEGER")
                    attempted += 1
                    row["moves_attempted"] += 1
                    if out_of_bounds:
                        rejected_bounds += 1
                        row["out_of_bounds_rejections"] += 1
                        row["moves_completed"] += 1
                        event["accepted"] = False
                        emit("move", **event, status="OUT_OF_BOUNDS", error=None,
                             evaluation_count_before=before, evaluation_count_after=evaluations)
                        continue
                    try:
                        proposed = evaluate(proposal)
                    except Exception as exc:
                        emit("move", **event,
                             status="BUDGET_NOT_ATTEMPTED" if isinstance(exc, EvaluationLimit) else "ERROR",
                             error=f"{type(exc).__name__}: {exc}",
                             evaluation_count_before=before, evaluation_count_after=evaluations)
                        raise
                    ratio = beta * (proposed - values[index]) if math.isfinite(proposed) else -math.inf
                    uniform_accept = float(rng.random())
                    accept = bool(math.isfinite(proposed) and
                                  (uniform_accept == 0. or math.log(uniform_accept) <= min(0., ratio)))
                    event.update(proposal_log_likelihood=scalar(proposed),
                                 proposal_zero_likelihood=bool(np.isneginf(proposed)),
                                 accept_uniform=uniform_accept, log_ratio=scalar(ratio),
                                 log_ratio_kind="FINITE" if math.isfinite(ratio) else
                                 ("POS_INF" if ratio > 0 else "NEG_INF"), accepted=accept)
                    if accept:
                        lattice[index], values[index] = proposal, proposed
                        accepted += 1
                        row["moves_accepted"] += 1
                    row["moves_completed"] += 1
                    emit("move", **event, status="COMPLETE", error=None,
                         evaluation_count_before=before, evaluation_count_after=evaluations)
            row.update(diagnostics())
        return finish("COMPLETE")
    except EvaluationLimit as exc:
        if bridges:
            bridges[-1].update(diagnostics())
        return finish("BUDGET_STOPPED", str(exc))
    except Exception as exc:
        if bridges:
            bridges[-1].update(diagnostics())
        return finish("UNRESOLVED_LIKELIHOOD", f"{type(exc).__name__}: {exc}")
