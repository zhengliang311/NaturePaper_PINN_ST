"""Run the frozen consumed-D04 four-start search-path diagnostic."""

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
DEFAULT_CONFIG = ROOT / "configs/physics/t1_d04_four_start_search_diagnostic_v0.1.json"
D4_RUNNER = ROOT / "scripts/experiments/run_t1_complete_search_d4_v8_cross_generator_v01.py"
MECHANISM = "SUPPLY_LOSS"


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


D4 = _load_module("t1_d04_four_start_source_v01", D4_RUNNER)
PhysicalInvalidity = D4.PhysicalInvalidity


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    D4._log(handle, event, **fields)


def _host_environment() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        "operating_system": platform.system(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
    }


def _linf(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    return max(abs(a - b) for a, b in zip(left, right, strict=True))


def _select_starts(
    scored: list[dict[str, Any]], *, count: int, strict_radius: float
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for row in sorted(
        scored,
        key=lambda item: (float(item["exact_residual"]), int(item["sequence_index"])),
    ):
        normalized = tuple(float(value) for value in row["normalized"])
        if any(
            _linf(normalized, tuple(float(value) for value in old["normalized"]))
            <= strict_radius
            for old in selected
        ):
            continue
        selected.append(row)
        if len(selected) == count:
            return selected
    raise ValueError("the fixed bank cannot supply four strictly separated starts")


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    base_path = ROOT / config["base_config_relative_path"]
    base_config = json.loads(base_path.read_text(encoding="utf-8"))
    context = D4._validate_contract(copy.deepcopy(base_config))
    target = config["target"]
    if (
        config["schema_version"] != "1.0"
        or target["cohort"] != "COMPLETE_SEARCH_DEVELOPMENT"
        or target["profile_id"] != "D04"
        or target["truth_mechanism"] != MECHANISM
        or target["information_design"] != "sparse_async"
        or int(target["issue_time_seconds"]) != 3600
        or int(target["expected_available_observation_count"]) != 26
        or float(target["absolute_tolerance_vehicles"]) != 0.5
    ):
        raise ValueError("the consumed D04 target differs")
    definitions = [
        row
        for row in context["development_references"]
        if row["reference_id"]
        == "COMPLETE_SEARCH_DEVELOPMENT::D04::SUPPLY_LOSS"
    ]
    if len(definitions) != 1:
        raise ValueError("the D04 supply-loss reference is not unique")
    available = context["masks"][("sparse_async", 3600)]
    if int(np.count_nonzero(available)) != 26:
        raise ValueError("the D04 sparse terminal availability count differs")

    selection = config["start_selection"]
    radius = 95.0 / 1024.0
    if (
        int(selection["fixed_bank_candidate_count"]) != 4096
        or int(selection["selected_start_count"]) != 4
        or float(selection["pairwise_normalized_linf_must_be_strictly_greater_than"])
        != radius
        or selection["ordering"]
        != [
            "MAXIMUM_ABSOLUTE_AVAILABLE_COUNT_RESIDUAL_ASCENDING",
            "HALTON_SEQUENCE_INDEX_ASCENDING",
        ]
        or selection["all_starts_selected_before_any_local_request"] is not True
        or selection["truth_profile_or_truth_residual_available_to_selector"] is not False
        or selection["full_zero_delay_observations_available_to_selector"] is not False
        or selection["radius_derivation"]
        != "SUM_OF_AXIS_MAXIMUM_PATH_DISPLACEMENT_63_OVER_1024_AND_ENDPOINT_MAXIMUM_OFFSET_32_OVER_1024"
    ):
        raise ValueError("the four-start selection contract differs")

    local = config["local_search_contract"]
    base_search = base_config["search_contract"]
    if (
        local["axis_normalized_step_sequence"]
        != base_search["axis_search"]["normalized_step_sequence"]
        or int(local["axis_request_count_per_start"]) != 36
        or local["endpoint_normalized_step_sequence"]
        != base_search["endpoint_neighborhood"]["normalized_step_sequence"]
        or int(local["endpoint_direction_count_per_scale"]) != 26
        or int(local["endpoint_request_count_per_start"]) != 104
        or local["early_stop_allowed"] is not False
        or local["paths_are_independent"] is not True
        or local["one_path_result_may_seed_another_path"] is not False
    ):
        raise ValueError("the inherited local-search contract differs")

    budget = config["execution_budget"]
    exact = {
        "ctm_run_count": 1,
        "ctm_solver_steps": 14400,
        "ctm_cell_updates": 5760000,
        "global_candidate_ltm_request_count": 4096,
        "axis_ltm_request_count": 144,
        "endpoint_neighborhood_ltm_request_count": 416,
        "post_search_truth_ltm_request_count": 1,
        "maximum_ltm_run_count": 4657,
        "maximum_ltm_solver_steps": 16765200,
        "maximum_ltm_link_steps": 83826000,
        "maximum_total_run_count": 4658,
        "maximum_total_solver_steps": 16779600,
        "search_exact_objective_evaluation_count": 4656,
        "search_available_component_comparison_count": 121056,
        "post_search_truth_component_comparison_count": 26,
    }
    if budget != exact:
        raise ValueError("the four-start execution budget differs")
    reproduction = config["reproduction_contract"]
    if (
        float(reproduction["absolute_residual_tolerance_vehicles"]) != 1e-8
        or int(reproduction["first_start_sequence_index"]) != 3886
        or reproduction["first_start_normalized"]
        != [0.871000671748095, 0.395669158430026, 0.51805197749979]
        or float(reproduction["first_start_residual_vehicles"])
        != 0.6310686794212756
        or float(reproduction["first_path_best_residual_vehicles"])
        != 0.558182933838065
    ):
        raise ValueError("the formal-result reproduction contract differs")
    decision = config["decision_rule"]
    if decision != {
        "positive_status": "FOUR_START_PATH_DIAGNOSTIC_RECOVERED_CONSUMED_D04",
        "negative_status": "FOUR_START_PATH_DIAGNOSTIC_NOT_RECOVERED_CONSUMED_D04",
        "positive_if_minimum_supply_loss_residual_at_most_vehicles": 0.5,
        "technical_failure_status": "TECHNICALLY_INVALID",
        "physical_failure_status": "PHYSICALLY_INVALID",
    }:
        raise ValueError("the four-start decision rule differs")
    if config["claim_boundary"] != {
        "consumed_development_case_only": True,
        "not_an_independent_validation": True,
        "does_not_revise_formal_d4_result": True,
        "does_not_establish_mechanism_separation": True,
        "does_not_authorize_original_v8": True,
        "does_not_authorize_probabilistic_r_plus": True,
        "does_not_authorize_hybrid_gp3_or_submission_claims": True,
    }:
        raise ValueError("the four-start claim boundary differs")
    policy = config["execution_policy"]
    if (
        policy["traffic_evolution"] != "SERVER_ONLY"
        or policy["required_server_acknowledgement"]
        != "ACK_SERVER_ONLY_T1_D04_FOUR_START_SEARCH_DIAGNOSTIC_V01"
        or policy["required_operating_system"] != "Linux"
        or policy["supported_python"] != ">=3.11,<3.14"
        or policy["machines_are_not_scientific_replicates"] is not True
        or policy["allowed_output_files"] != ["run.log", "run-summary.json"]
    ):
        raise ValueError("the server execution policy differs")
    return {
        "base_config": base_config,
        "context": context,
        "reference_definition": definitions[0],
        "available": available,
    }


def _build_supply_bank(
    context: dict[str, Any],
    *,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int],
    cache_stats: dict[str, int],
) -> list[dict[str, Any]]:
    bank: list[dict[str, Any]] = []
    for row in context["global_profiles"]:
        record = D4.BASE._cached_ltm(
            context,
            MECHANISM,
            row["profile"],
            cache=cache,
            budget=budget,
            cache_stats=cache_stats,
            request_kind="GLOBAL",
        )
        bank.append(
            {
                "sequence_index": int(row["sequence_index"]),
                "normalized": tuple(float(value) for value in row["normalized"]),
                "profile": dict(row["profile"]),
                "observations": record["observations"],
            }
        )
    return bank


def _score_bank(
    bank: list[dict[str, Any]], reference: np.ndarray, available: np.ndarray
) -> list[dict[str, Any]]:
    observations = np.stack([row["observations"] for row in bank], axis=0)
    residuals = np.max(
        np.abs(observations[:, available] - reference[available]), axis=1
    )
    return [
        {
            "source": "FIXED_BANK_START",
            "sequence_index": int(row["sequence_index"]),
            "normalized": tuple(float(value) for value in row["normalized"]),
            "profile": dict(row["profile"]),
            "exact_residual": float(residuals[index]),
        }
        for index, row in enumerate(bank)
    ]


def _make_search_context(context: dict[str, Any]) -> dict[str, Any]:
    search_config = copy.deepcopy(context["config"])
    search_config.pop("development_truth_profiles", None)
    search_config.pop("holdout_truth_design", None)
    return {
        "config": search_config,
        "downstream_config": context["downstream_config"],
        "parent_config": context["parent_config"],
        "base_config": context["base_config"],
        "source_mask": context["source_mask"],
        "sparse_mask": context["sparse_mask"],
        "source_column_indices": context["source_column_indices"],
        "global_profiles": context["global_profiles"],
        "public_config": {
            "search_contract": copy.deepcopy(
                context["public_config"]["search_contract"]
            )
        },
    }


def _masked_reference(
    reference_observations: np.ndarray, available: np.ndarray
) -> np.ndarray:
    masked = np.full_like(reference_observations, np.nan, dtype=np.float64)
    masked[available] = reference_observations[available]
    if (
        int(np.count_nonzero(np.isfinite(masked))) != int(np.count_nonzero(available))
        or np.any(np.isfinite(masked[~available]))
    ):
        raise ValueError("unavailable reference observations were not structurally masked")
    return masked


def _public_point(point: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": point["source"],
        "normalized": [float(value) for value in point["normalized"]],
        "profile": {
            name: float(point["profile"][name]) for name in D4.PARAMETERS
        },
        "exact_residual_vehicles": float(point["exact_residual"]),
    }


def _assert_reproduction(
    config: dict[str, Any], first: dict[str, Any], first_path_best: dict[str, Any]
) -> None:
    expected = config["reproduction_contract"]
    tolerance = float(expected["absolute_residual_tolerance_vehicles"])
    if (
        int(first["sequence_index"]) != int(expected["first_start_sequence_index"])
        or not np.allclose(
            np.asarray(first["normalized"], dtype=np.float64),
            np.asarray(expected["first_start_normalized"], dtype=np.float64),
            rtol=0.0,
            atol=1e-15,
        )
        or abs(
            float(first["exact_residual"])
            - float(expected["first_start_residual_vehicles"])
        )
        > tolerance
        or abs(
            float(first_path_best["exact_residual"])
            - float(expected["first_path_best_residual_vehicles"])
        )
        > tolerance
    ):
        raise ValueError("the formal D04 first-path result was not reproduced")


def _assert_budget(
    config: dict[str, Any],
    budget: dict[str, int],
    cache_stats: dict[str, int],
    unique_cache_count: int,
) -> None:
    expected = config["execution_budget"]
    exact = {
        "ctm_run_count": expected["ctm_run_count"],
        "ctm_solver_steps": expected["ctm_solver_steps"],
        "ctm_cell_updates": expected["ctm_cell_updates"],
        "global_candidate_request_count": expected[
            "global_candidate_ltm_request_count"
        ],
        "local_neighbor_request_count": expected["axis_ltm_request_count"],
        "boundary_neighbor_request_count": expected[
            "endpoint_neighborhood_ltm_request_count"
        ],
        "reference_request_count": expected["post_search_truth_ltm_request_count"],
        "search_count": 4,
        "global_exact_objective_evaluation_count": 4096,
        "local_exact_objective_evaluation_count": 144,
        "boundary_exact_objective_evaluation_count": 416,
        "post_search_truth_residual_evaluation_count": 1,
    }
    if any(int(budget[key]) != int(value) for key, value in exact.items()):
        raise ValueError("an exact four-start budget counter differs")
    maxima = {
        "ltm_run_count": "maximum_ltm_run_count",
        "ltm_solver_steps": "maximum_ltm_solver_steps",
        "ltm_link_steps": "maximum_ltm_link_steps",
        "total_run_count": "maximum_total_run_count",
        "total_solver_steps": "maximum_total_solver_steps",
    }
    if any(
        int(budget[key]) > int(expected[maximum])
        for key, maximum in maxima.items()
    ):
        raise ValueError("a four-start maximum budget was exceeded")
    if (
        int(budget["total_run_count"])
        != int(budget["ltm_run_count"]) + int(budget["ctm_run_count"])
        or int(budget["ltm_solver_steps"])
        != int(budget["ltm_run_count"]) * 3600
        or int(budget["ltm_link_steps"]) != int(budget["ltm_solver_steps"]) * 5
        or int(budget["total_solver_steps"])
        != int(budget["ltm_solver_steps"]) + int(budget["ctm_solver_steps"])
    ):
        raise ValueError("the realized four-start solver budget is internally inconsistent")
    if (
        int(cache_stats["requests"]) != 4657
        or int(cache_stats["hits"]) + int(cache_stats["misses"])
        != int(cache_stats["requests"])
        or int(cache_stats["misses"]) != int(budget["ltm_run_count"])
        or int(cache_stats["misses"]) != int(unique_cache_count)
    ):
        raise ValueError("the cache and LTM-run budget do not close")


def run_experiment(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    D4.QUAL._require_server_execution(config, server_execution_ack)
    if not source_commit:
        raise ValueError("source commit must be specified")
    validated = _validate_contract(config)
    context = validated["context"]
    available = validated["available"]
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    started = time.perf_counter()
    budget = D4._empty_budget()
    cache: dict[tuple[str, float, float, float], dict[str, Any]] = {}
    cache_stats = {"requests": 0, "hits": 0, "misses": 0}
    path_results: list[dict[str, Any]] = []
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
            "target": config["target"],
            "start_selection_contract": config["start_selection"],
            "local_search_contract": config["local_search_contract"],
            "maximum_budget": config["execution_budget"],
            "claim_boundary": config["claim_boundary"],
        }
        try:
            references = D4._ctm_references(
                context,
                [validated["reference_definition"]],
                budget,
                log_handle,
            )
            if len(references) != 1:
                raise ValueError("the D04 CTM reference count differs")
            reference = references[0]
            search_context = _make_search_context(context)
            search_reference = _masked_reference(reference["observations"], available)
            _log(log_handle, "FIXED_SUPPLY_BANK_STARTED", candidate_count=4096)
            bank = _build_supply_bank(
                search_context,
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
            )
            if len(bank) != 4096:
                raise ValueError("the supply fixed bank count differs")
            scored = _score_bank(bank, search_reference, available)
            budget["global_exact_objective_evaluation_count"] += len(scored)
            starts = _select_starts(
                scored,
                count=4,
                strict_radius=float(
                    config["start_selection"][
                        "pairwise_normalized_linf_must_be_strictly_greater_than"
                    ]
                ),
            )
            if len({int(row["sequence_index"]) for row in starts}) != 4:
                raise ValueError("the four starts are not unique")
            _log(
                log_handle,
                "FOUR_STARTS_SELECTED",
                sequence_indices=[int(row["sequence_index"]) for row in starts],
            )
            union: dict[tuple[str, float, float, float], dict[str, Any]] = {
                D4.BASE._profile_cache_key(MECHANISM, row["profile"]): row
                for row in scored
            }
            first_path_best: dict[str, Any] | None = None
            for path_index, start in enumerate(starts):
                budget["search_count"] += 1
                _log(
                    log_handle,
                    "PATH_STARTED",
                    path_index=path_index,
                    sequence_index=int(start["sequence_index"]),
                )
                endpoint, axis_internal, axis_public = D4._axis_search(
                    search_context,
                    MECHANISM,
                    start,
                    float(start["exact_residual"]),
                    search_reference,
                    available,
                    cache=cache,
                    budget=budget,
                    cache_stats=cache_stats,
                )
                neighborhood_internal, neighborhood_public = D4._endpoint_neighborhood(
                    search_context,
                    MECHANISM,
                    endpoint,
                    search_reference,
                    available,
                    cache=cache,
                    budget=budget,
                    cache_stats=cache_stats,
                )
                candidates = [start, *axis_internal, *neighborhood_internal]
                path_best = min(candidates, key=D4._rank_key)
                if path_index == 0:
                    first_path_best = path_best
                for point in candidates:
                    key = D4.BASE._profile_cache_key(MECHANISM, point["profile"])
                    old = union.get(key)
                    if old is not None and not np.isclose(
                        float(old["exact_residual"]),
                        float(point["exact_residual"]),
                        rtol=0.0,
                        atol=1e-12,
                    ):
                        raise ValueError("a repeated coordinate has inconsistent residuals")
                    if old is None:
                        union[key] = point
                path_results.append(
                    {
                        "path_index": path_index,
                        "start": {
                            "sequence_index": int(start["sequence_index"]),
                            **_public_point(start),
                        },
                        "axis_search": {
                            "request_count": len(axis_public),
                            "requests": axis_public,
                            "endpoint": _public_point(endpoint),
                        },
                        "endpoint_neighborhood": {
                            "request_count": len(neighborhood_public),
                            "requests": neighborhood_public,
                        },
                        "path_best": _public_point(path_best),
                    }
                )
                _log(
                    log_handle,
                    "PATH_COMPLETED",
                    path_index=path_index,
                    minimum_residual_vehicles=float(path_best["exact_residual"]),
                )
            if first_path_best is None:
                raise ValueError("the first four-start path is missing")
            _assert_reproduction(config, starts[0], first_path_best)

            best = min(union.values(), key=D4._rank_key)
            tolerance = float(config["target"]["absolute_tolerance_vehicles"])
            feasible = [
                row for row in union.values() if float(row["exact_residual"]) <= tolerance
            ]
            _log(log_handle, "POST_SEARCH_TRUTH_DIAGNOSTIC_STARTED")
            truth_record = D4.BASE._cached_ltm(
                context,
                MECHANISM,
                validated["reference_definition"]["profile"],
                cache=cache,
                budget=budget,
                cache_stats=cache_stats,
                request_kind="REFERENCE",
            )
            truth_residual = D4.BASE._residual(
                truth_record["observations"], reference["observations"], available
            )
            budget["post_search_truth_residual_evaluation_count"] += 1
            _log(
                log_handle,
                "POST_SEARCH_TRUTH_DIAGNOSTIC_COMPLETED",
                exact_residual_vehicles=truth_residual,
            )
            _assert_budget(config, budget, cache_stats, len(cache))
            status = (
                config["decision_rule"]["positive_status"]
                if feasible
                else config["decision_rule"]["negative_status"]
            )
            result = {
                **common,
                "status": status,
                "ctm_reference": {
                    key: value
                    for key, value in reference.items()
                    if key != "observations"
                },
                "fixed_bank": {
                    "candidate_count": len(scored),
                    "minimum_residual_candidate": {
                        "sequence_index": int(min(scored, key=D4._rank_key)["sequence_index"]),
                        **_public_point(min(scored, key=D4._rank_key)),
                    },
                },
                "selected_starts": [
                    {"sequence_index": int(row["sequence_index"]), **_public_point(row)}
                    for row in starts
                ],
                "paths": path_results,
                "combined_search": {
                    "unique_evaluated_coordinate_count": len(union),
                    "finite_feasible_candidate_count": len(feasible),
                    "finite_feasible_set_nonempty": bool(feasible),
                    "minimum_residual_candidate": _public_point(best),
                    "minimum_exact_residual_vehicles": float(best["exact_residual"]),
                    "tolerance_margin_vehicles": tolerance
                    - float(best["exact_residual"]),
                },
                "post_search_truth_diagnostic": {
                    "truth_profile_and_residual_not_accessed_or_used_by_start_selection_or_search": True,
                    "exact_ltm_truth_residual_vehicles": float(truth_residual),
                    "exact_ltm_truth_within_fixed_tolerance": bool(
                        truth_residual <= tolerance
                    ),
                    "physical_diagnostics": truth_record["physical"],
                },
            }
        except Exception as exc:
            status = (
                config["decision_rule"]["physical_failure_status"]
                if D4.QUAL._is_physical_failure(exc)
                else config["decision_rule"]["technical_failure_status"]
            )
            result = {
                **common,
                "status": status,
                "paths": path_results,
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
                "realized_budget": {key: int(value) for key, value in budget.items()},
                "cache": {
                    **cache_stats,
                    "unique_ltm_trajectory_count": len(cache),
                },
                "elapsed_wall_seconds": time.perf_counter() - started,
            }
        )
        D4.QUAL._write_json(summary_path, result)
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
    print(D4.QUAL._compact_json({"status": result["status"], "output_dir": str(args.output_dir)}))
    return (
        2
        if result["status"]
        in {
            config["decision_rule"]["technical_failure_status"],
            config["decision_rule"]["physical_failure_status"],
        }
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())
