from __future__ import annotations

import argparse
import copy
import importlib.util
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
    ROOT
    / "configs"
    / "physics"
    / "t1_ctm25_ltm_set_valued_sequential_qualification_v0.1.json"
)
BASE_RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_downstream_mechanism_family_feasibility_extent_v01.py"
)


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


BASE = _load_module("t1_set_valued_base_v01", BASE_RUNNER_PATH)
MECHANISMS = tuple(BASE.MECHANISMS)
DESIGNS = ("sparse_async", "full_zero_delay_reference")
PARAMETERS = tuple(BASE.PARAMETERS)
PhysicalInvalidity = BASE.PhysicalInvalidity
PHYSICAL_VALUE_ERROR_MESSAGES = frozenset(
    {
        "a candidate LTM run has a hard physical violation",
        "a candidate LTM run exceeds the mass-ledger tolerance",
    }
)


def _compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, **fields}) + "\n")
    handle.flush()


def _python_supported() -> bool:
    return (3, 11) <= tuple(sys.version_info[:2]) < (3, 14)


def _is_physical_failure(exc: Exception) -> bool:
    return isinstance(exc, PhysicalInvalidity) or (
        isinstance(exc, ValueError) and str(exc) in PHYSICAL_VALUE_ERROR_MESSAGES
    )


def _require_server_execution(
    config: dict[str, Any], server_execution_ack: str
) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution requires the declared server OS")
    if not _python_supported():
        raise RuntimeError("traffic evolution requires project-supported Python >=3.11,<3.14")
    if server_execution_ack != policy["required_server_acknowledgement"]:
        raise RuntimeError("the exact server-only execution acknowledgement is required")


