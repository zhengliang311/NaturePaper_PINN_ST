"""Explicit external-source queues and an independent augmented mass account.

This module is intentionally independent of the road-network CTM solver and
its principal mass ledger.  It operates only on retained binary64 histories.
Array axes are documented explicitly and are never broadcast implicitly.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import ArrayLike, NDArray


class _Digest(Protocol):
    def update(self, payload: bytes) -> None: ...


def _ordered_identifiers(values: object, *, name: str) -> tuple[str, ...]:
    if type(values) is not tuple:
        raise TypeError(f"{name} must be an exact tuple of identifiers")
    identifiers = values
    if not identifiers:
        raise ValueError(f"{name} must not be empty")
    for index, identifier in enumerate(identifiers):
        if type(identifier) is not str:
            raise TypeError(f"{name}[{index}] must be a string")
        if not identifier or identifier != identifier.strip():
            raise ValueError(f"{name}[{index}] must be non-empty and whitespace-trimmed")
    if len(set(identifiers)) != len(identifiers):
        raise ValueError(f"{name} must contain unique identifiers")
    return identifiers


def _binding_token(digest: _Digest, payload: bytes) -> None:
    digest.update(len(payload).to_bytes(8, byteorder="big", signed=False))
    digest.update(payload)


def _ordered_axis_binding_sha256(
    *,
    namespace: str,
    identifier_axes: tuple[tuple[str, tuple[str, ...]], ...],
    text_fields: tuple[tuple[str, str], ...],
    scalar_fields: tuple[tuple[str, float], ...],
    array_fields: tuple[tuple[str, NDArray[np.float64]], ...],
) -> str:
    digest = hashlib.sha256()
    _binding_token(digest, namespace.encode("ascii", errors="strict"))
    for axis_name, identifiers in identifier_axes:
        _binding_token(digest, axis_name.encode("ascii", errors="strict"))
        _binding_token(digest, str(len(identifiers)).encode("ascii"))
        for identifier in identifiers:
            _binding_token(digest, identifier.encode("utf-8", errors="strict"))
    for field_name, value in text_fields:
        _binding_token(digest, field_name.encode("ascii", errors="strict"))
        _binding_token(digest, value.encode("ascii", errors="strict"))
    for field_name, value in scalar_fields:
        _binding_token(digest, field_name.encode("ascii", errors="strict"))
        _binding_token(digest, float(value).hex().encode("ascii"))
    for field_name, values in array_fields:
        _binding_token(digest, field_name.encode("ascii", errors="strict"))
        _binding_token(digest, repr(values.shape).encode("ascii"))
        _binding_token(digest, values.tobytes(order="C"))
    return digest.hexdigest()


def _validated_sha256(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be a lowercase SHA-256 string")
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{name} must be a lowercase SHA-256 string")
    return value


def _contains_boolean(values: object) -> bool:
    try:
        objects = np.asarray(values, dtype=object)
    except (TypeError, ValueError):
        return isinstance(values, (bool, np.bool_))
    return any(isinstance(value, (bool, np.bool_)) for value in objects.flat)


def _strict_float64_array(
    values: ArrayLike,
    *,
    name: str,
    ndim: int,
    nonnegative: bool,
) -> NDArray[np.float64]:
    if _contains_boolean(values):
        raise TypeError(f"{name} must not contain boolean values")
    try:
        raw = np.asarray(values)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a rectangular binary64 array") from exc
    if raw.dtype != np.dtype(np.float64):
        raise TypeError(f"{name} must have float64 dtype")
    if raw.ndim != ndim:
        raise ValueError(f"{name} must be {ndim}-dimensional")
    if any(size == 0 for size in raw.shape):
        raise ValueError(f"{name} axes must all be non-empty")

    result = np.array(raw, dtype=np.float64, order="C", copy=True)
    if not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must contain only finite values")
    if nonnegative and np.any(result < 0.0):
        raise ValueError(f"{name} must contain only non-negative values")
    payload = result.tobytes(order="C")
    return np.frombuffer(payload, dtype=np.float64).reshape(result.shape)


def _positive_float64_scalar(value: object, *, name: str) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be a binary64 scalar, not boolean")
    if type(value) not in (float, np.float64):
        raise TypeError(f"{name} must be a binary64 scalar")
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and strictly positive")
    return result


def _finite_sum(values: tuple[float, ...], *, name: str) -> float:
    try:
        result = math.fsum(values)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{name} must remain finite") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must remain finite")
    return result


def _finite_product(left: float, right: float, *, name: str) -> float:
    result = left * right
    if not math.isfinite(result):
        raise ValueError(f"{name} must remain finite")
    return result


def _readonly_derived(values: NDArray[np.float64], *, name: str) -> NDArray[np.float64]:
    result = np.ascontiguousarray(values, dtype=np.float64)
    if not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must remain finite")
    payload = result.tobytes(order="C")
    return np.frombuffer(payload, dtype=np.float64).reshape(result.shape)


def _derive_queue_histories(
    *,
    initial_queues: NDArray[np.float64],
    arrival_rates: NDArray[np.float64],
    admitted_rates: NDArray[np.float64],
    dt: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    steps, source_count, class_count = arrival_rates.shape
    queues = np.empty((steps + 1, source_count, class_count), dtype=np.float64)
    available = np.empty_like(arrival_rates)
    recurrence_roundoff = np.empty_like(arrival_rates)
    queues[0] = initial_queues

    for step in range(steps):
        with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
            available[step] = queues[step] / dt + arrival_rates[step]
        if not np.all(np.isfinite(available[step])):
            raise ValueError("step-start available rates must remain finite")
        if np.any(admitted_rates[step] > available[step]):
            raise ValueError("admitted_rates must not exceed step-start available rates")
        with np.errstate(over="ignore", invalid="ignore"):
            queues[step + 1] = dt * (available[step] - admitted_rates[step])
            direct_recurrence = queues[step] + dt * (arrival_rates[step] - admitted_rates[step])
            recurrence_roundoff[step] = queues[step + 1] - direct_recurrence
            magnitude = np.maximum.reduce(
                (
                    np.abs(queues[step]),
                    np.abs(dt * arrival_rates[step]),
                    np.abs(dt * admitted_rates[step]),
                    np.abs(queues[step + 1]),
                    np.abs(direct_recurrence),
                )
            )
            ulp = magnitude - np.nextafter(magnitude, 0.0)
            ulp = np.where(
                magnitude == 0.0,
                float(np.nextafter(0.0, np.inf)),
                ulp,
            )
            roundoff_tolerance = 32.0 * np.maximum(
                ulp,
                np.finfo(np.float64).eps * magnitude,
            )
        if not np.all(np.isfinite(queues[step + 1])) or not np.all(np.isfinite(direct_recurrence)):
            raise ValueError("external queue recurrence must remain finite")
        if not np.all(np.isfinite(roundoff_tolerance)):
            raise ValueError("external queue roundoff envelope must remain finite")
        if np.any(np.abs(recurrence_roundoff[step]) > roundoff_tolerance):
            raise ValueError(
                "external queue canonical update exceeds the recurrence roundoff envelope"
            )

    return (
        _readonly_derived(available, name="step-start available rates"),
        _readonly_derived(queues, name="external queue history"),
        _readonly_derived(recurrence_roundoff, name="queue recurrence roundoff"),
    )


@dataclass(frozen=True, slots=True)
class ExternalQueueTrajectory:
    """Class-resolved external-source queue history.

    Rate histories have axes ``(step, source, conserved_class)`` and queue
    states have axes ``(boundary, source, conserved_class)``.  The binding
    digest detects uncorrelated identity/data corruption; it is not an
    authenticity credential.
    """

    source_ids: tuple[str, ...]
    class_ids: tuple[str, ...]
    ordered_axis_binding_sha256: str
    dt: float
    arrival_rates: NDArray[np.float64]
    step_start_available_rates: NDArray[np.float64]
    admitted_rates: NDArray[np.float64]
    queues: NDArray[np.float64]
    queue_recurrence_roundoff: NDArray[np.float64]

    def __post_init__(self) -> None:
        source_ids = _ordered_identifiers(self.source_ids, name="source_ids")
        class_ids = _ordered_identifiers(self.class_ids, name="class_ids")
        binding = _validated_sha256(
            self.ordered_axis_binding_sha256,
            name="ordered_axis_binding_sha256",
        )
        dt = _positive_float64_scalar(self.dt, name="dt")
        arrivals = _strict_float64_array(
            self.arrival_rates,
            name="arrival_rates",
            ndim=3,
            nonnegative=True,
        )
        admitted = _strict_float64_array(
            self.admitted_rates,
            name="admitted_rates",
            ndim=3,
            nonnegative=True,
        )
        available = _strict_float64_array(
            self.step_start_available_rates,
            name="step_start_available_rates",
            ndim=3,
            nonnegative=True,
        )
        queues = _strict_float64_array(
            self.queues,
            name="queues",
            ndim=3,
            nonnegative=True,
        )
        recurrence_roundoff = _strict_float64_array(
            self.queue_recurrence_roundoff,
            name="queue_recurrence_roundoff",
            ndim=3,
            nonnegative=False,
        )
        if admitted.shape != arrivals.shape or available.shape != arrivals.shape:
            raise ValueError("arrival, available and admitted histories must have identical shapes")
        if len(source_ids) != arrivals.shape[1]:
            raise ValueError("source_ids length must equal the source axis")
        if len(class_ids) != arrivals.shape[2]:
            raise ValueError("class_ids length must equal the conserved-class axis")
        expected_queue_shape = (
            arrivals.shape[0] + 1,
            arrivals.shape[1],
            arrivals.shape[2],
        )
        if queues.shape != expected_queue_shape:
            raise ValueError("queues must have shape (steps + 1, sources, conserved classes)")
        if recurrence_roundoff.shape != arrivals.shape:
            raise ValueError("queue_recurrence_roundoff must have exactly the rate-history shape")

        expected_available, expected_queues, expected_roundoff = _derive_queue_histories(
            initial_queues=queues[0],
            arrival_rates=arrivals,
            admitted_rates=admitted,
            dt=dt,
        )
        if not np.array_equal(available, expected_available):
            raise ValueError("step_start_available_rates disagree with Q/dt + arrival_rate")
        if not np.array_equal(queues, expected_queues):
            raise ValueError("queues disagree with Q_next = Q + dt*(arrival_rate-admitted_rate)")
        if not np.array_equal(recurrence_roundoff, expected_roundoff):
            raise ValueError(
                "queue_recurrence_roundoff disagrees with the binary64 recurrence audit"
            )
        expected_binding = _ordered_axis_binding_sha256(
            namespace="MCORE02_EXTERNAL_QUEUE_TRAJECTORY_V01",
            identifier_axes=(
                ("source_ids", source_ids),
                ("class_ids", class_ids),
            ),
            text_fields=(),
            scalar_fields=(("dt", dt),),
            array_fields=(
                ("arrival_rates", arrivals),
                ("step_start_available_rates", available),
                ("admitted_rates", admitted),
                ("queues", queues),
                ("queue_recurrence_roundoff", recurrence_roundoff),
            ),
        )
        if binding != expected_binding:
            raise ValueError(
                "ordered_axis_binding_sha256 disagrees with ordered identities and histories"
            )

        object.__setattr__(self, "source_ids", source_ids)
        object.__setattr__(self, "class_ids", class_ids)
        object.__setattr__(self, "ordered_axis_binding_sha256", binding)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "arrival_rates", arrivals)
        object.__setattr__(self, "step_start_available_rates", available)
        object.__setattr__(self, "admitted_rates", admitted)
        object.__setattr__(self, "queues", queues)
        object.__setattr__(self, "queue_recurrence_roundoff", recurrence_roundoff)

    @property
    def step_count(self) -> int:
        return int(self.arrival_rates.shape[0])

    @property
    def source_count(self) -> int:
        return int(self.arrival_rates.shape[1])

    @property
    def class_count(self) -> int:
        return int(self.arrival_rates.shape[2])

    @property
    def terminal_queues(self) -> NDArray[np.float64]:
        return _readonly_derived(self.queues[-1], name="terminal queues")

    @property
    def cumulative_admitted_mass(self) -> float:
        return _finite_product(
            self.dt,
            _finite_sum(
                tuple(float(value) for value in self.admitted_rates.flat),
                name="cumulative admitted rate sum",
            ),
            name="cumulative admitted mass",
        )

    @property
    def trapezoidal_queue_area(self) -> float:
        interval_sums = tuple(
            _finite_product(
                0.5 * self.dt,
                _finite_sum(
                    tuple(float(value) for value in self.queues[step].flat)
                    + tuple(float(value) for value in self.queues[step + 1].flat),
                    name=f"queue-area interval {step} endpoint sum",
                ),
                name=f"queue-area interval {step}",
            )
            for step in range(self.step_count)
        )
        return _finite_sum(interval_sums, name="trapezoidal external-queue area")


def evolve_external_queues(
    *,
    source_ids: object,
    class_ids: object,
    initial_queues: ArrayLike,
    arrival_rates: ArrayLike,
    admitted_rates: ArrayLike,
    dt: float,
) -> ExternalQueueTrajectory:
    """Evolve explicit external queues without invoking a network solver."""

    sources = _ordered_identifiers(source_ids, name="source_ids")
    classes = _ordered_identifiers(class_ids, name="class_ids")
    dt_value = _positive_float64_scalar(dt, name="dt")
    initial = _strict_float64_array(
        initial_queues,
        name="initial_queues",
        ndim=2,
        nonnegative=True,
    )
    arrivals = _strict_float64_array(
        arrival_rates,
        name="arrival_rates",
        ndim=3,
        nonnegative=True,
    )
    admitted = _strict_float64_array(
        admitted_rates,
        name="admitted_rates",
        ndim=3,
        nonnegative=True,
    )
    if admitted.shape != arrivals.shape:
        raise ValueError("admitted_rates must have exactly the arrival_rates shape")
    if initial.shape != arrivals.shape[1:]:
        raise ValueError("initial_queues must have exactly the (source, conserved_class) shape")
    if len(sources) != arrivals.shape[1]:
        raise ValueError("source_ids length must equal the source axis")
    if len(classes) != arrivals.shape[2]:
        raise ValueError("class_ids length must equal the conserved-class axis")

    available, queues, recurrence_roundoff = _derive_queue_histories(
        initial_queues=initial,
        arrival_rates=arrivals,
        admitted_rates=admitted,
        dt=dt_value,
    )
    binding = _ordered_axis_binding_sha256(
        namespace="MCORE02_EXTERNAL_QUEUE_TRAJECTORY_V01",
        identifier_axes=(
            ("source_ids", sources),
            ("class_ids", classes),
        ),
        text_fields=(),
        scalar_fields=(("dt", dt_value),),
        array_fields=(
            ("arrival_rates", arrivals),
            ("step_start_available_rates", available),
            ("admitted_rates", admitted),
            ("queues", queues),
            ("queue_recurrence_roundoff", recurrence_roundoff),
        ),
    )
    return ExternalQueueTrajectory(
        source_ids=sources,
        class_ids=classes,
        ordered_axis_binding_sha256=binding,
        dt=dt_value,
        arrival_rates=arrivals,
        step_start_available_rates=available,
        admitted_rates=admitted,
        queues=queues,
        queue_recurrence_roundoff=recurrence_roundoff,
    )


@dataclass(frozen=True, slots=True)
class AugmentedMassLedger:
    """Independent finite-horizon network-plus-external-queue mass account.

    ``reconstructed_network_mass`` must be reconstructed outside the principal
    solver ledger from retained cell densities and spatial mass weights.
    Sink histories use axes ``(step, sink, conserved_class)``.  The binding
    digest detects uncorrelated identity/data corruption; it is not an
    authenticity credential.
    """

    external_queues: ExternalQueueTrajectory
    sink_ids: tuple[str, ...]
    ordered_axis_binding_sha256: str
    reconstructed_network_mass: NDArray[np.float64]
    sink_discharge_rates: NDArray[np.float64]
    augmented_mass: NDArray[np.float64]
    step_residuals: NDArray[np.float64]
    cumulative_residuals: NDArray[np.float64]

    def __post_init__(self) -> None:
        if type(self.external_queues) is not ExternalQueueTrajectory:
            raise TypeError("external_queues must be an exact ExternalQueueTrajectory")
        ExternalQueueTrajectory.__post_init__(self.external_queues)
        sink_ids = _ordered_identifiers(self.sink_ids, name="sink_ids")
        binding = _validated_sha256(
            self.ordered_axis_binding_sha256,
            name="ordered_axis_binding_sha256",
        )
        network_mass = _strict_float64_array(
            self.reconstructed_network_mass,
            name="reconstructed_network_mass",
            ndim=1,
            nonnegative=True,
        )
        sinks = _strict_float64_array(
            self.sink_discharge_rates,
            name="sink_discharge_rates",
            ndim=3,
            nonnegative=True,
        )
        augmented = _strict_float64_array(
            self.augmented_mass,
            name="augmented_mass",
            ndim=1,
            nonnegative=True,
        )
        step_residuals = _strict_float64_array(
            self.step_residuals,
            name="step_residuals",
            ndim=1,
            nonnegative=False,
        )
        cumulative_residuals = _strict_float64_array(
            self.cumulative_residuals,
            name="cumulative_residuals",
            ndim=1,
            nonnegative=False,
        )
        expected = _derive_augmented_account(
            external_queues=self.external_queues,
            reconstructed_network_mass=network_mass,
            sink_discharge_rates=sinks,
        )
        for name, actual, expected_values in (
            ("augmented_mass", augmented, expected[0]),
            ("step_residuals", step_residuals, expected[1]),
            ("cumulative_residuals", cumulative_residuals, expected[2]),
        ):
            if not np.array_equal(actual, expected_values):
                raise ValueError(f"{name} disagrees with the independently recomputed account")
        if len(sink_ids) != sinks.shape[1]:
            raise ValueError("sink_ids length must equal the sink axis")
        expected_binding = _ordered_axis_binding_sha256(
            namespace="MCORE02_AUGMENTED_MASS_LEDGER_V01",
            identifier_axes=(
                ("source_ids", self.external_queues.source_ids),
                ("class_ids", self.external_queues.class_ids),
                ("sink_ids", sink_ids),
            ),
            text_fields=(
                (
                    "external_queue_ordered_axis_binding_sha256",
                    self.external_queues.ordered_axis_binding_sha256,
                ),
            ),
            scalar_fields=(("dt", self.external_queues.dt),),
            array_fields=(
                ("reconstructed_network_mass", network_mass),
                ("sink_discharge_rates", sinks),
                ("augmented_mass", augmented),
                ("step_residuals", step_residuals),
                ("cumulative_residuals", cumulative_residuals),
            ),
        )
        if binding != expected_binding:
            raise ValueError(
                "ordered_axis_binding_sha256 disagrees with ordered identities and histories"
            )

        object.__setattr__(self, "sink_ids", sink_ids)
        object.__setattr__(self, "ordered_axis_binding_sha256", binding)
        object.__setattr__(self, "reconstructed_network_mass", network_mass)
        object.__setattr__(self, "sink_discharge_rates", sinks)
        object.__setattr__(self, "augmented_mass", augmented)
        object.__setattr__(self, "step_residuals", step_residuals)
        object.__setattr__(self, "cumulative_residuals", cumulative_residuals)

    @property
    def dt(self) -> float:
        return self.external_queues.dt

    @property
    def source_ids(self) -> tuple[str, ...]:
        return self.external_queues.source_ids

    @property
    def class_ids(self) -> tuple[str, ...]:
        return self.external_queues.class_ids

    @property
    def terminal_queues(self) -> NDArray[np.float64]:
        return self.external_queues.terminal_queues

    @property
    def terminal_queue_mass(self) -> float:
        return _finite_sum(
            tuple(float(value) for value in self.terminal_queues.flat),
            name="terminal queue mass",
        )

    @property
    def cumulative_admitted_mass(self) -> float:
        return self.external_queues.cumulative_admitted_mass

    @property
    def cumulative_discharged_mass(self) -> float:
        return _finite_product(
            self.dt,
            _finite_sum(
                tuple(float(value) for value in self.sink_discharge_rates.flat),
                name="cumulative sink-discharge rate sum",
            ),
            name="cumulative discharged mass",
        )

    @property
    def trapezoidal_external_queue_area(self) -> float:
        return self.external_queues.trapezoidal_queue_area

    @property
    def trapezoidal_network_time_spent(self) -> float:
        interval_values = tuple(
            _finite_product(
                0.5 * self.dt,
                _finite_sum(
                    (
                        float(self.reconstructed_network_mass[step]),
                        float(self.reconstructed_network_mass[step + 1]),
                    ),
                    name=f"network-time interval {step} endpoint sum",
                ),
                name=f"network-time interval {step}",
            )
            for step in range(self.external_queues.step_count)
        )
        return _finite_sum(interval_values, name="trapezoidal network time spent")

    @property
    def trapezoidal_total_time_spent(self) -> float:
        return _finite_sum(
            (
                self.trapezoidal_network_time_spent,
                self.trapezoidal_external_queue_area,
            ),
            name="trapezoidal total time spent",
        )

    @property
    def terminal_queue_requires_censoring(self) -> bool:
        return self.terminal_queue_mass > 0.0

    @property
    def total_delay_identified(self) -> bool:
        """Remain false: this primitive has no OD clearance/counterfactual evidence."""

        return False

    @property
    def censoring_boundary(self) -> str:
        if self.terminal_queue_requires_censoring:
            return "RIGHT_CENSORED_POSITIVE_TERMINAL_QUEUE_TOTAL_DELAY_NOT_IDENTIFIED"
        return "FINITE_HORIZON_TTS_ONLY_TOTAL_DELAY_NOT_IDENTIFIED"


def _derive_augmented_account(
    *,
    external_queues: ExternalQueueTrajectory,
    reconstructed_network_mass: NDArray[np.float64],
    sink_discharge_rates: NDArray[np.float64],
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    steps = external_queues.step_count
    classes = external_queues.class_count
    if reconstructed_network_mass.shape != (steps + 1,):
        raise ValueError("reconstructed_network_mass must have shape (steps + 1,)")
    if sink_discharge_rates.shape[0] != steps:
        raise ValueError("sink_discharge_rates step axis must equal the queue horizon")
    if sink_discharge_rates.shape[2] != classes:
        raise ValueError(
            "sink_discharge_rates conserved-class axis must equal the queue class axis"
        )

    augmented = np.empty(steps + 1, dtype=np.float64)
    residuals = np.empty(steps, dtype=np.float64)
    cumulative = np.empty(steps, dtype=np.float64)
    for boundary in range(steps + 1):
        augmented[boundary] = _finite_sum(
            (
                float(reconstructed_network_mass[boundary]),
                *tuple(float(value) for value in external_queues.queues[boundary].flat),
            ),
            name=f"augmented mass at boundary {boundary}",
        )

    cumulative_arrival_mass = 0.0
    cumulative_sink_mass = 0.0
    for step in range(steps):
        arrivals = _finite_sum(
            tuple(float(value) for value in external_queues.arrival_rates[step].flat),
            name=f"external arrivals at step {step}",
        )
        sinks = _finite_sum(
            tuple(float(value) for value in sink_discharge_rates[step].flat),
            name=f"external sink discharges at step {step}",
        )
        arrival_mass = _finite_product(
            external_queues.dt,
            arrivals,
            name=f"external arrival mass at step {step}",
        )
        sink_mass = _finite_product(
            external_queues.dt,
            sinks,
            name=f"external sink-discharge mass at step {step}",
        )
        residuals[step] = _finite_sum(
            (
                float(augmented[step + 1]),
                -float(augmented[step]),
                -arrival_mass,
                sink_mass,
            ),
            name=f"augmented step residual {step}",
        )
        cumulative_arrival_mass = _finite_sum(
            (cumulative_arrival_mass, arrival_mass),
            name=f"cumulative arrival mass through step {step}",
        )
        cumulative_sink_mass = _finite_sum(
            (cumulative_sink_mass, sink_mass),
            name=f"cumulative sink mass through step {step}",
        )
        cumulative[step] = _finite_sum(
            (
                float(augmented[step + 1]),
                -float(augmented[0]),
                -cumulative_arrival_mass,
                cumulative_sink_mass,
            ),
            name=f"augmented cumulative residual {step}",
        )

    return (
        _readonly_derived(augmented, name="augmented mass"),
        _readonly_derived(residuals, name="augmented step residuals"),
        _readonly_derived(cumulative, name="augmented cumulative residuals"),
    )


def reconstruct_augmented_mass_ledger(
    *,
    external_queues: ExternalQueueTrajectory,
    sink_ids: object,
    reconstructed_network_mass: ArrayLike,
    sink_discharge_rates: ArrayLike,
) -> AugmentedMassLedger:
    """Recompute an augmented ledger from retained histories only."""

    if type(external_queues) is not ExternalQueueTrajectory:
        raise TypeError("external_queues must be an exact ExternalQueueTrajectory")
    ExternalQueueTrajectory.__post_init__(external_queues)
    sinks_order = _ordered_identifiers(sink_ids, name="sink_ids")
    network_mass = _strict_float64_array(
        reconstructed_network_mass,
        name="reconstructed_network_mass",
        ndim=1,
        nonnegative=True,
    )
    sinks = _strict_float64_array(
        sink_discharge_rates,
        name="sink_discharge_rates",
        ndim=3,
        nonnegative=True,
    )
    augmented, residuals, cumulative = _derive_augmented_account(
        external_queues=external_queues,
        reconstructed_network_mass=network_mass,
        sink_discharge_rates=sinks,
    )
    if len(sinks_order) != sinks.shape[1]:
        raise ValueError("sink_ids length must equal the sink axis")
    binding = _ordered_axis_binding_sha256(
        namespace="MCORE02_AUGMENTED_MASS_LEDGER_V01",
        identifier_axes=(
            ("source_ids", external_queues.source_ids),
            ("class_ids", external_queues.class_ids),
            ("sink_ids", sinks_order),
        ),
        text_fields=(
            (
                "external_queue_ordered_axis_binding_sha256",
                external_queues.ordered_axis_binding_sha256,
            ),
        ),
        scalar_fields=(("dt", external_queues.dt),),
        array_fields=(
            ("reconstructed_network_mass", network_mass),
            ("sink_discharge_rates", sinks),
            ("augmented_mass", augmented),
            ("step_residuals", residuals),
            ("cumulative_residuals", cumulative),
        ),
    )
    return AugmentedMassLedger(
        external_queues=external_queues,
        sink_ids=sinks_order,
        ordered_axis_binding_sha256=binding,
        reconstructed_network_mass=network_mass,
        sink_discharge_rates=sinks,
        augmented_mass=augmented,
        step_residuals=residuals,
        cumulative_residuals=cumulative,
    )


__all__ = [
    "AugmentedMassLedger",
    "ExternalQueueTrajectory",
    "evolve_external_queues",
    "reconstruct_augmented_mass_ledger",
]
