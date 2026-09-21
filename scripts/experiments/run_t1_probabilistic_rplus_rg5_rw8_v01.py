"""Server-only kernels for the conditional probabilistic T1 R+ study.

The traffic generators are deliberately reachable only through
``ServerPhysicsAdapter``.  The numerical kernels in this module are pure and can
be contract-tested without evolving traffic.  The end-to-end study driver stays
fail-closed until the three method drivers and the prospective admission record
are complete.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import platform
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, NamedTuple, Sequence

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs/physics/t1_probabilistic_rplus_rg5_rw8_v0.1.json"
PARENT_RUNNER = (
    ROOT / "scripts/experiments/run_t1_de_global_search_g5_w8_cross_generator_v01.py"
)
SERVER_EXECUTION_ACK = "ACK_SERVER_ONLY_T1_PROBABILISTIC_RPLUS_RG5_RW8_V01"


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


PARENT = _load_module("t1_probabilistic_rplus_parent_v01", PARENT_RUNNER)
BASE = PARENT.BASE
MECHANISMS = tuple(PARENT.MECHANISMS)
PARAMETERS = tuple(PARENT.PARAMETERS)


class MethodFailure(RuntimeError):
    """A method cannot produce the frozen posterior sample."""


class ForwardBudgetExceeded(MethodFailure):
    """A method requested more full-horizon LTM calls than allowed."""


class AssimilationPacket(NamedTuple):
    """Only observations visible to one method at one issue time.

    No truth parameter, reference identity, missing value, delayed record, or
    future record is present on this interface.
    """

    candidate_mechanism: str
    issue_time_seconds: int
    flat_indices: tuple[int, ...]
    transformed_counts: tuple[float, ...]


class CoverageSummary(NamedTuple):
    nominal_level: float
    empirical_coverage: float
    mean_interval_width: float
    covered: np.ndarray
    lower: np.ndarray
    upper: np.ndarray


def anscombe_transform(counts: np.ndarray | Sequence[float] | float) -> np.ndarray:
    """Apply ``2 sqrt(y + 3/8)`` to finite nonnegative interval counts."""

    values = np.asarray(counts, dtype=np.float64)
    if not np.all(np.isfinite(values)) or np.any(values < 0.0):
        raise ValueError("Anscombe inputs must be finite nonnegative counts")
    return 2.0 * np.sqrt(values + 3.0 / 8.0)


def empirical_crps(
    posterior_draws: np.ndarray | Sequence[float],
    target: np.ndarray | Sequence[float] | float,
) -> np.ndarray:
    """Return elementwise empirical CRPS with draws on axis zero.

    The sorted-sample identity avoids constructing a 512 by 512 pairwise
    difference array for every target.
    """

    draws = np.asarray(posterior_draws, dtype=np.float64)
    truth = np.asarray(target, dtype=np.float64)
    if draws.ndim < 1 or draws.shape[0] < 1:
        raise ValueError("CRPS requires at least one posterior draw")
    if draws.shape[1:] != truth.shape:
        raise ValueError("posterior draws and target have different shapes")
    if not np.all(np.isfinite(draws)) or not np.all(np.isfinite(truth)):
        raise ValueError("CRPS inputs must be finite")
    draw_count = draws.shape[0]
    first_term = np.mean(np.abs(draws - truth), axis=0)
    ordered = np.sort(draws, axis=0)
    coefficients = (
        2.0 * np.arange(draw_count, dtype=np.float64) - draw_count + 1.0
    ).reshape((draw_count,) + (1,) * (draws.ndim - 1))
    second_term = np.sum(coefficients * ordered, axis=0) / float(draw_count**2)
    result = first_term - second_term
    return np.maximum(result, 0.0)


def central_interval_coverage(
    posterior_draws: np.ndarray,
    target: np.ndarray | Sequence[float] | float,
    nominal_level: float,
) -> CoverageSummary:
    """Compute equal-tail marginal coverage and interval sharpness."""

    draws = np.asarray(posterior_draws, dtype=np.float64)
    truth = np.asarray(target, dtype=np.float64)
    level = float(nominal_level)
    if draws.ndim < 1 or draws.shape[0] < 1 or draws.shape[1:] != truth.shape:
        raise ValueError("coverage draws and target have incompatible shapes")
    if not 0.0 < level < 1.0:
        raise ValueError("nominal coverage must lie strictly between zero and one")
    if not np.all(np.isfinite(draws)) or not np.all(np.isfinite(truth)):
        raise ValueError("coverage inputs must be finite")
    tail = (1.0 - level) / 2.0
    lower, upper = np.quantile(draws, [tail, 1.0 - tail], axis=0, method="linear")
    covered = np.logical_and(truth >= lower, truth <= upper)
    return CoverageSummary(
        nominal_level=level,
        empirical_coverage=float(np.mean(covered)),
        mean_interval_width=float(np.mean(upper - lower)),
        covered=np.asarray(covered, dtype=bool),
        lower=np.asarray(lower, dtype=np.float64),
        upper=np.asarray(upper, dtype=np.float64),
    )


def mcar_retained_mask(
    *,
    total_slots_per_sensor: int,
    sensor_count: int,
    missing_slots_per_sensor: int,
    seed: int,
) -> np.ndarray:
    """Draw a value-blind, within-sensor MCAR mask without replacement."""

    slot_count = int(total_slots_per_sensor)
    sensors = int(sensor_count)
    missing = int(missing_slots_per_sensor)
    if slot_count <= 0 or sensors <= 0 or not 0 <= missing < slot_count:
        raise ValueError("the MCAR dimensions or missing count are invalid")
    retained = np.ones((slot_count, sensors), dtype=bool)
    rng = np.random.default_rng(int(seed))
    for sensor_index in range(sensors):
        removed = rng.choice(slot_count, size=missing, replace=False)
        retained[removed, sensor_index] = False
    return retained


def interval_end_seconds(
    observation_start_seconds: int,
    observation_end_seconds: int,
    observation_interval_seconds: int,
) -> np.ndarray:
    """Return right-end labels for left-closed/right-open observation bins."""

    start = int(observation_start_seconds)
    end = int(observation_end_seconds)
    interval = int(observation_interval_seconds)
    if interval <= 0 or end <= start or (end - start) % interval:
        raise ValueError("the observation interval does not tile the time range")
    return np.arange(start + interval, end + 1, interval, dtype=np.int64)


def availability_mask(
    retained: np.ndarray,
    *,
    interval_ends_seconds: np.ndarray,
    sensor_delay_seconds: Sequence[int],
    issue_time_seconds: int,
) -> np.ndarray:
    """Mask records whose measurement and delay are complete by issue time."""

    keep = np.asarray(retained, dtype=bool)
    ends = np.asarray(interval_ends_seconds, dtype=np.int64)
    delays = np.asarray(sensor_delay_seconds, dtype=np.int64)
    if keep.shape != (ends.size, delays.size):
        raise ValueError("retention, interval-end, and sensor-delay shapes differ")
    if np.any(delays < 0) or np.any(np.diff(ends) <= 0):
        raise ValueError("interval ends must increase and delays must be nonnegative")
    clock_visible = ends[:, None] + delays[None, :] <= int(issue_time_seconds)
    return np.logical_and(keep, clock_visible)


def generate_poisson_count_realisation(
    noiseless_interval_counts: np.ndarray,
    retained: np.ndarray,
    *,
    seed: int,
) -> np.ndarray:
    """Generate counts only for slots retained before any values are drawn."""

    means = np.asarray(noiseless_interval_counts, dtype=np.float64)
    keep = np.asarray(retained, dtype=bool)
    if means.shape != keep.shape:
        raise ValueError("noiseless counts and retention mask have different shapes")
    if not np.all(np.isfinite(means)) or np.any(means < 0.0):
        raise ValueError("Poisson means must be finite and nonnegative")
    result = np.full(means.shape, np.nan, dtype=np.float64)
    rng = np.random.default_rng(int(seed))
    result[keep] = rng.poisson(means[keep]).astype(np.float64)
    return result


def assimilation_packet(
    candidate_mechanism: str,
    issue_time_seconds: int,
    observed_counts: np.ndarray,
    available: np.ndarray,
) -> AssimilationPacket:
    """Strip hidden records before values cross the method interface."""

    if candidate_mechanism not in MECHANISMS:
        raise ValueError("the conditioned candidate mechanism is unknown")
    counts = np.asarray(observed_counts, dtype=np.float64)
    visible = np.asarray(available, dtype=bool)
    if counts.shape != visible.shape:
        raise ValueError("observed counts and availability mask have different shapes")
    flat_indices = np.flatnonzero(visible.reshape(-1))
    values = counts.reshape(-1)[flat_indices]
    if flat_indices.size == 0 or not np.all(np.isfinite(values)):
        raise ValueError("an assimilation packet has no finite visible observations")
    transformed = anscombe_transform(values)
    return AssimilationPacket(
        candidate_mechanism=str(candidate_mechanism),
        issue_time_seconds=int(issue_time_seconds),
        flat_indices=tuple(int(value) for value in flat_indices),
        transformed_counts=tuple(float(value) for value in transformed),
    )


def incremental_assimilation_packet(
    candidate_mechanism: str,
    issue_time_seconds: int,
    observed_counts: np.ndarray,
    earlier_available: np.ndarray,
    current_available: np.ndarray,
) -> AssimilationPacket:
    """Construct the later ES-MDA/SMC packet from newly available records only."""

    earlier = np.asarray(earlier_available, dtype=bool)
    current = np.asarray(current_available, dtype=bool)
    if earlier.shape != current.shape or not np.all(np.logical_or(~earlier, current)):
        raise ValueError("later availability must contain the earlier information set")
    return assimilation_packet(
        candidate_mechanism,
        issue_time_seconds,
        observed_counts,
        np.logical_and(current, ~earlier),
    )


def packet_predictions(
    full_horizon_counts: np.ndarray, packet: AssimilationPacket
) -> np.ndarray:
    """Select and transform only the records named by an assimilation packet."""

    predictions = np.asarray(full_horizon_counts, dtype=np.float64)
    if predictions.ndim < 2:
        raise ValueError("full-horizon predictions need draw and observation axes")
    flattened = predictions.reshape(predictions.shape[0], -1)
    indices = np.asarray(packet.flat_indices, dtype=np.int64)
    if indices.size == 0 or np.any(indices < 0) or np.any(indices >= flattened.shape[1]):
        raise ValueError("an assimilation packet index is outside the prediction array")
    selected = flattened[:, indices]
    return anscombe_transform(selected)


def rank_one_latin_hypercube(
    *, ensemble_size: int, multipliers: Sequence[int], stratum_offset: float
) -> np.ndarray:
    """Construct the frozen common prior bank on the normalized cube."""

    size = int(ensemble_size)
    factors = tuple(int(value) for value in multipliers)
    offset = float(stratum_offset)
    if size <= 1 or len(factors) != 3 or not 0.0 < offset < 1.0:
        raise ValueError("the common-prior Latin hypercube contract is invalid")
    indices = np.arange(size, dtype=np.int64)[:, None]
    bank = (
        (indices * np.asarray(factors, dtype=np.int64)[None, :]) % size + offset
    ) / float(size)
    if any(np.unique(bank[:, axis]).size != size for axis in range(3)):
        raise ValueError("a common-prior coordinate is not Latin-hypercube stratified")
    return np.asarray(bank, dtype=np.float64)


def triangular_reflect(values: np.ndarray | Sequence[float]) -> np.ndarray:
    """Reflect arbitrary real coordinates into the closed unit interval."""

    array = np.asarray(values, dtype=np.float64)
    if not np.all(np.isfinite(array)):
        raise ValueError("triangular reflection requires finite coordinates")
    folded = np.mod(array, 2.0)
    return np.where(folded <= 1.0, folded, 2.0 - folded)


def normalized_profile(normalized: Sequence[float]) -> dict[str, float]:
    """Map a normalized R+ parameter vector to the reused physical profile."""

    point = np.asarray(normalized, dtype=np.float64)
    if point.shape != (3,) or not np.all(np.isfinite(point)) or np.any(point < 0.0) or np.any(point > 1.0):
        raise ValueError("a normalized parameter must lie in the unit cube")
    return {
        "plateau_supply_fraction_descriptor": float(0.15 + 0.20 * point[0]),
        "recovery_start_seconds": float(1800.0 + 600.0 * point[1]),
        "recovery_duration_seconds": float(300.0 + 600.0 * point[2]),
    }


def recovery_factor(
    candidate_mechanism: str,
    normalized: Sequence[float],
    time_seconds: np.ndarray | Sequence[float] | float,
) -> np.ndarray:
    """Evaluate the frozen mechanism-conditional recovery estimand."""

    profile = normalized_profile(normalized)
    times = np.asarray(time_seconds, dtype=np.float64)
    if not np.all(np.isfinite(times)):
        raise ValueError("recovery-factor times must be finite")
    plateau = profile["plateau_supply_fraction_descriptor"]
    recovery_start = profile["recovery_start_seconds"]
    duration = profile["recovery_duration_seconds"]
    supply = np.ones(times.shape, dtype=np.float64)
    event = times >= 1200.0
    plateau_region = np.logical_and(event, times < recovery_start)
    recovery_region = np.logical_and(
        times >= recovery_start, times < recovery_start + duration
    )
    supply[plateau_region] = plateau
    supply[recovery_region] = plateau + (1.0 - plateau) * (
        (times[recovery_region] - recovery_start) / duration
    )
    if candidate_mechanism == MECHANISMS[0]:
        return supply
    if candidate_mechanism == MECHANISMS[1]:
        return np.minimum(1.0, (16.0 / 9.0) * supply)
    raise ValueError("the conditioned candidate mechanism is unknown")


def es_mda_update(
    parameter_ensemble: np.ndarray,
    predicted_transformed_observations: np.ndarray,
    packet: AssimilationPacket,
    *,
    inflation_factor: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Perform one perturbed-observation ES-MDA update with unit error variance."""

    parameters = np.asarray(parameter_ensemble, dtype=np.float64)
    predictions = np.asarray(predicted_transformed_observations, dtype=np.float64)
    observed = np.asarray(packet.transformed_counts, dtype=np.float64)
    inflation = float(inflation_factor)
    if parameters.ndim != 2 or parameters.shape[0] < 2 or parameters.shape[1] != 3:
        raise ValueError("ES-MDA requires an N by 3 parameter ensemble with N at least two")
    if predictions.shape != (parameters.shape[0], observed.size) or observed.size == 0:
        raise ValueError("ES-MDA prediction and visible-observation shapes differ")
    if inflation <= 0.0 or not np.isfinite(inflation):
        raise ValueError("ES-MDA inflation must be finite and positive")
    if not np.all(np.isfinite(parameters)) or not np.all(np.isfinite(predictions)):
        raise MethodFailure("ES-MDA received a nonfinite ensemble")
    parameter_anomaly = parameters - np.mean(parameters, axis=0, keepdims=True)
    prediction_anomaly = predictions - np.mean(predictions, axis=0, keepdims=True)
    denominator = float(parameters.shape[0] - 1)
    cross_covariance = parameter_anomaly.T @ prediction_anomaly / denominator
    prediction_covariance = prediction_anomaly.T @ prediction_anomaly / denominator
    system = prediction_covariance + inflation * np.eye(observed.size)
    try:
        gain = np.linalg.solve(system, cross_covariance.T).T
    except np.linalg.LinAlgError as exc:
        raise MethodFailure("the ES-MDA covariance solve failed") from exc
    perturbed = observed[None, :] + np.sqrt(inflation) * rng.standard_normal(
        size=predictions.shape
    )
    updated = parameters + (perturbed - predictions) @ gain.T
    updated = triangular_reflect(updated)
    if not np.all(np.isfinite(updated)):
        raise MethodFailure("ES-MDA produced nonfinite parameters")
    return updated


