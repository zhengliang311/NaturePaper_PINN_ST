"""Independent conservative Godunov scheme for two serial signals and a point loss."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from time import monotonic
from typing import Callable

import numpy as np


@dataclass(frozen=True)
class SerialParameters:
    segment_lengths_m: tuple[float, float, float, float]
    v: float
    w: float
    jam_density: float
    capacity: float
    demand_rate: float


@dataclass
class SerialStep:
    densities: tuple[np.ndarray, ...]
    segment_fluxes: tuple[np.ndarray, ...]
    node_sending: np.ndarray
    node_receiving: np.ndarray
    node_capacity: np.ndarray
    node_nominal_permitted_sending: np.ndarray
    node_flux: np.ndarray


def godunov_step(densities, parameters, dx, dt, node_capacity):
    """Update four cell arrays using exactly one flux at each shared node."""
    if len(densities) != 4 or np.asarray(node_capacity).shape != (5,):
        raise ValueError("the serial reference has four segments and five shared boundaries")
    sending = tuple(np.minimum(parameters.v * rho, parameters.capacity) for rho in densities)
    receiving = tuple(np.minimum(parameters.w * (parameters.jam_density - rho), parameters.capacity)
                      for rho in densities)
    node_sending = np.asarray([parameters.demand_rate] + [float(s[-1]) for s in sending])
    node_receiving = np.asarray([float(r[0]) for r in receiving] + [parameters.capacity])
    capacity = np.asarray(node_capacity, dtype=np.float64)
    permitted_sending = np.minimum(node_sending, capacity)
    shared_flux = np.minimum(permitted_sending, node_receiving)
    fluxes, updated = [], []
    for segment in range(4):
        flux = np.empty(len(densities[segment]) + 1, dtype=np.float64)
        flux[0], flux[-1] = shared_flux[segment], shared_flux[segment + 1]
        flux[1:-1] = np.minimum(sending[segment][:-1], receiving[segment][1:])
        fluxes.append(flux)
        updated.append(densities[segment] + dt / dx * (flux[:-1] - flux[1:]))
    return SerialStep(tuple(updated), tuple(fluxes), node_sending, node_receiving,
                      capacity, permitted_sending, shared_flux)


def green_duration(start, end, offset):
    """Exact green measure for the supported 60 s cycle and 26 s permission."""
    duration = 0.0
    first = math.floor((start - offset) / 60)
    last = math.floor((end - offset) / 60)
    for cycle in range(first, last + 1):
        duration += max(0.0, min(end, offset + cycle * 60 + 26) - max(start, offset + cycle * 60))
    return duration


def nominal_node_services(start, end, parameters, arm_id, *, point_capacity_stages=None):
    """Interval means; fixed grids align with every phase and loss switch."""
    if end <= start:
        raise ValueError("node-service interval must have positive duration")
    if point_capacity_stages is None and arm_id not in ("NO_EVENT", "EVENT_INTERNAL_CLOSURE"):
        raise ValueError("unknown fixed serial-signal arm")
    interval = end - start
    internal_factor_duration = interval
    if point_capacity_stages is not None:
        internal_factor_duration = sum(
            max(0., min(end, b) - max(start, a)) * fraction
            for a, b, fraction in point_capacity_stages)
    elif arm_id == "EVENT_INTERNAL_CLOSURE":
        closure = max(0., min(end, 2100.) - max(start, 1200.))
        restricted = max(0., min(end, 2400.) - max(start, 2100.))
        internal_factor_duration -= closure + .75 * restricted
    c = parameters.capacity
    return np.asarray([parameters.demand_rate, c * green_duration(start, end, 0.) / interval,
                       c * green_duration(start, end, 18.) / interval,
                       c * internal_factor_duration / interval, c])


class StoppedSerialCTM(RuntimeError):
    pass


@dataclass
class SerialArmBudget:
    maximum_wall_seconds: float
    maximum_peak_rss_mib: float
    peak_rss_kib: Callable[[], float]
    started: float = field(default_factory=monotonic)

    def check(self):
        if monotonic() - self.started > self.maximum_wall_seconds:
            raise StoppedSerialCTM("shared serial CTM arm wall-clock budget exhausted")
        if self.peak_rss_kib() > self.maximum_peak_rss_mib * 1024:
            raise StoppedSerialCTM("shared serial CTM arm peak-RSS budget exhausted")

    @property
    def elapsed_seconds(self):
        return monotonic() - self.started


@dataclass
class SerialGridResult:
    arrays: dict[str, np.ndarray]
    complete: bool
    status: str
    error: str | None
    diagnostics: dict
    physical_checks: dict


def run_grid(parameters, arm_id, dx, dt, horizon, snapshot_times, budget, physical_tolerance,
             *, point_capacity_stages=None):
    """One grid; one caller-owned budget is shared across the three grids of an arm."""
    counts = np.rint(np.asarray(parameters.segment_lengths_m) / dx).astype(int)
    steps = round(horizon / dt)
    if (len(counts) != 4 or np.any(counts < 1)
            or np.any(np.abs(counts * dx - np.asarray(parameters.segment_lengths_m)) > 1e-12)
            or abs(steps * dt - horizon) > 1e-12 or max(parameters.v, parameters.w) * dt / dx > 1):
        raise ValueError("the four segments and horizon must tile the CFL-compatible grid")
    # An explicit new point profile is not inferred from an old arm identity.
    point_switches = (1200., 2100., 2400.)
    if point_capacity_stages is not None:
        point_capacity_stages = tuple(tuple(map(float, stage)) for stage in point_capacity_stages)
        previous = 0.
        for start, end, fraction in point_capacity_stages:
            if start != previous or end <= start or not 0. <= fraction <= 1.:
                raise ValueError("explicit point-capacity stages must be contiguous capacity fractions")
            previous = end
        if previous != horizon:
            raise ValueError("explicit point-capacity stages must cover the actual grid horizon")
        point_switches = tuple(stage[0] for stage in point_capacity_stages) + (horizon,)
    # Published grids divide all offsets, phase changes and prescribed loss switches.
    if any(abs(round(t / dt) * dt - t) > 1e-12 for t in (18., 26., 44., 60., *point_switches)):
        raise ValueError("a grid interval straddles a fixed node-service switch")
    snapshot_indices = np.rint(np.asarray(snapshot_times) / dt).astype(int)
    if (np.any(np.abs(snapshot_indices * dt - np.asarray(snapshot_times)) > 1e-12)
            or np.any(snapshot_indices < 0) or np.any(snapshot_indices > steps)):
        raise ValueError("density snapshot times must align with the fixed grid")
    selected = set(map(int, snapshot_indices))
    time = np.arange(steps + 1, dtype=np.float64) * dt
    density = tuple(np.zeros(n, dtype=np.float64) for n in counts)
    nodes = {name: np.zeros((steps, 5), dtype=np.float64) for name in (
        "node_flux_veh_per_s", "node_sending_veh_per_s", "node_receiving_veh_per_s",
        "node_nominal_service_veh_per_s", "node_nominal_permitted_sending_veh_per_s",
        "node_receiving_reduction_veh_per_s")}
    cumulative = np.zeros((steps + 1, 5), dtype=np.float64)
    unadmitted = np.zeros(steps + 1, dtype=np.float64)
    segment_inventory = np.zeros((steps + 1, 4), dtype=np.float64)
    step_density = np.zeros((steps + 1, int(np.sum(counts))), dtype=np.float64)
    compensation, unadmitted_compensation = np.zeros(5), 0.
    snapshots, captured = [], []
    if 0 in selected:
        snapshots.append(np.concatenate(density)); captured.append(0.)
    diagnostics = {"maximum_segment_balance_error_veh": 0., "maximum_node_minimum_error_veh_per_s": 0.,
                   "minimum_density_veh_per_m": 0., "maximum_density_veh_per_m": 0.,
                   "minimum_flux_veh_per_s": 0., "maximum_flux_veh_per_s": 0., "red_interval_signal_flux_count": 0,
                   "nonfinite_state_seen": False}
    done, error = 0, None
    try:
        budget.check()
        for step in range(steps):
            budget.check()
            capacity = nominal_node_services(time[step], time[step + 1], parameters, arm_id,
                                             point_capacity_stages=point_capacity_stages)
            result = godunov_step(density, parameters, dx, dt, capacity)
            density = result.densities
            done = step + 1
            for key, values in (
                ("node_flux_veh_per_s", result.node_flux), ("node_sending_veh_per_s", result.node_sending),
                ("node_receiving_veh_per_s", result.node_receiving), ("node_nominal_service_veh_per_s", result.node_capacity),
                ("node_nominal_permitted_sending_veh_per_s", result.node_nominal_permitted_sending),
                ("node_receiving_reduction_veh_per_s", result.node_nominal_permitted_sending - result.node_flux)):
                nodes[key][step] = values
            increment = dt * result.node_flux - compensation
            cumulative[done] = cumulative[step] + increment
            compensation = (cumulative[done] - cumulative[step]) - increment
            deficit_increment = dt * (parameters.demand_rate - result.node_flux[0]) - unadmitted_compensation
            unadmitted[done] = unadmitted[step] + deficit_increment
            unadmitted_compensation = (unadmitted[done] - unadmitted[step]) - deficit_increment
            segment_inventory[done] = [dx * np.sum(rho) for rho in density]
            flattened = np.concatenate(density)
            step_density[done] = flattened
            flux = np.concatenate(result.segment_fluxes)
            finite = bool(np.all(np.isfinite(flattened)) and np.all(np.isfinite(flux)))
            if not finite:
                diagnostics["nonfinite_state_seen"] = True
                raise StoppedSerialCTM("nonfinite cell state or shared flux")
            balance = float(np.max(np.abs(segment_inventory[done] - cumulative[done, :-1] + cumulative[done, 1:])))
            node_error = float(np.max(np.abs(result.node_flux - np.minimum(np.minimum(result.node_sending, result.node_receiving), capacity))))
            diagnostics["maximum_segment_balance_error_veh"] = max(diagnostics["maximum_segment_balance_error_veh"], balance)
            diagnostics["maximum_node_minimum_error_veh_per_s"] = max(diagnostics["maximum_node_minimum_error_veh_per_s"], node_error)
            diagnostics["minimum_density_veh_per_m"] = min(diagnostics["minimum_density_veh_per_m"], float(np.min(flattened)))
            diagnostics["maximum_density_veh_per_m"] = max(diagnostics["maximum_density_veh_per_m"], float(np.max(flattened)))
            diagnostics["minimum_flux_veh_per_s"] = min(diagnostics["minimum_flux_veh_per_s"], float(np.min(flux)))
            diagnostics["maximum_flux_veh_per_s"] = max(diagnostics["maximum_flux_veh_per_s"], float(np.max(flux)))
            diagnostics["red_interval_signal_flux_count"] += int(np.count_nonzero((capacity[1:3] == 0.) & (result.node_flux[1:3] != 0.)))
            if done in selected:
                snapshots.append(flattened.copy()); captured.append(time[done])
            if (balance > physical_tolerance or node_error > physical_tolerance
                    or diagnostics["minimum_density_veh_per_m"] < -physical_tolerance
                    or diagnostics["maximum_density_veh_per_m"] > parameters.jam_density + physical_tolerance
                    or diagnostics["minimum_flux_veh_per_s"] < -physical_tolerance
                    or diagnostics["maximum_flux_veh_per_s"] > parameters.capacity + physical_tolerance
                    or diagnostics["red_interval_signal_flux_count"]):
                raise StoppedSerialCTM("segment conservation, node capacity, density or signal condition failed")
        budget.check()
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    if error is not None and (not captured or captured[-1] != time[done]):
        snapshots.append(np.concatenate(density)); captured.append(time[done])
    arrays = {"time_s": time[:done + 1], "step_time_start_s": time[:done], "step_time_end_s": time[1:done + 1],
              "node_cumulative_veh": cumulative[:done + 1], "unadmitted_veh": unadmitted[:done + 1],
              "step_density_veh_per_m": step_density[:done + 1],
              "segment_inventory_veh": segment_inventory[:done + 1],
              "road_inventory_veh": np.column_stack((segment_inventory[:done + 1, 0], segment_inventory[:done + 1, 1],
                                                       segment_inventory[:done + 1, 2] + segment_inventory[:done + 1, 3])),
              "snapshot_time_s": np.asarray(captured), "density_veh_per_m": np.asarray(snapshots).reshape((-1, int(np.sum(counts)))),
              "segment_cell_offsets": np.concatenate(([0], np.cumsum(counts))),
              "segment_lengths_m": np.asarray(parameters.segment_lengths_m),
              "cell_center_m": np.concatenate([(np.arange(n) + .5) * dx for n in counts]),
              "final_density_veh_per_m": np.concatenate(density), "dx_m": np.asarray(dx), "dt_s": np.asarray(dt)}
    arrays.update({key: values[:done] for key, values in nodes.items()})
    physical_checks = {"finite_states_and_fluxes": bool(not diagnostics["nonfinite_state_seen"]),
        "segment_vehicle_conservation": bool(diagnostics["maximum_segment_balance_error_veh"] <= physical_tolerance),
        "shared_node_minimum": bool(diagnostics["maximum_node_minimum_error_veh_per_s"] <= physical_tolerance),
        "density_invariant_domain": bool(diagnostics["minimum_density_veh_per_m"] >= -physical_tolerance
                                          and diagnostics["maximum_density_veh_per_m"] <= parameters.jam_density + physical_tolerance),
        "all_interface_capacity_bound": bool(diagnostics["minimum_flux_veh_per_s"] >= -physical_tolerance
                                            and diagnostics["maximum_flux_veh_per_s"] <= parameters.capacity + physical_tolerance),
        "signal_permission": bool(diagnostics["red_interval_signal_flux_count"] == 0)}
    return SerialGridResult(arrays, error is None and done == steps,
                            "EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT" if error is None else "STOPPED",
                            error, diagnostics, physical_checks)
