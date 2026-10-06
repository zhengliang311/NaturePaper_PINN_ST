"""Assumed synthetic supply and observation laws, without traffic evolution.

Unit uniform draws are NumPy's binary64 U53 values, not ideal real uniforms.
Their exact fractions are transformed before any supply arithmetic. This is a
numerical approximation to a prescribed mathematical population, not an
operational incident law or an estimate of detector errors.
"""
from __future__ import annotations

from fractions import Fraction as Q
import math
from statistics import NormalDist

from numpy.random import Generator

from ..observations.finite_supply_measurement import (
    weighted_atom_crps, weighted_cdf_interval, score_predictions,
)


def draw_supply(rng: Generator, onset=1200):
    """Fixed order: atom, optional capacity, delay1, restoration U, delay2."""
    zero_atom = Q.from_float(float(rng.random())) < Q(1, 4)
    a0 = Q(0) if zero_atom else Q.from_float(float(rng.random()))
    delay1 = Q(180) + Q(1020) * Q.from_float(float(rng.random()))
    restoration = Q.from_float(float(rng.random()))
    delay2 = Q(120) + Q(780) * Q.from_float(float(rng.random()))
    start = Q(str(onset))
    t1, t2 = start + delay1, start + delay1 + delay2
    a1 = a0 + (1 - a0) * restoration
    return {"onset_s": str(start), "t1_s": str(t1), "t2_s": str(t2),
            "a0": str(a0), "a1": str(a1), "initial_zero_atom": zero_atom,
            "sampling_rule": "U53_UNIT_UNIFORMS_EXACT_AFFINE_FRACTIONS"}


def sample_count(rng: Generator, expected_passage):
    """One Poisson record, conditional on its supplied passage mean."""
    return int(rng.poisson(float(expected_passage)))


def _density_parameters(mu, sigma, jam_density):
    if not 0 <= mu <= jam_density or sigma <= 0 or jam_density <= 0:
        raise ValueError("density mean must be physical and sigma and jam density positive")
    scale = sigma * math.sqrt(2)
    left_tail = .5 * math.erfc(mu / scale)
    right_tail = .5 * math.erfc((jam_density - mu) / scale)
    return left_tail, right_tail, 1 - left_tail - right_tail


def sample_density(rng: Generator, mu, *, sigma=.005, jam_density=.15):
    """Inverse-CDF draw on [0,k_j], evaluating only the smaller normal tail.

    erfc preserves the small endpoint tails. A redraw handles a zero inverse
    probability or an endpoint value outside support from binary64 roundoff;
    the result is never clipped. The finite limit only stops repeated numerical
    endpoint failures, rather than substituting a different observation law.
    """
    mu, sigma, jam_density = map(float, (mu, sigma, jam_density))
    left, right, mass = _density_parameters(mu, sigma, jam_density)
    normal = NormalDist()
    for _ in range(16):
        u = float(rng.random())
        p, q = left + u * mass, right + (1 - u) * mass
        probability = min(p, q)
        if not probability > 0:
            continue
        z = normal.inv_cdf(probability)
        value = mu + sigma * (z if p <= q else -z)
        if 0 <= value <= jam_density:
            return value
    raise ArithmeticError("truncated-density numerical endpoint redraw limit reached")


def log_observation_likelihood(records, means, *, sigma=.005, jam_density=.15):
    """Independent conditional likelihood of records against parallel means.

    Records have ``kind`` and ``value``; supplied means never contain targets.
    Counts are Poisson and density values use the full truncated-normal density.
    """
    if len(records) != len(means):
        raise ValueError("one predicted mean is required per observation record")
    terms = []
    for record, mean in zip(records, means):
        y, mu = float(record["value"]), float(mean)
        if record["kind"] == "COUNT_INCREMENT":
            if mu < 0:
                raise ValueError("Poisson mean must be nonnegative")
            if y < 0 or not y.is_integer():
                return -math.inf
            if mu == 0:
                if y:
                    return -math.inf
                terms.append(0.)
            else:
                terms.append(y * math.log(mu) - mu - math.lgamma(y + 1))
        elif record["kind"] == "SPATIAL_MEAN_DENSITY":
            _left, _right, mass = _density_parameters(mu, sigma, jam_density)
            if not 0 <= y <= jam_density:
                return -math.inf
            terms.append(-.5 * ((y - mu) / sigma) ** 2 - math.log(sigma)
                         - .5 * math.log(2 * math.pi) - math.log(mass))
        else:
            raise ValueError("unknown supply-measurement observation kind")
    return math.fsum(terms)