def _load_json(relative_path: str) -> dict[str, Any]:
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def _expected_budget(config: dict[str, Any]) -> dict[str, Any]:
    profiles = len(config["prospective_profiles"])
    references = profiles * len(MECHANISMS)
    issue_times = len(config["reuse_contract"]["issue_times_seconds"])
    searches = references * len(DESIGNS) * issue_times * len(MECHANISMS)
    global_candidates = int(config["search_contract"]["global_candidate_count_per_mechanism"])
    global_runs = global_candidates * len(MECHANISMS)
    truth_diagnostic_runs = references
    ltm_runs = global_runs + truth_diagnostic_runs
    ctm_runs = references
    steps = 3600
    ltm_steps = ltm_runs * steps
    ctm_steps = ctm_runs * steps
    ctm_cells = (
        int(config["reference_generator"]["link_count"])
        * int(config["reference_generator"]["cells_per_link"])
    )
    exact_objectives = searches * global_candidates
    truth_residuals = references * len(DESIGNS) * issue_times
    return {
        "maximum_ltm_run_count": ltm_runs,
        "maximum_ctm_run_count": ctm_runs,
        "maximum_total_run_count": ltm_runs + ctm_runs,
        "solver_steps_per_run": steps,
        "maximum_ltm_solver_steps": ltm_steps,
        "maximum_ctm_solver_steps": ctm_steps,
        "maximum_total_solver_steps": ltm_steps + ctm_steps,
        "ltm_link_count": 5,
        "maximum_ltm_link_steps": ltm_steps * 5,
        "ctm_cell_count": ctm_cells,
        "maximum_ctm_cell_updates": ctm_steps * ctm_cells,
        "global_candidate_ltm_request_count": global_runs,
        "post_search_truth_ltm_request_count": truth_diagnostic_runs,
        "search_count": searches,
        "maximum_local_neighbor_ltm_requests_without_deduplication": 0,
        "boundary_neighbor_ltm_request_count": 0,
        "global_exact_objective_evaluations": exact_objectives,
        "maximum_local_exact_objective_evaluations": 0,
        "boundary_exact_objective_evaluations": 0,
        "maximum_exact_search_objective_evaluations": exact_objectives,
        "post_search_truth_residual_evaluations": truth_residuals,
        "maximum_assumes_no_cache_deduplication": True,
    }


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    reuse = config["reuse_contract"]
    base_config = _load_json(reuse["set_valued_config_path"])
    if (
        base_config["experiment_id"] != reuse["set_valued_experiment_id"]
        or base_config["schema_version"] != reuse["set_valued_schema_version"]
    ):
        raise ValueError("the reused set-valued experiment identity differs")
    base_context = BASE._validate_contract(copy.deepcopy(base_config))
    validated_base = base_context["config"]
    parent_config = base_context["parent_config"]

    if list(MECHANISMS) != reuse["mechanism_order"]:
        raise ValueError("the mechanism order differs")
    if reuse["issue_times_seconds"] != [1500, 3600]:
        raise ValueError("the sequential issue-time pair differs")
    for issue_time in reuse["issue_times_seconds"]:
        expected_index = parent_config[
            "issue_step_indices_relative_to_first_measurement_end"
        ][str(issue_time)]
        if int(expected_index) != int(
            reuse["issue_step_indices_relative_to_first_measurement_end"][
                str(issue_time)
            ]
        ):
            raise ValueError("an issue-time index differs from the parent contract")
    if reuse["physical_validity"] != validated_base["reuse_contract"][
        "physical_validity"
    ]:
        raise ValueError("the physical-validity contract differs")
    if float(reuse["absolute_tolerance_vehicles"]) != float(
        validated_base["feasibility_search"]["absolute_tolerance_vehicles"]
    ):
        raise ValueError("the fixed vehicle-count tolerance differs")

    policy = config["execution_policy"]
    if policy["allowed_output_files"] != ["run.log", "run-summary.json"]:
        raise ValueError("the compact output contract differs")
    if policy["supported_python"] != ">=3.11,<3.14":
        raise ValueError("the supported Python contract differs")
    reference_generator = config["reference_generator"]
    parent_reference = parent_config["generators"]["stage_b_external_references"]
    if (
        reference_generator["method"] != "GODUNOV_CTM"
        or float(reference_generator["cell_width_m"]) != 25.0
        or float(parent_reference["cell_width_m"]) != 25.0
        or int(reference_generator["link_count"]) != 5
        or int(reference_generator["cells_per_link"]) != 20
        or int(reference_generator["reference_run_count"]) != 16
    ):
        raise ValueError("the 25 m CTM reference contract differs")

    public_observation = config["observation_operator"]
    base_observation = validated_base["observation_operator"]
    for key in (
        "expected_time_bin_count",
        "sensor_count",
        "expected_slot_count",
        "sensor_order",
        "source_column_indices",
        "event_preceding_common_history_is_excluded_from_mask",
    ):
        if public_observation[key] != base_observation[key]:
            raise ValueError(f"the public observation-operator field {key} differs")
    if public_observation["source_column_indices"] != list(
        base_context["source_column_indices"]
    ):
        raise ValueError("the downstream source-column slice differs")
    public_sparse = config["information_designs"]["sparse_async"]
    base_sparse = validated_base["information_designs"]["sparse_async"]
    for key in ("source_seed", "resampling_allowed", "expected_observed_slot_count"):
        if public_sparse[key] != base_sparse[key]:
            raise ValueError(f"the public sparse-observation field {key} differs")
    if config["information_designs"]["full_zero_delay_reference"]["role"] != (
        validated_base["information_designs"]["full_zero_delay_reference"]["role"]
    ):
        raise ValueError("the full-information scientific role differs")
    for design in DESIGNS:
        configured = config["information_designs"][design][
            "expected_available_slot_count_by_issue_time"
        ]
        source = validated_base["information_designs"][design][
            "expected_available_slot_count_by_issue_time"
        ]
        if any(int(configured[str(issue)]) != int(source[str(issue)]) for issue in reuse["issue_times_seconds"]):
            raise ValueError("an information-design availability count differs")
    if public_sparse["resampling_allowed"]:
        raise ValueError("the sparse observation realization must not be resampled")

    search = config["search_contract"]
    base_search = validated_base["feasibility_search"]
    if (
        int(search["global_candidate_count_per_mechanism"])
        != int(base_search["global_sequence"]["candidate_count_per_mechanism"])
        or int(search["global_candidate_count_per_mechanism"]) != 4096
        or search["global_sequence"] != base_search["global_sequence"]
        or not search["global_sequence_reused_without_change"]
        or not search["truth_coordinates_are_not_search_inputs"]
        or not search["truth_coordinates_must_not_appear_in_global_sequence"]
        or int(search["observation_adaptive_local_search_run_count"]) != 0
        or int(search["boundary_expansion_run_count"]) != 0
    ):
        raise ValueError("the fixed candidate-universe contract differs")

    profiles = config["prospective_profiles"]
    if len(profiles) != 8 or [row["profile_id"] for row in profiles] != [
        f"XG{index:02d}" for index in range(1, 9)
    ]:
        raise ValueError("the eight prospective profile identities differ")
    parent_dt = float(parent_config["simulation"]["time_step_seconds"])
    for row in profiles:
        for key in ("recovery_start_seconds", "recovery_duration_seconds"):
            grid_coordinate = float(row[key]) / parent_dt
            if not np.isclose(
                grid_coordinate, round(grid_coordinate), atol=1e-12, rtol=0.0
            ):
                raise ValueError("a prospective CTM profile is not aligned to its time grid")
    normalized = np.asarray(
        [row["normalized_coordinates"] for row in profiles], dtype=float
    )
    if (
        normalized.shape != (8, 3)
        or np.any(normalized < 0.0)
        or np.any(normalized >= 1.0)
        or any(
            sorted(np.floor(8.0 * normalized[:, axis]).astype(int).tolist())
            != list(range(8))
            for axis in range(3)
        )
    ):
        raise ValueError("the prospective profiles are not the frozen Latin hypercube")
    for row, expected in zip(profiles, normalized):
        actual = np.asarray(BASE._normalize_profile(validated_base, row), dtype=float)
        if not np.allclose(actual, expected, atol=1e-14, rtol=0.0):
            raise ValueError("a prospective profile does not match its normalized coordinates")

    old_profiles = [
        *validated_base["development_truth_profiles"],
        *BASE._holdout_profiles(validated_base),
    ]
    profile_keys = {BASE._profile_coordinates(row) for row in profiles}
    if len(profile_keys) != 8 or profile_keys & {
        BASE._profile_coordinates(row) for row in old_profiles
    }:
        raise ValueError("a prospective profile is duplicated or overlaps an earlier cohort")
    global_profiles = BASE._shifted_halton_profiles(validated_base)
    global_keys = {
        BASE._profile_coordinates(row["profile"]) for row in global_profiles
    }
    if profile_keys & global_keys:
        raise ValueError("a prospective truth appears in the fixed global candidate bank")
    references = BASE._reference_definitions(
        profiles, "PROSPECTIVE_CROSS_GENERATOR"
    )
    global_cache_keys = {
        BASE._profile_cache_key(mechanism, row["profile"])
        for mechanism in MECHANISMS
        for row in global_profiles
    }
    truth_cache_keys = {
        BASE._profile_cache_key(
            reference["truth_mechanism"], reference["profile"]
        )
        for reference in references
    }
    if (
        len(global_cache_keys)
        != len(MECHANISMS)
        * int(search["global_candidate_count_per_mechanism"])
        or len(truth_cache_keys) != len(references)
        or global_cache_keys & truth_cache_keys
    ):
        raise ValueError("rounded LTM cache keys are duplicated or cross cohort boundaries")

    if config["execution_budget"] != _expected_budget(config):
        raise ValueError("the execution budget differs from its derivation")
    qualification = config["qualification_rule"]
    expected_references = len(profiles) * len(MECHANISMS)
    expected_rows_per_reference = len(DESIGNS) * len(reuse["issue_times_seconds"])
    if (
        int(qualification["reference_count"]) != expected_references
        or int(qualification["rows_per_reference"]) != expected_rows_per_reference
        or int(qualification["row_count"])
        != expected_references * expected_rows_per_reference
    ):
        raise ValueError("the qualification row or reference count differs")

    algorithm_config = copy.deepcopy(validated_base)
    algorithm_config["reuse_contract"]["issue_times_seconds"] = list(
        reuse["issue_times_seconds"]
    )
    algorithm_config["reuse_contract"][
        "issue_step_indices_relative_to_first_measurement_end"
    ] = dict(reuse["issue_step_indices_relative_to_first_measurement_end"])
    context = dict(base_context)
    context["config"] = algorithm_config
    context["global_profiles"] = global_profiles
    context["references"] = references
    context["public_config"] = config

    masks: dict[tuple[str, int], np.ndarray] = {}
    for issue_time in reuse["issue_times_seconds"]:
        sparse = BASE._available_mask(context, "sparse_async", int(issue_time))
        full = BASE._available_mask(
            context, "full_zero_delay_reference", int(issue_time)
        )
        masks[("sparse_async", int(issue_time))] = sparse
        masks[("full_zero_delay_reference", int(issue_time))] = full
        if not np.all(np.logical_or(~sparse, full)):
            raise ValueError("the full-information mask does not contain the sparse mask")
        if int(np.count_nonzero(sparse)) != int(
            config["information_designs"]["sparse_async"]
            ["expected_available_slot_count_by_issue_time"][str(issue_time)]
        ) or int(np.count_nonzero(full)) != int(
            config["information_designs"]["full_zero_delay_reference"]
            ["expected_available_slot_count_by_issue_time"][str(issue_time)]
        ):
            raise ValueError("an actual availability count differs")
    earlier, later = (int(value) for value in reuse["issue_times_seconds"])
    for design in DESIGNS:
        if not np.all(
            np.logical_or(~masks[(design, earlier)], masks[(design, later)])
        ):
            raise ValueError("an information-design mask is not nested over time")
    return context


