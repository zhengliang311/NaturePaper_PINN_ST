"""Run the preselected recirculation/partial-FIFO cascade pilot on a server."""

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
TOPOLOGY_IDS = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
RESTRICTION_STRUCTURE_IDS = (
    "PF0_CROSS_FIFO_NONE",
    "PF1_NESTED_TWO_STRIP",
    "PF2_ACTIVE_PAIR_FULL_FIFO",
)
EVENT_DOSES = (0.0, 0.8)


def write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def build_plan(source_commit: str) -> dict:
    cases = []
    for grid in ("G2", "G3"):
        refinement = 2 ** int(grid[1:])
        for topology_id in TOPOLOGY_IDS:
            for structure_id in RESTRICTION_STRUCTURE_IDS:
                short_structure_id = structure_id.split("_", maxsplit=1)[0]
                for epsilon in EVENT_DOSES:
                    cases.append(
                        {
                            "case_id": (
                                f"{grid}_{topology_id}_{short_structure_id}_"
                                f"E{int(epsilon * 1000):04d}"
                            ),
                            "case": {
                                "solver_grid_id": grid,
                                "topology_id": topology_id,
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
        "topology_ids": list(TOPOLOGY_IDS),
        "restriction_structure_ids": list(RESTRICTION_STRUCTURE_IDS),
        "event_doses": list(EVENT_DOSES),
        "budget": {
            "case_count": len(cases),
            "network_steps": sum(item["budget"]["network_steps"] for item in cases),
            "cell_updates": sum(item["budget"]["cell_updates"] for item in cases),
        },
        "cases": cases,
    }


def retain_result(result: object, directory: Path) -> dict:
    """Keep complete trajectories on the compute host and return small diagnostics."""
    import numpy as np

    from cascade_pinn.mechanisms.m_core_recirculation_fifo_pilot_v01 import LINK_ORDER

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
                f"{label}_augmented_step_residual": (
                    segment.augmented_mass_ledger.step_residuals
                ),
                f"{label}_augmented_cumulative_residual": (
                    segment.augmented_mass_ledger.cumulative_residuals
                ),
                f"{label}_independent_mass_difference": (
                    segment.solver_independent_mass_difference
                ),
            }
        )
        for link_id in LINK_ORDER:
            arrays[f"{label}_flux_{link_id}"] = segment.network_result.link_fluxes[link_id]
        metrics[label] = {
            "density_min": float(density.min()),
            "density_max": float(density.max()),
            "queue_peak": float(queue.max()),
            "queue_terminal": float(queue[-1]),
            "queue_time_integral": float(np.trapezoid(queue, x=segment.times)),
            "network_mass_terminal": float(segment.reconstructed_network_mass[-1]),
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
                        np.sum(
                            link.fd.jam_density - segment.link_densities[link.link_id],
                            axis=1,
                        )
                        * link.dx
                    )
                )
                for link in network.links
            },
        }
    with (directory / "trajectories.npz").open("xb") as handle:
        np.savez_compressed(handle, **arrays)
    return {
        "source_arrival_rate": result.inputs.source_arrival_rate,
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

    from cascade_pinn.mechanisms.m_core_recirculation_fifo_pilot_v01 import (
        RecirculationFIFOCascadeCase,
        run_recirculation_fifo_case,
    )

    case = RecirculationFIFOCascadeCase(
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
        result = run_recirculation_fifo_case(case)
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


def run_pilot(output_directory: Path, source_commit: str, *, max_workers: int = 2) -> int:
    if max_workers not in (1, 2):
        raise ValueError("max_workers must be 1 or 2")
    output_directory.mkdir(parents=True, exist_ok=False)
    plan = build_plan(source_commit)
    write_json(output_directory / "plan.json", plan)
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
    parser.add_argument("--max-workers", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    os.environ.update(THREAD_ENVIRONMENT)
    if args.worker_directory:
        return run_worker(args.worker_directory.resolve())
    if not args.source_commit:
        parser.error("--source-commit is required for the server pilot")
    return run_pilot(
        args.output_directory.resolve(),
        args.source_commit,
        max_workers=args.max_workers,
    )


if __name__ == "__main__":
    raise SystemExit(main())
