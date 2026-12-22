#!/usr/bin/env python3
"""Run the fixed T1 sparse-asynchronous finite-library identifiability probe."""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import socket
import sys
import time
from itertools import product
from pathlib import Path
from typing import Any, TextIO

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.observations.missingness import (  # noqa: E402
    MissingnessMechanism,
    SparseAsyncDesign,
    SparseAsyncMask,
    generate_sparse_async_mask,
)


INDEPENDENT_LTM_PATH = SRC / "cascade_pinn" / "reference" / "independent_merge_diverge_ltm.py"


def _load_independent_ltm_module() -> Any:
    module_name = "_t1_independent_merge_diverge_ltm"
    specification = importlib.util.spec_from_file_location(module_name, INDEPENDENT_LTM_PATH)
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


DEFAULT_CONFIG = (
    ROOT / "configs" / "physics" / "t1_sparse_async_finite_identifiability_v0.1.json"
)
SENSOR_ORDER = (
    "PRIMARY_SINK_DISCHARGE",
    "BYPASS_SINK_DISCHARGE",
    "DIVERGE_PRIMARY_MOVEMENT",
    "MERGE_TOTAL_INFLOW",
    "SOURCE_TOTAL_ADMISSION",
)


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


def _candidate_id(candidate: dict[str, float | int]) -> str:
    severity = int(round(100 * float(candidate["plateau_supply_fraction_of_capacity"])))
    return (
        f"R{severity:02d}_START{int(candidate['recovery_start_seconds']):04d}_"
        f"DURATION{int(candidate['recovery_duration_seconds']):04d}"
    )


def candidate_table(config: dict[str, Any]) -> list[dict[str, float | int | str]]:
    space = config["finite_candidate_space"]
    candidates: list[dict[str, float | int | str]] = []
    for remaining, recovery_start, recovery_duration in product(
        space["plateau_supply_fraction_of_capacity"],
        space["recovery_start_seconds"],
        space["recovery_duration_seconds"],
    ):
        candidate: dict[str, float | int | str] = {
            "plateau_supply_fraction_of_capacity": float(remaining),
            "recovery_start_seconds": int(recovery_start),
            "recovery_duration_seconds": int(recovery_duration),
        }
        candidate["candidate_id"] = _candidate_id(candidate)
        candidates.append(candidate)
    if len(candidates) != int(space["candidate_count"]):
        raise ValueError("finite candidate count differs from the contract")
    if len({item["candidate_id"] for item in candidates}) != len(candidates):
        raise ValueError("finite candidate identifiers are not unique")
    return candidates


def true_candidate_index(
    config: dict[str, Any], candidates: list[dict[str, float | int | str]]
) -> int:
    truth = config["finite_candidate_space"]["true_parameter"]
    matching = [
        index
        for index, candidate in enumerate(candidates)
        if float(candidate["plateau_supply_fraction_of_capacity"])
        == float(truth["plateau_supply_fraction_of_capacity"])
        and int(candidate["recovery_start_seconds"])
        == int(truth["recovery_start_seconds"])
        and int(candidate["recovery_duration_seconds"])
        == int(truth["recovery_duration_seconds"])
    ]
    if len(matching) != 1:
        raise ValueError("the true parameter must occur exactly once in the candidate table")
    return matching[0]


def primary_supply_interval_mean(
    candidate: dict[str, float | int | str],
    *,
    event_onset_seconds: float,
    recovered_fraction: float,
    interval_start_seconds: float,
    interval_seconds: float,
) -> float:
    """Return the exact mean supply factor over one aligned solver interval."""

    onset = float(event_onset_seconds)
    recovery_start = float(candidate["recovery_start_seconds"])
    recovery_end = recovery_start + float(candidate["recovery_duration_seconds"])
    reduced = float(candidate["plateau_supply_fraction_of_capacity"])
    recovered = float(recovered_fraction)
    start = float(interval_start_seconds)
    end = start + float(interval_seconds)
    if end <= onset or start >= recovery_end:
        return recovered
    if onset <= start and end <= recovery_start:
        return reduced
    if recovery_start <= start and end <= recovery_end:
        duration = recovery_end - recovery_start
        first = reduced + (recovered - reduced) * (
            (start - recovery_start) / duration
        )
        last = reduced + (recovered - reduced) * ((end - recovery_start) / duration)
        return 0.5 * (first + last)
    raise ValueError("event and recovery boundaries must align with solver intervals")


