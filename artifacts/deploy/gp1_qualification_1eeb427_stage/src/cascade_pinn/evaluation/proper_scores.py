"""Strict proper-score primitives for later frozen evaluation protocols.

These functions do not choose endpoints, weights, scales, partitions, or a
primary estimator.  Those choices must be frozen before confirmatory use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray


EnsembleEstimator = Literal["empirical_cdf", "fair_finite_ensemble"]


def _finite_array(name: str, values: ArrayLike) -> NDArray[np.float64]:
    array = np.asarray(values, dtype=np.float64)
    if array.size == 0:
        raise ValueError(f"{name} must not be empty")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must contain only finite values")
    return array


def _weights_and_mask(
    shape: tuple[int, ...],
    *,
    weights: ArrayLike | None,
    active_mask: ArrayLike | None,
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    if weights is None:
        weight_array = np.ones(shape, dtype=np.float64)
    else:
        try:
            weight_array = np.broadcast_to(_finite_array("weights", weights), shape).copy()
        except ValueError as exc:
            raise ValueError(f"weights cannot broadcast to observation shape {shape}") from exc
        if np.any(weight_array < 0.0):
            raise ValueError("weights must be non-negative")
    if active_mask is None:
        mask = np.ones(shape, dtype=np.bool_)
    else:
        raw_mask = np.asarray(active_mask)
        if raw_mask.dtype != np.bool_:
            raise TypeError("active_mask must have boolean dtype")
        try:
            mask = np.broadcast_to(raw_mask, shape).copy()
        except ValueError as exc:
            raise ValueError(f"active_mask cannot broadcast to observation shape {shape}") from exc
    effective = mask & (weight_array > 0.0)
    if not np.any(effective):
        raise ValueError("at least one active observation must have positive weight")
    return weight_array, effective


def _scale(shape: tuple[int, ...], scale: ArrayLike | float) -> NDArray[np.float64]:
    scale_array = _finite_array("scale", scale)
    try:
        result = np.broadcast_to(scale_array, shape).copy()
    except ValueError as exc:
        raise ValueError(f"scale cannot broadcast to observation shape {shape}") from exc
    if np.any(result <= 0.0):
        raise ValueError("scale must be strictly positive")
    return result


def _clip_roundoff_negative(
    name: str,
    values: NDArray[np.float64],
    *reference_terms: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Clip only roundoff-scale negatives and fail on a material invariant breach."""

    magnitude = np.ones(values.shape, dtype=np.float64)
    for term in reference_terms:
        magnitude = np.maximum(magnitude, np.abs(term))
    tolerance = 64.0 * np.finfo(np.float64).eps * magnitude
    if np.any(values < -tolerance):
        minimum = float(np.min(values - (-tolerance)))
        raise FloatingPointError(
            f"{name} violated non-negativity beyond its roundoff bound "
            f"(minimum margin {minimum:.6e})"
        )
    return np.where(values < 0.0, 0.0, values)


@dataclass(frozen=True, slots=True)
class ScoreSummary:
    """Auditable weighted score with all unaggregated component values."""

    value: float
    component_scores: NDArray[np.float64]
    effective_mask: NDArray[np.bool_]
    weight_sum: float
    n_total: int
    n_active: int
    n_excluded: int
    score_name: str
    estimator: str
    dimensionless: bool

    def __post_init__(self) -> None:
        scores = np.array(self.component_scores, dtype=np.float64, copy=True)
        mask = np.array(self.effective_mask, dtype=np.bool_, copy=True)
        if not np.all(np.isfinite(scores)) or np.any(scores < 0.0):
            raise ValueError("component_scores must be finite and non-negative")
        scores.setflags(write=False)
        mask.setflags(write=False)
        object.__setattr__(self, "component_scores", scores)
        object.__setattr__(self, "effective_mask", mask)
        if not isinstance(self.dimensionless, bool):
            raise TypeError("dimensionless must be bool")
        if not self.score_name.strip() or not self.estimator.strip():
            raise ValueError("score_name and estimator must be non-empty")
        if not np.isfinite(self.value) or self.value < 0.0:
            raise ValueError("score value must be finite and non-negative")
        if self.component_scores.shape != self.effective_mask.shape:
            raise ValueError("component_scores and effective_mask must have identical shapes")
        if self.effective_mask.dtype != np.bool_:
            raise TypeError("effective_mask must have boolean dtype")
        if self.n_total != self.component_scores.size:
            raise ValueError("n_total is inconsistent with component_scores")
        if self.n_active != int(np.count_nonzero(self.effective_mask)):
            raise ValueError("n_active is inconsistent with effective_mask")
        if self.n_excluded != self.n_total - self.n_active:
            raise ValueError("n_excluded is inconsistent")
        if not np.isfinite(self.weight_sum) or self.weight_sum <= 0.0:
            raise ValueError("weight_sum must be finite and positive")


