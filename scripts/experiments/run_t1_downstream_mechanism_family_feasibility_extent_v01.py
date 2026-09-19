#!/usr/bin/env python3
"""Run the exact-LTM mechanism-family feasibility and set-extent study."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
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
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "t1_downstream_mechanism_family_feasibility_extent_v0.1.json"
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
    "t1_downstream_feasibility_extent_source_v01", DOWNSTREAM_RUNNER_PATH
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
    """A completed LTM trajectory violates a frozen physical condition."""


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


def _bounds(config: dict[str, Any]) -> tuple[tuple[float, float], ...]:
    raw = config["feasibility_search"]["parameter_bounds"]
    return tuple(
        (float(raw[name][0]), float(raw[name][1])) for name in PARAMETERS
    )


def _profile_coordinates(profile: dict[str, Any]) -> tuple[float, float, float]:
    return tuple(float(profile[name]) for name in PARAMETERS)  # type: ignore[return-value]


def _normalize_profile(
    config: dict[str, Any], profile: dict[str, Any]
) -> tuple[float, float, float]:
    return tuple(
        (value - lower) / (upper - lower)
        for value, (lower, upper) in zip(_profile_coordinates(profile), _bounds(config))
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


def _shifted_halton_profiles(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate the frozen bank without accepting or reading truth coordinates."""
    contract = config["feasibility_search"]["global_sequence"]
    bases = tuple(int(value) for value in contract["bases"])
    shifts = (math.sqrt(2.0) - 1.0, math.sqrt(3.0) - 1.0, math.sqrt(5.0) - 2.0)
    start = int(contract["index_start"])
    count = int(contract["candidate_count_per_mechanism"])
    rows: list[dict[str, Any]] = []
    for offset in range(count):
        sequence_index = start + offset
        normalized = tuple(
            (_radical_inverse(sequence_index, base) + shift) % 1.0
            for base, shift in zip(bases, shifts)
        )
        rows.append(
            {
                "sequence_index": sequence_index,
                "normalized": normalized,
                "profile": _profile_from_normalized(config, normalized),
            }
        )
    return rows


def _holdout_profiles(config: dict[str, Any]) -> list[dict[str, Any]]:
    contract = config["holdout_truth_design"]
    count = int(contract["point_count"])
    profiles: list[dict[str, Any]] = []
    for i in range(count):
        normalized = (
            (i + 0.5) / count,
            ((3 * i) % count + 0.5) / count,
            ((5 * i) % count + 0.5) / count,
        )
        profiles.append(
            {
                "profile_id": f"{contract['profile_prefix']}{i + 1:02d}",
                **_profile_from_normalized(config, normalized),
            }
        )
    return profiles


