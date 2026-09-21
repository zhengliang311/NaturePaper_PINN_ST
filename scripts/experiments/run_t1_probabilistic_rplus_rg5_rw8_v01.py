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
from importlib.metadata import PackageNotFoundError, version as package_version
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


class ObjectiveCallCapReached(RuntimeError):
    """One 4D-Var path reached its prospective objective-call allocation."""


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


class ReportingDraws(NamedTuple):
    parameters: np.ndarray
    equal_weights: np.ndarray
    ancestor_indices: np.ndarray


class TruncatedGaussianDraws(NamedTuple):
    parameters: np.ndarray
    proposal_count: int


def _seed_sequence(material: int | Sequence[int] | np.random.SeedSequence) -> np.random.SeedSequence:
    if isinstance(material, np.random.SeedSequence):
        return material
    if isinstance(material, (int, np.integer)):
        return np.random.SeedSequence(int(material))
    components = tuple(int(value) for value in material)
    if not components or any(value < 0 for value in components):
        raise ValueError("SeedSequence components must be nonnegative integers")
    return np.random.SeedSequence(components)


def observation_seed_components(
    config: dict[str, Any],
    *,
    cohort: str,
    reference_ordinal: int,
    process: str,
) -> tuple[int, int, int, int]:
    contract = config["observation_process"]["seed_sequence_contract"]
    cohort_name = str(cohort)
    process_name = str(process)
    if cohort_name not in contract["cohort_codes"] or process_name not in contract["process_codes"]:
        raise ValueError("an observation random-stream component code is unknown")
    ordinal = int(reference_ordinal)
    reference_counts = {
        "DEVELOPMENT": int(config["cohort_contract"]["development_reference_count"]),
        "VALIDATION": int(config["cohort_contract"]["validation_reference_count"]),
    }
    if not 0 <= ordinal < reference_counts[cohort_name]:
        raise ValueError("an observation reference ordinal is outside its cohort")
    return (
        int(contract["master_seed"]),
        int(contract["cohort_codes"][cohort_name]),
        ordinal,
        int(contract["process_codes"][process_name]),
    )


def observation_seed_sequence(
    config: dict[str, Any],
    *,
    cohort: str,
    reference_ordinal: int,
    process: str,
) -> np.random.SeedSequence:
    return _seed_sequence(
        observation_seed_components(
            config,
            cohort=cohort,
            reference_ordinal=reference_ordinal,
            process=process,
        )
    )


def canonical_reference_ordinal(
    config: dict[str, Any],
    *,
    cohort: str,
    profile_id: str,
    mechanism: str,
) -> int:
    """Map a profile-mechanism reference to its schedule-independent ordinal."""

    cohort_name = str(cohort)
    profile_key = (
        "development_profiles" if cohort_name == "DEVELOPMENT" else "validation_profiles"
    )
    if cohort_name not in {"DEVELOPMENT", "VALIDATION"} or mechanism not in MECHANISMS:
        raise ValueError("a reference ordinal cohort or mechanism is unknown")
    profile_ids = [str(row["profile_id"]) for row in config[profile_key]]
    if profile_id not in profile_ids:
        raise ValueError("a reference ordinal profile is unknown")
    return 2 * profile_ids.index(profile_id) + MECHANISMS.index(mechanism)


def method_seed_components(
    config: dict[str, Any],
    *,
    method_id: str,
    cohort: str,
    reference_ordinal: int,
    issue_time_seconds: int,
    purpose: str,
    stage_index: int,
) -> tuple[int, int, int, int, int, int]:
    methods = {row["method_id"]: row for row in config["methods"]}
    contract = config["method_random_stream_contract"]
    if method_id not in methods or cohort not in contract["cohort_codes"]:
        raise ValueError("a method random-stream method or cohort is unknown")
    issue_key = str(int(issue_time_seconds))
    if issue_key not in contract["issue_codes"] or purpose not in contract["purpose_codes"]:
        raise ValueError("a method random-stream issue or purpose is unknown")
    ordinal = int(reference_ordinal)
    maximum = int(
        config["cohort_contract"][
            "development_reference_count" if cohort == "DEVELOPMENT" else "validation_reference_count"
        ]
    )
    stage = int(stage_index)
    schedule = contract["purpose_stage_count_per_issue_by_method"]
    allowed = schedule.get(method_id, {})
    if purpose not in allowed or not 0 <= stage < int(allowed[purpose]):
        raise ValueError("a method random-stream purpose or stage is outside its schedule")
    if not 0 <= ordinal < maximum:
        raise ValueError("a method random-stream ordinal or stage is invalid")
    return (
        int(methods[method_id]["random_seed_base"]),
        int(contract["cohort_codes"][cohort]),
        ordinal,
        int(contract["issue_codes"][issue_key]),
        int(contract["purpose_codes"][purpose]),
        stage,
    )


