"""Run the frozen G5/W8 synchronous differential-evolution T1 study."""

from __future__ import annotations

import argparse
import copy
import importlib.util
import io
import json
import platform
import socket
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, NamedTuple, TextIO

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs/physics/t1_de_global_search_g5_w8_cross_generator_v0.1.json"
D4_RUNNER = ROOT / "scripts/experiments/run_t1_complete_search_d4_v8_cross_generator_v01.py"


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


D4 = _load_module("t1_de_global_search_source_v01", D4_RUNNER)
BASE = D4.BASE
QUAL = D4.QUAL
MECHANISMS = tuple(D4.MECHANISMS)
PARAMETERS = tuple(D4.PARAMETERS)
PhysicalInvalidity = D4.PhysicalInvalidity


class SearchInput(NamedTuple):
    """The complete information surface visible to one DE search."""

    candidate_mechanism: str
    available_flat_indices: tuple[int, ...]
    reference_available_vehicles: tuple[float, ...]


class SearchRuntime(NamedTuple):
    """Mutable accounting local to one reference and one search stage."""

    budget: dict[str, int]
    trajectory_cache: dict[tuple[str, float, float, float], dict[str, Any]]
    cache_stats: dict[str, int]


class ReferenceState:
    def __init__(self, definition: dict[str, Any]) -> None:
        self.definition = definition
        self.budget = _empty_budget()
        self.reference_observations: np.ndarray | None = None
        self.public_reference: dict[str, Any] | None = None
        self.rows: list[dict[str, Any]] = []
        self.truth_diagnostics: list[dict[str, Any]] = []
        self.active_stage: str | None = None
        self.active_cache: (
            dict[tuple[str, float, float, float], dict[str, Any]] | None
        ) = None
        self.active_cache_stats: dict[str, int] | None = None
        self.cache_summaries: list[dict[str, Any]] = []


class ReferenceProcessFailure(RuntimeError):
    """A reference worker failure reconstructed without losing its classification."""

    def __init__(
        self,
        *,
        reference_id: str,
        stage: str,
        original_type: str,
        original_message: str,
        physical: bool,
    ) -> None:
        super().__init__(original_message)
        self.reference_id = reference_id
        self.stage = stage
        self.original_type = original_type
        self.original_message = original_message
        self.physical = physical


class _LockedWriter:
    def __init__(self, handle: TextIO) -> None:
        self._handle = handle
        self._lock = threading.Lock()

    def write(self, value: str) -> int:
        with self._lock:
            return self._handle.write(value)

    def flush(self) -> None:
        with self._lock:
            self._handle.flush()


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    D4._log(handle, event, **fields)


def _host_environment() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        "operating_system": platform.system(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
    }


def _initial_population(search: dict[str, Any]) -> np.ndarray:
    contract = search["initial_population"]
    size = int(search["population_size"])
    multipliers = tuple(int(value) for value in contract["coordinate_multipliers"])
    offset = float(contract["stratum_offset"])
    population = np.asarray(
        [
            [((multiplier * index) % size + offset) / size for multiplier in multipliers]
            for index in range(size)
        ],
        dtype=np.float64,
    )
    if population.shape != (64, 3):
        raise ValueError("the DE initial population shape differs")
    if any(len(np.unique(population[:, axis])) != size for axis in range(3)):
        raise ValueError("a DE initial-population coordinate is not Latin-hypercube stratified")
    if np.any(population <= 0.0) or np.any(population >= 1.0):
        raise ValueError("the DE initial population is outside the open unit cube")
    return population


def _triangular_reflect(values: np.ndarray) -> np.ndarray:
    periodic = np.mod(np.asarray(values, dtype=np.float64), 2.0)
    return np.where(periodic <= 1.0, periodic, 2.0 - periodic)


def _trial_population(
    population: np.ndarray, rng: np.random.Generator, search: dict[str, Any]
) -> np.ndarray:
    size, dimension = population.shape
    mutation = float(search["mutation_factor"])
    crossover = float(search["crossover_probability"])
    trials = np.empty_like(population)
    all_indices = np.arange(size, dtype=np.int64)
    for target in range(size):
        eligible = np.concatenate((all_indices[:target], all_indices[target + 1 :]))
        r1, r2, r3 = rng.choice(eligible, size=3, replace=False)
        mutant = population[r1] + mutation * (population[r2] - population[r3])
        mutant = _triangular_reflect(mutant)
        crossed = rng.random(dimension) < crossover
        crossed[int(rng.integers(0, dimension))] = True
        trials[target] = np.where(crossed, mutant, population[target])
    return trials


def _point_key(residual: float, normalized: np.ndarray) -> tuple[Any, ...]:
    return (float(residual), *tuple(float(value) for value in normalized))