def aggregate_step_masses(step_masses: np.ndarray, bin_steps: int) -> np.ndarray:
    """Aggregate nonnegative per-step vehicle masses into fixed count intervals."""

    values = np.asarray(step_masses, dtype=np.float64)
    if values.ndim != 2 or values.shape[1] != len(SENSOR_ORDER):
        raise ValueError("step_masses must have shape (steps, five sensors)")
    if isinstance(bin_steps, bool) or not isinstance(bin_steps, (int, np.integer)):
        raise TypeError("bin_steps must be an integer")
    bin_steps = int(bin_steps)
    if bin_steps <= 0 or values.shape[0] % bin_steps != 0:
        raise ValueError("step count must be divisible by the positive bin size")
    if not np.all(np.isfinite(values)) or np.any(values < 0.0):
        raise ValueError("step masses must be finite and nonnegative")
    return values.reshape(-1, bin_steps, values.shape[1]).sum(axis=1, dtype=np.float64)


def build_sparse_mask(config: dict[str, Any]) -> SparseAsyncMask:
    specification = config["information_designs"]["sparse_async"]
    observation = config["observation_operator"]
    design = SparseAsyncDesign(
        mechanism=MissingnessMechanism(specification["mechanism"]),
        observed_fraction=float(specification["observed_fraction"]),
        seed=int(specification["seed"]),
        delay_steps=tuple(int(value) for value in specification["delay_steps"]),
    )
    mask = generate_sparse_async_mask(
        (int(observation["expected_time_bin_count"]), int(observation["sensor_count"])),
        design,
    )
    observed = mask.observed_array()
    if int(np.count_nonzero(observed)) != int(
        specification["expected_observed_slot_count"]
    ):
        raise ValueError("fixed sparse mask observed count differs")
    if observed.sum(axis=0).tolist() != specification[
        "expected_observed_slot_count_by_sensor"
    ]:
        raise ValueError("fixed sparse mask per-sensor counts differ")
    for issue_time in config["issue_times_seconds"]:
        issue_index = int(
            config["issue_step_indices_relative_to_first_measurement_end"][
                str(issue_time)
            ]
        )
        expected = int(
            specification["expected_available_slot_count_by_issue_time"][
                str(issue_time)
            ]
        )
        if int(np.count_nonzero(mask.available_by(issue_index))) != expected:
            raise ValueError("fixed sparse mask available count differs")
    return mask


def compatible_candidate_indices(
    candidate_observations: np.ndarray,
    *,
    truth_index: int,
    available: np.ndarray,
    tolerance_vehicles: float,
) -> list[int]:
    values = np.asarray(candidate_observations, dtype=np.float64)
    availability = np.asarray(available, dtype=bool)
    if values.ndim != 3 or values.shape[1:] != availability.shape:
        raise ValueError("candidate observations and availability shape differ")
    if not 0 <= truth_index < values.shape[0]:
        raise ValueError("truth_index is outside the candidate table")
    if not np.any(availability):
        raise ValueError("a compatible set cannot be evaluated with no available cells")
    if not np.all(np.isfinite(values)):
        raise ValueError("candidate observations must be finite")
    tolerance = float(tolerance_vehicles)
    if not np.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("compatibility tolerance must be finite and nonnegative")
    truth = values[truth_index]
    differences = np.abs(values[:, availability] - truth[availability])
    compatible = np.all(differences <= tolerance + 1e-12, axis=1)
    return np.flatnonzero(compatible).astype(int).tolist()


