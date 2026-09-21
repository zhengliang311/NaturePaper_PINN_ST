"""Run the frozen D4 development and one-shot V8 complete-search study."""

from __future__ import annotations

import argparse
import copy
import importlib.util
import itertools
import json
import platform
import socket
import sys
import time
from collections import Counter
from pathlib import Path
from types import ModuleType
from typing import Any, TextIO

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = (
    ROOT / "configs/physics/t1_complete_search_d4_v8_cross_generator_v0.1.json"
)
QUALIFICATION_RUNNER = (
    ROOT
    / "scripts/experiments/run_t1_ctm25_ltm_set_valued_sequential_qualification_v01.py"
)


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


QUAL = _load_module("t1_cross_generator_complete_search_source_v01", QUALIFICATION_RUNNER)
BASE = QUAL.BASE
MECHANISMS = tuple(QUAL.MECHANISMS)
DESIGNS = tuple(QUAL.DESIGNS)
PARAMETERS = tuple(QUAL.PARAMETERS)
PhysicalInvalidity = QUAL.PhysicalInvalidity
AXIS_DIRECTIONS = tuple(
    (axis, direction) for axis in range(3) for direction in (-1, 1)
)
NEIGHBORHOOD_DIRECTIONS = tuple(
    direction
    for direction in itertools.product((-1, 0, 1), repeat=3)
    if direction != (0, 0, 0)
)


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    QUAL._log(handle, event, **fields)


def _load_json(relative_path: str) -> dict[str, Any]:
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def _host_environment() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        "operating_system": platform.system(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
    }


def _stage_budget(profile_count: int, *, include_global_bank: bool) -> dict[str, Any]:
    references = profile_count * len(MECHANISMS)
    rows = references * len(DESIGNS) * 2
    searches = rows * len(MECHANISMS)
    global_requests = 4096 * len(MECHANISMS) if include_global_bank else 0
    axis_requests = searches * 36
    neighborhood_requests = searches * 104
    truth_requests = references
    maximum_ltm_runs = (
        global_requests + axis_requests + neighborhood_requests + truth_requests
    )
    ctm_runs = references
    ltm_steps = maximum_ltm_runs * 3600
    ctm_steps = ctm_runs * 14400
    global_objectives = searches * 4096
    axis_objectives = axis_requests
    neighborhood_objectives = neighborhood_requests
    return {
        "reference_count": references,
        "row_count": rows,
        "search_count": searches,
        "fixed_set_invariant_check_count": references * 8,
        "maximum_ctm_run_count": ctm_runs,
        "maximum_ltm_run_count": maximum_ltm_runs,
        "maximum_total_run_count": maximum_ltm_runs + ctm_runs,
        "global_candidate_ltm_request_count": global_requests,
        "axis_ltm_request_count": axis_requests,
        "endpoint_neighborhood_ltm_request_count": neighborhood_requests,
        "post_search_truth_ltm_request_count": truth_requests,
        "global_exact_objective_evaluations": global_objectives,
        "axis_exact_objective_evaluations": axis_objectives,
        "endpoint_neighborhood_exact_objective_evaluations": neighborhood_objectives,
        "maximum_exact_search_objective_evaluations": (
            global_objectives + axis_objectives + neighborhood_objectives
        ),
        "post_search_truth_residual_evaluations": rows,
        "maximum_ltm_solver_steps": ltm_steps,
        "maximum_ctm_solver_steps": ctm_steps,
        "maximum_total_solver_steps": ltm_steps + ctm_steps,
        "maximum_ltm_link_steps": ltm_steps * 5,
        "maximum_ctm_cell_updates": ctm_steps * 400,
        "maximum_assumes_no_cache_deduplication": True,
    }


