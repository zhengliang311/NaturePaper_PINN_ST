"""Mutual-restriction partial-FIFO first-order road-junction solver.

The event-triggered formulation follows the single-commodity, fixed-turning
mutual-restriction node model of Wright et al., *Transportation Research Part
B* 105 (2017), 212--234, https://doi.org/10.1016/j.trb.2017.09.001, and its
hybrid-system interpretation in Wright et al., *IFAC-PapersOnLine* 49(18)
(2016), 1054--1059, https://doi.org/10.1016/j.ifacol.2016.10.307.

This module is deliberately narrow.  It does not implement multiple
commodities, endogenous lane or route choice, adaptive turning fractions,
signal phase/conflict logic, or network dynamics.  Those semantics require
separate frozen contracts and must not be inferred from this node solver.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import fsum

import numpy as np
from numpy.typing import ArrayLike, NDArray


_ABSOLUTE_TOLERANCE = 1.0e-12
_RELATIVE_TOLERANCE = 1.0e-12

def _validated_constraint_labels(
    values: object,
    *,
    incoming_count: int,
    outgoing_count: int,
) -> tuple[str, ...]:
    constraints = tuple(values)  # type: ignore[arg-type]
    if any(not isinstance(label, str) for label in constraints):
        raise ValueError("active_constraints must contain valid constraint labels")
    if len(set(constraints)) != len(constraints):
        raise ValueError("active_constraints must not contain duplicate labels")
    limits = {
        "incoming_demand": incoming_count,
        "outgoing_supply": outgoing_count,
    }
    for label in constraints:
        if not label.endswith("]"):
            raise ValueError("active_constraints must contain valid constraint labels")
        kind, separator, raw_index = label[:-1].partition("[")
        if (
            not separator
            or kind not in limits
            or not raw_index.isascii()
            or not raw_index.isdecimal()
            or raw_index != str(int(raw_index))
        ):
            raise ValueError("active_constraints must contain valid constraint labels")
        if int(raw_index) >= limits[kind]:
            raise ValueError("active_constraints contains an out-of-range label")
    return constraints


def _contains_boolean(values: object) -> bool:
    try:
        objects = np.asarray(values, dtype=object)
    except (TypeError, ValueError):
        return isinstance(values, (bool, np.bool_))
    return any(isinstance(value, (bool, np.bool_)) for value in objects.flat)


def _nonnegative_vector(values: ArrayLike, *, name: str) -> NDArray[np.float64]:
    if _contains_boolean(values):
        raise TypeError(f"{name} must contain real values, not booleans")
    try:
        result = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a one-dimensional real-valued array") from exc
    if result.ndim != 1 or result.size == 0:
        raise ValueError(f"{name} must be a non-empty one-dimensional array")
    if not np.all(np.isfinite(result)) or np.any(result < 0.0):
        raise ValueError(f"{name} must contain only finite non-negative values")
    return np.array(result, copy=True)


def _turning_matrix(
    values: ArrayLike,
    *,
    incoming_count: int,
    outgoing_count: int,
) -> NDArray[np.float64]:
    if _contains_boolean(values):
        raise TypeError("turning_ratios must contain real values, not booleans")
    try:
        matrix = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError("turning_ratios must be a two-dimensional real matrix") from exc
    expected = (incoming_count, outgoing_count)
    if matrix.shape != expected:
        raise ValueError(f"turning_ratios must have shape {expected}; got {matrix.shape}")
    if not np.all(np.isfinite(matrix)) or np.any(matrix < 0.0):
        raise ValueError("turning_ratios must contain only finite non-negative values")
    row_sums = np.sum(matrix, axis=1, dtype=np.float64)
    if not np.all(np.isfinite(row_sums)):
        raise ValueError("turning-ratio row sums must be finite")
    if not np.allclose(
        row_sums,
        np.ones(incoming_count),
        rtol=_RELATIVE_TOLERANCE,
        atol=_ABSOLUTE_TOLERANCE,
    ):
        raise ValueError("each incoming link's turning ratios must sum to one")
    return np.array(matrix / row_sums[:, None], copy=True)


def _restriction_intervals(
    values: ArrayLike,
    *,
    incoming_count: int,
    outgoing_count: int,
) -> NDArray[np.float64]:
    """Validate ``eta[input, blocker, affected] = [left, right]``."""

    if _contains_boolean(values):
        raise TypeError(
            "mutual_restriction_intervals must contain real values, not booleans"
        )
    try:
        intervals = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError(
            "mutual_restriction_intervals must be a rectangular real-valued tensor"
        ) from exc
    expected = (incoming_count, outgoing_count, outgoing_count, 2)
    if intervals.shape != expected:
        raise ValueError(
            "mutual_restriction_intervals must have shape "
            f"{expected}; got {intervals.shape}"
        )
    if not np.all(np.isfinite(intervals)):
        raise ValueError("mutual-restriction interval endpoints must be finite")
    left = intervals[..., 0]
    right = intervals[..., 1]
    if np.any(left < 0.0) or np.any(right > 1.0) or np.any(left > right):
        raise ValueError(
            "every mutual-restriction interval must satisfy 0 <= left <= right <= 1"
        )
    diagonal = np.arange(outgoing_count)
    diagonal_intervals = intervals[:, diagonal, diagonal, :]
    if not (
        np.all(diagonal_intervals[..., 0] == 0.0)
        and np.all(diagonal_intervals[..., 1] == 1.0)
    ):
        raise ValueError("every diagonal mutual-restriction interval must equal [0, 1]")
    return np.array(intervals, copy=True)


def _readonly(values: ArrayLike) -> NDArray[np.float64]:
    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    frozen = np.frombuffer(contiguous.tobytes(order="C"), dtype=np.float64)
    return frozen.reshape(contiguous.shape)


def _element_tolerance(
    left: NDArray[np.float64], right: NDArray[np.float64]
) -> NDArray[np.float64]:
    magnitude = np.maximum(np.abs(left), np.abs(right))
    relative = 512.0 * np.finfo(np.float64).eps * magnitude
    ulps = 8.0 * np.abs(np.spacing(magnitude))
    return np.maximum(relative, ulps)


def _aggregate_tolerance(
    left: NDArray[np.float64],
    right: NDArray[np.float64],
    *,
    terms: int,
) -> NDArray[np.float64]:
    """Reduction-length-scaled roundoff bound with no absolute floor."""

    magnitude = np.maximum(np.abs(left), np.abs(right))
    coefficient = float(8 * (terms + 1))
    relative = coefficient * np.finfo(np.float64).eps * magnitude
    ulps = coefficient * np.abs(np.spacing(magnitude))
    return np.maximum(relative, ulps)


def _scalar_tolerance(left: float, right: float) -> float:
    magnitude = max(abs(left), abs(right))
    return max(
        8.0 * abs(float(np.spacing(magnitude))),
        8.0 * np.finfo(np.float64).eps * magnitude,
    )


def _represented_ratio(numerator: float, denominator: float) -> tuple[int, int]:
    """Return the exact rational ratio of two finite binary64 values."""

    numerator_integer, numerator_denominator = numerator.as_integer_ratio()
    denominator_integer, denominator_denominator = denominator.as_integer_ratio()
    return (
        numerator_integer * denominator_denominator,
        numerator_denominator * denominator_integer,
    )


def _minimum_ratio_event(
    numerators: NDArray[np.float64],
    denominators: NDArray[np.float64],
    eligible: NDArray[np.bool_],
) -> tuple[float, NDArray[np.bool_]]:
    """Select exact represented-rational attainers and a safe float advance.

    Comparing pre-divided float candidates can merge two distinct event times
    that round to the same binary64 value.  Integer cross-products compare the
    exact rational values represented by each numerator/denominator pair.
    """

    if numerators.ndim != 1 or denominators.shape != numerators.shape:
        raise FloatingPointError("event-ratio arrays must be one-dimensional peers")
    if eligible.shape != numerators.shape or eligible.dtype != np.bool_:
        raise FloatingPointError("event eligibility must be a matching boolean mask")
    indices = np.flatnonzero(eligible)
    if indices.size == 0:
        raise FloatingPointError("partial-FIFO filling has no eligible event")
    selected = int(indices[0])
    ratios: dict[int, tuple[int, int]] = {}
    for raw_index in indices:
        index = int(raw_index)
        numerator = float(numerators[index])
        denominator = float(denominators[index])
        if not np.isfinite(numerator) or numerator < 0.0:
            raise FloatingPointError("event numerators must be finite and non-negative")
        if not np.isfinite(denominator) or denominator <= 0.0:
            raise FloatingPointError("event denominators must be finite and positive")
        ratio = _represented_ratio(numerator, denominator)
        ratios[index] = ratio
        selected_ratio = ratios[selected]
        if ratio[0] * selected_ratio[1] < selected_ratio[0] * ratio[1]:
            selected = index

    minimum_ratio = ratios[selected]
    attainers = np.zeros(numerators.shape, dtype=np.bool_)
    for index, ratio in ratios.items():
        attainers[index] = (
            ratio[0] * minimum_ratio[1] == minimum_ratio[0] * ratio[1]
        )

    event_time = float(numerators[selected]) / float(denominators[selected])
    if not np.isfinite(event_time) or event_time < 0.0:
        raise FloatingPointError("minimum event ratio is not finite in float64")
    if minimum_ratio[0] > 0 and event_time == 0.0:
        raise FloatingPointError("minimum positive event ratio underflows in float64")
    event_ratio = _represented_ratio(event_time, 1.0)
    if event_ratio[0] * minimum_ratio[1] > minimum_ratio[0] * event_ratio[1]:
        event_time = float(np.nextafter(event_time, 0.0))
        if event_time == 0.0:
            raise FloatingPointError("safe positive event advance underflows in float64")
        event_ratio = _represented_ratio(event_time, 1.0)
    if event_ratio[0] * minimum_ratio[1] > minimum_ratio[0] * event_ratio[1]:
        raise FloatingPointError("float64 event advance exceeds the exact minimum ratio")
    return event_time, attainers


def _union_length(
    intervals: NDArray[np.float64], blockers: NDArray[np.bool_]
) -> float:
    """Lebesgue measure of the union of active lateral intervals."""

    selected = intervals[blockers]
    selected = selected[selected[:, 1] > selected[:, 0]]
    if selected.size == 0:
        return 0.0
    order = np.lexsort((selected[:, 1], selected[:, 0]))
    ordered = selected[order]
    start = float(ordered[0, 0])
    stop = float(ordered[0, 1])
    lengths: list[float] = []
    for left, right in ordered[1:]:
        left_value = float(left)
        right_value = float(right)
        if left_value <= stop:
            stop = max(stop, right_value)
        else:
            lengths.append(stop - start)
            start = left_value
            stop = right_value
    lengths.append(stop - start)
    length = fsum(lengths)
    if length < 0.0 or length > np.nextafter(1.0, np.inf):
        raise FloatingPointError("mutual-restriction union length left [0, 1]")
    return min(length, 1.0)


def _unsatisfied(
    oriented_demands: NDArray[np.float64], movement_flows: NDArray[np.float64]
) -> NDArray[np.bool_]:
    tolerance = _element_tolerance(oriented_demands, movement_flows)
    return oriented_demands - movement_flows > tolerance


@dataclass(frozen=True, slots=True)
class PartialFIFOFlowResult:
    """Immutable partial-FIFO movement matrix and conservative aggregates."""

    movement_flows: NDArray[np.float64]
    incoming_flows: NDArray[np.float64]
    outgoing_flows: NDArray[np.float64]
    residual: float
    active_constraints: tuple[str, ...]
    iterations: int

    def __post_init__(self) -> None:
        arrays = (self.movement_flows, self.incoming_flows, self.outgoing_flows)
        if any(_contains_boolean(values) for values in arrays):
            raise TypeError("flow arrays must contain real values, not booleans")
        movement = np.asarray(self.movement_flows, dtype=np.float64)
        incoming = np.asarray(self.incoming_flows, dtype=np.float64)
        outgoing = np.asarray(self.outgoing_flows, dtype=np.float64)
        if movement.ndim != 2 or not all(size > 0 for size in movement.shape):
            raise ValueError("movement_flows must be a non-empty two-dimensional matrix")
        if not np.all(np.isfinite(movement)) or np.any(movement < 0.0):
            raise ValueError("movement_flows must be finite and non-negative")
        if incoming.shape != (movement.shape[0],):
            raise ValueError("incoming_flows shape is inconsistent with movement_flows")
        if outgoing.shape != (movement.shape[1],):
            raise ValueError("outgoing_flows shape is inconsistent with movement_flows")
        if not np.all(np.isfinite(incoming)) or np.any(incoming < 0.0):
            raise ValueError("incoming_flows must be finite and non-negative")
        if not np.all(np.isfinite(outgoing)) or np.any(outgoing < 0.0):
            raise ValueError("outgoing_flows must be finite and non-negative")
        with np.errstate(over="ignore", invalid="ignore"):
            row_sums = np.sum(movement, axis=1, dtype=np.float64)
            column_sums = np.sum(movement, axis=0, dtype=np.float64)
        if not np.all(np.isfinite(row_sums)) or not np.all(np.isfinite(column_sums)):
            raise ValueError("movement-flow aggregate sums must remain finite")
        row_tolerance = _aggregate_tolerance(
            row_sums,
            incoming,
            terms=movement.shape[1],
        )
        column_tolerance = _aggregate_tolerance(
            column_sums,
            outgoing,
            terms=movement.shape[0],
        )
        if np.any(np.abs(row_sums - incoming) > row_tolerance):
            raise ValueError("incoming_flows do not equal movement-flow row sums")
        if np.any(np.abs(column_sums - outgoing) > column_tolerance):
            raise ValueError("outgoing_flows do not equal movement-flow column sums")
        if isinstance(self.residual, (bool, np.bool_)):
            raise TypeError("residual must be a real scalar, not boolean")
        residual = float(self.residual)
        if not np.isfinite(residual):
            raise ValueError("residual must be finite")
        with np.errstate(over="ignore", invalid="ignore"):
            incoming_total = float(np.sum(incoming, dtype=np.float64))
            outgoing_total = float(np.sum(outgoing, dtype=np.float64))
        if not np.isfinite(incoming_total) or not np.isfinite(outgoing_total):
            raise ValueError("aggregate node flows must remain finite")
        expected_residual = incoming_total - outgoing_total
        if abs(residual - expected_residual) > _scalar_tolerance(
            residual, expected_residual
        ):
            raise ValueError("residual is inconsistent with aggregate node flows")
        if isinstance(self.iterations, (bool, np.bool_)) or not isinstance(
            self.iterations, (int, np.integer)
        ):
            raise TypeError("iterations must be an integer")
        iterations = int(self.iterations)
        if iterations < 0 or iterations > movement.shape[0] + movement.shape[1]:
            raise ValueError("iterations is outside the solver's feasible range")
        constraints = _validated_constraint_labels(
            self.active_constraints,
            incoming_count=movement.shape[0],
            outgoing_count=movement.shape[1],
        )
        object.__setattr__(self, "movement_flows", _readonly(movement))
        object.__setattr__(self, "incoming_flows", _readonly(incoming))
        object.__setattr__(self, "outgoing_flows", _readonly(outgoing))
        object.__setattr__(self, "residual", residual)
        object.__setattr__(self, "active_constraints", constraints)
        object.__setattr__(self, "iterations", iterations)

    @property
    def conservation_residual(self) -> float:
        """Signed total incoming flow minus total outgoing flow."""

        return self.residual


def mutual_restriction_partial_fifo_junction(
    incoming_demands: ArrayLike,
    turning_ratios: ArrayLike,
    priorities: ArrayLike,
    outgoing_supplies: ArrayLike,
    mutual_restriction_intervals: ArrayLike,
) -> PartialFIFOFlowResult:
    """Solve a fixed-turning mutual-restriction partial-FIFO junction.

    Movement ``(i, j)`` receives the base oriented priority
    ``priority[i] * turning_ratios[i, j]`` until input ``i`` reaches its fixed
    service horizon.  Once an output saturates, only the union of its declared
    lateral restriction intervals reduces other movement rates.  All output
    and input events tied at an event time are activated atomically.
    """

    demands = _nonnegative_vector(incoming_demands, name="incoming_demands")
    supplies = _nonnegative_vector(outgoing_supplies, name="outgoing_supplies")
    weights = _nonnegative_vector(priorities, name="priorities")
    if weights.shape != demands.shape:
        raise ValueError("priorities and incoming_demands must have identical shape")
    if np.any(weights <= 0.0):
        raise ValueError("priorities must be strictly positive")
    ratios = _turning_matrix(
        turning_ratios,
        incoming_count=demands.size,
        outgoing_count=supplies.size,
    )
    intervals = _restriction_intervals(
        mutual_restriction_intervals,
        incoming_count=demands.size,
        outgoing_count=supplies.size,
    )
    if not np.isfinite(np.sum(demands, dtype=np.float64)):
        raise ValueError("sum of incoming_demands must be finite")
    if not np.isfinite(np.sum(supplies, dtype=np.float64)):
        raise ValueError("sum of outgoing_supplies must be finite")

    positive_demands = demands > 0.0
    scaled_priorities = np.ones(weights.shape, dtype=np.float64)
    if np.any(positive_demands):
        maximum_weight = float(np.max(weights[positive_demands]))
        scaled_priorities[positive_demands] = (
            weights[positive_demands] / maximum_weight
        )
    active_scaled_priorities = scaled_priorities[positive_demands]
    if np.any(active_scaled_priorities <= 0.0) or not np.all(
        np.isfinite(active_scaled_priorities)
    ):
        raise ValueError("priority dynamic range is too large for float64 event filling")
    oriented_demands = demands[:, None] * ratios
    oriented_priorities = scaled_priorities[:, None] * ratios
    positive_movements = (demands[:, None] > 0.0) & (ratios > 0.0)
    if np.any(positive_movements & (oriented_demands == 0.0)):
        raise ValueError(
            "a positive oriented demand underflows in the float64 contract"
        )
    if np.any(positive_movements & (oriented_priorities == 0.0)):
        raise ValueError(
            "a positive oriented priority underflows in the float64 contract"
        )
    remaining_services = np.array(demands, copy=True)
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        service_horizons = (
            demands[positive_demands] / scaled_priorities[positive_demands]
        )
    if not np.all(np.isfinite(service_horizons)):
        raise ValueError("demand/priority service horizons must be finite in float64")

    movement_flows = np.zeros(oriented_demands.shape, dtype=np.float64)
    finished_inputs = ~positive_demands
    saturated_outputs = supplies == 0.0
    activated_demand_constraints = finished_inputs.copy()
    activated_supply_constraints = saturated_outputs.copy()
    iterations = 0
    maximum_iterations = demands.size + supplies.size
    while np.any(~finished_inputs):
        unsatisfied = _unsatisfied(oriented_demands, movement_flows)
        satisfied_inputs = ~np.any(unsatisfied, axis=1)
        finished_inputs |= satisfied_inputs
        if np.all(finished_inputs):
            break

        movement_rates = np.zeros(oriented_demands.shape, dtype=np.float64)
        for input_index in np.flatnonzero(~finished_inputs):
            blockers = saturated_outputs & unsatisfied[input_index]
            for output_index in np.flatnonzero(unsatisfied[input_index]):
                blocked_fraction = _union_length(
                    intervals[input_index, :, output_index, :], blockers
                )
                movement_rates[input_index, output_index] = (
                    oriented_priorities[input_index, output_index]
                    * (1.0 - blocked_fraction)
                )

        output_rates = np.sum(movement_rates, axis=0, dtype=np.float64)
        if not np.any(output_rates > 0.0):
            break

        outgoing_flows = np.sum(movement_flows, axis=0, dtype=np.float64)
        supply_tolerance = _element_tolerance(supplies, outgoing_flows)
        if np.any(outgoing_flows > supplies + supply_tolerance):
            raise FloatingPointError("partial-FIFO filling exceeded an output supply")
        remaining_supplies = np.maximum(supplies - outgoing_flows, 0.0)
        active_outputs = (~saturated_outputs) & (output_rates > 0.0)
        event_numerators = np.concatenate((remaining_services, remaining_supplies))
        event_denominators = np.concatenate((scaled_priorities, output_rates))
        event_eligible = np.concatenate((~finished_inputs, active_outputs))
        event_time, event_attainers = _minimum_ratio_event(
            event_numerators,
            event_denominators,
            event_eligible,
        )
        input_events = (~finished_inputs) & event_attainers[: demands.size]
        output_events = active_outputs & event_attainers[demands.size :]
        if not np.any(input_events) and not np.any(output_events):
            raise FloatingPointError(
                "partial-FIFO filling reached an event without an active constraint"
            )

        iterations += 1
        if iterations > maximum_iterations:
            raise RuntimeError(
                "partial-FIFO node failed to terminate in M+N atomic events"
            )
        movement_increments = movement_rates * event_time
        if not np.all(np.isfinite(movement_increments)) or np.any(
            movement_increments < 0.0
        ):
            raise FloatingPointError("partial-FIFO filling produced an invalid advance")
        movement_flows += movement_increments
        movement_tolerance = _element_tolerance(oriented_demands, movement_flows)
        if np.any(movement_flows > oriented_demands + movement_tolerance):
            raise FloatingPointError("partial-FIFO filling exceeded an oriented demand")
        movement_flows = np.minimum(movement_flows, oriented_demands)

        service_decrements = scaled_priorities[~finished_inputs] * event_time
        if not np.all(np.isfinite(service_decrements)) or np.any(
            service_decrements < 0.0
        ):
            raise FloatingPointError(
                "partial-FIFO service clocks produced an invalid advance"
            )
        remaining_services[~finished_inputs] -= service_decrements
        horizon_tolerance = _element_tolerance(
            remaining_services, np.zeros(remaining_services.shape, dtype=np.float64)
        )
        if np.any(remaining_services < -horizon_tolerance):
            raise FloatingPointError("partial-FIFO filling passed an input service horizon")
        remaining_services = np.maximum(remaining_services, 0.0)

        finished_inputs[input_events] = True
        saturated_outputs[output_events] = True
        activated_demand_constraints |= input_events
        activated_supply_constraints |= output_events

        outgoing_flows = np.sum(movement_flows, axis=0, dtype=np.float64)
        supply_tolerance = _element_tolerance(supplies, outgoing_flows)
        if np.any(outgoing_flows > supplies + supply_tolerance):
            raise FloatingPointError("partial-FIFO filling exceeded an output supply")

    incoming_flows = np.sum(movement_flows, axis=1, dtype=np.float64)
    outgoing_flows = np.sum(movement_flows, axis=0, dtype=np.float64)
    movement_tolerance = _element_tolerance(oriented_demands, movement_flows)
    supply_tolerance = _element_tolerance(supplies, outgoing_flows)
    if np.any(movement_flows < 0.0):
        raise FloatingPointError("partial-FIFO filling produced a negative movement flow")
    if np.any(movement_flows > oriented_demands + movement_tolerance):
        raise FloatingPointError("final movement flows exceeded oriented demands")
    if np.any(outgoing_flows > supplies + supply_tolerance):
        raise FloatingPointError("final movement flows exceeded an output supply")
    demand_tolerance = _element_tolerance(demands, incoming_flows)
    tight_demand_constraints = (
        np.abs(demands - incoming_flows) <= demand_tolerance
    )
    # A service-horizon event can end a partially blocked input before its
    # aggregate demand is met; only final demand equality is a binding demand.
    activated_demand_constraints &= tight_demand_constraints

    active_constraints: list[str] = []
    for index in np.flatnonzero(activated_demand_constraints):
        active_constraints.append(f"incoming_demand[{int(index)}]")
    for index in np.flatnonzero(activated_supply_constraints):
        active_constraints.append(f"outgoing_supply[{int(index)}]")
    residual = float(
        np.sum(incoming_flows, dtype=np.float64)
        - np.sum(outgoing_flows, dtype=np.float64)
    )
    return PartialFIFOFlowResult(
        movement_flows=movement_flows,
        incoming_flows=incoming_flows,
        outgoing_flows=outgoing_flows,
        residual=residual,
        active_constraints=tuple(active_constraints),
        iterations=iterations,
    )
