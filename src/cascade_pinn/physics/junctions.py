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


def _nonnegative_vector(values: ArrayLike, *, name: str) -> NDArray[np.float64]:
    raw = np.asarray(values)
    if np.issubdtype(raw.dtype, np.bool_):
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


def _close(left: float, right: float) -> bool:
    return bool(
        np.isclose(
            left,
            right,
            rtol=_RELATIVE_TOLERANCE,
            atol=_ABSOLUTE_TOLERANCE,
        )
    )


def _readonly(values: ArrayLike) -> NDArray[np.float64]:
    result = np.array(values, dtype=np.float64, copy=True)
    result.setflags(write=False)
    return result


@dataclass(frozen=True, slots=True)
class JunctionFlowResult:
    """Immutable node flows and the active hard constraints.

    ``residual`` is total incoming flow minus total outgoing flow.  Constraint
    labels are deterministic and use ``incoming_demand[i]`` and
    ``outgoing_supply[j]``; a priority merge's single receiving constraint is
    named ``outgoing_supply[0]``.
    """

    incoming_flows: NDArray[np.float64]
    outgoing_flows: NDArray[np.float64]
    residual: float
    active_constraints: tuple[str, ...]

    def __post_init__(self) -> None:
        incoming = _nonnegative_vector(self.incoming_flows, name="incoming_flows")
        outgoing = _nonnegative_vector(self.outgoing_flows, name="outgoing_flows")
        residual = float(self.residual)
        if not np.isfinite(residual):
            raise ValueError("residual must be finite")
        constraints = tuple(self.active_constraints)
        if any(not isinstance(item, str) or not item for item in constraints):
            raise ValueError("active_constraints must contain non-empty strings")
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
    if not _close(ratio_sum, 1.0):
        raise ValueError(f"turning_ratios must sum to one; got {ratio_sum:.16g}")
    # Normalizing an accepted round-off-level deviation makes the subsequent
    # conservation identity exact up to one final floating-point summation.
    ratios = ratios / ratio_sum

    positive = ratios > 0.0
    receiving_limits = supplies[positive] / ratios[positive]
    total_flow = min(demand, float(np.min(receiving_limits)))
    outgoing = ratios * total_flow
    incoming = np.array([total_flow], dtype=np.float64)

    active: list[str] = []
    if _close(total_flow, demand):
        active.append("incoming_demand[0]")
    for index in np.flatnonzero(positive):
        if _close(float(outgoing[index]), float(supplies[index])):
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
    if total_demand <= supply:
        allocated[:] = demands
    elif supply > 0.0:
        remaining = np.ones(demands.size, dtype=bool)
        remaining_supply = supply
        while np.any(remaining):
            active_weight = float(np.sum(normalized_weights[remaining], dtype=np.float64))
            tentative = remaining_supply * (normalized_weights / active_weight)
            newly_demand_limited = remaining & (demands <= tentative)
            if not np.any(newly_demand_limited):
                allocated[remaining] = tentative[remaining]
                remaining_supply = 0.0
                break
            allocated[newly_demand_limited] = demands[newly_demand_limited]
            remaining_supply -= float(
                np.sum(demands[newly_demand_limited], dtype=np.float64)
            )
            if remaining_supply < 0.0 and abs(remaining_supply) <= _ABSOLUTE_TOLERANCE:
                remaining_supply = 0.0
            remaining[newly_demand_limited] = False

    total_flow = float(np.sum(allocated, dtype=np.float64))
    outgoing = np.array([total_flow], dtype=np.float64)
    active: list[str] = []
    for index, (flow, demand) in enumerate(zip(allocated, demands, strict=True)):
        if _close(float(flow), float(demand)):
            active.append(f"incoming_demand[{index}]")
    if _close(total_flow, supply):
        active.append("outgoing_supply[0]")
    residual = float(total_flow - outgoing[0])
    return JunctionFlowResult(
        incoming_flows=allocated,
        outgoing_flows=outgoing,
        residual=residual,
        active_constraints=tuple(active),
    )
