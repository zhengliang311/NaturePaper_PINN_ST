"""Run the fixed CTM event-propagation susceptibility study on one server.

The twenty-four planned cases execute in one process with one numerical thread.
The two solver grids are discretization checks, not statistical replicates, and
machines are execution environments rather than scientific replicates.  Only
compact JSON diagnostics are retained; trajectories remain in memory and are
discarded after each coordinate group is summarized.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
import traceback
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
THREAD_ENVIRONMENT = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}
os.environ.update(THREAD_ENVIRONMENT)
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np

from cascade_pinn.mechanisms.m_core_event_propagation_susceptibility_v01 import (
    SusceptibilityRun,
    build_compact_result,
    compare_grid_results,
    fixed_runs,
    run_susceptibility_case,
)


COORDINATE_ORDER = ((0.0, 0.3), (0.0, 0.4), (0.5, 0.3), (0.5, 0.4))
GRID_ORDER = ("G2", "G3")
EVENT_ORDER = ("NO_EVENT", "PARTIAL", "FULL")
GRID_BUDGETS = {
    "G2": {"cells_per_link": 16, "network_steps": 2400, "cell_updates": 192000},
    "G3": {"cells_per_link": 32, "network_steps": 4800, "cell_updates": 768000},
}
GROUP_LABELS = {
    (0.0, 0.3): "phi000-d030",
    (0.0, 0.4): "phi000-d040",
    (0.5, 0.3): "phi050-d030",
    (0.5, 0.4): "phi050-d040",
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def _progress(**fields: object) -> None:
    print(json.dumps(fields, ensure_ascii=False, allow_nan=False), flush=True)


def _condition_key(run: SusceptibilityRun) -> tuple[float, float, str, str]:
    condition = run.condition
    return (
        condition.planned_feedback_passage_share,
        condition.density_fraction,
        condition.event_id,
        run.solver_grid_id,
    )


def _ordered_groups(
    runs: Sequence[SusceptibilityRun],
) -> tuple[tuple[tuple[float, float], tuple[SusceptibilityRun, ...]], ...]:
    """Validate and reorder the fixed matrix before any solver call."""

    expected_keys = tuple(
        (phi, density, event_id, grid_id)
        for phi, density in COORDINATE_ORDER
        for grid_id in GRID_ORDER
        for event_id in EVENT_ORDER
    )
    by_key: dict[tuple[float, float, str, str], SusceptibilityRun] = {}
    for run in runs:
        key = _condition_key(run)
        if key in by_key:
            raise ValueError(f"duplicate fixed run coordinate: {key!r}")
        by_key[key] = run
    if set(by_key) != set(expected_keys):
        missing = [key for key in expected_keys if key not in by_key]
        unexpected = [key for key in by_key if key not in set(expected_keys)]
        raise ValueError(
            "fixed run matrix differs from the planned 2 x 2 x 3 x 2 design: "
            f"missing={missing!r}, unexpected={unexpected!r}"
        )
    return tuple(
        (
            coordinate,
            tuple(
                by_key[(coordinate[0], coordinate[1], event_id, grid_id)]
                for grid_id in GRID_ORDER
                for event_id in EVENT_ORDER
            ),
        )
        for coordinate in COORDINATE_ORDER
    )


def _case_plan(run: SusceptibilityRun) -> dict[str, Any]:
    condition = run.condition
    return {
        "run_id": run.run_id,
        "solver_grid_id": run.solver_grid_id,
        "condition_id": condition.condition_id,
        "event_id": condition.event_id,
        "planned_feedback_passage_share": condition.planned_feedback_passage_share,
        "density_fraction": condition.density_fraction,
        "remaining_service_ratio": condition.remaining_service_ratio,
        "budget": dict(GRID_BUDGETS[run.solver_grid_id]),
    }


def build_plan(
    source_commit: str,
    groups: Sequence[tuple[tuple[float, float], Sequence[SusceptibilityRun]]],
) -> dict[str, Any]:
    cases = [_case_plan(run) for _, group_runs in groups for run in group_runs]
    return {
        "schema_version": "M-CORE-EVENT-PROPAGATION-SUSCEPTIBILITY-PLAN-v0.1",
        "source_commit": source_commit,
        "created_utc": _utc_now(),
        "execution_scope": "FIXED_NON_ADAPTIVE_MECHANISM_STUDY",
        "execution_model": {
            "process_count": 1,
            "numerical_thread_count": 1,
            "group_order": [GROUP_LABELS[item] for item in COORDINATE_ORDER],
            "within_group_order": [
                f"{grid_id}_{event_id}"
                for grid_id in GRID_ORDER
                for event_id in EVENT_ORDER
            ],
            "machines_are_scientific_replicates": False,
            "solver_grids_are_statistical_replicates": False,
        },
        "design": {
            "planned_feedback_passage_shares": [item[0] for item in COORDINATE_ORDER[::2]],
            "density_fractions": [0.3, 0.4],
            "event_ids": list(EVENT_ORDER),
            "event_reference_comparison_ids": list(EVENT_ORDER[1:]),
            "solver_grid_ids": list(GRID_ORDER),
            "group_count": len(groups),
            "case_count": len(cases),
            "comparison_count": len(groups) * len(EVENT_ORDER[1:]),
        },
        "budget": {
            "case_count": len(cases),
            "network_steps": sum(item["budget"]["network_steps"] for item in cases),
            "cell_updates": sum(item["budget"]["cell_updates"] for item in cases),
        },
        "groups": [
            {
                "group_id": GROUP_LABELS[coordinate],
                "output_file": f"group-{GROUP_LABELS[coordinate]}.json",
                "planned_feedback_passage_share": coordinate[0],
                "density_fraction": coordinate[1],
                "run_ids": [run.run_id for run in group_runs],
            }
            for coordinate, group_runs in groups
        ],
        "cases": cases,
    }


def _environment_record() -> dict[str, Any]:
    return {
        "schema_version": "M-CORE-EVENT-PROPAGATION-ENVIRONMENT-v0.1",
        "captured_utc": _utc_now(),
        "host": platform.node(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": {
            "implementation": platform.python_implementation(),
            "version": platform.python_version(),
        },
        "numpy_version": np.__version__,
        "execution_model": {
            "process_count": 1,
            "numerical_thread_count": 1,
            "thread_environment": {
                name: os.environ.get(name) for name in THREAD_ENVIRONMENT
            },
            "python_no_user_site": bool(sys.flags.no_user_site),
            "machines_are_scientific_replicates": False,
            "solver_grids_are_statistical_replicates": False,
        },
    }


def _exception_record(exc: Exception) -> dict[str, str]:
    return {
        "error_type": type(exc).__name__,
        "message": str(exc),
        "traceback": traceback.format_exc(),
    }


def _run_group(
    coordinate: tuple[float, float],
    runs: Sequence[SusceptibilityRun],
    source_commit: str,
) -> dict[str, Any]:
    group_id = GROUP_LABELS[coordinate]
    started_utc = _utc_now()
    started = time.monotonic()
    results: dict[tuple[str, str], Any] = {}
    case_records: list[dict[str, Any]] = []

    _progress(stage="group", group_id=group_id, status="STARTED")
    for run in runs:
        case_started = time.monotonic()
        try:
            result = run_susceptibility_case(run)
        except Exception as exc:
            record = {
                "run_id": run.run_id,
                "solver_grid_id": run.solver_grid_id,
                "condition_id": run.condition.condition_id,
                "event_id": run.condition.event_id,
                "status": "EXECUTION_FAILED",
                "wall_seconds": time.monotonic() - case_started,
                "error": _exception_record(exc),
                "compact_result": None,
            }
            _progress(
                stage="case",
                group_id=group_id,
                run_id=run.run_id,
                status="EXECUTION_FAILED",
                error_type=type(exc).__name__,
            )
        else:
            results[(run.solver_grid_id, run.condition.event_id)] = result
            record = {
                "run_id": run.run_id,
                "solver_grid_id": run.solver_grid_id,
                "condition_id": run.condition.condition_id,
                "event_id": run.condition.event_id,
                "status": "EXECUTED",
                "wall_seconds": time.monotonic() - case_started,
                "error": None,
                "compact_result": None,
            }
            _progress(
                stage="case",
                group_id=group_id,
                run_id=run.run_id,
                status="EXECUTED",
            )
        case_records.append(record)

    records_by_key = {
        (record["solver_grid_id"], record["event_id"]): record
        for record in case_records
    }
    for grid_id in GRID_ORDER:
        reference = results.get((grid_id, "NO_EVENT"))
        reference_record = records_by_key[(grid_id, "NO_EVENT")]
        if reference is not None:
            reference_record["status"] = "COMPLETED"
        for event_id in EVENT_ORDER[1:]:
            record = records_by_key[(grid_id, event_id)]
            event = results.get((grid_id, event_id))
            if event is None:
                continue
            if reference is None:
                record["status"] = "COMPACT_RESULT_UNAVAILABLE"
                record["error"] = {
                    "error_type": "ReferenceUnavailable",
                    "message": f"{grid_id} NO_EVENT execution did not complete",
                    "traceback": "",
                }
                continue
            try:
                record["compact_result"] = build_compact_result(event, reference)
                record["status"] = "COMPLETED"
            except Exception as exc:
                record["status"] = "COMPACT_RESULT_FAILED"
                record["error"] = _exception_record(exc)

    grid_comparisons: list[dict[str, Any]] = []
    for event_id in EVENT_ORDER[1:]:
        required = {
            "g2_event": results.get(("G2", event_id)),
            "g2_reference": results.get(("G2", "NO_EVENT")),
            "g3_event": results.get(("G3", event_id)),
            "g3_reference": results.get(("G3", "NO_EVENT")),
        }
        if any(value is None for value in required.values()):
            grid_comparisons.append(
                {
                    "event_id": event_id,
                    "status": "UNAVAILABLE",
                    "error": {
                        "error_type": "RequiredCaseUnavailable",
                        "message": "one or more required event/reference executions did not complete",
                        "traceback": "",
                    },
                    "comparison": None,
                }
            )
            continue
        try:
            comparison = compare_grid_results(**required)
        except Exception as exc:
            grid_comparisons.append(
                {
                    "event_id": event_id,
                    "status": "COMPARISON_FAILED",
                    "error": _exception_record(exc),
                    "comparison": None,
                }
            )
        else:
            grid_comparisons.append(
                {
                    "event_id": event_id,
                    "status": "COMPLETED",
                    "error": None,
                    "comparison": comparison,
                }
            )

    completed_cases = sum(record["status"] == "COMPLETED" for record in case_records)
    executed_cases = len(results)
    completed_comparisons = sum(
        record["status"] == "COMPLETED" for record in grid_comparisons
    )
    status = (
        "COMPLETED"
        if completed_cases == len(runs)
        and completed_comparisons == len(EVENT_ORDER[1:])
        else "INCOMPLETE"
    )
    group = {
        "schema_version": "M-CORE-EVENT-PROPAGATION-GROUP-v0.1",
        "source_commit": source_commit,
        "group_id": group_id,
        "coordinates": {
            "planned_feedback_passage_share": coordinate[0],
            "density_fraction": coordinate[1],
        },
        "started_utc": started_utc,
        "completed_utc": _utc_now(),
        "wall_seconds": time.monotonic() - started,
        "status": status,
        "execution_order": [run.run_id for run in runs],
        "case_results": case_records,
        "grid_comparisons": grid_comparisons,
        "counts": {
            "planned_cases": len(runs),
            "executed_cases": executed_cases,
            "execution_failed_cases": len(runs) - executed_cases,
            "completed_cases": completed_cases,
            "failed_or_unavailable_cases": len(runs) - completed_cases,
            "planned_grid_comparisons": len(EVENT_ORDER[1:]),
            "completed_grid_comparisons": completed_comparisons,
        },
    }
    _progress(stage="group", group_id=group_id, status=status)
    return group


def _study_summary(
    source_commit: str,
    groups: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    complete = all(group["status"] == "COMPLETED" for group in groups)
    return {
        "schema_version": "M-CORE-EVENT-PROPAGATION-STUDY-SUMMARY-v0.1",
        "source_commit": source_commit,
        "completed_utc": _utc_now(),
        "status": "COMPLETE" if complete else "INCOMPLETE",
        "interpretation_scope": {
            "design": "FIXED_NON_ADAPTIVE_MECHANISM_STUDY",
            "machines_are_scientific_replicates": False,
            "solver_grids_are_statistical_replicates": False,
            "numerical_convergence_claimed": False,
            "scientific_claim_from_execution_alone": False,
        },
        "groups": [
            {
                "group_id": group["group_id"],
                "coordinates": group["coordinates"],
                "status": group["status"],
                "counts": group["counts"],
                "cases": [
                    {
                        "run_id": record["run_id"],
                        "event_id": record["event_id"],
                        "solver_grid_id": record["solver_grid_id"],
                        "status": record["status"],
                        "compact_result": record["compact_result"],
                        "error": record["error"],
                    }
                    for record in group["case_results"]
                ],
                "grid_comparisons": group["grid_comparisons"],
            }
            for group in groups
        ],
    }


def _prepare_output_directory(path: Path) -> None:
    if path.exists():
        if not path.is_dir():
            raise FileExistsError(f"output path exists and is not a directory: {path}")
        if any(path.iterdir()):
            raise FileExistsError(f"output directory must be empty: {path}")
    else:
        path.mkdir(parents=True)


def execute(output_directory: Path, source_commit: str) -> int:
    if not source_commit.strip():
        raise ValueError("source_commit must be non-empty")
    runs = tuple(fixed_runs())
    groups = _ordered_groups(runs)
    _prepare_output_directory(output_directory)

    started = time.monotonic()
    _write_json(output_directory / "environment.json", _environment_record())
    plan = build_plan(source_commit, groups)
    _write_json(output_directory / "plan.json", plan)
    _progress(
        stage="study",
        status="STARTED",
        group_count=len(groups),
        case_count=len(plan["cases"]),
    )

    group_records: list[dict[str, Any]] = []
    for coordinate, group_runs in groups:
        group = _run_group(coordinate, group_runs, source_commit)
        group_records.append(group)
        _write_json(
            output_directory / f"group-{GROUP_LABELS[coordinate]}.json", group
        )

    study = _study_summary(source_commit, group_records)
    _write_json(output_directory / "study-summary.json", study)
    planned_cases = len(plan["cases"])
    completed_cases = sum(
        group["counts"]["completed_cases"] for group in group_records
    )
    executed_cases = sum(group["counts"]["executed_cases"] for group in group_records)
    summary = {
        "schema_version": "M-CORE-EVENT-PROPAGATION-RUN-SUMMARY-v0.1",
        "source_commit": source_commit,
        "completed_utc": _utc_now(),
        "status": "SUCCESS" if study["status"] == "COMPLETE" else "FAILED",
        "wall_seconds": time.monotonic() - started,
        "planned_groups": len(groups),
        "completed_groups": sum(
            group["status"] == "COMPLETED" for group in group_records
        ),
        "planned_cases": planned_cases,
        "attempted_cases": planned_cases,
        "executed_cases": executed_cases,
        "execution_failed_cases": planned_cases - executed_cases,
        "completed_cases": completed_cases,
        "failed_or_unavailable_cases": planned_cases - completed_cases,
        "group_files": [item["output_file"] for item in plan["groups"]],
        "study_summary_file": "study-summary.json",
    }
    _write_json(output_directory / "run_summary.json", summary)
    _progress(
        stage="study",
        status=summary["status"],
        completed_cases=completed_cases,
        planned_cases=planned_cases,
    )
    return 0 if summary["status"] == "SUCCESS" else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args(argv)
    return execute(args.output_directory.resolve(), args.source_commit)


if __name__ == "__main__":
    raise SystemExit(main())
