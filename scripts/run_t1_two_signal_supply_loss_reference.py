#!/usr/bin/env python3
"""Server-only exact serial reference and independent three-grid Godunov evolution."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.continuous_signal_link import TriangularLink
from cascade_pinn.physics.serial_signal_reference import (
    RateProfile, RateSegment, SerialBudget, SerialDesign, constant_profile,
    periodic_permission, serial_boundary_record, solve_serial_reference,
)
from cascade_pinn.physics.serial_signal_ctm import SerialArmBudget, SerialParameters, run_grid

ACK = "ACK_SERVER_ONLY_T1_TWO_SIGNAL_INTERNAL_SUPPLY_LOSS"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


def load_design(path):
    """Prepare exact prescribed profiles; do not solve or evolve any traffic."""
    design = json.loads(path.read_text(encoding="utf-8"))
    fd = design["fundamental_diagram"]
    v, w, jam, capacity = (Q(fd[key]) for key in ("free_flow_speed_m_per_s", "backward_wave_speed_m_per_s",
                                               "jam_density_veh_per_m", "capacity_veh_per_s"))
    lengths = tuple(Q(link["length_m"]) for link in design["computational_links"])
    horizon, demand = Q(design["horizon_seconds"]), Q(design["source"]["demand_veh_per_s"])
    signals = design["signals"]
    if (lengths != (Q(250), Q(250), Q(125), Q(125))
            or (v, w, jam, capacity, demand, horizon) != (Q(125, 9), Q(25, 6), Q(3, 20), Q(25, 52), Q(75, 416), Q(5400))
            or Q(signals["cycle_seconds"]) != 60 or list(map(Q, signals["permitted_local_interval_seconds"])) != [0, 26]
            or [(node["node_id"], node["type"], Q(node.get("offset_seconds", 0))) for node in design["nodes"]]
            != [("J1", "SIGNAL", Q(0)), ("J2", "SIGNAL", Q(18)), ("I_INTERNAL", "INTERNAL_POINT_CAPACITY", Q(0))]
            or design["initial_state"] != "EMPTY_ALL_COMPUTATIONAL_LINKS"
            or design["source"]["unadmitted_demand"] != "DISCARDED_NO_EXTERNAL_QUEUE_OR_READMISSION"
            or Q(design["sink"]["supply_capacity_fraction"]) != 1):
        raise ValueError("the fixed four-segment geometry, demand, signal permission or point-loss location changed")
    expected_grids = [("CTM_25M_1S", Q(25), Q(1)), ("CTM_12_5M_0_5S", Q(25, 2), Q(1, 2)),
                      ("CTM_6_25M_0_25S", Q(25, 4), Q(1, 4))]
    if ([(grid["grid_id"], Q(grid["dx_m"]), Q(grid["dt_s"])) for grid in design["grids"]] != expected_grids
            or [arm["arm_id"] for arm in design["arms"]] != ["NO_EVENT", "EVENT_INTERNAL_CLOSURE"]
            or Q(design["arms"][0]["internal_capacity_fraction"]) != 1
            or [(Q(stage["start_s"]), Q(stage["end_s"]), Q(stage["capacity_fraction"]))
                for stage in design["arms"][1]["capacity_stages"]]
            != [(Q(0), Q(1200), Q(1)), (Q(1200), Q(2100), Q(0)),
                (Q(2100), Q(2400), Q(1, 4)), (Q(2400), Q(5400), Q(1))]):
        raise ValueError("the three fixed grids or the prescribed internal-capacity stages changed")
    budget = design["budget"]
    if (budget["maximum_wall_seconds_per_arm_reference_and_all_three_ctm_grids_shared"] != 60
            or budget["maximum_reference_segments_and_root_events_per_arm"] != 20000
            or budget["maximum_peak_rss_mib"] != 512
            or Q(design["readout"]["density_snapshot_spacing_seconds"]) != 10
            or Q(design["numerics"]["physical_tolerance"]) != Q(1, 10**10)):
        raise ValueError("the shared reference/three-grid budget, snapshots or fixed tolerance changed")
    links = tuple(TriangularLink(length, v, w, jam) for length in lengths)
    signal_profiles = tuple(periodic_permission(horizon, capacity, Q(signals["cycle_seconds"]),
                                              Q(signals["permitted_local_interval_seconds"][1]),
                                              Q(node["offset_seconds"])) for node in design["nodes"][:2])
    references = {}
    for arm in design["arms"]:
        point_profile = (constant_profile(horizon, capacity) if arm["arm_id"] == "NO_EVENT" else
                         RateProfile(tuple(RateSegment(Q(stage["start_s"]), Q(stage["end_s"]),
                                                       capacity * Q(stage["capacity_fraction"]))
                                           for stage in arm["capacity_stages"])))
        references[arm["arm_id"]] = SerialDesign(links, (constant_profile(horizon, demand), *signal_profiles,
                                                        point_profile, constant_profile(horizon, capacity)), horizon)
    parameters = SerialParameters(tuple(map(float, lengths)), float(v), float(w), float(jam), float(capacity), float(demand))
    return design, parameters, references


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def environment():
    return {"hostname": platform.node(), "machine": platform.machine(), "kernel_release": platform.release(),
            "python_executable": sys.executable, "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
            "t1_reference_allocation_id": os.environ["T1_REFERENCE_ALLOCATION_ID"],
            "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS}}


def run(config_path, output, source_commit, ack):
    if (platform.system() != "Linux" or ack != ACK or not os.environ.get("T1_REFERENCE_ALLOCATION_ID")):
        raise RuntimeError("serial reference and traffic evolution require the declared server allocation")
    import resource
    design, parameters, references = load_design(config_path)
    output.mkdir(parents=True, exist_ok=False)
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    snapshots = np.arange(0, float(Q(design["horizon_seconds"])) + 1, 10)
    records = {arm["arm_id"]: {"status": "NOT_RUN", "complete": False, "grid_results": []} for arm in design["arms"]}
    reference_records, failure = {}, None
    with (output / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        for arm in design["arms"]:
            arm_id = arm["arm_id"]
            exact_budget = SerialBudget(20000, 60., 512., peak)
            ctm_budget = SerialArmBudget(60., 512., peak, started=exact_budget.started)
            records[arm_id]["status"] = "STARTED"
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} reference plus three CTM shared budget started\n")
            try:
                solution = solve_serial_reference(references[arm_id], exact_budget)
                reference_records[arm_id] = serial_boundary_record(solution)
                write_new(output / f"{arm_id}_reference-boundaries.json", reference_records[arm_id])
                records[arm_id]["reference"] = {key: reference_records[arm_id][key] for key in (
                    "status", "error", "completed_until_s", "analytic_event_count", "elapsed_seconds")}
                if solution.status != "SERIAL_BOUNDARIES_CLOSED":
                    raise RuntimeError("continuous serial reference remained unresolved: " + str(solution.error))
                ctm_budget.check()
                for grid in design["grids"]:
                    result = run_grid(parameters, arm_id, float(Q(grid["dx_m"])), float(Q(grid["dt_s"])),
                                      float(Q(design["horizon_seconds"])), snapshots, ctm_budget,
                                      float(Q(design["numerics"]["physical_tolerance"])))
                    filename = f"{arm_id}_{grid['grid_id']}.npz"
                    np.savez_compressed(output / filename, **result.arrays)
                    row = {"grid_id": grid["grid_id"], "dx_m": grid["dx_m"], "dt_s": grid["dt_s"],
                           "npz_filename": filename, "complete": result.complete, "status": result.status, "error": result.error,
                           "step_count": int(len(result.arrays["step_time_start_s"])),
                           "cell_count": int(result.arrays["step_density_veh_per_m"].shape[1]),
                           "step_density_bytes": int(result.arrays["step_density_veh_per_m"].nbytes),
                           "physical_checks": result.physical_checks, "diagnostics": result.diagnostics,
                           "completed_until_s": float(result.arrays["time_s"][-1]),
                           "shared_arm_elapsed_seconds": ctm_budget.elapsed_seconds,
                           "process_peak_rss_mib": peak() / 1024}
                    records[arm_id]["grid_results"].append(row)
                    log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} {grid['grid_id']} {result.status}\n")
                    if not result.complete:
                        raise RuntimeError("serial CTM prefix stopped: " + str(result.error))
                    ctm_budget.check()
                records[arm_id].update({"complete": True, "status": "EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT"})
            except Exception as exc:
                failure = {"arm_id": arm_id, "type": type(exc).__name__, "message": str(exc)}
                records[arm_id]["status"] = "STOPPED"
            records[arm_id]["shared_arm_elapsed_seconds"] = ctm_budget.elapsed_seconds
            records[arm_id]["process_peak_rss_mib"] = peak() / 1024
            if failure is not None:
                break
        write_new(output / "reference-boundaries.json", {"scope": design["scope"], "source_commit": source_commit,
                    "node_ids": ["SOURCE", "J1", "J2", "I_INTERNAL", "SINK"],
                    "computational_link_ids": ["A", "B", "C_UP", "C_DOWN"], "arms": reference_records})
        summary = {"scope": design["scope"], "source_commit": source_commit, "config_path": str(config_path),
                   "environment": environment(), "arms": records, "error": failure,
                   "scientific_status": "EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT" if failure is None else "SERIAL_REFERENCE_OR_CTM_UNRESOLVED",
                   "independent_comparison_completed": False, "full_t1_or_gp2_validated": False,
                   "evidence_scope": {"density_recording": "EVERY_ACTUALLY_COMPUTED_STEP_IN_RECORDED_GRID_PREFIXES",
                                      "full_internal_flux_independently_verified": False}}
        write_new(output / "simulation-summary.json", summary)
        log.write(f"{datetime.now(timezone.utc).isoformat()} construction finished {summary['scientific_status']}\n")
    print(json.dumps({"scientific_status": summary["scientific_status"], "error": failure}))
    return 0 if failure is None else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    args = parser.parse_args()
    return run(args.config, args.output_dir, args.source_commit, args.server_execution_ack)


if __name__ == "__main__":
    raise SystemExit(main())