def ensemble_spread_diagnostics(parameter_ensemble: np.ndarray) -> dict[str, Any]:
    """Summarize posterior spread without changing the ensemble."""

    ensemble = np.asarray(parameter_ensemble, dtype=np.float64)
    if ensemble.ndim != 2 or ensemble.shape[0] < 2 or ensemble.shape[1] != 3:
        raise ValueError("ensemble diagnostics require an N by 3 array")
    covariance = np.cov(ensemble, rowvar=False, ddof=1)
    eigenvalues = np.linalg.eigvalsh(covariance)
    return {
        "coordinate_standard_deviation": [
            float(value) for value in np.std(ensemble, axis=0, ddof=1)
        ],
        "covariance_eigenvalues": [float(value) for value in eigenvalues],
        "minimum_covariance_eigenvalue": float(eigenvalues[0]),
        "unique_parameter_count_rounded_12": int(
            np.unique(np.round(ensemble, 12), axis=0).shape[0]
        ),
    }


class ForwardCallBudget:
    """Count method requests while caching identical exact-LTM trajectories."""

    def __init__(
        self,
        evaluator: Callable[[np.ndarray], Any],
        *,
        total_cap: int,
        phase_caps: dict[str, int],
    ) -> None:
        self._evaluator = evaluator
        self.total_cap = int(total_cap)
        self.phase_caps = {str(key): int(value) for key, value in phase_caps.items()}
        if self.total_cap <= 0 or not self.phase_caps or any(
            value < 0 for value in self.phase_caps.values()
        ):
            raise ValueError("forward-call caps must be nonnegative and nonempty")
        if sum(self.phase_caps.values()) > self.total_cap:
            raise ValueError("phase caps exceed the total forward-call cap")
        self.requests = 0
        self.solver_runs = 0
        self.cache_hits = 0
        self.phase_requests = {key: 0 for key in self.phase_caps}
        self._cache: dict[tuple[float, float, float], Any] = {}

    @staticmethod
    def _key(normalized: np.ndarray | Sequence[float]) -> tuple[float, float, float]:
        point = np.asarray(normalized, dtype=np.float64)
        if point.shape != (3,) or not np.all(np.isfinite(point)):
            raise ValueError("a forward request must contain three finite coordinates")
        if np.any(point < 0.0) or np.any(point > 1.0):
            raise ValueError("a forward request lies outside the normalized cube")
        return tuple(float(value) for value in np.round(point, 12))  # type: ignore[return-value]

    def evaluate(self, normalized: np.ndarray | Sequence[float], *, phase: str) -> Any:
        phase_name = str(phase)
        if phase_name not in self.phase_caps:
            raise ValueError("an unknown forward-call phase was requested")
        if self.requests >= self.total_cap:
            raise ForwardBudgetExceeded("the method exhausted its total LTM request cap")
        if self.phase_requests[phase_name] >= self.phase_caps[phase_name]:
            raise ForwardBudgetExceeded(
                f"the method exhausted its {phase_name} LTM request cap"
            )
        self.requests += 1
        self.phase_requests[phase_name] += 1
        key = self._key(normalized)
        if key in self._cache:
            self.cache_hits += 1
            return self._cache[key]
        value = self._evaluator(np.asarray(key, dtype=np.float64))
        self.solver_runs += 1
        self._cache[key] = value
        return value

    def summary(self) -> dict[str, Any]:
        return {
            "request_count": self.requests,
            "actual_solver_run_count": self.solver_runs,
            "cache_hit_count": self.cache_hits,
            "phase_request_count": dict(self.phase_requests),
            "total_cap": self.total_cap,
            "phase_caps": dict(self.phase_caps),
        }


