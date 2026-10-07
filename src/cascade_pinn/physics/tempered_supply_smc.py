"""Bounded resample--move SMC for an assumed synthetic supply distribution.

The callback receives unit-cube parameters and only issue-time input data belong
in its likelihood. No observation, target or traffic solver is owned here.
Uniform binary64 proposals numerically approximate the ideal latent prior.
ESS after resampling is bookkeeping, not a certificate of posterior support.
"""
from __future__ import annotations

from fractions import Fraction as Q
import math

import numpy as np


def supply_from_unit_latents(latent, onset=1200):
    """Map atom gate, a0, first delay, restoration fraction and second delay."""
    values = np.asarray(latent, dtype=float)
    if values.shape != (5,) or not np.all(np.isfinite(values)) or np.any(
        (values < 0) | (values > 1)
    ):
        raise ValueError("supply latent must contain five unit-cube coordinates")
    gate, initial, first, restored, second = map(lambda x: Q.from_float(float(x)), values)
    atom = gate < Q(1, 4)
    a0 = Q(0) if atom else initial
    start = Q(str(onset))
    t1 = start + 180 + 1020 * first
    return {
        "onset_s": str(start), "t1_s": str(t1), "t2_s": str(t1 + 120 + 780 * second),
        "a0": str(a0), "a1": str(a0 + (1 - a0) * restored),
        "initial_zero_atom": atom,
        "sampling_rule": "UNIT_CUBE_BINARY64_APPROXIMATION_TO_IDEAL_UNIFORM_PRIOR",
    }


def reflect_unit_cube(values):
    """Repeated reflection, including proposals crossing more than one face."""
    folded = np.mod(np.asarray(values, dtype=float), 2.)
    return np.where(folded <= 1., folded, 2. - folded)


def normalized_log_weights(log_weights):
    """Stable normalization; an entirely zero likelihood is not rescued."""
    values = np.asarray(log_weights, dtype=float)
    if values.ndim != 1 or np.any(np.isnan(values)) or np.any(np.isposinf(values)):
        raise ValueError("log weights must be finite or negative infinity")
    finite = np.isfinite(values)
    if not np.any(finite):
        return None
    scaled = np.zeros_like(values)
    scaled[finite] = np.exp(values[finite] - np.max(values[finite]))
    return scaled / math.fsum(map(float, scaled))


def effective_sample_size(weights):
    return 1. / math.fsum(float(w) ** 2 for w in weights)


def conditional_ess(weights, log_likelihood, delta_beta):
    """N (sum w G)^2 / sum w G^2, rather than ordinary updated ESS."""
    weights = np.asarray(weights, dtype=float)
    values = np.asarray(log_likelihood, dtype=float)
    if delta_beta == 0:
        return float(len(weights))
    finite = np.isfinite(values) & (weights > 0)
    if not np.any(finite):
        return 0.
    factors = np.exp(delta_beta * (values[finite] - np.max(values[finite])))
    first = math.fsum(float(w * g) for w, g in zip(weights[finite], factors))
    second = math.fsum(float(w * g * g) for w, g in zip(weights[finite], factors))
    return len(weights) * first * first / second


def next_tempering_beta(beta, weights, log_likelihood, target_fraction=.8):
    """Largest next temperature satisfying CESS, using exactly 40 bisections."""
    remaining = 1. - beta
    target = target_fraction * len(weights)
    if conditional_ess(weights, log_likelihood, remaining) >= target:
        return 1.
    low, high = 0., remaining
    for _ in range(40):
        midpoint = (low + high) / 2.
        if conditional_ess(weights, log_likelihood, midpoint) >= target:
            low = midpoint
        else:
            high = midpoint
    return beta + low


def _systematic_resample(weights, rng):
    cumulative = np.cumsum(weights)
    cumulative[-1] = 1.
    uniform = float(rng.random())
    positions = (np.arange(len(weights)) + uniform) / len(weights)
    return np.searchsorted(cumulative, positions, side="right"), uniform


