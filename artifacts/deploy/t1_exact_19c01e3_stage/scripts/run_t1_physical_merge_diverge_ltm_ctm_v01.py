#!/usr/bin/env python3
"""Run the fixed physical merge--diverge CTM--independent-LTM slice."""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.physics import (  # noqa: E402
    NetworkJunction,
    NetworkLink,
    SynchronousNetworkCTM,
    TriangularFundamentalDiagram,
)


INDEPENDENT_LTM_PATH = (
    SRC / "cascade_pinn" / "reference" / "independent_merge_diverge_ltm.py"
)


def _load_independent_ltm_module() -> ModuleType:
    module_name = "_t1_physical_independent_merge_diverge_ltm"
    specification = importlib.util.spec_from_file_location(
        module_name, INDEPENDENT_LTM_PATH
    )
    if specification is None or specification.loader is None:
        raise ImportError("cannot load the fixed independent merge-diverge LTM")
    module = importlib.util.module_from_spec(specification)
    sys.modules[module_name] = module
    specification.loader.exec_module(module)
    return module


_INDEPENDENT_LTM = _load_independent_ltm_module()
LINK_IDS = _INDEPENDENT_LTM.LINK_IDS
EmptyMergeDivergeLTMResult = _INDEPENDENT_LTM.EmptyMergeDivergeLTMResult
run_empty_merge_diverge_ltm = _INDEPENDENT_LTM.run_empty_merge_diverge_ltm
triangular_capacity = _INDEPENDENT_LTM.triangular_capacity


SOURCE_IDS = ("SOURCE_A", "SOURCE_B")
SINK_IDS = ("PRIMARY_EXIT", "BYPASS_EXIT")
MERGE_ID = "MERGE"
DIVERGE_ID = "DIVERGE"


def _compact_json(value: Any) -> str:
    def numpy_scalar(item: Any) -> Any:
        if isinstance(item, np.generic):
            return item.item()
        raise TypeError(f"unsupported JSON value: {type(item).__name__}")

    return json.dumps(
        value,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
        default=numpy_scalar,
    )


def _write_json(path: Path, value: Any) -> None:
    path.write_text(_compact_json(value) + "\n", encoding="utf-8")


def _require_server_execution(
    config: dict[str, Any], server_execution_ack: str
) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution is restricted to the declared server OS")
    if server_execution_ack != policy["required_server_acknowledgement"]:
        raise RuntimeError("the explicit server-execution acknowledgement is absent")


def _link_lengths(config: dict[str, Any]) -> np.ndarray:
    links = config["network"]["links"]
    ids = tuple(link["link_id"] for link in links)
    if ids != LINK_IDS:
        raise ValueError(f"the fixed link order must be {LINK_IDS!r}")
    return np.asarray([link["length_m"] for link in links], dtype=np.float64)


def _primary_sink_factor(
    arm: dict[str, Any], time_start_seconds: float, dt_seconds: float
) -> float:
    if arm["primary_sink_supply_profile"] == "constant_one":
        return 1.0
    onset = float(arm["onset_seconds"])
    plateau_end = float(arm["plateau_end_seconds"])
    recovery_end = float(arm["recovery_end_seconds"])
    reduced = float(arm["plateau_supply_fraction_of_capacity"])
    recovered = float(arm["recovered_supply_fraction_of_capacity"])
    time_end = time_start_seconds + dt_seconds
    if time_end <= onset or time_start_seconds >= recovery_end:
        return recovered
    if time_start_seconds >= onset and time_end <= plateau_end:
        return reduced
    if time_start_seconds >= plateau_end and time_end <= recovery_end:
        duration = recovery_end - plateau_end
        first = reduced + (recovered - reduced) * (
            (time_start_seconds - plateau_end) / duration
        )
        last = reduced + (recovered - reduced) * (
            (time_end - plateau_end) / duration
        )
        return 0.5 * (first + last)
    raise ValueError("event boundaries must align with the fixed time-step grid")


def _boundary_rates(
    config: dict[str, Any], arm: dict[str, Any]
) -> tuple[np.ndarray, np.ndarray]:
    simulation = config["simulation"]
    steps = int(simulation["duration_seconds"] / simulation["time_step_seconds"])
    dt = float(simulation["time_step_seconds"])
    capacity = float(config["fundamental_diagram"]["derived_capacity_vehicles_per_s"])
    source_fractions = np.asarray(
        [
            source["scheduled_demand_fraction_of_capacity"]
            for source in config["network"]["external_sources"]
        ],
        dtype=np.float64,
    )
    source_rates = np.tile(capacity * source_fractions, (steps, 1))
    sink_rates = np.empty((steps, 2), dtype=np.float64)
    for step in range(steps):
        sink_rates[step, 0] = capacity * _primary_sink_factor(arm, step * dt, dt)
        sink_rates[step, 1] = capacity
    return source_rates, sink_rates


