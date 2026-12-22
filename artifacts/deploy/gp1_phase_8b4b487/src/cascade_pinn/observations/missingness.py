"""Deterministic development generators for sparse asynchronous observations.

These generators stress-test software paths.  They do not identify a real
missing-data mechanism and their outputs are explicitly not GP3 evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Iterable, Sequence

import numpy as np

from .model import DEVELOPMENT_EVIDENCE_STATUS


class MissingnessMechanism(str, Enum):
    MCAR = "mcar"
    COVERAGE_RELATED = "coverage_related"
    MNAR_SENSITIVITY = "mnar_sensitivity"


@dataclass(frozen=True, slots=True)
class SparseAsyncDesign:
    """Frozen design for a reproducible development-only mask."""

    mechanism: MissingnessMechanism
    observed_fraction: float
    seed: int
    delay_steps: tuple[int, ...] = (0,)
    sensitivity_only: bool = False
    evidence_status: str = DEVELOPMENT_EVIDENCE_STATUS

    def __post_init__(self) -> None:
        if not isinstance(self.mechanism, MissingnessMechanism):
            raise TypeError("mechanism must be a MissingnessMechanism")
        fraction = float(self.observed_fraction)
        if not isfinite(fraction) or not 0.0 <= fraction <= 1.0:
            raise ValueError("observed_fraction must be finite and in [0, 1]")
        if isinstance(self.seed, bool) or not isinstance(self.seed, (int, np.integer)):
            raise TypeError("seed must be an integer")
        seed = int(self.seed)
        if seed < 0 or seed > 2**64 - 1:
            raise ValueError("seed must be in [0, 2**64 - 1]")
        if not isinstance(self.delay_steps, tuple) or not self.delay_steps:
            raise ValueError("delay_steps must be a non-empty tuple")
        delays: list[int] = []
        for delay in self.delay_steps:
            if isinstance(delay, bool) or not isinstance(delay, (int, np.integer)):
                raise TypeError("delay_steps entries must be integers")
            if int(delay) < 0:
                raise ValueError("delay_steps entries must be non-negative")
            delays.append(int(delay))
        if self.mechanism is MissingnessMechanism.MNAR_SENSITIVITY and not self.sensitivity_only:
            raise ValueError("MNAR generation requires sensitivity_only=True")
        if self.mechanism is not MissingnessMechanism.MNAR_SENSITIVITY and self.sensitivity_only:
            raise ValueError("sensitivity_only=True is reserved for MNAR sensitivity scenarios")
        if self.evidence_status != DEVELOPMENT_EVIDENCE_STATUS:
            raise ValueError("generated masks cannot be labelled as GP3 scientific evidence")
        object.__setattr__(self, "observed_fraction", fraction)
        object.__setattr__(self, "seed", seed)
        object.__setattr__(self, "delay_steps", tuple(delays))


@dataclass(frozen=True, slots=True)
class SparseAsyncMask:
    """Immutable boolean mask and per-cell availability delay in grid steps."""

    observed: tuple[tuple[bool, ...], ...]
    availability_delay_steps: tuple[tuple[int | None, ...], ...]
    mechanism: MissingnessMechanism
    seed: int
    requested_observed_fraction: float
    realised_observed_fraction: float
    identification_status: str
    evidence_status: str = DEVELOPMENT_EVIDENCE_STATUS

    def __post_init__(self) -> None:
        if not isinstance(self.mechanism, MissingnessMechanism):
            raise TypeError("mechanism must be a MissingnessMechanism")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise TypeError("seed must be an integer")
        if self.seed < 0 or self.seed > 2**64 - 1:
            raise ValueError("seed must be in [0, 2**64 - 1]")
        if not isinstance(self.observed, tuple) or not self.observed:
            raise ValueError("observed must be a non-empty tuple of non-empty rows")
        if not isinstance(self.availability_delay_steps, tuple):
            raise TypeError("availability_delay_steps must be a tuple")
        width = len(self.observed[0])
        if width == 0 or len(self.availability_delay_steps) != len(self.observed):
            raise ValueError("mask and delay grids must be non-empty and have the same shape")
        observed_count = 0
        for observed_row, delay_row in zip(self.observed, self.availability_delay_steps):
            if not isinstance(observed_row, tuple) or not isinstance(delay_row, tuple):
                raise TypeError("mask and delay rows must be tuples")
            if len(observed_row) != width or len(delay_row) != width:
                raise ValueError("mask and delay grids must be rectangular and have the same shape")
            for observed, delay in zip(observed_row, delay_row):
                if not isinstance(observed, bool):
                    raise TypeError("observed entries must be bool")
                if delay is not None and (
                    isinstance(delay, bool) or not isinstance(delay, int) or delay < 0
                ):
                    raise ValueError("delay entries must be non-negative integers or None")
                if observed != (delay is not None):
                    raise ValueError(
                        "an observed cell must have a delay and a missing cell must not"
                    )
                observed_count += int(observed)
        requested = float(self.requested_observed_fraction)
        realised = float(self.realised_observed_fraction)
        if not isfinite(requested) or not 0.0 <= requested <= 1.0:
            raise ValueError("requested_observed_fraction must be finite and in [0, 1]")
        expected_realised = observed_count / (len(self.observed) * width)
        if not isfinite(realised) or abs(realised - expected_realised) > 1e-15:
            raise ValueError("realised_observed_fraction must match the immutable mask")
        expected_status = {
            MissingnessMechanism.MCAR: "SIMULATED_MCAR_NOT_EMPIRICALLY_IDENTIFIED",
            MissingnessMechanism.COVERAGE_RELATED: (
                "SIMULATED_COVERAGE_RELATED_NOT_EMPIRICALLY_IDENTIFIED"
            ),
            MissingnessMechanism.MNAR_SENSITIVITY: "SENSITIVITY_ONLY_MNAR_NOT_IDENTIFIED",
        }[self.mechanism]
        if self.identification_status != expected_status:
            raise ValueError(
                "identification_status must preserve the non-identification disclaimer"
            )
        if self.evidence_status != DEVELOPMENT_EVIDENCE_STATUS:
            raise ValueError("generated masks cannot be labelled as GP3 scientific evidence")
        object.__setattr__(self, "requested_observed_fraction", requested)
        object.__setattr__(self, "realised_observed_fraction", realised)

    @property
    def shape(self) -> tuple[int, int]:
        return (len(self.observed), len(self.observed[0]) if self.observed else 0)

    def observed_array(self) -> np.ndarray:
        """Return a defensive NumPy copy of the immutable mask."""

        return np.asarray(self.observed, dtype=bool).copy()

    def delay_array(self, *, missing_value: int = -1) -> np.ndarray:
        """Return delays, replacing structurally missing entries with a sentinel."""

        return np.asarray(
            [
                [missing_value if value is None else value for value in row]
                for row in self.availability_delay_steps
            ],
            dtype=np.int64,
        )

    def available_by(self, issue_step: int) -> np.ndarray:
        """Return cells both observed and available by an integer issue step.

        Row index is the measurement step.  A cell in row ``t`` becomes usable
        at ``t + availability_delay_steps[t, s]``.
        """

        if isinstance(issue_step, bool) or not isinstance(issue_step, (int, np.integer)):
            raise TypeError("issue_step must be an integer")
        issue_step = int(issue_step)
        result = np.zeros(self.shape, dtype=bool)
        for time_index, row in enumerate(self.availability_delay_steps):
            for sensor_index, delay in enumerate(row):
                if delay is not None and time_index + delay <= issue_step:
                    result[time_index, sensor_index] = True
        return result


def _shape(value: tuple[int, int]) -> tuple[int, int]:
    if not isinstance(value, tuple) or len(value) != 2:
        raise TypeError("shape must be a (time_steps, sensors) tuple")
    normalized: list[int] = []
    for dimension in value:
        if isinstance(dimension, bool) or not isinstance(dimension, (int, np.integer)):
            raise TypeError("shape dimensions must be integers")
        if int(dimension) <= 0:
            raise ValueError("shape dimensions must be positive")
        normalized.append(int(dimension))
    return normalized[0], normalized[1]


def _finite_vector(
    values: Sequence[float] | np.ndarray | None,
    *,
    expected: int,
    name: str,
    strictly_positive: bool,
) -> np.ndarray | None:
    if values is None:
        return None
    array = np.asarray(values, dtype=float)
    if array.shape != (expected,):
        raise ValueError(f"{name} must have shape ({expected},)")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must contain only finite values")
    if strictly_positive and np.any(array <= 0.0):
        raise ValueError(f"{name} must be strictly positive")
    return array


def _top_k_by_weight(rng: np.random.Generator, weights: np.ndarray, count: int) -> np.ndarray:
    if count == 0:
        return np.empty(0, dtype=np.int64)
    # Exponential-race sampling gives deterministic weighted sampling without
    # replacement for a fixed NumPy/PCG64 version and seed.
    keys = -np.log(np.maximum(rng.random(weights.size), np.finfo(float).tiny)) / weights
    order = np.lexsort((np.arange(weights.size), keys))
    return order[:count]


def generate_sparse_async_mask(
    shape: tuple[int, int],
    design: SparseAsyncDesign,
    *,
    coverage_scores: Sequence[float] | np.ndarray | None = None,
    outcome_proxy: Sequence[float] | np.ndarray | None = None,
) -> SparseAsyncMask:
    """Generate an exact-cardinality sparse mask plus asynchronous delays.

    ``coverage_scores`` are frozen sensor-level observation propensities and
    are required only for the coverage-related scenario.  ``outcome_proxy``
    is required only for an explicitly labelled MNAR sensitivity scenario;
    using it never establishes that the empirical process is MNAR.
    """

    if not isinstance(design, SparseAsyncDesign):
        raise TypeError("design must be a SparseAsyncDesign")
    n_times, n_sensors = _shape(shape)
    coverage = _finite_vector(
        coverage_scores,
        expected=n_sensors,
        name="coverage_scores",
        strictly_positive=True,
    )
    proxy = _finite_vector(
        outcome_proxy,
        expected=n_times * n_sensors,
        name="outcome_proxy",
        strictly_positive=False,
    )
    if design.mechanism is MissingnessMechanism.MCAR:
        if coverage is not None or proxy is not None:
            raise ValueError("MCAR accepts neither coverage_scores nor outcome_proxy")
        weights = np.ones(n_times * n_sensors, dtype=float)
        identification_status = "SIMULATED_MCAR_NOT_EMPIRICALLY_IDENTIFIED"
    elif design.mechanism is MissingnessMechanism.COVERAGE_RELATED:
        if coverage is None:
            raise ValueError("coverage_related requires coverage_scores")
        if proxy is not None:
            raise ValueError("coverage_related does not accept outcome_proxy")
        weights = np.tile(coverage, n_times)
        identification_status = "SIMULATED_COVERAGE_RELATED_NOT_EMPIRICALLY_IDENTIFIED"
    else:
        if proxy is None:
            raise ValueError("mnar_sensitivity requires an explicit outcome_proxy")
        if coverage is not None:
            raise ValueError("mnar_sensitivity does not accept coverage_scores")
        centered = proxy - np.median(proxy)
        scale = np.median(np.abs(centered))
        if scale <= np.finfo(float).eps:
            scale = 1.0
        # Higher proxy values are preferentially retained.  This is a stress
        # parameterisation, never an assertion about the true observation law.
        weights = np.exp(np.clip(centered / scale, -20.0, 20.0))
        identification_status = "SENSITIVITY_ONLY_MNAR_NOT_IDENTIFIED"

    total = n_times * n_sensors
    count = int(np.floor(design.observed_fraction * total + 0.5))
    count = min(max(count, 0), total)
    rng = np.random.Generator(np.random.PCG64(design.seed))
    chosen = _top_k_by_weight(rng, weights, count)
    observed_flat = np.zeros(total, dtype=bool)
    observed_flat[chosen] = True
    delays_flat = np.full(total, -1, dtype=np.int64)
    if count:
        delays_flat[chosen] = rng.choice(np.asarray(design.delay_steps), size=count, replace=True)

    observed = observed_flat.reshape(n_times, n_sensors)
    delays = delays_flat.reshape(n_times, n_sensors)
    observed_tuple = tuple(tuple(bool(value) for value in row) for row in observed)
    delay_tuple = tuple(
        tuple(None if value < 0 else int(value) for value in row) for row in delays
    )
    return SparseAsyncMask(
        observed=observed_tuple,
        availability_delay_steps=delay_tuple,
        mechanism=design.mechanism,
        seed=design.seed,
        requested_observed_fraction=design.observed_fraction,
        realised_observed_fraction=count / total,
        identification_status=identification_status,
    )
