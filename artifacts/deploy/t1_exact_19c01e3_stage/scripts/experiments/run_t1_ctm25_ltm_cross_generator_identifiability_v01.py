#!/usr/bin/env python3
"""Run the fixed T1 CTM25-reference to independent-LTM finite probe."""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import platform
import socket
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, TextIO

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "t1_ctm25_ltm_cross_generator_finite_identifiability_v0.1.json"
)
FINITE_RUNNER_PATH = (
    ROOT / "scripts" / "experiments" / "run_t1_sparse_async_finite_identifiability_v01.py"
)
PHYSICAL_RUNNER_PATH = ROOT / "scripts" / "run_t1_physical_merge_diverge_ltm_ctm_v01.py"


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise ImportError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


FINITE_RUNNER = _load_module("t1_sparse_async_finite_runner", FINITE_RUNNER_PATH)
PHYSICAL_RUNNER = _load_module("t1_physical_merge_diverge_runner", PHYSICAL_RUNNER_PATH)
SENSOR_ORDER = tuple(FINITE_RUNNER.SENSOR_ORDER)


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


def _on_grid_target_index(
    config: dict[str, Any], candidates: list[dict[str, Any]]
) -> int:
    target = config["finite_candidate_space"]["on_grid_target_parameter"]
    matching = [
        index
        for index, candidate in enumerate(candidates)
        if float(candidate["plateau_supply_fraction_of_capacity"])
        == float(target["plateau_supply_fraction_of_capacity"])
        and int(candidate["recovery_start_seconds"])
        == int(target["recovery_start_seconds"])
        and int(candidate["recovery_duration_seconds"])
        == int(target["recovery_duration_seconds"])
    ]
    if len(matching) != 1:
        raise ValueError("the on-grid target must occur exactly once in the candidate table")
    return matching[0]


def compatible_candidate_indices_against_reference(
    candidate_observations: np.ndarray,
    *,
    reference_observations: np.ndarray,
    available: np.ndarray,
    tolerance_vehicles: float,
) -> list[int]:
    """Compare every LTM candidate with an explicitly external CTM reference."""

    candidates = np.asarray(candidate_observations, dtype=np.float64)
    reference = np.asarray(reference_observations, dtype=np.float64)
    availability = np.asarray(available, dtype=bool)
    if candidates.ndim != 3 or candidates.shape[1:] != reference.shape:
        raise ValueError("candidate observations and external reference shape differ")
    if reference.shape != availability.shape:
        raise ValueError("external reference and availability shape differ")
    if not np.any(availability):
        raise ValueError("a compatible set cannot be evaluated with no available cells")
    if not np.all(np.isfinite(candidates)) or not np.all(np.isfinite(reference)):
        raise ValueError("candidate and external reference observations must be finite")
    tolerance = float(tolerance_vehicles)
    if not np.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("compatibility tolerance must be finite and nonnegative")
    differences = np.abs(candidates[:, availability] - reference[availability])
    compatible = np.all(differences <= tolerance + 1e-12, axis=1)
    return np.flatnonzero(compatible).astype(int).tolist()


def _max_residuals_against_reference(
    candidate_observations: np.ndarray,
    reference_observations: np.ndarray,
    available: np.ndarray,
) -> np.ndarray:
    candidates = np.asarray(candidate_observations, dtype=np.float64)
    reference = np.asarray(reference_observations, dtype=np.float64)
    availability = np.asarray(available, dtype=bool)
    if candidates.ndim != 3 or candidates.shape[1:] != reference.shape:
        raise ValueError("candidate observations and external reference shape differ")
    if availability.shape != reference.shape or not np.any(availability):
        raise ValueError("availability must select external reference cells")
    return np.max(
        np.abs(candidates[:, availability] - reference[availability]), axis=1
    )


