#!/usr/bin/env python3
"""Run the staged T1 supply-loss versus demand-contraction probe."""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import platform
import socket
import sys
import time
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, TextIO

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "t1_supply_demand_mechanism_confusion_v0.2.json"
)
CROSS_RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_ctm25_ltm_cross_generator_identifiability_v01.py"
)


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise ImportError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


CROSS_RUNNER = _load_module("t1_cross_generator_runner_v01", CROSS_RUNNER_PATH)
FINITE_RUNNER = CROSS_RUNNER.FINITE_RUNNER
PHYSICAL_RUNNER = CROSS_RUNNER.PHYSICAL_RUNNER
SENSOR_ORDER = tuple(FINITE_RUNNER.SENSOR_ORDER)
MECHANISM_SUPPLY = "SUPPLY_LOSS"
MECHANISM_DEMAND = "FLOW_EQUIVALENT_DEMAND_CONTRACTION"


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


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, **fields}) + "\n")
    handle.flush()


def _require_server_execution(
    config: dict[str, Any], server_execution_ack: str
) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution is restricted to the declared server OS")
    if server_execution_ack != policy["required_server_acknowledgement"]:
        raise RuntimeError("the explicit server-execution acknowledgement is absent")


def candidate_table(config: dict[str, Any]) -> list[dict[str, Any]]:
    space = config["finite_profile_space"]
    mechanisms = config["mechanism_library"]["mechanism_order"]
    scale = float(
        config["mechanism_library"]["flow_equivalent_demand_contraction"][
            "multiplier_scale"
        ]
    )
    rows: list[dict[str, Any]] = []
    for mechanism in mechanisms:
        for remaining, recovery_start, recovery_duration in product(
            space["plateau_supply_fraction_descriptor"],
            space["recovery_start_seconds"],
            space["recovery_duration_seconds"],
        ):
            severity = int(round(100.0 * float(remaining)))
            prefix = "SUPPLY" if mechanism == MECHANISM_SUPPLY else "DEMAND_EQ"
            row: dict[str, Any] = {
                "candidate_id": (
                    f"{prefix}_R{severity:02d}_START{int(recovery_start):04d}_"
                    f"DURATION{int(recovery_duration):04d}"
                ),
                "mechanism": mechanism,
                "plateau_supply_fraction_descriptor": float(remaining),
                "recovery_start_seconds": int(recovery_start),
                "recovery_duration_seconds": int(recovery_duration),
            }
            if mechanism == MECHANISM_DEMAND:
                row["plateau_demand_multiplier"] = min(
                    1.0, scale * float(remaining)
                )
            rows.append(row)
    expected = int(config["mechanism_library"]["candidate_count"])
    if len(rows) != expected:
        raise ValueError("mechanism candidate count differs from the contract")
    if len({row["candidate_id"] for row in rows}) != len(rows):
        raise ValueError("mechanism candidate identifiers are not unique")
    return rows


def _target_indices(
    config: dict[str, Any], candidates: list[dict[str, Any]]
) -> dict[str, int]:
    target_ids = config["mechanism_library"]["target_candidate_ids"]
    index_by_id = {row["candidate_id"]: index for index, row in enumerate(candidates)}
    if set(target_ids) != {MECHANISM_SUPPLY, MECHANISM_DEMAND}:
        raise ValueError("both mechanism target identifiers must be declared")
    if any(candidate_id not in index_by_id for candidate_id in target_ids.values()):
        raise ValueError("a declared mechanism target is absent from the candidate table")
    return {
        mechanism: index_by_id[candidate_id]
        for mechanism, candidate_id in target_ids.items()
    }


def _supply_factor_at_time(
    profile: dict[str, Any], config: dict[str, Any], time_seconds: float
) -> float:
    onset = float(config["base_physics"]["event_onset_seconds_is_known"])
    recovery_start = float(profile["recovery_start_seconds"])
    recovery_end = recovery_start + float(profile["recovery_duration_seconds"])
    reduced = float(profile["plateau_supply_fraction_descriptor"])
    recovered = float(
        config["finite_profile_space"]["recovered_supply_fraction_of_capacity"]
    )
    time_seconds = float(time_seconds)
    if time_seconds < onset or time_seconds >= recovery_end:
        return recovered
    if time_seconds < recovery_start:
        return reduced
    fraction = (time_seconds - recovery_start) / (recovery_end - recovery_start)
    return reduced + (recovered - reduced) * fraction


def _transformed_profile_interval_mean(
    profile: dict[str, Any],
    config: dict[str, Any],
    *,
    interval_start_seconds: float,
    interval_seconds: float,
    transform: Callable[[float], float],
    kink_supply_factors: tuple[float, ...] = (),
) -> float:
    """Integrate a transformed piecewise-affine profile exactly by its kinks."""

    start = float(interval_start_seconds)
    duration = float(interval_seconds)
    if not np.isfinite(start) or not np.isfinite(duration) or duration <= 0.0:
        raise ValueError("profile interval must have finite start and positive duration")
    end = start + duration
    onset = float(config["base_physics"]["event_onset_seconds_is_known"])
    recovery_start = float(profile["recovery_start_seconds"])
    recovery_end = recovery_start + float(profile["recovery_duration_seconds"])
    reduced = float(profile["plateau_supply_fraction_descriptor"])
    recovered = float(
        config["finite_profile_space"]["recovered_supply_fraction_of_capacity"]
    )
    boundaries = [start, end]
    for boundary in (onset, recovery_start, recovery_end):
        if start < boundary < end:
            boundaries.append(boundary)
    for kink in kink_supply_factors:
        kink = float(kink)
        if reduced < kink < recovered:
            crossing = recovery_start + (recovery_end - recovery_start) * (
                (kink - reduced) / (recovered - reduced)
            )
            if start < crossing < end:
                boundaries.append(crossing)
    boundaries = sorted(set(boundaries))
    integral = 0.0
    for left, right in zip(boundaries, boundaries[1:]):
        midpoint = 0.5 * (left + right)
        integral += (right - left) * transform(
            _supply_factor_at_time(profile, config, midpoint)
        )
    return integral / duration


def supply_factor_interval_mean(
    profile: dict[str, Any],
    config: dict[str, Any],
    *,
    interval_start_seconds: float,
    interval_seconds: float,
) -> float:
    return _transformed_profile_interval_mean(
        profile,
        config,
        interval_start_seconds=interval_start_seconds,
        interval_seconds=interval_seconds,
        transform=float,
    )


