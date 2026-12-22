"""Finite-amplitude and differential trajectory amplification diagnostics.

For two trajectories ``x_0(t, j)`` and ``x_e(t, j)``, this module defines

``A_(H,e) = ||(x_e - x_0) / s_out||_(H,w,p) / max(e_norm, d_floor)``.

The time-space norm is a weighted *mean* norm over a closed, sampled time
window and an explicit active spatial set.  Normalising the weights makes the
quantity invariant to a common change of coordinate units in quadrature
weights.  ``e_norm`` is either derived from the scaled trajectory difference
at ``input_time_index`` or supplied as a scalar amplitude divided by a scalar
input scale.

The differential quantity is a finite-difference diagnostic.  Neither
quantity, without a separate design and evidence chain, identifies causality
or establishes a phase transition.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

_AMPLIFICATION_CAVEAT = (
    "Descriptive finite-amplitude ratio only; it does not identify causality or establish "
    "a phase transition."
)
_DIFFERENTIAL_CAVEAT = (
    "Finite-difference diagnostic only; convergence in epsilon and discretisation must be "
    "checked before interpreting it as a local derivative."
)


def _finite_nonnegative(name: str, value: float) -> float:
    value = float(value)
    if not np.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must be finite and non-negative; got {value!r}")
    return value


def _positive_finite(name: str, value: float) -> float:
    value = float(value)
    if not np.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be finite and strictly positive; got {value!r}")
    return value


def _validate_norm_order(norm_order: float) -> float:
    if isinstance(norm_order, (bool, np.bool_)):
        raise TypeError("norm_order must be a real number, not bool")
    value = float(norm_order)
    if np.isinf(value) and value > 0.0:
        return value
    if not np.isfinite(value) or value < 1.0:
        raise ValueError("norm_order must be finite and >= 1, or positive infinity")
    return value


def _validate_result_scalar(name: str, value: float, *, positive: bool = False) -> None:
    if not np.isfinite(value) or value < 0.0 or (positive and value <= 0.0):
        qualifier = "positive" if positive else "non-negative"
        raise ValueError(f"{name} must be finite and {qualifier}")


@dataclass(frozen=True, slots=True)
class AmplificationResult:
    """Auditable result for ``A_(H,epsilon)``.

    ``epsilon`` is the unscaled scalar amplitude (or the unscaled spatial norm
    when derived).`normalized_epsilon`` is the denominator before flooring.
    A result marked ``degenerate`` must not be treated as an estimated gain.
    """

    value: float
    numerator: float
    epsilon: float
    normalized_epsilon: float
    effective_denominator: float
    denominator_floor: float
    denominator_was_floored: bool
    degenerate: bool
    epsilon_source: Literal["explicit_scalar", "trajectory_at_input_time"]
    input_time_index: int
    norm_order: float
    time_window: tuple[float, float]
    selected_time_indices: tuple[int, ...]
    n_active_space: int
    spatial_weight_sum: float
    time_weight_sum: float
    input_scale_mode: Literal["scalar", "spatial"]
    output_scale_mode: Literal["scalar", "spatial"]
    diagnostic_only: bool = False
    interpretation: str = _AMPLIFICATION_CAVEAT

    def __post_init__(self) -> None:
        for name in ("value", "numerator", "epsilon", "normalized_epsilon"):
            _validate_result_scalar(name, float(getattr(self, name)))
        _validate_result_scalar(
            "effective_denominator", self.effective_denominator, positive=True
        )
        _validate_result_scalar("denominator_floor", self.denominator_floor, positive=True)
        _validate_result_scalar("spatial_weight_sum", self.spatial_weight_sum, positive=True)
        _validate_result_scalar("time_weight_sum", self.time_weight_sum, positive=True)
        _validate_norm_order(self.norm_order)
        if self.input_time_index < 0:
            raise ValueError("input_time_index must be non-negative")
        if self.n_active_space <= 0:
            raise ValueError("n_active_space must be positive")
        if not self.selected_time_indices or any(i < 0 for i in self.selected_time_indices):
            raise ValueError("selected_time_indices must contain non-negative indices")
        if len(self.time_window) != 2 or self.time_window[0] > self.time_window[1]:
            raise ValueError("time_window must be an ordered pair")
        expected_flooring = self.normalized_epsilon <= self.denominator_floor
        if self.denominator_was_floored is not expected_flooring:
            raise ValueError("denominator_was_floored is inconsistent with the denominator")
        if self.degenerate is not expected_flooring:
            raise ValueError("degenerate is inconsistent with the denominator floor")
        expected_denominator = max(self.normalized_epsilon, self.denominator_floor)
        if not np.isclose(self.effective_denominator, expected_denominator, rtol=1e-13):
            raise ValueError("effective_denominator is inconsistent with flooring")
        expected_value = self.numerator / self.effective_denominator
        if not np.isclose(self.value, expected_value, rtol=1e-12, atol=0.0):
            raise ValueError("value is inconsistent with numerator and denominator")
        if self.diagnostic_only:
            raise ValueError("finite-amplitude results are not differential diagnostics")


@dataclass(frozen=True, slots=True)
class DifferentialAmplificationResult:
    """Forward or central finite-difference approximation of ``A_H``.

    This result is always marked diagnostic-only.  It does not perform an
    epsilon-to-zero extrapolation.
    """

    value: float
    scheme: Literal["forward", "central"]
    epsilon: float
    normalized_epsilon: float
    denominator_floor: float
    norm_order: float
    time_window: tuple[float, float]
    selected_time_indices: tuple[int, ...]
    n_active_space: int
    spatial_weight_sum: float
    time_weight_sum: float
    input_scale: float
    output_scale_mode: Literal["scalar", "spatial"]
    diagnostic_only: bool = True
    interpretation: str = _DIFFERENTIAL_CAVEAT

    def __post_init__(self) -> None:
        _validate_result_scalar("value", self.value)
        _validate_result_scalar("epsilon", self.epsilon, positive=True)
        _validate_result_scalar("normalized_epsilon", self.normalized_epsilon, positive=True)
        _validate_result_scalar("denominator_floor", self.denominator_floor, positive=True)
        _validate_result_scalar("spatial_weight_sum", self.spatial_weight_sum, positive=True)
        _validate_result_scalar("time_weight_sum", self.time_weight_sum, positive=True)
        _positive_finite("input_scale", self.input_scale)
        _validate_norm_order(self.norm_order)
        if self.normalized_epsilon <= self.denominator_floor:
            raise ValueError("normalized_epsilon must exceed denominator_floor")
        if self.n_active_space <= 0 or not self.selected_time_indices:
            raise ValueError("the differential result must contain active samples")
        if len(self.time_window) != 2 or self.time_window[0] > self.time_window[1]:
            raise ValueError("time_window must be an ordered pair")
        if not self.diagnostic_only:
            raise ValueError("differential results must remain diagnostic-only")


@dataclass(frozen=True, slots=True)
class SensitivityObservation:
    """One amplification result with four pre-specified sensitivity factors."""

    label: str
    result: AmplificationResult
    active_set_id: str
    epsilon: float
    grid_id: str
    coordinate_scale: float

    def __post_init__(self) -> None:
        for name in ("label", "active_set_id", "grid_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if not isinstance(self.result, AmplificationResult):
            raise TypeError("result must be an AmplificationResult")
        _finite_nonnegative("epsilon", self.epsilon)
        _positive_finite("coordinate_scale", self.coordinate_scale)


@dataclass(frozen=True, slots=True)
class FactorLevelSummary:
    """Degeneracy-aware amplification summary for one factor level."""

    factor: str
    level: str
    n_total: int
    n_non_degenerate: int
    n_degenerate: int
    minimum: float | None
    median: float | None
    maximum: float | None
    mean: float | None

    def __post_init__(self) -> None:
        if not self.factor or not self.level:
            raise ValueError("factor and level must be non-empty")
        if self.n_total <= 0:
            raise ValueError("n_total must be positive")
        if self.n_non_degenerate < 0 or self.n_degenerate < 0:
            raise ValueError("summary counts must be non-negative")
        if self.n_non_degenerate + self.n_degenerate != self.n_total:
            raise ValueError("summary counts must add to n_total")
        statistics = (self.minimum, self.median, self.maximum, self.mean)
        if self.n_non_degenerate == 0:
            if any(value is not None for value in statistics):
                raise ValueError("all-degenerate groups must have null statistics")
        else:
            if any(value is None or not np.isfinite(value) for value in statistics):
                raise ValueError("non-degenerate groups require finite statistics")


@dataclass(frozen=True, slots=True)
class SensitivitySummary:
    """Grouped active-set, epsilon, grid, and coordinate-scale sensitivity."""

    observations: tuple[SensitivityObservation, ...]
    overall: FactorLevelSummary
    by_active_set: tuple[FactorLevelSummary, ...]
    by_epsilon: tuple[FactorLevelSummary, ...]
    by_grid: tuple[FactorLevelSummary, ...]
    by_coordinate_scale: tuple[FactorLevelSummary, ...]
    interpretation: str = (
        "Descriptive robustness summary; degenerate denominator cases are counted but excluded "
        "from numerical summaries."
    )

    def __post_init__(self) -> None:
        if not self.observations:
            raise ValueError("observations must not be empty")
        if self.overall.n_total != len(self.observations):
            raise ValueError("overall count must match observations")
        for groups in (
            self.by_active_set,
            self.by_epsilon,
            self.by_grid,
            self.by_coordinate_scale,
        ):
            if not groups or sum(item.n_total for item in groups) != len(self.observations):
                raise ValueError("each factor grouping must partition all observations")


def _trajectory(name: str, values: ArrayLike) -> NDArray[np.float64]:
    array = np.asarray(values, dtype=np.float64)
    if array.ndim != 2:
        raise ValueError(f"{name} must have shape (time, space); got {array.shape}")
    if array.shape[0] < 1 or array.shape[1] < 1:
        raise ValueError(f"{name} must contain at least one time and one spatial sample")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must contain only finite values")
    return array


def _matching_trajectory(
    name: str, values: ArrayLike, expected_shape: tuple[int, int]
) -> NDArray[np.float64]:
    array = _trajectory(name, values)
    if array.shape != expected_shape:
        raise ValueError(f"{name} shape {array.shape} does not match {expected_shape}")
    return array


def _difference(
    name: str, left: NDArray[np.float64], right: NDArray[np.float64]
) -> NDArray[np.float64]:
    with np.errstate(over="ignore", invalid="ignore"):
        values = left - right
    if not np.all(np.isfinite(values)):
        raise ValueError(f"{name} difference is not finite")
    return values


def _vector(
    name: str,
    values: ArrayLike | None,
    size: int,
    *,
    positive: bool,
    default: float,
) -> NDArray[np.float64]:
    if values is None:
        array = np.full(size, default, dtype=np.float64)
    else:
        array = np.asarray(values, dtype=np.float64)
        if array.ndim != 1 or array.shape != (size,):
            raise ValueError(f"{name} must have shape ({size},); got {array.shape}")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must contain only finite values")
    if positive and np.any(array <= 0.0):
        raise ValueError(f"{name} must contain strictly positive values")
    if not positive and np.any(array < 0.0):
        raise ValueError(f"{name} must contain non-negative values")
    return array


def _scale_vector(
    name: str, values: ArrayLike | float, size: int
) -> tuple[NDArray[np.float64], Literal["scalar", "spatial"]]:
    array = np.asarray(values, dtype=np.float64)
    if array.ndim == 0:
        scale = _positive_finite(name, float(array))
        return np.full(size, scale, dtype=np.float64), "scalar"
    if array.ndim != 1 or array.shape != (size,):
        raise ValueError(f"{name} must be a positive scalar or have shape ({size},)")
    if not np.all(np.isfinite(array)) or np.any(array <= 0.0):
        raise ValueError(f"{name} must contain only finite, strictly positive values")
    return array, "spatial"


def _active_mask(values: ArrayLike | None, size: int) -> NDArray[np.bool_]:
    if values is None:
        return np.ones(size, dtype=np.bool_)
    array = np.asarray(values)
    if array.dtype.kind != "b" or array.ndim != 1 or array.shape != (size,):
        raise ValueError(f"active_mask must be boolean with shape ({size},)")
    if not np.any(array):
        raise ValueError("active_mask must activate at least one spatial sample")
    return array.astype(np.bool_, copy=False)


def _time_coordinates(values: ArrayLike | None, size: int) -> NDArray[np.float64]:
    if values is None:
        return np.arange(size, dtype=np.float64)
    array = np.asarray(values, dtype=np.float64)
    if array.ndim != 1 or array.shape != (size,):
        raise ValueError(f"times must have shape ({size},); got {array.shape}")
    if not np.all(np.isfinite(array)):
        raise ValueError("times must contain only finite values")
    if size > 1 and np.any(np.diff(array) <= 0.0):
        raise ValueError("times must be strictly increasing")
    return array


def _window_indices(
    times: NDArray[np.float64], time_window: tuple[float, float] | None
) -> tuple[tuple[float, float], NDArray[np.int64]]:
    if time_window is None:
        window = (float(times[0]), float(times[-1]))
    else:
        if len(time_window) != 2:
            raise ValueError("time_window must contain exactly (start, end)")
        start, end = (float(time_window[0]), float(time_window[1]))
        if not np.isfinite(start) or not np.isfinite(end) or start > end:
            raise ValueError("time_window must be finite and ordered")
        window = (start, end)
    indices = np.flatnonzero((times >= window[0]) & (times <= window[1])).astype(np.int64)
    if indices.size == 0:
        raise ValueError("time_window contains no trajectory samples")
    return window, indices


def _quadrature_weights(times: NDArray[np.float64]) -> NDArray[np.float64]:
    if times.size == 1:
        return np.ones(1, dtype=np.float64)
    gaps = np.diff(times)
    weights = np.empty(times.size, dtype=np.float64)
    weights[0] = 0.5 * gaps[0]
    weights[-1] = 0.5 * gaps[-1]
    if times.size > 2:
        weights[1:-1] = 0.5 * (gaps[:-1] + gaps[1:])
    return weights


def _time_weights(
    values: ArrayLike | None,
    times: NDArray[np.float64],
    indices: NDArray[np.int64],
) -> NDArray[np.float64]:
    if values is None:
        weights = _quadrature_weights(times[indices])
    else:
        full = _vector(
            "time_weights", values, times.size, positive=False, default=1.0
        )
        weights = full[indices]
    if float(np.sum(weights)) <= 0.0:
        raise ValueError("time_weights must have positive mass inside time_window")
    return weights


def _weighted_spatial_norm(
    values: NDArray[np.float64],
    weights: NDArray[np.float64],
    active: NDArray[np.bool_],
    norm_order: float,
) -> float:
    effective = active & (weights > 0.0)
    if not np.any(effective):
        raise ValueError("spatial_weights must be positive on at least one active sample")
    magnitudes = np.abs(values[effective])
    if np.isinf(norm_order):
        return float(np.max(magnitudes))
    peak = float(np.max(magnitudes))
    if peak == 0.0:
        return 0.0
    selected_weights = weights[effective]
    mean_power = np.sum(selected_weights * (magnitudes / peak) ** norm_order)
    mean_power /= np.sum(selected_weights)
    return float(peak * mean_power ** (1.0 / norm_order))


def _weighted_time_space_norm(
    values: NDArray[np.float64],
    indices: NDArray[np.int64],
    time_weights: NDArray[np.float64],
    spatial_weights: NDArray[np.float64],
    active: NDArray[np.bool_],
    norm_order: float,
) -> float:
    effective = active & (spatial_weights > 0.0)
    if not np.any(effective):
        raise ValueError("spatial_weights must be positive on at least one active sample")
    time_effective = time_weights > 0.0
    magnitudes = np.abs(values[indices][:, effective][time_effective])
    if np.isinf(norm_order):
        return float(np.max(magnitudes))
    peak = float(np.max(magnitudes))
    if peak == 0.0:
        return 0.0
    product_weights = (
        time_weights[time_effective, np.newaxis]
        * spatial_weights[effective][np.newaxis, :]
    )
    mean_power = np.sum(product_weights * (magnitudes / peak) ** norm_order)
    mean_power /= np.sum(product_weights)
    return float(peak * mean_power ** (1.0 / norm_order))


def finite_amplitude_amplification(
    baseline: ArrayLike,
    perturbed: ArrayLike,
    *,
    times: ArrayLike | None = None,
    time_window: tuple[float, float] | None = None,
    spatial_weights: ArrayLike | None = None,
    time_weights: ArrayLike | None = None,
    active_mask: ArrayLike | None = None,
    norm_order: float = 2.0,
    input_time_index: int = 0,
    epsilon: float | None = None,
    input_scale: ArrayLike | float = 1.0,
    output_scale: ArrayLike | float = 1.0,
    denominator_floor: float = 1e-12,
) -> AmplificationResult:
    """Compute the finite-amplitude trajectory ratio ``A_(H,epsilon)``.

    Parameters use trajectories of shape ``(time, space)``.  The sampled time
    window is closed.  Spatial and time weights define a normalised weighted
    mean ``L_p`` norm; zero-weight samples are excluded.

    If ``epsilon`` is omitted, its denominator is the weighted spatial norm of
    ``perturbed - baseline`` at ``input_time_index`` after division by
    ``input_scale``.  If ``epsilon`` is supplied, it is a non-negative scalar
    in input units and ``input_scale`` must be scalar.  In both cases the
    numerator is divided by ``output_scale``.  A denominator at or below the
    floor is returned but explicitly marked degenerate.
    """

    base = _trajectory("baseline", baseline)
    alt = _matching_trajectory("perturbed", perturbed, base.shape)
    n_time, n_space = base.shape
    if isinstance(input_time_index, (bool, np.bool_)) or not isinstance(
        input_time_index, (int, np.integer)
    ):
        raise TypeError("input_time_index must be an integer")
    input_time_index = int(input_time_index)
    if input_time_index < 0 or input_time_index >= n_time:
        raise ValueError(f"input_time_index must be in [0, {n_time - 1}]")

    order = _validate_norm_order(norm_order)
    floor = _positive_finite("denominator_floor", denominator_floor)
    coordinates = _time_coordinates(times, n_time)
    window, indices = _window_indices(coordinates, time_window)
    temporal_weights = _time_weights(time_weights, coordinates, indices)
    spatial = _vector(
        "spatial_weights", spatial_weights, n_space, positive=False, default=1.0
    )
    active = _active_mask(active_mask, n_space)
    effective_active = active & (spatial > 0.0)
    if not np.any(effective_active):
        raise ValueError("spatial_weights must be positive on at least one active sample")
    in_scale, input_scale_mode = _scale_vector("input_scale", input_scale, n_space)
    out_scale, output_scale_mode = _scale_vector("output_scale", output_scale, n_space)
    delta = _difference("trajectory", alt, base)
    numerator = _weighted_time_space_norm(
        delta / out_scale,
        indices,
        temporal_weights,
        spatial,
        active,
        order,
    )

    if epsilon is None:
        epsilon_unscaled = _weighted_spatial_norm(
            delta[input_time_index], spatial, active, order
        )
        normalized_epsilon = _weighted_spatial_norm(
            delta[input_time_index] / in_scale, spatial, active, order
        )
        source: Literal["explicit_scalar", "trajectory_at_input_time"] = (
            "trajectory_at_input_time"
        )
    else:
        epsilon_unscaled = _finite_nonnegative("epsilon", epsilon)
        if input_scale_mode != "scalar":
            raise ValueError(
                "explicit scalar epsilon requires scalar input_scale; omit epsilon to derive "
                "an amplitude under spatially varying scales"
            )
        normalized_epsilon = epsilon_unscaled / float(in_scale[0])
        source = "explicit_scalar"

    floored = normalized_epsilon <= floor
    effective_denominator = max(normalized_epsilon, floor)
    return AmplificationResult(
        value=numerator / effective_denominator,
        numerator=numerator,
        epsilon=epsilon_unscaled,
        normalized_epsilon=normalized_epsilon,
        effective_denominator=effective_denominator,
        denominator_floor=floor,
        denominator_was_floored=floored,
        degenerate=floored,
        epsilon_source=source,
        input_time_index=input_time_index,
        norm_order=order,
        time_window=window,
        selected_time_indices=tuple(int(i) for i in indices),
        n_active_space=int(np.count_nonzero(effective_active)),
        spatial_weight_sum=float(np.sum(spatial[effective_active])),
        time_weight_sum=float(np.sum(temporal_weights)),
        input_scale_mode=input_scale_mode,
        output_scale_mode=output_scale_mode,
    )


def differential_amplification(
    baseline: ArrayLike,
    positive_perturbed: ArrayLike,
    *,
    epsilon: float,
    negative_perturbed: ArrayLike | None = None,
    times: ArrayLike | None = None,
    time_window: tuple[float, float] | None = None,
    spatial_weights: ArrayLike | None = None,
    time_weights: ArrayLike | None = None,
    active_mask: ArrayLike | None = None,
    norm_order: float = 2.0,
    input_scale: float = 1.0,
    output_scale: ArrayLike | float = 1.0,
    denominator_floor: float = 1e-12,
) -> DifferentialAmplificationResult:
    """Return a forward or central finite-difference ``A_H`` diagnostic.

    ``positive_perturbed`` is the trajectory at ``+epsilon``.  Supplying
`negative_perturbed`` selects the central formula
    ``(x(+e)-x(-e))/(2*e)``; otherwise the forward formula is used.  No claim
    of convergence is made, and epsilon/grid sensitivity must be reported.
    """

    base = _trajectory("baseline", baseline)
    positive = _matching_trajectory("positive_perturbed", positive_perturbed, base.shape)
    negative = None
    if negative_perturbed is not None:
        negative = _matching_trajectory(
            "negative_perturbed", negative_perturbed, base.shape
        )
    n_time, n_space = base.shape
    epsilon = _positive_finite("epsilon", epsilon)
    scalar_input_scale = _positive_finite("input_scale", input_scale)
    normalized_epsilon = epsilon / scalar_input_scale
    floor = _positive_finite("denominator_floor", denominator_floor)
    if normalized_epsilon <= floor:
        raise ValueError("normalized epsilon must exceed denominator_floor")
    order = _validate_norm_order(norm_order)
    coordinates = _time_coordinates(times, n_time)
    window, indices = _window_indices(coordinates, time_window)
    temporal_weights = _time_weights(time_weights, coordinates, indices)
    spatial = _vector(
        "spatial_weights", spatial_weights, n_space, positive=False, default=1.0
    )
    active = _active_mask(active_mask, n_space)
    effective_active = active & (spatial > 0.0)
    if not np.any(effective_active):
        raise ValueError("spatial_weights must be positive on at least one active sample")
    out_scale, output_scale_mode = _scale_vector("output_scale", output_scale, n_space)

    if negative is None:
        difference = _difference("forward", positive, base)
        derivative = difference / out_scale / normalized_epsilon
        scheme: Literal["forward", "central"] = "forward"
    else:
        difference = _difference("central", positive, negative)
        derivative = difference / out_scale / (2.0 * normalized_epsilon)
        scheme = "central"
    value = _weighted_time_space_norm(
        derivative,
        indices,
        temporal_weights,
        spatial,
        active,
        order,
    )
    return DifferentialAmplificationResult(
        value=value,
        scheme=scheme,
        epsilon=epsilon,
        normalized_epsilon=normalized_epsilon,
        denominator_floor=floor,
        norm_order=order,
        time_window=window,
        selected_time_indices=tuple(int(i) for i in indices),
        n_active_space=int(np.count_nonzero(effective_active)),
        spatial_weight_sum=float(np.sum(spatial[effective_active])),
        time_weight_sum=float(np.sum(temporal_weights)),
        input_scale=scalar_input_scale,
        output_scale_mode=output_scale_mode,
    )


def _factor_summary(
    factor: str, level: str, observations: Sequence[SensitivityObservation]
) -> FactorLevelSummary:
    valid = [item.result.value for item in observations if not item.result.degenerate]
    if valid:
        values = np.asarray(valid, dtype=np.float64)
        minimum = float(np.min(values))
        median = float(np.median(values))
        maximum = float(np.max(values))
        mean = float(np.mean(values))
    else:
        minimum = median = maximum = mean = None
    return FactorLevelSummary(
        factor=factor,
        level=level,
        n_total=len(observations),
        n_non_degenerate=len(valid),
        n_degenerate=len(observations) - len(valid),
        minimum=minimum,
        median=median,
        maximum=maximum,
        mean=mean,
    )


def _group_summaries(
    observations: tuple[SensitivityObservation, ...],
    factor: str,
    levels: Sequence[str],
) -> tuple[FactorLevelSummary, ...]:
    return tuple(
        _factor_summary(
            factor,
            level,
            [
                item
                for item, item_level in zip(observations, levels, strict=True)
                if item_level == level
            ],
        )
        for level in sorted(set(levels))
    )


def _float_level(value: float) -> str:
    return format(float(value), ".17g")


def summarize_sensitivity(
    observations: Sequence[SensitivityObservation],
) -> SensitivitySummary:
    """Summarise four required sensitivity axes without hiding degeneracy.

    Degenerate denominator cases remain in counts and records but are excluded
    from numerical min/median/max/mean summaries, preventing floor-driven
    ratios from masquerading as sensitivity results.
    """

    records = tuple(observations)
    if not records:
        raise ValueError("observations must not be empty")
    if any(not isinstance(item, SensitivityObservation) for item in records):
        raise TypeError("every observation must be a SensitivityObservation")
    active_levels = [item.active_set_id for item in records]
    epsilon_levels = [_float_level(item.epsilon) for item in records]
    grid_levels = [item.grid_id for item in records]
    coordinate_levels = [_float_level(item.coordinate_scale) for item in records]
    return SensitivitySummary(
        observations=records,
        overall=_factor_summary("overall", "all", records),
        by_active_set=_group_summaries(records, "active_set", active_levels),
        by_epsilon=_group_summaries(records, "epsilon", epsilon_levels),
        by_grid=_group_summaries(records, "grid", grid_levels),
        by_coordinate_scale=_group_summaries(
            records, "coordinate_scale", coordinate_levels
        ),
    )