def _information_set_rows(
    config: dict[str, Any],
    candidates: list[dict[str, Any]],
    candidate_observations: np.ndarray,
    reference_observations: np.ndarray,
    sparse_mask: Any,
    *,
    design: str,
    on_grid_target_index: int,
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
        compatible = compatible_candidate_indices_against_reference(
            candidate_observations,
            reference_observations=reference_observations,
            available=available,
            tolerance_vehicles=tolerance,
        )
        maximum_residuals = _max_residuals_against_reference(
            candidate_observations, reference_observations, available
        )
        minimax_value = float(np.min(maximum_residuals))
        minimax_indices = np.flatnonzero(
            np.isclose(maximum_residuals, minimax_value, rtol=0.0, atol=1e-12)
        ).astype(int).tolist()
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
                "parameter_projections": FINITE_RUNNER._parameter_projections(
                    compatible, candidates
                ),
                "on_grid_target_is_compatible": on_grid_target_index in compatible,
                "on_grid_target_maximum_absolute_residual_vehicles": float(
                    maximum_residuals[on_grid_target_index]
                ),
                "candidate_maximum_absolute_residual_vehicles": [
                    float(value) for value in maximum_residuals
                ],
                "minimax_explanatory_diagnostic": {
                    "maximum_absolute_residual_vehicles": minimax_value,
                    "candidate_ids": [
                        candidates[index]["candidate_id"] for index in minimax_indices
                    ],
                    "does_not_change_classification": True,
                },
            }
        )
    return rows, cell_checks


def _sets_are_nested(rows: list[dict[str, Any]]) -> bool:
    return all(
        set(later["compatible_candidate_indices"]).issubset(
            set(earlier["compatible_candidate_indices"])
        )
        for earlier, later in zip(rows, rows[1:])
    )


def _full_sets_are_subsets_of_sparse(
    full_rows: list[dict[str, Any]], sparse_rows: list[dict[str, Any]]
) -> bool:
    return all(
        set(full["compatible_candidate_indices"]).issubset(
            set(sparse["compatible_candidate_indices"])
        )
        for full, sparse in zip(full_rows, sparse_rows, strict=True)
    )


def _classify_final_sets(
    full_rows: list[dict[str, Any]],
    sparse_rows: list[dict[str, Any]],
    *,
    on_grid_target_index: int,
) -> str:
    full_final = list(full_rows[-1]["compatible_candidate_indices"])
    sparse_final = list(sparse_rows[-1]["compatible_candidate_indices"])
    if not full_final:
        return "CROSS_GENERATOR_FULL_REFERENCE_EMPTY"
    if on_grid_target_index not in full_final:
        return "CROSS_GENERATOR_FULL_REFERENCE_PARAMETER_COMPENSATION"
    if full_final != [on_grid_target_index]:
        return "CROSS_GENERATOR_FULL_REFERENCE_TARGET_NONUNIQUE"
    if sparse_final != [on_grid_target_index]:
        return "CROSS_GENERATOR_FULL_TARGET_SINGLETON_SPARSE_NONUNIQUE"
    return "CROSS_GENERATOR_SPARSE_TARGET_SINGLETON"


def _ctm_samples_to_minute_observations(
    samples: dict[str, np.ndarray], config: dict[str, Any]
) -> np.ndarray:
    """Take exact differences of sampled CTM cumulative curves at minute bounds."""

    times = np.asarray(samples["time_seconds"], dtype=np.float64)
    if times.ndim != 1 or times.size == 0 or not np.all(np.isfinite(times)):
        raise ValueError("CTM sampled times must be a finite non-empty vector")
    if np.any(np.diff(times) <= 0.0):
        raise ValueError("CTM sampled times must be strictly increasing")
    simulation = config["simulation"]
    start = float(simulation["observation_start_seconds"])
    end = float(simulation["observation_end_seconds"])
    interval = float(simulation["observation_interval_seconds"])
    boundary_count = int(round((end - start) / interval)) + 1
    boundaries = start + interval * np.arange(boundary_count, dtype=np.float64)
    indices: list[int] = []
    for boundary in boundaries:
        matches = np.flatnonzero(np.isclose(times, boundary, rtol=0.0, atol=1e-12))
        if matches.size != 1:
            raise ValueError("CTM sampled curves do not contain every minute boundary")
        indices.append(int(matches[0]))

    def curve(name: str) -> np.ndarray:
        values = np.asarray(samples[name], dtype=np.float64)
        if values.shape != times.shape or not np.all(np.isfinite(values)):
            raise ValueError(f"CTM cumulative curve {name} is invalid")
        return values

    cumulative = np.column_stack(
        (
            curve("cumulative_PRIMARY_sink_discharge_vehicles"),
            curve("cumulative_BYPASS_sink_discharge_vehicles"),
            curve("cumulative_diverge_PRIMARY_vehicles"),
            curve("cumulative_merge_SOURCE_A_vehicles")
            + curve("cumulative_merge_SOURCE_B_vehicles"),
            curve("cumulative_SOURCE_A_admission_vehicles")
            + curve("cumulative_SOURCE_B_admission_vehicles"),
        )
    )
    observations = np.diff(cumulative[np.asarray(indices, dtype=np.int64)], axis=0)
    expected_shape = (
        int(config["observation_operator"]["expected_time_bin_count"]),
        int(config["observation_operator"]["sensor_count"]),
    )
    tolerance = float(config["physical_validity"]["numerical_tolerance"])
    if observations.shape != expected_shape:
        raise ValueError("CTM minute observation shape differs from the contract")
    if not np.all(np.isfinite(observations)) or np.any(observations < -tolerance):
        raise ValueError("CTM minute observations must be finite and nonnegative")
    return observations