def demand_multiplier_interval_mean(
    profile: dict[str, Any],
    config: dict[str, Any],
    *,
    interval_start_seconds: float,
    interval_seconds: float,
) -> float:
    scale = float(
        config["mechanism_library"]["flow_equivalent_demand_contraction"][
            "multiplier_scale"
        ]
    )
    return _transformed_profile_interval_mean(
        profile,
        config,
        interval_start_seconds=interval_start_seconds,
        interval_seconds=interval_seconds,
        transform=lambda supply: min(1.0, scale * supply),
        kink_supply_factors=(1.0 / scale,),
    )


def _supply_limited_total_throughput_fraction_interval_mean(
    profile: dict[str, Any],
    config: dict[str, Any],
    *,
    interval_start_seconds: float,
    interval_seconds: float,
) -> float:
    total_demand = float(
        config["base_physics"]["baseline_total_source_demand_fraction_of_capacity"]
    )
    primary_ratio = float(config["base_physics"]["primary_turning_ratio"])
    return _transformed_profile_interval_mean(
        profile,
        config,
        interval_start_seconds=interval_start_seconds,
        interval_seconds=interval_seconds,
        transform=lambda supply: min(total_demand, supply / primary_ratio),
        kink_supply_factors=(total_demand * primary_ratio,),
    )


def _unique_profiles(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in candidates if row["mechanism"] == MECHANISM_SUPPLY]


def _analytic_screen(
    config: dict[str, Any],
    base_config: dict[str, Any],
    candidates: list[dict[str, Any]],
    sparse_mask: Any,
) -> dict[str, Any]:
    """Run formula-only identity, local-rank, and fixed-mask support checks."""

    screen = config["analytic_screen"]
    tolerance = float(screen["absolute_tolerance"])
    dt = float(config["simulation"]["time_step_seconds"])
    steps = int(float(config["simulation"]["duration_seconds"]) / dt)
    total_demand = float(
        config["base_physics"]["baseline_total_source_demand_fraction_of_capacity"]
    )
    maximum_identity_error = 0.0
    evaluated_intervals = 0
    for profile in _unique_profiles(candidates):
        for step in range(steps):
            start = step * dt
            demand_equivalent = total_demand * demand_multiplier_interval_mean(
                profile,
                config,
                interval_start_seconds=start,
                interval_seconds=dt,
            )
            supply_limited = (
                _supply_limited_total_throughput_fraction_interval_mean(
                    profile,
                    config,
                    interval_start_seconds=start,
                    interval_seconds=dt,
                )
            )
            maximum_identity_error = max(
                maximum_identity_error, abs(demand_equivalent - supply_limited)
            )
            evaluated_intervals += 1

    fd = base_config["fundamental_diagram"]
    capacity = FINITE_RUNNER.triangular_capacity(
        float(fd["free_flow_speed_mps"]),
        float(fd["congestion_wave_speed_mps"]),
        float(fd["jam_density_vehicles_per_m"]),
    )
    observation_interval = float(config["simulation"]["observation_interval_seconds"])
    jacobian = np.asarray(
        [
            [observation_interval * capacity, 0.0],
            [0.0, observation_interval * total_demand * capacity],
        ],
        dtype=np.float64,
    )
    rank = int(np.linalg.matrix_rank(jacobian))
    determinant = float(np.linalg.det(jacobian))

    issue_time = int(screen["sparse_support_issue_time_seconds"])
    issue_index = int(
        config["issue_step_indices_relative_to_first_measurement_end"][str(issue_time)]
    )
    available = np.asarray(sparse_mask.available_by(issue_index), dtype=bool)
    upstream_indices = [
        SENSOR_ORDER.index(channel) for channel in screen["required_upstream_channels"]
    ]
    downstream_indices = [
        SENSOR_ORDER.index(channel) for channel in screen["required_downstream_channels"]
    ]
    upstream_present = bool(np.any(available[:, upstream_indices]))
    downstream_present = bool(np.any(available[:, downstream_indices]))
    interval = int(config["simulation"]["observation_interval_seconds"])
    first_measurement_end = int(config["simulation"]["observation_start_seconds"]) + interval
    available_records = [
        {
            "measurement_end_seconds": first_measurement_end + int(row) * interval,
            "sensor_id": SENSOR_ORDER[int(column)],
        }
        for row, column in np.argwhere(available)
    ]
    identity_passed = maximum_identity_error <= tolerance
    rank_passed = rank == int(screen["required_rank"]) and determinant > tolerance
    sparse_support_passed = upstream_present and downstream_present
    return {
        "passed": identity_passed and rank_passed and sparse_support_passed,
        "traffic_evolution_call_count": 0,
        "flow_equivalence_identity": {
            "passed": identity_passed,
            "profile_count": len(_unique_profiles(candidates)),
            "evaluated_interval_count": evaluated_intervals,
            "maximum_absolute_error_in_capacity_fraction": maximum_identity_error,
            "absolute_tolerance": tolerance,
        },
        "local_pre_spillback_rank": {
            "passed": rank_passed,
            "jacobian": jacobian.tolist(),
            "rank": rank,
            "required_rank": int(screen["required_rank"]),
            "determinant": determinant,
        },
        "fixed_sparse_support": {
            "passed": sparse_support_passed,
            "issue_time_seconds": issue_time,
            "available_slot_count": int(np.count_nonzero(available)),
            "upstream_channel_present": upstream_present,
            "downstream_channel_present": downstream_present,
            "available_records": available_records,
        },
    }


def _parameter_projections(
    compatible: list[int], candidates: list[dict[str, Any]]
) -> dict[str, list[Any]]:
    return {
        "mechanism": sorted(
            {str(candidates[index]["mechanism"]) for index in compatible}
        ),
        "plateau_supply_fraction_descriptor": sorted(
            {
                float(candidates[index]["plateau_supply_fraction_descriptor"])
                for index in compatible
            }
        ),
        "recovery_start_seconds": sorted(
            {int(candidates[index]["recovery_start_seconds"]) for index in compatible}
        ),
        "recovery_duration_seconds": sorted(
            {
                int(candidates[index]["recovery_duration_seconds"])
                for index in compatible
            }
        ),
    }


