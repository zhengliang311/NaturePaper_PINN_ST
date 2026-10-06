"""Finite exact integration of the ideal continuous restoration law.

The early conditional factorization applies only before restoration can affect
observations. These formulas are not exact probabilities of the U53 sampler.
No traffic solution, future samples or observation records are read here.
"""
from fractions import Fraction as Q
import math


def _fraction(value):
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("probability arithmetic requires finite values")
        return Q.from_float(value)
    return Q(value)


def restoration_weights(delta):
    """Return exact probabilities of no, intermediate and full restoration."""
    delta = _fraction(delta)
    positive = lambda x: max(Q(0), x)
    first = (positive(delta - 180) - positive(delta - 1200)) / 1020
    full = (positive(delta - 300) ** 2 - positive(delta - 1080) ** 2
            - positive(delta - 1320) ** 2 + positive(delta - 2100) ** 2) / (2 * 1020 * 780)
    return 1 - first, first - full, full


def _prepare(q_values, weights):
    """Combine repeated losses and preserve weight ratios by exact normalization.

    Dividing by the exact sum of literal stored weights removes only their
    overall scale, including binary64 normalization roundoff. This is not new
    inference, and no epsilon or additional probability mass is introduced.
    """
    if not len(q_values) or len(q_values) != len(weights):
        raise ValueError("a nonempty loss list and matching weights are required")
    combined = {}
    for value, weight in zip(q_values, weights):
        q, w = _fraction(value), _fraction(weight)
        if not 0 <= q <= 1 or w < 0:
            raise ValueError("losses must lie in [0,1] and weights be nonnegative")
        combined[q] = combined.get(q, Q(0)) + w
    total = sum(combined.values(), Q(0))
    if not total:
        raise ValueError("zero finite support cannot define a recovery distribution")
    return [(q, w / total) for q, w in sorted(combined.items()) if w]


def _cdf(groups, components, z, left=False):
    no, intermediate, full = components
    result = Q(0)
    for q, weight in groups:
        if not q:
            conditional = int(z > 0 or z == 0 and not left)
        elif z < 0 or z == 0 and left:
            conditional = Q(0)
        elif z < q:
            conditional = full + intermediate * z / q
        elif z == q and left:
            conditional = full + intermediate
        else:
            conditional = Q(1)
        result += weight * conditional
    return result


def recovery_cdf(q_values, weights, delta, z, left=False):
    """Exact CDF; left=True retains the left trace of every point mass."""
    return _cdf(_prepare(q_values, weights), restoration_weights(delta), _fraction(z), left)


def _quantile(groups, components, p):
    if not 0 <= p <= 1:
        raise ValueError("quantile probability must lie in [0,1]")
    if p <= _cdf(groups, components, Q(0)):
        return Q(0)
    cuts = sorted({Q(0), Q(1), *(q for q, _ in groups)})
    for lo, hi in zip(cuts, cuts[1:]):
        at_lo, below_hi = _cdf(groups, components, lo), _cdf(groups, components, hi, left=True)
        if p <= below_hi and below_hi > at_lo:
            return lo + (hi - lo) * (p - at_lo) / (below_hi - at_lo)
        if p <= _cdf(groups, components, hi):
            return hi
    return Q(1)


def recovery_quantile(q_values, weights, delta, p):
    """Invert finite affine pieces and jumps, with p=0 set to the lower domain 0."""
    return _quantile(_prepare(q_values, weights), restoration_weights(delta), _fraction(p))


def recovery_score(q_values, weights, delta, truth):
    """Exact finite CRPS integrals; only serialized scores and intervals are floats."""
    groups, components, truth = _prepare(q_values, weights), restoration_weights(delta), _fraction(truth)
    if not 0 <= truth <= 1:
        raise ValueError("recovery-loss truth must lie in [0,1]")
    cuts = sorted({Q(0), Q(1), truth, *(q for q, _ in groups)})
    integral = Q(0)
    for lo, hi in zip(cuts, cuts[1:]):
        width = hi - lo
        offset = _cdf(groups, components, lo) - int(lo >= truth)
        slope = components[1] * sum((weight / q for q, weight in groups if q > lo), Q(0))
        integral += offset ** 2 * width + offset * slope * width ** 2 + slope ** 2 * width ** 3 / 3
    interval = [_quantile(groups, components, Q(1, 40)), _quantile(groups, components, Q(39, 40))]
    mean = (components[0] + components[1] / 2) * sum((q * weight for q, weight in groups), Q(0))
    return {"crps": float(integral), "central_95_interval": list(map(float, interval)),
            "truth_in_interval": bool(interval[0] <= truth <= interval[1]), "predictive_mean": float(mean)}
