#!/usr/bin/env python3
"""Server-only finite-volume comparison for the fixed empty signalized link."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from datetime import datetime, timezone
from fractions import Fraction as Q
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.signalized_link_ctm import (  # noqa: E402
    ArmBudget, CTMParameters, run_grid,
)

ACK = "ACK_SERVER_ONLY_T1_SIGNALIZED_LINK_CTM_COMPARISON"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


def load_design(path: Path) -> tuple[dict, CTMParameters]:
    design = json.loads(path.read_text(encoding="utf-8"))
    link, signal = design["link"], design["signal"]
    expected = (Q(500), Q(125, 9), Q(25, 6), Q(3, 20), Q(0))
    if tuple(Q(link[k]) for k in ("length_m", "free_flow_speed_m_per_s",
                                  "backward_wave_speed_m_per_s", "jam_density_veh_per_m",
                                  "initial_vehicles")) != expected:
        raise ValueError("the fixed empty-link physics changed")
    if (Q(design["horizon_seconds"]) != 5400 or Q(design["demand_capacity_fraction"]) != Q(3, 8)
            or design["unadmitted_demand"] != "DISCARDED_NO_EXTERNAL_QUEUE_OR_READMISSION"
            or Q(signal["cycle_seconds"]) != 60
            or list(map(Q, signal["permitted_interval_seconds"])) != [0, 26]
            or list(map(Q, signal["phase_durations_seconds"])) != [26, 3, 1, 26, 3, 1]
            or list(map(Q, signal["movement_service_factors"])) != [1, 0, 0, 0, 0, 0]
            or Q(signal["initial_cycle_offset_seconds"]) != 0
            or [a["arm_id"] for a in design["arms"]] != ["NO_EVENT", "EVENT_RECOVERY"]):
        raise ValueError("the fixed horizon, demand or signal changed")
    event = design["arms"][1]
    if (Q(design["arms"][0]["supply_factor"]) != 1
            or tuple(Q(event[k]) for k in ("onset_seconds", "low_supply_end_seconds",
                                          "recovery_end_seconds", "low_supply_factor"))
            != (Q(1200), Q(2100), Q(2700), Q(1, 4))
            or event["event_location"] != "DOWNSTREAM_SIGNAL_SERVICE_BOUNDARY"
            or event["recovery"] != "LINEAR"):
        raise ValueError("the fixed service reduction/recovery changed")
    if [(g["grid_id"], Q(g["dx_m"]), Q(g["dt_s"])) for g in design["grids"]] != [
        ("CTM_25M_1S", Q(25), Q(1)), ("CTM_12_5M_0_5S", Q(25, 2), Q(1, 2)),
        ("CTM_6_25M_0_25S", Q(25, 4), Q(1, 4))]:
        raise ValueError("the three fixed-CFL grids changed")
    if design["budget"] != {
        "arm_count": 2, "grids_per_arm": 3, "threads": 1,
        "maximum_wall_seconds_per_arm": 60, "maximum_peak_rss_mib": 512,
        "maximum_independent_readout_wall_seconds": 60,
        "planned_total_cell_updates": 4536000,
    }:
        raise ValueError("the shared three-grid arm budget changed")
    if (Q(design["readout"]["public_sample_spacing_seconds"]) != 10
            or list(map(Q, design["readout"]["additional_density_snapshot_times_seconds"]))
            != [50, 54, 58] or Q(design["numerics"]["physical_tolerance"]) != Q(1, 10**10)):
        raise ValueError("the fixed snapshots or physical reporting tolerance changed")
    capacity = Q(25, 52)
    return design, CTMParameters(float(expected[0]), float(expected[1]), float(expected[2]),
                                 float(expected[3]), float(capacity), float(capacity * Q(3, 8)))


def write(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def environment() -> dict:
    return {
        "hostname": platform.node(), "machine": platform.machine(),
        "kernel_release": platform.release(), "python_executable": sys.executable,
        "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "thread_environment": {k: os.environ.get(k) for k in THREAD_KEYS},
        "t1_reference_allocation_id": os.environ["T1_REFERENCE_ALLOCATION_ID"],
        "pid": os.getpid(), "ppid": os.getppid(),
    }


def run(config: Path, output: Path, source_commit: str, ack: str,
        origin_run_dir: Path, geometry_run_dir: Path, source_field_run_dir: Path,
        coverage_readout_dir: Path) -> int:
    if (platform.system() != "Linux" or ack != ACK
            or not os.environ.get("T1_REFERENCE_ALLOCATION_ID")):
        raise RuntimeError("density evolution requires the declared server allocation")
    # resource is Linux-specific; rejection above precedes any real design or evidence read.
    import resource
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_m_core_host_roster_v01 import _process_evidence

    design, parameters = load_design(config)
    output.mkdir(parents=True, exist_ok=False)
    horizon = float(Q(design["horizon_seconds"]))
    snapshots = np.asarray(sorted(set(range(0, int(horizon) + 1, 10)) | {50, 54, 58}), dtype=np.float64)
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    arm_records = {arm["arm_id"]: {"grid_results": [], "complete": False, "status": "NOT_RUN"}
                   for arm in design["arms"]}
    failed = False
    with (output / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        for arm in design["arms"]:
            arm_id = arm["arm_id"]
            budget = ArmBudget(60.0, 512.0, peak)
            grid_records = []
            arm_records[arm_id] = {"grid_results": grid_records, "complete": False, "status": "STARTED"}
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} started shared budget\n")
            for grid in design["grids"]:
                result = run_grid(parameters, arm_id, float(Q(grid["dx_m"])), float(Q(grid["dt_s"])),
                                  horizon, snapshots, budget, float(Q(design["numerics"]["physical_tolerance"])))
                filename = f"{arm_id}_{grid['grid_id']}.npz"
                # Serialize the actual completed prefix, including a failed terminal state.
                np.savez_compressed(output / filename, **result.arrays)
                record = {
                    "grid_id": grid["grid_id"], "dx_m": grid["dx_m"], "dt_s": grid["dt_s"],
                    "cell_count": int(result.arrays["cell_center_m"].size),
                    "step_count": int(result.arrays["step_time_start_s"].size),
                    "complete": result.complete, "status": result.status, "error": result.error,
                    "npz_filename": filename, "physical_checks": result.physical_checks,
                    "diagnostics": result.diagnostics,
                    "completed_until_s": float(result.arrays["time_s"][-1]),
                    "budget": {"shared_arm_elapsed_seconds": budget.elapsed_seconds,
                               "process_peak_rss_kib": peak()},
                }
                grid_records.append(record)
                try:
                    budget.check()
                except Exception as exc:
                    record["complete"] = False
                    record["status"] = "STOPPED"
                    record["error"] = record["error"] or f"{type(exc).__name__}: {exc}"
                failed = not record["complete"]
                log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} {grid['grid_id']} {record['status']}\n")
                if failed:
                    break
            arm_records[arm_id].update({
                "complete": not failed and len(grid_records) == 3,
                "status": "STOPPED" if failed else "EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT",
                "unexecuted_grid_ids": [g["grid_id"] for g in design["grids"][len(grid_records):]],
                "shared_arm_elapsed_seconds": budget.elapsed_seconds,
                "process_peak_rss_kib": peak(),
            })
            if failed:
                break
        summary = {
            "scope": design["scope"], "source_commit": source_commit, "config_path": str(config),
            "scientific_status": "CTM_EVOLUTION_UNRESOLVED" if failed else "CTM_EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT",
            "environment": environment(), "arms": arm_records,
            "reference_paths": {"origin_run_dir": str(origin_run_dir), "geometry_run_dir": str(geometry_run_dir),
                                "source_field_run_dir": str(source_field_run_dir),
                                "coverage_readout_dir": str(coverage_readout_dir)},
            "independent_comparison_completed": False, "convergence_established": False,
            "old_five_link_results_changed": False,
        }
        simulation_summary = output / "simulation-summary.json"
        write(simulation_summary, summary)
        independent, independent_exit, same_allocation = None, None, False
        input_files_unchanged = None
        if not failed:
            inputs = {"comparison_design": config, "simulation_summary": simulation_summary,
                      "continuous_boundary_evidence": origin_run_dir / "boundary-evidence.json",
                      "continuous_boundary_summary": origin_run_dir / "run-summary.json",
                      "source_field_completion": coverage_readout_dir / "host-completion.json",
                      "source_field_independent_readout": coverage_readout_dir / "independent-readout.json",
                      "source_field_independent_summary": coverage_readout_dir / "independent-summary.json"}
            inputs.update({arm_id + "_" + record["grid_id"]: output / record["npz_filename"]
                           for arm_id, arm in arm_records.items() for record in arm["grid_results"]})
            try:
                process = _process_evidence(
                    arguments=[sys.executable, str(ROOT / "scripts/analyze_t1_signalized_link_ctm_comparison.py"),
                               "--run-dir", str(output), "--config", str(config),
                               "--origin-run-dir", str(origin_run_dir),
                               "--coverage-readout-dir", str(coverage_readout_dir)],
                    cwd=ROOT, environment=dict(os.environ), evidence_root=output,
                    stdout_path=output / "independent-stdout.log", stderr_path=output / "independent-stderr.log",
                    metadata_path=output / "independent-process.json",
                    process_role="T1_FIXED_INPUT_SIGNALIZED_LINK_CTM_INDEPENDENT_READOUT",
                    input_paths=inputs,
                    input_root=Path(os.path.commonpath([str(path.parent.resolve()) for path in inputs.values()])),
                    output_paths={"readout": output / "independent-readout.json",
                                  "summary": output / "independent-summary.json"},
                )
                independent_exit = process["exit_code"]
                input_files_unchanged = process["input_state_before"] == process["input_state_after"]
                if (output / "independent-summary.json").is_file():
                    independent = json.loads((output / "independent-summary.json").read_text(encoding="utf-8"))
                    observed = independent["environment"]
                    expected = environment()
                    same_allocation = (
                        observed["analysis_allocation_id"] == expected["t1_reference_allocation_id"]
                        and observed["ppid"] == os.getpid()
                        and all(observed[key] == expected[key] for key in (
                            "hostname", "machine", "kernel_release", "python_executable", "python",
                            "numpy", "numpy_module_file", "cpu_affinity", "thread_environment")))
                failed = (independent_exit != 0 or not same_allocation or not input_files_unchanged
                          or independent is None or not independent["all_six_cells_analyzed"])
            except Exception as exc:
                failed = True
                summary["independent_process_error"] = {"type": type(exc).__name__, "message": str(exc)}
        summary.update({
            "independent_actual_exit_code": independent_exit,
            "independent_runtime_and_parent_allocation_match": same_allocation,
            "independent_input_files_unchanged": input_files_unchanged,
            "independent_readout": independent,
            "independent_comparison_completed": not failed and independent is not None,
            "scientific_status": "CTM_EVOLUTION_OR_READOUT_UNRESOLVED" if failed
                else independent["scientific_status"],
            "all_physical_checks_passed": independent["all_physical_checks_passed"] if independent is not None else False,
            "first_red_front_grid_trend_passed": independent["first_red_front_grid_trend_passed"] if independent is not None else False,
        })
        write(output / "run-summary.json", summary)
        log.write(f"{datetime.now(timezone.utc).isoformat()} independent_readout_finished "
                  f"status={summary['scientific_status']}\n")
    return 2 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("config", "output-dir", "origin-run-dir", "geometry-run-dir",
                 "source-field-run-dir", "coverage-readout-dir"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    args = parser.parse_args()
    return run(args.config, args.output_dir, args.source_commit, args.server_execution_ack,
               args.origin_run_dir, args.geometry_run_dir, args.source_field_run_dir, args.coverage_readout_dir)


if __name__ == "__main__":
    raise SystemExit(main())