def _empty_realized_budget() -> dict[str, int]:
    budget = BASE._empty_realized_budget()
    budget["ctm_solver_steps"] = 0
    budget["post_search_truth_residual_evaluation_count"] = 0
    return budget


def _add_ctm_budget(budget: dict[str, int], summary: dict[str, Any]) -> None:
    steps = int(summary["budget"]["solver_steps"])
    budget["ctm_run_count"] += 1
    budget["total_run_count"] += 1
    budget["ctm_solver_steps"] += steps
    budget["total_solver_steps"] += steps
    budget["ctm_cell_updates"] += int(summary["budget"]["ctm_cell_updates"])


def _ctm_references(
    context: dict[str, Any], budget: dict[str, int], log_handle: TextIO
) -> list[dict[str, Any]]:
    config = context["public_config"]
    expected_shape = (
        int(config["observation_operator"]["expected_time_bin_count"]),
        int(config["observation_operator"]["sensor_count"]),
    )
    references: list[dict[str, Any]] = []
    for definition in context["references"]:
        reference_id = definition["reference_id"]
        _log(log_handle, "CTM_REFERENCE_STARTED", reference_id=reference_id)
        try:
            observations, summary = BASE.DOWNSTREAM_RUNNER._run_ctm_reference(
                context["parent_config"],
                context["base_config"],
                definition["truth_mechanism"],
                definition["profile"],
                context["source_column_indices"],
            )
            _add_ctm_budget(budget, summary)
            observations = np.asarray(observations, dtype=np.float64)
            if observations.shape != expected_shape or not np.all(np.isfinite(observations)):
                raise PhysicalInvalidity("a CTM reference has invalid observations")
            if (
                summary["method"] != "GODUNOV_CTM"
                or float(summary["cell_width_m"])
                != float(config["reference_generator"]["cell_width_m"])
                or not BASE._physical_valid(context["config"], summary)
            ):
                raise PhysicalInvalidity("a CTM reference violates the frozen physical contract")
            reference = {
                **definition,
                "reference_generator": "GODUNOV_CTM_25m",
                "observations": observations,
                "physical_diagnostics": {
                    "hard_violation_count": int(summary["hard_violation_count"]),
                    "nonfinite_value_count": int(summary.get("nonfinite_value_count", 0)),
                    "maximum_relative_ledger_error": float(
                        summary["maximum_relative_ledger_error"]
                    ),
                    "cell_width_m": float(summary["cell_width_m"]),
                    "solver_steps": int(summary["budget"]["solver_steps"]),
                    "ctm_cell_updates": int(summary["budget"]["ctm_cell_updates"]),
                },
            }
            references.append(reference)
            _log(
                log_handle,
                "CTM_REFERENCE_COMPLETED",
                reference_id=reference_id,
                solver_steps=summary["budget"]["solver_steps"],
                ctm_cell_updates=summary["budget"]["ctm_cell_updates"],
            )
        except Exception as exc:
            _log(
                log_handle,
                "CTM_REFERENCE_FAILED",
                reference_id=reference_id,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            raise
    return references


def _bank_arrays(
    banks: dict[str, list[dict[str, Any]]]
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for mechanism, rows in banks.items():
        result[mechanism] = {
            "rows": rows,
            "observations": np.stack([row["observations"] for row in rows], axis=0),
            "normalized": np.asarray([row["normalized"] for row in rows], dtype=float),
            "sequence_indices": np.asarray(
                [row["sequence_index"] for row in rows], dtype=np.int64
            ),
        }
    return result


def _fixed_bank_search(
    context: dict[str, Any],
    mechanism: str,
    bank: dict[str, Any],
    reference_observations: np.ndarray,
    available: np.ndarray,
    budget: dict[str, int],
) -> dict[str, Any]:
    if not np.any(available):
        raise ValueError("an issue time has no available observation")
    residuals = np.max(
        np.abs(bank["observations"][:, available] - reference_observations[available]),
        axis=1,
    )
    if not np.all(np.isfinite(residuals)):
        raise PhysicalInvalidity("a fixed-bank objective is nonfinite")
    budget["search_count"] += 1
    budget["global_exact_objective_evaluation_count"] += int(residuals.size)
    tolerance = float(context["config"]["feasibility_search"]["absolute_tolerance_vehicles"])
    feasible_mask = residuals <= tolerance
    feasible_indices = set(
        int(value) for value in bank["sequence_indices"][feasible_mask].tolist()
    )
    feasible_normalized = bank["normalized"][feasible_mask]
    extents: dict[str, dict[str, float]] = {}
    if feasible_normalized.size:
        for axis, parameter in enumerate(PARAMETERS):
            values = feasible_normalized[:, axis]
            extents[parameter] = {
                "normalized_minimum": float(np.min(values)),
                "normalized_maximum": float(np.max(values)),
                "normalized_span": float(np.max(values) - np.min(values)),
            }
        diameter = float(
            np.max(np.max(feasible_normalized, axis=0) - np.min(feasible_normalized, axis=0))
        )
    else:
        diameter = 0.0
    best_index = min(
        range(len(bank["rows"])),
        key=lambda index: (
            float(residuals[index]),
            tuple(float(value) for value in bank["rows"][index]["normalized"]),
            int(bank["rows"][index]["sequence_index"]),
        ),
    )
    best = bank["rows"][best_index]
    return {
        "mechanism": mechanism,
        "fixed_candidate_universe": True,
        "finite_feasible_set_nonempty": bool(feasible_indices),
        "global_candidate_count": int(residuals.size),
        "finite_feasible_candidate_count": len(feasible_indices),
        "minimum_exact_residual_vehicles": float(residuals[best_index]),
        "minimum_residual_candidate": {
            "sequence_index": int(best["sequence_index"]),
            "normalized": [float(value) for value in best["normalized"]],
            "profile": {
                name: float(best["profile"][name]) for name in PARAMETERS
            },
        },
        "finite_candidate_normalized_extents": extents,
        "finite_candidate_normalized_linf_diameter": diameter,
        "_finite_sequence_indices": feasible_indices,
    }


def _evaluate_rows(
    context: dict[str, Any],
    references: list[dict[str, Any]],
    banks: dict[str, dict[str, Any]],
    budget: dict[str, int],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    issue_times = context["public_config"]["reuse_contract"]["issue_times_seconds"]
    for reference in references:
        reference_id = reference["reference_id"]
        reference_observations = reference["observations"]
        for design in DESIGNS:
            for issue_time in issue_times:
                available = BASE._available_mask(context, design, int(issue_time))
                mechanism_results = {
                    mechanism: _fixed_bank_search(
                        context,
                        mechanism,
                        banks[mechanism],
                        reference_observations,
                        available,
                        budget,
                    )
                    for mechanism in MECHANISMS
                }
                # Truth fields are read only after both mechanism searches finish.
                status, nonempty = BASE._classify_mechanism_sets(
                    context["config"],
                    reference["truth_mechanism"],
                    mechanism_results,
                )
                rows.append(
                    {
                        "reference_id": reference_id,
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
                        "mechanism_searches": mechanism_results,
                    }
                )
    return rows


def _check_and_strip_set_invariants(
    context: dict[str, Any], rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    diagnostics: list[dict[str, Any]] = []
    by_key = {
        (
            row["reference_id"],
            row["information_design"],
            int(row["issue_time_seconds"]),
        ): row
        for row in rows
    }
    issue_times = context["public_config"]["reuse_contract"]["issue_times_seconds"]
    reference_ids = sorted({row["reference_id"] for row in rows})
    for reference_id in reference_ids:
        for mechanism in MECHANISMS:
            for design in DESIGNS:
                earlier = by_key[(reference_id, design, int(issue_times[0]))][
                    "mechanism_searches"
                ][mechanism]["_finite_sequence_indices"]
                later = by_key[(reference_id, design, int(issue_times[1]))][
                    "mechanism_searches"
                ][mechanism]["_finite_sequence_indices"]
                if not later.issubset(earlier):
                    raise ValueError("a later finite set is not a subset of its earlier set")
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
            for issue_time in issue_times:
                sparse = by_key[(reference_id, "sparse_async", int(issue_time))][
                    "mechanism_searches"
                ][mechanism]["_finite_sequence_indices"]
                full = by_key[
                    (reference_id, "full_zero_delay_reference", int(issue_time))
                ]["mechanism_searches"][mechanism]["_finite_sequence_indices"]
                if not full.issubset(sparse):
                    raise ValueError("a full-information finite set is not a sparse-set subset")
                diagnostics.append(
                    {
                        "reference_id": reference_id,
                        "mechanism": mechanism,
                        "relation": "FULL_SUBSET_OF_SPARSE",
                        "issue_time_seconds": int(issue_time),
                        "sparse_count": len(sparse),
                        "full_count": len(full),
                        "holds": True,
                    }
                )
    for row in rows:
        for mechanism in MECHANISMS:
            row["mechanism_searches"][mechanism].pop("_finite_sequence_indices")
    return diagnostics


def _add_post_search_truth_diagnostics(
    context: dict[str, Any],
    references: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> list[dict[str, Any]]:
    reference_diagnostics: list[dict[str, Any]] = []
    row_lookup: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        row_lookup.setdefault(row["reference_id"], []).append(row)
    for reference in references:
        record = BASE._cached_ltm(
            context,
            reference["truth_mechanism"],
            reference["profile"],
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
            request_kind="REFERENCE",
        )
        row_residuals: list[float] = []
        for row in row_lookup[reference["reference_id"]]:
            available = BASE._available_mask(
                context,
                row["information_design"],
                int(row["issue_time_seconds"]),
            )
            residual = BASE._residual(
                record["observations"], reference["observations"], available
            )
            budget["post_search_truth_residual_evaluation_count"] += 1
            row["post_search_exact_ltm_truth_residual_vehicles"] = float(residual)
            row_residuals.append(float(residual))
        reference_diagnostics.append(
            {
                "reference_id": reference["reference_id"],
                "truth_was_not_available_to_candidate_generation_or_search": True,
                "maximum_exact_ltm_truth_residual_vehicles_across_rows": max(
                    row_residuals
                ),
                "exact_ltm_truth_within_fixed_tolerance_for_every_row": all(
                    value
                    <= float(
                        context["public_config"]["reuse_contract"]
                        ["absolute_tolerance_vehicles"]
                    )
                    for value in row_residuals
                ),
                "exact_ltm_truth_physical_diagnostics": record["physical"],
            }
        )
    return reference_diagnostics


def _validate_completed_matrix(
    context: dict[str, Any],
    references: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    set_invariants: list[dict[str, Any]],
    truth_diagnostics: list[dict[str, Any]],
) -> None:
    config = context["public_config"]
    issue_times = tuple(
        int(value) for value in config["reuse_contract"]["issue_times_seconds"]
    )
    expected_reference_ids = {
        reference["reference_id"] for reference in context["references"]
    }
    realized_reference_ids = [reference["reference_id"] for reference in references]
    if (
        len(references) != int(config["qualification_rule"]["reference_count"])
        or len(realized_reference_ids) != len(set(realized_reference_ids))
        or set(realized_reference_ids) != expected_reference_ids
    ):
        raise ValueError("the realized CTM reference matrix is incomplete or duplicated")

    expected_row_keys = {
        (reference_id, design, issue_time)
        for reference_id in expected_reference_ids
        for design in DESIGNS
        for issue_time in issue_times
    }
    realized_row_keys = [
        (
            row["reference_id"],
            row["information_design"],
            int(row["issue_time_seconds"]),
        )
        for row in rows
    ]
    if (
        len(rows) != int(config["qualification_rule"]["row_count"])
        or len(realized_row_keys) != len(set(realized_row_keys))
        or set(realized_row_keys) != expected_row_keys
    ):
        raise ValueError("the realized qualification row matrix is incomplete or duplicated")
    known_statuses = set(config["row_status"].values())
    for row in rows:
        if row["status"] not in known_statuses:
            raise ValueError("an unknown row status entered qualification")
        residual = float(row["post_search_exact_ltm_truth_residual_vehicles"])
        if not np.isfinite(residual):
            raise ValueError("a post-search truth residual is nonfinite")

    diagnostic_ids = [row["reference_id"] for row in truth_diagnostics]
    if (
        len(truth_diagnostics) != len(expected_reference_ids)
        or len(diagnostic_ids) != len(set(diagnostic_ids))
        or set(diagnostic_ids) != expected_reference_ids
    ):
        raise ValueError("the post-search truth-diagnostic matrix is incomplete or duplicated")
    for diagnostic in truth_diagnostics:
        if not np.isfinite(
            float(diagnostic["maximum_exact_ltm_truth_residual_vehicles_across_rows"])
        ):
            raise ValueError("a reference-level truth residual is nonfinite")
        if diagnostic.get(
            "truth_was_not_available_to_candidate_generation_or_search"
        ) is not True:
            raise ValueError("a truth diagnostic violates the search-separation contract")

    expected_invariant_keys = {
        (
            reference_id,
            mechanism,
            "LATER_SUBSET_OF_EARLIER",
            design,
            None,
        )
        for reference_id in expected_reference_ids
        for mechanism in MECHANISMS
        for design in DESIGNS
    } | {
        (
            reference_id,
            mechanism,
            "FULL_SUBSET_OF_SPARSE",
            None,
            issue_time,
        )
        for reference_id in expected_reference_ids
        for mechanism in MECHANISMS
        for issue_time in issue_times
    }
    realized_invariant_keys: list[tuple[Any, ...]] = []
    for row in set_invariants:
        relation = row["relation"]
        if relation == "LATER_SUBSET_OF_EARLIER":
            key = (
                row["reference_id"],
                row["mechanism"],
                relation,
                row["information_design"],
                None,
            )
        elif relation == "FULL_SUBSET_OF_SPARSE":
            key = (
                row["reference_id"],
                row["mechanism"],
                relation,
                None,
                int(row["issue_time_seconds"]),
            )
        else:
            raise ValueError("an unknown fixed-set invariant entered qualification")
        if row.get("holds") is not True:
            raise ValueError("a fixed-set invariant does not hold")
        realized_invariant_keys.append(key)
    if (
        len(realized_invariant_keys) != len(expected_invariant_keys)
        or len(realized_invariant_keys) != len(set(realized_invariant_keys))
        or set(realized_invariant_keys) != expected_invariant_keys
    ):
        raise ValueError("the fixed-set invariant matrix is incomplete or duplicated")


def _qualification_outcome(
    config: dict[str, Any], rows: list[dict[str, Any]]
) -> dict[str, Any]:
    rule = config["qualification_rule"]
    required = rule["required_row_status"]
    tolerance = float(config["reuse_contract"]["absolute_tolerance_vehicles"])
    known_statuses = set(config["row_status"].values())
    if any(row["status"] not in known_statuses for row in rows):
        raise ValueError("an unknown row status entered qualification")
    flags = {
        "MECHANISM_MISCLASSIFICATION": any(
            row["status"] == "MECHANISM_MISCLASSIFICATION" for row in rows
        ),
        "MECHANISM_AMBIGUITY": any(
            row["status"] == "MECHANISM_AMBIGUITY" for row in rows
        ),
        "FIXED_FINITE_SEARCH_INADEQUATE": any(
            row["status"] == "SEARCH_FAILURE"
            and float(row["post_search_exact_ltm_truth_residual_vehicles"])
            <= tolerance
            for row in rows
        ),
        "NOMINAL_TRUTH_CROSS_GENERATOR_INCOMPATIBLE": any(
            float(row["post_search_exact_ltm_truth_residual_vehicles"])
            > tolerance
            for row in rows
        ),
        "PARAMETER_COMPENSATION_ONLY": any(
            row["status"] == required
            and float(row["post_search_exact_ltm_truth_residual_vehicles"])
            > tolerance
            for row in rows
        ),
    }
    if set(flags) != set(rule["failure_reason_order"]):
        raise ValueError("the qualification failure-reason contract differs")
    failure_reasons = [
        reason for reason in rule["failure_reason_order"] if flags[reason]
    ]
    if failure_reasons:
        status = rule["scientific_negative_status"]
    elif all(row["status"] == required for row in rows):
        status = rule["success_status"]
    else:
        raise ValueError("qualification has no valid success or failure interpretation")
    return {
        "status": status,
        "failure_reasons": failure_reasons,
        "failure_flags": flags,
    }


def _assert_budget_within_maximum(
    config: dict[str, Any], budget: dict[str, int]
) -> None:
    maximum = config["execution_budget"]
    comparisons = {
        "ltm_run_count": "maximum_ltm_run_count",
        "ctm_run_count": "maximum_ctm_run_count",
        "total_run_count": "maximum_total_run_count",
        "ltm_solver_steps": "maximum_ltm_solver_steps",
        "ctm_solver_steps": "maximum_ctm_solver_steps",
        "total_solver_steps": "maximum_total_solver_steps",
        "ltm_link_steps": "maximum_ltm_link_steps",
        "ctm_cell_updates": "maximum_ctm_cell_updates",
        "global_candidate_request_count": "global_candidate_ltm_request_count",
        "reference_request_count": "post_search_truth_ltm_request_count",
        "local_neighbor_request_count": "maximum_local_neighbor_ltm_requests_without_deduplication",
        "boundary_neighbor_request_count": "boundary_neighbor_ltm_request_count",
        "search_count": "search_count",
        "global_exact_objective_evaluation_count": "global_exact_objective_evaluations",
        "local_exact_objective_evaluation_count": "maximum_local_exact_objective_evaluations",
        "boundary_exact_objective_evaluation_count": "boundary_exact_objective_evaluations",
        "post_search_truth_residual_evaluation_count": "post_search_truth_residual_evaluations",
    }
    for realized_key, maximum_key in comparisons.items():
        if int(budget[realized_key]) > int(maximum[maximum_key]):
            raise ValueError(f"realized {realized_key} exceeds its frozen maximum")


def _assert_completed_budget(config: dict[str, Any], budget: dict[str, int]) -> None:
    expected = config["execution_budget"]
    comparisons = {
        "ltm_run_count": "maximum_ltm_run_count",
        "ctm_run_count": "maximum_ctm_run_count",
        "total_run_count": "maximum_total_run_count",
        "ltm_solver_steps": "maximum_ltm_solver_steps",
        "ctm_solver_steps": "maximum_ctm_solver_steps",
        "total_solver_steps": "maximum_total_solver_steps",
        "ltm_link_steps": "maximum_ltm_link_steps",
        "ctm_cell_updates": "maximum_ctm_cell_updates",
        "global_candidate_request_count": "global_candidate_ltm_request_count",
        "reference_request_count": "post_search_truth_ltm_request_count",
        "local_neighbor_request_count": "maximum_local_neighbor_ltm_requests_without_deduplication",
        "boundary_neighbor_request_count": "boundary_neighbor_ltm_request_count",
        "search_count": "search_count",
        "global_exact_objective_evaluation_count": "global_exact_objective_evaluations",
        "local_exact_objective_evaluation_count": "maximum_local_exact_objective_evaluations",
        "boundary_exact_objective_evaluation_count": "boundary_exact_objective_evaluations",
        "post_search_truth_residual_evaluation_count": "post_search_truth_residual_evaluations",
    }
    for realized_key, expected_key in comparisons.items():
        if int(budget[realized_key]) != int(expected[expected_key]):
            raise ValueError(f"completed realized {realized_key} differs from its frozen count")
    exact_objectives = sum(
        int(budget[key])
        for key in (
            "global_exact_objective_evaluation_count",
            "local_exact_objective_evaluation_count",
            "boundary_exact_objective_evaluation_count",
        )
    )
    if exact_objectives != int(expected["maximum_exact_search_objective_evaluations"]):
        raise ValueError("completed exact-search objective count differs")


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
            "prospective_profiles": config["prospective_profiles"],
            "search_contract": config["search_contract"],
            "qualification_rule": config["qualification_rule"],
            "maximum_budget": config["execution_budget"],
            "claim_boundary": config["claim_boundary"],
        }
        try:
            references = _ctm_references(context, budget, log_handle)
            _log(log_handle, "CTM_REFERENCES_COMPLETED", reference_count=len(references))
            global_banks = BASE._build_global_bank(
                context, cache=cache, budget=budget, cache_stats=cache_stats
            )
            _log(
                log_handle,
                "FIXED_LTM_BANK_COMPLETED",
                candidate_count=sum(len(rows) for rows in global_banks.values()),
            )
            rows = _evaluate_rows(
                context, references, _bank_arrays(global_banks), budget
            )
            if len(rows) != int(config["qualification_rule"]["row_count"]):
                raise ValueError("the realized qualification row count differs")
            set_invariants = _check_and_strip_set_invariants(context, rows)
            truth_diagnostics = _add_post_search_truth_diagnostics(
                context,
                references,
                rows,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
            )
            _validate_completed_matrix(
                context,
                references,
                rows,
                set_invariants,
                truth_diagnostics,
            )
            outcome = _qualification_outcome(config, rows)
            status = outcome["status"]
            _assert_budget_within_maximum(config, budget)
            _assert_completed_budget(config, budget)
            result = {
                **common,
                "status": status,
                "failure_reasons": outcome["failure_reasons"],
                "failure_flags": outcome["failure_flags"],
                "reference_count": len(references),
                "references": [
                    {key: value for key, value in reference.items() if key != "observations"}
                    for reference in references
                ],
                "row_count": len(rows),
                "status_counts": dict(sorted(Counter(row["status"] for row in rows).items())),
                "status_counts_by_information_design": {
                    design: dict(
                        sorted(
                            Counter(
                                row["status"]
                                for row in rows
                                if row["information_design"] == design
                            ).items()
                        )
                    )
                    for design in DESIGNS
                },
                "fixed_set_invariants": {
                    "all_hold": True,
                    "check_count": len(set_invariants),
                    "checks": set_invariants,
                },
                "post_search_truth_diagnostics": truth_diagnostics,
                "rows": rows,
            }
            _log(log_handle, "QUALIFICATION_COMPLETED", status=status)
        except Exception as exc:
            status = (
                config["physical_failure_status"]
                if _is_physical_failure(exc)
                else config["technical_failure_status"]
            )
            result = {
                **common,
                "status": status,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
            _log(
                log_handle,
                "QUALIFICATION_FAILED",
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
                    "candidate_bank_is_fixed_across_references_designs_and_times": True,
                },
                "elapsed_wall_seconds": time.perf_counter() - started,
            }
        )
        _write_json(summary_path, result)
        _log(log_handle, "FINAL", status=result["status"])
    return result


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the T1 CTM25-to-exact-LTM fixed-set sequential qualification."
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
