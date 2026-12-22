#!/usr/bin/env python3
"""Run the frozen exact-LTM downstream off-grid inversion on a server."""

from __future__ import annotations

import argparse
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
    / "t1_downstream_exact_ltm_offgrid_inversion_v0.1.json"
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
    "t1_downstream_exact_ltm_source_v01", DOWNSTREAM_RUNNER_PATH
)
PARENT_RUNNER = DOWNSTREAM_RUNNER.PARENT_RUNNER
MECHANISM_SUPPLY = DOWNSTREAM_RUNNER.MECHANISM_SUPPLY
MECHANISM_DEMAND = DOWNSTREAM_RUNNER.MECHANISM_DEMAND
MECHANISMS = (MECHANISM_SUPPLY, MECHANISM_DEMAND)
DESIGNS = ("sparse_async", "full_zero_delay_reference")
PARAMETERS = (
    "plateau_supply_fraction_descriptor",
    "recovery_start_seconds",
    "recovery_duration_seconds",
)


class PhysicalInvalidity(RuntimeError):
    """A completed traffic trajectory violates a frozen physical condition."""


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


def _profile_coordinates(profile: dict[str, Any]) -> tuple[float, float, float]:
    return tuple(float(profile[name]) for name in PARAMETERS)  # type: ignore[return-value]


def _bounds(config: dict[str, Any]) -> tuple[tuple[float, float], ...]:
    raw = config["exact_search"]["parameter_bounds"]
    return tuple(
        (float(raw[name][0]), float(raw[name][1])) for name in PARAMETERS
    )


def _normalize_profile(
    config: dict[str, Any], profile: dict[str, Any]
) -> tuple[float, float, float]:
    values = _profile_coordinates(profile)
    return tuple(
        (value - lower) / (upper - lower)
        for value, (lower, upper) in zip(values, _bounds(config))
    )  # type: ignore[return-value]


def _profile_from_normalized(
    config: dict[str, Any], normalized: tuple[float, float, float]
) -> dict[str, float]:
    values = [
        lower + float(value) * (upper - lower)
        for value, (lower, upper) in zip(normalized, _bounds(config))
    ]
    return {name: value for name, value in zip(PARAMETERS, values)}


def _normalized_linf(
    left: tuple[float, float, float], right: tuple[float, float, float]
) -> float:
    return max(abs(a - b) for a, b in zip(left, right))


def _radical_inverse(index: int, base: int) -> float:
    if index <= 0 or base <= 1:
        raise ValueError("Halton indices and bases must be positive")
    inverse = 1.0 / float(base)
    factor = inverse
    value = 0.0
    remaining = int(index)
    while remaining:
        remaining, digit = divmod(remaining, base)
        value += digit * factor
        factor *= inverse
    return value


def _halton_profiles(config: dict[str, Any]) -> list[dict[str, Any]]:
    contract = config["exact_search"]["global_sequence"]
    bases = tuple(int(value) for value in contract["bases"])
    skip = int(contract["skip"])
    count = int(contract["candidate_count_per_mechanism"])
    rows: list[dict[str, Any]] = []
    for offset in range(count):
        sequence_index = skip + offset + 1
        normalized = tuple(
            _radical_inverse(sequence_index, base) for base in bases
        )
        rows.append(
            {
                "sequence_index": sequence_index,
                "normalized": normalized,
                "profile": _profile_from_normalized(config, normalized),
            }
        )
    return rows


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
                        **{
                            name: float(profile[name])
                            for name in PARAMETERS
                        },
                    },
                }
            )
    return rows