def _synchronous_select(
    population: np.ndarray,
    residuals: np.ndarray,
    trials: np.ndarray,
    trial_residuals: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    next_population = population.copy()
    next_residuals = residuals.copy()
    for index in range(len(population)):
        if _point_key(trial_residuals[index], trials[index]) < _point_key(
            residuals[index], population[index]
        ):
            next_population[index] = trials[index]
            next_residuals[index] = trial_residuals[index]
    return next_population, next_residuals


def _run_de_core(
    search: dict[str, Any], evaluate: Callable[[tuple[float, float, float]], float]
) -> dict[str, Any]:
    population = _initial_population(search)
    rng_contract = search["random_stream"]
    rng = np.random.Generator(np.random.PCG64(int(rng_contract["seed"])))
    unique: set[tuple[float, float, float]] = set()
    feasible_count = 0
    evaluation_count = 0
    tolerance = 0.5

    def evaluate_population(points: np.ndarray) -> np.ndarray:
        nonlocal feasible_count, evaluation_count
        values: list[float] = []
        for raw in points:
            normalized = tuple(float(value) for value in raw)
            residual = float(evaluate(normalized))
            if not np.isfinite(residual) or residual < 0.0:
                raise PhysicalInvalidity("a DE objective residual is invalid")
            unique.add(normalized)
            feasible_count += int(residual <= tolerance)
            evaluation_count += 1
            values.append(residual)
        return np.asarray(values, dtype=np.float64)

    residuals = evaluate_population(population)
    initial_index = min(
        range(len(population)), key=lambda index: _point_key(residuals[index], population[index])
    )
    initial_best = (population[initial_index].copy(), float(residuals[initial_index]))
    for _ in range(int(search["generation_count_after_initial_population"])):
        old_population = population.copy()
        old_residuals = residuals.copy()
        trials = _trial_population(old_population, rng, search)
        trial_residuals = evaluate_population(trials)
        population, residuals = _synchronous_select(
            old_population, old_residuals, trials, trial_residuals
        )
    expected = int(search["exact_objective_evaluations_per_search"])
    if evaluation_count != expected:
        raise ValueError("the DE search did not execute exactly 4096 objectives")
    best_index = min(
        range(len(population)), key=lambda index: _point_key(residuals[index], population[index])
    )
    return {
        "objective_evaluation_count": evaluation_count,
        "unique_normalized_coordinate_count": len(unique),
        "feasible_objective_evaluation_count": feasible_count,
        "finite_feasible_set_nonempty": bool(feasible_count),
        "initial_best_normalized": [float(value) for value in initial_best[0]],
        "initial_best_residual_vehicles": initial_best[1],
        "minimum_normalized": [float(value) for value in population[best_index]],
        "minimum_residual_vehicles": float(residuals[best_index]),
        "final_population_unique_coordinate_count": len(
            {tuple(float(value) for value in row) for row in population}
        ),
    }


def _empty_budget() -> dict[str, int]:
    budget = D4._empty_budget()
    budget["search_available_component_comparison_count"] = 0
    budget["post_search_truth_component_comparison_count"] = 0
    return budget


def _expected_budget(profile_count: int, condition_counts: list[int]) -> dict[str, int | bool]:
    references = profile_count * len(MECHANISMS)
    rows = references * len(condition_counts)
    searches = rows * len(MECHANISMS)
    objectives = searches * 4096
    truth_requests = references
    ltm = objectives + truth_requests
    ctm_steps = references * 14400
    return {
        "ctm_run_count": references,
        "ctm_solver_steps": ctm_steps,
        "ctm_cell_updates": ctm_steps * 400,
        "search_count": searches,
        "search_ltm_request_count": objectives,
        "post_search_truth_ltm_request_count": truth_requests,
        "maximum_ltm_run_count": ltm,
        "maximum_total_run_count": ltm + references,
        "search_exact_objective_evaluation_count": objectives,
        "search_available_component_comparison_count": references
        * 2
        * 4096
        * sum(condition_counts),
        "post_search_truth_residual_evaluation_count": rows,
        "post_search_truth_component_comparison_count": references * sum(condition_counts),
        "maximum_ltm_solver_steps": ltm * 3600,
        "maximum_ltm_link_steps": ltm * 3600 * 5,
        "maximum_total_solver_steps": ltm * 3600 + ctm_steps,
        "maximum_assumes_no_cache_deduplication": True,
    }


def _sum_expected(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in left:
        result[key] = True if isinstance(left[key], bool) else int(left[key]) + int(right[key])
    return result


def _profile_rows(config: dict[str, Any], name: str) -> list[dict[str, Any]]:
    return [copy.deepcopy(row) for row in config[name]]


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    base_path = ROOT / config["reuse_contract"]["complete_search_config_path"]
    base_config = json.loads(base_path.read_text(encoding="utf-8"))
    if base_config["experiment_id"] != config["reuse_contract"]["complete_search_experiment_id"]:
        raise ValueError("the reused complete-search identity differs")
    context = D4._validate_contract(copy.deepcopy(base_config))
    search = config["search_contract"]
    if (
        config["schema_version"] != "1.0"
        or tuple(config["reuse_contract"]["mechanism_order"]) != MECHANISMS
        or search["algorithm"] != "SYNCHRONOUS_DE_RAND_1_BIN"
        or int(search["population_size"]) != 64
        or int(search["generation_count_after_initial_population"]) != 63
        or int(search["exact_objective_evaluations_per_search"]) != 4096
        or float(search["mutation_factor"]) != 0.8
        or float(search["crossover_probability"]) != 0.9
        or search["candidate_generator"] != "EXACT_INDEPENDENT_CUMULATIVE_CURVE_LTM"
        or search["normalized_parameter_bounds"]
        != [[0.0, 1.0], [0.0, 1.0], [0.0, 1.0]]
        or search["boundary_handling"]
        != "TRIANGULAR_REFLECTION_WITH_PERIOD_TWO_PER_COORDINATE"
        or search["selection_tie_break"]
        != "LOWER_RESIDUAL_THEN_NORMALIZED_LEXICOGRAPHIC_ORDER"
        or search["synchronous_population_update"] is not True
        or search["all_generations_are_executed"] is not True
        or search["feasibility_early_stop_allowed"] is not False
        or search["truth_coordinates_or_truth_mechanism_available_to_search"] is not False
        or search["unavailable_observations_are_structurally_masked"] is not True
        or search["cache_scope"] != "WITHIN_ONE_REFERENCE_AND_ONE_EXECUTION_STAGE"
        or search["cache_key"]
        != "MECHANISM_AND_THREE_PARAMETER_COORDINATES_ROUNDED_AS_EXISTING_RUNNER"
        or search["cache_hits_reduce_solver_runs_but_not_REQUESTS_OR_OBJECTIVE_EVALUATIONS"]
        is not True
        or float(config["reuse_contract"]["absolute_tolerance_vehicles"]) != 0.5
    ):
        raise ValueError("the frozen synchronous-DE contract differs")
    if search["initial_population"] != {
        "type": "RANK_ONE_LATIN_HYPERCUBE",
        "coordinate_multipliers": [1, 21, 43],
        "stratum_offset": 0.5,
        "formula": "(((multiplier_j * i) mod 64) + 0.5) / 64 for i=0,...,63",
    }:
        raise ValueError("the frozen DE initial population differs")
    if search["random_stream"] != {
        "bit_generator": "PCG64",
        "seed": 2026092101,
        "same_initial_state_for_every_search": True,
        "selection": "THREE_ORDERED_DISTINCT_INDICES_UNIFORMLY_WITHOUT_REPLACEMENT_EXCLUDING_TARGET",
        "forced_crossover_coordinate": True,
    }:
        raise ValueError("the frozen DE random stream differs")
    initial = _initial_population(search)

    development = _profile_rows(config, "development_profiles")
    validation = _profile_rows(config, "validation_profiles")
    if [row["profile_id"] for row in development] != [f"G{i:02d}" for i in range(1, 6)]:
        raise ValueError("the G5 profile identities differ")
    if [row["profile_id"] for row in validation] != [f"W{i:02d}" for i in range(1, 9)]:
        raise ValueError("the W8 profile identities differ")
    for index, row in enumerate(development):
        expected = (
            (index + 0.5) / 5.0,
            ((2 * index) % 5 + 0.5) / 5.0,
            ((3 * index) % 5 + 0.5) / 5.0,
        )
        if not np.allclose(row["normalized_coordinates"], expected, rtol=0.0, atol=1e-15):
            raise ValueError("a G5 normalized coordinate differs")
    for index, row in enumerate(validation):
        expected = (
            (index + 0.25) / 8.0,
            ((3 * index) % 8 + 0.5) / 8.0,
            ((5 * index) % 8 + 0.75) / 8.0,
        )
        if not np.allclose(row["normalized_coordinates"], expected, rtol=0.0, atol=1e-15):
            raise ValueError("a W8 normalized coordinate differs")
    for row in [*development, *validation]:
        actual = BASE._normalize_profile(context["config"], row)
        if not np.allclose(actual, row["normalized_coordinates"], rtol=0.0, atol=1e-14):
            raise ValueError("a G/W profile does not match its normalized coordinate")
        for name in ("recovery_start_seconds", "recovery_duration_seconds"):
            grid = float(row[name]) / float(config["reference_generator"]["time_step_seconds"])
            if not np.isclose(grid, round(grid), rtol=0.0, atol=1e-12):
                raise ValueError("a G/W CTM profile is off its time grid")

    new_keys = {
        BASE._profile_cache_key(mechanism, row)
        for row in [*development, *validation]
        for mechanism in MECHANISMS
    }
    if len(new_keys) != 2 * (len(development) + len(validation)):
        raise ValueError("the G/W truth cache keys are duplicated")
    old_profiles: list[dict[str, Any]] = [
        *context["config"]["development_truth_profiles"],
        *context["holdout_profiles"],
        *base_config["development_profiles"],
        *base_config["validation_profiles"],
    ]
    old_profiles.extend(row["profile"] for row in context["references"])
    old_keys = {
        BASE._profile_cache_key(mechanism, row)
        for row in old_profiles
        for mechanism in MECHANISMS
    }
    halton_keys = {
        BASE._profile_cache_key(mechanism, row["profile"])
        for row in context["global_profiles"]
        for mechanism in MECHANISMS
    }
    initial_keys = {
        BASE._profile_cache_key(
            mechanism,
            BASE._profile_from_normalized(
                context["config"], tuple(float(value) for value in normalized)
            ),
        )
        for normalized in initial
        for mechanism in MECHANISMS
    }
    if new_keys & old_keys or new_keys & halton_keys or new_keys & initial_keys:
        raise ValueError("a G/W truth overlaps an earlier truth or candidate coordinate")

    masks = dict(context["masks"])
    expected_counts = config["observation_operator"]["expected_available_slot_count"]
    for design in config["reuse_contract"]["information_design_order"]:
        for issue_time in config["reuse_contract"]["issue_times_seconds"]:
            mask = np.asarray(masks[(design, int(issue_time))], dtype=bool)
            if int(np.count_nonzero(mask)) != int(expected_counts[design][str(issue_time)]):
                raise ValueError("an inherited G/W availability count differs")

    expected_budgets = {
        "development_sparse_terminal_screen": _expected_budget(5, [26]),
        "complete_development": _expected_budget(5, [2, 26, 15, 120]),
        "validation_increment": _expected_budget(8, [2, 26, 15, 120]),
    }
    expected_budgets["maximum_complete_run"] = _sum_expected(
        expected_budgets["complete_development"], expected_budgets["validation_increment"]
    )
    if config["execution_budget"] != expected_budgets:
        raise ValueError("the G5/W8 execution budget differs from its derivation")

    algorithm_config = {
        "feasibility_search": {
            "parameter_bounds": copy.deepcopy(
                context["config"]["feasibility_search"]["parameter_bounds"]
            )
        },
        "parent_config": {
            "mechanism_library": {
                "flow_equivalent_demand_contraction": copy.deepcopy(
                    context["config"]["parent_config"]["mechanism_library"]
                    ["flow_equivalent_demand_contraction"]
                )
            }
        },
        "observation_operator": copy.deepcopy(context["config"]["observation_operator"]),
        "reuse_contract": {
            "physical_validity": copy.deepcopy(
                context["config"]["reuse_contract"]["physical_validity"]
            )
        },
    }
    parent_physics = context["parent_config"]
    ltm_parent_config = {
        "base_physics": {
            "event_onset_seconds_is_known": parent_physics["base_physics"][
                "event_onset_seconds_is_known"
            ]
        },
        "finite_profile_space": {
            "recovered_supply_fraction_of_capacity": parent_physics[
                "finite_profile_space"
            ]["recovered_supply_fraction_of_capacity"]
        },
        "mechanism_library": {
            "flow_equivalent_demand_contraction": {
                "multiplier_scale": parent_physics["mechanism_library"]
                ["flow_equivalent_demand_contraction"]["multiplier_scale"]
            }
        },
        "simulation": copy.deepcopy(parent_physics["simulation"]),
        "physical_validity": copy.deepcopy(parent_physics["physical_validity"]),
        "observation_operator": {
            key: copy.deepcopy(parent_physics["observation_operator"][key])
            for key in ("expected_time_bin_count", "sensor_count")
        },
    }
    ltm_base_config = {
        "fundamental_diagram": copy.deepcopy(
            context["base_config"]["fundamental_diagram"]
        ),
        "network": copy.deepcopy(context["base_config"]["network"]),
    }
    search_context = {
        "config": algorithm_config,
        "parent_config": ltm_parent_config,
        "base_config": ltm_base_config,
        "source_column_indices": context["source_column_indices"],
    }
    reference_context = {
        "public_config": config,
        "config": algorithm_config,
        "base_config": context["base_config"],
        "ctm_parent_config": context["ctm_parent_config"],
        "source_column_indices": context["source_column_indices"],
    }
    return {
        "base_context": context,
        "reference_context": reference_context,
        "search_context": search_context,
        "masks": masks,
        "development_references": BASE._reference_definitions(
            development, "DE_GLOBAL_DEVELOPMENT"
        ),
        "validation_references": BASE._reference_definitions(
            validation, "DE_GLOBAL_VALIDATION"
        ),
    }


def _require_server_execution(config: dict[str, Any], acknowledgement: str) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution requires the declared server OS")
    if not ((3, 11) <= tuple(sys.version_info[:2]) < (3, 14)):
        raise RuntimeError("traffic evolution requires project-supported Python >=3.11,<3.14")
    if np.__version__ != policy["required_numpy_version"]:
        raise RuntimeError("traffic evolution requires the frozen NumPy version")
    if acknowledgement != policy["required_server_acknowledgement"]:
        raise RuntimeError("the exact server-only execution acknowledgement is required")


def _open_stage_cache(state: ReferenceState, stage: str) -> None:
    if state.active_cache is not None or state.active_cache_stats is not None:
        raise ValueError("a reference already has an active stage cache")
    state.active_stage = stage
    state.active_cache = {}
    state.active_cache_stats = {"requests": 0, "hits": 0, "misses": 0}


def _close_stage_cache(state: ReferenceState) -> None:
    if state.active_cache is None or state.active_cache_stats is None or state.active_stage is None:
        raise ValueError("a reference has no active stage cache")
    if int(state.active_cache_stats["misses"]) != len(state.active_cache):
        raise ValueError("a reference-stage cache does not close")
    state.cache_summaries.append(
        {
            "stage": state.active_stage,
            **{key: int(value) for key, value in state.active_cache_stats.items()},
            "unique_ltm_trajectory_count": len(state.active_cache),
        }
    )
    state.active_stage = None
    state.active_cache = None
    state.active_cache_stats = None


def _run_de_search(
    search_contract: dict[str, Any],
    search_context: dict[str, Any],
    search_input: SearchInput,
    runtime: SearchRuntime,
) -> dict[str, Any]:
    indices = np.asarray(search_input.available_flat_indices, dtype=np.int64)
    reference = np.asarray(search_input.reference_available_vehicles, dtype=np.float64)
    if (
        len(indices) == 0
        or indices.shape != reference.shape
        or not np.all(np.isfinite(reference))
    ):
        raise ValueError("a structurally masked DE search input is invalid")
    runtime.budget["search_count"] += 1

    def evaluate(normalized: tuple[float, float, float]) -> float:
        profile = BASE._profile_from_normalized(search_context["config"], normalized)
        record = BASE._cached_ltm(
            search_context,
            search_input.candidate_mechanism,
            profile,
            cache=runtime.trajectory_cache,
            budget=runtime.budget,
            cache_stats=runtime.cache_stats,
            request_kind="GLOBAL",
        )
        candidate = np.asarray(record["observations"], dtype=np.float64).reshape(-1)[indices]
        if candidate.shape != reference.shape or not np.all(np.isfinite(candidate)):
            raise PhysicalInvalidity("a masked DE candidate observation is invalid")
        residual = float(np.max(np.abs(candidate - reference)))
        runtime.budget["global_exact_objective_evaluation_count"] += 1
        runtime.budget["search_available_component_comparison_count"] += len(indices)
        return residual

    result = _run_de_core(search_contract, evaluate)
    normalized = tuple(float(value) for value in result["minimum_normalized"])
    return {
        "candidate_mechanism": search_input.candidate_mechanism,
        **result,
        "minimum_profile": {
            name: float(value)
            for name, value in BASE._profile_from_normalized(
                search_context["config"], normalized
            ).items()
        },
    }


def _ensure_reference(
    config: dict[str, Any],
    reference_context: dict[str, Any],
    state: ReferenceState,
    log_handle: TextIO,
) -> None:
    if state.reference_observations is not None:
        return
    records = D4._ctm_references(
        reference_context, [state.definition], state.budget, log_handle
    )
    if len(records) != 1:
        raise ValueError("a G/W worker did not create exactly one CTM reference")
    record = records[0]
    state.reference_observations = np.asarray(record["observations"], dtype=np.float64)
    state.public_reference = {key: value for key, value in record.items() if key != "observations"}


def _classify_row(
    config: dict[str, Any], truth_mechanism: str, searches: dict[str, dict[str, Any]]
) -> str:
    finite = {
        mechanism: bool(searches[mechanism]["finite_feasible_set_nonempty"])
        for mechanism in MECHANISMS
    }
    correct = finite[truth_mechanism]
    incorrect = any(finite[mechanism] for mechanism in MECHANISMS if mechanism != truth_mechanism)
    labels = config["row_status"]
    if not correct and not incorrect:
        return labels["both_mechanisms_empty"]
    if correct and incorrect:
        return labels["both_mechanisms_nonempty"]
    if correct:
        return labels["only_correct_mechanism_nonempty"]
    return labels["only_incorrect_mechanism_nonempty"]


def _run_reference_search_stage(
    config: dict[str, Any],
    validated: dict[str, Any],
    state: ReferenceState,
    *,
    stage: str,
    conditions: tuple[tuple[str, int], ...],
    log_handle: TextIO,
) -> None:
    _ensure_reference(config, validated["reference_context"], state, log_handle)
    if state.reference_observations is None:
        raise ValueError("a G/W reference observation is absent")
    _open_stage_cache(state, stage)
    if state.active_cache is None or state.active_cache_stats is None:
        raise ValueError("a G/W search stage cache was not opened")
    runtime = SearchRuntime(state.budget, state.active_cache, state.active_cache_stats)
    flat_reference = state.reference_observations.reshape(-1)
    for design, issue_time in conditions:
        mask = np.asarray(validated["masks"][(design, int(issue_time))], dtype=bool)
        indices = tuple(int(value) for value in np.flatnonzero(mask.reshape(-1)))
        reference_available = tuple(float(flat_reference[index]) for index in indices)
        searches: dict[str, dict[str, Any]] = {}
        for mechanism in MECHANISMS:
            _log(
                log_handle,
                "DE_SEARCH_STARTED",
                stage=stage,
                reference_id=state.definition["reference_id"],
                information_design=design,
                issue_time_seconds=issue_time,
                candidate_mechanism=mechanism,
            )
            searches[mechanism] = _run_de_search(
                config["search_contract"],
                validated["search_context"],
                SearchInput(mechanism, indices, reference_available),
                runtime,
            )
            _log(
                log_handle,
                "DE_SEARCH_COMPLETED",
                stage=stage,
                reference_id=state.definition["reference_id"],
                information_design=design,
                issue_time_seconds=issue_time,
                candidate_mechanism=mechanism,
                minimum_residual_vehicles=searches[mechanism][
                    "minimum_residual_vehicles"
                ],
            )
        key = (state.definition["reference_id"], design, int(issue_time))
        if any(
            (row["reference_id"], row["information_design"], row["issue_time_seconds"])
            == key
            for row in state.rows
        ):
            raise ValueError("a G/W result row was repeated")
        state.rows.append(
            {
                "reference_id": state.definition["reference_id"],
                "cohort": state.definition["cohort"],
                "profile_id": state.definition["profile"]["profile_id"],
                "truth_mechanism": state.definition["truth_mechanism"],
                "information_design": design,
                "issue_time_seconds": int(issue_time),
                "available_observation_count": len(indices),
                "mechanism_searches": searches,
                "status": _classify_row(
                    config, state.definition["truth_mechanism"], searches
                ),
            }
        )


def _add_truth_diagnostics(
    config: dict[str, Any],
    validated: dict[str, Any],
    state: ReferenceState,
    *,
    stage: str,
    conditions: tuple[tuple[str, int], ...],
) -> None:
    if state.active_cache is not None or state.active_cache_stats is not None:
        raise ValueError("truth diagnostics cannot share a search-stage cache")
    if state.reference_observations is None:
        raise ValueError("post-search truth diagnostics require a CTM reference")
    if state.truth_diagnostics:
        raise ValueError("post-search truth was already requested for this reference")
    truth_cache: dict[tuple[str, float, float, float], dict[str, Any]] = {}
    truth_cache_stats = {"requests": 0, "hits": 0, "misses": 0}
    record = BASE._cached_ltm(
        validated["search_context"],
        state.definition["truth_mechanism"],
        state.definition["profile"],
        cache=truth_cache,
        budget=state.budget,
        cache_stats=truth_cache_stats,
        request_kind="REFERENCE",
    )
    for design, issue_time in conditions:
        mask = np.asarray(validated["masks"][(design, int(issue_time))], dtype=bool)
        residual = BASE._residual(
            np.asarray(record["observations"], dtype=np.float64),
            state.reference_observations,
            mask,
        )
        if not np.isfinite(residual):
            raise PhysicalInvalidity("a post-search truth residual is nonfinite")
        state.budget["post_search_truth_residual_evaluation_count"] += 1
        state.budget["post_search_truth_component_comparison_count"] += int(
            np.count_nonzero(mask)
        )
        diagnostic = {
            "reference_id": state.definition["reference_id"],
            "information_design": design,
            "issue_time_seconds": int(issue_time),
            "exact_ltm_truth_residual_vehicles": float(residual),
            "within_fixed_tolerance": bool(
                residual <= float(config["reuse_contract"]["absolute_tolerance_vehicles"])
            ),
        }
        state.truth_diagnostics.append(diagnostic)
        matches = [
            row
            for row in state.rows
            if row["information_design"] == design
            and int(row["issue_time_seconds"]) == int(issue_time)
        ]
        if len(matches) != 1:
            raise ValueError("a post-search truth diagnostic row is missing or duplicated")
        matches[0]["post_search_exact_ltm_truth_residual_vehicles"] = float(residual)
    state.public_reference = {
        **(state.public_reference or {}),
        "post_search_truth_physical_diagnostics": record["physical"],
    }
    if truth_cache_stats != {"requests": 1, "hits": 0, "misses": 1}:
        raise ValueError("the independent per-reference truth cache did not close")
    state.cache_summaries.append(
        {
            "stage": stage,
            **truth_cache_stats,
            "unique_ltm_trajectory_count": len(truth_cache),
        }
    )


def _reference_state_payload(state: ReferenceState) -> dict[str, Any]:
    if (
        state.active_stage is not None
        or state.active_cache is not None
        or state.active_cache_stats is not None
    ):
        raise ValueError("an active reference cache cannot cross a process boundary")
    return {
        "definition": state.definition,
        "budget": state.budget,
        "reference_observations": state.reference_observations,
        "public_reference": state.public_reference,
        "rows": state.rows,
        "truth_diagnostics": state.truth_diagnostics,
        "cache_summaries": state.cache_summaries,
    }


def _reference_state_from_payload(payload: dict[str, Any]) -> ReferenceState:
    expected = {
        "definition",
        "budget",
        "reference_observations",
        "public_reference",
        "rows",
        "truth_diagnostics",
        "cache_summaries",
    }
    if set(payload) != expected:
        raise ValueError("a reference process payload has unexpected fields")
    state = ReferenceState(payload["definition"])
    state.budget = payload["budget"]
    state.reference_observations = payload["reference_observations"]
    state.public_reference = payload["public_reference"]
    state.rows = payload["rows"]
    state.truth_diagnostics = payload["truth_diagnostics"]
    state.cache_summaries = payload["cache_summaries"]
    return state


def _compact_failed_active_cache(state: ReferenceState) -> None:
    if state.active_cache is None:
        return
    if state.active_stage is None or state.active_cache_stats is None:
        raise ValueError("a failed reference cache is internally inconsistent")
    state.cache_summaries.append(
        {
            "stage": state.active_stage,
            **{key: int(value) for key, value in state.active_cache_stats.items()},
            "unique_ltm_trajectory_count": len(state.active_cache),
            "completed": False,
        }
    )
    state.active_stage = None
    state.active_cache = None
    state.active_cache_stats = None


def _reference_process_context(validated: dict[str, Any]) -> dict[str, Any]:
    return {
        "reference_context": validated["reference_context"],
        "search_context": validated["search_context"],
        "masks": validated["masks"],
    }


def _reference_process_task(
    *,
    operation: str,
    config: dict[str, Any],
    validated: dict[str, Any],
    state: ReferenceState,
    stage: str,
    conditions: tuple[tuple[str, int], ...],
) -> dict[str, Any]:
    return {
        "operation": operation,
        "config": config,
        "validated": _reference_process_context(validated),
        "state": _reference_state_payload(state),
        "stage": stage,
        "conditions": tuple((str(design), int(issue_time)) for design, issue_time in conditions),
    }


def _run_reference_process_task(task: dict[str, Any]) -> dict[str, Any]:
    state = _reference_state_from_payload(task["state"])
    stage = str(task["stage"])
    log_buffer = io.StringIO()
    try:
        if task["operation"] == "SEARCH":
            _run_reference_search_stage(
                task["config"],
                task["validated"],
                state,
                stage=stage,
                conditions=task["conditions"],
                log_handle=log_buffer,
            )
            _close_stage_cache(state)
        elif task["operation"] == "TRUTH":
            _add_truth_diagnostics(
                task["config"],
                task["validated"],
                state,
                stage=stage,
                conditions=task["conditions"],
            )
        else:
            raise ValueError("an unknown reference process operation was requested")
        return {
            "ok": True,
            "reference_id": state.definition["reference_id"],
            "state": _reference_state_payload(state),
            "log_lines": log_buffer.getvalue().splitlines(),
        }
    except Exception as exc:
        _compact_failed_active_cache(state)
        return {
            "ok": False,
            "reference_id": state.definition["reference_id"],
            "state": _reference_state_payload(state),
            "log_lines": log_buffer.getvalue().splitlines(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "physical": bool(QUAL._is_physical_failure(exc)),
        }


def _parallel_apply(
    states: list[ReferenceState],
    worker_count: int,
    *,
    operation: str,
    config: dict[str, Any],
    validated: dict[str, Any],
    stage: str,
    conditions: tuple[tuple[str, int], ...],
    log_handle: TextIO,
) -> None:
    errors: dict[int, Exception] = {}
    process_context = get_context("fork")
    with ProcessPoolExecutor(
        max_workers=worker_count,
        mp_context=process_context,
    ) as executor:
        futures = {}
        for index, state in enumerate(states):
            reference_id = state.definition["reference_id"]
            _log(
                log_handle,
                "REFERENCE_STAGE_SUBMITTED",
                stage=stage,
                reference_id=reference_id,
            )
            task = _reference_process_task(
                operation=operation,
                config=config,
                validated=validated,
                state=state,
                stage=stage,
                conditions=conditions,
            )
            futures[executor.submit(_run_reference_process_task, task)] = index
        for future in as_completed(futures):
            index = futures[future]
            reference_id = states[index].definition["reference_id"]
            try:
                outcome = future.result()
                if outcome["reference_id"] != reference_id:
                    raise RuntimeError("a reference process returned the wrong identity")
                for line in outcome["log_lines"]:
                    log_handle.write(line + "\n")
                log_handle.flush()
                states[index] = _reference_state_from_payload(outcome["state"])
                if not outcome["ok"]:
                    failure = ReferenceProcessFailure(
                        reference_id=reference_id,
                        stage=stage,
                        original_type=outcome["error_type"],
                        original_message=outcome["error"],
                        physical=bool(outcome["physical"]),
                    )
                    errors[index] = failure
                    _log(
                        log_handle,
                        "REFERENCE_STAGE_FAILED",
                        stage=stage,
                        reference_id=reference_id,
                        error_type=outcome["error_type"],
                        error=outcome["error"],
                    )
                    continue
                _log(
                    log_handle,
                    "REFERENCE_STAGE_COMPLETED",
                    stage=stage,
                    reference_id=reference_id,
                )
            except Exception as exc:
                errors[index] = exc
                _log(
                    log_handle,
                    "REFERENCE_STAGE_FAILED",
                    stage=stage,
                    reference_id=reference_id,
                    error_type=type(exc).__name__,
                    error=str(exc),
                )
    if errors:
        raise errors[min(errors)]


def _aggregate_budget(states: list[ReferenceState]) -> dict[str, int]:
    keys = set().union(*(state.budget.keys() for state in states)) if states else set()
    return {key: sum(int(state.budget.get(key, 0)) for state in states) for key in keys}


def _aggregate_cache(states: list[ReferenceState]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for state in states:
        rows.extend(state.cache_summaries)
        if state.active_cache is not None and state.active_cache_stats is not None:
            rows.append(
                {
                    "stage": state.active_stage,
                    **state.active_cache_stats,
                    "unique_ltm_trajectory_count": len(state.active_cache),
                }
            )
    return {
        "requests": sum(int(row["requests"]) for row in rows),
        "hits": sum(int(row["hits"]) for row in rows),
        "misses": sum(int(row["misses"]) for row in rows),
        "stage_scoped_unique_ltm_trajectory_count": sum(
            int(row["unique_ltm_trajectory_count"]) for row in rows
        ),
        "reference_stage_cache_count": len(rows),
    }


def _assert_budget(
    expected: dict[str, Any], budget: dict[str, int], cache: dict[str, Any]
) -> None:
    exact = {
        "ctm_run_count": "ctm_run_count",
        "ctm_solver_steps": "ctm_solver_steps",
        "ctm_cell_updates": "ctm_cell_updates",
        "search_count": "search_count",
        "global_candidate_request_count": "search_ltm_request_count",
        "reference_request_count": "post_search_truth_ltm_request_count",
        "global_exact_objective_evaluation_count": "search_exact_objective_evaluation_count",
        "search_available_component_comparison_count": "search_available_component_comparison_count",
        "post_search_truth_residual_evaluation_count": "post_search_truth_residual_evaluation_count",
        "post_search_truth_component_comparison_count": "post_search_truth_component_comparison_count",
    }
    for realized_key, expected_key in exact.items():
        if int(budget.get(realized_key, 0)) != int(expected[expected_key]):
            raise ValueError(f"completed {realized_key} differs from the frozen G/W count")
    maxima = {
        "ltm_run_count": "maximum_ltm_run_count",
        "total_run_count": "maximum_total_run_count",
        "ltm_solver_steps": "maximum_ltm_solver_steps",
        "total_solver_steps": "maximum_total_solver_steps",
        "ltm_link_steps": "maximum_ltm_link_steps",
    }
    for realized_key, expected_key in maxima.items():
        if int(budget.get(realized_key, 0)) > int(expected[expected_key]):
            raise ValueError(f"realized {realized_key} exceeds the frozen G/W maximum")
    if (
        int(budget["total_run_count"])
        != int(budget["ltm_run_count"]) + int(budget["ctm_run_count"])
        or int(budget["ltm_solver_steps"]) != int(budget["ltm_run_count"]) * 3600
        or int(budget["ltm_link_steps"]) != int(budget["ltm_solver_steps"]) * 5
        or int(budget["total_solver_steps"])
        != int(budget["ltm_solver_steps"]) + int(budget["ctm_solver_steps"])
    ):
        raise ValueError("the realized G/W solver budget is internally inconsistent")
    expected_requests = int(budget["global_candidate_request_count"]) + int(
        budget["reference_request_count"]
    )
    if (
        int(cache["requests"]) != expected_requests
        or int(cache["hits"]) + int(cache["misses"]) != int(cache["requests"])
        or int(cache["misses"]) != int(budget["ltm_run_count"])
        or int(cache["misses"])
        != int(cache["stage_scoped_unique_ltm_trajectory_count"])
    ):
        raise ValueError("the G/W cache and LTM-run budget do not close")


def _condition_order(config: dict[str, Any]) -> tuple[tuple[str, int], ...]:
    screen = config["development_stage_rule"]["screen"]
    return (
        (screen["information_design"], int(screen["issue_time_seconds"])),
        *tuple(
            (str(design), int(issue_time))
            for design, issue_time in config["development_stage_rule"]
            ["remaining_condition_order"]
        ),
    )


def _assert_matrix(
    states: list[ReferenceState],
    conditions: tuple[tuple[str, int], ...],
    *,
    require_truth: bool,
) -> list[dict[str, Any]]:
    rows = [row for state in states for row in state.rows]
    expected = {
        (state.definition["reference_id"], design, int(issue_time))
        for state in states
        for design, issue_time in conditions
    }
    actual = {
        (row["reference_id"], row["information_design"], int(row["issue_time_seconds"]))
        for row in rows
    }
    if len(rows) != len(expected) or actual != expected:
        raise ValueError("the G/W result-row matrix is incomplete or duplicated")
    for row in rows:
        if set(row["mechanism_searches"]) != set(MECHANISMS):
            raise ValueError("a G/W row lacks a symmetric mechanism search")
        if require_truth and "post_search_exact_ltm_truth_residual_vehicles" not in row:
            raise ValueError("a G/W row lacks its post-search truth diagnostic")
    order = {condition: index for index, condition in enumerate(conditions)}
    reference_order = {
        state.definition["reference_id"]: index for index, state in enumerate(states)
    }
    return sorted(
        rows,
        key=lambda row: (
            reference_order[row["reference_id"]],
            order[(row["information_design"], int(row["issue_time_seconds"]))],
        ),
    )


def _qualified(
    config: dict[str, Any], rows: list[dict[str, Any]], rule: dict[str, Any]
) -> bool:
    required = rule["required_row_status"]
    tolerance = float(config["reuse_contract"]["absolute_tolerance_vehicles"])
    return bool(
        rows
        and all(row["status"] == required for row in rows)
        and all(
            float(row["post_search_exact_ltm_truth_residual_vehicles"]) <= tolerance
            for row in rows
        )
    )


def _reference_public(states: list[ReferenceState]) -> list[dict[str, Any]]:
    return [state.public_reference or state.definition for state in states]


def _cache_and_budget(states: list[ReferenceState]) -> dict[str, Any]:
    return {
        "realized_budget": _aggregate_budget(states),
        "cache": _aggregate_cache(states),
    }


def run_experiment(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    if not source_commit:
        raise ValueError("source commit must be specified")
    validated = _validate_contract(config)
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    started = time.perf_counter()
    development_states = [ReferenceState(definition=row) for row in validated["development_references"]]
    validation_states: list[ReferenceState] = []
    validation_profiles_consumed = False
    with log_path.open("x", encoding="utf-8", newline="\n") as raw_log:
        log_handle = _LockedWriter(raw_log)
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
            "search_contract": config["search_contract"],
            "claim_boundary": config["claim_boundary"],
        }
        try:
            screen = config["development_stage_rule"]["screen"]
            screen_conditions = (
                (str(screen["information_design"]), int(screen["issue_time_seconds"])),
            )
            _parallel_apply(
                development_states,
                int(config["execution_policy"]["development_reference_worker_count"]),
                operation="SEARCH",
                config=config,
                validated=validated,
                stage="DEVELOPMENT_SPARSE_TERMINAL_SCREEN",
                conditions=screen_conditions,
                log_handle=log_handle,
            )
            screen_rows = _assert_matrix(
                development_states, screen_conditions, require_truth=False
            )
            screen_passed = all(
                row["status"] == screen["required_row_status"] for row in screen_rows
            )
            if not screen_passed:
                _parallel_apply(
                    development_states,
                    int(config["execution_policy"]["development_reference_worker_count"]),
                    operation="TRUTH",
                    config=config,
                    validated=validated,
                    stage="DEVELOPMENT_SCREEN_TRUTH_DIAGNOSTIC",
                    conditions=screen_conditions,
                    log_handle=log_handle,
                )
                screen_rows = _assert_matrix(
                    development_states, screen_conditions, require_truth=True
                )
                development_accounting = _cache_and_budget(development_states)
                _assert_budget(
                    config["execution_budget"]["development_sparse_terminal_screen"],
                    development_accounting["realized_budget"],
                    development_accounting["cache"],
                )
                result = {
                    **common,
                    "status": screen["negative_status"],
                    "development": {
                        "screen_passed": False,
                        "references": _reference_public(development_states),
                        "rows": screen_rows,
                        **development_accounting,
                    },
                    "validation": {"started": False, "profiles_consumed": False},
                }
            else:
                remaining = tuple(
                    (str(design), int(issue_time))
                    for design, issue_time in config["development_stage_rule"]
                    ["remaining_condition_order"]
                )
                _parallel_apply(
                    development_states,
                    int(config["execution_policy"]["development_reference_worker_count"]),
                    operation="SEARCH",
                    config=config,
                    validated=validated,
                    stage="DEVELOPMENT_REMAINING_CONDITIONS",
                    conditions=remaining,
                    log_handle=log_handle,
                )
                all_conditions = _condition_order(config)
                _parallel_apply(
                    development_states,
                    int(config["execution_policy"]["development_reference_worker_count"]),
                    operation="TRUTH",
                    config=config,
                    validated=validated,
                    stage="DEVELOPMENT_COMPLETE_TRUTH_DIAGNOSTIC",
                    conditions=all_conditions,
                    log_handle=log_handle,
                )
                development_rows = _assert_matrix(
                    development_states, all_conditions, require_truth=True
                )
                development_accounting = _cache_and_budget(development_states)
                _assert_budget(
                    config["execution_budget"]["complete_development"],
                    development_accounting["realized_budget"],
                    development_accounting["cache"],
                )
                development_passed = _qualified(
                    config,
                    development_rows,
                    config["development_stage_rule"]["complete"],
                )
                development_public = {
                    "screen_passed": True,
                    "complete_passed": development_passed,
                    "references": _reference_public(development_states),
                    "rows": development_rows,
                    **development_accounting,
                }
                if not development_passed:
                    result = {
                        **common,
                        "status": config["development_stage_rule"]["complete"][
                            "negative_status"
                        ],
                        "development": development_public,
                        "validation": {"started": False, "profiles_consumed": False},
                    }
                else:
                    validation_states = [
                        ReferenceState(definition=row)
                        for row in validated["validation_references"]
                    ]
                    validation_profiles_consumed = True
                    _log(
                        log_handle,
                        "VALIDATION_QUEUE_CONSUMED",
                        profile_ids=[
                            row["profile_id"] for row in config["validation_profiles"]
                        ],
                        reference_ids=[
                            row["reference_id"]
                            for row in validated["validation_references"]
                        ],
                        reference_count=len(validation_states),
                    )
                    _parallel_apply(
                        validation_states,
                        int(config["execution_policy"]["validation_reference_worker_count"]),
                        operation="SEARCH",
                        config=config,
                        validated=validated,
                        stage="ONE_SHOT_NEW_VALIDATION",
                        conditions=all_conditions,
                        log_handle=log_handle,
                    )
                    _parallel_apply(
                        validation_states,
                        int(config["execution_policy"]["validation_reference_worker_count"]),
                        operation="TRUTH",
                        config=config,
                        validated=validated,
                        stage="ONE_SHOT_NEW_VALIDATION_TRUTH_DIAGNOSTIC",
                        conditions=all_conditions,
                        log_handle=log_handle,
                    )
                    validation_rows = _assert_matrix(
                        validation_states, all_conditions, require_truth=True
                    )
                    validation_accounting = _cache_and_budget(validation_states)
                    _assert_budget(
                        config["execution_budget"]["validation_increment"],
                        validation_accounting["realized_budget"],
                        validation_accounting["cache"],
                    )
                    combined_states = [*development_states, *validation_states]
                    combined_accounting = _cache_and_budget(combined_states)
                    _assert_budget(
                        config["execution_budget"]["maximum_complete_run"],
                        combined_accounting["realized_budget"],
                        combined_accounting["cache"],
                    )
                    validation_rule = config["validation_stage_rule"]
                    validation_passed = _qualified(
                        config, validation_rows, validation_rule
                    )
                    result = {
                        **common,
                        "status": validation_rule[
                            "pass_status" if validation_passed else "negative_status"
                        ],
                        "development": development_public,
                        "validation": {
                            "started": True,
                            "profiles_consumed": True,
                            "passed": validation_passed,
                            "references": _reference_public(validation_states),
                            "rows": validation_rows,
                            **validation_accounting,
                        },
                        "complete_run_accounting": combined_accounting,
                    }
        except Exception as exc:
            if isinstance(exc, ReferenceProcessFailure):
                physical_failure = exc.physical
                error_type = exc.original_type
                error_message = exc.original_message
            else:
                physical_failure = QUAL._is_physical_failure(exc)
                error_type = type(exc).__name__
                error_message = str(exc)
            status = (
                config["physical_failure_status"]
                if physical_failure
                else config["technical_failure_status"]
            )
            all_states = [*development_states, *validation_states]
            result = {
                **common,
                "status": status,
                "error_type": error_type,
                "error": error_message,
                "development": {
                    "references": _reference_public(development_states),
                    "rows": [row for state in development_states for row in state.rows],
                    **_cache_and_budget(development_states),
                },
                "validation": {
                    "started": bool(validation_states),
                    "profiles_consumed": validation_profiles_consumed,
                    "references": _reference_public(validation_states),
                    "rows": [row for state in validation_states for row in state.rows],
                    **_cache_and_budget(validation_states),
                },
            }
            _log(
                log_handle,
                "RUN_FAILED",
                status=status,
                error_type=error_type,
                error=error_message,
            )
        result["elapsed_wall_seconds"] = time.perf_counter() - started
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
