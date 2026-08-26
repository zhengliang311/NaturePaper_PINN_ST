"""General single-commodity full-FIFO first-order road-junction solver.

The progressive-filling construction is the single-commodity, full-FIFO
special case of the general first-order node model described by Wright,
Gomes, Horowitz, and Kurzhanskiy (Transportation Research Part B, 2017,
https://doi.org/10.1016/j.trb.2017.09.001).  It supports arbitrary numbers of
incoming and outgoing links with fixed turning ratios and strictly positive
input priorities.

This module intentionally does not implement partial FIFO, time-varying route
choice, multiple commodities, or phase-conflict signal logic.  Those features
need additional physical and behavioural contracts and must fail closed at the
network integration layer until separately validated.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray


_ABSOLUTE_TOLERANCE = 1.0e-12
_RELATIVE_TOLERANCE = 1.0e-12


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
    return result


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
    return matrix / row_sums[:, None]


def _readonly(values: ArrayLike) -> NDArray[np.float64]:
    result = np.array(values, dtype=np.float64, copy=True)
    result.setflags(write=False)
    return result


def _element_tolerance(
    left: NDArray[np.float64], right: NDArray[np.float64]
) -> NDArray[np.float64]:
    magnitude = np.maximum(np.abs(left), np.abs(right))
    relative = 512.0 * np.finfo(np.float64).eps * magnitude
    ulps = 8.0 * np.abs(np.spacing(magnitude))
    return np.maximum(relative, ulps)


def _event_time_ties(
    candidates: NDArray[np.float64], event_time: float
) -> NDArray[np.bool_]:
    """Identify only constraints that attain the current event time.

    A relative/ULP comparison has no unit-scale absolute floor, so a zero-time
    event on one movement cannot erase an unrelated small positive demand.
    """

    ties = np.zeros(candidates.shape, dtype=np.bool_)
    finite = np.isfinite(candidates)
    if not np.any(finite):
        return ties
    finite_candidates = candidates[finite]
    scale = np.maximum(np.abs(finite_candidates), abs(event_time))
    relative = 64.0 * np.finfo(np.float64).eps * scale
    ulps = 8.0 * np.abs(np.spacing(scale))
    tolerance = np.maximum(relative, ulps)
    ties[finite] = np.abs(finite_candidates - event_time) <= tolerance
    return ties


@dataclass(frozen=True, slots=True)
class GeneralJunctionFlowResult:
    """Immutable movement matrix and its aggregate conservative node flows."""

    movement_flows: NDArray[np.float64]
    incoming_flows: NDArray[np.float64]
    outgoing_flows: NDArray[np.float64]
    residual: float
    active_constraints: tuple[str, ...]
    iterations: int

    def __post_init__(self) -> None:
        if any(
            _contains_boolean(values)
            for values in (self.movement_flows, self.incoming_flows, self.outgoing_flows)
        ):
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
        row_sums = np.sum(movement, axis=1, dtype=np.float64)
        column_sums = np.sum(movement, axis=0, dtype=np.float64)
        if not np.allclose(row_sums, incoming, rtol=1.0e-12, atol=1.0e-12):
            raise ValueError("incoming_flows do not equal movement-flow row sums")
        if not np.allclose(column_sums, outgoing, rtol=1.0e-12, atol=1.0e-12):
            raise ValueError("outgoing_flows do not equal movement-flow column sums")
        if isinstance(self.residual, (bool, np.bool_)):
            raise TypeError("residual must be a real scalar, not boolean")
        residual = float(self.residual)
        if not np.isfinite(residual):
            raise ValueError("residual must be finite")
        if isinstance(self.iterations, (bool, np.bool_)) or not isinstance(
            self.iterations, (int, np.integer)
        ):
            raise TypeError("iterations must be an integer")
        iterations = int(self.iterations)
        if iterations < 0:
            raise ValueError("iterations must be non-negative")
        constraints = tuple(self.active_constraints)
        if any(not isinstance(item, str) or not item for item in constraints):
            raise ValueError("active_constraints must contain non-empty strings")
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


def general_full_fifo_junction(
    incoming_demands: ArrayLike,
    turning_ratios: ArrayLike,
    priorities: ArrayLike,
    outgoing_supplies: ArrayLike,
) -> GeneralJunctionFlowResult:
    """Solve a general M-input, N-output full-FIFO node by progressive filling.

    Each active input increases its total discharge at a rate proportional to
    its fixed priority.  A demand-limited input leaves the active set and its
    unused priority share is redistributed.  When an output exhausts its
    receiving supply, every still-active input with positive demand toward that
    output is frozen, which enforces full FIFO and fixed turning fractions.
    Event ties are resolved simultaneously, so the result is permutation
    equivariant and does not depend on an arbitrary link order.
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
    if not np.isfinite(np.sum(demands, dtype=np.float64)):
        raise ValueError("sum of incoming_demands must be finite")
    if not np.isfinite(np.sum(supplies, dtype=np.float64)):
        raise ValueError("sum of outgoing_supplies must be finite")

    incoming_flows = np.zeros_like(demands)
    active = demands > 0.0
    iterations = 0
    maximum_iterations = demands.size + supplies.size
    while np.any(active):
        iterations += 1
        if iterations > maximum_iterations:
            raise RuntimeError("general full-FIFO node failed to terminate in M+N events")

        active_weights = weights[active]
        scaled_active_weights = active_weights / float(np.max(active_weights))
        scaled_weight_sum = float(np.sum(scaled_active_weights, dtype=np.float64))
        if (
            np.any(scaled_active_weights <= 0.0)
            or not np.all(np.isfinite(scaled_active_weights))
            or not np.isfinite(scaled_weight_sum)
            or scaled_weight_sum <= 0.0
        ):
            raise ValueError("active priority dynamic range is too large for float64 filling")
        active_rates = np.zeros(weights.shape, dtype=np.float64)
        active_rates[active] = scaled_active_weights / scaled_weight_sum
        output_rates = ratios.T @ active_rates
        used_supplies = ratios.T @ incoming_flows
        remaining_supplies = supplies - used_supplies
        supply_tolerance = _element_tolerance(supplies, used_supplies)
        if np.any(remaining_supplies < -supply_tolerance):
            raise FloatingPointError("progressive filling exceeded an output supply")
        remaining_supplies = np.maximum(remaining_supplies, 0.0)

        demand_times = np.full(demands.shape, np.inf, dtype=np.float64)
        demand_times[active] = (
            demands[active] - incoming_flows[active]
        ) / active_rates[active]
        supply_times = np.full(supplies.shape, np.inf, dtype=np.float64)
        positive_output_rate = output_rates > 0.0
        supply_times[positive_output_rate] = (
            remaining_supplies[positive_output_rate]
            / output_rates[positive_output_rate]
        )
        event_time = min(float(np.min(demand_times)), float(np.min(supply_times)))
        if not np.isfinite(event_time) or event_time < 0.0:
            raise FloatingPointError("progressive filling produced an invalid event time")
        demand_events = active & _event_time_ties(demand_times, event_time)
        output_events = positive_output_rate & _event_time_ties(supply_times, event_time)

        incoming_flows[active] += active_rates[active] * event_time
        demand_tolerance = _element_tolerance(demands, incoming_flows)
        if np.any(incoming_flows > demands + demand_tolerance):
            raise FloatingPointError("progressive filling exceeded an incoming demand")
        incoming_flows = np.minimum(incoming_flows, demands)

        used_supplies = ratios.T @ incoming_flows
        supply_tolerance = _element_tolerance(supplies, used_supplies)
        frozen_by_fifo = np.zeros(active.shape, dtype=np.bool_)
        if np.any(output_events):
            frozen_by_fifo = active & np.any(ratios[:, output_events] > 0.0, axis=1)
        deactivated = demand_events | frozen_by_fifo
        if not np.any(deactivated):
            raise FloatingPointError(
                "progressive filling reached an event without an active constraint"
            )
        active[deactivated] = False

    movement_flows = incoming_flows[:, None] * ratios
    outgoing_flows = np.sum(movement_flows, axis=0, dtype=np.float64)
    demand_tolerance = _element_tolerance(demands, incoming_flows)
    supply_tolerance = _element_tolerance(supplies, outgoing_flows)
    if np.any(outgoing_flows > supplies + supply_tolerance):
        raise FloatingPointError("final movement flows exceeded an output supply")

    active_constraints: list[str] = []
    for index in np.flatnonzero(demands - incoming_flows <= demand_tolerance):
        active_constraints.append(f"incoming_demand[{int(index)}]")
    for index in np.flatnonzero(supplies - outgoing_flows <= supply_tolerance):
        active_constraints.append(f"outgoing_supply[{int(index)}]")
    residual = float(
        np.sum(incoming_flows, dtype=np.float64)
        - np.sum(outgoing_flows, dtype=np.float64)
    )
    return GeneralJunctionFlowResult(
        movement_flows=movement_flows,
        incoming_flows=incoming_flows,
        outgoing_flows=outgoing_flows,
        residual=residual,
        active_constraints=tuple(active_constraints),
        iterations=iterations,
    )