class _EvaluationLimit(Exception):
    pass


class _InvalidLikelihood(ValueError):
    def __init__(self, value):
        self.invalid_value = str(value)
        super().__init__("likelihood callback returned NaN or positive infinity")


def run_tempered_supply_smc(
    log_likelihood, *, n_particles, rng, evaluation_limit, initial_latents=None,
    bridge_limit=16, global_mixture_probability=.10, trace_callback=None,
):
    """Start at the uniform latent prior and temper a full visible likelihood.

    Each positive bridge uses CESS .8N, resampling below ordinary ESS .5N and
    one joint MH sweep. Its symmetric proposal is a reflected Gaussian with
    fixed coordinate standard deviation .10, optionally mixed with an
    independent uniform proposal. Both kernels preserve the uniform prior;
    their MH acceptance needs only the tempered likelihood ratio. Caller
    caching may avoid repeated physical solves, but callback calls are counted
    exactly and no automatic budget increase occurs.

    ``trace_callback`` streams transition and random-draw records. It does not
    change the random calls, numerical policy or evaluation budget. Callback
    errors and unattempted budget-limited transitions are retained explicitly.
    """
    if (n_particles < 2 or evaluation_limit < 0 or bridge_limit < 1
            or not 0 <= global_mixture_probability <= 1):
        raise ValueError("invalid fixed SMC size, evaluation budget or mixture probability")
    latents = np.array(rng.random((n_particles, 5)) if initial_latents is None
                       else initial_latents, dtype=float, copy=True)
    if (latents.shape != (n_particles, 5) or not np.all(np.isfinite(latents))
            or np.any((latents < 0) | (latents > 1))):
        raise ValueError("initial latents must be a declared uniform prior sample in the cube")
    values = np.full(n_particles, np.nan)
    weights = np.full(n_particles, 1. / n_particles)
    ancestors = np.arange(n_particles)
    beta, evaluations, attempted, accepted = 0., 0, 0, 0
    bridges, support_record = [], None
    trace_sequence = 0

    def emit(event, **fields):
        nonlocal trace_sequence
        if trace_callback is not None:
            trace_callback({"event": event, "sequence": trace_sequence, **fields})
            trace_sequence += 1

    def scalar_record(value):
        return float(value) if math.isfinite(value) else None

    def failure_fields(exc, before):
        return {"error": f"{type(exc).__name__}: {exc}",
                "evaluation_count_before": before, "evaluation_count_after": evaluations,
                "likelihood_status": "NOT_EVALUATED" if before == evaluations else
                ("INVALID" if isinstance(exc, _InvalidLikelihood) else "ERROR"),
                "invalid_value": getattr(exc, "invalid_value", None)}

    emit("start", n_particles=n_particles, evaluation_limit=evaluation_limit,
         bridge_limit=bridge_limit, global_mixture_probability=global_mixture_probability,
         initial_latents=latents.tolist(), conditional_ess_target_fraction=.8,
         resampling_ess_fraction=.5, tempering_bisections=40,
         reflected_gaussian_sigma=.10, moves_per_bridge=1)

    def evaluate(latent):
        nonlocal evaluations
        if evaluations >= evaluation_limit:
            raise _EvaluationLimit("likelihood callback evaluation limit reached")
        evaluations += 1
        value = float(log_likelihood(np.array(latent, copy=True)))
        if math.isnan(value) or value == math.inf:
            raise _InvalidLikelihood(value)
        return value

    def diagnostics():
        atom = latents[:, 0] < .25
        physical = [supply_from_unit_latents(z) for z in latents]
        return {
            "ess": effective_sample_size(weights),
            "unique_ancestors": len(np.unique(ancestors)),
            "unique_latents": len(np.unique(latents, axis=0)),
            "unique_supply_parameters": len({(p["a0"], p["t1_s"], p["a1"], p["t2_s"])
                                             for p in physical}),
            "atom_occupancy": int(np.sum(atom)),
            "atom_probability": math.fsum(float(w) for w in weights[atom]),
        }

    def finish(status, error=None):
        result = {
            "status": status, "latents": latents.tolist(), "weights": weights.tolist(),
            "log_likelihood": [float(v) if math.isfinite(v) else None for v in values],
            "zero_likelihood_flags": np.isneginf(values).tolist(),
            "evaluated_flags": (~np.isnan(values)).tolist(), "beta": beta,
            "ancestors": ancestors.tolist(),
            "evaluation_count": evaluations, "moves_attempted": attempted,
            "moves_accepted": accepted, "bridges": bridges,
            "support_conditioning": support_record, "error": error, **diagnostics(),
        }
        emit("finish", **{key: value for key, value in result.items()
                          if key not in ("bridges", "support_conditioning")})
        return result

    def resample_if_needed(context, bridge_index=None):
        nonlocal latents, values, weights, ancestors
        before_weights, before_ancestors = weights.tolist(), ancestors.tolist()
        resampled = effective_sample_size(weights) < .5 * n_particles
        uniform, indices = None, np.arange(n_particles)
        if resampled:
            indices, uniform = _systematic_resample(weights, rng)
            latents, values, ancestors = latents[indices], values[indices], ancestors[indices]
            weights = np.full(n_particles, 1. / n_particles)
        emit("resample", context=context, bridge_index=bridge_index, beta=beta,
             resampled=resampled, uniform=uniform, indices=indices.tolist(),
             ancestors_before=before_ancestors, ancestors_after=ancestors.tolist(),
             weights_before=before_weights, weights_after=weights.tolist(),
             post_ess=effective_sample_size(weights))
        return resampled

    try:
        for index in range(n_particles):
            before = evaluations
            initial_event = {"index": index, "latent": latents[index].tolist()}
            try:
                values[index] = evaluate(latents[index])
            except Exception as exc:
                emit("initial", **initial_event, log_likelihood=None, zero_likelihood=False,
                     **failure_fields(exc, before))
                raise
            emit("initial", **initial_event, log_likelihood=scalar_record(values[index]),
                 zero_likelihood=bool(np.isneginf(values[index])),
                 likelihood_status="FINITE" if math.isfinite(values[index]) else "ZERO",
                 error=None, invalid_value=None, evaluation_count_before=before,
                 evaluation_count_after=evaluations)
        finite = np.isfinite(values)
        if not np.any(finite):
            return finish("NO_SUPPORT", "all initial likelihoods are zero")
        # A hard-zero likelihood causes an exact discontinuity at beta=0+.
        # Condition on its positive support before the continuous CESS path;
        # no epsilon likelihood or new particles are inserted.
        if not np.all(finite):
            before_weights = weights.tolist()
            weights = finite.astype(float) / int(np.sum(finite))
            support_record = {"pre_ess": float(n_particles), "post_weight_ess":
                              effective_sample_size(weights), "zero_count": int(np.sum(~finite))}
            emit("support_conditioning", beta=beta, weights_before=before_weights,
                 weights_after=weights.tolist(), finite_flags=finite.tolist(), **support_record)
            support_record["resampled"] = resample_if_needed("SUPPORT_CONDITIONING")
            support_record.update({"post_resample_ess": effective_sample_size(weights),
                                   "unique_ancestors": len(np.unique(ancestors))})
        while beta < 1.:
            if len(bridges) >= bridge_limit:
                return finish("UNRESOLVED_BRIDGE_LIMIT", "temperature path did not reach one")
            next_beta = next_tempering_beta(beta, weights, values)
            if not next_beta > beta:
                return finish("UNRESOLVED_CESS", "no positive numerical temperature increment")
            delta = next_beta - beta
            row = {"beta_before": beta, "beta_after": next_beta,
                   "conditional_ess": conditional_ess(weights, values, delta),
                   "pre_weight_ess": effective_sample_size(weights)}
            before_weights = weights.tolist()
            with np.errstate(divide="ignore"):
                weights = normalized_log_weights(np.log(weights) + delta * values)
            beta = next_beta
            row["post_weight_ess"] = effective_sample_size(weights)
            bridge_index = len(bridges)
            emit("bridge", bridge_index=bridge_index, weights_before=before_weights,
                 weights_after=weights.tolist(), log_likelihood=[scalar_record(v) for v in values],
                 zero_likelihood_flags=np.isneginf(values).tolist(), **row)
            row["resampled"] = resample_if_needed("BRIDGE", bridge_index)
            row["post_resample_ess"] = effective_sample_size(weights)
            row.update(moves_attempted=0, moves_accepted=0)
            bridges.append(row)
            for index in range(n_particles):
                before = evaluations
                move_event = {"bridge_index": bridge_index, "index": index, "beta": beta,
                              "previous_latent": latents[index].tolist(),
                              "previous_log_likelihood": scalar_record(values[index]),
                              "previous_zero_likelihood": bool(np.isneginf(values[index])),
                              "ancestor": int(ancestors[index]), "mixture_uniform": None,
                              "kernel": None, "proposal_raw": None, "proposal_latent": None,
                              "proposal_log_likelihood": None, "proposal_zero_likelihood": False,
                              "accept_uniform": None, "log_ratio": None,
                              "log_ratio_kind": "UNCOMPUTED", "accepted": None}
                if evaluations >= evaluation_limit:
                    exc = _EvaluationLimit("likelihood callback evaluation limit reached")
                    emit("move", **move_event, status="BUDGET_NOT_ATTEMPTED",
                         **failure_fields(exc, before))
                    raise exc
                mixture_uniform = float(rng.random())
                is_uniform = mixture_uniform < global_mixture_probability
                raw = rng.random(5) if is_uniform else rng.normal(0., .10, 5)
                proposal = raw if is_uniform else reflect_unit_cube(latents[index] + raw)
                move_event.update(mixture_uniform=mixture_uniform, proposal_raw=raw.tolist(),
                                  proposal_latent=proposal.tolist(), kernel="INDEPENDENT_UNIFORM"
                                  if is_uniform else "REFLECTED_GAUSSIAN")
                attempted += 1
                row["moves_attempted"] += 1
                try:
                    proposed_value = evaluate(proposal)
                except Exception as exc:
                    emit("move", **move_event, status="ERROR", **failure_fields(exc, before))
                    raise
                log_ratio = beta * (proposed_value - values[index]) if math.isfinite(
                    proposed_value) else -math.inf
                uniform = float(rng.random())
                is_accepted = bool(math.isfinite(proposed_value) and (
                    uniform == 0. or math.log(uniform) <= min(0., log_ratio)
                ))
                move_event.update(proposal_log_likelihood=scalar_record(proposed_value),
                                  proposal_zero_likelihood=bool(np.isneginf(proposed_value)),
                                  accept_uniform=uniform, log_ratio=scalar_record(log_ratio),
                                  log_ratio_kind="FINITE" if math.isfinite(log_ratio) else
                                  ("POS_INF" if log_ratio > 0 else "NEG_INF"),
                                  accepted=is_accepted)
                if is_accepted:
                    latents[index], values[index] = proposal, proposed_value
                    accepted += 1
                    row["moves_accepted"] += 1
                emit("move", **move_event, status="COMPLETE", error=None, invalid_value=None,
                     likelihood_status="FINITE" if math.isfinite(proposed_value) else "ZERO",
                     evaluation_count_before=before, evaluation_count_after=evaluations)
            row.update(diagnostics())
        return finish("COMPLETE")
    except _EvaluationLimit as exc:
        if bridges:
            bridges[-1].update(diagnostics())
        return finish("BUDGET_STOPPED", str(exc))
    except Exception as exc:
        return finish("UNRESOLVED_LIKELIHOOD", f"{type(exc).__name__}: {exc}")