def _analytical_reference(config: dict[str, Any]) -> dict[str, float]:
    fd = config["fundamental_diagram"]
    network = config["network"]
    arm = next(row for row in config["arms"] if row["arm_id"] == "EVENT_RECOVERY")
    capacity = triangular_capacity(
        float(fd["free_flow_speed_mps"]),
        float(fd["congestion_wave_speed_mps"]),
        float(fd["jam_density_vehicles_per_m"]),
    )
    v = float(fd["free_flow_speed_mps"])
    w = float(fd["congestion_wave_speed_mps"])
    jam = float(fd["jam_density_vehicles_per_m"])
    total_source_fraction = sum(
        float(source["scheduled_demand_fraction_of_capacity"])
        for source in network["external_sources"]
    )
    primary_ratio, bypass_ratio = (
        float(value) for value in network["diverge"]["turning_ratios"]
    )
    primary_initial_flow = total_source_fraction * primary_ratio * capacity
    primary_event_flow = (
        float(arm["plateau_supply_fraction_of_capacity"]) * capacity
    )
    primary_free_density = primary_initial_flow / v
    primary_congested_density = jam - primary_event_flow / w
    primary_front_speed = (primary_event_flow - primary_initial_flow) / (
        primary_congested_density - primary_free_density
    )
    lengths = dict(zip(LINK_IDS, _link_lengths(config), strict=True))
    diverge_time = float(arm["onset_seconds"]) + lengths["PRIMARY_EXIT"] / abs(
        primary_front_speed
    )
    bypass_supply = capacity
    trunk_restricted_flow = min(
        total_source_fraction * capacity,
        primary_event_flow / primary_ratio,
        bypass_supply / bypass_ratio,
    )
    trunk_initial_flow = total_source_fraction * capacity
    trunk_free_density = trunk_initial_flow / v
    trunk_congested_density = jam - trunk_restricted_flow / w
    trunk_front_speed = (trunk_restricted_flow - trunk_initial_flow) / (
        trunk_congested_density - trunk_free_density
    )
    merge_time = diverge_time + lengths["TRUNK"] / abs(trunk_front_speed)
    return {
        "capacity_vehicles_per_second": capacity,
        "primary_exit_congested_front_speed_mps": primary_front_speed,
        "primary_exit_front_reaches_diverge_seconds": diverge_time,
        "trunk_discharge_fraction_of_capacity_during_plateau": (
            trunk_restricted_flow / capacity
        ),
        "trunk_congested_front_speed_mps": trunk_front_speed,
        "trunk_front_reaches_merge_seconds": merge_time,
        "diverge_to_merge_propagation_seconds": merge_time - diverge_time,
    }


def _restriction_summary(
    raw_mass: np.ndarray,
    actual_mass: np.ndarray,
    *,
    dt_seconds: float,
    tolerance: float,
    pre_recovery_end_seconds: float | None = None,
) -> dict[str, Any]:
    raw = np.asarray(raw_mass, dtype=np.float64)
    actual = np.asarray(actual_mass, dtype=np.float64)
    restricted = (raw > tolerance) & (actual < raw - tolerance)
    indices = np.flatnonzero(restricted)
    if indices.size == 0:
        return {
            "onset_seconds": None,
            "clearance_seconds": None,
            "restricted_step_count": 0,
            "continuous_until_pre_recovery_end": False,
            "duration_before_pre_recovery_end_seconds": 0.0,
        }
    onset_step = int(indices[0])
    last_step = int(indices[-1])
    clearance = (
        float((last_step + 1) * dt_seconds)
        if last_step + 1 < restricted.size
        else None
    )
    continuous = False
    duration = 0.0
    if pre_recovery_end_seconds is not None:
        end_step = int(round(pre_recovery_end_seconds / dt_seconds))
        if onset_step < end_step:
            continuous = bool(np.all(restricted[onset_step:end_step]))
            duration = float(np.count_nonzero(restricted[onset_step:end_step]) * dt_seconds)
    return {
        "onset_seconds": float(onset_step * dt_seconds),
        "clearance_seconds": clearance,
        "restricted_step_count": int(indices.size),
        "continuous_until_pre_recovery_end": continuous,
        "duration_before_pre_recovery_end_seconds": duration,
    }


def _cumulative_rows(values: np.ndarray) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64)
    return np.vstack((np.zeros((1, array.shape[1]), dtype=np.float64), np.cumsum(array, axis=0)))


