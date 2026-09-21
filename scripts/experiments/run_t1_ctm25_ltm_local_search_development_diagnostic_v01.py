"""Retrospective, server-only local-search diagnostic on five consumed XG rows."""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, TextIO

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs/physics/t1_ctm25_ltm_local_search_development_diagnostic_v0.1.json"
QUALIFICATION_RUNNER = ROOT / "scripts/experiments/run_t1_ctm25_ltm_set_valued_sequential_qualification_v01.py"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


QUAL = _load_module("t1_crossgen_qualification_for_local_diagnostic", QUALIFICATION_RUNNER)
BASE = QUAL.BASE
PhysicalInvalidity = QUAL.PhysicalInvalidity
PROFILE_IDS = ("XG03", "XG04", "XG05", "XG07", "XG08")
MECHANISM = "SUPPLY_LOSS"
DESIGN = "full_zero_delay_reference"
ISSUE_TIME = 3600


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(json.dumps({"event": event, **fields}, sort_keys=True) + "\n")
    handle.flush()


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _require_server_execution(config: dict[str, Any], acknowledgement: str) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution requires the declared server OS")
    if not ((3, 11) <= tuple(sys.version_info[:2]) < (3, 14)):
        raise RuntimeError("traffic evolution requires project-supported Python >=3.11,<3.14")
    if acknowledgement != policy["required_server_acknowledgement"]:
        raise RuntimeError("the exact server-only execution acknowledgement is required")


def _expected_budget() -> dict[str, int]:
    ctm = len(PROFILE_IDS)
    ltm = ctm * (1 + 6 * 6)
    return {
        "ctm_run_count": ctm,
        "ltm_run_count": ltm,
        "total_run_count": ctm + ltm,
        "ctm_solver_steps": ctm * 3600,
        "ltm_solver_steps": ltm * 3600,
        "total_solver_steps": (ctm + ltm) * 3600,
        "ctm_cell_updates": ctm * 3600 * 100,
        "ltm_link_steps": ltm * 3600 * 5,
        "seed_ltm_request_count": ctm,
        "axis_neighbor_ltm_request_count": ctm * 6 * 6,
        "exact_residual_evaluation_count": ltm,
    }