def _information_set_rows(
    config: dict[str, Any],
    candidates: list[dict[str, Any]],
    candidate_observations: np.ndarray,
    reference_observations: np.ndarray,
    sparse_mask: Any,
    *,
    design: str,
    correct_target_index: int,
) -> tuple[list[dict[str, Any]], int]:
    tolerance = float(config["compatibility"]["absolute_tolerance_vehicles"])
    sensor_count = int(config["observation_operator"]["sensor_count"])
    rows: list[dict[str, Any]] = []
    cell_checks = 0
    for issue_time in config["issue_times_seconds"]:
        issue_index = int(
            config["issue_step_indices_relative_to_first_measurement_end"][
                str(issue_time)
            ]
        )
        if design == "sparse_async":
            available = sparse_mask.available_by(issue_index)
        elif design == "full_zero_delay_reference":
            available = np.zeros(reference_observations.shape, dtype=bool)
            available[: issue_index + 1, :sensor_count] = True
        else:
            raise ValueError("unknown information design")
        compatible = CROSS_RUNNER.compatible_candidate_indices_against_reference(
            candidate_observations,
            reference_observations=reference_observations,
            available=available,
            tolerance_vehicles=tolerance,
        )
        maximum_residuals = CROSS_RUNNER._max_residuals_against_reference(
            candidate_observations, reference_observations, available
        )
        minimax_value = float(np.min(maximum_residuals))
        minimax_indices = np.flatnonzero(
            np.isclose(maximum_residuals, minimax_value, rtol=0.0, atol=1e-12)
        ).astype(int).tolist()
        target_residual = float(maximum_residuals[correct_target_index])
        cell_count = int(np.count_nonzero(available))
        cell_checks += cell_count * len(candidates)
        rows.append(
            {
                "issue_time_seconds": int(issue_time),
                "available_slot_count": cell_count,
                "compatible_candidate_count": len(compatible),
                "compatible_candidate_ids": [
                    candidates[index]["candidate_id"] for index in compatible
                ],
                "compatible_candidate_indices": compatible,
                "parameter_projections": _parameter_projections(
                    compatible, candidates
                ),
                "correct_target_is_compatible": correct_target_index in compatible,
                "correct_target_maximum_absolute_residual_vehicles": target_residual,
                "correct_target_tolerance_slack_vehicles": tolerance - target_residual,
                "candidate_maximum_absolute_residual_vehicles": [
                    float(value) for value in maximum_residuals
                ],
                "minimax_explanatory_diagnostic": {
                    "maximum_absolute_residual_vehicles": minimax_value,
                    "candidate_ids": [
                        candidates[index]["candidate_id"]
                        for index in minimax_indices
                    ],
                    "does_not_change_classification": True,
                },
            }
        )
    return rows, cell_checks


def _boundary_rates_for_candidate(
    config: dict[str, Any],
    base_config: dict[str, Any],
    candidate: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray]:
    simulation = config["simulation"]
    dt = float(simulation["time_step_seconds"])
    steps = int(float(simulation["duration_seconds"]) / dt)
    fd = base_config["fundamental_diagram"]
    capacity = FINITE_RUNNER.triangular_capacity(
        float(fd["free_flow_speed_mps"]),
        float(fd["congestion_wave_speed_mps"]),
        float(fd["jam_density_vehicles_per_m"]),
    )
    source_fractions = np.asarray(
        [
            float(row["scheduled_demand_fraction_of_capacity"])
            for row in base_config["network"]["external_sources"]
        ],
        dtype=np.float64,
    )
    source_rates = np.empty((steps, 2), dtype=np.float64)
    sink_rates = np.empty((steps, 2), dtype=np.float64)
    for step in range(steps):
        start = step * dt
        if candidate["mechanism"] == MECHANISM_SUPPLY:
            source_rates[step] = capacity * source_fractions
            sink_rates[step, 0] = capacity * supply_factor_interval_mean(
                candidate,
                config,
                interval_start_seconds=start,
                interval_seconds=dt,
            )
        elif candidate["mechanism"] == MECHANISM_DEMAND:
            multiplier = demand_multiplier_interval_mean(
                candidate,
                config,
                interval_start_seconds=start,
                interval_seconds=dt,
            )
            source_rates[step] = capacity * source_fractions * multiplier
            sink_rates[step, 0] = capacity
        else:
            raise ValueError("unknown candidate mechanism")
        sink_rates[step, 1] = capacity
    return source_rates, sink_rates


def _run_ltm_candidate(
    config: dict[str, Any],
    base_config: dict[str, Any],
    candidate: dict[str, Any],
) -> tuple[np.ndarray, dict[str, Any], dict[str, int]]:
    source_rates, sink_rates = _boundary_rates_for_candidate(
        config, base_config, candidate
    )
    fd = base_config["fundamental_diagram"]
    simulation = config["simulation"]
    result = FINITE_RUNNER.run_empty_merge_diverge_ltm(
        link_lengths_m=FINITE_RUNNER._base_link_lengths(base_config),
        free_flow_speed_mps=float(fd["free_flow_speed_mps"]),
        congestion_wave_speed_mps=float(fd["congestion_wave_speed_mps"]),
        jam_density_vehicles_per_m=float(fd["jam_density_vehicles_per_m"]),
        dt_seconds=float(simulation["time_step_seconds"]),
        steps=int(simulation["duration_seconds"]),
        source_demand_rates_vehicles_per_second=source_rates,
        sink_supply_rates_vehicles_per_second=sink_rates,
    )
    physical = FINITE_RUNNER._physical_diagnostics(config, result)
    observations = FINITE_RUNNER._candidate_observations(config, result)
    budget = {
        "solver_steps": int(result.solver_steps),
        "link_steps": int(result.ltm_link_steps),
        "sending_and_receiving_evaluations": int(
            result.sending_and_receiving_evaluations
        ),
        "internal_node_steps": int(result.ltm_node_steps),
        "external_boundary_steps": int(result.ltm_boundary_steps),
    }
    return observations, physical, budget