def _summarize_histories(
    *,
    config: dict[str, Any],
    arm: dict[str, Any],
    method: str,
    times: np.ndarray,
    source_request_mass: np.ndarray,
    source_admission_mass: np.ndarray,
    source_rejected_mass: np.ndarray,
    sink_supply_mass: np.ndarray,
    sink_discharge_mass: np.ndarray,
    merge_raw_incoming_mass: np.ndarray,
    merge_actual_incoming_mass: np.ndarray,
    diverge_raw_incoming_mass: np.ndarray,
    diverge_actual_incoming_mass: np.ndarray,
    diverge_outgoing_mass: np.ndarray,
    link_storage: np.ndarray,
    ledger_residual: np.ndarray,
    hard_violation_count: int,
    node_conservation_residual: np.ndarray,
    budget: dict[str, Any],
    method_metadata: dict[str, Any],
    elapsed_wall_seconds: float,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    simulation = config["simulation"]
    criteria = config["criteria"]
    dt = float(simulation["time_step_seconds"])
    stride_float = float(simulation["common_output_interval_seconds"]) / dt
    stride = int(round(stride_float))
    if not np.isclose(stride_float, stride, rtol=0.0, atol=1e-12):
        raise ValueError("common output interval must be an integer multiple of dt")
    sample_indices = np.arange(0, times.size, stride, dtype=np.int64)
    tolerance = float(criteria["restriction_flow_tolerance_vehicles_per_step"])
    merge_raw_total = np.sum(merge_raw_incoming_mass, axis=1, dtype=np.float64)
    merge_actual_total = np.sum(merge_actual_incoming_mass, axis=1, dtype=np.float64)
    diverge = _restriction_summary(
        diverge_raw_incoming_mass,
        diverge_actual_incoming_mass,
        dt_seconds=dt,
        tolerance=tolerance,
    )
    merge = _restriction_summary(
        merge_raw_total,
        merge_actual_total,
        dt_seconds=dt,
        tolerance=tolerance,
        pre_recovery_end_seconds=(
            float(arm["plateau_end_seconds"])
            if arm["arm_id"] == "EVENT_RECOVERY"
            else None
        ),
    )
    source_restrictions = {
        source_id: _restriction_summary(
            source_request_mass[:, index],
            source_admission_mass[:, index],
            dt_seconds=dt,
            tolerance=tolerance,
        )
        for index, source_id in enumerate(SOURCE_IDS)
    }

    cumulative_request = _cumulative_rows(source_request_mass)
    cumulative_admission = _cumulative_rows(source_admission_mass)
    cumulative_rejected = _cumulative_rows(source_rejected_mass)
    cumulative_sink = _cumulative_rows(sink_discharge_mass)
    cumulative_merge = _cumulative_rows(merge_actual_incoming_mass)
    cumulative_diverge = _cumulative_rows(diverge_outgoing_mass)
    sampled: dict[str, np.ndarray] = {
        "time_seconds": times[sample_indices],
        "cumulative_SOURCE_A_planned_demand_vehicles": cumulative_request[sample_indices, 0],
        "cumulative_SOURCE_B_planned_demand_vehicles": cumulative_request[sample_indices, 1],
        "cumulative_SOURCE_A_admission_vehicles": cumulative_admission[sample_indices, 0],
        "cumulative_SOURCE_B_admission_vehicles": cumulative_admission[sample_indices, 1],
        "cumulative_SOURCE_A_rejected_demand_vehicles": cumulative_rejected[sample_indices, 0],
        "cumulative_SOURCE_B_rejected_demand_vehicles": cumulative_rejected[sample_indices, 1],
        "cumulative_PRIMARY_sink_discharge_vehicles": cumulative_sink[sample_indices, 0],
        "cumulative_BYPASS_sink_discharge_vehicles": cumulative_sink[sample_indices, 1],
        "cumulative_merge_SOURCE_A_vehicles": cumulative_merge[sample_indices, 0],
        "cumulative_merge_SOURCE_B_vehicles": cumulative_merge[sample_indices, 1],
        "cumulative_diverge_PRIMARY_vehicles": cumulative_diverge[sample_indices, 0],
        "cumulative_diverge_BYPASS_vehicles": cumulative_diverge[sample_indices, 1],
    }
    for index, link_id in enumerate(LINK_IDS):
        sampled[f"{link_id}_link_storage_vehicles"] = link_storage[sample_indices, index]
    total_storage = np.sum(link_storage, axis=1, dtype=np.float64)
    sampled["total_internal_storage_vehicles"] = total_storage[sample_indices]

    finite_arrays = (
        source_request_mass,
        source_admission_mass,
        source_rejected_mass,
        sink_discharge_mass,
        merge_actual_incoming_mass,
        diverge_outgoing_mass,
        link_storage,
        ledger_residual,
    )
    nonfinite_count = sum(int(np.count_nonzero(~np.isfinite(values))) for values in finite_arrays)
    negative_flow_count = sum(
        int(np.count_nonzero(values < -tolerance))
        for values in (
            source_admission_mass,
            source_rejected_mass,
            sink_discharge_mass,
            merge_actual_incoming_mass,
            diverge_outgoing_mass,
        )
    )
    bound_violation_count = int(
        np.count_nonzero(source_admission_mass > source_request_mass + tolerance)
        + np.count_nonzero(sink_discharge_mass > sink_supply_mass + tolerance)
        + np.count_nonzero(merge_actual_incoming_mass > merge_raw_incoming_mass + tolerance)
        + np.count_nonzero(diverge_actual_incoming_mass > diverge_raw_incoming_mass + tolerance)
    )
    source_identity = source_request_mass - source_admission_mass - source_rejected_mass
    ratio_total = np.sum(diverge_outgoing_mass, axis=1, dtype=np.float64)
    active = ratio_total > tolerance
    ratio_error = 0.0
    if np.any(active):
        ratio_error = float(
            max(
                np.max(np.abs(diverge_outgoing_mass[active, 0] / ratio_total[active] - 0.75)),
                np.max(np.abs(diverge_outgoing_mass[active, 1] / ratio_total[active] - 0.25)),
            )
        )
    scale = max(
        1.0,
        float(np.max(np.abs(total_storage))),
        float(np.sum(source_admission_mass, dtype=np.float64)),
        float(np.sum(sink_discharge_mass, dtype=np.float64)),
    )
    identity_violation_count = int(np.count_nonzero(np.abs(source_identity) > tolerance))
    node_violation_count = int(
        np.count_nonzero(np.abs(node_conservation_residual) > tolerance)
    )
    ratio_violation_count = int(ratio_error > tolerance)
    summary = {
        "method": method,
        "arm_id": arm["arm_id"],
        "maximum_absolute_ledger_error_vehicles": float(np.max(np.abs(ledger_residual))),
        "maximum_relative_ledger_error": float(np.max(np.abs(ledger_residual)) / scale),
        "hard_violation_count": int(
            hard_violation_count
            + nonfinite_count
            + negative_flow_count
            + bound_violation_count
            + identity_violation_count
            + node_violation_count
            + ratio_violation_count
        ),
        "nonfinite_value_count": nonfinite_count,
        "source_request_decomposition_residual_max_vehicles": float(
            np.max(np.abs(source_identity))
        ),
        "node_conservation_residual_max_vehicles": float(
            np.max(np.abs(node_conservation_residual))
        ),
        "full_fifo_turning_ratio_error_max": ratio_error,
        "source_boundary_restrictions": source_restrictions,
        "diverge_restriction": diverge,
        "merge_restriction": merge,
        "peak_total_internal_storage_vehicles": float(np.max(total_storage)),
        "peak_total_internal_storage_time_seconds": float(
            times[int(np.argmax(total_storage))]
        ),
        "final_cumulative_source_rejected_demand_vehicles": {
            SOURCE_IDS[index]: float(cumulative_rejected[-1, index]) for index in range(2)
        },
        "sampled_curves": {key: value.tolist() for key, value in sampled.items()},
        "budget": budget,
        "elapsed_wall_seconds": elapsed_wall_seconds,
        **method_metadata,
    }
    return summary, sampled


def _run_ltm_arm(
    config: dict[str, Any], arm: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    started = time.perf_counter()
    fd = config["fundamental_diagram"]
    simulation = config["simulation"]
    dt = float(simulation["time_step_seconds"])
    steps = int(simulation["duration_seconds"] / dt)
    source_rates, sink_rates = _boundary_rates(config, arm)
    result: EmptyMergeDivergeLTMResult = run_empty_merge_diverge_ltm(
        link_lengths_m=_link_lengths(config),
        free_flow_speed_mps=float(fd["free_flow_speed_mps"]),
        congestion_wave_speed_mps=float(fd["congestion_wave_speed_mps"]),
        jam_density_vehicles_per_m=float(fd["jam_density_vehicles_per_m"]),
        dt_seconds=dt,
        steps=steps,
        source_demand_rates_vehicles_per_second=source_rates,
        sink_supply_rates_vehicles_per_second=sink_rates,
    )
    tolerance = 1e-10
    hard_violations = int(
        np.count_nonzero(result.link_vehicle_storage < -tolerance)
        + np.count_nonzero(
            result.link_vehicle_storage
            > result.link_storage_vehicles[np.newaxis, :] + tolerance
        )
        + np.count_nonzero(np.diff(result.cumulative_entries, axis=0) < -tolerance)
        + np.count_nonzero(np.diff(result.cumulative_exits, axis=0) < -tolerance)
    )
    return _summarize_histories(
        config=config,
        arm=arm,
        method="INDEPENDENT_CUMULATIVE_CURVE_LTM",
        times=result.times_seconds,
        source_request_mass=result.source_request_mass,
        source_admission_mass=result.source_admission_mass,
        source_rejected_mass=result.source_rejected_mass,
        sink_supply_mass=sink_rates * dt,
        sink_discharge_mass=result.sink_discharge_mass,
        merge_raw_incoming_mass=result.link_sending_mass[:, :2],
        merge_actual_incoming_mass=result.merge_incoming_mass,
        diverge_raw_incoming_mass=result.link_sending_mass[:, 2],
        diverge_actual_incoming_mass=np.sum(
            result.diverge_outgoing_mass, axis=1, dtype=np.float64
        ),
        diverge_outgoing_mass=result.diverge_outgoing_mass,
        link_storage=result.link_vehicle_storage,
        ledger_residual=result.ledger_residual,
        hard_violation_count=hard_violations,
        node_conservation_residual=np.zeros((steps, 2), dtype=np.float64),
        budget={
            "solver_steps": result.solver_steps,
            "ltm_link_steps": result.ltm_link_steps,
            "ltm_node_steps": result.ltm_node_steps,
            "ltm_boundary_steps": result.ltm_boundary_steps,
            "sending_and_receiving_evaluations": result.sending_and_receiving_evaluations,
            "ctm_cell_updates": 0,
        },
        method_metadata={
            "free_flow_lag_steps": result.free_flow_lag_steps.tolist(),
            "backward_wave_lag_steps": result.backward_wave_lag_steps.tolist(),
        },
        elapsed_wall_seconds=time.perf_counter() - started,
    )


def _build_ctm_model(
    config: dict[str, Any], arm: dict[str, Any], cell_width_m: float
) -> tuple[SynchronousNetworkCTM, tuple[NetworkLink, ...]]:
    fd_spec = config["fundamental_diagram"]
    simulation = config["simulation"]
    fd = TriangularFundamentalDiagram(
        float(fd_spec["free_flow_speed_mps"]),
        float(fd_spec["congestion_wave_speed_mps"]),
        float(fd_spec["jam_density_vehicles_per_m"]),
    )
    lengths = _link_lengths(config)
    counts = [int(round(length / cell_width_m)) for length in lengths]
    links = (
        NetworkLink("SOURCE_A", fd, lengths[0], counts[0], None, MERGE_ID),
        NetworkLink("SOURCE_B", fd, lengths[1], counts[1], None, MERGE_ID),
        NetworkLink("TRUNK", fd, lengths[2], counts[2], MERGE_ID, DIVERGE_ID),
        NetworkLink("PRIMARY_EXIT", fd, lengths[3], counts[3], DIVERGE_ID, None),
        NetworkLink("BYPASS_EXIT", fd, lengths[4], counts[4], DIVERGE_ID, None),
    )
    dt = float(simulation["time_step_seconds"])

    def primary_supply(time_seconds: float) -> float:
        return fd.capacity * _primary_sink_factor(arm, time_seconds, dt)

    source_fractions = {
        row["downstream_link_id"]: float(row["scheduled_demand_fraction_of_capacity"])
        for row in config["network"]["external_sources"]
    }
    model = SynchronousNetworkCTM(
        links=links,
        junctions=(
            NetworkJunction(
                MERGE_ID,
                "priority_merge",
                SOURCE_IDS,
                ("TRUNK",),
                priorities=(1.0, 1.0),
            ),
            NetworkJunction(
                DIVERGE_ID,
                "full_fifo_diverge",
                ("TRUNK",),
                SINK_IDS,
                turning_ratios=(0.75, 0.25),
            ),
        ),
        dt=dt,
        source_demands={
            link_id: fraction * fd.capacity for link_id, fraction in source_fractions.items()
        },
        sink_supplies={"PRIMARY_EXIT": primary_supply, "BYPASS_EXIT": fd.capacity},
    )
    return model, links


def _run_ctm_arm(
    config: dict[str, Any], arm: dict[str, Any], cell_width_m: float
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    started = time.perf_counter()
    simulation = config["simulation"]
    dt = float(simulation["time_step_seconds"])
    steps = int(simulation["duration_seconds"] / dt)
    model, links = _build_ctm_model(config, arm, cell_width_m)
    initial = {link.link_id: np.zeros(link.n_cells, dtype=np.float64) for link in links}
    result = model.run(initial, steps=steps)
    source_request = np.column_stack(
        [np.asarray(result.source_demand_history[link_id]) * dt for link_id in SOURCE_IDS]
    )
    source_admission = np.column_stack(
        [np.asarray(result.source_inflows[link_id]) * dt for link_id in SOURCE_IDS]
    )
    source_rejected = source_request - source_admission
    sink_supply = np.column_stack(
        [np.asarray(result.sink_supply_history[link_id]) * dt for link_id in SINK_IDS]
    )
    sink_discharge = np.column_stack(
        [np.asarray(result.sink_outflows[link_id]) * dt for link_id in SINK_IDS]
    )
    merge_raw = np.empty((steps, 2), dtype=np.float64)
    merge_actual = np.empty((steps, 2), dtype=np.float64)
    diverge_raw = np.empty(steps, dtype=np.float64)
    diverge_actual = np.empty(steps, dtype=np.float64)
    diverge_outgoing = np.empty((steps, 2), dtype=np.float64)
    node_residual = np.empty((steps, 2), dtype=np.float64)
    for index, records in enumerate(result.node_flow_history):
        merge_record = records[MERGE_ID]
        diverge_record = records[DIVERGE_ID]
        merge_raw[index] = merge_record.raw_incoming_demands * dt
        merge_actual[index] = merge_record.result.incoming_flows * dt
        diverge_raw[index] = float(diverge_record.raw_incoming_demands[0] * dt)
        diverge_actual[index] = float(diverge_record.result.incoming_flows[0] * dt)
        diverge_outgoing[index] = diverge_record.result.outgoing_flows * dt
        node_residual[index] = (
            merge_record.result.conservation_residual * dt,
            diverge_record.result.conservation_residual * dt,
        )
    link_storage = np.column_stack(
        [
            np.sum(np.asarray(result.link_densities[link.link_id]), axis=1) * link.dx
            for link in links
        ]
    )
    density_violations = sum(
        int(
            np.count_nonzero(np.asarray(result.link_densities[link.link_id]) < -1e-10)
            + np.count_nonzero(
                np.asarray(result.link_densities[link.link_id])
                > link.fd.jam_density + 1e-10
            )
        )
        for link in links
    )
    ledger = np.asarray(
        [0.0] + [step.cumulative_balance_residual for step in result.ledger.steps],
        dtype=np.float64,
    )
    return _summarize_histories(
        config=config,
        arm=arm,
        method="GODUNOV_CTM",
        times=np.asarray(result.times),
        source_request_mass=source_request,
        source_admission_mass=source_admission,
        source_rejected_mass=source_rejected,
        sink_supply_mass=sink_supply,
        sink_discharge_mass=sink_discharge,
        merge_raw_incoming_mass=merge_raw,
        merge_actual_incoming_mass=merge_actual,
        diverge_raw_incoming_mass=diverge_raw,
        diverge_actual_incoming_mass=diverge_actual,
        diverge_outgoing_mass=diverge_outgoing,
        link_storage=link_storage,
        ledger_residual=ledger,
        hard_violation_count=density_violations,
        node_conservation_residual=node_residual,
        budget={
            "solver_steps": steps,
            "ltm_link_steps": 0,
            "ltm_node_steps": 0,
            "ltm_boundary_steps": 0,
            "sending_and_receiving_evaluations": 0,
            "ctm_cell_updates": steps * sum(link.n_cells for link in links),
        },
        method_metadata={
            "cell_width_m": cell_width_m,
            "cells_per_link": [link.n_cells for link in links],
            "cfl": links[0].fd.maximum_wave_speed * dt / cell_width_m,
        },
        elapsed_wall_seconds=time.perf_counter() - started,
    )


def _curve_differences(
    candidate: dict[str, np.ndarray],
    reference: dict[str, np.ndarray],
    curve_names: list[str],
) -> dict[str, float]:
    return {
        name: float(np.max(np.abs(candidate[name] - reference[name])))
        for name in curve_names
    }


def _tail_recovery(
    no_event: dict[str, np.ndarray],
    event: dict[str, np.ndarray],
    *,
    tail_start_seconds: float,
    tail_end_seconds: float,
) -> dict[str, Any]:
    times = no_event["time_seconds"]
    mask = (times >= tail_start_seconds) & (times <= tail_end_seconds)
    fields = [f"{link_id}_link_storage_vehicles" for link_id in LINK_IDS]
    fields.append("total_internal_storage_vehicles")
    differences = {
        field: float(np.max(np.abs(event[field][mask] - no_event[field][mask])))
        for field in fields
    }
    return {
        "common_output_count": int(np.count_nonzero(mask)),
        "maximum_absolute_event_minus_no_event_vehicles": max(differences.values()),
        "by_storage_curve": differences,
    }


def _realized_budget(
    config: dict[str, Any], methods: dict[str, dict[str, dict[str, Any]]]
) -> dict[str, Any]:
    ltm_runs = list(methods["LTM"].values())
    widths = [float(value) for value in config["simulation"]["ctm_cell_widths_m"]]
    grids = []
    ctm_solver_steps = 0
    ctm_updates = 0
    for width in widths:
        method_id = f"CTM_{int(width)}m"
        runs = list(methods[method_id].values())
        solver_steps = sum(run["budget"]["solver_steps"] for run in runs)
        updates = sum(run["budget"]["ctm_cell_updates"] for run in runs)
        ctm_solver_steps += solver_steps
        ctm_updates += updates
        grids.append(
            {
                "cell_width_m": width,
                "cells_per_link": int(round(500.0 / width)),
                "cells_per_run": int(round(2500.0 / width)),
                "run_count": len(runs),
                "cell_updates": updates,
            }
        )
    ltm_steps = sum(run["budget"]["solver_steps"] for run in ltm_runs)
    return {
        "run_count": sum(len(value) for value in methods.values()),
        "total_solver_steps": ltm_steps + ctm_solver_steps,
        "ltm": {
            "run_count": len(ltm_runs),
            "solver_steps": ltm_steps,
            "link_count": 5,
            "link_steps": sum(run["budget"]["ltm_link_steps"] for run in ltm_runs),
            "sending_and_receiving_evaluations": sum(
                run["budget"]["sending_and_receiving_evaluations"] for run in ltm_runs
            ),
            "internal_node_count": 2,
            "internal_node_steps": sum(
                run["budget"]["ltm_node_steps"] for run in ltm_runs
            ),
            "external_boundary_count": 4,
            "external_boundary_steps": sum(
                run["budget"]["ltm_boundary_steps"] for run in ltm_runs
            ),
            "total_node_and_external_boundary_steps": sum(
                run["budget"]["ltm_node_steps"] + run["budget"]["ltm_boundary_steps"]
                for run in ltm_runs
            ),
        },
        "ctm": {
            "run_count": sum(len(methods[f"CTM_{int(width)}m"]) for width in widths),
            "solver_steps": ctm_solver_steps,
            "link_count": 5,
            "cell_updates": ctm_updates,
            "grids": grids,
        },
    }


def run(
    config_path: Path,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> int:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    _require_server_execution(config, server_execution_ack)
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    started = time.time()
    analytical = _analytical_reference(config)
    configured = config["analytical_reference"]
    for key in (
        "primary_exit_congested_front_speed_mps",
        "primary_exit_front_reaches_diverge_seconds",
        "trunk_congested_front_speed_mps",
        "trunk_front_reaches_merge_seconds",
        "diverge_to_merge_propagation_seconds",
    ):
        if not np.isclose(analytical[key], float(configured[key]), rtol=0.0, atol=1e-10):
            raise ValueError(f"configured analytical reference disagrees for {key}")

    methods: dict[str, dict[str, dict[str, Any]]] = {"LTM": {}}
    samples: dict[str, dict[str, dict[str, np.ndarray]]] = {"LTM": {}}
    for width in config["simulation"]["ctm_cell_widths_m"]:
        method_id = f"CTM_{int(width)}m"
        methods[method_id] = {}
        samples[method_id] = {}
    for arm in config["arms"]:
        arm_id = arm["arm_id"]
        methods["LTM"][arm_id], samples["LTM"][arm_id] = _run_ltm_arm(config, arm)
        for width in config["simulation"]["ctm_cell_widths_m"]:
            method_id = f"CTM_{int(width)}m"
            methods[method_id][arm_id], samples[method_id][arm_id] = _run_ctm_arm(
                config, arm, float(width)
            )

    curve_names = list(config["comparison"]["common_curves"])
    comparisons: dict[str, dict[str, Any]] = {}
    analytical_times = {
        "primary_exit_receiving_restriction_at_diverge_seconds": analytical[
            "primary_exit_front_reaches_diverge_seconds"
        ],
        "trunk_receiving_restriction_at_merge_seconds": analytical[
            "trunk_front_reaches_merge_seconds"
        ],
    }
    for method_id in ("CTM_50m", "CTM_25m"):
        comparisons[method_id] = {}
        for arm in config["arms"]:
            arm_id = arm["arm_id"]
            row: dict[str, Any] = {
                "curve_max_absolute_differences_vehicles": _curve_differences(
                    samples[method_id][arm_id], samples["LTM"][arm_id], curve_names
                )
            }
            if arm_id == "EVENT_RECOVERY":
                candidate = methods[method_id][arm_id]
                reference = methods["LTM"][arm_id]
                candidate_times = {
                    "primary_exit_receiving_restriction_at_diverge_seconds": candidate[
                        "diverge_restriction"
                    ]["onset_seconds"],
                    "trunk_receiving_restriction_at_merge_seconds": candidate[
                        "merge_restriction"
                    ]["onset_seconds"],
                }
                reference_times = {
                    "primary_exit_receiving_restriction_at_diverge_seconds": reference[
                        "diverge_restriction"
                    ]["onset_seconds"],
                    "trunk_receiving_restriction_at_merge_seconds": reference[
                        "merge_restriction"
                    ]["onset_seconds"],
                }
                row["timing_absolute_differences_to_ltm_seconds"] = {
                    key: (
                        None
                        if candidate_times[key] is None or reference_times[key] is None
                        else abs(float(candidate_times[key]) - float(reference_times[key]))
                    )
                    for key in analytical_times
                }
                row["timing_absolute_errors_to_analytical_seconds"] = {
                    key: (
                        None
                        if candidate_times[key] is None
                        else abs(float(candidate_times[key]) - analytical_times[key])
                    )
                    for key in analytical_times
                }
            comparisons[method_id][arm_id] = row

    criteria = config["criteria"]
    all_runs = [run for method in methods.values() for run in method.values()]
    no_event_runs = [method["NO_EVENT"] for method in methods.values()]
    event_runs = [method["EVENT_RECOVERY"] for method in methods.values()]
    event_order = {
        method_id: {
            "diverge_seconds": method["EVENT_RECOVERY"]["diverge_restriction"][
                "onset_seconds"
            ],
            "merge_seconds": method["EVENT_RECOVERY"]["merge_restriction"][
                "onset_seconds"
            ],
        }
        for method_id, method in methods.items()
    }
    ltm_event = methods["LTM"]["EVENT_RECOVERY"]
    ltm_errors = {
        "primary": abs(
            float(ltm_event["diverge_restriction"]["onset_seconds"])
            - analytical_times["primary_exit_receiving_restriction_at_diverge_seconds"]
        )
        if ltm_event["diverge_restriction"]["onset_seconds"] is not None
        else None,
        "merge": abs(
            float(ltm_event["merge_restriction"]["onset_seconds"])
            - analytical_times["trunk_receiving_restriction_at_merge_seconds"]
        )
        if ltm_event["merge_restriction"]["onset_seconds"] is not None
        else None,
    }
    fine_curves = comparisons["CTM_25m"]
    coarse_curves = comparisons["CTM_50m"]
    fine_not_worse: dict[str, bool] = {}
    for arm in config["arms"]:
        arm_id = arm["arm_id"]
        for curve in curve_names:
            fine_not_worse[f"{arm_id}:curve:{curve}"] = (
                fine_curves[arm_id]["curve_max_absolute_differences_vehicles"][curve]
                <= coarse_curves[arm_id]["curve_max_absolute_differences_vehicles"][curve]
                + float(criteria["fine_not_worse_absolute_tolerance"])
            )
    for key in analytical_times:
        fine_value = fine_curves["EVENT_RECOVERY"][
            "timing_absolute_errors_to_analytical_seconds"
        ][key]
        coarse_value = coarse_curves["EVENT_RECOVERY"][
            "timing_absolute_errors_to_analytical_seconds"
        ][key]
        fine_not_worse[f"EVENT_RECOVERY:timing:{key}"] = (
            fine_value is not None
            and coarse_value is not None
            and fine_value
            <= coarse_value + float(criteria["fine_not_worse_absolute_tolerance"])
        )
    tail_recovery = {
        method_id: _tail_recovery(
            method_samples["NO_EVENT"],
            method_samples["EVENT_RECOVERY"],
            tail_start_seconds=float(criteria["tail_start_seconds"]),
            tail_end_seconds=float(criteria["tail_end_seconds"]),
        )
        for method_id, method_samples in samples.items()
    }
    planned_budget = config["execution_budget"]
    realized_budget = _realized_budget(config, methods)

    def timing_check(method_id: str, primary_limit: str, merge_limit: str) -> bool:
        row = comparisons[method_id]["EVENT_RECOVERY"][
            "timing_absolute_errors_to_analytical_seconds"
        ]
        primary = row["primary_exit_receiving_restriction_at_diverge_seconds"]
        merge = row["trunk_receiving_restriction_at_merge_seconds"]
        return (
            primary is not None
            and merge is not None
            and primary <= float(criteria[primary_limit])
            and merge <= float(criteria[merge_limit])
        )

    checks = {
        "execution_budget_matches": realized_budget == planned_budget,
        "mass_ledgers": max(run["maximum_relative_ledger_error"] for run in all_runs)
        <= float(criteria["open_boundary_relative_ledger_error_max"]),
        "hard_constraints": max(run["hard_violation_count"] for run in all_runs)
        <= int(criteria["hard_violation_count_max"]),
        "no_event_has_no_diverge_or_merge_restriction": all(
            run["diverge_restriction"]["onset_seconds"] is None
            and run["merge_restriction"]["onset_seconds"] is None
            for run in no_event_runs
        ),
        "no_event_has_no_source_boundary_restriction": all(
            all(row["onset_seconds"] is None for row in run["source_boundary_restrictions"].values())
            for run in no_event_runs
        ),
        "event_has_strict_diverge_then_merge_order": all(
            row["diverge_seconds"] is not None
            and row["merge_seconds"] is not None
            and row["diverge_seconds"] < row["merge_seconds"]
            and row["merge_seconds"] - row["diverge_seconds"]
            >= float(criteria["diverge_to_merge_restriction_interval_seconds_min"])
            for row in event_order.values()
        ),
        "event_merge_is_continuously_restricted_before_recovery": all(
            run["merge_restriction"]["continuous_until_pre_recovery_end"]
            and run["merge_restriction"]["duration_before_pre_recovery_end_seconds"]
            >= float(criteria["merge_restriction_duration_before_2100_seconds_min"])
            for run in event_runs
        ),
        "ltm_timing_matches_analytical_reference": (
            ltm_errors["primary"] is not None
            and ltm_errors["merge"] is not None
            and ltm_errors["primary"]
            <= float(criteria["ltm_primary_diverge_onset_absolute_error_seconds_max"])
            and ltm_errors["merge"]
            <= float(criteria["ltm_merge_onset_absolute_error_seconds_max"])
        ),
        "ctm_25m_timing_matches_analytical_reference": timing_check(
            "CTM_25m",
            "ctm_25m_primary_diverge_onset_absolute_error_seconds_max",
            "ctm_25m_merge_onset_absolute_error_seconds_max",
        ),
        "ctm_50m_timing_matches_analytical_reference": timing_check(
            "CTM_50m",
            "ctm_50m_primary_diverge_onset_absolute_error_seconds_max",
            "ctm_50m_merge_onset_absolute_error_seconds_max",
        ),
        "ctm_25m_curves_within_tolerance": max(
            value
            for arm in fine_curves.values()
            for value in arm["curve_max_absolute_differences_vehicles"].values()
        )
        <= float(criteria["ctm_25m_per_curve_max_absolute_difference_vehicles"]),
        "ctm_50m_curves_within_tolerance": max(
            value
            for arm in coarse_curves.values()
            for value in arm["curve_max_absolute_differences_vehicles"].values()
        )
        <= float(criteria["ctm_50m_per_curve_max_absolute_difference_vehicles"]),
        "ctm_25m_not_worse_for_each_curve_and_time": all(fine_not_worse.values()),
        "event_internal_storage_recovers_throughout_tail": max(
            row["maximum_absolute_event_minus_no_event_vehicles"]
            for row in tail_recovery.values()
        )
        <= float(criteria["tail_event_excess_internal_storage_absolute_max_vehicles"]),
    }
    status = "DEVELOPMENT_COMPLETED" if all(checks.values()) else "DEVELOPMENT_HOLD"
    summary = {
        "design_id": config["design_id"],
        "status": status,
        "source_commit": source_commit,
        "environment": {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "python": sys.version,
            "numpy": np.__version__,
        },
        "analytical_reference_recomputed": analytical,
        "runs": methods,
        "comparisons_to_independent_ltm": comparisons,
        "event_restriction_order": event_order,
        "ltm_timing_absolute_errors_to_analytical_seconds": ltm_errors,
        "fine_not_worse_by_arm_curve_and_time": fine_not_worse,
        "tail_recovery": tail_recovery,
        "execution_budget": {"planned": planned_budget, "realized": realized_budget},
        "checks": checks,
        "server_execution_confirmed": True,
        "elapsed_wall_seconds": time.time() - started,
        "claim_boundary": config["claim_boundary"],
    }
    _write_json(output_dir / "run-summary.json", summary)
    (output_dir / "run.log").write_text(
        f"status={status} checks={_compact_json(checks)}\n",
        encoding="utf-8",
    )
    return 0 if status == "DEVELOPMENT_COMPLETED" else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    arguments = parser.parse_args()
    return run(
        arguments.config.resolve(),
        arguments.output_dir.resolve(),
        arguments.source_commit,
        arguments.server_execution_ack,
    )


if __name__ == "__main__":
    raise SystemExit(main())