def method_seed_sequence(config: dict[str, Any], **components: Any) -> np.random.SeedSequence:
    return _seed_sequence(method_seed_components(config, **components))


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


def future_interval_mask(
    interval_ends_seconds: np.ndarray | Sequence[int],
    *,
    issue_time_seconds: int,
    evaluation_end_seconds: int,
) -> np.ndarray:
    """Select exactly the future intervals with end labels after issue time."""

    ends = np.asarray(interval_ends_seconds, dtype=np.int64)
    if ends.ndim != 1 or ends.size == 0 or np.any(np.diff(ends) <= 0):
        raise ValueError("future interval ends must be a nonempty increasing vector")
    issue = int(issue_time_seconds)
    evaluation_end = int(evaluation_end_seconds)
    if evaluation_end <= issue:
        raise ValueError("future evaluation must end after issue time")
    return np.logical_and(ends > issue, ends <= evaluation_end)


def skill_score(method_score: float, common_prior_score: float) -> float:
    """Return the frozen score skill ``1 - method / common_prior``."""

    method = float(method_score)
    prior = float(common_prior_score)
    if not np.isfinite(method) or not np.isfinite(prior) or method < 0.0 or prior <= 0.0:
        raise ValueError("skill scores require finite nonnegative method and positive prior scores")
    return float(1.0 - method / prior)


def select_development_method(
    issue_2700_scores: dict[str, float],
    qualifying_methods: Sequence[str],
    *,
    fixed_method_order: Sequence[str],
    comparison_tolerance: float,
) -> str:
    """Select by score, using only fixed method order inside the tolerance."""

    qualifying = tuple(str(value) for value in qualifying_methods)
    order = tuple(str(value) for value in fixed_method_order)
    tolerance = float(comparison_tolerance)
    if not qualifying or tolerance < 0.0 or not np.isfinite(tolerance):
        raise ValueError("development selection inputs are invalid")
    if set(qualifying) - set(order) or set(qualifying) - set(issue_2700_scores):
        raise ValueError("a qualifying method is missing from scores or fixed order")
    scores = {method: float(issue_2700_scores[method]) for method in qualifying}
    if any(not np.isfinite(value) for value in scores.values()):
        raise ValueError("development selection scores must be finite")
    minimum = min(scores.values())
    tied = {method for method, value in scores.items() if value <= minimum + tolerance}
    return next(method for method in order if method in tied)


def mcar_retained_mask(
    *,
    total_slots_per_sensor: int,
    sensor_count: int,
    missing_slots_per_sensor: int,
    seed: int | Sequence[int] | np.random.SeedSequence,
) -> np.ndarray:
    """Draw a value-blind, within-sensor MCAR mask without replacement."""

    slot_count = int(total_slots_per_sensor)
    sensors = int(sensor_count)
    missing = int(missing_slots_per_sensor)
    if slot_count <= 0 or sensors <= 0 or not 0 <= missing < slot_count:
        raise ValueError("the MCAR dimensions or missing count are invalid")
    retained = np.ones((slot_count, sensors), dtype=bool)
    rng = np.random.default_rng(_seed_sequence(seed))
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
    seed: int | Sequence[int] | np.random.SeedSequence,
) -> np.ndarray:
    """Generate counts only for slots retained before any values are drawn."""

    means = np.asarray(noiseless_interval_counts, dtype=np.float64)
    keep = np.asarray(retained, dtype=bool)
    if means.shape != keep.shape:
        raise ValueError("noiseless counts and retention mask have different shapes")
    if not np.all(np.isfinite(means)) or np.any(means < 0.0):
        raise ValueError("Poisson means must be finite and nonnegative")
    result = np.full(means.shape, np.nan, dtype=np.float64)
    rng = np.random.default_rng(_seed_sequence(seed))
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


class CappedObjective:
    """Enforce a hard objective-call cap independently for one 4D-Var start."""

    def __init__(self, objective: Callable[[np.ndarray], float], *, call_cap: int) -> None:
        self._objective = objective
        self.call_cap = int(call_cap)
        self.call_count = 0
        self.best_point: np.ndarray | None = None
        self.best_value = float("inf")
        if self.call_cap <= 0:
            raise ValueError("an objective-call cap must be positive")

    def __call__(self, normalized: np.ndarray | Sequence[float]) -> float:
        if self.call_count >= self.call_cap:
            raise ObjectiveCallCapReached(
                "a 4D-Var path reached its hard objective-call cap"
            )
        self.call_count += 1
        point = np.asarray(normalized, dtype=np.float64)
        value = float(self._objective(point))
        if not np.isfinite(value):
            raise MethodFailure("a 4D-Var objective value is nonfinite")
        if (
            self.best_point is None
            or value < self.best_value
            or (
                value == self.best_value
                and tuple(float(item) for item in point)
                < tuple(float(item) for item in self.best_point)
            )
        ):
            self.best_value = value
            self.best_point = point.copy()
        return value

    def best_evaluated(self) -> tuple[np.ndarray, float]:
        if self.best_point is None or not np.isfinite(self.best_value):
            raise MethodFailure("a 4D-Var path has no finite evaluated point")
        return self.best_point.copy(), float(self.best_value)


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