def four_dvar_negative_log_likelihood(
    normalized: np.ndarray | Sequence[float],
    packet: AssimilationPacket,
    calls: ForwardCallBudget,
    *,
    phase: str,
) -> float:
    """Evaluate the bounded uniform-prior 4D-Var objective on visible records."""

    point = np.asarray(normalized, dtype=np.float64)
    if point.shape != (3,) or np.any(point < 0.0) or np.any(point > 1.0):
        return float("inf")
    prediction = np.asarray(calls.evaluate(point, phase=phase), dtype=np.float64)
    if prediction.ndim != 2:
        raise MethodFailure("a 4D-Var forward call has an invalid observation shape")
    flat = prediction.reshape(-1)
    indices = np.asarray(packet.flat_indices, dtype=np.int64)
    if np.any(indices >= flat.size) or not np.all(np.isfinite(flat[indices])):
        raise MethodFailure("a 4D-Var forward call has invalid visible predictions")
    residual = anscombe_transform(flat[indices]) - np.asarray(
        packet.transformed_counts, dtype=np.float64
    )
    return 0.5 * float(residual @ residual)


def normalized_weights_from_log(log_weights: np.ndarray | Sequence[float]) -> np.ndarray:
    """Normalize log weights stably; negative infinity denotes zero weight."""

    values = np.asarray(log_weights, dtype=np.float64)
    if values.ndim != 1 or values.size == 0 or np.any(np.isnan(values)) or np.any(np.isposinf(values)):
        raise ValueError("log weights must be a nonempty vector without NaN or +inf")
    maximum = float(np.max(values))
    if not np.isfinite(maximum):
        raise MethodFailure("all SMC log weights are negative infinity")
    unnormalised = np.exp(values - maximum)
    total = float(np.sum(unnormalised))
    if not np.isfinite(total) or total <= 0.0:
        raise MethodFailure("SMC log weights cannot be normalized")
    return unnormalised / total