def ensemble_crps(
    observations: ArrayLike,
    ensemble: ArrayLike,
    *,
    ensemble_axis: int = -1,
    estimator: EnsembleEstimator = "empirical_cdf",
    scale: ArrayLike | float = 1.0,
    weights: ArrayLike | None = None,
    active_mask: ArrayLike | None = None,
) -> ScoreSummary:
    """Compute a dimensionless weighted mean CRPS from ensemble forecasts.

    ``empirical_cdf`` is the CRPS of the finite empirical predictive CDF.
    ``fair_finite_ensemble`` applies the finite-ensemble correction and requires
    at least two members.  The two estimators answer different questions and
    must never be switched after looking at a locked result.
    """

    truth = _finite_array("observations", observations)
    draws = _finite_array("ensemble", ensemble)
    if draws.ndim != truth.ndim + 1:
        raise ValueError("ensemble must have exactly one more dimension than observations")
    if isinstance(ensemble_axis, (bool, np.bool_)) or not isinstance(
        ensemble_axis, (int, np.integer)
    ):
        raise TypeError("ensemble_axis must be an integer")
    axis = int(ensemble_axis)
    if axis < 0:
        axis += draws.ndim
    if axis < 0 or axis >= draws.ndim:
        raise ValueError("ensemble_axis is out of range")
    draws = np.moveaxis(draws, axis, -1)
    if draws.shape[:-1] != truth.shape:
        raise ValueError(
            "ensemble non-member dimensions must exactly match observations after moving axis"
        )
    members = draws.shape[-1]
    if estimator not in {"empirical_cdf", "fair_finite_ensemble"}:
        raise ValueError("unknown ensemble CRPS estimator")
    if estimator == "fair_finite_ensemble" and members < 2:
        raise ValueError("fair_finite_ensemble requires at least two ensemble members")

    scales = _scale(truth.shape, scale)
    normalized_draws = draws / scales[..., None]
    normalized_truth = truth / scales
    first_term = np.mean(np.abs(normalized_draws - normalized_truth[..., None]), axis=-1)
    # For sorted x_(i), sum_{i<j}|x_i-x_j| equals
    # sum_i (2*i-M-1)*x_(i).  This avoids an O(M^2) pairwise tensor.
    sorted_draws = np.sort(normalized_draws, axis=-1)
    coefficients = 2.0 * np.arange(1, members + 1, dtype=np.float64) - members - 1.0
    # The coefficients sum to zero, so subtracting one common reference is
    # mathematically exact.  Centering on the observation prevents catastrophic
    # cancellation when forecasts are expressed on a large absolute origin
    # (for example Unix timestamps) but have much smaller pairwise spreads.
    centered_sorted_draws = sorted_draws - normalized_truth[..., None]
    pairwise_half_sum = np.sum(
        centered_sorted_draws * coefficients,
        axis=-1,
        dtype=np.float64,
    )
    if estimator == "empirical_cdf":
        second_term = pairwise_half_sum / (members * members)
    else:
        second_term = pairwise_half_sum / (members * (members - 1))
    raw_component_scores = first_term - second_term
    component_scores = _clip_roundoff_negative(
        "CRPS", raw_component_scores, first_term, second_term
    )
    weight_array, effective = _weights_and_mask(
        truth.shape, weights=weights, active_mask=active_mask
    )
    weight_sum = float(np.sum(weight_array[effective], dtype=np.float64))
    value = float(
        np.sum(component_scores[effective] * weight_array[effective], dtype=np.float64)
        / weight_sum
    )
    return ScoreSummary(
        value=value,
        component_scores=np.asarray(component_scores, dtype=np.float64),
        effective_mask=effective,
        weight_sum=weight_sum,
        n_total=truth.size,
        n_active=int(np.count_nonzero(effective)),
        n_excluded=truth.size - int(np.count_nonzero(effective)),
        score_name="CRPS",
        estimator=estimator,
        dimensionless=True,
    )


def brier_score(
    outcomes: ArrayLike,
    probabilities: ArrayLike,
    *,
    weights: ArrayLike | None = None,
    active_mask: ArrayLike | None = None,
) -> ScoreSummary:
    """Compute the weighted Brier score for explicitly binary outcomes."""

    truth = _finite_array("outcomes", outcomes)
    forecast = _finite_array("probabilities", probabilities)
    if truth.shape != forecast.shape:
        raise ValueError("outcomes and probabilities must have identical shapes")
    if np.any((truth != 0.0) & (truth != 1.0)):
        raise ValueError("outcomes must be exactly binary (0 or 1)")
    if np.any((forecast < 0.0) | (forecast > 1.0)):
        raise ValueError("probabilities must lie in [0, 1]")
    component_scores = np.square(forecast - truth)
    weight_array, effective = _weights_and_mask(
        truth.shape, weights=weights, active_mask=active_mask
    )
    weight_sum = float(np.sum(weight_array[effective], dtype=np.float64))
    value = float(
        np.sum(component_scores[effective] * weight_array[effective], dtype=np.float64)
        / weight_sum
    )
    return ScoreSummary(
        value=value,
        component_scores=component_scores,
        effective_mask=effective,
        weight_sum=weight_sum,
        n_total=truth.size,
        n_active=int(np.count_nonzero(effective)),
        n_excluded=truth.size - int(np.count_nonzero(effective)),
        score_name="BRIER",
        estimator="binary_probability",
        dimensionless=True,
    )