def _ctm_reference_arm(config: dict[str, Any]) -> dict[str, Any]:
    target = config["finite_candidate_space"]["on_grid_target_parameter"]
    recovery_start = int(target["recovery_start_seconds"])
    recovery_end = recovery_start + int(target["recovery_duration_seconds"])
    return {
        "arm_id": "EVENT_RECOVERY",
        "primary_sink_supply_profile": "plateau_then_linear_recovery_to_full_capacity",
        "event_location": config["base_physics"]["event_location_is_known"],
        "onset_seconds": int(config["base_physics"]["event_onset_seconds_is_known"]),
        "plateau_end_seconds": recovery_start,
        "recovery_end_seconds": recovery_end,
        "plateau_supply_fraction_of_capacity": float(
            target["plateau_supply_fraction_of_capacity"]
        ),
        "recovered_supply_fraction_of_capacity": float(
            config["finite_candidate_space"]["recovered_supply_fraction_of_capacity"]
        ),
        "linear_recovery_step_value": "mean_supply_over_interval_not_left_endpoint",
    }


def _run_ctm_reference(
    config: dict[str, Any], base_config: dict[str, Any]
) -> tuple[np.ndarray, dict[str, Any]]:
    ctm_config = copy.deepcopy(base_config)
    ctm_config["simulation"]["duration_seconds"] = int(
        config["simulation"]["duration_seconds"]
    )
    ctm_config["simulation"]["duration_minutes"] = (
        float(config["simulation"]["duration_seconds"]) / 60.0
    )
    ctm_config["simulation"]["time_step_seconds"] = float(
        config["simulation"]["time_step_seconds"]
    )
    cell_width = float(config["generators"]["reference_observations"]["cell_width_m"])
    summary, samples = PHYSICAL_RUNNER._run_ctm_arm(
        ctm_config, _ctm_reference_arm(config), cell_width
    )
    return _ctm_samples_to_minute_observations(samples, config), summary


def _run_ltm_candidate(
    config: dict[str, Any],
    base_config: dict[str, Any],
    candidate: dict[str, Any],
) -> tuple[np.ndarray, dict[str, Any], dict[str, int]]:
    source_rates, sink_rates = FINITE_RUNNER._boundary_rates(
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


def _validate_reused_contract(
    config: dict[str, Any], finite_config: dict[str, Any]
) -> None:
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
        "parameter_order",
        "plateau_supply_fraction_of_capacity",
        "recovery_start_seconds",
        "recovery_duration_seconds",
        "candidate_count",
        "recovered_supply_fraction_of_capacity",
        "recovery_profile",
    ):
        if config["finite_candidate_space"][key] != finite_config[
            "finite_candidate_space"
        ][key]:
            raise ValueError(f"reused candidate-space field differs: {key}")
    if config["finite_candidate_space"]["on_grid_target_parameter"] != finite_config[
        "finite_candidate_space"
    ]["true_parameter"]:
        raise ValueError("the CTM on-grid target differs from the prior finite truth")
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
        raise ValueError("the sparse/full information designs differ")
    if config["issue_times_seconds"] != finite_config["issue_times_seconds"]:
        raise ValueError("the issue times differ")
    if config["issue_step_indices_relative_to_first_measurement_end"] != finite_config[
        "issue_step_indices_relative_to_first_measurement_end"
    ]:
        raise ValueError("the issue-time indices differ")
    if config["compatibility"]["absolute_tolerance_vehicles"] != finite_config[
        "compatibility"
    ]["absolute_tolerance_vehicles"]:
        raise ValueError("the half-vehicle compatibility tolerance differs")