def _sum_budgets(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in left:
        if key == "maximum_assumes_no_cache_deduplication":
            result[key] = bool(left[key] and right[key])
        else:
            result[key] = int(left[key]) + int(right[key])
    return result


def _expected_budget() -> dict[str, dict[str, Any]]:
    development = _stage_budget(4, include_global_bank=True)
    validation = _stage_budget(8, include_global_bank=False)
    return {
        "development_through_gate": development,
        "validation_increment_after_development_pass": validation,
        "maximum": _sum_budgets(development, validation),
    }


def _validate_latin_hypercube(
    algorithm_config: dict[str, Any],
    profiles: list[dict[str, Any]],
    *,
    prefix: str,
) -> None:
    count = len(profiles)
    if [row["profile_id"] for row in profiles] != [
        f"{prefix}{index:02d}" for index in range(1, count + 1)
    ]:
        raise ValueError(f"the {prefix} profile identities differ")
    normalized = np.asarray(
        [row["normalized_coordinates"] for row in profiles], dtype=np.float64
    )
    if (
        normalized.shape != (count, 3)
        or np.any(normalized < 0.0)
        or np.any(normalized >= 1.0)
        or any(
            sorted(np.floor(count * normalized[:, axis]).astype(int).tolist())
            != list(range(count))
            for axis in range(3)
        )
    ):
        raise ValueError(f"the {prefix} profiles are not their frozen Latin hypercube")
    for row, expected in zip(profiles, normalized):
        actual = np.asarray(BASE._normalize_profile(algorithm_config, row), dtype=float)
        if not np.allclose(actual, expected, rtol=0.0, atol=1e-14):
            raise ValueError(f"a {prefix} profile differs from its normalized coordinates")
        for field in ("recovery_start_seconds", "recovery_duration_seconds"):
            for time_step in (1.0, 0.5, 0.25):
                coordinate = float(row[field]) / time_step
                if not np.isclose(coordinate, round(coordinate), rtol=0.0, atol=1e-12):
                    raise ValueError(f"a {prefix} profile is not aligned to every CTM grid")


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    reuse = config["reuse_contract"]
    cross_config = _load_json(reuse["base_cross_generator_config_path"])
    if cross_config["experiment_id"] != reuse["base_cross_generator_experiment_id"]:
        raise ValueError("the reused cross-generator experiment identity differs")
    if (
        cross_config["reuse_contract"]["set_valued_config_path"]
        != reuse["set_valued_config_path"]
        or _load_json(reuse["set_valued_config_path"])["experiment_id"]
        != reuse["set_valued_experiment_id"]
    ):
        raise ValueError("the reused set-valued experiment identity differs")
    cross_context = QUAL._validate_contract(copy.deepcopy(cross_config))
    algorithm_config = cross_context["config"]
    if (
        tuple(reuse["mechanism_order"]) != MECHANISMS
        or tuple(reuse["information_design_order"]) != DESIGNS
        or reuse["issue_times_seconds"] != [1500, 3600]
        or float(reuse["absolute_tolerance_vehicles"])
        != float(cross_config["reuse_contract"]["absolute_tolerance_vehicles"])
        or reuse["physical_validity"]
        != cross_config["reuse_contract"]["physical_validity"]
    ):
        raise ValueError("the inherited mechanism, time, tolerance, or physics differs")

    policy = config["execution_policy"]
    if (
        policy["allowed_output_files"] != ["run.log", "run-summary.json"]
        or policy["supported_python"] != ">=3.11,<3.14"
        or not policy["development_and_validation_must_share_one_process_and_cache"]
        or not policy["validation_reference_generation_requires_development_pass"]
    ):
        raise ValueError("the server execution or compact-output contract differs")

    generator = config["reference_generator"]
    duration = int(cross_context["parent_config"]["simulation"]["duration_seconds"])
    free_flow = float(cross_context["base_config"]["fundamental_diagram"]["free_flow_speed_mps"])
    congestion = float(cross_context["base_config"]["fundamental_diagram"]["congestion_wave_speed_mps"])
    if (
        generator["method"] != "GODUNOV_CTM"
        or float(generator["cell_width_m"]) != 6.25
        or float(generator["time_step_seconds"]) != 0.25
        or int(generator["link_count"]) != 5
        or int(generator["cells_per_link"]) != 80
        or int(generator["cell_count"]) != 400
        or int(generator["solver_steps_per_run"]) != 14400
        or duration / float(generator["time_step_seconds"]) != 14400
        or 500.0 / float(generator["cell_width_m"]) != 80
        or max(free_flow, congestion)
        * float(generator["time_step_seconds"])
        / float(generator["cell_width_m"])
        >= 1.0
    ):
        raise ValueError("the frozen 6.25 m CTM reference grid differs or violates CFL")

    observation = config["observation_operator"]
    inherited_observation = cross_config["observation_operator"]
    for key in (
        "expected_time_bin_count",
        "sensor_count",
        "expected_slot_count",
        "sensor_order",
        "source_column_indices",
    ):
        if observation[key] != inherited_observation[key]:
            raise ValueError(f"the observation field {key} differs")
    for design in DESIGNS:
        for issue_time in reuse["issue_times_seconds"]:
            expected = cross_config["information_designs"][design][
                "expected_available_slot_count_by_issue_time"
            ][str(issue_time)]
            if int(observation["expected_available_slot_count"][design][str(issue_time)]) != int(expected):
                raise ValueError("an available-observation count differs")

    development_profiles = config["development_profiles"]
    validation_profiles = config["validation_profiles"]
    if len(development_profiles) != 4 or len(validation_profiles) != 8:
        raise ValueError("the D4/V8 profile counts differ")
    _validate_latin_hypercube(
        algorithm_config, development_profiles, prefix="D"
    )
    _validate_latin_hypercube(
        algorithm_config, validation_profiles, prefix="V"
    )

    global_profiles = BASE._shifted_halton_profiles(algorithm_config)
    old_profiles = [
        *algorithm_config["development_truth_profiles"],
        *BASE._holdout_profiles(algorithm_config),
        *cross_config["prospective_profiles"],
    ]
    new_profiles = [*development_profiles, *validation_profiles]
    old_coordinates = {BASE._profile_coordinates(row) for row in old_profiles}
    global_coordinates = {
        BASE._profile_coordinates(row["profile"]) for row in global_profiles
    }
    new_coordinates = {BASE._profile_coordinates(row) for row in new_profiles}
    if (
        len(new_coordinates) != 12
        or new_coordinates & old_coordinates
        or new_coordinates & global_coordinates
    ):
        raise ValueError("a new truth coordinate is duplicated or crosses an old cohort")

    def cache_keys(rows: list[dict[str, Any]]) -> set[tuple[str, float, float, float]]:
        return {
            BASE._profile_cache_key(mechanism, row)
            for mechanism in MECHANISMS
            for row in rows
        }

    new_cache_keys = cache_keys(new_profiles)
    development_cache_keys = cache_keys(development_profiles)
    validation_cache_keys = cache_keys(validation_profiles)
    old_cache_keys = cache_keys(old_profiles)
    global_cache_keys = cache_keys([row["profile"] for row in global_profiles])
    if (
        len(new_cache_keys) != 24
        or development_cache_keys & validation_cache_keys
        or new_cache_keys & old_cache_keys
        or new_cache_keys & global_cache_keys
        or len(global_cache_keys) != 8192
    ):
        raise ValueError("a rounded LTM cache key is duplicated or crosses a cohort")

    search = config["search_contract"]
    inherited_search = cross_config["search_contract"]
    if (
        int(search["global_candidate_count_per_mechanism"]) != 4096
        or search["global_sequence"] != inherited_search["global_sequence"]
        or not search["fixed_bank_is_solved_once_in_one_process"]
        or not search["fixed_bank_sequential_inclusion_is_reported_separately"]
        or not search["adaptive_results_are_reported_per_row_without_nesting_claim"]
        or not search["truth_coordinates_are_not_search_inputs"]
        or not search["post_search_exact_ltm_truth_diagnostic"]
    ):
        raise ValueError("the complete-search global contract differs")
    axis = search["axis_search"]
    neighborhood = search["endpoint_neighborhood"]
    if (
        tuple(float(value) for value in axis["normalized_step_sequence"])
        != (1 / 32, 1 / 64, 1 / 128, 1 / 256, 1 / 512, 1 / 1024)
        or int(axis["request_count_per_level"]) != 6
        or int(axis["request_count_per_search"]) != 36
        or axis["boundary_handling"]
        != "CLIP_EACH_COORDINATE_TO_UNIT_INTERVAL_KEEP_ALL_DIRECTION_REQUESTS"
        or axis["early_stop_allowed"]
        or tuple(float(value) for value in neighborhood["normalized_step_sequence"])
        != (1 / 32, 1 / 64, 1 / 128, 1 / 256)
        or int(neighborhood["direction_count_per_scale"]) != 26
        or int(neighborhood["request_count_per_search"]) != 104
        or neighborhood["boundary_handling"]
        != "REFLECT_EACH_COORDINATE_TO_UNIT_INTERVAL_KEEP_ALL_DIRECTION_REQUESTS"
        or neighborhood["early_stop_allowed"]
        or not neighborhood["center_is_fixed_across_all_scales"]
    ):
        raise ValueError("the axis or endpoint-neighborhood search differs")

    if config["execution_budget"] != _expected_budget():
        raise ValueError("the complete-search execution budget differs from its derivation")
    rules = config["stage_rule"]
    for stage, profiles in (
        ("development", development_profiles),
        ("validation", validation_profiles),
    ):
        derived = _stage_budget(
            len(profiles), include_global_bank=(stage == "development")
        )
        for key in (
            "reference_count",
            "row_count",
            "search_count",
            "fixed_set_invariant_check_count",
        ):
            if int(rules[stage][key]) != int(derived[key]):
                raise ValueError(f"the {stage} matrix rule differs")
        if rules[stage]["required_row_status"] != "FINITE_MECHANISM_SEPARATED":
            raise ValueError(f"the {stage} required row status differs")

    masks: dict[tuple[str, int], np.ndarray] = {}
    for design in DESIGNS:
        for issue_time in reuse["issue_times_seconds"]:
            mask = BASE._available_mask(cross_context, design, int(issue_time))
            if int(np.count_nonzero(mask)) != int(
                observation["expected_available_slot_count"][design][str(issue_time)]
            ):
                raise ValueError("an inherited availability mask has the wrong count")
            masks[(design, int(issue_time))] = mask
    for design in DESIGNS:
        if not np.all(
            np.logical_or(~masks[(design, 1500)], masks[(design, 3600)])
        ):
            raise ValueError("an information mask is not nested over time")

    ctm_parent_config = copy.deepcopy(cross_context["parent_config"])
    ctm_parent_config["simulation"]["time_step_seconds"] = float(
        generator["time_step_seconds"]
    )
    ctm_parent_config["generators"]["stage_b_external_references"][
        "cell_width_m"
    ] = float(generator["cell_width_m"])
    development_references = BASE._reference_definitions(
        development_profiles, "COMPLETE_SEARCH_DEVELOPMENT"
    )
    validation_references = BASE._reference_definitions(
        validation_profiles, "COMPLETE_SEARCH_ONE_SHOT_VALIDATION"
    )
    return {
        **cross_context,
        "public_config": config,
        "config": algorithm_config,
        "global_profiles": global_profiles,
        "ctm_parent_config": ctm_parent_config,
        "development_references": development_references,
        "validation_references": validation_references,
        "masks": masks,
        "preflight": {
            "new_truth_coordinate_count": len(new_coordinates),
            "new_truth_cache_key_count": len(new_cache_keys),
            "global_cache_key_count": len(global_cache_keys),
            "old_truth_coordinate_overlap_count": len(new_coordinates & old_coordinates),
            "global_coordinate_overlap_count": len(new_coordinates & global_coordinates),
            "old_truth_cache_key_overlap_count": len(new_cache_keys & old_cache_keys),
            "global_cache_key_overlap_count": len(new_cache_keys & global_cache_keys),
            "all_time_coordinates_align_to_1_0p5_0p25_seconds": True,
        },
    }


def _empty_budget() -> dict[str, int]:
    return QUAL._empty_realized_budget()


def _budget_snapshot(budget: dict[str, int]) -> dict[str, int]:
    return {key: int(value) for key, value in budget.items()}


def _counter_delta(after: dict[str, int], before: dict[str, int]) -> dict[str, int]:
    return {key: int(after[key]) - int(before[key]) for key in after}


def _cache_snapshot(cache_stats: dict[str, int]) -> dict[str, int]:
    return {key: int(value) for key, value in cache_stats.items()}


def _ctm_references(
    context: dict[str, Any],
    definitions: list[dict[str, Any]],
    budget: dict[str, int],
    log_handle: TextIO,
) -> list[dict[str, Any]]:
    public = context["public_config"]
    generator = public["reference_generator"]
    expected_shape = (
        int(public["observation_operator"]["expected_time_bin_count"]),
        int(public["observation_operator"]["sensor_count"]),
    )
    expected_cfl = max(
        float(context["base_config"]["fundamental_diagram"]["free_flow_speed_mps"]),
        float(context["base_config"]["fundamental_diagram"]["congestion_wave_speed_mps"]),
    ) * float(generator["time_step_seconds"]) / float(generator["cell_width_m"])
    references: list[dict[str, Any]] = []
    for definition in definitions:
        reference_id = definition["reference_id"]
        _log(log_handle, "CTM_REFERENCE_STARTED", reference_id=reference_id)
        observations, summary = BASE.DOWNSTREAM_RUNNER._run_ctm_reference(
            context["ctm_parent_config"],
            context["base_config"],
            definition["truth_mechanism"],
            definition["profile"],
            context["source_column_indices"],
        )
        QUAL._add_ctm_budget(budget, summary)
        observations = np.asarray(observations, dtype=np.float64)
        if observations.shape != expected_shape or not np.all(np.isfinite(observations)):
            raise PhysicalInvalidity("a 6.25 m CTM reference has invalid observations")
        if (
            summary["method"] != "GODUNOV_CTM"
            or float(summary["cell_width_m"]) != float(generator["cell_width_m"])
            or not np.isclose(float(summary["cfl"]), expected_cfl, rtol=0.0, atol=1e-12)
            or int(summary["budget"]["solver_steps"])
            != int(generator["solver_steps_per_run"])
            or int(summary["budget"]["ctm_cell_updates"])
            != int(generator["solver_steps_per_run"]) * int(generator["cell_count"])
            or not BASE._physical_valid(context["config"], summary)
        ):
            raise PhysicalInvalidity("a 6.25 m CTM reference violates the physical contract")
        references.append(
            {
                **definition,
                "reference_generator": "GODUNOV_CTM_6P25m",
                "observations": observations,
                "physical_diagnostics": {
                    "hard_violation_count": int(summary["hard_violation_count"]),
                    "nonfinite_value_count": int(summary.get("nonfinite_value_count", 0)),
                    "maximum_relative_ledger_error": float(
                        summary["maximum_relative_ledger_error"]
                    ),
                    "cell_width_m": float(summary["cell_width_m"]),
                    "time_step_seconds": float(generator["time_step_seconds"]),
                    "cfl": float(summary["cfl"]),
                    "solver_steps": int(summary["budget"]["solver_steps"]),
                    "ctm_cell_updates": int(summary["budget"]["ctm_cell_updates"]),
                },
            }
        )
        _log(
            log_handle,
            "CTM_REFERENCE_COMPLETED",
            reference_id=reference_id,
            solver_steps=summary["budget"]["solver_steps"],
        )
    return references


def _fixed_bank_search(
    context: dict[str, Any],
    mechanism: str,
    bank: dict[str, Any],
    reference_observations: np.ndarray,
    available: np.ndarray,
    budget: dict[str, int],
) -> tuple[dict[str, Any], dict[tuple[str, float, float, float], dict[str, Any]]]:
    public = QUAL._fixed_bank_search(
        context,
        mechanism,
        bank,
        reference_observations,
        available,
        budget,
    )
    residuals = np.max(
        np.abs(bank["observations"][:, available] - reference_observations[available]),
        axis=1,
    )
    evaluated: dict[tuple[str, float, float, float], dict[str, Any]] = {}
    for index, row in enumerate(bank["rows"]):
        key = BASE._profile_cache_key(mechanism, row["profile"])
        if key in evaluated:
            raise ValueError("the fixed bank contains a duplicate cache key")
        evaluated[key] = {
            "source": "FIXED_BANK",
            "sequence_index": int(row["sequence_index"]),
            "normalized": tuple(float(value) for value in row["normalized"]),
            "profile": dict(row["profile"]),
            "exact_residual": float(residuals[index]),
        }
    return public, evaluated


def _rank_key(point: dict[str, Any]) -> tuple[Any, ...]:
    return (
        float(point["exact_residual"]),
        tuple(float(value) for value in point["normalized"]),
    )


def _evaluate_adaptive_point(
    context: dict[str, Any],
    mechanism: str,
    normalized: tuple[float, float, float],
    reference_observations: np.ndarray,
    available: np.ndarray,
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
    request_kind: str,
) -> tuple[dict[str, Any], bool]:
    misses_before = int(cache_stats["misses"])
    point = BASE._evaluate_normalized_point(
        context,
        mechanism,
        normalized,
        reference_observations,
        available,
        cache=cache,
        budget=budget,
        cache_stats=cache_stats,
        request_kind=request_kind,
    )
    cache_hit = int(cache_stats["misses"]) == misses_before
    return point, cache_hit


def _axis_search(
    context: dict[str, Any],
    mechanism: str,
    start: dict[str, Any],
    start_residual: float,
    reference_observations: np.ndarray,
    available: np.ndarray,
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    current = {
        "source": "FIXED_BANK_START",
        "sequence_index": int(start["sequence_index"]),
        "normalized": tuple(float(value) for value in start["normalized"]),
        "profile": dict(start["profile"]),
        "exact_residual": float(start_residual),
    }
    internal: list[dict[str, Any]] = []
    public: list[dict[str, Any]] = []
    steps = context["public_config"]["search_contract"]["axis_search"][
        "normalized_step_sequence"
    ]
    request_index = 0
    for level_index, raw_step in enumerate(steps):
        step = float(raw_step)
        level_points: list[dict[str, Any]] = []
        center_before = tuple(float(value) for value in current["normalized"])
        for axis, direction in AXIS_DIRECTIONS:
            raw = list(center_before)
            raw[axis] += direction * step
            was_clipped = any(value < 0.0 or value > 1.0 for value in raw)
            clipped = tuple(
                round(min(1.0, max(0.0, float(value))), 15) for value in raw
            )
            point, cache_hit = _evaluate_adaptive_point(
                context,
                mechanism,
                clipped,
                reference_observations,
                available,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
                request_kind="LOCAL",
            )
            point = {"source": "AXIS", **point}
            level_points.append(point)
            internal.append(point)
            public.append(
                {
                    "request_index": request_index,
                    "level_index": level_index,
                    "normalized_step": step,
                    "axis": axis,
                    "direction": direction,
                    "center_before_request": list(center_before),
                    "raw_normalized": [float(value) for value in raw],
                    "normalized": [float(value) for value in clipped],
                    "was_clipped": was_clipped,
                    "cache_hit": cache_hit,
                    "exact_residual_vehicles": float(point["exact_residual"]),
                }
            )
            request_index += 1
        if len(level_points) != 6:
            raise ValueError("an axis level did not execute six direction requests")
        current = min([current, *level_points], key=_rank_key)
    if len(internal) != 36 or len(public) != 36:
        raise ValueError("the axis search did not execute exactly 36 requests")
    return current, internal, public


def _reflect_unit(value: float) -> float:
    reflected = float(value)
    while reflected < 0.0 or reflected > 1.0:
        reflected = -reflected if reflected < 0.0 else 2.0 - reflected
    return round(reflected, 15)


def _endpoint_neighborhood(
    context: dict[str, Any],
    mechanism: str,
    center: dict[str, Any],
    reference_observations: np.ndarray,
    available: np.ndarray,
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    center_normalized = tuple(float(value) for value in center["normalized"])
    steps = context["public_config"]["search_contract"]["endpoint_neighborhood"][
        "normalized_step_sequence"
    ]
    internal: list[dict[str, Any]] = []
    public: list[dict[str, Any]] = []
    request_index = 0
    for scale_index, raw_step in enumerate(steps):
        step = float(raw_step)
        for direction in NEIGHBORHOOD_DIRECTIONS:
            raw = tuple(
                center_normalized[axis] + step * direction[axis]
                for axis in range(3)
            )
            was_reflected = any(value < 0.0 or value > 1.0 for value in raw)
            reflected = tuple(_reflect_unit(value) for value in raw)
            point, cache_hit = _evaluate_adaptive_point(
                context,
                mechanism,
                reflected,
                reference_observations,
                available,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
                request_kind="BOUNDARY",
            )
            point = {"source": "ENDPOINT_NEIGHBORHOOD", **point}
            internal.append(point)
            public.append(
                {
                    "request_index": request_index,
                    "scale_index": scale_index,
                    "normalized_step": step,
                    "direction": list(direction),
                    "fixed_center_normalized": list(center_normalized),
                    "raw_normalized": [float(value) for value in raw],
                    "normalized": [float(value) for value in reflected],
                    "was_reflected": was_reflected,
                    "cache_hit": cache_hit,
                    "exact_residual_vehicles": float(point["exact_residual"]),
                }
            )
            request_index += 1
    if len(internal) != 104 or len(public) != 104:
        raise ValueError("the endpoint neighborhood did not execute exactly 104 requests")
    return internal, public


def _complete_search(
    context: dict[str, Any],
    mechanism: str,
    bank: dict[str, Any],
    reference_observations: np.ndarray,
    available: np.ndarray,
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, Any]:
    fixed, union = _fixed_bank_search(
        context, mechanism, bank, reference_observations, available, budget
    )
    start = fixed["minimum_residual_candidate"]
    endpoint, axis_internal, axis_public = _axis_search(
        context,
        mechanism,
        start,
        float(fixed["minimum_exact_residual_vehicles"]),
        reference_observations,
        available,
        cache=cache,
        budget=budget,
        cache_stats=cache_stats,
    )
    neighborhood_internal, neighborhood_public = _endpoint_neighborhood(
        context,
        mechanism,
        endpoint,
        reference_observations,
        available,
        cache=cache,
        budget=budget,
        cache_stats=cache_stats,
    )
    for point in [*axis_internal, *neighborhood_internal]:
        key = BASE._profile_cache_key(mechanism, point["profile"])
        if key in union:
            if not np.isclose(
                float(union[key]["exact_residual"]),
                float(point["exact_residual"]),
                rtol=0.0,
                atol=1e-12,
            ):
                raise ValueError("a duplicate adaptive coordinate has inconsistent residuals")
        else:
            union[key] = point
    tolerance = float(context["public_config"]["reuse_contract"]["absolute_tolerance_vehicles"])
    feasible = [point for point in union.values() if float(point["exact_residual"]) <= tolerance]
    best = min(union.values(), key=_rank_key)
    fixed_indices = fixed.pop("_finite_sequence_indices")
    fixed["_finite_sequence_indices"] = fixed_indices
    return {
        "mechanism": mechanism,
        "finite_feasible_set_nonempty": bool(feasible),
        "finite_feasible_candidate_count": len(feasible),
        "unique_evaluated_coordinate_count": len(union),
        "planned_objective_evaluation_count": 4096 + 36 + 104,
        "minimum_exact_residual_vehicles": float(best["exact_residual"]),
        "tolerance_margin_vehicles": tolerance - float(best["exact_residual"]),
        "minimum_residual_candidate": {
            "source": best["source"],
            "normalized": [float(value) for value in best["normalized"]],
            "profile": {name: float(best["profile"][name]) for name in PARAMETERS},
        },
        "fixed_bank": fixed,
        "axis_search": {
            "start_sequence_index": int(start["sequence_index"]),
            "start_normalized": list(start["normalized"]),
            "start_residual_vehicles": float(fixed["minimum_exact_residual_vehicles"]),
            "request_count": len(axis_public),
            "requests": axis_public,
            "endpoint_normalized": [float(value) for value in endpoint["normalized"]],
            "endpoint_residual_vehicles": float(endpoint["exact_residual"]),
        },
        "endpoint_neighborhood": {
            "fixed_center_normalized": [float(value) for value in endpoint["normalized"]],
            "fixed_center_residual_vehicles": float(endpoint["exact_residual"]),
            "request_count": len(neighborhood_public),
            "requests": neighborhood_public,
        },
    }


def _evaluate_stage(
    context: dict[str, Any],
    references: list[dict[str, Any]],
    bank_arrays: dict[str, dict[str, Any]],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for reference in references:
        observations = reference["observations"]
        for design in DESIGNS:
            for issue_time in context["public_config"]["reuse_contract"][
                "issue_times_seconds"
            ]:
                available = context["masks"][(design, int(issue_time))]
                mechanism_searches = {
                    mechanism: _complete_search(
                        context,
                        mechanism,
                        bank_arrays[mechanism],
                        observations,
                        available,
                        cache=cache,
                        budget=budget,
                        cache_stats=cache_stats,
                    )
                    for mechanism in MECHANISMS
                }
                status, nonempty = BASE._classify_mechanism_sets(
                    context["config"],
                    reference["truth_mechanism"],
                    mechanism_searches,
                )
                rows.append(
                    {
                        "reference_id": reference["reference_id"],
                        "truth_mechanism": reference["truth_mechanism"],
                        "truth_profile": {
                            name: float(reference["profile"][name])
                            for name in PARAMETERS
                        },
                        "information_design": design,
                        "issue_time_seconds": int(issue_time),
                        "available_observation_count": int(np.count_nonzero(available)),
                        "status": status,
                        "nonempty_mechanism_families": nonempty,
                        "mechanism_searches": mechanism_searches,
                    }
                )
    return rows


def _check_and_strip_fixed_invariants(
    context: dict[str, Any], rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_key = {
        (row["reference_id"], row["information_design"], int(row["issue_time_seconds"])): row
        for row in rows
    }
    reference_ids = sorted({row["reference_id"] for row in rows})
    diagnostics: list[dict[str, Any]] = []
    for reference_id in reference_ids:
        for mechanism in MECHANISMS:
            for design in DESIGNS:
                earlier = by_key[(reference_id, design, 1500)]["mechanism_searches"][mechanism]["fixed_bank"]["_finite_sequence_indices"]
                later = by_key[(reference_id, design, 3600)]["mechanism_searches"][mechanism]["fixed_bank"]["_finite_sequence_indices"]
                if not later.issubset(earlier):
                    raise ValueError("a later fixed-bank set is not a subset of its earlier set")
                diagnostics.append(
                    {
                        "reference_id": reference_id,
                        "mechanism": mechanism,
                        "relation": "LATER_SUBSET_OF_EARLIER",
                        "information_design": design,
                        "earlier_count": len(earlier),
                        "later_count": len(later),
                        "holds": True,
                    }
                )
            for issue_time in (1500, 3600):
                sparse = by_key[(reference_id, "sparse_async", issue_time)]["mechanism_searches"][mechanism]["fixed_bank"]["_finite_sequence_indices"]
                full = by_key[(reference_id, "full_zero_delay_reference", issue_time)]["mechanism_searches"][mechanism]["fixed_bank"]["_finite_sequence_indices"]
                if not full.issubset(sparse):
                    raise ValueError("a full fixed-bank set is not a sparse-set subset")
                diagnostics.append(
                    {
                        "reference_id": reference_id,
                        "mechanism": mechanism,
                        "relation": "FULL_SUBSET_OF_SPARSE",
                        "issue_time_seconds": issue_time,
                        "sparse_count": len(sparse),
                        "full_count": len(full),
                        "holds": True,
                    }
                )
    for row in rows:
        for mechanism in MECHANISMS:
            row["mechanism_searches"][mechanism]["fixed_bank"].pop(
                "_finite_sequence_indices"
            )
    return diagnostics


def _validate_stage_matrix(
    context: dict[str, Any],
    stage: str,
    definitions: list[dict[str, Any]],
    references: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    invariants: list[dict[str, Any]],
    truth_diagnostics: list[dict[str, Any]],
) -> None:
    rule = context["public_config"]["stage_rule"][stage]
    expected_reference_ids = {row["reference_id"] for row in definitions}
    realized_reference_ids = [row["reference_id"] for row in references]
    if (
        len(references) != int(rule["reference_count"])
        or len(realized_reference_ids) != len(set(realized_reference_ids))
        or set(realized_reference_ids) != expected_reference_ids
    ):
        raise ValueError(f"the {stage} CTM reference matrix is incomplete or duplicated")
    expected_row_keys = {
        (reference_id, design, issue_time)
        for reference_id in expected_reference_ids
        for design in DESIGNS
        for issue_time in (1500, 3600)
    }
    realized_row_keys = [
        (row["reference_id"], row["information_design"], int(row["issue_time_seconds"]))
        for row in rows
    ]
    if (
        len(rows) != int(rule["row_count"])
        or len(realized_row_keys) != len(set(realized_row_keys))
        or set(realized_row_keys) != expected_row_keys
    ):
        raise ValueError(f"the {stage} row matrix is incomplete or duplicated")
    known_statuses = set(context["public_config"]["row_status"].values())
    for row in rows:
        if row["status"] not in known_statuses:
            raise ValueError(f"an unknown row status entered {stage}")
        if not np.isfinite(float(row["post_search_exact_ltm_truth_residual_vehicles"])):
            raise ValueError(f"a {stage} truth residual is nonfinite")
        for mechanism in MECHANISMS:
            search = row["mechanism_searches"][mechanism]
            if (
                int(search["planned_objective_evaluation_count"]) != 4236
                or int(search["fixed_bank"]["global_candidate_count"]) != 4096
                or int(search["axis_search"]["request_count"]) != 36
                or len(search["axis_search"]["requests"]) != 36
                or int(search["endpoint_neighborhood"]["request_count"]) != 104
                or len(search["endpoint_neighborhood"]["requests"]) != 104
            ):
                raise ValueError(f"a {stage} complete search has missing planned requests")
    diagnostic_ids = [row["reference_id"] for row in truth_diagnostics]
    if (
        len(diagnostic_ids) != int(rule["reference_count"])
        or len(diagnostic_ids) != len(set(diagnostic_ids))
        or set(diagnostic_ids) != expected_reference_ids
    ):
        raise ValueError(f"the {stage} truth diagnostics are incomplete or duplicated")
    tolerance = float(
        context["public_config"]["reuse_contract"]["absolute_tolerance_vehicles"]
    )
    for diagnostic in truth_diagnostics:
        maximum = float(
            diagnostic["maximum_exact_ltm_truth_residual_vehicles_across_rows"]
        )
        if (
            not np.isfinite(maximum)
            or diagnostic.get(
                "truth_was_not_available_to_candidate_generation_or_search"
            )
            is not True
            or bool(
                diagnostic[
                    "exact_ltm_truth_within_fixed_tolerance_for_every_row"
                ]
            )
            != bool(maximum <= tolerance)
        ):
            raise ValueError(f"a {stage} truth diagnostic violates its frozen role")
    if len(invariants) != int(rule["fixed_set_invariant_check_count"]):
        raise ValueError(f"the {stage} fixed-set invariant matrix is incomplete")
    if any(row.get("holds") is not True for row in invariants):
        raise ValueError(f"a {stage} fixed-set invariant does not hold")


def _stage_outcome(
    context: dict[str, Any], stage: str, rows: list[dict[str, Any]]
) -> dict[str, Any]:
    rule = context["public_config"]["stage_rule"][stage]
    required = rule["required_row_status"]
    tolerance = float(context["public_config"]["reuse_contract"]["absolute_tolerance_vehicles"])
    failures = {
        "SEARCH_FAILURE": sum(row["status"] == "SEARCH_FAILURE" for row in rows),
        "MECHANISM_AMBIGUITY": sum(row["status"] == "MECHANISM_AMBIGUITY" for row in rows),
        "MECHANISM_MISCLASSIFICATION": sum(row["status"] == "MECHANISM_MISCLASSIFICATION" for row in rows),
        "NOMINAL_TRUTH_OUTSIDE_TOLERANCE": sum(
            float(row["post_search_exact_ltm_truth_residual_vehicles"]) > tolerance
            for row in rows
        ),
    }
    passed = all(row["status"] == required for row in rows) and not any(failures.values())
    return {
        "passed": passed,
        "status": rule["pass_status"] if passed else rule["scientific_negative_status"],
        "failure_counts": failures,
    }


def _assert_stage_budget(
    expected: dict[str, Any],
    before: dict[str, int],
    after: dict[str, int],
    cache_before: dict[str, int],
    cache_after: dict[str, int],
) -> dict[str, int]:
    realized = _counter_delta(after, before)
    exact = {
        "ctm_run_count": "maximum_ctm_run_count",
        "ctm_solver_steps": "maximum_ctm_solver_steps",
        "ctm_cell_updates": "maximum_ctm_cell_updates",
        "global_candidate_request_count": "global_candidate_ltm_request_count",
        "local_neighbor_request_count": "axis_ltm_request_count",
        "boundary_neighbor_request_count": "endpoint_neighborhood_ltm_request_count",
        "reference_request_count": "post_search_truth_ltm_request_count",
        "search_count": "search_count",
        "global_exact_objective_evaluation_count": "global_exact_objective_evaluations",
        "local_exact_objective_evaluation_count": "axis_exact_objective_evaluations",
        "boundary_exact_objective_evaluation_count": "endpoint_neighborhood_exact_objective_evaluations",
        "post_search_truth_residual_evaluation_count": "post_search_truth_residual_evaluations",
    }
    for realized_key, expected_key in exact.items():
        if int(realized[realized_key]) != int(expected[expected_key]):
            raise ValueError(f"completed {realized_key} differs from its frozen count")
    maximum = {
        "ltm_run_count": "maximum_ltm_run_count",
        "total_run_count": "maximum_total_run_count",
        "ltm_solver_steps": "maximum_ltm_solver_steps",
        "total_solver_steps": "maximum_total_solver_steps",
        "ltm_link_steps": "maximum_ltm_link_steps",
    }
    for realized_key, expected_key in maximum.items():
        if int(realized[realized_key]) > int(expected[expected_key]):
            raise ValueError(f"realized {realized_key} exceeds its frozen maximum")
    if (
        realized["total_run_count"] != realized["ltm_run_count"] + realized["ctm_run_count"]
        or realized["ltm_solver_steps"] != realized["ltm_run_count"] * 3600
        or realized["ltm_link_steps"] != realized["ltm_solver_steps"] * 5
        or realized["total_solver_steps"]
        != realized["ltm_solver_steps"] + realized["ctm_solver_steps"]
    ):
        raise ValueError("a realized solver budget is internally inconsistent")
    cache_delta = _counter_delta(cache_after, cache_before)
    expected_requests = (
        int(expected["global_candidate_ltm_request_count"])
        + int(expected["axis_ltm_request_count"])
        + int(expected["endpoint_neighborhood_ltm_request_count"])
        + int(expected["post_search_truth_ltm_request_count"])
    )
    if (
        cache_delta["requests"] != expected_requests
        or cache_delta["hits"] + cache_delta["misses"] != cache_delta["requests"]
        or cache_delta["misses"] != realized["ltm_run_count"]
    ):
        raise ValueError("the stage cache accounting differs from traffic evolution")
    exact_objectives = (
        realized["global_exact_objective_evaluation_count"]
        + realized["local_exact_objective_evaluation_count"]
        + realized["boundary_exact_objective_evaluation_count"]
    )
    if exact_objectives != int(expected["maximum_exact_search_objective_evaluations"]):
        raise ValueError("the stage exact-objective count differs")
    return realized


def _public_references(references: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {key: value for key, value in reference.items() if key != "observations"}
        for reference in references
    ]


def _stage_result(
    outcome: dict[str, Any],
    references: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    invariants: list[dict[str, Any]],
    truth_diagnostics: list[dict[str, Any]],
    realized_budget: dict[str, int],
) -> dict[str, Any]:
    return {
        **outcome,
        "reference_count": len(references),
        "references": _public_references(references),
        "row_count": len(rows),
        "status_counts": dict(sorted(Counter(row["status"] for row in rows).items())),
        "fixed_bank_invariants": {
            "all_hold": True,
            "check_count": len(invariants),
            "checks": invariants,
        },
        "post_search_truth_diagnostics": truth_diagnostics,
        "rows": rows,
        "realized_budget": realized_budget,
    }


def run_experiment(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    QUAL._require_server_execution(config, server_execution_ack)
    if not source_commit:
        raise ValueError("source commit must be specified")
    context = _validate_contract(config)
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    started = time.perf_counter()
    budget = _empty_budget()
    cache: dict[tuple[str, float, float, float], dict[str, Any]] = {}
    cache_stats = {"requests": 0, "hits": 0, "misses": 0}
    development_result: dict[str, Any] | None = None
    validation_result: dict[str, Any] = {
        "executed": False,
        "status": "NOT_RUN_DEVELOPMENT_NOT_YET_EVALUATED",
    }
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(
            log_handle,
            "RUN_STARTED",
            experiment_id=config["experiment_id"],
            source_commit=source_commit,
        )
        common = {
            "schema_version": config["schema_version"],
            "experiment_id": config["experiment_id"],
            "scientific_role": config["scientific_role"],
            "source_commit": source_commit,
            "host_environment": _host_environment(),
            "preflight": context["preflight"],
            "development_profiles": config["development_profiles"],
            "validation_profiles": config["validation_profiles"],
            "reference_generator": config["reference_generator"],
            "search_contract": config["search_contract"],
            "stage_rule": config["stage_rule"],
            "maximum_budget": config["execution_budget"],
            "claim_boundary": config["claim_boundary"],
        }
        try:
            zero_budget = _budget_snapshot(budget)
            zero_cache = _cache_snapshot(cache_stats)
            _log(log_handle, "FIXED_LTM_BANK_STARTED", candidate_count=8192)
            global_banks = BASE._build_global_bank(
                context, cache=cache, budget=budget, cache_stats=cache_stats
            )
            bank_arrays = QUAL._bank_arrays(global_banks)
            _log(log_handle, "FIXED_LTM_BANK_COMPLETED", candidate_count=8192)

            _log(log_handle, "DEVELOPMENT_STARTED", reference_count=8)
            development_references = _ctm_references(
                context,
                context["development_references"],
                budget,
                log_handle,
            )
            development_rows = _evaluate_stage(
                context,
                development_references,
                bank_arrays,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
            )
            _log(log_handle, "DEVELOPMENT_SEARCH_COMPLETED", row_count=len(development_rows))
            development_invariants = _check_and_strip_fixed_invariants(
                context, development_rows
            )
            _log(log_handle, "DEVELOPMENT_TRUTH_DIAGNOSTICS_STARTED", reference_count=8)
            development_truth = QUAL._add_post_search_truth_diagnostics(
                context,
                development_references,
                development_rows,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
            )
            _log(log_handle, "DEVELOPMENT_TRUTH_DIAGNOSTICS_COMPLETED", reference_count=8)
            _validate_stage_matrix(
                context,
                "development",
                context["development_references"],
                development_references,
                development_rows,
                development_invariants,
                development_truth,
            )
            development_outcome = _stage_outcome(
                context, "development", development_rows
            )
            development_budget = _assert_stage_budget(
                config["execution_budget"]["development_through_gate"],
                zero_budget,
                _budget_snapshot(budget),
                zero_cache,
                _cache_snapshot(cache_stats),
            )
            development_result = _stage_result(
                development_outcome,
                development_references,
                development_rows,
                development_invariants,
                development_truth,
                development_budget,
            )
            _log(
                log_handle,
                "DEVELOPMENT_COMPLETED",
                status=development_outcome["status"],
            )

            if not development_outcome["passed"]:
                status = development_outcome["status"]
                validation_result = {
                    "executed": False,
                    "status": "NOT_RUN_DEVELOPMENT_NOT_QUALIFIED",
                    "reference_generation_started": False,
                    "profiles_remain_unconsumed": True,
                }
                _log(log_handle, "VALIDATION_NOT_RUN", reason=status)
            else:
                validation_budget_before = _budget_snapshot(budget)
                validation_cache_before = _cache_snapshot(cache_stats)
                validation_result = {
                    "executed": True,
                    "status": "IN_PROGRESS",
                    "reference_generation_started": True,
                    "profiles_remain_unconsumed": False,
                }
                _log(log_handle, "VALIDATION_STARTED", reference_count=16)
                validation_references = _ctm_references(
                    context,
                    context["validation_references"],
                    budget,
                    log_handle,
                )
                validation_rows = _evaluate_stage(
                    context,
                    validation_references,
                    bank_arrays,
                    cache=cache,
                    budget=budget,
                    cache_stats=cache_stats,
                )
                _log(log_handle, "VALIDATION_SEARCH_COMPLETED", row_count=len(validation_rows))
                validation_invariants = _check_and_strip_fixed_invariants(
                    context, validation_rows
                )
                _log(log_handle, "VALIDATION_TRUTH_DIAGNOSTICS_STARTED", reference_count=16)
                validation_truth = QUAL._add_post_search_truth_diagnostics(
                    context,
                    validation_references,
                    validation_rows,
                    cache=cache,
                    budget=budget,
                    cache_stats=cache_stats,
                )
                _log(log_handle, "VALIDATION_TRUTH_DIAGNOSTICS_COMPLETED", reference_count=16)
                _validate_stage_matrix(
                    context,
                    "validation",
                    context["validation_references"],
                    validation_references,
                    validation_rows,
                    validation_invariants,
                    validation_truth,
                )
                validation_outcome = _stage_outcome(
                    context, "validation", validation_rows
                )
                validation_budget = _assert_stage_budget(
                    config["execution_budget"][
                        "validation_increment_after_development_pass"
                    ],
                    validation_budget_before,
                    _budget_snapshot(budget),
                    validation_cache_before,
                    _cache_snapshot(cache_stats),
                )
                validation_result = {
                    "executed": True,
                    "reference_generation_started": True,
                    "profiles_remain_unconsumed": False,
                    **_stage_result(
                        validation_outcome,
                        validation_references,
                        validation_rows,
                        validation_invariants,
                        validation_truth,
                        validation_budget,
                    ),
                }
                status = validation_outcome["status"]
                _log(log_handle, "VALIDATION_COMPLETED", status=status)
            result = {
                **common,
                "status": status,
                "development": development_result,
                "validation": validation_result,
            }
        except Exception as exc:
            status = (
                config["physical_failure_status"]
                if QUAL._is_physical_failure(exc)
                else config["technical_failure_status"]
            )
            result = {
                **common,
                "status": status,
                "development": development_result,
                "validation": validation_result,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
            _log(
                log_handle,
                "RUN_FAILED",
                status=status,
                error_type=type(exc).__name__,
                error=str(exc),
            )
        result.update(
            {
                "realized_budget": budget,
                "realized_exact_search_objective_evaluations": int(
                    budget["global_exact_objective_evaluation_count"]
                    + budget["local_exact_objective_evaluation_count"]
                    + budget["boundary_exact_objective_evaluation_count"]
                ),
                "cache": {
                    **cache_stats,
                    "unique_ltm_trajectory_count": len(cache),
                    "fixed_bank_solved_once": True,
                },
                "elapsed_wall_seconds": time.perf_counter() - started,
            }
        )
        QUAL._write_json(summary_path, result)
        _log(log_handle, "FINAL", status=result["status"])
    return result


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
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
    print(QUAL._compact_json({"status": result["status"], "output_dir": str(args.output_dir)}))
    return (
        2
        if result["status"]
        in {config["technical_failure_status"], config["physical_failure_status"]}
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())