def _derived_budget(config: dict[str, Any]) -> dict[str, Any]:
    references = len(config["off_grid_truth_profiles"]) * len(MECHANISMS)
    searches = (
        references
        * len(MECHANISMS)
        * len(DESIGNS)
        * len(config["reuse_contract"]["issue_times_seconds"])
    )
    search = config["exact_search"]
    global_per_mechanism = int(
        search["global_sequence"]["candidate_count_per_mechanism"]
    )
    global_runs = global_per_mechanism * len(MECHANISMS)
    starts = int(search["primary_multistart"]["start_count"]) + int(
        search["competitor_multistart"]["start_count"]
    )
    levels = len(search["pattern_refinement"]["normalized_step_sequence"])
    neighbors = int(search["pattern_refinement"]["maximum_neighbors_per_level"])
    pattern_per_stage = searches * starts * levels * neighbors
    global_objectives_per_stage = searches * global_per_mechanism
    exact_objectives_per_stage = global_objectives_per_stage + pattern_per_stage
    steps = int(config["reuse_contract"]["simulation"]["duration_seconds"])
    cell_width = float(config["reuse_contract"]["stage_b_cell_width_m"])
    ctm_cells = 5 * int(round(500.0 / cell_width))
    stage_a_ltm = global_runs + references + pattern_per_stage
    stage_b_ltm = pattern_per_stage
    maximum_ltm = global_runs + references + 2 * pattern_per_stage
    maximum_runs = maximum_ltm + references
    return {
        "stage_a": {
            "global_candidate_ltm_run_count": global_runs,
            "same_generator_reference_ltm_run_count": references,
            "search_count": searches,
            "maximum_pattern_neighbor_ltm_requests_without_deduplication": pattern_per_stage,
            "maximum_ltm_run_count": stage_a_ltm,
            "reference_ctm_run_count": 0,
            "maximum_total_run_count": stage_a_ltm,
            "maximum_solver_steps": stage_a_ltm * steps,
            "global_exact_objective_evaluations": global_objectives_per_stage,
            "maximum_pattern_exact_objective_evaluations": pattern_per_stage,
            "maximum_exact_objective_evaluations": exact_objectives_per_stage,
        },
        "stage_b": {
            "global_candidate_ltm_run_count": 0,
            "same_generator_reference_ltm_run_count": 0,
            "search_count": searches,
            "maximum_pattern_neighbor_ltm_requests_without_deduplication": pattern_per_stage,
            "maximum_ltm_run_count": stage_b_ltm,
            "reference_ctm_run_count": references,
            "maximum_total_run_count": stage_b_ltm + references,
            "maximum_solver_steps": (stage_b_ltm + references) * steps,
            "global_exact_objective_evaluations": global_objectives_per_stage,
            "maximum_pattern_exact_objective_evaluations": pattern_per_stage,
            "maximum_exact_objective_evaluations": exact_objectives_per_stage,
        },
        "maximum": {
            "global_candidate_ltm_run_count": global_runs,
            "same_generator_reference_ltm_run_count": references,
            "search_count": 2 * searches,
            "maximum_pattern_neighbor_ltm_requests_without_deduplication": 2
            * pattern_per_stage,
            "maximum_ltm_run_count": maximum_ltm,
            "reference_ctm_run_count": references,
            "maximum_total_run_count": maximum_runs,
            "solver_steps_per_run": steps,
            "maximum_total_solver_steps": maximum_runs * steps,
            "maximum_ltm_solver_steps": maximum_ltm * steps,
            "ltm_link_count": 5,
            "maximum_ltm_link_steps": maximum_ltm * steps * 5,
            "maximum_ctm_solver_steps": references * steps,
            "ctm_cell_width_m": cell_width,
            "ctm_cell_count_per_run": ctm_cells,
            "maximum_ctm_cell_updates": references * steps * ctm_cells,
            "global_exact_objective_evaluations": 2
            * global_objectives_per_stage,
            "maximum_pattern_exact_objective_evaluations": 2
            * pattern_per_stage,
            "maximum_exact_objective_evaluations": 2
            * exact_objectives_per_stage,
            "traffic_random_seed_count": 0,
            "mask_seed_count": 1,
            "maximum_assumes_no_cache_deduplication": True,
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
        _,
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
    ) or float(config["compatibility"]["absolute_tolerance_vehicles"]) != float(
        reuse["absolute_tolerance_vehicles"]
    ):
        raise ValueError("the compatibility tolerance differs from its source")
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
            raise ValueError(f"the reused downstream {key} contract differs")
    if config["information_designs"]["sparse_async"]["resampling_allowed"]:
        raise ValueError("the downstream sparse mask must not be resampled")

    expected_truths = [
        (0.175, 1875.0, 375.0),
        (0.175, 2325.0, 825.0),
        (0.325, 1875.0, 825.0),
        (0.325, 2325.0, 375.0),
    ]
    truths = [_profile_coordinates(row) for row in config["off_grid_truth_profiles"]]
    if truths != expected_truths:
        raise ValueError("the four predeclared off-grid profiles differ")

    search = config["exact_search"]
    if search["parameter_order"] != list(PARAMETERS):
        raise ValueError("the exact-search parameter order differs")
    if _bounds(config) != ((0.15, 0.35), (1800.0, 2400.0), (300.0, 900.0)):
        raise ValueError("the exact-search bounds differ")
    sequence = search["global_sequence"]
    if (
        sequence["type"] != "UNSCRAMBLED_HALTON"
        or sequence["bases"] != [2, 3, 5]
        or int(sequence["skip"]) != 31
        or int(sequence["candidate_count_per_mechanism"]) != 256
        or not sequence["truth_coordinates_are_not_inputs"]
        or not sequence["truth_coordinates_must_not_appear_in_sequence"]
    ):
        raise ValueError("the frozen Halton sequence contract differs")
    if int(search["primary_multistart"]["start_count"]) != 2 or int(
        search["competitor_multistart"]["start_count"]
    ) != 2:
        raise ValueError("the frozen multistart counts differ")
    if float(
        search["primary_multistart"]["minimum_pairwise_normalized_linf_distance"]
    ) != 0.125 or float(
        search["competitor_multistart"]
        ["minimum_normalized_linf_distance_from_primary"]
    ) != 0.2:
        raise ValueError("the frozen basin-separation contract differs")
    if search["pattern_refinement"]["normalized_step_sequence"] != [
        0.0625,
        0.03125,
        0.015625,
    ] or int(
        search["pattern_refinement"]["maximum_neighbors_per_level"]
    ) != 6:
        raise ValueError("the frozen pattern-refinement contract differs")
    if search["trilinear_tensor_is_executed"] or search[
        "trilinear_tensor_allowed_role"
    ] != "NONE_IN_COMPATIBILITY_RANKING_OR_PASS_FAIL":
        raise ValueError("a trilinear tensor entered the scientific search")

    halton = _halton_profiles(config)
    keys = {_profile_coordinates(row["profile"]) for row in halton}
    if len(halton) != 256 or len(keys) != 256:
        raise ValueError("the Halton candidate count or uniqueness differs")
    if any(truth in keys for truth in truths):
        raise ValueError("a truth coordinate appears in the global sequence")
    if config["execution_budget"] != _derived_budget(config):
        raise ValueError("the frozen execution budget differs from its derivation")
    early = config["issue_time_semantics"]["1500"]
    if early["require_recovery_start"] or early["require_recovery_duration"]:
        raise ValueError("1500 s must not require future recovery parameters")
    if config["issue_time_semantics"]["2100"]["parameter_thresholds_apply"] or config[
        "issue_time_semantics"
    ]["2700"]["parameter_thresholds_apply"]:
        raise ValueError("intermediate parameter estimates must remain descriptive")
    if int(np.count_nonzero(sparse_mask.observed_array())) != 27:
        raise ValueError("the exact downstream mask slice has changed")
    return {
        "config": config,
        "downstream_config": downstream_config,
        "parent_config": parent_config,
        "base_config": base_config,
        "source_mask": source_mask,
        "sparse_mask": sparse_mask,
        "source_column_indices": sparse_mask.source_column_indices,
        "global_profiles": halton,
        "references": _reference_definitions(config),
    }


def _design_screen(context: dict[str, Any]) -> dict[str, Any]:
    config = context["config"]
    parent = context["parent_config"]
    source_mask = context["source_mask"]
    sparse_mask = context["sparse_mask"]
    source_observed = np.asarray(source_mask.observed_array(), dtype=bool).copy()
    source_delays = np.asarray(source_mask.delay_array(), dtype=np.int64).copy()
    profiles = [row["profile"] for row in context["global_profiles"]] + [
        row["profile"] for row in context["references"][::2]
    ]
    tolerance = float(parent["analytic_screen"]["absolute_tolerance"])
    dt = float(parent["simulation"]["time_step_seconds"])
    steps = int(parent["simulation"]["duration_seconds"] / dt)
    total_demand = float(
        parent["base_physics"]["baseline_total_source_demand_fraction_of_capacity"]
    )
    maximum_error = 0.0
    for profile in profiles:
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
        "global_candidate_request_count": 0,
        "reference_request_count": 0,
        "pattern_neighbor_request_count": 0,
        "search_count": 0,
        "global_exact_objective_evaluation_count": 0,
        "pattern_exact_objective_evaluation_count": 0,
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
    request_kind: str,
) -> dict[str, Any]:
    request_counter = {
        "GLOBAL": "global_candidate_request_count",
        "REFERENCE": "reference_request_count",
        "PATTERN": "pattern_neighbor_request_count",
    }[request_kind]
    budget[request_counter] += 1
    key = _profile_cache_key(mechanism, profile)
    cache_stats["requests"] += 1
    if key in cache:
        cache_stats["hits"] += 1
        cache[key]["origins"].add(request_kind)
        return cache[key]
    cache_stats["misses"] += 1
    candidate = _candidate_row(
        context["config"], mechanism, profile, prefix=request_kind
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
        raise PhysicalInvalidity("an exact LTM trajectory has invalid observations")
    if not _physical_valid(context["config"], physical):
        raise PhysicalInvalidity("an exact LTM trajectory violates physical validity")
    record = {
        "candidate": candidate,
        "observations": np.asarray(observations, dtype=np.float64),
        "physical": physical,
        "run_budget": run_budget,
        "origins": {request_kind},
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


def _build_global_bank(
    context: dict[str, Any],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, list[dict[str, Any]]]:
    banks: dict[str, list[dict[str, Any]]] = {mechanism: [] for mechanism in MECHANISMS}
    for mechanism in MECHANISMS:
        for row in context["global_profiles"]:
            record = _cached_ltm(
                context,
                mechanism,
                row["profile"],
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
                request_kind="GLOBAL",
            )
            banks[mechanism].append(
                {
                    "sequence_index": row["sequence_index"],
                    "normalized": row["normalized"],
                    "profile": row["profile"],
                    "observations": record["observations"],
                }
            )
    return banks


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


def _rank_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (float(row["exact_residual"]), *tuple(float(v) for v in row["normalized"]))


def _select_separated(
    ranked: list[dict[str, Any]],
    *,
    count: int,
    pairwise_minimum: float,
    exclusion_center: tuple[float, float, float] | None = None,
    exclusion_minimum: float = 0.0,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for row in sorted(ranked, key=_rank_key):
        normalized = tuple(row["normalized"])
        if exclusion_center is not None and _normalized_linf(
            normalized, exclusion_center
        ) < exclusion_minimum:
            continue
        if any(
            _normalized_linf(normalized, tuple(existing["normalized"]))
            < pairwise_minimum
            for existing in selected
        ):
            continue
        selected.append(row)
        if len(selected) == count:
            return selected
    raise ValueError("the exact global sequence cannot supply separated starts")


def _refine_start(
    context: dict[str, Any],
    mechanism: str,
    start: dict[str, Any],
    reference: np.ndarray,
    available: np.ndarray,
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
    exclusion_center: tuple[float, float, float] | None = None,
    exclusion_minimum: float = 0.0,
) -> dict[str, Any]:
    current = {
        "normalized": tuple(float(value) for value in start["normalized"]),
        "profile": dict(start["profile"]),
        "exact_residual": float(start["exact_residual"]),
    }
    level_summaries: list[dict[str, Any]] = []
    for step in context["config"]["exact_search"]["pattern_refinement"][
        "normalized_step_sequence"
    ]:
        proposals: list[dict[str, Any]] = []
        seen: set[tuple[float, float, float]] = set()
        for axis in range(3):
            for direction in (-1.0, 1.0):
                normalized_values = list(current["normalized"])
                normalized_values[axis] = min(
                    1.0,
                    max(0.0, normalized_values[axis] + direction * float(step)),
                )
                normalized = tuple(round(value, 15) for value in normalized_values)
                if normalized == current["normalized"] or normalized in seen:
                    continue
                seen.add(normalized)
                if exclusion_center is not None and _normalized_linf(
                    normalized, exclusion_center
                ) < exclusion_minimum:
                    continue
                profile = _profile_from_normalized(context["config"], normalized)
                record = _cached_ltm(
                    context,
                    mechanism,
                    profile,
                    cache=cache,
                    budget=budget,
                    cache_stats=cache_stats,
                    request_kind="PATTERN",
                )
                exact_residual = _residual(
                    record["observations"], reference, available
                )
                budget["pattern_exact_objective_evaluation_count"] += 1
                proposals.append(
                    {
                        "normalized": normalized,
                        "profile": profile,
                        "exact_residual": exact_residual,
                    }
                )
        previous = current
        current = min([current, *proposals], key=_rank_key)
        level_summaries.append(
            {
                "normalized_step": float(step),
                "evaluated_neighbor_count": len(proposals),
                "improved": _rank_key(current) < _rank_key(previous),
                "selected_exact_residual_vehicles": float(current["exact_residual"]),
            }
        )
    return {**current, "level_summaries": level_summaries}


def _exact_search(
    context: dict[str, Any],
    mechanism: str,
    bank: list[dict[str, Any]],
    reference: np.ndarray,
    available: np.ndarray,
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, Any]:
    config = context["config"]
    scored: list[dict[str, Any]] = []
    for row in bank:
        scored.append(
            {
                "normalized": tuple(row["normalized"]),
                "profile": row["profile"],
                "sequence_index": row["sequence_index"],
                "exact_residual": _residual(
                    row["observations"], reference, available
                ),
            }
        )
    budget["search_count"] += 1
    budget["global_exact_objective_evaluation_count"] += len(scored)
    primary_contract = config["exact_search"]["primary_multistart"]
    primary_starts = _select_separated(
        scored,
        count=int(primary_contract["start_count"]),
        pairwise_minimum=float(
            primary_contract["minimum_pairwise_normalized_linf_distance"]
        ),
    )
    primary_endpoints = [
        _refine_start(
            context,
            mechanism,
            start,
            reference,
            available,
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
        )
        for start in primary_starts
    ]
    provisional_primary = min(primary_endpoints, key=_rank_key)
    exclusion_center = tuple(provisional_primary["normalized"])
    competitor_contract = config["exact_search"]["competitor_multistart"]
    competitor_starts = _select_separated(
        scored,
        count=int(competitor_contract["start_count"]),
        pairwise_minimum=float(
            competitor_contract["minimum_pairwise_normalized_linf_distance"]
        ),
        exclusion_center=exclusion_center,
        exclusion_minimum=float(
            competitor_contract["minimum_normalized_linf_distance_from_primary"]
        ),
    )
    competitor_endpoints = [
        _refine_start(
            context,
            mechanism,
            start,
            reference,
            available,
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
            exclusion_center=exclusion_center,
            exclusion_minimum=float(
                competitor_contract["minimum_normalized_linf_distance_from_primary"]
            ),
        )
        for start in competitor_starts
    ]
    endpoints = [*primary_endpoints, *competitor_endpoints]
    primary = min(endpoints, key=_rank_key)
    minimum_competitor_distance = float(
        competitor_contract["minimum_normalized_linf_distance_from_primary"]
    )
    competitors = [
        row
        for row in endpoints
        if _normalized_linf(tuple(row["normalized"]), tuple(primary["normalized"]))
        >= minimum_competitor_distance
    ]
    if not competitors:
        raise ValueError("the finite exact search did not retain a separated competitor")
    competitor = min(competitors, key=_rank_key)
    return {
        "objective_source": "EXACT_LTM",
        "primary": primary,
        "competitor": competitor,
        "normalized_linf_separation": _normalized_linf(
            tuple(primary["normalized"]), tuple(competitor["normalized"])
        ),
        "global_candidate_count": len(scored),
        "primary_start_sequence_indices": [
            int(row["sequence_index"]) for row in primary_starts
        ],
        "competitor_start_sequence_indices": [
            int(row["sequence_index"]) for row in competitor_starts
        ],
    }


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
    correct = mechanism_results[correct_mechanism]
    wrong = mechanism_results[wrong_mechanism]
    if float(correct["primary"]["exact_residual"]) > tolerance:
        failures.add("CORRECT_MECHANISM_ENVELOPE_MISS")
    if issue_time == 1500:
        if float(wrong["primary"]["exact_residual"]) <= tolerance:
            failures.add("EARLY_MECHANISM_CONFUSION")
        primary_error = _parameter_errors(
            correct["primary"]["profile"], reference["profile"]
        )["severity"]
        threshold = float(
            config["issue_time_semantics"]["1500"]["maximum_absolute_severity_error"]
        )
        if primary_error > threshold + numerical:
            failures.add("EARLY_SEVERITY_MISS")
        competitor_error = _parameter_errors(
            correct["competitor"]["profile"], reference["profile"]
        )["severity"]
        if (
            float(correct["competitor"]["exact_residual"]) <= tolerance
            and competitor_error > threshold + numerical
        ):
            failures.add("UNRESOLVED_COMPETITOR")
    elif issue_time == 3600:
        terminal = config["issue_time_semantics"]["3600"]
        thresholds = {
            "severity": float(terminal["maximum_absolute_severity_error"]),
            "recovery_start_seconds": float(
                terminal["maximum_absolute_recovery_start_error_seconds"]
            ),
            "recovery_duration_seconds": float(
                terminal["maximum_absolute_recovery_duration_error_seconds"]
            ),
        }
        primary_errors = _parameter_errors(
            correct["primary"]["profile"], reference["profile"]
        )
        if any(
            primary_errors[name] > threshold + numerical
            for name, threshold in thresholds.items()
        ):
            failures.add("TERMINAL_PARAMETER_MISS")
        competitor_errors = _parameter_errors(
            correct["competitor"]["profile"], reference["profile"]
        )
        if float(correct["competitor"]["exact_residual"]) <= tolerance and any(
            competitor_errors[name] > threshold + numerical
            for name, threshold in thresholds.items()
        ):
            failures.add("UNRESOLVED_COMPETITOR")
    return failures


def _public_solution(solution: dict[str, Any]) -> dict[str, Any]:
    return {
        "profile": solution["profile"],
        "normalized_coordinates": list(solution["normalized"]),
        "exact_maximum_absolute_residual_vehicles": float(
            solution["exact_residual"]
        ),
        "level_summaries": solution["level_summaries"],
    }


def _evaluate_stage(
    context: dict[str, Any],
    references: list[dict[str, Any]],
    global_banks: dict[str, list[dict[str, Any]]],
    *,
    stage_name: str,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, Any]:
    config = context["config"]
    before = dict(budget)
    failures: set[str] = set()
    rows: list[dict[str, Any]] = []
    for reference in references:
        for design in DESIGNS:
            for issue_time in config["reuse_contract"]["issue_times_seconds"]:
                available = _available_mask(context, design, int(issue_time))
                mechanism_results: dict[str, dict[str, Any]] = {}
                for mechanism in MECHANISMS:
                    search = _exact_search(
                        context,
                        mechanism,
                        global_banks[mechanism],
                        reference["observations"],
                        available,
                        cache=cache,
                        budget=budget,
                        cache_stats=cache_stats,
                    )
                    mechanism_results[mechanism] = {
                        "objective_source": search["objective_source"],
                        "primary": search["primary"],
                        "competitor": search["competitor"],
                        "normalized_linf_separation": search[
                            "normalized_linf_separation"
                        ],
                        "global_candidate_count": search["global_candidate_count"],
                        "primary_start_sequence_indices": search[
                            "primary_start_sequence_indices"
                        ],
                        "competitor_start_sequence_indices": search[
                            "competitor_start_sequence_indices"
                        ],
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
                                "objective_source": result["objective_source"],
                                "primary": _public_solution(result["primary"]),
                                "competitor": _public_solution(result["competitor"]),
                                "normalized_linf_separation": float(
                                    result["normalized_linf_separation"]
                                ),
                                "global_candidate_count": int(
                                    result["global_candidate_count"]
                                ),
                                "primary_start_sequence_indices": result[
                                    "primary_start_sequence_indices"
                                ],
                                "competitor_start_sequence_indices": result[
                                    "competitor_start_sequence_indices"
                                ],
                            }
                            for mechanism, result in mechanism_results.items()
                        },
                        "failure_reasons": sorted(issue_failures),
                    }
                )
    stage_key = "stage_a" if stage_name == "STAGE_A" else "stage_b"
    stage_budget = config["execution_budget"][stage_key]
    deltas = {
        key: int(budget[key]) - int(before[key])
        for key in (
            "search_count",
            "pattern_neighbor_request_count",
            "global_exact_objective_evaluation_count",
            "pattern_exact_objective_evaluation_count",
        )
    }
    if deltas["search_count"] != int(stage_budget["search_count"]):
        raise ValueError("the stage exact-search count differs")
    if deltas["global_exact_objective_evaluation_count"] != int(
        stage_budget["global_exact_objective_evaluations"]
    ):
        raise ValueError("the stage global exact-objective count differs")
    if deltas["pattern_neighbor_request_count"] > int(
        stage_budget["maximum_pattern_neighbor_ltm_requests_without_deduplication"]
    ) or deltas["pattern_exact_objective_evaluation_count"] != deltas[
        "pattern_neighbor_request_count"
    ]:
        raise ValueError("the stage pattern-refinement budget differs")
    ordered = config["failure_status_precedence"]
    base_status = next((status for status in ordered if status in failures), None)
    status = (
        config["stage_success_status"][stage_key]
        if base_status is None
        else f"{stage_name}_{base_status}"
    )
    return {
        "stage": stage_name,
        "status": status,
        "passed": base_status is None,
        "failure_reasons": [status for status in ordered if status in failures],
        "assessment_rows": rows,
        "stage_search_budget": deltas,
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
            request_kind="REFERENCE",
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
        {key: value for key, value in reference.items() if key != "observations"}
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
        global_banks = _build_global_bank(
            context, cache=cache, budget=budget, cache_stats=cache_stats
        )
        _log(log_handle, "EXACT_GLOBAL_BANK_COMPLETED", ltm_request_count=512)
        references = _ltm_references(
            context, cache=cache, budget=budget, cache_stats=cache_stats
        )
        _log(log_handle, "STAGE_A_REFERENCES_COMPLETED", reference_count=len(references))
        evaluation = _evaluate_stage(
            context,
            references,
            global_banks,
            stage_name="STAGE_A",
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
        )
        evaluation["references"] = _reference_summary(references)
        return evaluation, {"global_banks": global_banks}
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
            stage_state["global_banks"],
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
        "search_count": "search_count",
        "global_candidate_request_count": "global_candidate_ltm_run_count",
        "reference_request_count": "same_generator_reference_ltm_run_count",
        "pattern_neighbor_request_count": "maximum_pattern_neighbor_ltm_requests_without_deduplication",
        "global_exact_objective_evaluation_count": "global_exact_objective_evaluations",
        "pattern_exact_objective_evaluation_count": "maximum_pattern_exact_objective_evaluations",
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
                "exact_search": config["exact_search"],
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
        description="Run the frozen exact-LTM downstream off-grid inversion."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    result = run_experiment(
        config,
        output_dir=args.output_dir,
        source_commit=args.source_commit,
        server_execution_ack=args.server_execution_ack,
    )
    print(_compact_json({"status": result["status"], "output_dir": str(args.output_dir)}))
    return 0 if result["status"] != config["technical_failure_status"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