def _reference_definitions(
    profiles: list[dict[str, Any]], cohort: str
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for profile in profiles:
        for mechanism in MECHANISMS:
            rows.append(
                {
                    "reference_id": f"{cohort}::{profile['profile_id']}::{mechanism}",
                    "cohort": cohort,
                    "truth_mechanism": mechanism,
                    "profile": {
                        "profile_id": profile["profile_id"],
                        **{name: float(profile[name]) for name in PARAMETERS},
                    },
                }
            )
    return rows


def _cohort_budget(
    config: dict[str, Any], *, profile_count: int, include_global_bank: bool
) -> dict[str, int]:
    mechanisms = len(MECHANISMS)
    designs = len(DESIGNS)
    issue_times = config["reuse_contract"]["issue_times_seconds"]
    references = profile_count * mechanisms
    rows = references * designs * len(issue_times)
    searches = rows * mechanisms
    search = config["feasibility_search"]
    start_count = int(search["multistart"]["start_count"])
    local_levels = len(search["local_axis_search"]["normalized_step_sequence"])
    local_neighbors = int(search["local_axis_search"]["maximum_neighbors_per_level"])
    local_evaluations = searches * start_count * local_levels * local_neighbors
    extent = config["extent_search"]
    anchor_count = int(extent["anchor_count_maximum"])
    boundary_levels = len(extent["boundary_search"]["normalized_step_sequence"])
    boundary_neighbors = int(
        extent["boundary_search"]["maximum_neighbors_per_level"]
    )
    boundary_evaluations = 0
    for issue_time in issue_times:
        mechanism_searches_at_issue = references * designs * mechanisms
        parameter_count = len(extent[str(issue_time)]["reported_parameters"])
        boundary_evaluations += (
            mechanism_searches_at_issue
            * parameter_count
            * 2
            * anchor_count
            * boundary_levels
            * boundary_neighbors
        )
    global_candidates = int(
        search["global_sequence"]["candidate_count_per_mechanism"]
    )
    global_runs = global_candidates * mechanisms if include_global_bank else 0
    global_objectives = searches * global_candidates
    ltm_runs = references + global_runs + local_evaluations + boundary_evaluations
    steps = int(config["reuse_contract"]["simulation"]["duration_seconds"])
    return {
        "same_generator_reference_ltm_run_count": references,
        "global_candidate_ltm_run_count": global_runs,
        "search_count": searches,
        "maximum_local_neighbor_ltm_requests_without_deduplication": local_evaluations,
        "maximum_boundary_neighbor_ltm_requests_without_deduplication": boundary_evaluations,
        "maximum_ltm_run_count": ltm_runs,
        "maximum_solver_steps": ltm_runs * steps,
        "maximum_ltm_link_steps": ltm_runs * steps * 5,
        "global_exact_objective_evaluations": global_objectives,
        "maximum_local_exact_objective_evaluations": local_evaluations,
        "maximum_boundary_exact_objective_evaluations": boundary_evaluations,
        "maximum_exact_objective_evaluations": (
            global_objectives + local_evaluations + boundary_evaluations
        ),
    }


def _derived_budget(config: dict[str, Any]) -> dict[str, Any]:
    development = _cohort_budget(config, profile_count=4, include_global_bank=True)
    holdout = _cohort_budget(config, profile_count=8, include_global_bank=False)
    maximum = {
        key: int(development[key]) + int(holdout[key])
        for key in development
    }
    maximum.update(
        {
            "row_count": 96,
            "solver_steps_per_run": 3600,
            "maximum_total_solver_steps": maximum.pop("maximum_solver_steps"),
            "ltm_link_count": 5,
            "traffic_random_seed_count": 0,
            "mask_seed_count": 1,
            "maximum_assumes_no_cache_deduplication": True,
        }
    )
    ordered_maximum = {
        "same_generator_reference_ltm_run_count": maximum[
            "same_generator_reference_ltm_run_count"
        ],
        "global_candidate_ltm_run_count": maximum[
            "global_candidate_ltm_run_count"
        ],
        "row_count": maximum["row_count"],
        "search_count": maximum["search_count"],
        "maximum_local_neighbor_ltm_requests_without_deduplication": maximum[
            "maximum_local_neighbor_ltm_requests_without_deduplication"
        ],
        "maximum_boundary_neighbor_ltm_requests_without_deduplication": maximum[
            "maximum_boundary_neighbor_ltm_requests_without_deduplication"
        ],
        "maximum_ltm_run_count": maximum["maximum_ltm_run_count"],
        "solver_steps_per_run": maximum["solver_steps_per_run"],
        "maximum_total_solver_steps": maximum["maximum_total_solver_steps"],
        "ltm_link_count": maximum["ltm_link_count"],
        "maximum_ltm_link_steps": maximum["maximum_ltm_link_steps"],
        "global_exact_objective_evaluations": maximum[
            "global_exact_objective_evaluations"
        ],
        "maximum_local_exact_objective_evaluations": maximum[
            "maximum_local_exact_objective_evaluations"
        ],
        "maximum_boundary_exact_objective_evaluations": maximum[
            "maximum_boundary_exact_objective_evaluations"
        ],
        "maximum_exact_objective_evaluations": maximum[
            "maximum_exact_objective_evaluations"
        ],
        "traffic_random_seed_count": maximum["traffic_random_seed_count"],
        "mask_seed_count": maximum["mask_seed_count"],
        "maximum_assumes_no_cache_deduplication": maximum[
            "maximum_assumes_no_cache_deduplication"
        ],
    }
    return {
        "development_through_gate": development,
        "holdout_increment_after_development_pass": holdout,
        "maximum": ordered_maximum,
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
    for issue_time in reuse["issue_times_seconds"]:
        source_index = parent_config[
            "issue_step_indices_relative_to_first_measurement_end"
        ][str(issue_time)]
        if int(source_index) != int(
            reuse["issue_step_indices_relative_to_first_measurement_end"][
                str(issue_time)
            ]
        ):
            raise ValueError("an issue-time index differs from its source")
    if reuse["issue_times_seconds"] != [1500, 3600]:
        raise ValueError("the frozen issue-time pair differs")
    if parent_config["physical_validity"] != reuse["physical_validity"]:
        raise ValueError("the physical-validity contract differs")
    if float(reuse["absolute_tolerance_vehicles"]) != 0.5 or float(
        config["feasibility_search"]["absolute_tolerance_vehicles"]
    ) != 0.5:
        raise ValueError("the finite-feasibility tolerance differs")
    if config["execution_policy"]["allowed_output_files"] != [
        "run.log",
        "run-summary.json",
    ] or config["execution_policy"]["ctm_execution_allowed"]:
        raise ValueError("the compact no-CTM output contract differs")
    if not all(
        config["execution_policy"][key]
        for key in (
            "development_must_complete_before_holdout",
            "development_pass_requires_all_rows_finite_mechanism_separated",
            "holdout_is_one_shot",
            "failed_holdout_must_not_be_relabelled_after_tuning",
        )
    ):
        raise ValueError("the sequential cohort contract differs")
    for key in ("observation_operator", "information_designs"):
        if config[key] != downstream_config[key]:
            raise ValueError(f"the reused downstream {key} contract differs")
    if config["information_designs"]["sparse_async"]["resampling_allowed"]:
        raise ValueError("the downstream sparse mask must not be resampled")

    expected_development = [
        (0.175, 1875.0, 375.0),
        (0.175, 2325.0, 825.0),
        (0.325, 1875.0, 825.0),
        (0.325, 2325.0, 375.0),
    ]
    development_profiles = config["development_truth_profiles"]
    if [_profile_coordinates(row) for row in development_profiles] != expected_development:
        raise ValueError("the four development profiles differ")
    holdout_contract = config["holdout_truth_design"]
    if (
        int(holdout_contract["point_count"]) != 8
        or int(holdout_contract["index_origin"]) != 0
        or holdout_contract["normalized_coordinate_formula"]
        != [
            "(i+0.5)/8",
            "((3*i mod 8)+0.5)/8",
            "((5*i mod 8)+0.5)/8",
        ]
        or not holdout_contract["coordinates_are_not_search_inputs"]
        or not holdout_contract["one_shot_evaluation"]
    ):
        raise ValueError("the holdout Latin-hypercube contract differs")
    holdout_profiles = _holdout_profiles(config)
    if len({_profile_coordinates(row) for row in holdout_profiles}) != 8:
        raise ValueError("the holdout Latin-hypercube points are not unique")

    search = config["feasibility_search"]
    if search["parameter_order"] != list(PARAMETERS) or _bounds(config) != (
        (0.15, 0.35),
        (1800.0, 2400.0),
        (300.0, 900.0),
    ):
        raise ValueError("the parameter order or bounds differ")
    sequence = search["global_sequence"]
    if (
        sequence["type"] != "ADDITIVELY_SHIFTED_UNSCRAMBLED_HALTON"
        or sequence["bases"] != [2, 3, 5]
        or sequence["additive_shift"]
        != ["sqrt(2)-1", "sqrt(3)-1", "sqrt(5)-2"]
        or int(sequence["index_start"]) != 1
        or int(sequence["candidate_count_per_mechanism"]) != 4096
        or not sequence["truth_coordinates_are_not_inputs"]
        or not sequence["truth_coordinates_must_not_appear_in_sequence"]
    ):
        raise ValueError("the shifted Halton contract differs")
    if (
        int(search["multistart"]["start_count"]) != 4
        or float(search["multistart"]["minimum_pairwise_normalized_linf_distance"])
        != 1.0 / 16.0
    ):
        raise ValueError("the four-start separation contract differs")
    expected_steps = [
        1.0 / 32.0,
        1.0 / 64.0,
        1.0 / 128.0,
        1.0 / 256.0,
        1.0 / 512.0,
        1.0 / 1024.0,
    ]
    if (
        search["local_axis_search"]["normalized_step_sequence"] != expected_steps
        or int(search["local_axis_search"]["maximum_neighbors_per_level"]) != 6
        or not search["local_axis_search"][
            "all_evaluated_points_are_retained_for_feasibility"
        ]
        or config["extent_search"]["boundary_search"][
            "normalized_step_sequence"
        ]
        != expected_steps
        or int(
            config["extent_search"]["boundary_search"][
                "maximum_neighbors_per_level"
            ]
        )
        != 6
    ):
        raise ValueError("the six-level axis-search contract differs")
    if config["extent_search"]["1500"]["reported_parameters"] != [PARAMETERS[0]]:
        raise ValueError("the 1500 s extent contract differs")
    if config["extent_search"]["3600"]["reported_parameters"] != list(PARAMETERS):
        raise ValueError("the 3600 s extent contract differs")

    global_profiles = _shifted_halton_profiles(config)
    global_keys = {_profile_coordinates(row["profile"]) for row in global_profiles}
    truths = {
        _profile_coordinates(row)
        for row in [*development_profiles, *holdout_profiles]
    }
    if len(global_profiles) != 4096 or len(global_keys) != 4096:
        raise ValueError("the shifted Halton count or uniqueness differs")
    if global_keys & truths:
        raise ValueError("a truth coordinate appears in the global sequence")
    if config["execution_budget"] != _derived_budget(config):
        raise ValueError("the execution budget differs from its derivation")
    if int(np.count_nonzero(sparse_mask.observed_array())) != 27:
        raise ValueError("the downstream sparse mask slice has changed")
    if any(
        int(np.count_nonzero(sparse_mask.available_by(int(
            reuse["issue_step_indices_relative_to_first_measurement_end"][str(issue)]
        ))))
        != int(
            config["information_designs"]["sparse_async"]
            ["expected_available_slot_count_by_issue_time"][str(issue)]
        )
        for issue in reuse["issue_times_seconds"]
    ):
        raise ValueError("a sparse availability count differs")
    return {
        "config": config,
        "downstream_config": downstream_config,
        "parent_config": parent_config,
        "base_config": base_config,
        "source_mask": source_mask,
        "sparse_mask": sparse_mask,
        "source_column_indices": sparse_mask.source_column_indices,
        "global_profiles": global_profiles,
        "development_references": _reference_definitions(
            development_profiles, "DEVELOPMENT"
        ),
        "holdout_references": _reference_definitions(holdout_profiles, "HOLDOUT"),
        "holdout_profiles": holdout_profiles,
    }


def _candidate_row(
    config: dict[str, Any], mechanism: str, profile: dict[str, Any], *, prefix: str
) -> dict[str, Any]:
    remaining, recovery_start, recovery_duration = _profile_coordinates(profile)
    mechanism_prefix = "SUPPLY" if mechanism == MECHANISM_SUPPLY else "DEMAND_EQ"
    row: dict[str, Any] = {
        "candidate_id": (
            f"{prefix}_{mechanism_prefix}_R{remaining:.12g}_"
            f"START{recovery_start:.12g}_DURATION{recovery_duration:.12g}"
        ),
        "mechanism": mechanism,
        PARAMETERS[0]: remaining,
        PARAMETERS[1]: recovery_start,
        PARAMETERS[2]: recovery_duration,
    }
    if mechanism == MECHANISM_DEMAND:
        scale = float(
            config["parent_config"]["mechanism_library"]
            ["flow_equivalent_demand_contraction"]["multiplier_scale"]
        )
        row["plateau_demand_multiplier"] = min(1.0, scale * remaining)
    return row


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


def _execute_ltm(
    context: dict[str, Any], candidate: dict[str, Any]
) -> tuple[np.ndarray, dict[str, Any], dict[str, int]]:
    return DOWNSTREAM_RUNNER._run_ltm_candidate(
        context["parent_config"],
        context["base_config"],
        candidate,
        context["source_column_indices"],
    )


def _empty_realized_budget() -> dict[str, int]:
    return {
        "ltm_run_count": 0,
        "ctm_run_count": 0,
        "total_run_count": 0,
        "ltm_solver_steps": 0,
        "total_solver_steps": 0,
        "ltm_link_steps": 0,
        "ltm_sending_and_receiving_evaluations": 0,
        "ltm_internal_node_steps": 0,
        "ltm_external_boundary_steps": 0,
        "ctm_cell_updates": 0,
        "global_candidate_request_count": 0,
        "reference_request_count": 0,
        "local_neighbor_request_count": 0,
        "boundary_neighbor_request_count": 0,
        "search_count": 0,
        "global_exact_objective_evaluation_count": 0,
        "local_exact_objective_evaluation_count": 0,
        "boundary_exact_objective_evaluation_count": 0,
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
        "LOCAL": "local_neighbor_request_count",
        "BOUNDARY": "boundary_neighbor_request_count",
    }[request_kind]
    budget[request_counter] += 1
    key = _profile_cache_key(mechanism, profile)
    cache_stats["requests"] += 1
    if key in cache:
        cache_stats["hits"] += 1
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
        "observations": np.asarray(observations, dtype=np.float64),
        "physical": physical,
        "run_budget": run_budget,
    }
    cache[key] = record
    return record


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
                    "normalized": tuple(row["normalized"]),
                    "profile": row["profile"],
                    "observations": record["observations"],
                }
            )
    return banks