def effective_sample_size(weights: np.ndarray | Sequence[float]) -> float:
    """Return ``1 / sum(w**2)`` after verifying normalized nonnegative weights."""

    values = np.asarray(weights, dtype=np.float64)
    if values.ndim != 1 or values.size == 0 or not np.all(np.isfinite(values)) or np.any(values < 0.0):
        raise ValueError("SMC weights must be a finite nonnegative vector")
    total = float(np.sum(values))
    if not np.isclose(total, 1.0, rtol=0.0, atol=1e-12):
        raise ValueError("SMC weights must sum to one")
    return float(1.0 / np.sum(values * values))


def systematic_resample(
    weights: np.ndarray | Sequence[float], rng: np.random.Generator
) -> np.ndarray:
    """Return systematic-resampling ancestor indices."""

    values = np.asarray(weights, dtype=np.float64)
    _ = effective_sample_size(values)
    count = values.size
    positions = (float(rng.random()) + np.arange(count, dtype=np.float64)) / count
    cumulative = np.cumsum(values)
    cumulative[-1] = 1.0
    return np.searchsorted(cumulative, positions, side="right").astype(np.int64)


def conditional_effective_sample_size(
    weights: np.ndarray | Sequence[float],
    incremental_log_likelihood: np.ndarray | Sequence[float],
    *,
    delta_beta: float,
) -> float:
    """Return the CESS for a proposed likelihood-tempering increment.

    Unlike absolute ESS, CESS equals ``N`` at zero increment even when the
    current weights are unequal.  This is the bridge target; absolute ESS is
    reserved for the separately frozen resampling decision.
    """

    probabilities = np.asarray(weights, dtype=np.float64)
    likelihood = np.asarray(incremental_log_likelihood, dtype=np.float64)
    increment = float(delta_beta)
    _ = effective_sample_size(probabilities)
    if likelihood.shape != probabilities.shape:
        raise ValueError("CESS weights and likelihoods have incompatible shapes")
    if increment < 0.0 or not np.isfinite(increment):
        raise ValueError("the CESS beta increment must be finite and nonnegative")
    if np.any(np.isnan(likelihood)) or np.any(np.isposinf(likelihood)):
        raise MethodFailure("the incremental likelihood is nonfinite")
    if increment == 0.0:
        return float(probabilities.size)
    scaled = increment * likelihood
    finite = np.isfinite(scaled)
    if not np.any(finite):
        raise MethodFailure("the CESS likelihood increment has no finite support")
    shift = float(np.max(scaled[finite]))
    factors = np.zeros_like(scaled)
    factors[finite] = np.exp(scaled[finite] - shift)
    first_moment = float(np.sum(probabilities * factors))
    second_moment = float(np.sum(probabilities * factors * factors))
    if first_moment <= 0.0 or second_moment <= 0.0:
        raise MethodFailure("the CESS likelihood moments are degenerate")
    return float(probabilities.size * first_moment**2 / second_moment)


