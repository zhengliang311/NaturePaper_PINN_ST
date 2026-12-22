"""Deterministic first-order Riemann solvers for elementary road junctions.

Only the two T1 node types whose hard constraints can be stated without an
additional behavioural model are implemented here: one-to-many full-FIFO
diverges and many-to-one priority merges.  All flows use the same units as the
link demand and supply values supplied by the caller.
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
        "movement_capacity": incoming_count * outgoing_count,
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


def _nonnegative_scalar(value: float, *, name: str) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be a real scalar, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a real scalar") from exc
    if not np.isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be finite and non-negative; got {result!r}")
    return result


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


def _ratio_sum_is_one(value: float) -> bool:
    return bool(
        np.isclose(
            value,
            1.0,
            rtol=_RELATIVE_TOLERANCE,
            atol=_ABSOLUTE_TOLERANCE,
        )
    )


def _represented_ratio(numerator: float, denominator: float) -> tuple[int, int]:
    numerator_integer, numerator_denominator = numerator.as_integer_ratio()
    denominator_integer, denominator_denominator = denominator.as_integer_ratio()
    return (
        numerator_integer * denominator_denominator,
        numerator_denominator * denominator_integer,
    )


def _minimum_ratio_event(
    numerators: NDArray[np.float64], denominators: NDArray[np.float64]
) -> tuple[float, NDArray[np.bool_]]:
    """Return a conservative float minimum and all exact rational attainers."""

    if numerators.ndim != 1 or denominators.shape != numerators.shape:
        raise FloatingPointError("event-ratio arrays must be one-dimensional peers")
    if numerators.size == 0:
        raise FloatingPointError("junction solver has no event candidate")
    ratios: list[tuple[int, int]] = []
    selected = 0
    for index, (raw_numerator, raw_denominator) in enumerate(
        zip(numerators, denominators, strict=True)
    ):
        numerator = float(raw_numerator)
        denominator = float(raw_denominator)
        if not np.isfinite(numerator) or numerator < 0.0:
            raise FloatingPointError("event numerators must be finite and non-negative")
        if not np.isfinite(denominator) or denominator <= 0.0:
            raise FloatingPointError("event denominators must be finite and positive")
        ratio = _represented_ratio(numerator, denominator)
        ratios.append(ratio)
        selected_ratio = ratios[selected]
        if ratio[0] * selected_ratio[1] < selected_ratio[0] * ratio[1]:
            selected = index

    minimum_ratio = ratios[selected]
    attainers = np.asarray(
        [
            ratio[0] * minimum_ratio[1] == minimum_ratio[0] * ratio[1]
            for ratio in ratios
        ],
        dtype=np.bool_,
    )
    event_time = float(numerators[selected]) / float(denominators[selected])
    if not np.isfinite(event_time) or event_time < 0.0:
        raise FloatingPointError("minimum junction event is not finite in float64")
    if minimum_ratio[0] > 0 and event_time == 0.0:
        raise FloatingPointError("minimum positive junction event underflows in float64")
    event_ratio = _represented_ratio(event_time, 1.0)
    if event_ratio[0] * minimum_ratio[1] > minimum_ratio[0] * event_ratio[1]:
        event_time = float(np.nextafter(event_time, 0.0))
        if event_time == 0.0:
            raise FloatingPointError("safe positive junction advance underflows in float64")
        event_ratio = _represented_ratio(event_time, 1.0)
    if event_ratio[0] * minimum_ratio[1] > minimum_ratio[0] * event_ratio[1]:
        raise FloatingPointError(
            "float64 junction advance exceeds the exact minimum ratio"
        )
    return event_time, attainers


def _ulp_roundoff_tolerance(*values: float, ulps: int = 8) -> float:
    magnitude = max(abs(float(value)) for value in values)
    if magnitude == 0.0:
        unit = float(np.nextafter(0.0, np.inf))
    else:
        unit = magnitude - float(np.nextafter(magnitude, 0.0))
    tolerance = float(ulps) * unit
    if not np.isfinite(tolerance):
        raise FloatingPointError("ULP roundoff tolerance is not finite")
    return tolerance


def _readonly(values: ArrayLike) -> NDArray[np.float64]:
    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    frozen = np.frombuffer(contiguous.tobytes(order="C"), dtype=np.float64)
    return frozen.reshape(contiguous.shape)


@dataclass(frozen=True, slots=True)
class JunctionFlowResult:
    """Immutable node flows and the active hard constraints.

    ``residual`` is total incoming flow minus total outgoing flow.  Constraint
    labels are deterministic and use ``incoming_demand[i]``,
    ``outgoing_supply[j]``, and, when imposed by network integration,
    ``movement_capacity[k]``. A priority merge's single receiving constraint
    is named ``outgoing_supply[0]``.
    """

    incoming_flows: NDArray[np.float64]
    outgoing_flows: NDArray[np.float64]
    residual: float
    active_constraints: tuple[str, ...]

    def __post_init__(self) -> None:
        incoming = _nonnegative_vector(self.incoming_flows, name="incoming_flows")
        outgoing = _nonnegative_vector(self.outgoing_flows, name="outgoing_flows")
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
        residual_tolerance = _ulp_roundoff_tolerance(
            residual,
            expected_residual,
            ulps=max(8, 2 * (incoming.size + outgoing.size + 1)),
        )
        if abs(residual - expected_residual) > residual_tolerance:
            raise ValueError("residual is inconsistent with aggregate node flows")
        constraints = _validated_constraint_labels(
            self.active_constraints,
            incoming_count=incoming.size,
            outgoing_count=outgoing.size,
        )
        object.__setattr__(self, "incoming_flows", _readonly(incoming))
        object.__setattr__(self, "outgoing_flows", _readonly(outgoing))
        object.__setattr__(self, "residual", residual)
        object.__setattr__(self, "active_constraints", constraints)

    @property
    def conservation_residual(self) -> float:
        """Explicit alias for the signed mass-conservation residual."""

        return self.residual


def full_fifo_diverge(
    incoming_demand: float,
    turning_ratios: ArrayLike,
    outgoing_supplies: ArrayLike,
) -> JunctionFlowResult:
    """Solve a one-in, many-out full-FIFO diverge.

    If ``beta[j]`` is positive, movement ``j`` constrains total inflow by
    ``supply[j] / beta[j]``.  A zero-turning movement carries zero flow and is
    deliberately excluded from the minimum, so a blocked unused exit cannot
    stop traffic destined for other exits.
    """

    demand = _nonnegative_scalar(incoming_demand, name="incoming_demand")
    ratios = _nonnegative_vector(turning_ratios, name="turning_ratios")
    supplies = _nonnegative_vector(outgoing_supplies, name="outgoing_supplies")
    if ratios.shape != supplies.shape:
        raise ValueError("turning_ratios and outgoing_supplies must have identical shape")
    ratio_sum = float(np.sum(ratios, dtype=np.float64))
    if not _ratio_sum_is_one(ratio_sum):
        raise ValueError(f"turning_ratios must sum to one; got {ratio_sum:.16g}")
    # Normalizing an accepted round-off-level deviation makes the subsequent
    # conservation identity exact up to one final floating-point summation.
    ratios = ratios / ratio_sum

    positive = ratios > 0.0
    positive_indices = np.flatnonzero(positive)
    event_numerators = np.concatenate(
        (np.asarray([demand], dtype=np.float64), supplies[positive])
    )
    event_denominators = np.concatenate(
        (np.asarray([1.0], dtype=np.float64), ratios[positive])
    )
    total_flow, event_attainers = _minimum_ratio_event(
        event_numerators, event_denominators
    )
    outgoing = ratios * total_flow
    if not np.all(np.isfinite(outgoing)) or np.any(outgoing < 0.0):
        raise FloatingPointError("full-FIFO diverge produced invalid movement flows")
    if total_flow > 0.0 and np.any((ratios > 0.0) & (outgoing == 0.0)):
        raise FloatingPointError("a positive diverge movement underflows in float64")
    incoming = np.array([total_flow], dtype=np.float64)

    active: list[str] = []
    if event_attainers[0]:
        active.append("incoming_demand[0]")
    for event_index, index in enumerate(positive_indices, start=1):
        if event_attainers[event_index]:
            active.append(f"outgoing_supply[{int(index)}]")
    residual = float(np.sum(incoming, dtype=np.float64) - np.sum(outgoing, dtype=np.float64))
    return JunctionFlowResult(
        incoming_flows=incoming,
        outgoing_flows=outgoing,
        residual=residual,
        active_constraints=tuple(active),
    )


def priority_merge(
    incoming_demands: ArrayLike,
    priorities: ArrayLike,
    outgoing_supply: float,
) -> JunctionFlowResult:
    """Solve a many-in, one-out merge by deterministic weighted water filling.

    The allocation has the form ``q[i] = min(demand[i], lambda * priority[i])``.
    Demand-limited inputs release unused priority share, which is redistributed
    among the remaining inputs.  Priorities may use any positive common scale.
    Equal demand-to-priority breakpoints are activated simultaneously, avoiding
    index-dependent tie breaking.
    """

    demands = _nonnegative_vector(incoming_demands, name="incoming_demands")
    weights = _nonnegative_vector(priorities, name="priorities")
    supply = _nonnegative_scalar(outgoing_supply, name="outgoing_supply")
    if demands.shape != weights.shape:
        raise ValueError("incoming_demands and priorities must have identical shape")
    if np.any(weights <= 0.0):
        raise ValueError("priorities must be strictly positive to define fair redistribution")
    # Scale before summing to avoid overflow and make common-scale invariance
    # explicit.  The normalized weights remain strictly positive for all
    # practical finite inputs; reject pathological underflow rather than hide it.
    scaled_weights = weights / float(np.max(weights))
    normalized_weights = scaled_weights / float(np.sum(scaled_weights, dtype=np.float64))
    if np.any(normalized_weights <= 0.0) or not np.all(np.isfinite(normalized_weights)):
        raise ValueError("priority dynamic range is too large for float64 water filling")

    total_demand = float(np.sum(demands, dtype=np.float64))
    if not np.isfinite(total_demand):
        raise ValueError("sum of incoming_demands must be finite")
    allocated = np.zeros_like(demands)
    activated_demands = demands == 0.0
    activated_supply = False
    if total_demand <= supply:
        allocated[:] = demands
        activated_demands[:] = True
        activated_supply = total_demand == supply
    elif supply > 0.0:
        activated_supply = True
        remaining = np.ones(demands.size, dtype=bool)
        remaining_supply = supply
        while np.any(remaining):
            active_weight = float(np.sum(normalized_weights[remaining], dtype=np.float64))
            tentative = np.zeros_like(normalized_weights)
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                tentative[remaining] = remaining_supply * (
                    normalized_weights[remaining] / active_weight
                )
            if not np.all(np.isfinite(tentative)) or np.any(tentative < 0.0):
                raise FloatingPointError("priority merge produced an invalid allocation")
            newly_demand_limited = remaining & (demands <= tentative)
            if not np.any(newly_demand_limited):
                allocated[remaining] = tentative[remaining]
                remaining_supply = 0.0
                break
            allocated[newly_demand_limited] = demands[newly_demand_limited]
            activated_demands |= newly_demand_limited
            released_demand = float(
                np.sum(demands[newly_demand_limited], dtype=np.float64)
            )
            next_remaining_supply = remaining_supply - released_demand
            if next_remaining_supply < 0.0:
                tolerance = _ulp_roundoff_tolerance(
                    remaining_supply, released_demand
                )
                if -next_remaining_supply > tolerance:
                    raise FloatingPointError(
                        "priority merge released more than its remaining supply"
                    )
                next_remaining_supply = 0.0
            remaining_supply = next_remaining_supply
            remaining[newly_demand_limited] = False
    else:
        activated_supply = True

    total_flow = float(np.sum(allocated, dtype=np.float64))
    if not np.isfinite(total_flow):
        raise FloatingPointError("priority merge produced a non-finite total flow")
    outgoing = np.array([total_flow], dtype=np.float64)
    active: list[str] = []
    for index in np.flatnonzero(activated_demands):
        active.append(f"incoming_demand[{int(index)}]")
    if activated_supply:
        active.append("outgoing_supply[0]")
    residual = float(total_flow - outgoing[0])
    return JunctionFlowResult(
        incoming_flows=allocated,
        outgoing_flows=outgoing,
        residual=residual,
        active_constraints=tuple(active),
    )
