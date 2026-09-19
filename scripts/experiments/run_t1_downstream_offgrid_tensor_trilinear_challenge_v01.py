#!/usr/bin/env python3
"""Run the frozen downstream-only off-grid tensor challenge on a server."""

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
    / "t1_downstream_offgrid_tensor_trilinear_challenge_v0.1.json"
)
DOWNSTREAM_RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_downstream_only_upstream_observation_necessity_counterexample_v01.py"
)


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise ImportError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


DOWNSTREAM_RUNNER = _load_module(
    "t1_downstream_counterexample_source_v01", DOWNSTREAM_RUNNER_PATH
)
PARENT_RUNNER = DOWNSTREAM_RUNNER.PARENT_RUNNER
MECHANISM_SUPPLY = DOWNSTREAM_RUNNER.MECHANISM_SUPPLY
MECHANISM_DEMAND = DOWNSTREAM_RUNNER.MECHANISM_DEMAND
MECHANISMS = (MECHANISM_SUPPLY, MECHANISM_DEMAND)
DESIGNS = ("sparse_async", "full_zero_delay_reference")


class PhysicalInvalidity(RuntimeError):
    """A traffic trajectory violates a frozen physical-validity condition."""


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


def _load_json(relative_path: str) -> dict[str, Any]:
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def _axis_values(config: dict[str, Any]) -> tuple[list[float], ...]:
    tensor = config["tensor"]
    return (
        [float(value) for value in tensor["plateau_supply_fraction_descriptor"]],
        [float(value) for value in tensor["recovery_start_seconds"]],
        [float(value) for value in tensor["recovery_duration_seconds"]],
    )


def _profile_coordinates(profile: dict[str, Any]) -> tuple[float, float, float]:
    return (
        float(profile["plateau_supply_fraction_descriptor"]),
        float(profile["recovery_start_seconds"]),
        float(profile["recovery_duration_seconds"]),
    )


def _profile_cache_key(
    mechanism: str, profile: dict[str, Any]
) -> tuple[str, float, float, float]:
    coordinates = _profile_coordinates(profile)
    return (
        mechanism,
        round(coordinates[0], 12),
        round(coordinates[1], 9),
        round(coordinates[2], 9),
    )


def _candidate_row(
    config: dict[str, Any],
    mechanism: str,
    profile: dict[str, Any],
    *,
    prefix: str,
) -> dict[str, Any]:
    remaining, recovery_start, recovery_duration = _profile_coordinates(profile)
    mechanism_prefix = "SUPPLY" if mechanism == MECHANISM_SUPPLY else "DEMAND_EQ"
    row: dict[str, Any] = {
        "candidate_id": (
            f"{prefix}_{mechanism_prefix}_R{remaining:.12g}_"
            f"START{recovery_start:.12g}_DURATION{recovery_duration:.12g}"
        ),
        "mechanism": mechanism,
        "plateau_supply_fraction_descriptor": remaining,
        "recovery_start_seconds": recovery_start,
        "recovery_duration_seconds": recovery_duration,
    }
    if mechanism == MECHANISM_DEMAND:
        scale = float(
            config["parent_config"]["mechanism_library"]
            ["flow_equivalent_demand_contraction"]["multiplier_scale"]
        )
        row["plateau_demand_multiplier"] = min(1.0, scale * remaining)
    return row


def _tensor_candidates(config: dict[str, Any]) -> list[dict[str, Any]]:
    severity, recovery_start, recovery_duration = _axis_values(config)
    rows = [
        _candidate_row(
            config,
            mechanism,
            {
                "plateau_supply_fraction_descriptor": remaining,
                "recovery_start_seconds": start,
                "recovery_duration_seconds": duration,
            },
            prefix="TENSOR",
        )
        for mechanism in MECHANISMS
        for remaining, start, duration in product(
            severity, recovery_start, recovery_duration
        )
    ]
    if len({row["candidate_id"] for row in rows}) != len(rows):
        raise ValueError("tensor candidate identifiers are not unique")
    return rows


