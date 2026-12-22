"""Independent cumulative-curve LTM for an empty serial road corridor.

This reference deliberately does not import the project's CTM, fundamental-
diagram, junction, incident, or replay modules.  It implements only the fixed
empty-initial-condition serial-link problem used by the physical 90-minute
development slice.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray


@dataclass(frozen=True, slots=True)
class EmptySerialLTMResult:
    """Cumulative boundary curves and vehicle counts for one serial LTM run."""

    times_seconds: NDArray[np.float64]
    cumulative_entries: NDArray[np.float64]
    cumulative_exits: NDArray[np.float64]
    source_admission_mass: NDArray[np.float64]
    sink_discharge_mass: NDArray[np.float64]
    internal_transfer_mass: NDArray[np.float64]
    link_vehicle_storage: NDArray[np.float64]
    total_vehicle_storage: NDArray[np.float64]
    ledger_residual: NDArray[np.float64]
    capacity_vehicles_per_second: float
    link_storage_vehicles: NDArray[np.float64]
    free_flow_lag_steps: NDArray[np.int64]
    backward_wave_lag_steps: NDArray[np.int64]


def triangular_capacity(
    free_flow_speed_mps: float,
    congestion_wave_speed_mps: float,
    jam_density_vehicles_per_m: float,
) -> float:
    """Return the triangular-diagram capacity in vehicles per second."""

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


def _one_to_one_transfer_mass(
    sending_mass: float,
    receiving_mass: float,
    *,
    capacity_factor: float,
    step_capacity_vehicles: float,
) -> float:
    return min(
        sending_mass,
        receiving_mass,
        capacity_factor * step_capacity_vehicles,
    )


def run_empty_serial_ltm(
    *,
    link_lengths_m: ArrayLike,
    free_flow_speed_mps: float,
    congestion_wave_speed_mps: float,
    jam_density_vehicles_per_m: float,
    dt_seconds: float,
    steps: int,
    source_demand_vehicles_per_second: float,
    sink_supply_vehicles_per_second: float,
    internal_capacity_factors: ArrayLike,
) -> EmptySerialLTMResult:
    """Run a discrete cumulative-curve LTM from empty link initial conditions.

    Step ``n`` is the interval ``[n*dt, (n+1)*dt)``.  An entry interval first
    becomes sendable after its integer free-flow lag.  Space released at a
    downstream boundary first becomes receivable after the integer backward-
    wave lag.  Each internal capacity factor constrains its node transfer once.
    """

    lengths = np.asarray(link_lengths_m, dtype=np.float64)
    if (
        lengths.ndim != 1
        or lengths.size == 0
        or not np.all(np.isfinite(lengths))
        or np.any(lengths <= 0.0)
    ):
        raise ValueError("link_lengths_m must be a nonempty positive vector")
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
    source_demand = float(source_demand_vehicles_per_second)
    sink_supply = float(sink_supply_vehicles_per_second)
    if not all(
        np.isfinite(value) and value >= 0.0 for value in (source_demand, sink_supply)
    ):
        raise ValueError("source demand and sink supply must be finite and nonnegative")

    factors = np.asarray(internal_capacity_factors, dtype=np.float64)
    expected_factor_shape = (steps, max(0, lengths.size - 1))
    if (
        factors.shape != expected_factor_shape
        or not np.all(np.isfinite(factors))
        or np.any(factors < 0.0)
        or np.any(factors > 1.0)
    ):
        raise ValueError(
            "internal_capacity_factors must have shape "
            f"{expected_factor_shape} with values in [0, 1]"
        )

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
    link_count = int(lengths.size)
    step_capacity = capacity * dt

    entries = np.zeros((steps + 1, link_count), dtype=np.float64)
    exits = np.zeros_like(entries)
    source_admission = np.zeros(steps, dtype=np.float64)
    sink_discharge = np.zeros(steps, dtype=np.float64)
    internal_transfers = np.zeros((steps, max(0, link_count - 1)), dtype=np.float64)

    for step in range(steps):
        sending = np.zeros(link_count, dtype=np.float64)
        receiving = np.zeros(link_count, dtype=np.float64)
        for link in range(link_count):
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

        source_admission[step] = min(source_demand * dt, receiving[0])
        sink_discharge[step] = min(sending[-1], sink_supply * dt)
        if link_count > 1:
            for node in range(link_count - 1):
                internal_transfers[step, node] = _one_to_one_transfer_mass(
                    float(sending[node]),
                    float(receiving[node + 1]),
                    capacity_factor=float(factors[step, node]),
                    step_capacity_vehicles=step_capacity,
                )

        entries[step + 1] = entries[step]
        exits[step + 1] = exits[step]
        entries[step + 1, 0] += source_admission[step]
        exits[step + 1, -1] += sink_discharge[step]
        if link_count > 1:
            exits[step + 1, :-1] += internal_transfers[step]
            entries[step + 1, 1:] += internal_transfers[step]

    link_vehicles = entries - exits
    total_vehicles = np.sum(link_vehicles, axis=1, dtype=np.float64)
    ledger_residual = total_vehicles - entries[:, 0] + exits[:, -1]
    return EmptySerialLTMResult(
        times_seconds=dt * np.arange(steps + 1, dtype=np.float64),
        cumulative_entries=entries,
        cumulative_exits=exits,
        source_admission_mass=source_admission,
        sink_discharge_mass=sink_discharge,
        internal_transfer_mass=internal_transfers,
        link_vehicle_storage=link_vehicles,
        total_vehicle_storage=total_vehicles,
        ledger_residual=ledger_residual,
        capacity_vehicles_per_second=capacity,
        link_storage_vehicles=storages,
        free_flow_lag_steps=free_lags,
        backward_wave_lag_steps=backward_lags,
    )