def _baseline_starts(summary: dict[str, Any]) -> dict[str, dict[str, Any]]:
    starts: dict[str, dict[str, Any]] = {}
    for row in summary["rows"]:
        if (
            row["truth_mechanism"] != MECHANISM
            or row["information_design"] != DESIGN
            or int(row["issue_time_seconds"]) != ISSUE_TIME
        ):
            continue
        profile_id = row["reference_id"].split("::")[1]
        if profile_id not in PROFILE_IDS:
            continue
        if profile_id in starts or row["status"] != "SEARCH_FAILURE":
            raise ValueError("the consumed fixed-bank failure rows differ")
        search = row["mechanism_searches"][MECHANISM]
        residual = float(search["minimum_exact_residual_vehicles"])
        normalized = tuple(float(value) for value in search["minimum_residual_candidate"]["normalized"])
        if (
            len(normalized) != 3
            or any(not np.isfinite(value) or not 0.0 <= value <= 1.0 for value in normalized)
            or not np.isfinite(residual)
            or residual <= 0.5
        ):
            raise ValueError("a consumed fixed-bank start is invalid")
        # Deliberately copy no truth profile or post-search truth diagnostic.
        starts[profile_id] = {"normalized": normalized, "baseline_residual": residual}
    if set(starts) != set(PROFILE_IDS):
        raise ValueError("the five consumed fixed-bank starts are incomplete")
    return starts


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    reuse = config["reuse_contract"]
    parent = json.loads((ROOT / reuse["qualification_config_path"]).read_text(encoding="utf-8"))
    if parent["experiment_id"] != reuse["qualification_experiment_id"]:
        raise ValueError("the reused qualification identity differs")
    context = QUAL._validate_contract(parent)
    baseline = json.loads((ROOT / reuse["baseline_summary_path"]).read_text(encoding="utf-8"))
    if (
        baseline["experiment_id"] != parent["experiment_id"]
        or baseline["status"] != reuse["baseline_status"]
        or reuse["baseline_status"] != parent["qualification_rule"]["scientific_negative_status"]
        or reuse["selected_supply_loss_profiles"] != list(PROFILE_IDS)
        or reuse["information_design"] != DESIGN
        or int(reuse["issue_time_seconds"]) != ISSUE_TIME
        or float(reuse["absolute_tolerance_vehicles"]) != float(parent["reuse_contract"]["absolute_tolerance_vehicles"])
        or not reuse["baseline_bank_best_is_the_only_start"]
        or not reuse["truth_coordinates_and_post_search_truth_residuals_are_not_search_inputs"]
        or not reuse["original_qualification_status_is_unchanged"]
        or float(reuse["start_residual_consistency_absolute_tolerance_vehicles"]) != 1e-8
    ):
        raise ValueError("the retrospective diagnostic boundary differs")
    local = config["local_search"]
    old_local = context["config"]["feasibility_search"]["local_axis_search"]
    if (
        local["mechanism"] != MECHANISM
        or int(local["start_count_per_profile"]) != 1
        or local["normalized_step_sequence"] != old_local["normalized_step_sequence"]
        or int(local["maximum_axis_neighbors_per_level"]) != int(old_local["maximum_neighbors_per_level"])
        or not local["all_levels_are_executed"]
        or local["early_convergence_stop_allowed"]
        or float(local["feasible_when_maximum_absolute_residual_vehicles_at_most"]) != 0.5
    ):
        raise ValueError("the six-level local-search contract differs")
    policy = config["execution_policy"]
    if policy["allowed_output_files"] != ["run.log", "run-summary.json"] or policy["supported_python"] != ">=3.11,<3.14":
        raise ValueError("the compact server output contract differs")
    if config["execution_budget_maximum"] != _expected_budget():
        raise ValueError("the declared diagnostic budget differs from its derivation")
    mask = BASE._available_mask(context, DESIGN, ISSUE_TIME)
    if mask.shape != (40, 3) or int(np.count_nonzero(mask)) != 120:
        raise ValueError("the full/3600 observation mask differs")
    profiles = {row["profile_id"]: row for row in parent["prospective_profiles"]}
    # The search context contains only candidate-generator and observation contracts.
    search_context = {
        "config": {
            "feasibility_search": context["config"]["feasibility_search"],
            "observation_operator": context["config"]["observation_operator"],
            "reuse_contract": context["config"]["reuse_contract"],
            "parent_config": context["parent_config"],
        },
        "parent_config": context["parent_config"],
        "base_config": context["base_config"],
        "source_column_indices": context["source_column_indices"],
    }
    return {
        "profiles": {profile_id: profiles[profile_id] for profile_id in PROFILE_IDS},
        "starts": _baseline_starts(baseline),
        "mask": mask,
        "search_context": search_context,
        "reference_context": context,
    }


def _new_budget() -> dict[str, int]:
    budget = QUAL._empty_realized_budget()
    budget["seed_ltm_request_count"] = 0
    return budget


def _budget_view(budget: dict[str, int]) -> dict[str, int]:
    return {
        "ctm_run_count": budget["ctm_run_count"],
        "ltm_run_count": budget["ltm_run_count"],
        "total_run_count": budget["total_run_count"],
        "ctm_solver_steps": budget["ctm_solver_steps"],
        "ltm_solver_steps": budget["ltm_solver_steps"],
        "total_solver_steps": budget["total_solver_steps"],
        "ctm_cell_updates": budget["ctm_cell_updates"],
        "ltm_link_steps": budget["ltm_link_steps"],
        "seed_ltm_request_count": budget["seed_ltm_request_count"],
        "axis_neighbor_ltm_request_count": budget["local_neighbor_request_count"] - budget["seed_ltm_request_count"],
        "exact_residual_evaluation_count": budget["local_exact_objective_evaluation_count"],
    }


def _check_budget(budget: dict[str, int], maximum: dict[str, int], *, complete: bool) -> None:
    actual = _budget_view(budget)
    if any(actual[key] < 0 or actual[key] > maximum[key] for key in maximum):
        raise ValueError("the realized diagnostic budget exceeds its declared maximum")
    if complete and (
        actual["ctm_run_count"] != len(PROFILE_IDS)
        or actual["seed_ltm_request_count"] != len(PROFILE_IDS)
        or actual["exact_residual_evaluation_count"]
        != actual["seed_ltm_request_count"] + actual["axis_neighbor_ltm_request_count"]
    ):
        raise ValueError("the completed diagnostic run matrix is incomplete")