def _expected_budget(config: dict[str, Any], candidate_count: int) -> dict[str, Any]:
    steps = int(config["simulation"]["duration_seconds"])
    bins = int(config["observation_operator"]["expected_time_bin_count"])
    sensors = int(config["observation_operator"]["sensor_count"])
    ctm_cells = 5 * int(
        round(500.0 / float(config["generators"]["reference_observations"]["cell_width_m"]))
    )
    full_slots = sum(
        int(value)
        for value in config["information_designs"][
            "full_zero_delay_reference"
        ]["expected_available_slot_count_by_issue_time"].values()
    )
    sparse_slots = sum(
        int(value)
        for value in config["information_designs"]["sparse_async"][
            "expected_available_slot_count_by_issue_time"
        ].values()
    )
    ltm_steps = candidate_count * steps
    return {
        "reference_ctm_run_count": 1,
        "candidate_ltm_run_count": candidate_count,
        "total_run_count": candidate_count + 1,
        "solver_steps_per_run": steps,
        "total_solver_steps": ltm_steps + steps,
        "ltm_solver_steps": ltm_steps,
        "ltm_link_count": 5,
        "ltm_link_steps": 5 * ltm_steps,
        "ltm_sending_and_receiving_evaluations": 10 * ltm_steps,
        "ltm_internal_node_steps": 2 * ltm_steps,
        "ltm_external_boundary_steps": 4 * ltm_steps,
        "ctm_solver_steps": steps,
        "ctm_cell_width_m": float(
            config["generators"]["reference_observations"]["cell_width_m"]
        ),
        "ctm_cell_count": ctm_cells,
        "ctm_cell_updates": ctm_cells * steps,
        "ctm_internal_node_steps": 2 * steps,
        "ctm_external_boundary_steps": 4 * steps,
        "total_internal_node_steps": 2 * (ltm_steps + steps),
        "total_external_boundary_steps": 4 * (ltm_steps + steps),
        "generated_minute_candidate_cells": candidate_count * bins * sensors,
        "generated_minute_reference_cells": bins * sensors,
        "generated_minute_total_cells": (candidate_count + 1) * bins * sensors,
        "full_information_candidate_cell_checks": candidate_count * full_slots,
        "sparse_async_candidate_cell_checks": candidate_count * sparse_slots,
        "total_candidate_cell_checks": candidate_count * (full_slots + sparse_slots),
        "traffic_random_seed_count": 0,
        "mask_seed_count": 1,
    }


def _validate_contract(
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], int, dict[str, Any], Any]:
    reuse = config["reuse_contract"]
    finite_path = ROOT / reuse["finite_design_config_path"]
    base_path = ROOT / reuse["base_physics_config_path"]
    finite_config = json.loads(finite_path.read_text(encoding="utf-8"))
    base_config = json.loads(base_path.read_text(encoding="utf-8"))
    _validate_reused_contract(config, finite_config)
    if config["execution_policy"]["allowed_output_files"] != [
        "run.log",
        "run-summary.json",
    ]:
        raise ValueError("allowed output files differ from the compact artifact contract")
    if float(config["generators"]["reference_observations"]["cell_width_m"]) != 25.0:
        raise ValueError("the external CTM reference must use the fixed 25 m grid")
    if 25.0 not in [
        float(value) for value in base_config["simulation"]["ctm_cell_widths_m"]
    ]:
        raise ValueError("the base T1 contract does not contain the 25 m CTM grid")
    candidates = FINITE_RUNNER.candidate_table(config)
    target_index = _on_grid_target_index(config, candidates)
    expected_budget = _expected_budget(config, len(candidates))
    if config["execution_budget"] != expected_budget:
        raise ValueError("the fixed execution budget differs from the derived budget")
    target = config["finite_candidate_space"]["on_grid_target_parameter"]
    event_arm = next(
        row for row in base_config["arms"] if row["arm_id"] == "EVENT_RECOVERY"
    )
    if (
        int(event_arm["onset_seconds"])
        != int(config["base_physics"]["event_onset_seconds_is_known"])
        or float(event_arm["plateau_supply_fraction_of_capacity"])
        != float(target["plateau_supply_fraction_of_capacity"])
        or int(event_arm["plateau_end_seconds"])
        != int(target["recovery_start_seconds"])
        or int(event_arm["recovery_end_seconds"] - event_arm["plateau_end_seconds"])
        != int(target["recovery_duration_seconds"])
    ):
        raise ValueError("the CTM target event differs from the established T1 event arm")
    sparse_mask = FINITE_RUNNER.build_sparse_mask(config)
    return candidates, target_index, base_config, sparse_mask


