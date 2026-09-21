"""Server-only retrospective exact-LTM neighborhood diagnostic for consumed XG07."""

from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import platform
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, TextIO

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs/physics/t1_xg07_endpoint_neighborhood_development_diagnostic_v0.1.json"
LOCAL_RUNNER = ROOT / "scripts/experiments/run_t1_ctm25_ltm_local_search_development_diagnostic_v01.py"
PROFILE_ID = "XG07"
MECHANISM = "SUPPLY_LOSS"
DESIGN = "full_zero_delay_reference"
ISSUE_TIME = 3600
STEPS = (1 / 32, 1 / 64, 1 / 128, 1 / 256)
DIRECTIONS = tuple(direction for direction in itertools.product((-1, 0, 1), repeat=3) if direction != (0, 0, 0))


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LOCAL = _load_module("t1_local_search_for_xg07_neighborhood", LOCAL_RUNNER)
QUAL = LOCAL.QUAL
BASE = LOCAL.BASE


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(json.dumps({"event": event, **fields}, sort_keys=True) + "\n")
    handle.flush()


def _expected_budget() -> dict[str, int]:
    ctm = 1
    neighbors = len(STEPS) * len(DIRECTIONS)
    ltm = 1 + neighbors
    return {
        "ctm_run_count": ctm,
        "ltm_run_count": ltm,
        "total_run_count": ctm + ltm,
        "ctm_solver_steps": ctm * 3600,
        "ltm_solver_steps": ltm * 3600,
        "total_solver_steps": (ctm + ltm) * 3600,
        "ctm_cell_updates": ctm * 3600 * 100,
        "ltm_link_steps": ltm * 3600 * 5,
        "center_ltm_request_count": 1,
        "neighbor_ltm_request_count": neighbors,
        "exact_residual_evaluation_count": ltm,
    }


def _neighbors(center: tuple[float, float, float]) -> list[dict[str, Any]]:
    proposals: list[dict[str, Any]] = []
    seen = {center}
    for scale_index, step in enumerate(STEPS):
        for direction in DIRECTIONS:
            coordinate = tuple(center[axis] + step * direction[axis] for axis in range(3))
            if any(not 0.0 <= value <= 1.0 for value in coordinate):
                raise ValueError("a fixed XG07 neighborhood point is outside the normalized domain")
            if coordinate in seen:
                raise ValueError("a fixed XG07 neighborhood point is duplicated; no clipping is allowed")
            seen.add(coordinate)
            proposals.append({
                "scale_index": scale_index,
                "normalized_step": step,
                "direction": direction,
                "normalized": coordinate,
            })
    return proposals


