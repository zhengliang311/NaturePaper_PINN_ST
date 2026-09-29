"""Independent cumulative-curve LTM for one fixed merge--diverge network.

The five links are ordered as ``SOURCE_A``, ``SOURCE_B``, ``TRUNK``,
``PRIMARY_EXIT``, and ``BYPASS_EXIT``.  Two empty source links feed an
equal-priority merge, the trunk feeds a full-FIFO diverge with fixed turning
fractions ``(0.75, 0.25)``, and the final two links discharge to independently
supplied sinks.  Unadmitted source demand is recorded as rejected mass and is
not queued or offered again.  This module deliberately does not import the
project's CTM or node solvers.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray


LINK_IDS = ("SOURCE_A", "SOURCE_B", "TRUNK", "PRIMARY_EXIT", "BYPASS_EXIT")
SOURCE_LINK_IDS = LINK_IDS[:2]
SINK_LINK_IDS = LINK_IDS[3:]
DIVERGE_TURNING_RATIOS = (0.75, 0.25)


@dataclass(frozen=True, slots=True)
class EmptyMergeDivergeLTMResult:
    """Cumulative curves and mass accounting for the fixed five-link LTM."""

    times_seconds: NDArray[np.float64]
    cumulative_entries: NDArray[np.float64]
    cumulative_exits: NDArray[np.float64]
    source_request_mass: NDArray[np.float64]
    source_admission_mass: NDArray[np.float64]
    source_rejected_mass: NDArray[np.float64]
    sink_discharge_mass: NDArray[np.float64]
    link_sending_mass: NDArray[np.float64]
    link_receiving_mass: NDArray[np.float64]
    merge_phase_permitted_mass: NDArray[np.float64]
    merge_incoming_mass: NDArray[np.float64]
    diverge_outgoing_mass: NDArray[np.float64]
    link_vehicle_storage: NDArray[np.float64]
    total_link_vehicle_storage: NDArray[np.float64]
    ledger_residual: NDArray[np.float64]
    capacity_vehicles_per_second: float
    link_storage_vehicles: NDArray[np.float64]
    free_flow_lag_steps: NDArray[np.int64]
    backward_wave_lag_steps: NDArray[np.int64]
    solver_steps: int
    ltm_link_steps: int
    ltm_node_steps: int
    ltm_boundary_steps: int
    sending_and_receiving_evaluations: int


def triangular_capacity(
    free_flow_speed_mps: float,
    congestion_wave_speed_mps: float,
    jam_density_vehicles_per_m: float,
) -> float:
    """Return triangular-fundamental-diagram capacity in vehicles per second."""

    v = float(free_flow_speed_mps)
    w = float(congestion_wave_speed_mps)
    jam = float(jam_density_vehicles_per_m)
    if not all(np.isfinite(value) and value > 0.0 for value in (v, w, jam)):
        raise ValueError("fundamental-diagram parameters must be finite and positive")
    return v * w * jam / (v + w)


def _integer_lags(
    lengths_m: NDArray[np.float64],
    *,
    speed_mps: float,
    dt_seconds: float,
    name: str,
) -> NDArray[np.int64]:
    raw = lengths_m / (speed_mps * dt_seconds)
    rounded = np.rint(raw).astype(np.int64)
    if np.any(rounded <= 0) or not np.allclose(raw, rounded, rtol=0.0, atol=1e-10):
        raise ValueError(f"{name} travel times must be positive integer multiples of dt")
    return rounded


def _sending_mass(
    cumulative_entries: NDArray[np.float64],
    cumulative_exits: NDArray[np.float64],
    *,
    step: int,
    free_flow_lag_steps: int,
    step_capacity_vehicles: float,
) -> float:
    entry_index = step + 1 - free_flow_lag_steps
    eligible_entries = cumulative_entries[entry_index] if entry_index >= 0 else 0.0
    return max(
        0.0,
        min(step_capacity_vehicles, eligible_entries - cumulative_exits[step]),
    )


def _receiving_mass(
    cumulative_entries: NDArray[np.float64],
    cumulative_exits: NDArray[np.float64],
    *,
    step: int,
    backward_wave_lag_steps: int,
    step_capacity_vehicles: float,
    link_storage_vehicles: float,
) -> float:
    exit_index = step + 1 - backward_wave_lag_steps
    released_exits = cumulative_exits[exit_index] if exit_index >= 0 else 0.0
    return max(
        0.0,
        min(
            step_capacity_vehicles,
            released_exits + link_storage_vehicles - cumulative_entries[step],
        ),
    )


def _equal_priority_merge_mass(
    incoming_demands: NDArray[np.float64],
    outgoing_supply: float,
) -> NDArray[np.float64]:
    """Allocate one outgoing supply to two equal-priority incoming links."""

    first = float(incoming_demands[0])
    second = float(incoming_demands[1])
    supply = float(outgoing_supply)
    if first + second <= supply:
        return np.array([first, second], dtype=np.float64)

    equal_share = 0.5 * supply
    if first <= equal_share:
        return np.array([first, min(second, supply - first)], dtype=np.float64)
    if second <= equal_share:
        return np.array([min(first, supply - second), second], dtype=np.float64)
    return np.array([equal_share, equal_share], dtype=np.float64)


def _full_fifo_diverge_mass(
    incoming_demand: float,
    outgoing_supplies: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Apply the fixed 0.75/0.25 full-FIFO diverge in vehicle mass."""

    primary_ratio, bypass_ratio = DIVERGE_TURNING_RATIOS
    total = min(
        float(incoming_demand),
        float(outgoing_supplies[0]) / primary_ratio,
        float(outgoing_supplies[1]) / bypass_ratio,
    )
    return np.array(
        [primary_ratio * total, bypass_ratio * total],
        dtype=np.float64,
    )


