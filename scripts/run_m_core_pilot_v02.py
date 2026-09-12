"""Run preselected road-traffic development comparisons on a compute server."""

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


def write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def pilot_plan(source_commit: str, comparison: str = "COMMON_DEMAND_FREE") -> dict:
    if comparison not in (
        "COMMON_DEMAND_FREE",
        "MATCHED_UTILIZATION_STEADY",
        "MATCHED_UTILIZATION_DOSE",
        "MATCHED_UTILIZATION_LONG_RECOVERY",
    ):
        raise ValueError("unknown pilot comparison")
    matched = comparison != "COMMON_DEMAND_FREE"
    dose_study = comparison == "MATCHED_UTILIZATION_DOSE"
    long_recovery = comparison == "MATCHED_UTILIZATION_LONG_RECOVERY"
    if long_recovery:
        grids, doses = ("G2", "G3"), (0.0, 0.25, 0.5, 0.8)
    else:
        grids = (
            ("G1", "G2", "G3") if dose_study else (("G1", "G2") if matched else ("G0", "G1", "G2"))
        )
        doses = (0.0, 0.18, 0.25, 0.5) if dose_study else (0.0, 0.5)
    cases = []
    for grid in grids:
        for topology in ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON"):
            for epsilon in doses:
                cases.append(
                    {
                        "case_id": f"{grid}_{topology}_E{int(epsilon * 1000):04d}",
                        "case": {
                            "solver_grid_id": grid,
                            "topology_id": topology,
                            "epsilon": epsilon,
                            "operating_point_id": "U_ON_0_800_DEMAND",
                            "event_location_id": "PRIMARY_EXIT",
                            "recovery_id": "LONG_LINEAR" if long_recovery else "SHORT_LINEAR",
                        },
                    }
                )
                if matched:
                    cases[-1]["case"]["comparison_id"] = comparison
    return {
        "execution_scope": "DEVELOPMENT_PILOT",
        "source_commit": source_commit,
        "comparison_id": comparison,
        "created_utc": datetime.now(UTC).isoformat(),
        "formal_experiment_count": 0,
        "base_state": "ANALYTIC_FREE_STEADY" if matched else "FREE",
        "source_arrival_by_topology": {
            "MATCHED_RETURN_OFF": 0.4 if matched else 0.2,
            "MATCHED_RETURN_ON": 0.2,
        },
        "restriction_structure": "PF0_CROSS_FIFO_NONE",
        "pre_event_interval": [0.0, 2.0],
        "analysis_interval": [2.0, 10.0],
        "primary_response": "H4 normalized density, upstream support, L2",
        "common_support_response": "H4 normalized density, all road cells, L2",
        "input_norm": "H4 physical movement capacity loss, L2",
        "budget": {
            "case_count": len(cases),
            "network_steps": sum(
                100 * 2 ** int(item["case"]["solver_grid_id"][1:]) for item in cases
            ),
            "cell_updates": sum(
                2000 * 4 ** int(item["case"]["solver_grid_id"][1:]) for item in cases
            ),
        },
        "cases": cases,
    }


