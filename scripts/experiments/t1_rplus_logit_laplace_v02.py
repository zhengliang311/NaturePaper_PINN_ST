"""Development-only logit-space 4D-Var/Laplace components for the R+ study.

The common prior is uniform in normalized x.  After x = sigmoid(z), its
density with respect to dz contains the transform Jacobian.  All optimization
and local Gaussian calculations here use that z-space density; the original
v0.1 implementation and its negative result are unchanged.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from scipy.special import expit


def normalized_to_logit(normalized: np.ndarray) -> np.ndarray:
    """Map one interior normalized parameter vector to an unbounded start."""

    point = np.asarray(normalized, dtype=np.float64)
    if point.shape != (3,) or not np.all(np.isfinite(point)) or np.any(
        (point <= 0.0) | (point >= 1.0)
    ):
        raise ValueError("a logit start must be an interior three-parameter point")
    return np.log(point) - np.log1p(-point)


def logit_to_normalized(logit: np.ndarray) -> np.ndarray:
    """Map a logit vector or a batch of logit draws to normalized parameters."""

    return expit(np.asarray(logit, dtype=np.float64))


def logit_negative_log_posterior(
    logit: np.ndarray,
    negative_log_likelihood: Callable[[np.ndarray], float],
) -> float:
    """Preserve the uniform-in-x prior when evaluating an objective in z."""

    point = np.asarray(logit, dtype=np.float64)
    if point.shape != (3,) or not np.all(np.isfinite(point)):
        raise ValueError("the logit point must be finite and three-dimensional")
    transformed = logit_to_normalized(point)
    jacobian_cost = np.sum(np.logaddexp(0.0, point) + np.logaddexp(0.0, -point))
    return float(negative_log_likelihood(transformed) + jacobian_cost)


def central_difference_hessian_logit_3d(
    objective: Callable[[np.ndarray], float], mode_logit: np.ndarray, *, step: float
) -> np.ndarray:
    """Use the same 19 objective evaluations as v0.1, without x-box clipping."""

    mode = np.asarray(mode_logit, dtype=np.float64)
    if mode.shape != (3,) or not np.all(np.isfinite(mode)) or step <= 0.0:
        raise ValueError("the logit mode or Hessian step is invalid")

    def evaluate(point: np.ndarray) -> float:
        value = float(objective(point))
        if not np.isfinite(value):
            raise ValueError("a logit Hessian objective value is nonfinite")
        return value

    basis = np.eye(3, dtype=np.float64)
    centre = evaluate(mode)
    hessian = np.zeros((3, 3), dtype=np.float64)
    for axis in range(3):
        plus = evaluate(mode + step * basis[axis])
        minus = evaluate(mode - step * basis[axis])
        hessian[axis, axis] = (plus - 2.0 * centre + minus) / step**2
    for first in range(3):
        for second in range(first + 1, 3):
            plus_plus = evaluate(mode + step * (basis[first] + basis[second]))
            plus_minus = evaluate(mode + step * (basis[first] - basis[second]))
            minus_plus = evaluate(mode + step * (-basis[first] + basis[second]))
            minus_minus = evaluate(mode - step * (basis[first] + basis[second]))
            value = (plus_plus - plus_minus - minus_plus + minus_minus) / (4.0 * step**2)
            hessian[first, second] = hessian[second, first] = value
    return hessian


def logit_laplace_draws(
    mode_logit: np.ndarray,
    hessian_logit: np.ndarray,
    *,
    draw_count: int,
    rng: np.random.Generator,
) -> dict[str, np.ndarray | int]:
    """Draw a strict Gaussian Laplace approximation in z, then map to x."""

    mode = np.asarray(mode_logit, dtype=np.float64)
    hessian = np.asarray(hessian_logit, dtype=np.float64)
    if mode.shape != (3,) or hessian.shape != (3, 3) or draw_count <= 0:
        raise ValueError("the logit Laplace dimensions or draw count are invalid")
    if not np.all(np.isfinite(mode)) or not np.all(np.isfinite(hessian)):
        raise ValueError("the logit mode and Hessian must be finite")
    if not np.allclose(hessian, hessian.T, rtol=0.0, atol=1e-12):
        raise ValueError("the logit Hessian must be symmetric")
    np.linalg.cholesky(hessian)
    covariance = np.linalg.inv(hessian)
    proposals = rng.multivariate_normal(mode, covariance, size=draw_count)
    return {
        "parameters": logit_to_normalized(proposals),
        "mode_logit": mode.copy(),
        "mode_normalized": logit_to_normalized(mode),
        "covariance_logit": covariance,
        "hessian_eigenvalues": np.linalg.eigvalsh(hessian),
        "laplace_proposal_count": int(draw_count),
    }