def _load_center(summary: dict[str, Any]) -> dict[str, Any]:
    if summary["experiment_id"] != "T1-CTM25-LTM-LOCAL-SEARCH-DEVELOPMENT-DIAGNOSTIC-v0.1":
        raise ValueError("the consumed local-search experiment differs")
    if summary["status"] != "DEVELOPMENT_DIAGNOSTIC_COMPLETED":
        raise ValueError("the consumed local-search run is incomplete")
    rows = [row for row in summary["rows"] if row["profile_id"] == PROFILE_ID]
    if len(rows) != 1:
        raise ValueError("the consumed XG07 endpoint is missing or duplicated")
    row = rows[0]
    if (
        row["mechanism"] != MECHANISM
        or row["information_design"] != DESIGN
        or int(row["issue_time_seconds"]) != ISSUE_TIME
        or int(row["available_observation_count"]) != 120
        or int(row["axis_neighbor_evaluation_count"]) != 36
        or bool(row["locally_feasible"])
    ):
        raise ValueError("the consumed XG07 endpoint row differs")
    center = tuple(float(value) for value in row["endpoint_normalized"])
    residual = float(row["endpoint_residual_vehicles"])
    if (
        len(center) != 3
        or any(not np.isfinite(value) or not 0.0 <= value <= 1.0 for value in center)
        or not np.isfinite(residual)
        or residual <= 0.5
        or float(row["all_evaluated_points_minimum_residual_vehicles"]) != residual
    ):
        raise ValueError("the consumed XG07 endpoint is invalid")
    return {"normalized": center, "residual": residual}


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    reuse = config["reuse_contract"]
    local_config = json.loads((ROOT / reuse["local_search_config_path"]).read_text(encoding="utf-8"))
    if local_config["experiment_id"] != reuse["local_search_experiment_id"]:
        raise ValueError("the reused local-search config differs")
    prepared = LOCAL._validate_contract(local_config)
    local_summary = json.loads((ROOT / reuse["local_search_summary_path"]).read_text(encoding="utf-8"))
    if (
        reuse["local_search_status"] != local_summary["status"]
        or reuse["original_qualification_status"] != local_summary["baseline_qualification_status_unchanged"]
        or reuse["selected_profile_id"] != PROFILE_ID
        or reuse["mechanism"] != MECHANISM
        or reuse["information_design"] != DESIGN
        or int(reuse["issue_time_seconds"]) != ISSUE_TIME
        or float(reuse["center_residual_consistency_absolute_tolerance_vehicles"]) != 1e-8
        or not reuse["truth_coordinates_and_post_search_truth_residuals_are_not_search_inputs"]
        or not reuse["original_qualification_status_is_unchanged"]
    ):
        raise ValueError("the retrospective XG07 reuse boundary differs")
    neighborhood = config["neighborhood"]
    if (
        tuple(float(value) for value in neighborhood["normalized_step_sequence"]) != STEPS
        or neighborhood["coordinate_directions"] != [-1, 0, 1]
        or not neighborhood["exclude_zero_direction"]
        or neighborhood["direction_order"] != "lexicographic_cartesian_product"
        or not neighborhood["center_is_fixed_across_all_scales"]
        or not neighborhood["all_neighbors_are_evaluated"]
        or neighborhood["early_stop_allowed"]
        or neighborhood["out_of_domain_or_duplicate_neighbor_action"] != "TECHNICAL_INVALIDITY_NO_CLIPPING"
        or float(neighborhood["feasible_when_maximum_absolute_residual_vehicles_at_most"]) != 0.5
    ):
        raise ValueError("the fixed XG07 neighborhood contract differs")
    policy = config["execution_policy"]
    if policy["allowed_output_files"] != ["run.log", "run-summary.json"] or policy["supported_python"] != ">=3.11,<3.14":
        raise ValueError("the compact server output contract differs")
    if config["execution_budget_exact"] != _expected_budget():
        raise ValueError("the exact XG07 neighborhood budget differs")
    center = _load_center(local_summary)
    neighbors = _neighbors(center["normalized"])
    if len(neighbors) != 104 or int(np.count_nonzero(prepared["mask"])) != 120:
        raise ValueError("the fixed XG07 run matrix differs")
    return {
        "profile": prepared["profiles"][PROFILE_ID],
        "reference_context": prepared["reference_context"],
        "search_context": prepared["search_context"],
        "mask": prepared["mask"],
        "center": center,
        "neighbors": neighbors,
    }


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
        "center_ltm_request_count": min(1, budget["local_neighbor_request_count"]),
        "neighbor_ltm_request_count": max(0, budget["local_neighbor_request_count"] - 1),
        "exact_residual_evaluation_count": budget["local_exact_objective_evaluation_count"],
    }


def _evaluate_neighborhood(
    prepared: dict[str, Any], observations: np.ndarray,
    cache: dict[tuple[str, float, float, float], dict[str, Any]],
    budget: dict[str, int], cache_stats: dict[str, int], consistency_tolerance: float,
) -> dict[str, Any]:
    def evaluate(normalized: tuple[float, float, float]) -> dict[str, Any]:
        return BASE._evaluate_normalized_point(
            prepared["search_context"], MECHANISM, normalized, observations, prepared["mask"],
            cache=cache, budget=budget, cache_stats=cache_stats, request_kind="LOCAL",
        )

    anchor = prepared["center"]
    center_point = evaluate(anchor["normalized"])
    center_residual = float(center_point["exact_residual"])
    if abs(center_residual - anchor["residual"]) > consistency_tolerance:
        raise ValueError("the recomputed XG07 center residual differs from the consumed summary")
    evaluated: list[dict[str, Any]] = []
    for neighbor in prepared["neighbors"]:
        point = evaluate(neighbor["normalized"])
        evaluated.append({
            "scale_index": neighbor["scale_index"],
            "normalized_step": neighbor["normalized_step"],
            "direction": list(neighbor["direction"]),
            "normalized": list(point["normalized"]),
            "exact_residual_vehicles": float(point["exact_residual"]),
        })
    ranked_points = [
        {"source": "consumed_center", "normalized": list(anchor["normalized"]),
         "exact_residual_vehicles": center_residual},
        *(
            {"source": "neighborhood", "normalized": row["normalized"],
             "exact_residual_vehicles": row["exact_residual_vehicles"],
             "scale_index": row["scale_index"], "direction": row["direction"]}
            for row in evaluated
        ),
    ]
    best_neighbor = min(
        evaluated,
        key=lambda point: (point["exact_residual_vehicles"], *point["normalized"]),
    )
    best = min(ranked_points, key=lambda point: (point["exact_residual_vehicles"], *point["normalized"]))
    feasible_count = sum(row["exact_residual_vehicles"] <= 0.5 for row in evaluated)
    return {
        "consumed_center_normalized": list(anchor["normalized"]),
        "consumed_center_residual_vehicles": anchor["residual"],
        "recomputed_center_residual_vehicles": center_residual,
        "center_residual_difference_vehicles": abs(center_residual - anchor["residual"]),
        "neighbor_evaluation_count": len(evaluated),
        "evaluated_neighbors": evaluated,
        "neighbor_minimum_residual_vehicles": best_neighbor["exact_residual_vehicles"],
        "best_neighbor": best_neighbor,
        "all_evaluated_points_minimum_residual_vehicles": best["exact_residual_vehicles"],
        "best_point": best,
        "feasible_neighbor_count": feasible_count,
        "neighborhood_contains_feasible_point": feasible_count > 0,
    }