def largest_tempering_increment(
    log_weights: np.ndarray | Sequence[float],
    incremental_log_likelihood: np.ndarray | Sequence[float],
    *,
    current_beta: float,
    target_ess_fraction: float,
    tolerance: float = 1e-12,
) -> float:
    """Find the largest beta increment retaining the requested CESS."""

    base = np.asarray(log_weights, dtype=np.float64)
    likelihood = np.asarray(incremental_log_likelihood, dtype=np.float64)
    beta = float(current_beta)
    fraction = float(target_ess_fraction)
    if base.ndim != 1 or likelihood.shape != base.shape or base.size < 2:
        raise ValueError("tempering weights and likelihoods have incompatible shapes")
    if not 0.0 <= beta <= 1.0 or not 0.0 < fraction <= 1.0:
        raise ValueError("tempering beta or ESS target is invalid")
    if np.any(np.isnan(likelihood)) or np.any(np.isposinf(likelihood)):
        raise MethodFailure("the incremental likelihood is nonfinite")
    remaining = 1.0 - beta
    if remaining <= tolerance:
        return 0.0

    current_weights = normalized_weights_from_log(base)

    def predicted_cess(increment: float) -> float:
        return conditional_effective_sample_size(
            current_weights, likelihood, delta_beta=increment
        )

    target = fraction * base.size
    if predicted_cess(remaining) >= target:
        return remaining
    lower, upper = 0.0, remaining
    for _ in range(80):
        midpoint = (lower + upper) / 2.0
        if predicted_cess(midpoint) >= target:
            lower = midpoint
        else:
            upper = midpoint
        if upper - lower <= tolerance:
            break
    return lower