def _supply_ctm_arm(config: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    recovery_start = float(profile["recovery_start_seconds"])
    return {
        "arm_id": "EVENT_RECOVERY",
        "primary_sink_supply_profile": "plateau_then_linear_recovery_to_full_capacity",
        "event_location": config["base_physics"]["supply_event_location_is_known"],
        "onset_seconds": int(config["base_physics"]["event_onset_seconds_is_known"]),
        "plateau_end_seconds": recovery_start,
        "recovery_end_seconds": recovery_start
        + float(profile["recovery_duration_seconds"]),
        "plateau_supply_fraction_of_capacity": float(
            profile["plateau_supply_fraction_descriptor"]
        ),
        "recovered_supply_fraction_of_capacity": float(
            config["finite_profile_space"]["recovered_supply_fraction_of_capacity"]
        ),
        "linear_recovery_step_value": "mean_supply_over_interval_not_left_endpoint",
    }


def _demand_ctm_summary_and_samples(
    config: dict[str, Any],
    ctm_config: dict[str, Any],
    profile: dict[str, Any],
    cell_width_m: float,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """Reuse the established CTM network and replace only source signals."""

    started = time.perf_counter()
    no_event_arm = {
        "arm_id": "NO_EVENT",
        "primary_sink_supply_profile": "constant_one",
    }
    base_model, links = PHYSICAL_RUNNER._build_ctm_model(
        ctm_config, no_event_arm, cell_width_m
    )
    dt = float(ctm_config["simulation"]["time_step_seconds"])
    steps = int(ctm_config["simulation"]["duration_seconds"] / dt)
    capacity = float(
        ctm_config["fundamental_diagram"]["derived_capacity_vehicles_per_s"]
    )
    source_fractions = {
        row["downstream_link_id"]: float(
            row["scheduled_demand_fraction_of_capacity"]
        )
        for row in ctm_config["network"]["external_sources"]
    }

    def source_signal(time_seconds: float, *, fraction: float) -> float:
        return capacity * fraction * demand_multiplier_interval_mean(
            profile,
            config,
            interval_start_seconds=float(time_seconds),
            interval_seconds=dt,
        )

    model = PHYSICAL_RUNNER.SynchronousNetworkCTM(
        links=base_model.links,
        junctions=base_model.junctions,
        dt=base_model.dt,
        source_demands={
            source_id: (
                lambda time_seconds, fraction=fraction: source_signal(
                    time_seconds, fraction=fraction
                )
            )
            for source_id, fraction in source_fractions.items()
        },
        sink_supplies=base_model.sink_supplies,
        mass_balance_tolerance=base_model.mass_balance_tolerance,
        require_acyclic=base_model.require_acyclic,
    )
    initial = {
        link.link_id: np.zeros(link.n_cells, dtype=np.float64) for link in links
    }
    result = model.run(initial, steps=steps)
    source_request = np.column_stack(
        [
            np.asarray(result.source_demand_history[link_id]) * dt
            for link_id in PHYSICAL_RUNNER.SOURCE_IDS
        ]
    )
    source_admission = np.column_stack(
        [
            np.asarray(result.source_inflows[link_id]) * dt
            for link_id in PHYSICAL_RUNNER.SOURCE_IDS
        ]
    )
    source_rejected = source_request - source_admission
    sink_supply = np.column_stack(
        [
            np.asarray(result.sink_supply_history[link_id]) * dt
            for link_id in PHYSICAL_RUNNER.SINK_IDS
        ]
    )
    sink_discharge = np.column_stack(
        [
            np.asarray(result.sink_outflows[link_id]) * dt
            for link_id in PHYSICAL_RUNNER.SINK_IDS
        ]
    )
    merge_raw = np.empty((steps, 2), dtype=np.float64)
    merge_actual = np.empty((steps, 2), dtype=np.float64)
    diverge_raw = np.empty(steps, dtype=np.float64)
    diverge_actual = np.empty(steps, dtype=np.float64)
    diverge_outgoing = np.empty((steps, 2), dtype=np.float64)
    node_residual = np.empty((steps, 2), dtype=np.float64)
    for index, records in enumerate(result.node_flow_history):
        merge_record = records[PHYSICAL_RUNNER.MERGE_ID]
        diverge_record = records[PHYSICAL_RUNNER.DIVERGE_ID]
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
            np.sum(np.asarray(result.link_densities[link.link_id]), axis=1)
            * link.dx
            for link in links
        ]
    )
    density_violations = sum(
        int(
            np.count_nonzero(
                np.asarray(result.link_densities[link.link_id]) < -1e-10
            )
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
    summary_arm = {
        "arm_id": MECHANISM_DEMAND,
        "primary_sink_supply_profile": "constant_one",
    }
    return PHYSICAL_RUNNER._summarize_histories(
        config=ctm_config,
        arm=summary_arm,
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


def _run_ctm_reference(
    config: dict[str, Any],
    base_config: dict[str, Any],
    mechanism: str,
    profile: dict[str, Any],
) -> tuple[np.ndarray, dict[str, Any]]:
    ctm_config = copy.deepcopy(base_config)
    ctm_config["simulation"]["duration_seconds"] = int(
        config["simulation"]["duration_seconds"]
    )
    ctm_config["simulation"]["duration_minutes"] = float(
        config["simulation"]["duration_seconds"]
    ) / 60.0
    ctm_config["simulation"]["time_step_seconds"] = float(
        config["simulation"]["time_step_seconds"]
    )
    cell_width = float(
        config["generators"]["stage_b_external_references"]["cell_width_m"]
    )
    if mechanism == MECHANISM_SUPPLY:
        summary, samples = PHYSICAL_RUNNER._run_ctm_arm(
            ctm_config, _supply_ctm_arm(config, profile), cell_width
        )
    elif mechanism == MECHANISM_DEMAND:
        summary, samples = _demand_ctm_summary_and_samples(
            config, ctm_config, profile, cell_width
        )
    else:
        raise ValueError("unknown CTM reference mechanism")
    observations = CROSS_RUNNER._ctm_samples_to_minute_observations(samples, config)
    return observations, summary


def _expected_budget(config: dict[str, Any], *, include_stage_b: bool) -> dict[str, Any]:
    candidate_count = int(config["mechanism_library"]["candidate_count"])
    reference_count = 2 if include_stage_b else 0
    steps = int(config["simulation"]["duration_seconds"])
    bins = int(config["observation_operator"]["expected_time_bin_count"])
    sensors = int(config["observation_operator"]["sensor_count"])
    cell_width = float(
        config["generators"]["stage_b_external_references"]["cell_width_m"]
    )
    ctm_cells = 5 * int(round(500.0 / cell_width))
    full_slots = sum(
        int(value)
        for value in config["information_designs"]["full_zero_delay_reference"][
            "expected_available_slot_count_by_issue_time"
        ].values()
    )
    sparse_slots = sum(
        int(value)
        for value in config["information_designs"]["sparse_async"][
            "expected_available_slot_count_by_issue_time"
        ].values()
    )
    ltm_steps = candidate_count * steps
    ctm_steps = reference_count * steps
    internal_full = 2 * candidate_count * full_slots
    internal_sparse = 2 * candidate_count * sparse_slots
    external_full = reference_count * candidate_count * full_slots
    external_sparse = reference_count * candidate_count * sparse_slots
    return {
        "reference_ctm_run_count": reference_count,
        "candidate_ltm_run_count": candidate_count,
        "total_run_count": candidate_count + reference_count,
        "solver_steps_per_run": steps,
        "total_solver_steps": ltm_steps + ctm_steps,
        "ltm_solver_steps": ltm_steps,
        "ltm_link_count": 5,
        "ltm_link_steps": 5 * ltm_steps,
        "ltm_sending_and_receiving_evaluations": 10 * ltm_steps,
        "ltm_internal_node_steps": 2 * ltm_steps,
        "ltm_external_boundary_steps": 4 * ltm_steps,
        "ctm_solver_steps": ctm_steps,
        "ctm_cell_width_m": cell_width,
        "ctm_cell_count_per_run": ctm_cells,
        "ctm_cell_updates": ctm_cells * ctm_steps,
        "ctm_internal_node_steps": 2 * ctm_steps,
        "ctm_external_boundary_steps": 4 * ctm_steps,
        "total_internal_node_steps": 2 * (ltm_steps + ctm_steps),
        "total_external_boundary_steps": 4 * (ltm_steps + ctm_steps),
        "generated_minute_candidate_cells": candidate_count * bins * sensors,
        "generated_minute_reference_cells": reference_count * bins * sensors,
        "generated_minute_total_cells": (
            candidate_count + reference_count
        )
        * bins
        * sensors,
        "internal_full_information_candidate_cell_checks": internal_full,
        "internal_sparse_async_candidate_cell_checks": internal_sparse,
        "external_full_information_candidate_cell_checks": external_full,
        "external_sparse_async_candidate_cell_checks": external_sparse,
        "total_candidate_cell_checks": (
            internal_full + internal_sparse + external_full + external_sparse
        ),
        "traffic_random_seed_count": 0,
        "mask_seed_count": 1,
    }


def _validate_contract(
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, int], dict[str, Any], Any]:
    reuse = config["reuse_contract"]
    finite_config = json.loads(
        (ROOT / reuse["finite_design_config_path"]).read_text(encoding="utf-8")
    )
    cross_config = json.loads(
        (ROOT / reuse["cross_generator_config_path"]).read_text(encoding="utf-8")
    )
    base_config = json.loads(
        (ROOT / reuse["base_physics_config_path"]).read_text(encoding="utf-8")
    )
    if config["execution_policy"]["allowed_output_files"] != [
        "run.log",
        "run-summary.json",
    ]:
        raise ValueError("allowed outputs differ from the compact artifact contract")
    if config["mechanism_library"]["mechanism_order"] != [
        MECHANISM_SUPPLY,
        MECHANISM_DEMAND,
    ]:
        raise ValueError("the two-mechanism order differs from the frozen contract")
    if int(
        config["generators"]["stage_a_candidate_library"]["run_count"]
    ) != int(config["mechanism_library"]["candidate_count"]):
        raise ValueError("the Stage A run count differs from the candidate count")
    if int(
        config["generators"]["stage_b_external_references"]["run_count"]
    ) != 2:
        raise ValueError("Stage B must contain exactly two CTM references")
    if config["generators"]["stage_b_external_references"]["mechanisms"] != [
        MECHANISM_SUPPLY,
        MECHANISM_DEMAND,
    ]:
        raise ValueError("the Stage B reference mechanisms differ")
    if not config["generators"][
        "stage_b_references_must_be_external_to_candidate_tensor"
    ]:
        raise ValueError("Stage B references must be external to the LTM tensor")
    if tuple(config["observation_operator"]["sensor_order"]) != SENSOR_ORDER:
        raise ValueError("the five observation channels or their order differ")
    for key in (
        "duration_seconds",
        "time_step_seconds",
        "observation_start_seconds",
        "observation_end_seconds",
        "observation_interval_seconds",
        "observation_interval_semantics",
    ):
        if config["simulation"][key] != finite_config["simulation"][key]:
            raise ValueError(f"reused simulation field differs: {key}")
    for key in (
        "expected_time_bin_count",
        "sensor_count",
        "expected_slot_count",
        "sensor_order",
        "event_preceding_common_history_is_excluded_from_mask",
    ):
        if config["observation_operator"][key] != finite_config[
            "observation_operator"
        ][key]:
            raise ValueError(f"reused observation field differs: {key}")
    if config["information_designs"] != finite_config["information_designs"]:
        raise ValueError("the fixed sparse/full information designs differ")
    if config["issue_times_seconds"] != finite_config["issue_times_seconds"]:
        raise ValueError("the fixed issue times differ")
    if config["issue_step_indices_relative_to_first_measurement_end"] != finite_config[
        "issue_step_indices_relative_to_first_measurement_end"
    ]:
        raise ValueError("the fixed issue-time clock differs")
    if config["compatibility"]["absolute_tolerance_vehicles"] != finite_config[
        "compatibility"
    ]["absolute_tolerance_vehicles"]:
        raise ValueError("the fixed half-vehicle tolerance differs")
    if config["physical_validity"] != finite_config["physical_validity"]:
        raise ValueError("the fixed physical-validity contract differs")
    profile_space = config["finite_profile_space"]
    finite_space = finite_config["finite_candidate_space"]
    for new_key, old_key in (
        ("plateau_supply_fraction_descriptor", "plateau_supply_fraction_of_capacity"),
        ("recovery_start_seconds", "recovery_start_seconds"),
        ("recovery_duration_seconds", "recovery_duration_seconds"),
    ):
        if profile_space[new_key] != finite_space[old_key]:
            raise ValueError(f"reused finite profile field differs: {new_key}")
    target = profile_space["target_descriptor"]
    old_target = finite_space["true_parameter"]
    if (
        float(target["plateau_supply_fraction_descriptor"])
        != float(old_target["plateau_supply_fraction_of_capacity"])
        or int(target["recovery_start_seconds"])
        != int(old_target["recovery_start_seconds"])
        or int(target["recovery_duration_seconds"])
        != int(old_target["recovery_duration_seconds"])
    ):
        raise ValueError("the target profile differs from the established T1 target")
    if float(
        config["generators"]["stage_b_external_references"]["cell_width_m"]
    ) != float(cross_config["generators"]["reference_observations"]["cell_width_m"]):
        raise ValueError("the Stage B CTM grid differs from the established 25 m grid")
    source_fractions = [
        float(row["scheduled_demand_fraction_of_capacity"])
        for row in base_config["network"]["external_sources"]
    ]
    if source_fractions != [
        float(config["base_physics"]["baseline_source_demand_fraction_of_capacity_per_source"])
    ] * 2:
        raise ValueError("baseline source demand differs from the established T1 physics")
    turning = [
        float(value) for value in base_config["network"]["diverge"]["turning_ratios"]
    ]
    if turning != [
        float(config["base_physics"]["primary_turning_ratio"]),
        float(config["base_physics"]["bypass_turning_ratio"]),
    ]:
        raise ValueError("turning ratios differ from the established T1 physics")
    if not np.isclose(sum(source_fractions), 0.75, rtol=0.0, atol=1e-15):
        raise ValueError("baseline total source demand is not 0.75 capacity")
    if not np.isclose(
        sum(source_fractions),
        float(
            config["base_physics"][
                "baseline_total_source_demand_fraction_of_capacity"
            ]
        ),
        rtol=0.0,
        atol=1e-15,
    ):
        raise ValueError("recorded total source demand differs from the T1 network")
    expected_scale = 1.0 / (
        float(
            config["base_physics"][
                "baseline_total_source_demand_fraction_of_capacity"
            ]
        )
        * float(config["base_physics"]["primary_turning_ratio"])
    )
    if not np.isclose(
        float(
            config["mechanism_library"]["flow_equivalent_demand_contraction"][
                "multiplier_scale"
            ]
        ),
        expected_scale,
        rtol=0.0,
        atol=1e-15,
    ):
        raise ValueError("the demand mapping is not flow-equivalent to supply loss")
    event_arm = next(
        row for row in base_config["arms"] if row["arm_id"] == "EVENT_RECOVERY"
    )
    if (
        int(event_arm["onset_seconds"])
        != int(config["base_physics"]["event_onset_seconds_is_known"])
        or event_arm["event_location"]
        != config["base_physics"]["supply_event_location_is_known"]
    ):
        raise ValueError("event onset or supply location differs from T1 physics")
    candidates = candidate_table(config)
    targets = _target_indices(config, candidates)
    if config["execution_budget"]["stage_a"] != _expected_budget(
        config, include_stage_b=False
    ):
        raise ValueError("the Stage A budget differs from its derivation")
    if config["execution_budget"]["maximum"] != _expected_budget(
        config, include_stage_b=True
    ):
        raise ValueError("the maximum budget differs from its derivation")
    sparse_mask = FINITE_RUNNER.build_sparse_mask(config)
    return candidates, targets, base_config, sparse_mask


def _mask_records(config: dict[str, Any], sparse_mask: Any) -> list[dict[str, Any]]:
    observed = sparse_mask.observed_array()
    delays = sparse_mask.delay_array()
    interval = int(config["simulation"]["observation_interval_seconds"])
    first_end = int(config["simulation"]["observation_start_seconds"]) + interval
    return [
        {
            "time_bin_index": int(time_index),
            "measurement_end_seconds": first_end + int(time_index) * interval,
            "sensor_index": int(sensor_index),
            "sensor_id": SENSOR_ORDER[int(sensor_index)],
            "delay_steps": int(delays[time_index, sensor_index]),
            "available_from_issue_time_seconds": (
                first_end
                + (int(time_index) + int(delays[time_index, sensor_index])) * interval
            ),
        }
        for time_index, sensor_index in np.argwhere(observed)
    ]


def _diagnostic_sets_valid(
    diagnostic: dict[str, dict[str, list[dict[str, Any]]]]
) -> bool:
    return all(
        CROSS_RUNNER._sets_are_nested(rows[design])
        for rows in diagnostic.values()
        for design in ("sparse_async", "full_zero_delay_reference")
    ) and all(
        CROSS_RUNNER._full_sets_are_subsets_of_sparse(
            rows["full_zero_delay_reference"], rows["sparse_async"]
        )
        for rows in diagnostic.values()
    )


def _stage_a_passed(
    internal: dict[str, dict[str, list[dict[str, Any]]]],
    targets: dict[str, int],
) -> bool:
    return all(
        internal[mechanism]["full_zero_delay_reference"][-1][
            "compatible_candidate_indices"
        ]
        == [targets[mechanism]]
        for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
    )


def _classify_external_results(
    candidates: list[dict[str, Any]],
    targets: dict[str, int],
    external: dict[str, dict[str, list[dict[str, Any]]]],
) -> str:
    full_final = {
        mechanism: external[mechanism]["full_zero_delay_reference"][-1][
            "compatible_candidate_indices"
        ]
        for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
    }
    sparse_final = {
        mechanism: external[mechanism]["sparse_async"][-1][
            "compatible_candidate_indices"
        ]
        for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
    }
    if any(
        not full_final[mechanism]
        or targets[mechanism] not in full_final[mechanism]
        for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
    ):
        return "CROSS_GENERATOR_ENVELOPE_EXHAUSTED"
    if any(
        any(
            candidates[index]["mechanism"] != mechanism
            for index in full_final[mechanism]
        )
        for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
    ):
        return "FULL_INFORMATION_MECHANISM_CONFUSION"
    if any(
        full_final[mechanism] != [targets[mechanism]]
        for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
    ):
        return "FULL_INFORMATION_PROFILE_PARTIAL"
    if any(
        any(
            candidates[index]["mechanism"] != mechanism
            for index in sparse_final[mechanism]
        )
        for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
    ):
        return "FULL_BIDIRECTIONAL_SINGLETON_SPARSE_MECHANISM_CONFUSION"
    if any(
        sparse_final[mechanism] != [targets[mechanism]]
        for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
    ):
        return "FULL_BIDIRECTIONAL_SINGLETON_SPARSE_PROFILE_PARTIAL"
    return "SPARSE_BIDIRECTIONAL_MECHANISM_AND_PROFILE_SINGLETON"


def _stage_a_budget(
    config: dict[str, Any],
    candidate_observations: np.ndarray,
    ltm_totals: dict[str, int],
    *,
    full_checks: int,
    sparse_checks: int,
) -> dict[str, Any]:
    expected = _expected_budget(config, include_stage_b=False)
    return {
        **expected,
        "total_solver_steps": ltm_totals["solver_steps"],
        "ltm_solver_steps": ltm_totals["solver_steps"],
        "ltm_link_steps": ltm_totals["link_steps"],
        "ltm_sending_and_receiving_evaluations": ltm_totals[
            "sending_and_receiving_evaluations"
        ],
        "ltm_internal_node_steps": ltm_totals["internal_node_steps"],
        "ltm_external_boundary_steps": ltm_totals["external_boundary_steps"],
        "total_internal_node_steps": ltm_totals["internal_node_steps"],
        "total_external_boundary_steps": ltm_totals["external_boundary_steps"],
        "generated_minute_candidate_cells": int(candidate_observations.size),
        "generated_minute_total_cells": int(candidate_observations.size),
        "internal_full_information_candidate_cell_checks": full_checks,
        "internal_sparse_async_candidate_cell_checks": sparse_checks,
        "total_candidate_cell_checks": full_checks + sparse_checks,
    }


def _maximum_budget(
    config: dict[str, Any],
    stage_a_budget: dict[str, Any],
    ctm_summaries: dict[str, dict[str, Any]],
    reference_observations: dict[str, np.ndarray],
    *,
    external_full_checks: int,
    external_sparse_checks: int,
) -> dict[str, Any]:
    ctm_steps = sum(
        int(summary["budget"]["solver_steps"])
        for summary in ctm_summaries.values()
    )
    ctm_updates = sum(
        int(summary["budget"]["ctm_cell_updates"])
        for summary in ctm_summaries.values()
    )
    expected = _expected_budget(config, include_stage_b=True)
    reference_cells = sum(int(values.size) for values in reference_observations.values())
    return {
        **expected,
        "total_solver_steps": stage_a_budget["ltm_solver_steps"] + ctm_steps,
        "ctm_solver_steps": ctm_steps,
        "ctm_cell_updates": ctm_updates,
        "ctm_internal_node_steps": 2 * ctm_steps,
        "ctm_external_boundary_steps": 4 * ctm_steps,
        "total_internal_node_steps": (
            stage_a_budget["ltm_internal_node_steps"] + 2 * ctm_steps
        ),
        "total_external_boundary_steps": (
            stage_a_budget["ltm_external_boundary_steps"] + 4 * ctm_steps
        ),
        "generated_minute_reference_cells": reference_cells,
        "generated_minute_total_cells": (
            stage_a_budget["generated_minute_candidate_cells"] + reference_cells
        ),
        "external_full_information_candidate_cell_checks": external_full_checks,
        "external_sparse_async_candidate_cell_checks": external_sparse_checks,
        "total_candidate_cell_checks": (
            stage_a_budget["internal_full_information_candidate_cell_checks"]
            + stage_a_budget["internal_sparse_async_candidate_cell_checks"]
            + external_full_checks
            + external_sparse_checks
        ),
    }


def _host_environment() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        "operating_system": platform.system(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
    }


def run_experiment(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    candidates, targets, base_config, sparse_mask = _validate_contract(config)
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    started = time.perf_counter()
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", experiment_id=config["experiment_id"])
        try:
            analytic = _analytic_screen(
                config, base_config, candidates, sparse_mask
            )
            _log(log_handle, "ANALYTIC_SCREEN_COMPLETED", passed=analytic["passed"])
            common: dict[str, Any] = {
                "schema_version": config["schema_version"],
                "experiment_id": config["experiment_id"],
                "source_commit": source_commit,
                "host_environment": _host_environment(),
                "candidate_generator": "INDEPENDENT_CUMULATIVE_CURVE_LTM",
                "candidate_table": candidates,
                "target_indices": targets,
                "target_candidate_ids": {
                    mechanism: candidates[index]["candidate_id"]
                    for mechanism, index in targets.items()
                },
                "sparse_mask": {
                    "identification_status": sparse_mask.identification_status,
                    "realised_observed_fraction": sparse_mask.realised_observed_fraction,
                    "records": _mask_records(config, sparse_mask),
                },
                "analytic_screen": analytic,
                "claim_boundary": config["claim_boundary"],
            }
            if not analytic["passed"]:
                result_summary = {
                    **common,
                    "status": "ANALYTIC_SCREEN_FAILED",
                    "stage_a_executed": False,
                    "stage_b_executed": False,
                    "realized_budget": {
                        "candidate_ltm_run_count": 0,
                        "reference_ctm_run_count": 0,
                        "total_run_count": 0,
                    },
                    "elapsed_wall_seconds": time.perf_counter() - started,
                }
            else:
                observation_shape = (
                    len(candidates),
                    int(config["observation_operator"]["expected_time_bin_count"]),
                    int(config["observation_operator"]["sensor_count"]),
                )
                candidate_observations = np.empty(observation_shape, dtype=np.float64)
                candidate_diagnostics: list[dict[str, Any]] = []
                ltm_totals = {
                    "solver_steps": 0,
                    "link_steps": 0,
                    "sending_and_receiving_evaluations": 0,
                    "internal_node_steps": 0,
                    "external_boundary_steps": 0,
                }
                for index, candidate in enumerate(candidates):
                    candidate_started = time.perf_counter()
                    observations, physical, budget = _run_ltm_candidate(
                        config, base_config, candidate
                    )
                    candidate_observations[index] = observations
                    for key, value in budget.items():
                        ltm_totals[key] += int(value)
                    candidate_diagnostics.append(
                        {
                            **candidate,
                            **physical,
                            "elapsed_wall_seconds": (
                                time.perf_counter() - candidate_started
                            ),
                        }
                    )
                    _log(
                        log_handle,
                        "LTM_CANDIDATE_COMPLETED",
                        candidate_id=candidate["candidate_id"],
                        hard_violation_count=physical["hard_violation_count"],
                        maximum_relative_ledger_error=physical[
                            "maximum_relative_ledger_error"
                        ],
                    )

                internal: dict[str, dict[str, list[dict[str, Any]]]] = {}
                internal_full_checks = 0
                internal_sparse_checks = 0
                for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND):
                    target_index = targets[mechanism]
                    reference = candidate_observations[target_index]
                    sparse_rows, sparse_checks = _information_set_rows(
                        config,
                        candidates,
                        candidate_observations,
                        reference,
                        sparse_mask,
                        design="sparse_async",
                        correct_target_index=target_index,
                    )
                    full_rows, full_checks = _information_set_rows(
                        config,
                        candidates,
                        candidate_observations,
                        reference,
                        sparse_mask,
                        design="full_zero_delay_reference",
                        correct_target_index=target_index,
                    )
                    internal[mechanism] = {
                        "reference_kind": "INTERNAL_LTM_TARGET_ROW",
                        "sparse_async": sparse_rows,
                        "full_zero_delay_reference": full_rows,
                    }
                    internal_full_checks += full_checks
                    internal_sparse_checks += sparse_checks
                stage_a_budget = _stage_a_budget(
                    config,
                    candidate_observations,
                    ltm_totals,
                    full_checks=internal_full_checks,
                    sparse_checks=internal_sparse_checks,
                )
                if stage_a_budget != config["execution_budget"]["stage_a"]:
                    raise ValueError("realized Stage A budget differs from the contract")
                internal_sets_valid = _diagnostic_sets_valid(internal)
                stage_a_passed = internal_sets_valid and _stage_a_passed(
                    internal, targets
                )
                _log(
                    log_handle,
                    "STAGE_A_COMPLETED",
                    passed=stage_a_passed,
                    ctm_run_count=0,
                )
                common.update(
                    {
                        "stage_a_executed": True,
                        "stage_a_internal_ltm_structure": internal,
                        "candidate_physical_diagnostics": candidate_diagnostics,
                    }
                )
                if not internal_sets_valid:
                    result_summary = {
                        **common,
                        "status": "TECHNICAL_INVALID",
                        "stage_b_executed": False,
                        "checks": {
                            "stage_a_sets_nested_and_full_subset_sparse": False,
                            "stage_a_terminal_targets_are_singletons": False,
                            "minimax_diagnostics_do_not_change_classification": True,
                        },
                        "realized_budget": stage_a_budget,
                        "elapsed_wall_seconds": time.perf_counter() - started,
                    }
                elif not stage_a_passed:
                    result_summary = {
                        **common,
                        "status": "STRUCTURAL_LIBRARY_CONFUSION",
                        "stage_b_executed": False,
                        "checks": {
                            "stage_a_sets_nested_and_full_subset_sparse": True,
                            "stage_a_terminal_targets_are_singletons": False,
                            "minimax_diagnostics_do_not_change_classification": True,
                        },
                        "realized_budget": stage_a_budget,
                        "elapsed_wall_seconds": time.perf_counter() - started,
                    }
                else:
                    reference_observations: dict[str, np.ndarray] = {}
                    ctm_summaries: dict[str, dict[str, Any]] = {}
                    for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND):
                        profile = candidates[targets[mechanism]]
                        observations, ctm_summary = _run_ctm_reference(
                            config, base_config, mechanism, profile
                        )
                        if (
                            ctm_summary["method"] != "GODUNOV_CTM"
                            or float(ctm_summary["cell_width_m"]) != 25.0
                        ):
                            raise ValueError(
                                "a Stage B reference is not the fixed 25 m CTM"
                            )
                        if int(ctm_summary["hard_violation_count"]) > int(
                            config["physical_validity"]["hard_violation_count_max"]
                        ):
                            raise ValueError(
                                "a Stage B CTM reference has a hard physical violation"
                            )
                        if float(
                            ctm_summary["maximum_relative_ledger_error"]
                        ) > float(
                            config["physical_validity"][
                                "maximum_open_boundary_relative_ledger_error"
                            ]
                        ):
                            raise ValueError(
                                "a Stage B CTM reference exceeds the ledger tolerance"
                            )
                        reference_observations[mechanism] = observations
                        ctm_summaries[mechanism] = ctm_summary
                        _log(
                            log_handle,
                            "CTM_REFERENCE_COMPLETED",
                            mechanism=mechanism,
                            hard_violation_count=ctm_summary["hard_violation_count"],
                            maximum_relative_ledger_error=ctm_summary[
                                "maximum_relative_ledger_error"
                            ],
                        )

                    external: dict[str, dict[str, list[dict[str, Any]]]] = {}
                    external_full_checks = 0
                    external_sparse_checks = 0
                    for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND):
                        target_index = targets[mechanism]
                        sparse_rows, sparse_checks = _information_set_rows(
                            config,
                            candidates,
                            candidate_observations,
                            reference_observations[mechanism],
                            sparse_mask,
                            design="sparse_async",
                            correct_target_index=target_index,
                        )
                        full_rows, full_checks = _information_set_rows(
                            config,
                            candidates,
                            candidate_observations,
                            reference_observations[mechanism],
                            sparse_mask,
                            design="full_zero_delay_reference",
                            correct_target_index=target_index,
                        )
                        external[mechanism] = {
                            "reference_kind": "EXTERNAL_CTM25",
                            "sparse_async": sparse_rows,
                            "full_zero_delay_reference": full_rows,
                        }
                        external_full_checks += full_checks
                        external_sparse_checks += sparse_checks
                    maximum_budget = _maximum_budget(
                        config,
                        stage_a_budget,
                        ctm_summaries,
                        reference_observations,
                        external_full_checks=external_full_checks,
                        external_sparse_checks=external_sparse_checks,
                    )
                    if maximum_budget != config["execution_budget"]["maximum"]:
                        raise ValueError(
                            "realized maximum budget differs from the contract"
                        )
                    external_sets_valid = _diagnostic_sets_valid(external)
                    status = (
                        _classify_external_results(candidates, targets, external)
                        if external_sets_valid
                        else "TECHNICAL_INVALID"
                    )
                    envelope_details = {
                        mechanism: {
                            "full_terminal_set_empty": not bool(
                                external[mechanism]["full_zero_delay_reference"][-1][
                                    "compatible_candidate_indices"
                                ]
                            ),
                            "correct_target_in_full_terminal_set": targets[mechanism]
                            in external[mechanism]["full_zero_delay_reference"][-1][
                                "compatible_candidate_indices"
                            ],
                        }
                        for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
                    }
                    result_summary = {
                        **common,
                        "status": status,
                        "stage_b_executed": True,
                        "stage_b_external_ctm_references": {
                            mechanism: {
                                "method": "GODUNOV_CTM",
                                "cell_width_m": 25.0,
                                "external_to_candidate_tensor": True,
                                "physical_diagnostics": (
                                    CROSS_RUNNER._compact_ctm_diagnostics(
                                        ctm_summaries[mechanism]
                                    )
                                ),
                            }
                            for mechanism in (MECHANISM_SUPPLY, MECHANISM_DEMAND)
                        },
                        "stage_b_external_information_sets": external,
                        "cross_generator_envelope_details": envelope_details,
                        "checks": {
                            "stage_a_sets_nested_and_full_subset_sparse": True,
                            "stage_a_terminal_targets_are_singletons": True,
                            "stage_b_sets_nested_and_full_subset_sparse": (
                                external_sets_valid
                            ),
                            "minimax_diagnostics_do_not_change_classification": True,
                            "target_tolerance_slack_is_not_statistical_confidence": True,
                        },
                        "realized_budget": maximum_budget,
                        "elapsed_wall_seconds": time.perf_counter() - started,
                    }
        except Exception as exc:
            result_summary = {
                "schema_version": config.get("schema_version"),
                "experiment_id": config.get("experiment_id"),
                "status": "TECHNICAL_INVALID",
                "source_commit": source_commit,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "elapsed_wall_seconds": time.perf_counter() - started,
            }
        _write_json(summary_path, result_summary)
        _log(log_handle, "FINAL", status=result_summary["status"])
    return result_summary


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the staged T1 supply-loss versus demand-contraction probe."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    arguments = _parse_args(sys.argv[1:] if argv is None else argv)
    config = json.loads(arguments.config.read_text(encoding="utf-8"))
    try:
        result = run_experiment(
            config,
            output_dir=arguments.output_dir,
            source_commit=arguments.source_commit,
            server_execution_ack=arguments.server_execution_ack,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(_compact_json({"status": "TECHNICAL_INVALID", "error": str(exc)}))
        return 2
    print(
        _compact_json(
            {"status": result["status"], "output_dir": str(arguments.output_dir)}
        )
    )
    return 2 if result["status"] == "TECHNICAL_INVALID" else 0


if __name__ == "__main__":
    raise SystemExit(main())