def _reference_definitions(config: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for profile in config["off_grid_truth_profiles"]:
        for mechanism in MECHANISMS:
            rows.append(
                {
                    "reference_id": f"{profile['profile_id']}::{mechanism}",
                    "truth_mechanism": mechanism,
                    "profile": {
                        "profile_id": profile["profile_id"],
                        "plateau_supply_fraction_descriptor": float(
                            profile["plateau_supply_fraction_descriptor"]
                        ),
                        "recovery_start_seconds": float(
                            profile["recovery_start_seconds"]
                        ),
                        "recovery_duration_seconds": float(
                            profile["recovery_duration_seconds"]
                        ),
                    },
                }
            )
    return rows


def _derived_budget(config: dict[str, Any]) -> dict[str, Any]:
    axes = _axis_values(config)
    tensor_runs = len(MECHANISMS) * int(np.prod([len(axis) for axis in axes]))
    references = len(config["off_grid_truth_profiles"]) * len(MECHANISMS)
    issues = len(config["reuse_contract"]["issue_times_seconds"])
    proposals_per_stage = (
        references
        * len(MECHANISMS)
        * len(DESIGNS)
        * issues
        * int(config["estimator"]["exact_proposals_per_search"])
    )
    fractions = len(config["estimator"]["cell_fraction_grid"])
    cells = int(np.prod([len(axis) - 1 for axis in axes]))
    search_evaluations = cells * fractions**3
    interpolation_per_stage = (
        references * len(MECHANISMS) * len(DESIGNS) * issues * search_evaluations
    )
    steps = int(config["reuse_contract"]["simulation"]["duration_seconds"])
    ctm_cells = 5 * int(
        round(500.0 / float(config["reuse_contract"]["stage_b_cell_width_m"]))
    )
    stage_a_runs = tensor_runs + references + proposals_per_stage
    stage_b_runs = references + proposals_per_stage
    maximum_ltm_runs = tensor_runs + references + 2 * proposals_per_stage
    maximum_runs = maximum_ltm_runs + references
    return {
        "stage_a": {
            "common_tensor_ltm_run_count": tensor_runs,
            "same_generator_reference_ltm_run_count": references,
            "maximum_exact_check_ltm_run_count_without_deduplication": (
                proposals_per_stage
            ),
            "maximum_ltm_run_count": stage_a_runs,
            "reference_ctm_run_count": 0,
            "maximum_total_run_count": stage_a_runs,
            "maximum_solver_steps": stage_a_runs * steps,
            "maximum_interpolated_objective_evaluations": interpolation_per_stage,
        },
        "stage_b": {
            "common_tensor_ltm_run_count": 0,
            "same_generator_reference_ltm_run_count": 0,
            "maximum_exact_check_ltm_run_count_without_deduplication": (
                proposals_per_stage
            ),
            "maximum_ltm_run_count": proposals_per_stage,
            "reference_ctm_run_count": references,
            "maximum_total_run_count": stage_b_runs,
            "maximum_solver_steps": stage_b_runs * steps,
            "maximum_interpolated_objective_evaluations": interpolation_per_stage,
        },
        "maximum": {
            "common_tensor_ltm_run_count": tensor_runs,
            "same_generator_reference_ltm_run_count": references,
            "maximum_exact_check_ltm_run_count_without_deduplication": (
                2 * proposals_per_stage
            ),
            "maximum_ltm_run_count": maximum_ltm_runs,
            "reference_ctm_run_count": references,
            "maximum_total_run_count": maximum_runs,
            "solver_steps_per_run": steps,
            "maximum_total_solver_steps": maximum_runs * steps,
            "maximum_ltm_solver_steps": maximum_ltm_runs * steps,
            "ltm_link_count": 5,
            "maximum_ltm_link_steps": maximum_ltm_runs * steps * 5,
            "maximum_ctm_solver_steps": references * steps,
            "ctm_cell_width_m": float(
                config["reuse_contract"]["stage_b_cell_width_m"]
            ),
            "ctm_cell_count_per_run": ctm_cells,
            "maximum_ctm_cell_updates": references * steps * ctm_cells,
            "maximum_interpolated_objective_evaluations": (
                2 * interpolation_per_stage
            ),
            "traffic_random_seed_count": 0,
            "mask_seed_count": 1,
            "maximum_assumes_no_exact_check_deduplication": True,
        },
    }


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    reuse = config["reuse_contract"]
    downstream_config = _load_json(reuse["downstream_config_path"])
    if (
        downstream_config["experiment_id"] != reuse["downstream_experiment_id"]
        or downstream_config["schema_version"] != reuse["downstream_schema_version"]
    ):
        raise ValueError("the reused downstream experiment identity differs")
    (
        parent_config,
        original_candidates,
        _,
        base_config,
        source_mask,
        sparse_mask,
    ) = DOWNSTREAM_RUNNER._validate_contract(downstream_config)
    if parent_config["experiment_id"] != reuse["parent_experiment_id"]:
        raise ValueError("the parent experiment identity differs")
    config["parent_config"] = parent_config
    if reuse["mechanism_order"] != list(MECHANISMS):
        raise ValueError("the mechanism order differs")
    if parent_config["simulation"] != reuse["simulation"]:
        raise ValueError("the simulation clock differs from its source")
    if parent_config["issue_times_seconds"] != reuse["issue_times_seconds"]:
        raise ValueError("the issue times differ from their source")
    if (
        parent_config["issue_step_indices_relative_to_first_measurement_end"]
        != reuse["issue_step_indices_relative_to_first_measurement_end"]
    ):
        raise ValueError("the issue-time indices differ from their source")
    if parent_config["physical_validity"] != reuse["physical_validity"]:
        raise ValueError("the physical-validity contract differs")
    if float(parent_config["compatibility"]["absolute_tolerance_vehicles"]) != float(
        reuse["absolute_tolerance_vehicles"]
    ):
        raise ValueError("the compatibility tolerance differs from its source")
    if (
        float(config["compatibility"]["absolute_tolerance_vehicles"])
        != float(reuse["absolute_tolerance_vehicles"])
    ):
        raise ValueError("the estimator tolerance differs from its source")
    if config["execution_policy"]["allowed_output_files"] != [
        "run.log",
        "run-summary.json",
    ]:
        raise ValueError("the compact output contract differs")
    if not config["execution_policy"][
        "stage_a_all_same_generator_challenges_before_any_ctm"
    ] or not config["execution_policy"]["stage_b_requires_stage_a_pass"]:
        raise ValueError("the fail-closed stage order differs")

    for key in ("observation_operator", "information_designs"):
        if config[key] != downstream_config[key]:
            mask_key = "mask" if key == "information_designs" else "observation"
            raise ValueError(f"the reused downstream {mask_key} contract differs")
    if config["information_designs"]["sparse_async"]["resampling_allowed"]:
        raise ValueError("the downstream sparse mask must not be resampled")

    axes = _axis_values(config)
    if any(len(axis) != 5 or axis != sorted(set(axis)) for axis in axes):
        raise ValueError("each tensor axis must contain five increasing unique values")
    original_coordinates = {_profile_coordinates(row) for row in original_candidates}
    tensor_coordinates = set(product(*axes))
    if not original_coordinates.issubset(tensor_coordinates):
        raise ValueError("the tensor does not contain the original finite library")
    if len(tensor_coordinates) * len(MECHANISMS) != int(
        config["tensor"]["candidate_ltm_run_count"]
    ):
        raise ValueError("the tensor candidate count differs")

    expected_truths = [
        (0.175, 1875.0, 375.0),
        (0.175, 2325.0, 825.0),
        (0.325, 1875.0, 825.0),
        (0.325, 2325.0, 375.0),
    ]
    observed_truths = [
        _profile_coordinates(profile) for profile in config["off_grid_truth_profiles"]
    ]
    if observed_truths != expected_truths:
        raise ValueError("the four predeclared off-grid profiles differ")
    for truth in observed_truths:
        if any(value in axis for value, axis in zip(truth, axes)):
            raise ValueError("an off-grid truth coordinate lies on a tensor knot")
        if any(value <= axis[0] or value >= axis[-1] for value, axis in zip(truth, axes)):
            raise ValueError("an off-grid truth lies outside the tensor interior")

    fractions = [float(value) for value in config["estimator"]["cell_fraction_grid"]]
    if fractions != [0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0]:
        raise ValueError("the deterministic interpolation fractions differ")
    if int(config["estimator"]["raw_interpolated_objective_evaluations_per_search"]) != 4096:
        raise ValueError("the per-search interpolation budget differs")
    if int(config["estimator"]["exact_proposals_per_search"]) != 2 or config[
        "estimator"
    ]["exact_proposal_roles"] != [
        "INTERPOLATED_GLOBAL_OPTIMUM",
        "BEST_DISTINCT_CELL_COMPETITOR",
    ]:
        raise ValueError("the two exact proposal roles differ")
    if not config["estimator"]["maximum_budget_assumes_no_deduplication"]:
        raise ValueError("the maximum budget must ignore implementation deduplication")
    if not config["estimator"][
        "interpolation_is_not_a_rigorous_bound_on_unchecked_exact_ltm_regions"
    ]:
        raise ValueError("the interpolation limitation must remain explicit")

    early = config["issue_time_semantics"]["1500"]
    if early["require_recovery_start"] or early["require_recovery_duration"]:
        raise ValueError("1500 s must not require future recovery parameters")
    if early["compatible_distinct_cell_competitor_rule"] != (
        "FAIL_IF_SEVERITY_ERROR_EXCEEDS_THE_SAME_THRESHOLD"
    ):
        raise ValueError("the early distinct-cell severity rule differs")
    if config["issue_time_semantics"]["2100"]["parameter_thresholds_apply"]:
        raise ValueError("2100 s parameter estimates must remain descriptive")
    if config["issue_time_semantics"]["2700"]["parameter_thresholds_apply"]:
        raise ValueError("2700 s parameter estimates must remain descriptive")
    if config["issue_time_semantics"]["3600"][
        "compatible_distinct_cell_competitor_rule"
    ] != "FAIL_IF_ANY_TERMINAL_PARAMETER_ERROR_EXCEEDS_ITS_THRESHOLD":
        raise ValueError("the terminal distinct-cell parameter rule differs")

    if config["execution_budget"] != _derived_budget(config):
        raise ValueError("the frozen execution budget differs from its derivation")

    observed = sparse_mask.observed_array()
    if int(np.count_nonzero(observed)) != 27:
        raise ValueError("the exact downstream mask slice has changed")
    return {
        "config": config,
        "downstream_config": downstream_config,
        "parent_config": parent_config,
        "base_config": base_config,
        "source_mask": source_mask,
        "sparse_mask": sparse_mask,
        "source_column_indices": sparse_mask.source_column_indices,
        "tensor_candidates": _tensor_candidates(config),
        "references": _reference_definitions(config),
    }


def _design_screen(context: dict[str, Any]) -> dict[str, Any]:
    config = context["config"]
    parent = context["parent_config"]
    source_mask = context["source_mask"]
    sparse_mask = context["sparse_mask"]
    source_observed = np.asarray(source_mask.observed_array(), dtype=bool).copy()
    source_delays = np.asarray(source_mask.delay_array(), dtype=np.int64).copy()
    profiles: dict[tuple[float, float, float], dict[str, Any]] = {}
    for row in context["tensor_candidates"]:
        profiles.setdefault(_profile_coordinates(row), row)
    for reference in context["references"]:
        profiles.setdefault(_profile_coordinates(reference["profile"]), reference["profile"])
    tolerance = float(parent["analytic_screen"]["absolute_tolerance"])
    dt = float(parent["simulation"]["time_step_seconds"])
    steps = int(parent["simulation"]["duration_seconds"] / dt)
    total_demand = float(
        parent["base_physics"]["baseline_total_source_demand_fraction_of_capacity"]
    )
    maximum_error = 0.0
    for profile in profiles.values():
        for step in range(steps):
            start = step * dt
            demand = total_demand * PARENT_RUNNER.demand_multiplier_interval_mean(
                profile,
                parent,
                interval_start_seconds=start,
                interval_seconds=dt,
            )
            supply = PARENT_RUNNER._supply_limited_total_throughput_fraction_interval_mean(
                profile,
                parent,
                interval_start_seconds=start,
                interval_seconds=dt,
            )
            maximum_error = max(maximum_error, abs(demand - supply))
    columns = sparse_mask.source_column_indices
    mask_exact = np.array_equal(
        sparse_mask.observed_array(), source_observed[:, columns]
    ) and np.array_equal(sparse_mask.delay_array(), source_delays[:, columns])
    source_unchanged = np.array_equal(
        source_observed, np.asarray(source_mask.observed_array(), dtype=bool)
    ) and np.array_equal(
        source_delays, np.asarray(source_mask.delay_array(), dtype=np.int64)
    )
    return {
        "passed": bool(maximum_error <= tolerance and mask_exact and source_unchanged),
        "traffic_evolution_call_count": 0,
        "profile_count": len(profiles),
        "evaluated_interval_count": len(profiles) * steps,
        "maximum_flow_equivalence_error": maximum_error,
        "flow_equivalence_tolerance": tolerance,
        "downstream_mask_is_exact_source_slice": mask_exact,
        "source_mask_was_not_modified": source_unchanged,
        "mask_seed": int(config["information_designs"]["sparse_async"]["source_seed"]),
    }


def _execute_ltm(
    context: dict[str, Any], candidate: dict[str, Any]
) -> tuple[np.ndarray, dict[str, Any], dict[str, int]]:
    return DOWNSTREAM_RUNNER._run_ltm_candidate(
        context["parent_config"],
        context["base_config"],
        candidate,
        context["source_column_indices"],
    )


def _execute_ctm(
    context: dict[str, Any], mechanism: str, profile: dict[str, Any]
) -> tuple[np.ndarray, dict[str, Any]]:
    return DOWNSTREAM_RUNNER._run_ctm_reference(
        context["parent_config"],
        context["base_config"],
        mechanism,
        profile,
        context["source_column_indices"],
    )


def _empty_realized_budget() -> dict[str, int]:
    return {
        "ltm_run_count": 0,
        "ctm_run_count": 0,
        "total_run_count": 0,
        "ltm_solver_steps": 0,
        "ctm_solver_steps": 0,
        "total_solver_steps": 0,
        "ltm_link_steps": 0,
        "ltm_sending_and_receiving_evaluations": 0,
        "ltm_internal_node_steps": 0,
        "ltm_external_boundary_steps": 0,
        "ctm_cell_updates": 0,
    }


def _physical_valid(config: dict[str, Any], physical: dict[str, Any]) -> bool:
    limits = config["reuse_contract"]["physical_validity"]
    return bool(
        int(physical.get("nonfinite_value_count", 0)) == 0
        and int(physical["hard_violation_count"])
        <= int(limits["hard_violation_count_max"])
        and float(physical["maximum_relative_ledger_error"])
        <= float(limits["maximum_open_boundary_relative_ledger_error"])
    )


def _cached_ltm(
    context: dict[str, Any],
    mechanism: str,
    profile: dict[str, Any],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
    origin: str,
) -> dict[str, Any]:
    key = _profile_cache_key(mechanism, profile)
    cache_stats["requests"] += 1
    if key in cache:
        cache_stats["hits"] += 1
        cache[key]["origins"].add(origin)
        return cache[key]
    cache_stats["misses"] += 1
    candidate = _candidate_row(
        context["config"], mechanism, profile, prefix=origin
    )
    observations, physical, run_budget = _execute_ltm(context, candidate)
    budget["ltm_run_count"] += 1
    budget["total_run_count"] += 1
    budget["ltm_solver_steps"] += int(run_budget["solver_steps"])
    budget["total_solver_steps"] += int(run_budget["solver_steps"])
    budget["ltm_link_steps"] += int(run_budget["link_steps"])
    budget["ltm_sending_and_receiving_evaluations"] += int(
        run_budget["sending_and_receiving_evaluations"]
    )
    budget["ltm_internal_node_steps"] += int(run_budget["internal_node_steps"])
    budget["ltm_external_boundary_steps"] += int(run_budget["external_boundary_steps"])
    expected_shape = (
        int(context["config"]["observation_operator"]["expected_time_bin_count"]),
        int(context["config"]["observation_operator"]["sensor_count"]),
    )
    if observations.shape != expected_shape or not np.all(np.isfinite(observations)):
        raise PhysicalInvalidity("an LTM trajectory has invalid observations")
    if not _physical_valid(context["config"], physical):
        raise PhysicalInvalidity("an LTM trajectory violates physical validity")
    record = {
        "candidate": candidate,
        "observations": np.asarray(observations, dtype=np.float64),
        "physical": physical,
        "run_budget": run_budget,
        "origins": {origin},
    }
    cache[key] = record
    return record


def _add_ctm_budget(budget: dict[str, int], summary: dict[str, Any]) -> None:
    steps = int(summary["budget"]["solver_steps"])
    budget["ctm_run_count"] += 1
    budget["total_run_count"] += 1
    budget["ctm_solver_steps"] += steps
    budget["total_solver_steps"] += steps
    budget["ctm_cell_updates"] += int(summary["budget"]["ctm_cell_updates"])


def _build_tensor(
    context: dict[str, Any],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, np.ndarray]:
    axes = _axis_values(context["config"])
    shape = tuple(len(axis) for axis in axes) + (
        int(context["config"]["observation_operator"]["expected_time_bin_count"]),
        int(context["config"]["observation_operator"]["sensor_count"]),
    )
    tensors = {mechanism: np.empty(shape, dtype=np.float64) for mechanism in MECHANISMS}
    for mechanism in MECHANISMS:
        for index, coordinates in zip(product(*(range(5) for _ in range(3))), product(*axes)):
            profile = {
                "plateau_supply_fraction_descriptor": coordinates[0],
                "recovery_start_seconds": coordinates[1],
                "recovery_duration_seconds": coordinates[2],
            }
            record = _cached_ltm(
                context,
                mechanism,
                profile,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
                origin="TENSOR",
            )
            tensors[mechanism][index] = record["observations"]
    return tensors


def _interpolate_point(
    tensor: np.ndarray,
    cell: tuple[int, int, int],
    fractions: tuple[float, float, float],
) -> np.ndarray:
    result = np.zeros(tensor.shape[3:], dtype=np.float64)
    for corner in product((0, 1), repeat=3):
        weight = 1.0
        index: list[int] = []
        for axis_index, bit in enumerate(corner):
            fraction = fractions[axis_index]
            weight *= fraction if bit else 1.0 - fraction
            index.append(cell[axis_index] + bit)
        result += weight * tensor[tuple(index)]
    return result


def _build_interpolation_bank(
    config: dict[str, Any], tensor: np.ndarray
) -> dict[str, Any]:
    axes = _axis_values(config)
    fractions = tuple(float(value) for value in config["estimator"]["cell_fraction_grid"])
    points: list[dict[str, Any]] = []
    predictions: list[np.ndarray] = []
    for cell in product(*(range(len(axis) - 1) for axis in axes)):
        for local in product(fractions, repeat=3):
            coordinates = tuple(
                axes[axis_index][cell[axis_index]]
                + local[axis_index]
                * (
                    axes[axis_index][cell[axis_index] + 1]
                    - axes[axis_index][cell[axis_index]]
                )
                for axis_index in range(3)
            )
            profile = {
                "plateau_supply_fraction_descriptor": coordinates[0],
                "recovery_start_seconds": coordinates[1],
                "recovery_duration_seconds": coordinates[2],
            }
            points.append(
                {
                    "cell": tuple(int(value) for value in cell),
                    "fractions": local,
                    "profile": profile,
                    "coordinate_key": tuple(round(value, 12) for value in coordinates),
                }
            )
            predictions.append(_interpolate_point(tensor, cell, local))
    expected = int(
        config["estimator"]["raw_interpolated_objective_evaluations_per_search"]
    )
    if len(points) != expected:
        raise ValueError("the interpolation bank size differs from the contract")
    return {"points": points, "predictions": np.stack(predictions, axis=0)}


def _available_mask(
    context: dict[str, Any], design: str, issue_time: int
) -> np.ndarray:
    config = context["config"]
    issue_index = int(
        config["reuse_contract"]["issue_step_indices_relative_to_first_measurement_end"]
        [str(issue_time)]
    )
    if design == "sparse_async":
        return np.asarray(context["sparse_mask"].available_by(issue_index), dtype=bool)
    if design == "full_zero_delay_reference":
        available = np.zeros(
            (
                int(config["observation_operator"]["expected_time_bin_count"]),
                int(config["observation_operator"]["sensor_count"]),
            ),
            dtype=bool,
        )
        available[: issue_index + 1, :] = True
        return available
    raise ValueError("unknown information design")


def _residual(
    candidate: np.ndarray, reference: np.ndarray, available: np.ndarray
) -> float:
    if not np.any(available):
        raise ValueError("an issue time has no available observation")
    return float(np.max(np.abs(candidate[available] - reference[available])))


def _search_proposals(
    bank: dict[str, Any], reference: np.ndarray, available: np.ndarray
) -> list[dict[str, Any]]:
    predictions = bank["predictions"]
    residuals = np.max(
        np.abs(predictions[:, available] - reference[available]), axis=1
    )
    primary_index = int(np.argmin(residuals))
    primary_point = bank["points"][primary_index]
    competitor_indices = [
        index
        for index, point in enumerate(bank["points"])
        if point["cell"] != primary_point["cell"]
        and point["coordinate_key"] != primary_point["coordinate_key"]
    ]
    if not competitor_indices:
        raise ValueError("no distinct-cell interpolation competitor exists")
    competitor_index = min(competitor_indices, key=lambda index: (residuals[index], index))
    return [
        {
            "role": "INTERPOLATED_GLOBAL_OPTIMUM",
            **bank["points"][primary_index],
            "interpolated_maximum_absolute_residual_vehicles": float(
                residuals[primary_index]
            ),
        },
        {
            "role": "BEST_DISTINCT_CELL_COMPETITOR",
            **bank["points"][competitor_index],
            "interpolated_maximum_absolute_residual_vehicles": float(
                residuals[competitor_index]
            ),
        },
    ]


def _parameter_errors(
    estimate: dict[str, Any], truth: dict[str, Any]
) -> dict[str, float]:
    return {
        "severity": abs(
            float(estimate["plateau_supply_fraction_descriptor"])
            - float(truth["plateau_supply_fraction_descriptor"])
        ),
        "recovery_start_seconds": abs(
            float(estimate["recovery_start_seconds"])
            - float(truth["recovery_start_seconds"])
        ),
        "recovery_duration_seconds": abs(
            float(estimate["recovery_duration_seconds"])
            - float(truth["recovery_duration_seconds"])
        ),
    }


def _issue_failures(
    config: dict[str, Any],
    reference: dict[str, Any],
    issue_time: int,
    mechanism_results: dict[str, dict[str, Any]],
) -> set[str]:
    failures: set[str] = set()
    tolerance = float(config["compatibility"]["absolute_tolerance_vehicles"])
    numerical = float(config["reuse_contract"]["physical_validity"]["numerical_tolerance"])
    correct_mechanism = reference["truth_mechanism"]
    wrong_mechanism = (
        MECHANISM_DEMAND
        if correct_mechanism == MECHANISM_SUPPLY
        else MECHANISM_SUPPLY
    )
    for result in mechanism_results.values():
        if result["surrogate_exact_disagreement"]:
            failures.add("SURROGATE_EXACT_DISAGREEMENT")
    correct = mechanism_results[correct_mechanism]
    wrong = mechanism_results[wrong_mechanism]
    correct_compatible = [
        proposal
        for proposal in correct["proposals"]
        if proposal["exact_maximum_absolute_residual_vehicles"] <= tolerance
    ]
    if not correct_compatible:
        failures.add("CORRECT_MECHANISM_ENVELOPE_MISS")

    primary = next(
        proposal
        for proposal in correct["proposals"]
        if proposal["role"] == "INTERPOLATED_GLOBAL_OPTIMUM"
    )
    competitor = next(
        proposal
        for proposal in correct["proposals"]
        if proposal["role"] == "BEST_DISTINCT_CELL_COMPETITOR"
    )
    if issue_time == 1500:
        if any(
            proposal["exact_maximum_absolute_residual_vehicles"] <= tolerance
            for proposal in wrong["proposals"]
        ):
            failures.add("EARLY_MECHANISM_CONFUSION")
        severity_error = _parameter_errors(primary["profile"], reference["profile"])[
            "severity"
        ]
        if severity_error > float(
            config["issue_time_semantics"]["1500"]["maximum_absolute_severity_error"]
        ) + numerical:
            failures.add("EARLY_SEVERITY_MISS")
        competitor_severity_error = _parameter_errors(
            competitor["profile"], reference["profile"]
        )["severity"]
        if (
            competitor["exact_maximum_absolute_residual_vehicles"] <= tolerance
            and competitor_severity_error
            > float(
                config["issue_time_semantics"]["1500"]
                ["maximum_absolute_severity_error"]
            )
            + numerical
        ):
            failures.add("UNRESOLVED_COMPETITOR")
    elif issue_time == 3600:
        errors = _parameter_errors(primary["profile"], reference["profile"])
        terminal = config["issue_time_semantics"]["3600"]
        if (
            errors["severity"]
            > float(terminal["maximum_absolute_severity_error"]) + numerical
            or errors["recovery_start_seconds"]
            > float(terminal["maximum_absolute_recovery_start_error_seconds"]) + numerical
            or errors["recovery_duration_seconds"]
            > float(terminal["maximum_absolute_recovery_duration_error_seconds"])
            + numerical
        ):
            failures.add("TERMINAL_PARAMETER_MISS")
        competitor_errors = _parameter_errors(
            competitor["profile"], reference["profile"]
        )
        if competitor["exact_maximum_absolute_residual_vehicles"] <= tolerance and (
            competitor_errors["severity"]
            > float(terminal["maximum_absolute_severity_error"]) + numerical
            or competitor_errors["recovery_start_seconds"]
            > float(terminal["maximum_absolute_recovery_start_error_seconds"])
            + numerical
            or competitor_errors["recovery_duration_seconds"]
            > float(terminal["maximum_absolute_recovery_duration_error_seconds"])
            + numerical
        ):
            failures.add("UNRESOLVED_COMPETITOR")
    return failures


def _public_proposal(proposal: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in proposal.items()
        if key not in {"fractions", "coordinate_key"}
    }


def _evaluate_stage(
    context: dict[str, Any],
    references: list[dict[str, Any]],
    interpolation_banks: dict[str, dict[str, Any]],
    *,
    stage_name: str,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, Any]:
    config = context["config"]
    tolerance = float(config["compatibility"]["absolute_tolerance_vehicles"])
    numerical = float(config["reuse_contract"]["physical_validity"]["numerical_tolerance"])
    failures: set[str] = set()
    rows: list[dict[str, Any]] = []
    proposal_request_count = 0
    interpolation_evaluations = 0
    for reference in references:
        for design in DESIGNS:
            for issue_time in config["reuse_contract"]["issue_times_seconds"]:
                available = _available_mask(context, design, int(issue_time))
                mechanism_results: dict[str, dict[str, Any]] = {}
                for mechanism in MECHANISMS:
                    proposals = _search_proposals(
                        interpolation_banks[mechanism],
                        reference["observations"],
                        available,
                    )
                    interpolation_evaluations += int(
                        config["estimator"]
                        ["raw_interpolated_objective_evaluations_per_search"]
                    )
                    checked: list[dict[str, Any]] = []
                    for proposal in proposals:
                        proposal_request_count += 1
                        record = _cached_ltm(
                            context,
                            mechanism,
                            proposal["profile"],
                            cache=cache,
                            budget=budget,
                            cache_stats=cache_stats,
                            origin=f"{stage_name}_EXACT_CHECK",
                        )
                        exact_residual = _residual(
                            record["observations"], reference["observations"], available
                        )
                        checked.append(
                            {
                                **proposal,
                                "exact_maximum_absolute_residual_vehicles": exact_residual,
                                "parameter_errors": _parameter_errors(
                                    proposal["profile"], reference["profile"]
                                ),
                                "cache_key": list(
                                    _profile_cache_key(mechanism, proposal["profile"])
                                ),
                            }
                        )
                    primary, competitor = checked
                    classification_disagrees = any(
                        (
                            proposal["interpolated_maximum_absolute_residual_vehicles"]
                            <= tolerance
                        )
                        != (
                            proposal["exact_maximum_absolute_residual_vehicles"]
                            <= tolerance
                        )
                        for proposal in checked
                    )
                    ranking_disagrees = (
                        competitor["exact_maximum_absolute_residual_vehicles"]
                        + numerical
                        < primary["exact_maximum_absolute_residual_vehicles"]
                    )
                    mechanism_results[mechanism] = {
                        "proposals": checked,
                        "surrogate_exact_disagreement": bool(
                            classification_disagrees or ranking_disagrees
                        ),
                    }
                issue_failures = _issue_failures(
                    config, reference, int(issue_time), mechanism_results
                )
                failures.update(issue_failures)
                rows.append(
                    {
                        "reference_id": reference["reference_id"],
                        "truth_mechanism": reference["truth_mechanism"],
                        "truth_profile": reference["profile"],
                        "information_design": design,
                        "issue_time_seconds": int(issue_time),
                        "available_observation_count": int(np.count_nonzero(available)),
                        "requirements": config["issue_time_semantics"][str(issue_time)],
                        "mechanism_results": {
                            mechanism: {
                                "surrogate_exact_disagreement": result[
                                    "surrogate_exact_disagreement"
                                ],
                                "proposals": [
                                    _public_proposal(proposal)
                                    for proposal in result["proposals"]
                                ],
                            }
                            for mechanism, result in mechanism_results.items()
                        },
                        "failure_reasons": sorted(issue_failures),
                    }
                )
    expected_proposals = int(
        config["execution_budget"][
            "stage_a" if stage_name == "STAGE_A" else "stage_b"
        ]["maximum_exact_check_ltm_run_count_without_deduplication"]
    )
    if proposal_request_count != expected_proposals:
        raise ValueError("the issue-specific exact-proposal count differs")
    expected_interpolation = int(
        config["execution_budget"][
            "stage_a" if stage_name == "STAGE_A" else "stage_b"
        ]["maximum_interpolated_objective_evaluations"]
    )
    if interpolation_evaluations != expected_interpolation:
        raise ValueError("the interpolation evaluation count differs")
    ordered = config["failure_status_precedence"]
    base_status = next((status for status in ordered if status in failures), None)
    status = (
        config["stage_success_status"][
            "stage_a" if stage_name == "STAGE_A" else "stage_b"
        ]
        if base_status is None
        else f"{stage_name}_{base_status}"
    )
    return {
        "stage": stage_name,
        "status": status,
        "passed": base_status is None,
        "failure_reasons": [status for status in ordered if status in failures],
        "assessment_rows": rows,
        "exact_proposal_request_count_without_deduplication": proposal_request_count,
        "interpolated_objective_evaluation_count": interpolation_evaluations,
    }


def _ltm_references(
    context: dict[str, Any],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> list[dict[str, Any]]:
    references: list[dict[str, Any]] = []
    for definition in context["references"]:
        record = _cached_ltm(
            context,
            definition["truth_mechanism"],
            definition["profile"],
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
            origin="STAGE_A_REFERENCE",
        )
        references.append(
            {
                **definition,
                "reference_generator": "INDEPENDENT_CUMULATIVE_CURVE_LTM",
                "observations": record["observations"],
                "physical_diagnostics": record["physical"],
            }
        )
    return references


def _ctm_references(
    context: dict[str, Any], budget: dict[str, int]
) -> list[dict[str, Any]]:
    references: list[dict[str, Any]] = []
    for definition in context["references"]:
        observations, summary = _execute_ctm(
            context, definition["truth_mechanism"], definition["profile"]
        )
        _add_ctm_budget(budget, summary)
        expected_shape = (
            int(context["config"]["observation_operator"]["expected_time_bin_count"]),
            int(context["config"]["observation_operator"]["sensor_count"]),
        )
        if observations.shape != expected_shape or not np.all(np.isfinite(observations)):
            raise PhysicalInvalidity("a CTM reference has invalid observations")
        if summary["method"] != "GODUNOV_CTM" or float(summary["cell_width_m"]) != 25.0:
            raise PhysicalInvalidity("a Stage B reference is not the frozen 25 m CTM")
        if not _physical_valid(context["config"], summary):
            raise PhysicalInvalidity("a CTM reference violates physical validity")
        references.append(
            {
                **definition,
                "reference_generator": "GODUNOV_CTM_25m",
                "observations": np.asarray(observations, dtype=np.float64),
                "physical_diagnostics": {
                    "hard_violation_count": int(summary["hard_violation_count"]),
                    "nonfinite_value_count": int(summary.get("nonfinite_value_count", 0)),
                    "maximum_relative_ledger_error": float(
                        summary["maximum_relative_ledger_error"]
                    ),
                    "cell_width_m": float(summary["cell_width_m"]),
                },
            }
        )
    return references


def _reference_summary(references: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            key: value
            for key, value in reference.items()
            if key != "observations"
        }
        for reference in references
    ]


def _run_stage_a(
    context: dict[str, Any],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
    log_handle: TextIO,
) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        tensors = _build_tensor(
            context, cache=cache, budget=budget, cache_stats=cache_stats
        )
        _log(log_handle, "COMMON_TENSOR_COMPLETED", ltm_run_count=250)
        interpolation_banks = {
            mechanism: _build_interpolation_bank(context["config"], tensor)
            for mechanism, tensor in tensors.items()
        }
        references = _ltm_references(
            context, cache=cache, budget=budget, cache_stats=cache_stats
        )
        _log(log_handle, "STAGE_A_REFERENCES_COMPLETED", reference_count=len(references))
        evaluation = _evaluate_stage(
            context,
            references,
            interpolation_banks,
            stage_name="STAGE_A",
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
        )
        evaluation["references"] = _reference_summary(references)
        return evaluation, {"interpolation_banks": interpolation_banks}
    except PhysicalInvalidity as exc:
        return (
            {
                "stage": "STAGE_A",
                "status": "STAGE_A_PHYSICAL_INVALIDITY",
                "passed": False,
                "failure_reasons": ["PHYSICAL_INVALIDITY"],
                "error": str(exc),
            },
            {},
        )


def _run_stage_b(
    context: dict[str, Any],
    stage_state: dict[str, Any],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
    log_handle: TextIO,
) -> dict[str, Any]:
    try:
        references = _ctm_references(context, budget)
        _log(log_handle, "STAGE_B_REFERENCES_COMPLETED", reference_count=len(references))
        evaluation = _evaluate_stage(
            context,
            references,
            stage_state["interpolation_banks"],
            stage_name="STAGE_B",
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
        )
        evaluation["references"] = _reference_summary(references)
        return evaluation
    except PhysicalInvalidity as exc:
        return {
            "stage": "STAGE_B",
            "status": "STAGE_B_PHYSICAL_INVALIDITY",
            "passed": False,
            "failure_reasons": ["PHYSICAL_INVALIDITY"],
            "error": str(exc),
        }


def _host_environment() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        "operating_system": platform.system(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
    }


def _assert_budget_within_maximum(
    config: dict[str, Any], budget: dict[str, int]
) -> None:
    maximum = config["execution_budget"]["maximum"]
    comparisons = {
        "ltm_run_count": "maximum_ltm_run_count",
        "ctm_run_count": "reference_ctm_run_count",
        "total_run_count": "maximum_total_run_count",
        "ltm_solver_steps": "maximum_ltm_solver_steps",
        "ctm_solver_steps": "maximum_ctm_solver_steps",
        "total_solver_steps": "maximum_total_solver_steps",
        "ltm_link_steps": "maximum_ltm_link_steps",
        "ctm_cell_updates": "maximum_ctm_cell_updates",
    }
    for realized_key, maximum_key in comparisons.items():
        if int(budget[realized_key]) > int(maximum[maximum_key]):
            raise ValueError(f"realized {realized_key} exceeds its frozen maximum")


def run_experiment(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    context = _validate_contract(config)
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    started = time.perf_counter()
    budget = _empty_realized_budget()
    cache: dict[tuple[str, float, float, float], dict[str, Any]] = {}
    cache_stats = {"requests": 0, "hits": 0, "misses": 0}
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", experiment_id=config["experiment_id"])
        try:
            screen = _design_screen(context)
            _log(log_handle, "DESIGN_SCREEN_COMPLETED", passed=screen["passed"])
            common = {
                "schema_version": config["schema_version"],
                "experiment_id": config["experiment_id"],
                "source_commit": source_commit,
                "host_environment": _host_environment(),
                "design_screen": screen,
                "tensor": config["tensor"],
                "off_grid_truth_profiles": config["off_grid_truth_profiles"],
                "observation_operator": config["observation_operator"],
                "information_designs": config["information_designs"],
                "issue_time_semantics": config["issue_time_semantics"],
                "maximum_budget": config["execution_budget"]["maximum"],
                "claim_boundary": config["claim_boundary"],
            }
            if not screen["passed"]:
                result = {
                    **common,
                    "status": config["technical_failure_status"],
                    "stage_a_executed": False,
                    "stage_b_executed": False,
                    "error": "the formula-only design screen failed",
                }
            else:
                stage_a, stage_state = _run_stage_a(
                    context,
                    cache=cache,
                    budget=budget,
                    cache_stats=cache_stats,
                    log_handle=log_handle,
                )
                _log(log_handle, "STAGE_A_COMPLETED", status=stage_a["status"])
                if not stage_a["passed"]:
                    result = {
                        **common,
                        "status": stage_a["status"],
                        "stage_a_executed": True,
                        "stage_b_executed": False,
                        "stage_a": stage_a,
                    }
                else:
                    stage_b = _run_stage_b(
                        context,
                        stage_state,
                        cache=cache,
                        budget=budget,
                        cache_stats=cache_stats,
                        log_handle=log_handle,
                    )
                    _log(log_handle, "STAGE_B_COMPLETED", status=stage_b["status"])
                    result = {
                        **common,
                        "status": stage_b["status"],
                        "stage_a_executed": True,
                        "stage_b_executed": True,
                        "stage_a": stage_a,
                        "stage_b": stage_b,
                    }
            _assert_budget_within_maximum(config, budget)
            result.update(
                {
                    "realized_budget": budget,
                    "cache": {
                        **cache_stats,
                        "unique_ltm_trajectory_count": len(cache),
                        "deduplication_only_reduces_realized_runs": True,
                        "frozen_maximum_assumes_no_deduplication": True,
                    },
                    "elapsed_wall_seconds": time.perf_counter() - started,
                }
            )
        except Exception as exc:
            result = {
                "schema_version": config.get("schema_version"),
                "experiment_id": config.get("experiment_id"),
                "source_commit": source_commit,
                "status": config["technical_failure_status"],
                "stage_a_executed": budget["ltm_run_count"] > 0,
                "stage_b_executed": budget["ctm_run_count"] > 0,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "realized_budget": budget,
                "cache": {
                    **cache_stats,
                    "unique_ltm_trajectory_count": len(cache),
                    "deduplication_only_reduces_realized_runs": True,
                    "frozen_maximum_assumes_no_deduplication": True,
                },
                "elapsed_wall_seconds": time.perf_counter() - started,
            }
        _write_json(summary_path, result)
        _log(log_handle, "FINAL", status=result["status"])
    return result


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the frozen downstream-only off-grid tensor challenge."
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
        print(_compact_json({"status": "TECHNICAL_INVALIDITY", "error": str(exc)}))
        return 2
    print(_compact_json({"status": result["status"], "output_dir": str(arguments.output_dir)}))
    return 2 if result["status"] == config["technical_failure_status"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