def weighted_particle_covariance(
    particles: np.ndarray, weights: np.ndarray | Sequence[float]
) -> np.ndarray:
    """Compute the weighted population covariance used by the SMC move kernel."""

    values = np.asarray(particles, dtype=np.float64)
    probabilities = np.asarray(weights, dtype=np.float64)
    if values.ndim != 2 or values.shape[1] != 3 or values.shape[0] != probabilities.size:
        raise ValueError("particle and weight shapes differ")
    _ = effective_sample_size(probabilities)
    mean = np.sum(values * probabilities[:, None], axis=0)
    anomalies = values - mean
    covariance = (anomalies * probabilities[:, None]).T @ anomalies
    if not np.all(np.isfinite(covariance)):
        raise MethodFailure("the weighted particle covariance is nonfinite")
    return covariance


def smc_proposal_covariance(
    particles: np.ndarray, weights: np.ndarray | Sequence[float]
) -> np.ndarray:
    """Apply the frozen ``2.38**2 / dimension`` SMC proposal scaling."""

    dimension = 3
    return (2.38**2 / dimension) * weighted_particle_covariance(
        particles, weights
    )


def reflected_random_walk_metropolis(
    particles: np.ndarray,
    current_log_target: np.ndarray,
    log_target: Callable[[np.ndarray], float],
    *,
    covariance: np.ndarray,
    rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Run one reflected Gaussian random-walk Metropolis sweep."""

    values = np.asarray(particles, dtype=np.float64)
    current = np.asarray(current_log_target, dtype=np.float64)
    proposal_covariance = np.asarray(covariance, dtype=np.float64)
    if values.ndim != 2 or values.shape[1] != 3 or current.shape != (values.shape[0],):
        raise ValueError("SMC move particles and target values have incompatible shapes")
    if proposal_covariance.shape != (3, 3) or not np.all(np.isfinite(proposal_covariance)):
        raise ValueError("SMC move covariance must be finite and 3 by 3")
    try:
        proposals = triangular_reflect(
            values + rng.multivariate_normal(np.zeros(3), proposal_covariance, size=values.shape[0])
        )
    except np.linalg.LinAlgError as exc:
        raise MethodFailure("the SMC proposal covariance is not usable") from exc
    proposal_target = np.asarray(
        [float(log_target(proposal)) for proposal in proposals], dtype=np.float64
    )
    if np.any(np.isnan(proposal_target)) or np.any(np.isposinf(proposal_target)):
        raise MethodFailure("an SMC proposal target is invalid")
    log_uniform = np.log(rng.random(values.shape[0]))
    accepted = log_uniform < np.minimum(0.0, proposal_target - current)
    moved = values.copy()
    moved[accepted] = proposals[accepted]
    updated_target = current.copy()
    updated_target[accepted] = proposal_target[accepted]
    return moved, updated_target, accepted


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    """Validate the executable portions of the frozen R+ machine contract."""

    if config.get("schema_version") != "1.0":
        raise ValueError("the R+ schema version differs")
    policy = config["execution_policy"]
    if (
        policy["traffic_evolution"] != "SERVER_ONLY"
        or policy["required_server_acknowledgement"] != SERVER_EXECUTION_ACK
        or policy["allowed_output_files"] != ["run.log", "run-summary.json"]
    ):
        raise ValueError("the R+ server execution policy differs")
    physics = config["physics"]
    parent_path = ROOT / physics["parent_config_path"]
    parent_config = json.loads(parent_path.read_text(encoding="utf-8"))
    if parent_config["experiment_id"] != physics["parent_experiment_id"]:
        raise ValueError("the reused parent experiment identity differs")
    if physics["reuse_parent_ctm_exact_ltm_and_observation_operator"] is not True:
        raise ValueError("the parent CTM/exact-LTM reuse contract differs")
    parent_validated = PARENT._validate_contract(copy.deepcopy(parent_config))
    if (
        physics["reference_generator"] != "GODUNOV_CTM"
        or physics["candidate_generator"] != "EXACT_INDEPENDENT_CUMULATIVE_CURVE_LTM"
        or float(physics["cell_width_m"])
        != float(parent_config["reference_generator"]["cell_width_m"])
        or float(physics["time_step_seconds"])
        != float(parent_config["reference_generator"]["time_step_seconds"])
        or int(physics["ctm_cell_count"])
        != int(parent_config["reference_generator"]["cell_count"])
        or int(physics["ctm_solver_steps_per_reference"])
        != int(parent_config["reference_generator"]["solver_steps_per_run"])
    ):
        raise ValueError("the reused parent traffic physics differs")
    observation = config["observation_process"]
    if tuple(observation["sensor_order"]) != tuple(
        parent_config["observation_operator"]["sensor_order"]
    ):
        raise ValueError("the R+ observation sensors differ from the parent operator")
    ends = interval_end_seconds(
        observation["observation_start_seconds"],
        observation["observation_end_seconds"],
        observation["observation_interval_seconds"],
    )
    if ends.size != int(observation["missingness"]["total_slots_per_sensor"]):
        raise ValueError("the R+ observation time-bin count differs")
    prior = config["common_prior"]
    prior_bank = rank_one_latin_hypercube(
        ensemble_size=prior["ensemble_size_per_mechanism"],
        multipliers=prior["rank_one_latin_hypercube_multipliers"],
        stratum_offset=prior["stratum_offset"],
    )
    methods = {row["method_id"]: row for row in config["methods"]}
    if tuple(methods) != ("ES_MDA", "SC_4DVAR_LAPLACE", "RESAMPLE_MOVE_SMC"):
        raise ValueError("the frozen R+ method order differs")
    es_mda = methods["ES_MDA"]
    if not np.isclose(sum(1.0 / float(value) for value in es_mda["issue_2100_inflation_factors"]), 1.0) or not np.isclose(
        sum(1.0 / float(value) for value in es_mda["issue_2700_inflation_factors"]), 1.0
    ):
        raise ValueError("the ES-MDA inflation schedule differs")
    four_dvar = methods["SC_4DVAR_LAPLACE"]
    smc = methods["RESAMPLE_MOVE_SMC"]
    total_cap = int(config["resource_contract"]["full_horizon_ltm_forward_call_cap_per_method_reference"])
    if 2 * (
        int(four_dvar["optimization_and_hessian_call_cap_per_issue_time"])
        + int(four_dvar["posterior_predictive_call_count_per_issue_time"])
    ) != total_cap:
        raise ValueError("the 4D-Var call schedule does not close")
    if (
        smc["tempering_bridge_target"] != "CONDITIONAL_ESS"
        or int(smc["tempering_move_stages_per_issue_time"])
        * int(smc["proposal_forward_calls_per_sweep"])
        * int(smc["move_sweeps_per_tempering_bridge"])
        != int(smc["move_forward_call_cap_per_issue_time"])
        or 2 * (
            int(smc["move_forward_call_cap_per_issue_time"])
            + int(smc["posterior_predictive_call_count_per_issue_time"])
        )
        != total_cap
    ):
        raise ValueError("the SMC call schedule does not close")
    profiles: list[dict[str, Any]] = []
    for cohort_name, expected_prefix, expected_count in (
        ("development_profiles", "RG", 5),
        ("validation_profiles", "RW", 8),
    ):
        rows = config[cohort_name]
        if len(rows) != expected_count or [row["profile_id"] for row in rows] != [
            f"{expected_prefix}{index:02d}" for index in range(1, expected_count + 1)
        ]:
            raise ValueError(f"the {expected_prefix} profile identities differ")
        for row in rows:
            mapped = normalized_profile(row["normalized_coordinates"])
            if any(
                not np.isclose(float(row[name]), float(mapped[name]), rtol=0.0, atol=1e-12)
                for name in PARAMETERS
            ):
                raise ValueError(f"a {expected_prefix} normalized-to-physical mapping differs")
            profiles.append(copy.deepcopy(row))
    return {
        "parent_config": parent_config,
        "parent_validated": parent_validated,
        "prior_bank": prior_bank,
        "interval_ends_seconds": ends,
        "development_references": BASE._reference_definitions(
            config["development_profiles"], "PROBABILISTIC_RPLUS_DEVELOPMENT"
        ),
        "validation_references": BASE._reference_definitions(
            config["validation_profiles"], "PROBABILISTIC_RPLUS_VALIDATION"
        ),
    }


def _require_server_execution(config: dict[str, Any], acknowledgement: str) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution requires the declared server OS")
    if not ((3, 11) <= tuple(sys.version_info[:2]) < (3, 14)):
        raise RuntimeError("traffic evolution requires project-supported Python >=3.11,<3.14")
    if np.__version__ != policy["required_numpy_version"]:
        raise RuntimeError("traffic evolution requires the frozen NumPy version")
    if acknowledgement != policy["required_server_acknowledgement"]:
        raise RuntimeError("the exact server-only execution acknowledgement is required")


class ServerPhysicsAdapter:
    """Guarded access to the reused Godunov-CTM and exact-LTM functions."""

    def __init__(self, config: dict[str, Any], *, server_execution_ack: str) -> None:
        _require_server_execution(config, server_execution_ack)
        self.config = config
        self.validated = _validate_contract(config)

    def ctm_reference(
        self, truth_mechanism: str, normalized: Sequence[float]
    ) -> tuple[np.ndarray, dict[str, Any]]:
        if truth_mechanism not in MECHANISMS:
            raise ValueError("the CTM truth mechanism is unknown")
        reference_context = self.validated["parent_validated"]["reference_context"]
        observations, summary = BASE.DOWNSTREAM_RUNNER._run_ctm_reference(
            reference_context["ctm_parent_config"],
            reference_context["base_config"],
            truth_mechanism,
            normalized_profile(normalized),
            reference_context["source_column_indices"],
        )
        values = np.asarray(observations, dtype=np.float64)
        if values.shape != (40, 3) or not np.all(np.isfinite(values)) or np.any(values < -1e-10):
            raise MethodFailure("a reused CTM reference has invalid observations")
        physics = self.config["physics"]
        if (
            summary["method"] != "GODUNOV_CTM"
            or float(summary["cell_width_m"]) != float(physics["cell_width_m"])
            or int(summary["budget"]["solver_steps"])
            != int(physics["ctm_solver_steps_per_reference"])
            or int(summary["budget"]["ctm_cell_updates"])
            != int(physics["ctm_solver_steps_per_reference"])
            * int(physics["ctm_cell_count"])
            or not BASE._physical_valid(reference_context["config"], summary)
        ):
            raise MethodFailure("a reused CTM reference violates physical validity")
        return values, summary

    def exact_ltm_forward(
        self, candidate_mechanism: str, normalized: Sequence[float]
    ) -> tuple[np.ndarray, dict[str, Any], dict[str, int]]:
        if candidate_mechanism not in MECHANISMS:
            raise ValueError("the conditioned exact-LTM mechanism is unknown")
        search_context = self.validated["parent_validated"]["search_context"]
        candidate = BASE._candidate_row(
            search_context["config"],
            candidate_mechanism,
            normalized_profile(normalized),
            prefix="PROBABILISTIC_RPLUS",
        )
        observations, physical, budget = BASE._execute_ltm(search_context, candidate)
        values = np.asarray(observations, dtype=np.float64)
        if values.shape != (40, 3) or not np.all(np.isfinite(values)) or np.any(values < -1e-10):
            raise MethodFailure("a reused exact-LTM trajectory has invalid observations")
        if not BASE._physical_valid(search_context["config"], physical):
            raise MethodFailure("a reused exact-LTM trajectory violates physical validity")
        physics = self.config["physics"]
        if (
            int(budget["solver_steps"])
            != int(physics["ltm_solver_steps_per_forward_call"])
            or int(budget["link_steps"])
            != int(physics["ltm_link_steps_per_forward_call"])
        ):
            raise MethodFailure("a reused exact-LTM trajectory has an invalid budget")
        return values, physical, budget

    def conditioned_ltm_evaluator(
        self, candidate_mechanism: str
    ) -> Callable[[np.ndarray], np.ndarray]:
        """Bind the known mechanism so method calls expose only parameters."""

        if candidate_mechanism not in MECHANISMS:
            raise ValueError("the conditioned exact-LTM mechanism is unknown")

        def evaluate(normalized: np.ndarray) -> np.ndarray:
            observations, _, _ = self.exact_ltm_forward(
                candidate_mechanism, normalized
            )
            return observations

        return evaluate


def contract_preflight(config: dict[str, Any]) -> dict[str, Any]:
    """Validate contracts without constructing a physics adapter or evolving traffic."""

    validated = _validate_contract(copy.deepcopy(config))
    return {
        "status": "ZERO_TRAFFIC_CONTRACT_PREFLIGHT_PASSED",
        "experiment_id": config["experiment_id"],
        "prior_member_count": int(validated["prior_bank"].shape[0]),
        "development_reference_count": len(validated["development_references"]),
        "validation_reference_count": len(validated["validation_references"]),
        "traffic_evolution_performed": False,
    }


def run_experiment(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    """Fail closed until the complete method/reference orchestration is frozen."""

    _require_server_execution(config, server_execution_ack)
    _validate_contract(copy.deepcopy(config))
    if not source_commit:
        raise ValueError("source commit must be specified")
    del output_dir
    raise NotImplementedError(
        "the R+ algorithm kernels are implemented, but the complete prospective "
        "method/reference orchestration is not yet frozen; no traffic was evolved"
    )


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--contract-preflight-only", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--source-commit")
    parser.add_argument("--server-execution-ack")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.contract_preflight_only:
        print(json.dumps(contract_preflight(config), sort_keys=True, separators=(",", ":")))
        return 0
    if args.output_dir is None or args.source_commit is None or args.server_execution_ack is None:
        raise SystemExit(
            "--output-dir, --source-commit, and --server-execution-ack are required for a server run"
        )
    result = run_experiment(
        config,
        output_dir=args.output_dir,
        source_commit=args.source_commit,
        server_execution_ack=args.server_execution_ack,
    )
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