def _parameter_projections(
    compatible: list[int], candidates: list[dict[str, float | int | str]]
) -> dict[str, list[float | int]]:
    return {
        "plateau_supply_fraction_of_capacity": sorted(
            {
                float(candidates[index]["plateau_supply_fraction_of_capacity"])
                for index in compatible
            }
        ),
        "recovery_start_seconds": sorted(
            {int(candidates[index]["recovery_start_seconds"]) for index in compatible}
        ),
        "recovery_duration_seconds": sorted(
            {int(candidates[index]["recovery_duration_seconds"]) for index in compatible}
        ),
    }


def _information_set_rows(
    config: dict[str, Any],
    candidates: list[dict[str, float | int | str]],
    candidate_observations: np.ndarray,
    truth_index: int,
    sparse_mask: SparseAsyncMask,
    *,
    design: str,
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
            available = np.zeros(candidate_observations.shape[1:], dtype=bool)
            available[: issue_index + 1, :sensor_count] = True
        else:
            raise ValueError("unknown information design")
        compatible = compatible_candidate_indices(
            candidate_observations,
            truth_index=truth_index,
            available=available,
            tolerance_vehicles=tolerance,
        )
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
                "parameter_projections": _parameter_projections(compatible, candidates),
            }
        )
    return rows, cell_checks


def _sets_are_nested(rows: list[dict[str, Any]]) -> bool:
    for earlier, later in zip(rows, rows[1:]):
        if not set(later["compatible_candidate_indices"]).issubset(
            set(earlier["compatible_candidate_indices"])
        ):
            return False
    return True


def _base_link_lengths(base_config: dict[str, Any]) -> np.ndarray:
    links = base_config["network"]["links"]
    if tuple(item["link_id"] for item in links) != LINK_IDS:
        raise ValueError("base T1 link order differs from the independent LTM")
    return np.asarray([float(item["length_m"]) for item in links], dtype=np.float64)


def _boundary_rates(
    config: dict[str, Any],
    base_config: dict[str, Any],
    candidate: dict[str, float | int | str],
) -> tuple[np.ndarray, np.ndarray]:
    simulation = config["simulation"]
    steps = int(float(simulation["duration_seconds"]) / float(simulation["time_step_seconds"]))
    dt = float(simulation["time_step_seconds"])
    fd = base_config["fundamental_diagram"]
    capacity = triangular_capacity(
        float(fd["free_flow_speed_mps"]),
        float(fd["congestion_wave_speed_mps"]),
        float(fd["jam_density_vehicles_per_m"]),
    )
    if not np.isclose(
        capacity,
        float(fd["derived_capacity_vehicles_per_s"]),
        rtol=0.0,
        atol=1e-15,
    ):
        raise ValueError("base T1 derived capacity differs from the LTM formula")
    source_fractions = np.asarray(
        [
            float(item["scheduled_demand_fraction_of_capacity"])
            for item in base_config["network"]["external_sources"]
        ],
        dtype=np.float64,
    )
    source_rates = np.tile(capacity * source_fractions, (steps, 1))
    sink_rates = np.empty((steps, 2), dtype=np.float64)
    event_onset = float(config["base_physics"]["event_onset_seconds_is_known"])
    recovered = float(
        config["finite_candidate_space"]["recovered_supply_fraction_of_capacity"]
    )
    for step in range(steps):
        sink_rates[step, 0] = capacity * primary_supply_interval_mean(
            candidate,
            event_onset_seconds=event_onset,
            recovered_fraction=recovered,
            interval_start_seconds=step * dt,
            interval_seconds=dt,
        )
        sink_rates[step, 1] = capacity
    return source_rates, sink_rates


