"""Run the fixed independent-feed recirculation cut-loop pilot on a server."""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THREAD_ENVIRONMENT = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "PYTHONHASHSEED": "0",
    "PYTHONNOUSERSITE": "1",
}
TOPOLOGY_ID = "MATCHED_RETURN_CUT_INDEPENDENT"
RESTRICTION_STRUCTURE_IDS = (
    "PF0_CROSS_FIFO_NONE",
    "PF1_NESTED_TWO_STRIP",
    "PF2_ACTIVE_PAIR_FULL_FIFO",
)
EVENT_DOSES = (0.0, 0.8)
REGRESSION_SENTINELS = (
    {
        "solver_grid_id": "G2",
        "topology_id": "MATCHED_RETURN_OFF",
        "restriction_structure_id": "PF0_CROSS_FIFO_NONE",
        "epsilon": 0.0,
    },
    {
        "solver_grid_id": "G3",
        "topology_id": "MATCHED_RETURN_ON",
        "restriction_structure_id": "PF2_ACTIVE_PAIR_FULL_FIFO",
        "epsilon": 0.8,
    },
)


def write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def build_plan(source_commit: str) -> dict:
    cases = []
    for grid in ("G2", "G3"):
        refinement = 2 ** int(grid[1:])
        for structure_id in RESTRICTION_STRUCTURE_IDS:
            for epsilon in EVENT_DOSES:
                cases.append(
                    {
                        "case_id": (
                            f"{grid}_{TOPOLOGY_ID}_{structure_id.split('_', maxsplit=1)[0]}_"
                            f"E{int(epsilon * 1000):04d}"
                        ),
                        "case": {
                            "solver_grid_id": grid,
                            "topology_id": TOPOLOGY_ID,
                            "restriction_structure_id": structure_id,
                            "epsilon": epsilon,
                        },
                        "budget": {
                            "network_steps": 320 * refinement,
                            "cell_updates": 7680 * refinement * refinement,
                        },
                    }
                )
    return {
        "execution_scope": "DEVELOPMENT_PILOT",
        "source_commit": source_commit,
        "created_utc": datetime.now(UTC).isoformat(),
        "formal_experiment_count": 0,
        "pre_event_interval": [0.0, 2.0],
        "endpoint_interval": [2.0, 20.0],
        "analysis_interval": [2.0, 32.0],
        "minimum_persistent_receiving_duration": 0.25,
        "topology_id": TOPOLOGY_ID,
        "restriction_structure_ids": list(RESTRICTION_STRUCTURE_IDS),
        "event_doses": list(EVENT_DOSES),
        "budget": {
            "case_count": len(cases),
            "network_steps": sum(item["budget"]["network_steps"] for item in cases),
            "cell_updates": sum(item["budget"]["cell_updates"] for item in cases),
        },
        "regression_sentinel_budget": {
            "case_count": 2,
            "network_steps": 3840,
            "cell_updates": 614400,
        },
        "total_execution_budget": {
            "case_count": 14,
            "network_steps": 26880,
            "cell_updates": 4300800,
        },
        "cases": cases,
    }


def _sentinel_case_id(case: dict) -> str:
    return (
        f"{case['solver_grid_id']}_{case['topology_id']}_"
        f"{case['restriction_structure_id'].split('_', maxsplit=1)[0]}_"
        f"E{int(case['epsilon'] * 1000):04d}"
    )