def retain_result(result: object, directory: Path) -> dict:
    """Persist arrays on the compute host and return compact physical diagnostics."""
    import numpy as np

    from cascade_pinn.mechanisms.m_core_v02_output_coordinates import LINK_ORDER

    arrays = {}
    metrics = {}
    network = result.inputs.network
    total_steps = 0
    for label, segment in (("pre", result.pre_event), ("analysis", result.analysis)):
        density = np.stack([segment.link_densities[key] for key in LINK_ORDER], axis=1)
        queue = segment.queues[:, 0, 0]
        admitted = segment.admitted_rates[:, 0, 0]
        discharge = segment.sink_discharge_rates[:, :, 0]
        dt = np.diff(segment.times)
        total_steps += len(dt)
        arrays.update(
            {
                f"{label}_times": segment.times,
                f"{label}_density": density,
                f"{label}_queue": queue,
                f"{label}_network_mass": segment.reconstructed_network_mass,
                f"{label}_admitted": admitted,
                f"{label}_sink_discharge": discharge,
                f"{label}_arrival": segment.arrival_rates[:, 0, 0],
                f"{label}_available": segment.step_start_available_rates[:, 0, 0],
                f"{label}_augmented_step_residual": segment.augmented_mass_ledger.step_residuals,
                f"{label}_augmented_cumulative_residual": (
                    segment.augmented_mass_ledger.cumulative_residuals
                ),
                f"{label}_independent_mass_difference": segment.solver_independent_mass_difference,
            }
        )
        for link in LINK_ORDER:
            arrays[f"{label}_flux_{link}"] = segment.network_result.link_fluxes[link]
        metrics[label] = {
            "density_min": float(density.min()),
            "density_max": float(density.max()),
            "queue_peak": float(queue.max()),
            "queue_terminal": float(queue[-1]),
            "queue_time_integral": float(np.trapezoid(queue, x=segment.times)),
            "network_time_integral": float(
                np.trapezoid(segment.reconstructed_network_mass, x=segment.times)
            ),
            "attempted_arrivals": float(np.sum(segment.arrival_rates[:, 0, 0] * dt)),
            "admitted": float(np.sum(admitted * dt)),
            "discharged": float(np.sum(discharge * dt[:, None])),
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
                link.link_id: float(
                    np.min(
                        np.sum(link.fd.jam_density - segment.link_densities[link.link_id], axis=1)
                        * link.dx
                    )
                )
                for link in network.links
            },
        }
    with (directory / "trajectories.npz").open("xb") as handle:
        np.savez_compressed(handle, **arrays)
    return {
        "actual_source_arrival_rate": result.inputs.source_arrival_rate,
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

    from cascade_pinn.mechanisms.m_core_pilot_v02 import PilotCase, run_pilot_case

    case = PilotCase(**json.loads((directory / "case.json").read_text(encoding="utf-8")))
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
        result = run_pilot_case(case)
        retained = retain_result(result, directory)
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


def run_pilot(
    output_directory: Path, source_commit: str, comparison: str = "COMMON_DEMAND_FREE"
) -> int:
    output_directory.mkdir(parents=True, exist_ok=False)
    plan = pilot_plan(source_commit, comparison)
    write_json(output_directory / "plan.json", plan)
    directories = []
    for item in plan["cases"]:
        directory = output_directory / item["case_id"]
        directory.mkdir()
        write_json(directory / "case.json", item["case"])
        directories.append(directory)
    # Measure the first case before placing the remaining work on two CPU workers.
    receipts = [launch_case(directories[0])]
    if receipts[0]["status"] == "SUCCESS" and receipts[0]["exit_code"] == 0:
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts.extend(pool.map(launch_case, directories[1:]))
    succeeded = sum(row["status"] == "SUCCESS" and row["exit_code"] == 0 for row in receipts)
    summary = {
        "execution_scope": "DEVELOPMENT_PILOT",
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
    choice.add_argument("--worker-directory", type=Path)
    parser.add_argument("--source-commit")
    parser.add_argument(
        "--comparison",
        choices=(
            "COMMON_DEMAND_FREE",
            "MATCHED_UTILIZATION_STEADY",
            "MATCHED_UTILIZATION_DOSE",
            "MATCHED_UTILIZATION_LONG_RECOVERY",
        ),
        default="COMMON_DEMAND_FREE",
    )
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    os.environ.update(THREAD_ENVIRONMENT)
    if args.worker_directory:
        return run_worker(args.worker_directory.resolve())
    if not args.source_commit:
        parser.error("--source-commit is required for the server pilot")
    return run_pilot(args.output_directory.resolve(), args.source_commit, args.comparison)


if __name__ == "__main__":
    raise SystemExit(main())
