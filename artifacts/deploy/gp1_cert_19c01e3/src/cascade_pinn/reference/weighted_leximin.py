"""Independent weighted-leximin reference for a restricted full-FIFO node.

This module deliberately does not import or call the production junction
implementation.  It reduces fixed-turning, single-commodity node flow to the
compact feasible polytope

    0 <= q <= d,       beta.T @ q <= r,

and obtains the unique weighted-leximin allocation of ``q_i / p_i`` through a
hierarchy of global linear programs.  This is a different algorithmic family
from the production progressive-filling/event implementation.

The reference is engineering evidence for algorithmic cross-validation only.
It is not an independent-human replication, a scientific result, or a Gate
decision.  Partial FIFO, lane groups, multiple commodities, route choice, and
movement-conflict signal semantics are outside its contract.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import OptimizeResult, linprog


ORACLE_SOLVER_METHOD = "highs-ds"
HIGHS_PRIMAL_FEASIBILITY_TOLERANCE = 1.0e-10
HIGHS_DUAL_FEASIBILITY_TOLERANCE = 1.0e-10
ORACLE_LEVEL_RELAXATION = 1.0e-11
ORACLE_FORCED_FLOW_TOLERANCE = 5.0e-9
ORACLE_FREE_FLOW_TOLERANCE = 5.0e-8
ORACLE_COMPARISON_TOLERANCE = 5.0e-8
ORACLE_MIN_NORMALIZED_ACTIVE_PRIORITY = 1.0e-12

_SOLVER_OPTIONS = {
    "presolve": True,
    "primal_feasibility_tolerance": HIGHS_PRIMAL_FEASIBILITY_TOLERANCE,
    "dual_feasibility_tolerance": HIGHS_DUAL_FEASIBILITY_TOLERANCE,
}


def _contains_boolean(values: object) -> bool:
    try:
        objects = np.asarray(values, dtype=object)
    except (TypeError, ValueError):
        return isinstance(values, (bool, np.bool_))
    return any(isinstance(value, (bool, np.bool_)) for value in objects.flat)


def _vector(values: ArrayLike, *, name: str) -> NDArray[np.float64]:
    if _contains_boolean(values):
        raise TypeError(f"{name} must contain real values, not booleans")
    try:
        result = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a one-dimensional real array") from exc
    if result.ndim != 1 or result.size == 0:
        raise ValueError(f"{name} must be a non-empty one-dimensional array")
    if not np.all(np.isfinite(result)) or np.any(result < 0.0):
        raise ValueError(f"{name} must contain finite non-negative values")
    return result


def _matrix(
    values: ArrayLike,
    *,
    incoming_count: int,
    outgoing_count: int,
) -> NDArray[np.float64]:
    if _contains_boolean(values):
        raise TypeError("turning_ratios must contain real values, not booleans")
    try:
        result = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError("turning_ratios must be a two-dimensional real matrix") from exc
    expected = (incoming_count, outgoing_count)
    if result.shape != expected:
        raise ValueError(f"turning_ratios must have shape {expected}; got {result.shape}")
    if not np.all(np.isfinite(result)) or np.any(result < 0.0):
        raise ValueError("turning_ratios must contain finite non-negative values")
    row_sums = np.sum(result, axis=1, dtype=np.float64)
    if not np.allclose(row_sums, 1.0, rtol=1.0e-12, atol=1.0e-12):
        raise ValueError("each turning-ratio row must sum to one")
    return result / row_sums[:, None]


def _readonly(values: ArrayLike) -> NDArray[np.float64]:
    result = np.array(values, dtype=np.float64, copy=True)
    result.setflags(write=False)
    return result


def _solve_lp(
    objective: NDArray[np.float64],
    *,
    inequality_matrix: NDArray[np.float64],
    inequality_bounds: NDArray[np.float64],
    equality_matrix: NDArray[np.float64] | None,
    equality_bounds: NDArray[np.float64] | None,
    bounds: list[tuple[float, float | None]],
) -> OptimizeResult:
    result = linprog(
        objective,
        A_ub=inequality_matrix,
        b_ub=inequality_bounds,
        A_eq=equality_matrix,
        b_eq=equality_bounds,
        bounds=bounds,
        method=ORACLE_SOLVER_METHOD,
        options=_SOLVER_OPTIONS,
    )
    if not result.success:
        raise RuntimeError(
            "weighted-leximin reference LP failed: "
            f"status={result.status}, message={result.message}"
        )
    if not np.all(np.isfinite(result.x)):
        raise FloatingPointError("weighted-leximin reference LP returned non-finite values")
    return result


def _equalities(
    variable_count: int,
    fixed: dict[int, float],
) -> tuple[NDArray[np.float64] | None, NDArray[np.float64] | None]:
    if not fixed:
        return None, None
    matrix = np.zeros((len(fixed), variable_count), dtype=np.float64)
    values = np.empty(len(fixed), dtype=np.float64)
    for row, (index, value) in enumerate(sorted(fixed.items())):
        matrix[row, index] = 1.0
        values[row] = value
    return matrix, values


def _level_tolerance(level: float, coefficient: float) -> float:
    return coefficient * max(1.0, abs(level))


@dataclass(frozen=True, slots=True)
class WeightedLeximinOracleResult:
    """Immutable output and numerical certificate from the LP hierarchy."""

    movement_flows: NDArray[np.float64]
    incoming_flows: NDArray[np.float64]
    outgoing_flows: NDArray[np.float64]
    normalized_flow_scale: float
    level_values: tuple[float, ...]
    level_members: tuple[tuple[int, ...], ...]
    lp_solve_count: int
    max_normalized_primal_residual: float
    solver_method: str = ORACLE_SOLVER_METHOD
    independence_scope: str = "ALGORITHMIC_CODE_PATH_ONLY"
    independent_human_replication: bool = False

    def __post_init__(self) -> None:
        arrays = (self.movement_flows, self.incoming_flows, self.outgoing_flows)
        if any(_contains_boolean(values) for values in arrays):
            raise TypeError("oracle flow arrays must not contain booleans")
        movement = np.asarray(self.movement_flows, dtype=np.float64)
        incoming = np.asarray(self.incoming_flows, dtype=np.float64)
        outgoing = np.asarray(self.outgoing_flows, dtype=np.float64)
        if movement.ndim != 2 or not all(size > 0 for size in movement.shape):
            raise ValueError("movement_flows must be a non-empty matrix")
        if incoming.shape != (movement.shape[0],):
            raise ValueError("incoming_flows shape is inconsistent")
        if outgoing.shape != (movement.shape[1],):
            raise ValueError("outgoing_flows shape is inconsistent")
        converted = (movement, incoming, outgoing)
        if any(not np.all(np.isfinite(values)) for values in converted):
            raise ValueError("oracle flow arrays must be finite")
        if any(np.any(values < 0.0) for values in converted):
            raise ValueError("oracle flow arrays must be non-negative")
        if isinstance(self.normalized_flow_scale, (bool, np.bool_)):
            raise TypeError("normalized_flow_scale must not be boolean")
        flow_scale = float(self.normalized_flow_scale)
        if not np.isfinite(flow_scale) or flow_scale < 0.0:
            raise ValueError("normalized_flow_scale must be finite and non-negative")
        levels = tuple(float(level) for level in self.level_values)
        if any(not np.isfinite(level) or level < 0.0 for level in levels):
            raise ValueError("level_values must be finite and non-negative")
        members = tuple(
            tuple(int(index) for index in level) for level in self.level_members
        )
        flattened = [index for level in members for index in level]
        if (
            len(levels) != len(members)
            or len(flattened) != len(set(flattened))
            or any(index < 0 or index >= movement.shape[0] for index in flattened)
        ):
            raise ValueError("level_members must be unique valid input indices")
        if isinstance(self.lp_solve_count, (bool, np.bool_)) or not isinstance(
            self.lp_solve_count, (int, np.integer)
        ):
            raise TypeError("lp_solve_count must be an integer")
        solve_count = int(self.lp_solve_count)
        if solve_count < 0:
            raise ValueError("lp_solve_count must be non-negative")
        primal_residual = float(self.max_normalized_primal_residual)
        if not np.isfinite(primal_residual) or primal_residual < 0.0:
            raise ValueError(
                "max_normalized_primal_residual must be finite and non-negative"
            )
        object.__setattr__(self, "movement_flows", _readonly(movement))
        object.__setattr__(self, "incoming_flows", _readonly(incoming))
        object.__setattr__(self, "outgoing_flows", _readonly(outgoing))
        object.__setattr__(self, "normalized_flow_scale", flow_scale)
        object.__setattr__(self, "level_values", levels)
        object.__setattr__(self, "level_members", members)
        object.__setattr__(self, "lp_solve_count", solve_count)
        object.__setattr__(self, "max_normalized_primal_residual", primal_residual)


def weighted_leximin_full_fifo_oracle(
    incoming_demands: ArrayLike,
    turning_ratios: ArrayLike,
    priorities: ArrayLike,
    outgoing_supplies: ArrayLike,
) -> WeightedLeximinOracleResult:
    """Solve the restricted full-FIFO node through hierarchical global LPs.

    At each level, the primary LP maximizes the minimum unresolved ratio
    ``q_i / p_i``.  Auxiliary range LPs then identify coordinates that are
    forced to remain at that level in every primary optimum.  Those coordinates
    are fixed before the next level is optimized.  A grey numerical range is
    rejected instead of being silently classified as a tie.
    """

    demands = _vector(incoming_demands, name="incoming_demands")
    supplies = _vector(outgoing_supplies, name="outgoing_supplies")
    weights = _vector(priorities, name="priorities")
    if weights.shape != demands.shape:
        raise ValueError("priorities and incoming_demands must have identical shape")
    if np.any(weights <= 0.0):
        raise ValueError("priorities must be strictly positive")
    ratios = _matrix(
        turning_ratios,
        incoming_count=demands.size,
        outgoing_count=supplies.size,
    )
    if not np.isfinite(np.sum(demands, dtype=np.float64)):
        raise ValueError("sum of incoming_demands must be finite")
    if not np.isfinite(np.sum(supplies, dtype=np.float64)):
        raise ValueError("sum of outgoing_supplies must be finite")

    possible_output_flows = ratios.T @ demands
    effective_supplies = np.minimum(supplies, possible_output_flows)
    flow_scale = float(max(np.max(demands), np.max(effective_supplies)))
    if flow_scale == 0.0:
        movement = np.zeros(ratios.shape, dtype=np.float64)
        return WeightedLeximinOracleResult(
            movement_flows=movement,
            incoming_flows=np.zeros_like(demands),
            outgoing_flows=np.zeros_like(supplies),
            normalized_flow_scale=0.0,
            level_values=(),
            level_members=(),
            lp_solve_count=0,
            max_normalized_primal_residual=0.0,
        )

    normalized_demands = demands / flow_scale
    normalized_supplies = effective_supplies / flow_scale
    active = [int(index) for index in np.flatnonzero(demands > 0.0)]
    active_weight_scale = float(np.max(weights[active]))
    normalized_weights = np.ones(weights.shape, dtype=np.float64)
    normalized_weights[active] = weights[active] / active_weight_scale
    minimum_active_weight = float(np.min(normalized_weights[active]))
    if minimum_active_weight < ORACLE_MIN_NORMALIZED_ACTIVE_PRIORITY:
        raise ValueError(
            "active priority dynamic range exceeds the frozen LP-oracle contract"
        )

    incoming_count = demands.size
    output_matrix = ratios.T.astype(np.float64, copy=True)
    fixed: dict[int, float] = {
        int(index): 0.0 for index in np.flatnonzero(demands == 0.0)
    }
    levels: list[float] = []
    level_members: list[tuple[int, ...]] = []
    solve_count = 0

    while active:
        objective = np.zeros(incoming_count + 1, dtype=np.float64)
        objective[-1] = -1.0
        primary_matrix = np.zeros(
            (supplies.size + len(active), incoming_count + 1),
            dtype=np.float64,
        )
        primary_matrix[: supplies.size, :incoming_count] = output_matrix
        for row, index in enumerate(active, start=supplies.size):
            primary_matrix[row, index] = -1.0
            primary_matrix[row, -1] = normalized_weights[index]
        primary_bounds = np.concatenate(
            [normalized_supplies, np.zeros(len(active), dtype=np.float64)]
        )
        fixed_matrix, fixed_values = _equalities(incoming_count + 1, fixed)
        bounds = [
            (0.0, float(normalized_demands[index]))
            for index in range(incoming_count)
        ]
        bounds.append((0.0, None))
        primary = _solve_lp(
            objective,
            inequality_matrix=primary_matrix,
            inequality_bounds=primary_bounds,
            equality_matrix=fixed_matrix,
            equality_bounds=fixed_values,
            bounds=bounds,
        )
        solve_count += 1
        level = float(primary.x[-1])
        relaxation = _level_tolerance(level, ORACLE_LEVEL_RELAXATION)
        lower_level = max(0.0, level - relaxation)

        secondary_equalities, secondary_values = _equalities(incoming_count, fixed)
        secondary_bounds = [
            (0.0, float(normalized_demands[index]))
            for index in range(incoming_count)
        ]
        for index in active:
            lower = normalized_weights[index] * lower_level
            upper = secondary_bounds[index][1]
            secondary_bounds[index] = (min(lower, upper), upper)

        forced: list[int] = []
        grey: list[tuple[int, float]] = []
        for index in active:
            range_objective = np.zeros(incoming_count, dtype=np.float64)
            range_objective[index] = -1.0
            maximum = _solve_lp(
                range_objective,
                inequality_matrix=output_matrix,
                inequality_bounds=normalized_supplies,
                equality_matrix=secondary_equalities,
                equality_bounds=secondary_values,
                bounds=secondary_bounds,
            )
            solve_count += 1
            level_flow = float(normalized_weights[index] * level)
            gap = max(0.0, float(maximum.x[index]) - level_flow)
            if gap <= ORACLE_FORCED_FLOW_TOLERANCE:
                forced.append(index)
            elif gap < ORACLE_FREE_FLOW_TOLERANCE:
                grey.append((index, gap))
        if grey:
            details = ", ".join(f"{index}:{gap:.3e}" for index, gap in grey)
            raise FloatingPointError(
                "weighted-leximin forced-set normalized-flow classification "
                f"is numerically indeterminate ({details})"
            )
        if not forced:
            raise FloatingPointError(
                "weighted-leximin hierarchy found no coordinate forced at its level"
            )

        members = tuple(sorted(forced))
        for index in members:
            fixed[index] = min(
                float(normalized_demands[index]),
                max(0.0, float(normalized_weights[index] * level)),
            )
        levels.append(level)
        level_members.append(members)
        active = [index for index in active if index not in forced]

    normalized_flows = np.array(
        [fixed[index] for index in range(incoming_count)],
        dtype=np.float64,
    )
    normalized_outgoing = ratios.T @ normalized_flows
    upper_demand_residual = float(
        np.max(np.maximum(normalized_flows - normalized_demands, 0.0))
    )
    lower_flow_residual = float(np.max(np.maximum(-normalized_flows, 0.0)))
    supply_residual = float(
        np.max(np.maximum(normalized_outgoing - normalized_supplies, 0.0))
    )
    max_primal_residual = max(
        upper_demand_residual,
        lower_flow_residual,
        supply_residual,
    )
    if max_primal_residual > ORACLE_COMPARISON_TOLERANCE:
        raise FloatingPointError(
            "weighted-leximin reference exceeded its normalized primal tolerance"
        )

    incoming_flows = normalized_flows * flow_scale
    movement_flows = incoming_flows[:, None] * ratios
    outgoing_flows = np.sum(movement_flows, axis=0, dtype=np.float64)
    return WeightedLeximinOracleResult(
        movement_flows=movement_flows,
        incoming_flows=incoming_flows,
        outgoing_flows=outgoing_flows,
        normalized_flow_scale=flow_scale,
        level_values=tuple(levels),
        level_members=tuple(level_members),
        lp_solve_count=solve_count,
        max_normalized_primal_residual=max_primal_residual,
    )