def _stepwise_rates(
    values: ArrayLike,
    *,
    steps: int,
    name: str,
) -> NDArray[np.float64]:
    rates = np.asarray(values, dtype=np.float64)
    if (
        rates.shape != (steps, 2)
        or not np.all(np.isfinite(rates))
        or np.any(rates < 0.0)
    ):
        raise ValueError(f"{name} must have shape ({steps}, 2) and be nonnegative")
    return rates


def run_empty_merge_diverge_ltm(
    *,
    link_lengths_m: ArrayLike,
    free_flow_speed_mps: float,
    congestion_wave_speed_mps: float,
    jam_density_vehicles_per_m: float,
    dt_seconds: float,
    steps: int,
    source_demand_rates_vehicles_per_second: ArrayLike,
    sink_supply_rates_vehicles_per_second: ArrayLike,
    merge_movement_factors_by_step: ArrayLike | None = None,
) -> EmptyMergeDivergeLTMResult:
    """Run the fixed empty-initial-condition merge--diverge LTM.

    Step ``n`` is ``[n*dt, (n+1)*dt)``.  The two source-demand columns follow
    ``SOURCE_A, SOURCE_B``; sink columns follow ``PRIMARY_EXIT, BYPASS_EXIT``.
    Demand not admitted during its own interval is rejected and is not offered
    in a later interval.  Sink supplies are explicit stepwise boundary inputs
    rather than node-capacity factors.
    """

    lengths = np.asarray(link_lengths_m, dtype=np.float64)
    if (
        lengths.shape != (5,)
        or not np.all(np.isfinite(lengths))
        or np.any(lengths <= 0.0)
    ):
        raise ValueError("link_lengths_m must contain five finite positive lengths")
    if isinstance(steps, bool) or not isinstance(steps, (int, np.integer)) or steps <= 0:
        raise ValueError("steps must be a positive integer")
    steps = int(steps)
    dt = float(dt_seconds)
    if not np.isfinite(dt) or dt <= 0.0:
        raise ValueError("dt_seconds must be finite and positive")

    capacity = triangular_capacity(
        free_flow_speed_mps,
        congestion_wave_speed_mps,
        jam_density_vehicles_per_m,
    )
    demands = _stepwise_rates(
        source_demand_rates_vehicles_per_second,
        steps=steps,
        name="source_demand_rates_vehicles_per_second",
    )
    sink_supplies = _stepwise_rates(
        sink_supply_rates_vehicles_per_second,
        steps=steps,
        name="sink_supply_rates_vehicles_per_second",
    )
    if merge_movement_factors_by_step is None:
        merge_factors = np.ones((steps, 2), dtype=np.float64)
    else:
        merge_factors = _stepwise_rates(
            merge_movement_factors_by_step,
            steps=steps,
            name="merge_movement_factors_by_step",
        )
        if np.any(merge_factors > 1.0):
            raise ValueError("merge_movement_factors_by_step must lie in [0, 1]")

    free_lags = _integer_lags(
        lengths,
        speed_mps=float(free_flow_speed_mps),
        dt_seconds=dt,
        name="free-flow",
    )
    backward_lags = _integer_lags(
        lengths,
        speed_mps=float(congestion_wave_speed_mps),
        dt_seconds=dt,
        name="backward-wave",
    )
    storages = lengths * float(jam_density_vehicles_per_m)
    step_capacity = capacity * dt

    entries = np.zeros((steps + 1, 5), dtype=np.float64)
    exits = np.zeros_like(entries)
    request_mass = demands * dt
    source_admission = np.zeros((steps, 2), dtype=np.float64)
    source_rejected = np.zeros((steps, 2), dtype=np.float64)
    sink_discharge = np.zeros((steps, 2), dtype=np.float64)
    sending_history = np.zeros((steps, 5), dtype=np.float64)
    receiving_history = np.zeros((steps, 5), dtype=np.float64)
    merge_permitted = np.zeros((steps, 2), dtype=np.float64)
    merge_flows = np.zeros((steps, 2), dtype=np.float64)
    diverge_flows = np.zeros((steps, 2), dtype=np.float64)

    for step in range(steps):
        sending = np.zeros(5, dtype=np.float64)
        receiving = np.zeros(5, dtype=np.float64)
        for link in range(5):
            sending[link] = _sending_mass(
                entries[:, link],
                exits[:, link],
                step=step,
                free_flow_lag_steps=int(free_lags[link]),
                step_capacity_vehicles=step_capacity,
            )
            receiving[link] = _receiving_mass(
                entries[:, link],
                exits[:, link],
                step=step,
                backward_wave_lag_steps=int(backward_lags[link]),
                step_capacity_vehicles=step_capacity,
                link_storage_vehicles=float(storages[link]),
            )
        sending_history[step] = sending
        receiving_history[step] = receiving

        source_admission[step] = np.minimum(
            request_mass[step],
            receiving[:2],
        )
        source_rejected[step] = request_mass[step] - source_admission[step]

        merge_permitted[step] = np.minimum(
            sending[:2], merge_factors[step] * step_capacity
        )
        merge_flows[step] = _equal_priority_merge_mass(
            merge_permitted[step],
            float(receiving[2]),
        )
        diverge_flows[step] = _full_fifo_diverge_mass(
            float(sending[2]),
            receiving[3:],
        )
        sink_discharge[step] = np.minimum(
            sending[3:],
            sink_supplies[step] * dt,
        )

        entries[step + 1] = entries[step]
        exits[step + 1] = exits[step]
        entries[step + 1, :2] += source_admission[step]
        exits[step + 1, :2] += merge_flows[step]
        entries[step + 1, 2] += float(np.sum(merge_flows[step]))
        exits[step + 1, 2] += float(np.sum(diverge_flows[step]))
        entries[step + 1, 3:] += diverge_flows[step]
        exits[step + 1, 3:] += sink_discharge[step]

    link_vehicles = entries - exits
    total_link_vehicles = np.sum(link_vehicles, axis=1, dtype=np.float64)
    cumulative_admissions = np.concatenate(
        ([0.0], np.cumsum(np.sum(source_admission, axis=1, dtype=np.float64)))
    )
    cumulative_discharges = np.concatenate(
        ([0.0], np.cumsum(np.sum(sink_discharge, axis=1, dtype=np.float64)))
    )
    ledger = total_link_vehicles - cumulative_admissions + cumulative_discharges

    return EmptyMergeDivergeLTMResult(
        times_seconds=dt * np.arange(steps + 1, dtype=np.float64),
        cumulative_entries=entries,
        cumulative_exits=exits,
        source_request_mass=request_mass,
        source_admission_mass=source_admission,
        source_rejected_mass=source_rejected,
        sink_discharge_mass=sink_discharge,
        link_sending_mass=sending_history,
        link_receiving_mass=receiving_history,
        merge_phase_permitted_mass=merge_permitted,
        merge_incoming_mass=merge_flows,
        diverge_outgoing_mass=diverge_flows,
        link_vehicle_storage=link_vehicles,
        total_link_vehicle_storage=total_link_vehicles,
        ledger_residual=ledger,
        capacity_vehicles_per_second=capacity,
        link_storage_vehicles=storages,
        free_flow_lag_steps=free_lags,
        backward_wave_lag_steps=backward_lags,
        solver_steps=steps,
        ltm_link_steps=5 * steps,
        ltm_node_steps=2 * steps,
        ltm_boundary_steps=4 * steps,
        sending_and_receiving_evaluations=10 * steps,
    )


__all__ = [
    "DIVERGE_TURNING_RATIOS",
    "EmptyMergeDivergeLTMResult",
    "LINK_IDS",
    "SINK_LINK_IDS",
    "SOURCE_LINK_IDS",
    "run_empty_merge_diverge_ltm",
    "triangular_capacity",
]