def _physical_diagnostics(
    config: dict[str, Any], result: EmptyMergeDivergeLTMResult
) -> dict[str, float | int]:
    tolerance = float(config["physical_validity"]["numerical_tolerance"])
    finite_arrays = (
        result.cumulative_entries,
        result.cumulative_exits,
        result.source_admission_mass,
        result.source_rejected_mass,
        result.sink_discharge_mass,
        result.merge_incoming_mass,
        result.diverge_outgoing_mass,
        result.link_vehicle_storage,
        result.ledger_residual,
    )
    nonfinite = sum(int(np.count_nonzero(~np.isfinite(item))) for item in finite_arrays)
    negative = sum(
        int(np.count_nonzero(item < -tolerance))
        for item in (
            result.source_admission_mass,
            result.source_rejected_mass,
            result.sink_discharge_mass,
            result.merge_incoming_mass,
            result.diverge_outgoing_mass,
            result.link_vehicle_storage,
        )
    )
    storage = int(
        np.count_nonzero(
            result.link_vehicle_storage
            > result.link_storage_vehicles[np.newaxis, :] + tolerance
        )
    )
    monotonic = int(
        np.count_nonzero(np.diff(result.cumulative_entries, axis=0) < -tolerance)
        + np.count_nonzero(np.diff(result.cumulative_exits, axis=0) < -tolerance)
    )
    hard = nonfinite + negative + storage + monotonic
    scale = max(
        1.0,
        float(np.max(np.abs(result.total_link_vehicle_storage))),
        float(np.sum(result.source_admission_mass, dtype=np.float64)),
        float(np.sum(result.sink_discharge_mass, dtype=np.float64)),
    )
    maximum_absolute_ledger = float(np.max(np.abs(result.ledger_residual)))
    relative_ledger = maximum_absolute_ledger / scale
    if hard > int(config["physical_validity"]["hard_violation_count_max"]):
        raise ValueError("a candidate LTM run has a hard physical violation")
    if relative_ledger > float(
        config["physical_validity"]["maximum_open_boundary_relative_ledger_error"]
    ):
        raise ValueError("a candidate LTM run exceeds the mass-ledger tolerance")
    return {
        "hard_violation_count": hard,
        "nonfinite_value_count": nonfinite,
        "maximum_absolute_ledger_error_vehicles": maximum_absolute_ledger,
        "maximum_relative_ledger_error": relative_ledger,
    }


def _candidate_observations(
    config: dict[str, Any], result: EmptyMergeDivergeLTMResult
) -> np.ndarray:
    step_mass = np.column_stack(
        (
            result.sink_discharge_mass[:, 0],
            result.sink_discharge_mass[:, 1],
            result.diverge_outgoing_mass[:, 0],
            np.sum(result.merge_incoming_mass, axis=1, dtype=np.float64),
            np.sum(result.source_admission_mass, axis=1, dtype=np.float64),
        )
    )
    simulation = config["simulation"]
    dt = float(simulation["time_step_seconds"])
    start = int(round(float(simulation["observation_start_seconds"]) / dt))
    end = int(round(float(simulation["observation_end_seconds"]) / dt))
    bin_steps = int(round(float(simulation["observation_interval_seconds"]) / dt))
    aggregated = aggregate_step_masses(step_mass[start:end], bin_steps)
    expected_shape = (
        int(config["observation_operator"]["expected_time_bin_count"]),
        int(config["observation_operator"]["sensor_count"]),
    )
    if aggregated.shape != expected_shape:
        raise ValueError("aggregated observation shape differs from the contract")
    return aggregated