def compare_single_source_regression(candidate: Path, reference: Path) -> dict:
    """Compare one preselected old-topology rerun with its retained reference."""
    import numpy as np

    result = {
        "case_id": candidate.name,
        "candidate_directory": str(candidate),
        "reference_directory": str(reference),
    }
    try:
        candidate_case = json.loads((candidate / "case.json").read_text(encoding="utf-8"))
        reference_case = json.loads((reference / "case.json").read_text(encoding="utf-8"))
        candidate_summary = json.loads(
            (candidate / "summary.json").read_text(encoding="utf-8")
        )
        reference_summary = json.loads(
            (reference / "summary.json").read_text(encoding="utf-8")
        )
        if candidate_case != reference_case:
            raise ValueError("candidate and reference cases differ")
        if candidate_summary.get("status") != "SUCCESS" or reference_summary.get(
            "status"
        ) != "SUCCESS":
            raise ValueError("candidate and reference must both be successful")
        scientific_summary_keys = ("source_arrival_rate", "lane_counts", "metrics", "budget")
        summary_equal = all(
            candidate_summary.get(key) == reference_summary.get(key)
            for key in scientific_summary_keys
        )
        with np.load(candidate / "trajectories.npz", allow_pickle=False) as new_archive:
            with np.load(reference / "trajectories.npz", allow_pickle=False) as old_archive:
                same_names = set(new_archive.files) == set(old_archive.files)
                differences = (
                    []
                    if not same_names
                    else [
                        name
                        for name in sorted(new_archive.files)
                        if not np.array_equal(new_archive[name], old_archive[name])
                    ]
                )
                names = sorted(new_archive.files)
        result.update(
            status="MATCH" if same_names and not differences and summary_equal else "MISMATCH",
            array_names_equal=same_names,
            compared_array_count=len(names),
            differing_array_names=differences,
            scientific_summary_equal=summary_equal,
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result.update(status="UNAVAILABLE", error=f"{type(exc).__name__}: {exc}")
    return result


def retain_result(result: object, directory: Path) -> dict:
    """Keep full trajectories on the compute host and return compact diagnostics."""
    import numpy as np

    from cascade_pinn.mechanisms.m_core_recirculation_cut_pilot_v01 import (
        LINK_ORDER,
        SINK_IDS,
        SOURCE_IDS,
    )

    arrays: dict[str, object] = {}
    metrics = {}
    network = result.inputs.network
    links = {link.link_id: link for link in network.links}
    total_steps = 0
    for label, segment in (("pre", result.pre_event), ("analysis", result.analysis)):
        queues = segment.queues[:, :, 0]
        admitted = segment.admitted_rates[:, :, 0]
        discharge = segment.sink_discharge_rates[:, :, 0]
        dt = np.diff(segment.times)
        total_steps += len(dt)
        arrays.update(
            {
                f"{label}_times": segment.times,
                f"{label}_queues": queues,
                f"{label}_network_mass": segment.reconstructed_network_mass,
                f"{label}_admitted": admitted,
                f"{label}_sink_discharge": discharge,
                f"{label}_arrival": segment.arrival_rates[:, :, 0],
                f"{label}_available": segment.step_start_available_rates[:, :, 0],
                f"{label}_augmented_step_residual": segment.augmented_mass_ledger.step_residuals,
                f"{label}_augmented_cumulative_residual": (
                    segment.augmented_mass_ledger.cumulative_residuals
                ),
                f"{label}_independent_mass_difference": (
                    segment.solver_independent_mass_difference
                ),
            }
        )
        for link_id in LINK_ORDER:
            arrays[f"{label}_density_{link_id}"] = segment.link_densities[link_id]
            arrays[f"{label}_flux_{link_id}"] = segment.network_result.link_fluxes[link_id]
        queue_areas = np.asarray(
            [np.trapezoid(queues[:, i], x=segment.times) for i in range(len(SOURCE_IDS))]
        )
        metrics[label] = {
            "density_min": float(
                min(np.min(segment.link_densities[key]) for key in LINK_ORDER)
            ),
            "density_max": float(
                max(np.max(segment.link_densities[key]) for key in LINK_ORDER)
            ),
            "queue_peak_by_source": {
                source: float(np.max(queues[:, i]))
                for i, source in enumerate(SOURCE_IDS)
            },
            "queue_terminal_by_source": {
                source: float(queues[-1, i]) for i, source in enumerate(SOURCE_IDS)
            },
            "queue_time_integral_by_source": {
                source: float(queue_areas[i]) for i, source in enumerate(SOURCE_IDS)
            },
            "queue_time_integral_total": float(np.sum(queue_areas)),
            "network_mass_terminal": float(segment.reconstructed_network_mass[-1]),
            "network_time_integral": float(
                np.trapezoid(segment.reconstructed_network_mass, x=segment.times)
            ),
            "attempted_arrivals_by_source": {
                source: float(np.dot(segment.arrival_rates[:, i, 0], dt))
                for i, source in enumerate(SOURCE_IDS)
            },
            "admitted_by_source": {
                source: float(np.dot(admitted[:, i], dt))
                for i, source in enumerate(SOURCE_IDS)
            },
            "discharged_by_sink": {
                sink: float(np.dot(discharge[:, i], dt))
                for i, sink in enumerate(SINK_IDS)
            },
            "augmented_step_residual_max_abs": float(
                np.max(np.abs(segment.augmented_mass_ledger.step_residuals))
            ),
            "augmented_cumulative_residual_max_abs": float(
                np.max(np.abs(segment.augmented_mass_ledger.cumulative_residuals))
            ),
            "independent_mass_difference_max_abs": float(
                np.max(np.abs(segment.solver_independent_mass_difference))
            ),
            "minimum_remaining_storage_by_link": {
                link_id: float(
                    np.min(
                        np.sum(
                            links[link_id].fd.jam_density
                            - segment.link_densities[link_id],
                            axis=1,
                        )
                        * links[link_id].dx
                    )
                )
                for link_id in LINK_ORDER
            },
        }
    with (directory / "trajectories.npz").open("xb") as handle:
        np.savez_compressed(handle, **arrays)
    return {
        "source_arrival_rates": dict(result.inputs.source_arrival_rates),
        "lane_counts": dict(result.inputs.lane_counts),
        "metrics": metrics,
        "budget": {
            "case_count": 1,
            "segment_count": 2,
            "network_steps": total_steps,
            "cell_updates": total_steps * sum(link.n_cells for link in network.links),
        },
    }


def run_worker(directory: Path) -> int:
    import numpy as np
    import scipy

    from cascade_pinn.mechanisms.m_core_recirculation_cut_pilot_v01 import (
        RecirculationCutCase,
        run_recirculation_cut_case,
    )

    case = RecirculationCutCase(
        **json.loads((directory / "case.json").read_text(encoding="utf-8"))
    )
    write_json(
        directory / "environment.json",
        {
            "host": platform.node(),
            "platform": platform.platform(),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "threads": {key: os.environ.get(key) for key in THREAD_ENVIRONMENT},
        },
    )
    print(json.dumps({"case": asdict(case), "status": "STARTED"}), flush=True)
    np.show_config()
    started = time.monotonic()
    try:
        retained = retain_result(run_recirculation_cut_case(case), directory)
        summary = {
            "status": "SUCCESS",
            "execution_scope": "DEVELOPMENT_PILOT",
            "wall_seconds": time.monotonic() - started,
            **retained,
        }
        exit_code = 0
    except Exception as exc:
        traceback.print_exc()
        summary = {
            "status": "FAILED",
            "execution_scope": "DEVELOPMENT_PILOT",
            "wall_seconds": time.monotonic() - started,
            "error_type": type(exc).__name__,
            "message": str(exc)[:512],
            "budget": {"case_attempts": 1, "completed_network_steps": None},
        }
        exit_code = 1
    write_json(directory / "summary.json", summary)
    print(json.dumps(summary, allow_nan=False), flush=True)
    return exit_code


def launch_case(directory: Path) -> dict:
    env = os.environ.copy()
    env.update(THREAD_ENVIRONMENT)
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    started = time.monotonic()
    with (directory / "stdout.log").open("xb") as stdout:
        with (directory / "stderr.log").open("xb") as stderr:
            process = subprocess.run(
                [
                    sys.executable,
                    "-s",
                    "-B",
                    str(Path(__file__).resolve()),
                    "--worker-directory",
                    str(directory),
                ],
                stdout=stdout,
                stderr=stderr,
                env=env,
                check=False,
            )
    receipt = {
        "case_id": directory.name,
        "exit_code": process.returncode,
        "process_wall_seconds": time.monotonic() - started,
    }
    write_json(directory / "process.json", receipt)
    summary_path = directory / "summary.json"
    receipt["status"] = (
        json.loads(summary_path.read_text(encoding="utf-8"))["status"]
        if summary_path.exists()
        else "NO_RESULT"
    )
    print(json.dumps(receipt), flush=True)
    return receipt


def launch_regression_sentinel(directory: Path) -> dict:
    """Run the established single-source worker for exact regression comparison."""
    env = os.environ.copy()
    env.update(THREAD_ENVIRONMENT)
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    worker = ROOT / "scripts" / "run_m_core_recirculation_fifo_pilot_v01.py"
    started = time.monotonic()
    with (directory / "stdout.log").open("xb") as stdout:
        with (directory / "stderr.log").open("xb") as stderr:
            process = subprocess.run(
                [
                    sys.executable,
                    "-s",
                    "-B",
                    str(worker),
                    "--worker-directory",
                    str(directory),
                ],
                stdout=stdout,
                stderr=stderr,
                env=env,
                check=False,
            )
    summary_path = directory / "summary.json"
    return {
        "case_id": directory.name,
        "exit_code": process.returncode,
        "process_wall_seconds": time.monotonic() - started,
        "status": (
            json.loads(summary_path.read_text(encoding="utf-8"))["status"]
            if summary_path.exists()
            else "NO_RESULT"
        ),
    }


def run_pilot(
    output_directory: Path,
    source_commit: str,
    single_source_reference_root: Path,
    *,
    max_workers: int = 2,
) -> int:
    if max_workers not in (1, 2):
        raise ValueError("max_workers must be 1 or 2")
    output_directory.mkdir(parents=True, exist_ok=False)
    plan = build_plan(source_commit)
    write_json(output_directory / "plan.json", plan)
    sentinel_root = output_directory / "regression_sentinels"
    sentinel_root.mkdir()
    sentinel_results = []
    for case in REGRESSION_SENTINELS:
        case_id = _sentinel_case_id(case)
        directory = sentinel_root / case_id
        directory.mkdir()
        write_json(directory / "case.json", case)
        receipt = launch_regression_sentinel(directory)
        comparison = compare_single_source_regression(
            directory, single_source_reference_root / case_id
        )
        sentinel_results.append({"receipt": receipt, "comparison": comparison})
        if receipt["status"] != "SUCCESS" or comparison["status"] != "MATCH":
            break
    regression_summary = {
        "status": (
            "MATCH"
            if len(sentinel_results) == len(REGRESSION_SENTINELS)
            and all(row["comparison"]["status"] == "MATCH" for row in sentinel_results)
            else "FAILED"
        ),
        "planned": len(REGRESSION_SENTINELS),
        "attempted": len(sentinel_results),
        "not_started": len(REGRESSION_SENTINELS) - len(sentinel_results),
        "cases": sentinel_results,
    }
    write_json(sentinel_root / "regression_summary.json", regression_summary)
    if regression_summary["status"] != "MATCH":
        write_json(
            output_directory / "run_summary.json",
            {
                "execution_scope": "DEVELOPMENT_PILOT",
                "max_workers": max_workers,
                "regression_status": "FAILED",
                "planned": len(plan["cases"]),
                "attempted": 0,
                "succeeded": 0,
                "failed": 0,
                "not_started": len(plan["cases"]),
                "receipts": [],
            },
        )
        return 1
    directories = []
    for item in plan["cases"]:
        directory = output_directory / item["case_id"]
        directory.mkdir()
        write_json(directory / "case.json", item["case"])
        directories.append(directory)

    receipts = [launch_case(directories[0])]
    if receipts[0]["status"] == "SUCCESS" and receipts[0]["exit_code"] == 0:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            receipts.extend(pool.map(launch_case, directories[1:]))
    succeeded = sum(row["status"] == "SUCCESS" and row["exit_code"] == 0 for row in receipts)
    summary = {
        "execution_scope": "DEVELOPMENT_PILOT",
        "max_workers": max_workers,
        "regression_status": "MATCH",
        "planned": len(directories),
        "attempted": len(receipts),
        "succeeded": succeeded,
        "failed": len(receipts) - succeeded,
        "not_started": len(directories) - len(receipts),
        "receipts": receipts,
    }
    write_json(output_directory / "run_summary.json", summary)
    print(json.dumps(summary), flush=True)
    return 0 if succeeded == len(directories) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--output-directory", type=Path)
    choice.add_argument("--worker-directory", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--source-commit")
    parser.add_argument("--single-source-reference-root", type=Path)
    parser.add_argument("--max-workers", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    os.environ.update(THREAD_ENVIRONMENT)
    if args.worker_directory:
        return run_worker(args.worker_directory.resolve())
    if not args.source_commit:
        parser.error("--source-commit is required for the server pilot")
    if args.single_source_reference_root is None:
        parser.error("--single-source-reference-root is required for the server pilot")
    return run_pilot(
        args.output_directory.resolve(),
        args.source_commit,
        args.single_source_reference_root.resolve(),
        max_workers=args.max_workers,
    )


if __name__ == "__main__":
    raise SystemExit(main())