def _compact_ctm_diagnostics(summary: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "method",
        "arm_id",
        "maximum_absolute_ledger_error_vehicles",
        "maximum_relative_ledger_error",
        "hard_violation_count",
        "nonfinite_value_count",
        "source_request_decomposition_residual_max_vehicles",
        "node_conservation_residual_max_vehicles",
        "full_fifo_turning_ratio_error_max",
        "peak_total_internal_storage_vehicles",
        "peak_total_internal_storage_time_seconds",
        "budget",
        "cell_width_m",
        "cells_per_link",
        "cfl",
        "elapsed_wall_seconds",
    )
    return {field: summary[field] for field in fields}


def run_experiment(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    candidates, target_index, base_config, sparse_mask = _validate_contract(config)
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    started = time.perf_counter()
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", experiment_id=config["experiment_id"])
        try:
            reference_observations, ctm_summary = _run_ctm_reference(
                config, base_config
            )
            if (
                ctm_summary["method"] != "GODUNOV_CTM"
                or float(ctm_summary["cell_width_m"]) != 25.0
            ):
                raise ValueError("the external reference is not the fixed 25 m CTM")
            ctm_diagnostics = _compact_ctm_diagnostics(ctm_summary)
            if int(ctm_summary["hard_violation_count"]) > int(
                config["physical_validity"]["hard_violation_count_max"]
            ):
                raise ValueError("the external CTM reference has a hard physical violation")
            if float(ctm_summary["maximum_relative_ledger_error"]) > float(
                config["physical_validity"][
                    "maximum_open_boundary_relative_ledger_error"
                ]
            ):
                raise ValueError("the external CTM reference exceeds the ledger tolerance")
            _log(
                log_handle,
                "CTM_REFERENCE_COMPLETED",
                cell_width_m=ctm_summary["cell_width_m"],
                hard_violation_count=ctm_summary["hard_violation_count"],
                maximum_relative_ledger_error=ctm_summary[
                    "maximum_relative_ledger_error"
                ],
            )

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
                observations, physical, candidate_budget = _run_ltm_candidate(
                    config, base_config, candidate
                )
                candidate_observations[index] = observations
                for key, value in candidate_budget.items():
                    ltm_totals[key] += int(value)
                candidate_diagnostics.append(
                    {
                        **candidate,
                        **physical,
                        "elapsed_wall_seconds": time.perf_counter() - candidate_started,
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

            sparse_rows, sparse_checks = _information_set_rows(
                config,
                candidates,
                candidate_observations,
                reference_observations,
                sparse_mask,
                design="sparse_async",
                on_grid_target_index=target_index,
            )
            full_rows, full_checks = _information_set_rows(
                config,
                candidates,
                candidate_observations,
                reference_observations,
                sparse_mask,
                design="full_zero_delay_reference",
                on_grid_target_index=target_index,
            )
            sets_nested = _sets_are_nested(sparse_rows) and _sets_are_nested(full_rows)
            full_subset_sparse = _full_sets_are_subsets_of_sparse(full_rows, sparse_rows)

            ctm_budget = ctm_summary["budget"]
            ctm_cells = int(sum(int(value) for value in ctm_summary["cells_per_link"]))
            steps = int(config["simulation"]["duration_seconds"])
            realized_budget = {
                "reference_ctm_run_count": 1,
                "candidate_ltm_run_count": len(candidates),
                "total_run_count": len(candidates) + 1,
                "solver_steps_per_run": steps,
                "total_solver_steps": ltm_totals["solver_steps"]
                + int(ctm_budget["solver_steps"]),
                "ltm_solver_steps": ltm_totals["solver_steps"],
                "ltm_link_count": 5,
                "ltm_link_steps": ltm_totals["link_steps"],
                "ltm_sending_and_receiving_evaluations": ltm_totals[
                    "sending_and_receiving_evaluations"
                ],
                "ltm_internal_node_steps": ltm_totals["internal_node_steps"],
                "ltm_external_boundary_steps": ltm_totals[
                    "external_boundary_steps"
                ],
                "ctm_solver_steps": int(ctm_budget["solver_steps"]),
                "ctm_cell_width_m": float(ctm_summary["cell_width_m"]),
                "ctm_cell_count": ctm_cells,
                "ctm_cell_updates": int(ctm_budget["ctm_cell_updates"]),
                "ctm_internal_node_steps": 2 * int(ctm_budget["solver_steps"]),
                "ctm_external_boundary_steps": 4 * int(ctm_budget["solver_steps"]),
                "total_internal_node_steps": ltm_totals["internal_node_steps"]
                + 2 * int(ctm_budget["solver_steps"]),
                "total_external_boundary_steps": ltm_totals[
                    "external_boundary_steps"
                ]
                + 4 * int(ctm_budget["solver_steps"]),
                "generated_minute_candidate_cells": int(candidate_observations.size),
                "generated_minute_reference_cells": int(reference_observations.size),
                "generated_minute_total_cells": int(candidate_observations.size)
                + int(reference_observations.size),
                "full_information_candidate_cell_checks": full_checks,
                "sparse_async_candidate_cell_checks": sparse_checks,
                "total_candidate_cell_checks": full_checks + sparse_checks,
                "traffic_random_seed_count": 0,
                "mask_seed_count": 1,
            }
            if realized_budget != config["execution_budget"]:
                raise ValueError("realized execution budget differs from the fixed budget")

            if not sets_nested or not full_subset_sparse:
                status = "TECHNICAL_INVALID"
            else:
                status = _classify_final_sets(
                    full_rows,
                    sparse_rows,
                    on_grid_target_index=target_index,
                )
            observed = sparse_mask.observed_array()
            delays = sparse_mask.delay_array()
            mask_records = [
                {
                    "time_bin_index": int(time_index),
                    "sensor_index": int(sensor_index),
                    "sensor_id": SENSOR_ORDER[int(sensor_index)],
                    "delay_steps": int(delays[time_index, sensor_index]),
                }
                for time_index, sensor_index in np.argwhere(observed)
            ]
            result_summary: dict[str, Any] = {
                "schema_version": config["schema_version"],
                "experiment_id": config["experiment_id"],
                "status": status,
                "source_commit": source_commit,
                "host_environment": {
                    "hostname": socket.gethostname(),
                    "operating_system": platform.system(),
                    "python_version": platform.python_version(),
                    "numpy_version": np.__version__,
                },
                "reference_generator": {
                    "method": "GODUNOV_CTM",
                    "cell_width_m": 25.0,
                    "external_to_candidate_tensor": True,
                    "physical_diagnostics": ctm_diagnostics,
                },
                "candidate_generator": "INDEPENDENT_CUMULATIVE_CURVE_LTM",
                "candidate_table": candidates,
                "on_grid_target_index": target_index,
                "on_grid_target_id": candidates[target_index]["candidate_id"],
                "sparse_mask": {
                    "identification_status": sparse_mask.identification_status,
                    "realised_observed_fraction": sparse_mask.realised_observed_fraction,
                    "records": mask_records,
                },
                "information_sets": {
                    "sparse_async": sparse_rows,
                    "full_zero_delay_reference": full_rows,
                },
                "checks": {
                    "sets_are_nested_as_information_accumulates": sets_nested,
                    "full_information_sets_are_subsets_of_sparse_sets": full_subset_sparse,
                    "full_terminal_set_equals_on_grid_target": full_rows[-1][
                        "compatible_candidate_indices"
                    ]
                    == [target_index],
                    "sparse_terminal_set_equals_on_grid_target": sparse_rows[-1][
                        "compatible_candidate_indices"
                    ]
                    == [target_index],
                    "minimax_diagnostics_do_not_change_classification": True,
                },
                "realized_budget": realized_budget,
                "candidate_physical_diagnostics": candidate_diagnostics,
                "elapsed_wall_seconds": time.perf_counter() - started,
                "claim_boundary": config["claim_boundary"],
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
        description="Run the fixed T1 CTM25-to-LTM cross-generator finite probe."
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