def run_experiment(
    config: dict[str, Any], *, output_dir: Path, source_commit: str, server_execution_ack: str
) -> dict[str, Any]:
    LOCAL._require_server_execution(config, server_execution_ack)
    prepared = _validate_contract(config)
    if not source_commit:
        raise ValueError("source commit must be specified")
    output_dir.mkdir(parents=True, exist_ok=False)
    budget = QUAL._empty_realized_budget()
    cache: dict[tuple[str, float, float, float], dict[str, Any]] = {}
    cache_stats = {"requests": 0, "hits": 0, "misses": 0}
    ctm_physical: dict[str, Any] | None = None
    row: dict[str, Any] | None = None
    error: dict[str, str] | None = None
    started = time.perf_counter()
    with (output_dir / "run.log").open("x", encoding="utf-8", newline="\n") as handle:
        _log(handle, "RUN_STARTED", experiment_id=config["experiment_id"], source_commit=source_commit)
        try:
            _log(handle, "CTM_STARTED", profile_id=PROFILE_ID)
            observations, ctm_physical = LOCAL._ctm_observations(
                prepared["reference_context"], prepared["profile"], budget
            )
            _log(handle, "CTM_COMPLETED", profile_id=PROFILE_ID, solver_steps=3600)
            _log(handle, "NEIGHBORHOOD_STARTED", profile_id=PROFILE_ID, neighbor_count=104)
            result = _evaluate_neighborhood(
                prepared, observations, cache, budget, cache_stats,
                float(config["reuse_contract"]["center_residual_consistency_absolute_tolerance_vehicles"]),
            )
            row = {
                "profile_id": PROFILE_ID,
                "mechanism": MECHANISM,
                "information_design": DESIGN,
                "issue_time_seconds": ISSUE_TIME,
                "available_observation_count": int(np.count_nonzero(prepared["mask"])),
                **result,
            }
            if _budget_view(budget) != config["execution_budget_exact"] or cache_stats != {
                "requests": 105, "hits": 0, "misses": 105,
            }:
                raise ValueError("the completed XG07 neighborhood budget differs")
            _log(handle, "NEIGHBORHOOD_COMPLETED", profile_id=PROFILE_ID,
                 neighbor_minimum_residual_vehicles=result["neighbor_minimum_residual_vehicles"],
                 neighbor_evaluation_count=result["neighbor_evaluation_count"])
            status = "RETROSPECTIVE_NEIGHBORHOOD_DIAGNOSTIC_COMPLETED"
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
            "original_qualification_status_unchanged": config["reuse_contract"]["original_qualification_status"],
            "row": row,
            "ctm_physical_diagnostics": ctm_physical,
            "ltm_physical_diagnostics": {
                "validated_unique_trajectories": len(cache),
                "maximum_hard_violation_count": max((int(item["physical"]["hard_violation_count"]) for item in cache.values()), default=0),
                "maximum_relative_ledger_error": max((float(item["physical"]["maximum_relative_ledger_error"]) for item in cache.values()), default=0.0),
            },
            "cache": cache_stats,
            "realized_budget": _budget_view(budget),
            "execution_budget_exact": config["execution_budget_exact"],
            "error": error,
        }
        (output_dir / "run-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        _log(handle, "RUN_FINISHED", status=status, completed_row_count=int(row is not None))
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    result = run_experiment(
        config, output_dir=args.output_dir, source_commit=args.source_commit,
        server_execution_ack=args.server_execution_ack,
    )
    print(json.dumps({"status": result["status"], "realized_budget": result["realized_budget"]}, sort_keys=True))
    return 0 if result["status"] == "RETROSPECTIVE_NEIGHBORHOOD_DIAGNOSTIC_COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