def select_four_dvar_mode(candidates: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Apply the frozen objective, point, then start-index ordering."""

    rows: list[dict[str, Any]] = []
    for candidate in candidates:
        objective = float(candidate["objective"])
        point = np.asarray(candidate["normalized"], dtype=np.float64)
        start_index = int(candidate["start_index"])
        if not np.isfinite(objective) or point.shape != (3,) or not np.all(np.isfinite(point)):
            raise MethodFailure("a 4D-Var path candidate is invalid")
        rows.append(
            {
                **candidate,
                "objective": objective,
                "normalized": [float(value) for value in point],
                "start_index": start_index,
            }
        )
    if not rows:
        raise MethodFailure("4D-Var produced no path candidate")
    return min(
        rows,
        key=lambda row: (
            float(row["objective"]),
            *tuple(float(value) for value in row["normalized"]),
            int(row["start_index"]),
        ),
    )


def central_difference_hessian_3d(
    objective: Callable[[np.ndarray], float],
    mode: np.ndarray | Sequence[float],
    *,
    step: float,
) -> np.ndarray:
    """Evaluate the fixed central 19-point Hessian stencil in three dimensions."""

    point = np.asarray(mode, dtype=np.float64)
    h = float(step)
    if point.shape != (3,) or not np.all(np.isfinite(point)) or not np.isfinite(h) or h <= 0.0:
        raise ValueError("the Hessian mode or step is invalid")
    if np.any(point < h) or np.any(point > 1.0 - h):
        raise MethodFailure("the 4D-Var mode is outside the Hessian interior box")

    def evaluate(value: np.ndarray) -> float:
        result = float(objective(value))
        if not np.isfinite(result):
            raise MethodFailure("a Hessian stencil objective is nonfinite")
        return result

    centre = evaluate(point)
    hessian = np.zeros((3, 3), dtype=np.float64)
    basis = np.eye(3, dtype=np.float64)
    for axis in range(3):
        plus = evaluate(point + h * basis[axis])
        minus = evaluate(point - h * basis[axis])
        hessian[axis, axis] = (plus - 2.0 * centre + minus) / (h * h)
    for first in range(3):
        for second in range(first + 1, 3):
            plus_plus = evaluate(point + h * basis[first] + h * basis[second])
            plus_minus = evaluate(point + h * basis[first] - h * basis[second])
            minus_plus = evaluate(point - h * basis[first] + h * basis[second])
            minus_minus = evaluate(point - h * basis[first] - h * basis[second])
            value = (plus_plus - plus_minus - minus_plus + minus_minus) / (4.0 * h * h)
            hessian[first, second] = value
            hessian[second, first] = value
    return hessian


def strict_laplace_covariance(hessian: np.ndarray) -> np.ndarray:
    """Invert a finite symmetric strictly-PD Hessian without regularization."""

    matrix = np.asarray(hessian, dtype=np.float64)
    if matrix.shape != (3, 3) or not np.all(np.isfinite(matrix)):
        raise MethodFailure("the 4D-Var Hessian is nonfinite or has the wrong shape")
    if not np.allclose(matrix, matrix.T, rtol=0.0, atol=1e-12):
        raise MethodFailure("the 4D-Var Hessian is not symmetric")
    try:
        np.linalg.cholesky(matrix)
        covariance = np.linalg.inv(matrix)
    except np.linalg.LinAlgError as exc:
        raise MethodFailure("the 4D-Var Hessian is not strictly positive definite") from exc
    if not np.all(np.isfinite(covariance)):
        raise MethodFailure("the inverse 4D-Var Hessian is nonfinite")
    return covariance


def rejection_truncated_gaussian(
    mode: np.ndarray | Sequence[float],
    covariance: np.ndarray,
    *,
    draw_count: int,
    proposal_cap: int,
    rng: np.random.Generator,
) -> TruncatedGaussianDraws:
    """Retain the first in-cube Gaussian proposals in their generated order."""

    mean = np.asarray(mode, dtype=np.float64)
    matrix = np.asarray(covariance, dtype=np.float64)
    requested = int(draw_count)
    cap = int(proposal_cap)
    if (
        mean.shape != (3,)
        or not np.all(np.isfinite(mean))
        or np.any(mean < 0.0)
        or np.any(mean > 1.0)
        or matrix.shape != (3, 3)
        or not np.all(np.isfinite(matrix))
        or requested <= 0
        or cap < requested
    ):
        raise ValueError("the truncated-Gaussian contract is invalid")
    try:
        np.linalg.cholesky(matrix)
    except np.linalg.LinAlgError as exc:
        raise MethodFailure("the truncated-Gaussian covariance is not strictly positive definite") from exc
    accepted: list[np.ndarray] = []
    proposals = 0
    while proposals < cap and len(accepted) < requested:
        proposal = rng.multivariate_normal(mean, matrix, check_valid="raise")
        proposals += 1
        if np.all((proposal >= 0.0) & (proposal <= 1.0)):
            accepted.append(np.asarray(proposal, dtype=np.float64))
    if len(accepted) != requested:
        raise MethodFailure("the truncated-Gaussian proposal cap was exhausted")
    return TruncatedGaussianDraws(np.stack(accepted, axis=0), proposals)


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


def systematic_reporting_draws(
    particles: np.ndarray,
    weights: np.ndarray | Sequence[float],
    *,
    draw_count: int,
    rng: np.random.Generator,
) -> ReportingDraws:
    """Create equal-weight scoring draws without mutating sequential state."""

    values = np.asarray(particles, dtype=np.float64)
    probabilities = np.asarray(weights, dtype=np.float64)
    requested = int(draw_count)
    if (
        values.ndim != 2
        or values.shape[0] != probabilities.size
        or not np.all(np.isfinite(values))
        or requested <= 0
    ):
        raise ValueError("reporting particles, weights, or draw count are invalid")
    _ = effective_sample_size(probabilities)
    if requested != probabilities.size:
        raise ValueError("the frozen reporting resample requires one draw per particle")
    ancestors = systematic_resample(probabilities, rng)
    draws = np.asarray(values[ancestors], dtype=np.float64).copy()
    equal = np.full(requested, 1.0 / requested, dtype=np.float64)
    return ReportingDraws(draws, equal, ancestors)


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
    """Return the frozen scaled diagonal weighted-variance proposal."""

    dimension = 3
    covariance = weighted_particle_covariance(particles, weights)
    diagonal = (2.38**2 / dimension) * np.diag(covariance)
    if not np.all(np.isfinite(diagonal)) or np.any(diagonal <= 0.0):
        raise MethodFailure("the SMC proposal diagonal is nonfinite or nonpositive")
    return np.diag(diagonal)


def reflected_random_walk_metropolis(
    particles: np.ndarray,
    current_log_target: np.ndarray,
    log_target: Callable[[np.ndarray], float],
    *,
    covariance: np.ndarray,
    proposal_rng: np.random.Generator,
    acceptance_rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Run one reflected Gaussian random-walk Metropolis sweep."""

    values = np.asarray(particles, dtype=np.float64)
    current = np.asarray(current_log_target, dtype=np.float64)
    proposal_covariance = np.asarray(covariance, dtype=np.float64)
    if (
        values.ndim != 2
        or values.shape[1] != 3
        or not np.all(np.isfinite(values))
        or np.any(values < 0.0)
        or np.any(values > 1.0)
        or current.shape != (values.shape[0],)
        or np.any(np.isnan(current))
        or np.any(np.isposinf(current))
    ):
        raise ValueError("SMC move particles and target values have incompatible shapes")
    if proposal_covariance.shape != (3, 3) or not np.all(np.isfinite(proposal_covariance)):
        raise ValueError("SMC move covariance must be finite and 3 by 3")
    diagonal = np.diag(proposal_covariance)
    if (
        not np.array_equal(proposal_covariance, np.diag(diagonal))
        or np.any(diagonal <= 0.0)
    ):
        raise MethodFailure("the SMC move covariance must have a strictly positive diagonal only")
    try:
        proposals = triangular_reflect(
            values
            + proposal_rng.multivariate_normal(
                np.zeros(3), proposal_covariance, size=values.shape[0]
            )
        )
    except np.linalg.LinAlgError as exc:
        raise MethodFailure("the SMC proposal covariance is not usable") from exc
    proposal_target = np.asarray(
        [float(log_target(proposal)) for proposal in proposals], dtype=np.float64
    )
    if np.any(np.isnan(proposal_target)) or np.any(np.isposinf(proposal_target)):
        raise MethodFailure("an SMC proposal target is invalid")
    log_uniform = np.log(acceptance_rng.random(values.shape[0]))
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
        or policy["required_numpy_version"] != "2.4.4"
        or policy["required_scipy_version"] != "1.17.1"
        or policy["required_server_acknowledgement"] != SERVER_EXECUTION_ACK
        or policy["all_references_and_methods_share_one_host_and_environment"] is not True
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
        or int(physics["duration_seconds"]) != 3600
        or int(physics["link_count"])
        != int(parent_config["reference_generator"]["link_count"])
        or physics["normalized_parameter_bounds"]
        != parent_config["search_contract"]["normalized_parameter_bounds"]
        or float(physics["duration_seconds"]) / float(physics["time_step_seconds"])
        != int(physics["ctm_solver_steps_per_reference"])
        or int(physics["ltm_solver_steps_per_forward_call"])
        != int(physics["duration_seconds"])
        or int(physics["ltm_link_steps_per_forward_call"])
        != int(physics["ltm_solver_steps_per_forward_call"])
        * int(physics["link_count"])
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
    observation_seed = observation["seed_sequence_contract"]
    reference_ordinals: dict[str, list[int]] = {}
    for cohort, rows in (
        ("DEVELOPMENT", config["development_profiles"]),
        ("VALIDATION", config["validation_profiles"]),
    ):
        reference_ordinals[cohort] = [
            canonical_reference_ordinal(
                config,
                cohort=cohort,
                profile_id=str(row["profile_id"]),
                mechanism=mechanism,
            )
            for row in rows
            for mechanism in MECHANISMS
        ]
    observation_keys = [
        observation_seed_components(
            config,
            cohort=cohort,
            reference_ordinal=ordinal,
            process=process,
        )
        for cohort, count in (
            ("DEVELOPMENT", int(config["cohort_contract"]["development_reference_count"])),
            ("VALIDATION", int(config["cohort_contract"]["validation_reference_count"])),
        )
        for ordinal in range(count)
        for process in ("MISSINGNESS", "POISSON_COUNTS")
    ]
    if (
        observation_seed["derivation"]
        != "numpy.random.SeedSequence([master_seed, cohort_code, reference_ordinal, process_code])"
        or int(observation_seed["master_seed"]) != 2026092201
        or observation_seed["cohort_codes"] != {"DEVELOPMENT": 1, "VALIDATION": 2}
        or observation_seed["process_codes"] != {"MISSINGNESS": 1, "POISSON_COUNTS": 2}
        or observation_seed["reference_ordinal_is_zero_based_within_cohort"] is not True
        or observation_seed["reference_ordinal_mapping"]
        != "2 * zero_based_profile_index + fixed_mechanism_index"
        or observation_seed["fixed_mechanism_order"] != list(MECHANISMS)
        or any(
            ordinals != list(range(len(ordinals)))
            for ordinals in reference_ordinals.values()
        )
        or len(observation_keys)
        != int(observation_seed["expected_unique_component_key_count"])
        or len(set(observation_keys)) != len(observation_keys)
    ):
        raise ValueError("the observation SeedSequence contract differs or collides")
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
    es_mda_per_reference = 2 * (
        int(es_mda["ensemble_size"])
        * int(es_mda["issue_2100_assimilations"])
        + int(es_mda["posterior_draw_count"])
    )
    if (
        int(es_mda["ensemble_size"]) != 512
        or int(es_mda["issue_2100_assimilations"]) != 3
        or int(es_mda["issue_2700_incremental_assimilations"]) != 3
        or int(es_mda["posterior_draw_count"]) != 512
        or es_mda["only_newly_available_observations_are_used_at_2700"] is not True
        or not np.isclose(
            sum(1.0 / float(value) for value in es_mda["issue_2100_inflation_factors"]),
            1.0,
        )
        or not np.isclose(
            sum(1.0 / float(value) for value in es_mda["issue_2700_inflation_factors"]),
            1.0,
        )
    ):
        raise ValueError("the ES-MDA inflation schedule differs")
    four_dvar = methods["SC_4DVAR_LAPLACE"]
    smc = methods["RESAMPLE_MOVE_SMC"]
    total_cap = int(config["resource_contract"]["full_horizon_ltm_forward_call_cap_per_method_reference"])
    expected_starts = list(range(0, 512, 8))
    four_dvar_per_issue = int(four_dvar["optimization_and_hessian_call_cap_per_issue_time"]) + int(
        four_dvar["posterior_predictive_call_count_per_issue_time"]
    )
    if (
        four_dvar["prior_start_indices"] != expected_starts
        or int(four_dvar["multi_start_count"]) != len(expected_starts) != 0
        or four_dvar["starts_are_fixed_subset_of_common_prior"] is not True
        or four_dvar["parameter_bounds"] != "NORMALIZED_UNIT_CUBE"
        or four_dvar["optimizer"] != "SCIPY_1.17.1_L_BFGS_B"
        or four_dvar["jacobian"] != "2-point"
        or float(four_dvar["finite_difference_relative_step"]) != 1e-4
        or four_dvar["optimizer_options"]
        != {"ftol": 1e-9, "gtol": 1e-5, "maxls": 5, "maxcor": 10}
        or int(four_dvar["hard_objective_call_cap_per_start"]) != 23
        or four_dvar["hard_cap_is_enforced_by_the_objective_wrapper"] is not True
        or four_dvar["hard_cap_termination"]
        != "NORMAL_PER_PATH_STOP_USE_DETERMINISTIC_BEST_EVALUATED_POINT"
        or four_dvar["issue_2100_objective"]
        != "COMMON_PRIOR_PLUS_ALL_AVAILABLE_OBSERVATION_LIKELIHOOD_THROUGH_2100"
        or four_dvar["issue_2700_objective"]
        != "COMMON_PRIOR_PLUS_ALL_AVAILABLE_OBSERVATION_LIKELIHOOD_THROUGH_2700_WITHOUT_DUPLICATING_ANY_RECORD"
        or int(four_dvar["optimizer_objective_call_cap_per_issue_time"])
        != 64 * 23
        or float(four_dvar["hessian_step_normalized"]) != 0.01
        or four_dvar["hessian_stencil"]
        != "FIXED_CENTRAL_19_POINT_THREE_DIMENSIONAL"
        or four_dvar["hessian_mode_required_in_closed_box"] != [0.01, 0.99]
        or int(four_dvar["hessian_objective_call_count_per_issue_time"]) != 19
        or int(four_dvar["optimization_and_hessian_call_cap_per_issue_time"])
        != 64 * 23 + 19
        or int(four_dvar["posterior_predictive_call_count_per_issue_time"]) != 512
        or int(four_dvar["posterior_draw_count"]) != 512
        or four_dvar_per_issue != 2003
        or 2 * four_dvar_per_issue != 4006
        or 2 * four_dvar_per_issue > total_cap
        or four_dvar["mode_tie_break"]
        != "LOWER_OBJECTIVE_THEN_NORMALIZED_LEXICOGRAPHIC_POINT_THEN_LOWER_START_INDEX"
        or four_dvar["laplace_covariance"]
        != "STRICT_INVERSE_OF_THE_ISSUE_SPECIFIC_CENTRAL_FINITE_DIFFERENCE_HESSIAN"
        or four_dvar["hessian_must_be_finite_symmetric_and_strictly_positive_definite"] is not True
        or four_dvar["hessian_regularization_allowed"] is not False
        or four_dvar["posterior_draw_boundary_handling"]
        != "REJECTION_TRUNCATED_GAUSSIAN_FIRST_512_ACCEPTED_IN_PROPOSAL_ORDER"
        or int(four_dvar["posterior_draw_proposal_cap_per_issue_time"]) != 1_000_000
        or four_dvar["issue_2700_starts"]
        != "THE_64_ISSUE_2100_PER_PATH_BEST_POINTS_IN_START_INDEX_ORDER"
    ):
        raise ValueError("the 4D-Var call schedule does not close")
    if (
        smc["tempering_bridge_target"] != "CONDITIONAL_ESS"
        or smc["first_two_bridges"]
        != "LARGEST_BETA_INCREMENT_WITH_CONDITIONAL_ESS_AT_LEAST_0P80N"
        or int(smc["tempering_move_stages_per_issue_time"])
        * int(smc["proposal_forward_calls_per_sweep"])
        * int(smc["move_sweeps_per_tempering_bridge"])
        != int(smc["move_forward_call_cap_per_issue_time"])
        or 2 * (
            int(smc["move_forward_call_cap_per_issue_time"])
            + int(smc["posterior_predictive_call_count_per_issue_time"])
        )
        != total_cap
        or smc["proposal_covariance"]
        != "DIAGONAL_OF_WEIGHTED_COORDINATE_VARIANCES_TIMES_2.38_SQUARED_OVER_3"
        or smc["proposal_diagonal_must_be_finite_and_strictly_positive"] is not True
        or smc["proposal_boundary_handling"]
        != "COORDINATEWISE_TRIANGULAR_REFLECTION"
        or smc["issue_2700_bridge_weight_increment"]
        != "ONLY_THE_NEW_2100_TO_2700_OBSERVATION_LOG_LIKELIHOOD"
        or smc["issue_2700_move_log_target"]
        != "LOG_PRIOR_PLUS_ISSUE_2100_LOG_LIKELIHOOD_PLUS_BETA_TIMES_THE_INCREMENTAL_2700_LOG_LIKELIHOOD"
        or smc["reporting_draw_construction"]
        != "FINAL_PER_ISSUE_SYSTEMATIC_RESAMPLE_TO_512_EQUAL_WEIGHT_DRAWS"
        or smc["reporting_resample_changes_sequential_state"] is not False
    ):
        raise ValueError("the SMC call schedule does not close")
    resources = config["resource_contract"]
    reference_count = int(config["cohort_contract"]["development_reference_count"]) + int(
        config["cohort_contract"]["validation_reference_count"]
    )
    method_reference_count = reference_count * len(methods)
    four_dvar_per_reference = 2 * four_dvar_per_issue
    smc_per_reference = 2 * (
        int(smc["move_forward_call_cap_per_issue_time"])
        + int(smc["posterior_predictive_call_count_per_issue_time"])
    )
    method_requests = reference_count * (
        es_mda_per_reference + four_dvar_per_reference + smc_per_reference
    )
    shared_prior_runs = len(MECHANISMS) * int(prior["ensemble_size_per_mechanism"])
    truth_runs = reference_count
    ltm_runs = method_requests + shared_prior_runs + truth_runs
    ltm_steps = ltm_runs * int(physics["ltm_solver_steps_per_forward_call"])
    ctm_steps = reference_count * int(physics["ctm_solver_steps_per_reference"])
    expected_resources = {
        "full_horizon_ltm_forward_call_cap_per_method_reference": 4096,
        "posterior_predictive_calls_are_inside_cap": True,
        "all_512_reported_posterior_draws_require_available_full_horizon_predictions": True,
        "cache_hits_reduce_actual_solver_runs_but_not_method_requests": True,
        "shared_prior_bank_ltm_call_cap": shared_prior_runs,
        "post_reference_truth_ltm_call_count": truth_runs,
        "complete_method_reference_count": method_reference_count,
        "complete_method_ltm_request_cap": method_requests,
        "complete_ltm_run_cap_without_cache_hits": ltm_runs,
        "complete_ltm_solver_step_cap": ltm_steps,
        "complete_ltm_link_step_cap": ltm_runs
        * int(physics["ltm_link_steps_per_forward_call"]),
        "complete_ctm_reference_count": reference_count,
        "complete_ctm_solver_steps": ctm_steps,
        "complete_ctm_cell_updates": ctm_steps * int(physics["ctm_cell_count"]),
        "complete_total_run_cap": ltm_runs + reference_count,
        "complete_total_solver_step_cap": ltm_steps + ctm_steps,
    }
    if resources != expected_resources:
        raise ValueError("the complete R+ resource contract differs from its derivation")
    random_contract = config["method_random_stream_contract"]
    expected_stream_schedule = {
        "ES_MDA": {"ES_MDA_OBSERVATION_PERTURBATION": 3},
        "SC_4DVAR_LAPLACE": {"FOUR_DVAR_LAPLACE_PROPOSAL": 1},
        "RESAMPLE_MOVE_SMC": {
            "SMC_SYSTEMATIC_RESAMPLING": 3,
            "SMC_MOVE_PROPOSAL": 3,
            "SMC_MOVE_ACCEPTANCE": 3,
            "SMC_REPORTING_RESAMPLE": 1,
        },
    }
    method_stream_keys = [
        method_seed_components(
            config,
            method_id=method_id,
            cohort=cohort,
            reference_ordinal=ordinal,
            issue_time_seconds=issue_time,
            purpose=purpose,
            stage_index=stage,
        )
        for method_id, purpose_schedule in expected_stream_schedule.items()
        for cohort, ordinals in reference_ordinals.items()
        for ordinal in ordinals
        for issue_time in (2100, 2700)
        for purpose, stage_count in purpose_schedule.items()
        for stage in range(stage_count)
    ]
    if (
        random_contract["derivation"]
        != "numpy.random.SeedSequence([method_base_seed, cohort_code, reference_ordinal, issue_code, purpose_code, stage_index])"
        or random_contract["cohort_codes"] != {"DEVELOPMENT": 1, "VALIDATION": 2}
        or random_contract["issue_codes"] != {"2100": 2100, "2700": 2700}
        or random_contract["purpose_codes"]
        != {
            "ES_MDA_OBSERVATION_PERTURBATION": 11,
            "FOUR_DVAR_LAPLACE_PROPOSAL": 21,
            "SMC_SYSTEMATIC_RESAMPLING": 31,
            "SMC_MOVE_PROPOSAL": 32,
            "SMC_MOVE_ACCEPTANCE": 33,
            "SMC_REPORTING_RESAMPLE": 34,
            }
        or random_contract["purpose_stage_count_per_issue_by_method"]
        != expected_stream_schedule
        or random_contract["reference_ordinal_is_zero_based_within_cohort"] is not True
        or random_contract["reference_ordinal_mapping"]
        != "2 * zero_based_profile_index + fixed_mechanism_index"
        or random_contract["stage_index_is_zero_based_within_issue_and_purpose"] is not True
        or random_contract["random_streams_are_not_scientific_replicates"] is not True
        or len(method_stream_keys)
        != int(random_contract["expected_unique_component_key_count"])
        or len(set(method_stream_keys)) != len(method_stream_keys)
        or [int(row["random_seed_base"]) for row in config["methods"]]
        != [2026092211, 2026092212, 2026092213]
    ):
        raise ValueError("the method SeedSequence contract differs")
    scoring = config["estimands"]["scoring_contract"]
    if (
        scoring["future_state_interval_selection"]
        != "MEASUREMENT_END_STRICTLY_GREATER_THAN_ISSUE_TIME_AND_AT_MOST_3600_SECONDS"
        or scoring["future_state_normalization_vehicles_per_60_seconds_by_sensor"]
        != [28.84615384615385] * 3
        or scoring["skill_formula"] != "1 - method_score / common_prior_score"
        or scoring["quantile_method"] != "LINEAR"
        or float(scoring["comparison_absolute_tolerance"]) != 1e-12
        or scoring["development_selection_tie_break_method_order"]
        != ["ES_MDA", "SC_4DVAR_LAPLACE", "RESAMPLE_MOVE_SMC"]
        or scoring["latency_is_reported_but_never_used_for_selection"] is not True
        or config["development_rule"]["tie_break"]
        != "WITHIN_1E-12_USE_FIXED_METHOD_ORDER_ONLY"
    ):
        raise ValueError("the R+ scoring or selection contract differs")
    statuses = config["run_statuses"]
    if (
        statuses["development_pass_validation_authorized"]
        != config["development_rule"]["pass_status"]
        or statuses["development_negative_validation_not_run"]
        != config["development_rule"]["negative_status"]
        or statuses["one_shot_validation_pass"]
        != config["validation_rule"]["pass_status"]
        or statuses["one_shot_validation_negative"]
        != config["validation_rule"]["negative_status"]
        or statuses["technical_invalidity"] != "TECHNICAL_INVALIDITY"
        or statuses["physical_invalidity"] != "PHYSICAL_INVALIDITY"
    ):
        raise ValueError("the explicit R+ run statuses differ")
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
    base_context = parent_validated["base_context"]
    new_keys = {
        BASE._profile_cache_key(mechanism, row)
        for row in profiles
        for mechanism in MECHANISMS
    }
    if len(new_keys) != len(profiles) * len(MECHANISMS):
        raise ValueError("an RG/RW truth coordinate is duplicated")
    old_profiles: list[dict[str, Any]] = [
        *base_context["config"]["development_truth_profiles"],
        *base_context["holdout_profiles"],
        *base_context["public_config"]["development_profiles"],
        *base_context["public_config"]["validation_profiles"],
        *parent_config["development_profiles"],
        *parent_config["validation_profiles"],
    ]
    old_profiles.extend(row["profile"] for row in base_context["references"])
    old_keys = {
        BASE._profile_cache_key(mechanism, row)
        for row in old_profiles
        for mechanism in MECHANISMS
    }
    halton_keys = {
        BASE._profile_cache_key(mechanism, row["profile"])
        for row in base_context["global_profiles"]
        for mechanism in MECHANISMS
    }
    de_initial_keys = {
        BASE._profile_cache_key(
            mechanism,
            BASE._profile_from_normalized(
                base_context["config"], tuple(float(value) for value in normalized)
            ),
        )
        for normalized in PARENT._initial_population(parent_config["search_contract"])
        for mechanism in MECHANISMS
    }
    prior_keys = {
        BASE._profile_cache_key(
            mechanism,
            BASE._profile_from_normalized(
                base_context["config"], tuple(float(value) for value in normalized)
            ),
        )
        for normalized in prior_bank
        for mechanism in MECHANISMS
    }
    if new_keys & (old_keys | halton_keys | de_initial_keys | prior_keys):
        raise ValueError("an RG/RW truth overlaps an earlier truth or candidate coordinate")
    development_references = BASE._reference_definitions(
        config["development_profiles"], "PROBABILISTIC_RPLUS_DEVELOPMENT"
    )
    validation_references = BASE._reference_definitions(
        config["validation_profiles"], "PROBABILISTIC_RPLUS_VALIDATION"
    )
    for cohort, references in (
        ("DEVELOPMENT", development_references),
        ("VALIDATION", validation_references),
    ):
        for reference in references:
            reference["reference_ordinal"] = canonical_reference_ordinal(
                config,
                cohort=cohort,
                profile_id=str(reference["profile"]["profile_id"]),
                mechanism=str(reference["truth_mechanism"]),
            )
        if [int(row["reference_ordinal"]) for row in references] != list(
            range(len(references))
        ):
            raise ValueError("the reference-definition order differs from the frozen ordinal mapping")
    return {
        "parent_config": parent_config,
        "parent_validated": parent_validated,
        "prior_bank": prior_bank,
        "interval_ends_seconds": ends,
        "development_references": development_references,
        "validation_references": validation_references,
    }


def _require_server_execution(config: dict[str, Any], acknowledgement: str) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution requires the declared server OS")
    if not ((3, 11) <= tuple(sys.version_info[:2]) < (3, 14)):
        raise RuntimeError("traffic evolution requires project-supported Python >=3.11,<3.14")
    if np.__version__ != policy["required_numpy_version"]:
        raise RuntimeError("traffic evolution requires the frozen NumPy version")
    try:
        scipy_version = package_version("scipy")
    except PackageNotFoundError as exc:
        raise RuntimeError("traffic evolution requires the frozen SciPy version") from exc
    if scipy_version != policy["required_scipy_version"]:
        raise RuntimeError("traffic evolution requires the frozen SciPy version")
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