def _ctm_observations(context: dict[str, Any], profile: dict[str, Any], budget: dict[str, int]) -> tuple[np.ndarray, dict[str, Any]]:
    observations, summary = BASE.DOWNSTREAM_RUNNER._run_ctm_reference(
        context["parent_config"], context["base_config"], MECHANISM,
        profile, context["source_column_indices"],
    )
    QUAL._add_ctm_budget(budget, summary)
    observations = np.asarray(observations, dtype=np.float64)
    if (
        observations.shape != (40, 3)
        or not np.all(np.isfinite(observations))
        or summary["method"] != "GODUNOV_CTM"
        or float(summary["cell_width_m"]) != 25.0
        or int(summary["budget"]["solver_steps"]) != 3600
        or int(summary["budget"]["ctm_cell_updates"]) != 360000
        or not BASE._physical_valid(context["config"], summary)
    ):
        raise PhysicalInvalidity("a 25 m CTM reference violates the frozen physical contract")
    physical = {
        "hard_violation_count": int(summary["hard_violation_count"]),
        "nonfinite_value_count": int(summary.get("nonfinite_value_count", 0)),
        "maximum_relative_ledger_error": float(summary["maximum_relative_ledger_error"]),
        "ctm_cell_width_m": 25.0,
    }
    return observations, physical


def _search_one(
    search_context: dict[str, Any], observations: np.ndarray, available: np.ndarray,
    start: dict[str, Any], consistency_tolerance: float,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int], cache_stats: dict[str, int],
) -> dict[str, Any]:
    normalized = tuple(start["normalized"])
    budget["seed_ltm_request_count"] += 1
    seed = BASE._evaluate_normalized_point(
        search_context, MECHANISM, normalized, observations, available,
        cache=cache, budget=budget, cache_stats=cache_stats, request_kind="LOCAL",
    )
    if abs(float(seed["exact_residual"]) - float(start["baseline_residual"])) > consistency_tolerance:
        raise ValueError("the recomputed start residual differs from the consumed fixed-bank summary")
    endpoint, evaluated = BASE._local_refine_start(
        search_context, MECHANISM, seed, observations, available,
        cache=cache, budget=budget, cache_stats=cache_stats,
    )
    minimum = min([seed, *evaluated], key=BASE._rank_key)
    if BASE._rank_key(endpoint) != BASE._rank_key(minimum):
        raise ValueError("the local-search endpoint differs from the evaluated minimum")
    return {
        "baseline_bank_start_normalized": list(normalized),
        "baseline_bank_start_residual_vehicles": float(start["baseline_residual"]),
        "recomputed_start_residual_vehicles": float(seed["exact_residual"]),
        "start_residual_difference_vehicles": abs(float(seed["exact_residual"]) - float(start["baseline_residual"])),
        "axis_neighbor_evaluation_count": len(evaluated),
        "evaluated_neighbors": [
            {
                "normalized": [float(value) for value in point["normalized"]],
                "exact_residual_vehicles": float(point["exact_residual"]),
            }
            for point in evaluated
        ],
        "endpoint_normalized": list(endpoint["normalized"]),
        "endpoint_residual_vehicles": float(endpoint["exact_residual"]),
        "all_evaluated_points_minimum_residual_vehicles": float(minimum["exact_residual"]),
        "locally_feasible": float(minimum["exact_residual"]) <= 0.5,
    }


