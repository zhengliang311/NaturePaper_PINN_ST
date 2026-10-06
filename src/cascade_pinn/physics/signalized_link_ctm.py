"""Cell-density Godunov scheme for the fixed signalized road-link comparison."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np


@dataclass(frozen=True)
class CTMParameters:
    length_m: float
    v: float
    w: float
    jam_density: float
    capacity: float
    demand_rate: float


def godunov_step(density: np.ndarray, parameters: CTMParameters, dx: float,
                 dt: float, demand_rate: float,
                 offered_service_rate: float) -> tuple[np.ndarray, np.ndarray]:
    """Return cell densities and rates at all n+1 interfaces without clipping."""
    demand = np.minimum(parameters.v * density, parameters.capacity)
    supply = np.minimum(parameters.w * (parameters.jam_density - density),
                        parameters.capacity)
    flux = np.empty(density.size + 1, dtype=np.float64)
    flux[0] = min(demand_rate, supply[0])
    flux[1:-1] = np.minimum(demand[:-1], supply[1:])
    flux[-1] = min(demand[-1], offered_service_rate)
    return density + (dt / dx) * (flux[:-1] - flux[1:]), flux


def _factor_integral(start: float, end: float, arm_id: str) -> float:
    if arm_id == "NO_EVENT":
        return end - start
    if arm_id != "EVENT_RECOVERY":
        raise ValueError("unknown fixed comparison arm")
    result = 0.0
    points = [start] + [t for t in (1200.0, 2100.0, 2700.0)
                        if start < t < end] + [end]
    for a, b in zip(points, points[1:]):
        if a < 1200.0 or a >= 2700.0:
            result += b - a
        elif a < 2100.0:
            result += 0.25 * (b - a)
        else:
            # Analytic integral of the linear recovery, not left-endpoint sampling.
            result += (0.25 * (b - a)
                       + (0.75 / 1200.0) * ((b - 2100.0)**2 - (a - 2100.0)**2))
    return result


def exact_service_average(t0: float, t1: float, capacity: float,
                          arm_id: str) -> float:
    """Analytically integrate permission and supply factor over [t0,t1]."""
    if t0 < 0.0 or t1 <= t0:
        raise ValueError("service interval must have positive duration")
    integral = 0.0
    cycle = math.floor(t0 / 60.0)
    while cycle * 60.0 < t1:
        a = max(t0, cycle * 60.0)
        b = min(t1, cycle * 60.0 + 26.0)
        if a < b:
            integral += _factor_integral(a, b, arm_id)
        cycle += 1
    return capacity * integral / (t1 - t0)


class StoppedCTM(RuntimeError):
    pass


@dataclass
class ArmBudget:
    maximum_wall_seconds: float
    maximum_peak_rss_mib: float
    peak_rss_kib: Callable[[], float]
    started: float = field(default_factory=time.monotonic)

    def check(self) -> None:
        if self.elapsed_seconds > self.maximum_wall_seconds:
            raise StoppedCTM("shared arm wall-clock budget exhausted")
        if self.peak_rss_kib() > self.maximum_peak_rss_mib * 1024.0:
            raise StoppedCTM("shared arm peak-RSS budget exhausted")

    @property
    def elapsed_seconds(self) -> float:
        return time.monotonic() - self.started


@dataclass
class GridResult:
    arrays: dict[str, np.ndarray]
    complete: bool
    status: str
    error: str | None
    diagnostics: dict[str, float | int | bool]
    physical_checks: dict[str, bool]


def run_grid(parameters: CTMParameters, arm_id: str, dx: float, dt: float,
             horizon: float, snapshot_times: np.ndarray, budget: ArmBudget,
             physical_tolerance: float) -> GridResult:
    """Evolve one grid; the caller shares one budget across all grids of an arm."""
    count = int(round(parameters.length_m / dx))
    steps = int(round(horizon / dt))
    if (not math.isclose(count * dx, parameters.length_m, abs_tol=1e-12)
            or not math.isclose(steps * dt, horizon, abs_tol=1e-12)
            or max(parameters.v, parameters.w) * dt / dx > 1.0):
        raise ValueError("grid must tile the fixed link/horizon and satisfy CFL")
    times = np.arange(steps + 1, dtype=np.float64) * dt
    snapshot_indices = {int(round(t / dt)) for t in snapshot_times}
    if any(abs(i * dt - float(t)) > 1e-12 for i, t in
           zip(sorted(snapshot_indices), sorted(set(snapshot_times)))):
        raise ValueError("density snapshot times must align with the grid")
    density = np.zeros(count, dtype=np.float64)
    cumulative = {name: np.zeros(steps + 1, dtype=np.float64) for name in
                  ("entered_veh", "exited_veh", "unadmitted_veh", "offered_service_veh",
                   "unused_service_veh", "inventory_veh")}
    rates = {name: np.zeros(steps, dtype=np.float64) for name in
             ("entrance_flux_veh_per_s", "exit_flux_veh_per_s", "offered_service_rate_veh_per_s")}
    compensation = {name: 0.0 for name in
                    ("entered_veh", "exited_veh", "unadmitted_veh", "offered_service_veh")}
    snapshots, captured = [], []
    if 0 in snapshot_indices:
        snapshots.append(density.copy())
        captured.append(0.0)
    diagnostics: dict[str, float | int | bool] = {
        "maximum_conservation_error_veh": 0.0, "minimum_density_veh_per_m": 0.0,
        "maximum_density_veh_per_m": 0.0, "maximum_flux_veh_per_s": 0.0,
        "maximum_exit_service_excess_veh_per_s": 0.0,
        "red_interval_exit_count": 0, "nonfinite_state_seen": False,
    }
    done, error = 0, None
    try:
        budget.check()
        for step in range(steps):
            budget.check()
            service = exact_service_average(times[step], times[step + 1],
                                             parameters.capacity, arm_id)
            density, flux = godunov_step(density, parameters, dx, dt,
                                          parameters.demand_rate, service)
            done = step + 1
            rates["entrance_flux_veh_per_s"][step] = flux[0]
            rates["exit_flux_veh_per_s"][step] = flux[-1]
            rates["offered_service_rate_veh_per_s"][step] = service
            for name, increment in (("entered_veh", dt * flux[0]),
                                    ("exited_veh", dt * flux[-1]),
                                    ("unadmitted_veh", dt * (parameters.demand_rate - flux[0])),
                                    ("offered_service_veh", dt * service)):
                corrected = increment - compensation[name]
                cumulative[name][done] = cumulative[name][step] + corrected
                compensation[name] = (cumulative[name][done] - cumulative[name][step]) - corrected
            cumulative["unused_service_veh"][done] = (cumulative["offered_service_veh"][done]
                                                       - cumulative["exited_veh"][done])
            inventory = dx * float(np.sum(density))
            cumulative["inventory_veh"][done] = inventory
            finite = bool(np.all(np.isfinite(density)) and np.all(np.isfinite(flux)))
            if not finite:
                diagnostics["nonfinite_state_seen"] = True
                # Preserve the actual nonfinite cell state before terminating.
                snapshots.append(density.copy())
                captured.append(times[done])
                raise StoppedCTM("nonfinite cell density or interface flux")
            residual = float(abs(inventory - (cumulative["entered_veh"][done] - cumulative["exited_veh"][done])))
            diagnostics["maximum_conservation_error_veh"] = max(diagnostics["maximum_conservation_error_veh"], residual)
            diagnostics["minimum_density_veh_per_m"] = min(diagnostics["minimum_density_veh_per_m"], float(np.min(density)))
            diagnostics["maximum_density_veh_per_m"] = max(diagnostics["maximum_density_veh_per_m"], float(np.max(density)))
            diagnostics["maximum_flux_veh_per_s"] = max(diagnostics["maximum_flux_veh_per_s"], float(np.max(flux)))
            diagnostics["maximum_exit_service_excess_veh_per_s"] = max(diagnostics["maximum_exit_service_excess_veh_per_s"], float(flux[-1] - service))
            if service == 0.0 and flux[-1] != 0.0:
                diagnostics["red_interval_exit_count"] += 1
            if done in snapshot_indices:
                snapshots.append(density.copy())
                captured.append(times[done])
            if (residual > physical_tolerance
                    or diagnostics["minimum_density_veh_per_m"] < -physical_tolerance
                    or diagnostics["maximum_density_veh_per_m"] > parameters.jam_density + physical_tolerance
                    or diagnostics["maximum_flux_veh_per_s"] > parameters.capacity + physical_tolerance
                    or diagnostics["maximum_exit_service_excess_veh_per_s"] > physical_tolerance
                    or diagnostics["red_interval_exit_count"]):
                raise StoppedCTM("cell conservation, density, capacity or phase condition failed")
        budget.check()
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    if error is not None and (not captured or captured[-1] != times[done]):
        snapshots.append(density.copy())
        captured.append(times[done])
    physical_checks = {
        "finite_cell_states_and_fluxes": bool(not diagnostics["nonfinite_state_seen"]),
        "vehicle_conservation": bool(diagnostics["maximum_conservation_error_veh"] <= physical_tolerance),
        "nonnegative_density": bool(diagnostics["minimum_density_veh_per_m"] >= -physical_tolerance),
        "jam_density_bound": bool(diagnostics["maximum_density_veh_per_m"] <= parameters.jam_density + physical_tolerance),
        "interface_capacity_bound": bool(diagnostics["maximum_flux_veh_per_s"] <= parameters.capacity + physical_tolerance),
        "signal_permission": bool(diagnostics["red_interval_exit_count"] == 0),
        "signal_service_bound": bool(diagnostics["maximum_exit_service_excess_veh_per_s"] <= physical_tolerance),
    }
    arrays = {"time_s": times[:done + 1],
              "step_time_start_s": times[:done], "step_time_end_s": times[1:done + 1],
              "snapshot_time_s": np.asarray(captured, dtype=np.float64),
              "cell_center_m": (np.arange(count, dtype=np.float64) + 0.5) * dx,
              "density_veh_per_m": np.asarray(snapshots, dtype=np.float64).reshape((-1, count)),
              "final_density_veh_per_m": density.copy(),
              "dx_m": np.asarray(dx), "dt_s": np.asarray(dt)}
    arrays.update({key: value[:done + 1] for key, value in cumulative.items()})
    arrays.update({key: value[:done] for key, value in rates.items()})
    return GridResult(arrays, error is None and done == steps,
                      "EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT" if error is None else "STOPPED",
                      error, diagnostics, physical_checks)