def _reference_trajectories(
    context: dict[str, Any],
    definitions: list[dict[str, Any]],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> list[dict[str, Any]]:
    references: list[dict[str, Any]] = []
    for definition in definitions:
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
                "observations": record["observations"],
                "physical_diagnostics": record["physical"],
            }
        )
    return references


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


def _select_separated_starts(
    scored: list[dict[str, Any]], *, count: int, minimum_linf: float
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for row in sorted(scored, key=_rank_key):
        normalized = tuple(row["normalized"])
        if any(
            _normalized_linf(normalized, tuple(existing["normalized"])) < minimum_linf
            for existing in selected
        ):
            continue
        selected.append(row)
        if len(selected) == count:
            return selected
    raise ValueError("the global bank cannot supply four separated starts")


def _axis_neighbors(
    normalized: tuple[float, float, float], step: float
) -> list[tuple[float, float, float]]:
    proposals: list[tuple[float, float, float]] = []
    seen: set[tuple[float, float, float]] = set()
    for axis in range(3):
        for direction in (-1.0, 1.0):
            values = list(normalized)
            values[axis] = min(1.0, max(0.0, values[axis] + direction * step))
            proposal = tuple(round(value, 15) for value in values)
            if proposal != normalized and proposal not in seen:
                seen.add(proposal)
                proposals.append(proposal)  # type: ignore[arg-type]
    return proposals


def _evaluate_normalized_point(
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
) -> dict[str, Any]:
    profile = _profile_from_normalized(context["config"], normalized)
    record = _cached_ltm(
        context,
        mechanism,
        profile,
        cache=cache,
        budget=budget,
        cache_stats=cache_stats,
        request_kind=request_kind,
    )
    residual = _residual(record["observations"], reference_observations, available)
    objective_counter = {
        "LOCAL": "local_exact_objective_evaluation_count",
        "BOUNDARY": "boundary_exact_objective_evaluation_count",
    }[request_kind]
    budget[objective_counter] += 1
    return {
        "normalized": normalized,
        "profile": profile,
        "exact_residual": residual,
    }


def _local_refine_start(
    context: dict[str, Any],
    mechanism: str,
    start: dict[str, Any],
    reference_observations: np.ndarray,
    available: np.ndarray,
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    current = {
        "normalized": tuple(float(value) for value in start["normalized"]),
        "profile": dict(start["profile"]),
        "exact_residual": float(start["exact_residual"]),
    }
    evaluated: list[dict[str, Any]] = []
    for step in context["config"]["feasibility_search"]["local_axis_search"][
        "normalized_step_sequence"
    ]:
        proposals = [
            _evaluate_normalized_point(
                context,
                mechanism,
                normalized,
                reference_observations,
                available,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
                request_kind="LOCAL",
            )
            for normalized in _axis_neighbors(
                tuple(current["normalized"]), float(step)
            )
        ]
        evaluated.extend(proposals)
        current = min([current, *proposals], key=_rank_key)
    return current, evaluated


def _unique_points(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[tuple[float, float, float], dict[str, Any]] = {}
    for point in points:
        key = tuple(round(float(value), 15) for value in point["normalized"])
        if key not in unique or _rank_key(point) < _rank_key(unique[key]):
            unique[key] = point
    return list(unique.values())


def _farthest_feasible_anchors(
    feasible: list[dict[str, Any]], maximum_count: int
) -> list[dict[str, Any]]:
    if not feasible or maximum_count <= 0:
        return []
    if len(feasible) == 1 or maximum_count == 1:
        return [min(feasible, key=_rank_key)]
    pairs: list[tuple[float, tuple[Any, ...], dict[str, Any], dict[str, Any]]] = []
    for axis in range(3):
        minimum_value = min(float(row["normalized"][axis]) for row in feasible)
        maximum_value = max(float(row["normalized"][axis]) for row in feasible)
        low = min(
            (row for row in feasible if float(row["normalized"][axis]) == minimum_value),
            key=_rank_key,
        )
        high = min(
            (row for row in feasible if float(row["normalized"][axis]) == maximum_value),
            key=_rank_key,
        )
        pair_key = tuple(low["normalized"]) + tuple(high["normalized"])
        pairs.append((_normalized_linf(tuple(low["normalized"]), tuple(high["normalized"])), pair_key, low, high))
    _, _, left, right = min(pairs, key=lambda item: (-item[0], item[1]))
    if tuple(left["normalized"]) == tuple(right["normalized"]):
        return [left]
    return [left, right]


def _boundary_refine(
    context: dict[str, Any],
    mechanism: str,
    anchor: dict[str, Any],
    target_axis: int,
    direction: int,
    reference_observations: np.ndarray,
    available: np.ndarray,
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> list[dict[str, Any]]:
    tolerance = float(
        context["config"]["feasibility_search"]["absolute_tolerance_vehicles"]
    )
    current = anchor
    evaluated: list[dict[str, Any]] = []
    for step in context["config"]["extent_search"]["boundary_search"][
        "normalized_step_sequence"
    ]:
        proposals = [
            _evaluate_normalized_point(
                context,
                mechanism,
                normalized,
                reference_observations,
                available,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
                request_kind="BOUNDARY",
            )
            for normalized in _axis_neighbors(
                tuple(current["normalized"]), float(step)
            )
        ]
        evaluated.extend(proposals)
        feasible_moves = [
            row for row in proposals if float(row["exact_residual"]) <= tolerance
        ]
        eligible = [current, *feasible_moves]
        current = min(
            eligible,
            key=lambda row: (
                direction * float(row["normalized"][target_axis]),
                float(row["exact_residual"]),
                *tuple(float(value) for value in row["normalized"]),
            ),
        )
    return evaluated


def _normalized_linf_diameter(points: list[dict[str, Any]]) -> float:
    if len(points) < 2:
        return 0.0
    return max(
        max(float(row["normalized"][axis]) for row in points)
        - min(float(row["normalized"][axis]) for row in points)
        for axis in range(3)
    )


def _public_point(point: dict[str, Any]) -> dict[str, Any]:
    return {
        "normalized": [float(value) for value in point["normalized"]],
        "profile": {name: float(point["profile"][name]) for name in PARAMETERS},
        "exact_residual_vehicles": float(point["exact_residual"]),
    }


def _mechanism_feasibility_search(
    context: dict[str, Any],
    mechanism: str,
    bank: list[dict[str, Any]],
    reference_observations: np.ndarray,
    available: np.ndarray,
    issue_time: int,
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, Any]:
    scored = [
        {
            "normalized": tuple(row["normalized"]),
            "profile": row["profile"],
            "sequence_index": int(row["sequence_index"]),
            "exact_residual": _residual(
                row["observations"], reference_observations, available
            ),
        }
        for row in bank
    ]
    budget["search_count"] += 1
    budget["global_exact_objective_evaluation_count"] += len(scored)
    multistart = context["config"]["feasibility_search"]["multistart"]
    starts = _select_separated_starts(
        scored,
        count=int(multistart["start_count"]),
        minimum_linf=float(multistart["minimum_pairwise_normalized_linf_distance"]),
    )
    retained: list[dict[str, Any]] = list(scored)
    endpoints: list[dict[str, Any]] = []
    for start in starts:
        endpoint, local_points = _local_refine_start(
            context,
            mechanism,
            start,
            reference_observations,
            available,
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
        )
        endpoints.append(endpoint)
        retained.extend(local_points)
    tolerance = float(
        context["config"]["feasibility_search"]["absolute_tolerance_vehicles"]
    )
    unique_before_boundary = _unique_points(retained)
    feasible_before_boundary = [
        row
        for row in unique_before_boundary
        if float(row["exact_residual"]) <= tolerance
    ]
    anchors = _farthest_feasible_anchors(
        feasible_before_boundary,
        int(context["config"]["extent_search"]["anchor_count_maximum"]),
    )
    boundary_route_count = 0
    reported_parameters = context["config"]["extent_search"][str(issue_time)][
        "reported_parameters"
    ]
    for parameter in reported_parameters:
        target_axis = PARAMETERS.index(parameter)
        for direction in (-1, 1):
            for anchor in anchors:
                retained.extend(
                    _boundary_refine(
                        context,
                        mechanism,
                        anchor,
                        target_axis,
                        direction,
                        reference_observations,
                        available,
                        cache=cache,
                        budget=budget,
                        cache_stats=cache_stats,
                    )
                )
                boundary_route_count += 1
    unique_points = _unique_points(retained)
    feasible = [
        row for row in unique_points if float(row["exact_residual"]) <= tolerance
    ]
    parameter_extents: dict[str, dict[str, float]] = {}
    for parameter in reported_parameters:
        values = [float(row["profile"][parameter]) for row in feasible]
        if values:
            parameter_extents[parameter] = {
                "minimum": min(values),
                "maximum": max(values),
                "span": max(values) - min(values),
            }
    minimum = min(retained, key=_rank_key)
    return {
        "mechanism": mechanism,
        "finite_feasible_set_nonempty": bool(feasible),
        "global_candidate_count": len(scored),
        "start_sequence_indices": [int(row["sequence_index"]) for row in starts],
        "local_endpoint_count": len(endpoints),
        "evaluated_objective_count": len(retained),
        "unique_evaluated_coordinate_count": len(unique_points),
        "finite_feasible_candidate_count": len(feasible),
        "minimum_exact_residual_vehicles": float(minimum["exact_residual"]),
        "feasible_anchor_count": len(anchors),
        "feasible_anchors": [_public_point(row) for row in anchors],
        "boundary_route_count": boundary_route_count,
        "parameter_extents_lower_bound": parameter_extents,
        "finite_candidate_normalized_linf_diameter_lower_bound": (
            _normalized_linf_diameter(feasible)
        ),
        "_feasible_points_internal": feasible,
    }


def _classify_mechanism_sets(
    config: dict[str, Any],
    truth_mechanism: str,
    mechanism_results: dict[str, dict[str, Any]],
) -> tuple[str, list[str]]:
    nonempty = [
        mechanism
        for mechanism in MECHANISMS
        if mechanism_results[mechanism]["finite_feasible_set_nonempty"]
    ]
    statuses = config["row_status"]
    if not nonempty:
        return statuses["both_mechanisms_empty"], nonempty
    if len(nonempty) == 2:
        return statuses["both_mechanisms_nonempty"], nonempty
    if nonempty[0] == truth_mechanism:
        return statuses["only_correct_mechanism_nonempty"], nonempty
    return statuses["only_incorrect_mechanism_nonempty"], nonempty


def _diagnose_information_row(
    context: dict[str, Any],
    reference_id: str,
    truth_mechanism: str,
    truth_profile: dict[str, Any],
    design: str,
    issue_time: int,
    mechanism_results: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    status, nonempty = _classify_mechanism_sets(
        context["config"], truth_mechanism, mechanism_results
    )
    truth_normalized = _normalize_profile(context["config"], truth_profile)
    public_results: dict[str, dict[str, Any]] = {}
    for mechanism in MECHANISMS:
        result = mechanism_results[mechanism]
        feasible = result["_feasible_points_internal"]
        public = {
            key: value
            for key, value in result.items()
            if key != "_feasible_points_internal"
        }
        if mechanism == truth_mechanism and feasible:
            truth_distances = [
                _normalized_linf(truth_normalized, tuple(row["normalized"]))
                for row in feasible
            ]
            public["post_search_truth_diagnostic"] = {
                "truth_was_not_used_for_generation_start_or_boundary_search": True,
                "minimum_normalized_linf_distance_from_truth_to_finite_candidate": min(
                    truth_distances
                ),
                "maximum_normalized_linf_distance_from_truth_to_finite_candidate": max(
                    truth_distances
                ),
                "truth_augmented_normalized_linf_diameter_lower_bound": max(
                    float(
                        public[
                            "finite_candidate_normalized_linf_diameter_lower_bound"
                        ]
                    ),
                    max(truth_distances),
                ),
            }
        public_results[mechanism] = public
    return {
        "reference_id": reference_id,
        "truth_mechanism": truth_mechanism,
        "truth_profile": {
            name: float(truth_profile[name]) for name in PARAMETERS
        },
        "information_design": design,
        "issue_time_seconds": issue_time,
        "status": status,
        "nonempty_mechanism_families": nonempty,
        "mechanism_searches": public_results,
    }


def _evaluate_information_row(
    context: dict[str, Any],
    reference: dict[str, Any],
    design: str,
    issue_time: int,
    global_banks: dict[str, list[dict[str, Any]]],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, Any]:
    # Truth fields are intentionally not read until both mechanism searches finish.
    reference_id = reference["reference_id"]
    reference_observations = reference["observations"]
    available = _available_mask(context, design, issue_time)
    mechanism_results: dict[str, dict[str, Any]] = {}
    for mechanism in MECHANISMS:
        mechanism_results[mechanism] = _mechanism_feasibility_search(
            context,
            mechanism,
            global_banks[mechanism],
            reference_observations,
            available,
            issue_time,
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
        )
    return _diagnose_information_row(
        context,
        reference_id,
        reference["truth_mechanism"],
        reference["profile"],
        design,
        issue_time,
        mechanism_results,
    )


def _evaluate_cohort(
    context: dict[str, Any],
    references: list[dict[str, Any]],
    global_banks: dict[str, list[dict[str, Any]]],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for reference in references:
        for design in DESIGNS:
            for issue_time in context["config"]["reuse_contract"][
                "issue_times_seconds"
            ]:
                rows.append(
                    _evaluate_information_row(
                        context,
                        reference,
                        design,
                        int(issue_time),
                        global_banks,
                        cache=cache,
                        budget=budget,
                        cache_stats=cache_stats,
                    )
                )
    status_counts = Counter(row["status"] for row in rows)
    required = context["config"]["cohort_order"][
        "holdout_requires_every_development_row_status"
    ]
    return {
        "row_count": len(rows),
        "all_rows_finite_mechanism_separated": all(
            row["status"] == required for row in rows
        ),
        "status_counts": dict(sorted(status_counts.items())),
        "rows": rows,
    }


def _run_cohort(
    context: dict[str, Any],
    definitions: list[dict[str, Any]],
    global_banks: dict[str, list[dict[str, Any]]],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> dict[str, Any]:
    references = _reference_trajectories(
        context,
        definitions,
        cache=cache,
        budget=budget,
        cache_stats=cache_stats,
    )
    result = _evaluate_cohort(
        context,
        references,
        global_banks,
        cache=cache,
        budget=budget,
        cache_stats=cache_stats,
    )
    result["reference_count"] = len(references)
    result["references"] = [
        {
            key: value
            for key, value in reference.items()
            if key != "observations"
        }
        for reference in references
    ]
    return result


def _assert_budget_within_maximum(
    config: dict[str, Any], budget: dict[str, int]
) -> None:
    maximum = config["execution_budget"]["maximum"]
    comparisons = {
        "reference_request_count": "same_generator_reference_ltm_run_count",
        "global_candidate_request_count": "global_candidate_ltm_run_count",
        "search_count": "search_count",
        "local_neighbor_request_count": "maximum_local_neighbor_ltm_requests_without_deduplication",
        "boundary_neighbor_request_count": "maximum_boundary_neighbor_ltm_requests_without_deduplication",
        "ltm_run_count": "maximum_ltm_run_count",
        "total_solver_steps": "maximum_total_solver_steps",
        "ltm_link_steps": "maximum_ltm_link_steps",
        "global_exact_objective_evaluation_count": "global_exact_objective_evaluations",
        "local_exact_objective_evaluation_count": "maximum_local_exact_objective_evaluations",
        "boundary_exact_objective_evaluation_count": "maximum_boundary_exact_objective_evaluations",
    }
    for realized_key, maximum_key in comparisons.items():
        if int(budget[realized_key]) > int(maximum[maximum_key]):
            raise ValueError(f"realized {realized_key} exceeds its frozen maximum")
    total_objectives = (
        budget["global_exact_objective_evaluation_count"]
        + budget["local_exact_objective_evaluation_count"]
        + budget["boundary_exact_objective_evaluation_count"]
    )
    if total_objectives > int(maximum["maximum_exact_objective_evaluations"]):
        raise ValueError("realized exact objectives exceed their frozen maximum")
    if budget["ctm_run_count"] != 0 or budget["ctm_cell_updates"] != 0:
        raise ValueError("CTM work entered the no-CTM experiment")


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
        common = {
            "schema_version": config["schema_version"],
            "experiment_id": config["experiment_id"],
            "source_commit": source_commit,
            "host_environment": _host_environment(),
            "development_truth_profiles": config["development_truth_profiles"],
            "holdout_truth_profiles": context["holdout_profiles"],
            "feasibility_search": config["feasibility_search"],
            "extent_search": config["extent_search"],
            "maximum_budget": config["execution_budget"]["maximum"],
            "claim_boundary": config["claim_boundary"],
        }
        try:
            global_banks = _build_global_bank(
                context, cache=cache, budget=budget, cache_stats=cache_stats
            )
            _log(log_handle, "GLOBAL_BANK_COMPLETED", request_count=8192)
            development = _run_cohort(
                context,
                context["development_references"],
                global_banks,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
            )
            _log(
                log_handle,
                "DEVELOPMENT_COMPLETED",
                all_rows_finite_mechanism_separated=development[
                    "all_rows_finite_mechanism_separated"
                ],
                status_counts=development["status_counts"],
            )
            if not development["all_rows_finite_mechanism_separated"]:
                result = {
                    **common,
                    "status": config["development_gate_failure_status"],
                    "development": development,
                    "holdout_executed": False,
                    "holdout": None,
                }
            else:
                holdout = _run_cohort(
                    context,
                    context["holdout_references"],
                    global_banks,
                    cache=cache,
                    budget=budget,
                    cache_stats=cache_stats,
                )
                _log(
                    log_handle,
                    "HOLDOUT_COMPLETED",
                    all_rows_finite_mechanism_separated=holdout[
                        "all_rows_finite_mechanism_separated"
                    ],
                    status_counts=holdout["status_counts"],
                )
                status = (
                    config["holdout_success_status"]
                    if holdout["all_rows_finite_mechanism_separated"]
                    else config["holdout_failure_status"]
                )
                result = {
                    **common,
                    "status": status,
                    "development": development,
                    "holdout_executed": True,
                    "holdout_is_one_shot_and_failure_cannot_be_relabelled": True,
                    "holdout": holdout,
                }
            _assert_budget_within_maximum(config, budget)
        except Exception as exc:
            status = (
                config["physical_failure_status"]
                if isinstance(exc, PhysicalInvalidity)
                else config["technical_failure_status"]
            )
            result = {
                **common,
                "status": status,
                "holdout_executed": budget["reference_request_count"] > 8,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        result.update(
            {
                "realized_budget": budget,
                "realized_exact_objective_evaluations": (
                    budget["global_exact_objective_evaluation_count"]
                    + budget["local_exact_objective_evaluation_count"]
                    + budget["boundary_exact_objective_evaluation_count"]
                ),
                "cache": {
                    **cache_stats,
                    "unique_ltm_trajectory_count": len(cache),
                    "deduplication_only_reduces_realized_runs": True,
                    "frozen_maximum_assumes_no_deduplication": True,
                },
                "elapsed_wall_seconds": time.perf_counter() - started,
            }
        )
        _write_json(summary_path, result)
        _log(log_handle, "FINAL", status=result["status"])
    return result


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the exact-LTM mechanism-family feasibility and parameter-set "
            "extent experiment."
        )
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
    return (
        2
        if result["status"]
        in {config["technical_failure_status"], config["physical_failure_status"]}
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())