def run_experiment(
    config: dict[str, Any], *, output_dir: Path, source_commit: str, server_execution_ack: str
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    prepared = _validate_contract(config)
    if not source_commit:
        raise ValueError("source commit must be specified")
    output_dir.mkdir(parents=True, exist_ok=False)
    budget = _new_budget()
    cache: dict[tuple[str, float, float, float], dict[str, Any]] = {}
    cache_stats = {"requests": 0, "hits": 0, "misses": 0}
    rows: list[dict[str, Any]] = []
    ctm_physical: list[dict[str, Any]] = []
    error: dict[str, str] | None = None
    started = time.perf_counter()
    with (output_dir / "run.log").open("x", encoding="utf-8", newline="\n") as handle:
        _log(handle, "RUN_STARTED", experiment_id=config["experiment_id"], source_commit=source_commit)
        status = "DEVELOPMENT_DIAGNOSTIC_COMPLETED"
        try:
            for profile_id in PROFILE_IDS:
                _log(handle, "PROFILE_STARTED", profile_id=profile_id)
                try:
                    _log(handle, "CTM_STARTED", profile_id=profile_id)
                    observations, physical = _ctm_observations(
                        prepared["reference_context"], prepared["profiles"][profile_id], budget
                    )
                    ctm_physical.append({"profile_id": profile_id, **physical})
                    _log(handle, "CTM_COMPLETED", profile_id=profile_id, solver_steps=3600)
                    _log(handle, "LOCAL_SEARCH_STARTED", profile_id=profile_id)
                    result = _search_one(
                        prepared["search_context"], observations, prepared["mask"],
                        prepared["starts"][profile_id],
                        float(config["reuse_contract"]["start_residual_consistency_absolute_tolerance_vehicles"]),
                        cache, budget, cache_stats,
                    )
                    rows.append({
                        "profile_id": profile_id, "mechanism": MECHANISM,
                        "information_design": DESIGN, "issue_time_seconds": ISSUE_TIME,
                        "available_observation_count": int(np.count_nonzero(prepared["mask"])),
                        **result,
                    })
                    _log(handle, "LOCAL_SEARCH_COMPLETED", profile_id=profile_id,
                         start_residual_vehicles=result["recomputed_start_residual_vehicles"],
                         minimum_residual_vehicles=result["all_evaluated_points_minimum_residual_vehicles"],
                         axis_neighbor_evaluation_count=result["axis_neighbor_evaluation_count"])
                    _log(handle, "PROFILE_COMPLETED", profile_id=profile_id)
                except Exception as exc:
                    _log(handle, "PROFILE_FAILED", profile_id=profile_id,
                         error_type=type(exc).__name__, error=str(exc))
                    raise
                _check_budget(budget, config["execution_budget_maximum"], complete=False)
            _check_budget(budget, config["execution_budget_maximum"], complete=True)
        except Exception as exc:
            status = "PHYSICAL_INVALIDITY" if QUAL._is_physical_failure(exc) else "TECHNICAL_INVALIDITY"
            error = {"type": type(exc).__name__, "message": str(exc)}
            _log(handle, "RUN_FAILED", status=status, **error)
        summary = {
            "experiment_id": config["experiment_id"],
            "scientific_role": config["scientific_role"],
            "status": status,
            "source_commit": source_commit,
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
            "platform": platform.platform(),
            "elapsed_wall_seconds": time.perf_counter() - started,
            "baseline_qualification_status_unchanged": config["reuse_contract"]["baseline_status"],
            "baseline_fixed_bank_was_not_rerun": True,
            "selected_profiles": list(PROFILE_IDS),
            "rows": rows,
            "ctm_physical_diagnostics": ctm_physical,
            "ltm_physical_diagnostics": {
                "validated_unique_trajectories": len(cache),
                "maximum_hard_violation_count": max((int(row["physical"]["hard_violation_count"]) for row in cache.values()), default=0),
                "maximum_relative_ledger_error": max((float(row["physical"]["maximum_relative_ledger_error"]) for row in cache.values()), default=0.0),
            },
            "cache": cache_stats,
            "realized_budget": _budget_view(budget),
            "execution_budget_maximum": config["execution_budget_maximum"],
            "error": error,
        }
        _write_json(output_dir / "run-summary.json", summary)
        _log(handle, "RUN_FINISHED", status=status, completed_profile_count=len(rows))
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    result = run_experiment(config, output_dir=args.output_dir, source_commit=args.source_commit,
                            server_execution_ack=args.server_execution_ack)
    print(json.dumps({"status": result["status"], "realized_budget": result["realized_budget"]}, sort_keys=True))
    return 0 if result["status"] == "DEVELOPMENT_DIAGNOSTIC_COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
