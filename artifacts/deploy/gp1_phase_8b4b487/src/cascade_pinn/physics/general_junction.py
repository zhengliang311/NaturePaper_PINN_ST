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
        raise FloatingPointError("progressive filling has no eligible event")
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
    activated_demand_constraints = ~active.copy()
    activated_supply_constraints = supplies == 0.0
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

        remaining_demands = np.maximum(demands - incoming_flows, 0.0)
        positive_output_rate = output_rates > 0.0
        event_numerators = np.concatenate((remaining_demands, remaining_supplies))
        event_denominators = np.concatenate((active_rates, output_rates))
        event_eligible = np.concatenate((active, positive_output_rate))
        event_time, event_attainers = _minimum_ratio_event(
            event_numerators,
            event_denominators,
            event_eligible,
        )
        demand_events = active & event_attainers[: demands.size]
        output_events = positive_output_rate & event_attainers[demands.size :]

        increments = active_rates[active] * event_time
        if not np.all(np.isfinite(increments)) or np.any(increments < 0.0):
            raise FloatingPointError("progressive filling produced an invalid advance")
        incoming_flows[active] += increments
        demand_tolerance = _element_tolerance(demands, incoming_flows)
        if np.any(incoming_flows > demands + demand_tolerance):
            raise FloatingPointError("progressive filling exceeded an incoming demand")
        incoming_flows = np.minimum(incoming_flows, demands)

        used_supplies = ratios.T @ incoming_flows
        supply_tolerance = _element_tolerance(supplies, used_supplies)
        activated_demand_constraints |= demand_events
        activated_supply_constraints |= output_events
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
    positive_movements = (incoming_flows[:, None] > 0.0) & (ratios > 0.0)
    if np.any(positive_movements & (movement_flows == 0.0)):
        raise FloatingPointError("a positive general-junction movement underflows in float64")
    outgoing_flows = np.sum(movement_flows, axis=0, dtype=np.float64)
    supply_tolerance = _element_tolerance(supplies, outgoing_flows)
    if np.any(outgoing_flows > supplies + supply_tolerance):
        raise FloatingPointError("final movement flows exceeded an output supply")

    active_constraints: list[str] = []
    for index in np.flatnonzero(activated_demand_constraints):
        active_constraints.append(f"incoming_demand[{int(index)}]")
    for index in np.flatnonzero(activated_supply_constraints):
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