def _validate_contract(config: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    candidates = candidate_table(config)
    truth_index = true_candidate_index(config, candidates)
    simulation = config["simulation"]
    duration = int(simulation["duration_seconds"])
    dt = float(simulation["time_step_seconds"])
    if dt != 1.0 or duration != 3600:
        raise ValueError("the fixed development duration or time step differs")
    if tuple(config["observation_operator"]["sensor_order"]) != SENSOR_ORDER:
        raise ValueError("the five observation channels or their order differ")
    first_end = int(simulation["observation_start_seconds"]) + int(
        simulation["observation_interval_seconds"]
    )
    interval = int(simulation["observation_interval_seconds"])
    for issue_time in config["issue_times_seconds"]:
        expected_index = (int(issue_time) - first_end) // interval
        recorded = int(
            config["issue_step_indices_relative_to_first_measurement_end"][
                str(issue_time)
            ]
        )
        if expected_index != recorded:
            raise ValueError("issue-time step index differs from the measurement clock")
    budget = config["execution_budget"]
    expected_steps = len(candidates) * duration
    expected = {
        "candidate_run_count": len(candidates),
        "total_solver_steps": expected_steps,
        "total_link_steps": len(LINK_IDS) * expected_steps,
        "sending_and_receiving_evaluations": 2 * len(LINK_IDS) * expected_steps,
        "total_internal_node_steps": 2 * expected_steps,
        "total_external_boundary_steps": 4 * expected_steps,
        "generated_minute_candidate_cells": (
            len(candidates)
            * int(config["observation_operator"]["expected_slot_count"])
        ),
    }
    for key, value in expected.items():
        if int(budget[key]) != value:
            raise ValueError(f"fixed execution budget differs for {key}")
    return candidates, truth_index


def run_experiment(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    started = time.perf_counter()
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", experiment_id=config["experiment_id"])
        try:
            candidates, truth_index = _validate_contract(config)
            base_path = ROOT / config["base_physics"]["config_path"]
            base_config = json.loads(base_path.read_text(encoding="utf-8"))
            sparse_mask = build_sparse_mask(config)
            observation_shape = (
                len(candidates),
                int(config["observation_operator"]["expected_time_bin_count"]),
                int(config["observation_operator"]["sensor_count"]),
            )
            observations = np.empty(observation_shape, dtype=np.float64)
            diagnostics: list[dict[str, Any]] = []
            realized = {
                "candidate_run_count": 0,
                "total_solver_steps": 0,
                "total_link_steps": 0,
                "sending_and_receiving_evaluations": 0,
                "total_internal_node_steps": 0,
                "total_external_boundary_steps": 0,
            }
            fd = base_config["fundamental_diagram"]
            simulation = config["simulation"]
            for index, candidate in enumerate(candidates):
                source_rates, sink_rates = _boundary_rates(config, base_config, candidate)
                candidate_started = time.perf_counter()
                result = run_empty_merge_diverge_ltm(
                    link_lengths_m=_base_link_lengths(base_config),
                    free_flow_speed_mps=float(fd["free_flow_speed_mps"]),
                    congestion_wave_speed_mps=float(fd["congestion_wave_speed_mps"]),
                    jam_density_vehicles_per_m=float(fd["jam_density_vehicles_per_m"]),
                    dt_seconds=float(simulation["time_step_seconds"]),
                    steps=int(simulation["duration_seconds"]),
                    source_demand_rates_vehicles_per_second=source_rates,
                    sink_supply_rates_vehicles_per_second=sink_rates,
                )
                physical = _physical_diagnostics(config, result)
                observations[index] = _candidate_observations(config, result)
                realized["candidate_run_count"] += 1
                realized["total_solver_steps"] += int(result.solver_steps)
                realized["total_link_steps"] += int(result.ltm_link_steps)
                realized["sending_and_receiving_evaluations"] += int(
                    result.sending_and_receiving_evaluations
                )
                realized["total_internal_node_steps"] += int(result.ltm_node_steps)
                realized["total_external_boundary_steps"] += int(
                    result.ltm_boundary_steps
                )
                row = {
                    **candidate,
                    **physical,
                    "elapsed_wall_seconds": time.perf_counter() - candidate_started,
                }
                diagnostics.append(row)
                _log(
                    log_handle,
                    "CANDIDATE_COMPLETED",
                    candidate_id=candidate["candidate_id"],
                    hard_violation_count=physical["hard_violation_count"],
                    maximum_relative_ledger_error=physical[
                        "maximum_relative_ledger_error"
                    ],
                )

            budget = config["execution_budget"]
            for key, value in realized.items():
                if int(budget[key]) != value:
                    raise ValueError(f"realized execution budget differs for {key}")
            generated_cells = int(observations.size)
            if generated_cells != int(budget["generated_minute_candidate_cells"]):
                raise ValueError("realized minute candidate-cell count differs")

            sparse_rows, sparse_checks = _information_set_rows(
                config,
                candidates,
                observations,
                truth_index,
                sparse_mask,
                design="sparse_async",
            )
            full_rows, full_checks = _information_set_rows(
                config,
                candidates,
                observations,
                truth_index,
                sparse_mask,
                design="full_zero_delay_reference",
            )
            if sparse_checks != int(budget["sparse_async_candidate_cell_checks"]):
                raise ValueError("sparse candidate-cell check count differs")
            if full_checks != int(budget["full_information_candidate_cell_checks"]):
                raise ValueError("full-information candidate-cell check count differs")
            if sparse_checks + full_checks != int(budget["total_candidate_cell_checks"]):
                raise ValueError("total candidate-cell check count differs")

            truth_in_all = all(
                truth_index in row["compatible_candidate_indices"]
                for row in sparse_rows + full_rows
            )
            nested = _sets_are_nested(sparse_rows) and _sets_are_nested(full_rows)
            true_remaining = float(
                config["finite_candidate_space"]["true_parameter"][
                    "plateau_supply_fraction_of_capacity"
                ]
            )
            same_severity = {
                index
                for index, candidate in enumerate(candidates)
                if float(candidate["plateau_supply_fraction_of_capacity"])
                == true_remaining
            }
            early_full = set(full_rows[0]["compatible_candidate_indices"])
            future_profiles_preserved = same_severity.issubset(early_full)
            final_full_singleton = full_rows[-1]["compatible_candidate_indices"] == [
                truth_index
            ]
            early_sparse_severity_singleton = len(
                sparse_rows[0]["parameter_projections"][
                    "plateau_supply_fraction_of_capacity"
                ]
            ) == 1
            final_sparse_singleton = sparse_rows[-1][
                "compatible_candidate_indices"
            ] == [truth_index]
            checks = {
                "truth_is_in_every_compatible_set": truth_in_all,
                "sets_are_nested_as_information_accumulates": nested,
                "all_nine_true_severity_recovery_combinations_remain_compatible_at_1500_in_full_information": future_profiles_preserved,
                "full_information_at_3600_is_singleton": final_full_singleton,
                "sparse_severity_projection_at_1500_is_singleton": early_sparse_severity_singleton,
                "sparse_joint_set_at_3600_is_singleton": final_sparse_singleton,
            }
            if not truth_in_all or not nested:
                status = "TECHNICAL_INVALID"
            elif not future_profiles_preserved:
                status = "FUTURE_INFORMATION_LEAKAGE"
            elif not final_full_singleton:
                status = "FINITE_LIBRARY_NOT_SEPARABLE_WITH_FULL_COUNTS"
            elif final_sparse_singleton:
                status = "SPARSE_ASYNC_FINITE_LIBRARY_SINGLETON"
            else:
                status = "SPARSE_ASYNC_PARTIALLY_IDENTIFIED"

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
                "candidate_table": candidates,
                "true_candidate_index": truth_index,
                "true_candidate_id": candidates[truth_index]["candidate_id"],
                "sparse_mask": {
                    "identification_status": sparse_mask.identification_status,
                    "realised_observed_fraction": sparse_mask.realised_observed_fraction,
                    "records": mask_records,
                },
                "information_sets": {
                    "sparse_async": sparse_rows,
                    "full_zero_delay_reference": full_rows,
                },
                "checks": checks,
                "realized_budget": {
                    **realized,
                    "generated_minute_candidate_cells": generated_cells,
                    "full_information_candidate_cell_checks": full_checks,
                    "sparse_async_candidate_cell_checks": sparse_checks,
                    "total_candidate_cell_checks": full_checks + sparse_checks,
                },
                "candidate_physical_diagnostics": diagnostics,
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
        description="Run the fixed T1 finite-library sparse-asynchronous identifiability probe."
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
    return 2 if result["status"] in {
        "TECHNICAL_INVALID",
        "FUTURE_INFORMATION_LEAKAGE",
    } else 0


if __name__ == "__main__":
    raise SystemExit(main())
