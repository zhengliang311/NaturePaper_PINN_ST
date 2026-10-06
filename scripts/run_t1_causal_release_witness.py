#!/usr/bin/env python3
"""Server-only single release history; construction is not a witness verdict."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.serial_signal_reference import (
    RateProfile, RateSegment, SerialBudget, SerialDesign, serial_boundary_record,
    solve_serial_reference, UnresolvedSerialReference,
)
from cascade_pinn.physics.serial_signal_ctm import SerialArmBudget, run_grid
from run_t1_two_signal_supply_loss_reference import ACK, environment, load_design, write_new


def prepare_design(config):
    """Truncate original prescribed profiles without solving or changing physics."""
    budget, arm, grid = config["budget"], config["arm"], config["grid"]
    if (config["scope"] != "T1_CAUSAL_RELEASE_WITNESS_DEVELOPMENT_ONLY"
            or Q(config["horizon_seconds"]) != 1500 or arm["arm_id"] != "CLEAR_AT_1424"
            or [(Q(stage["start_s"]), Q(stage["end_s"]), Q(stage["capacity_fraction"]))
                for stage in arm["capacity_stages"]] != [
                    (Q(0), Q(1200), Q(1)), (Q(1200), Q(1424), Q(0)), (Q(1424), Q(1500), Q(1))]
            or (grid["grid_id"], Q(grid["dx_m"]), Q(grid["dt_s"])) != ("CTM_FINE", Q(25, 4), Q(1, 4))
            or budget["threads"] != 1 or budget["maximum_exact_wall_seconds"] != 15
            or budget["maximum_reference_segments_and_root_events"] != 20000
            or budget["maximum_ctm_wall_seconds"] != 30
            or budget["maximum_construction_wall_seconds_total"] != 60
            or budget["maximum_peak_rss_mib"] != 512
            or config["origin"]["resolve_again"] or config["origin"]["repeat_completed_physical_readout"]):
        raise ValueError("fixed release history, horizon, fine grid or budget changed")
    base, parameters, references = load_design(ROOT / config["base_design_path"])
    original = references[config["origin"]["arm_id"]]
    horizon = Q(config["horizon_seconds"])
    caps = [RateProfile(tuple(RateSegment(segment.start, min(segment.end, horizon), segment.rate)
                             for segment in profile.segments if segment.start < horizon))
            for profile in original.node_caps]
    caps[3] = RateProfile(tuple(RateSegment(Q(stage["start_s"]), Q(stage["end_s"]),
        original.links[0].capacity * Q(stage["capacity_fraction"])) for stage in arm["capacity_stages"]))
    design = SerialDesign(original.links, tuple(caps), horizon, original.signal_nodes)
    return base, parameters, design


def read_baseline_metadata(input_dir, config):
    """Only original completion metadata is read; no old curves or arrays."""
    origin = config["origin"]
    if input_dir.resolve() != Path(origin["run_dir"]).resolve():
        raise ValueError("baseline directory differs from the fixed original run")
    summary = json.loads((input_dir / "traffic-results/simulation-summary.json").read_text(encoding="utf-8"))
    receipt = json.loads((input_dir / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
    if (summary["source_commit"] != origin["source_commit"] or receipt["source_commit"] != origin["source_commit"]
            or summary["error"] is not None or receipt["error"] is not None
            or not summary["arms"][origin["arm_id"]]["complete"]
            or not receipt["all_independent_physical_checks_passed"] or not receipt["all_requested_cells_analyzed"]):
        raise ValueError("original baseline lacks its recorded construction and independent completion")
    return {"source_commit": origin["source_commit"], "arm_id": origin["arm_id"],
            "original_physical_readout_repeated": False, "original_traffic_solution_repeated": False}


def grid_record(result, config, budget, peak):
    grid = config["grid"]
    return {"grid_id": grid["grid_id"], "dx_m": grid["dx_m"], "dt_s": grid["dt_s"],
            "npz_filename": "CLEAR_AT_1424_CTM_FINE.npz", "complete": result.complete,
            "status": result.status, "error": result.error,
            "step_count": int(len(result.arrays["step_time_start_s"])),
            "cell_count": int(result.arrays["step_density_veh_per_m"].shape[1]),
            "step_density_bytes": int(result.arrays["step_density_veh_per_m"].nbytes),
            "physical_checks": result.physical_checks, "diagnostics": result.diagnostics,
            "completed_until_s": float(result.arrays["time_s"][-1]),
            "elapsed_seconds": budget.elapsed_seconds, "process_peak_rss_mib": peak() / 1024}


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or not os.environ.get("T1_REFERENCE_ALLOCATION_ID")):
        raise RuntimeError("causal release construction requires the declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    base, parameters, design = prepare_design(config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started = monotonic()
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    arm_id = config["arm"]["arm_id"]
    arm = {"status": "STARTED", "complete": False, "grid_results": []}
    reference, baseline, error = None, None, None
    exact_count, ctm_count = 0, 0

    def guard(_signum=None, _frame=None):
        if monotonic() - started > 60 or peak() > 512 * 1024:
            raise UnresolvedSerialReference("release construction exceeded 60 s or 512 MiB")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            baseline = read_baseline_metadata(args.input_run_dir, config)
            guard()
            exact_count += 1
            solution = solve_serial_reference(design, SerialBudget(20000, 15., 512., peak))
            reference = serial_boundary_record(solution)
            arm["reference"] = {key: reference[key] for key in (
                "status", "error", "completed_until_s", "analytic_event_count", "elapsed_seconds")}
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} continuous {reference['status']}\n")
            if reference["status"] != "SERIAL_BOUNDARIES_CLOSED":
                raise RuntimeError("new continuous release history unresolved: " + str(reference["error"]))
            guard()
            fine_budget = SerialArmBudget(30., 512., peak)
            point_stages = tuple((float(Q(stage["start_s"])), float(Q(stage["end_s"])),
                                  float(Q(stage["capacity_fraction"]))) for stage in config["arm"]["capacity_stages"])
            ctm_count += 1
            result = run_grid(parameters, arm_id, float(Q(config["grid"]["dx_m"])),
                              float(Q(config["grid"]["dt_s"])), float(design.horizon),
                              np.arange(0, float(design.horizon) + 1, 10), fine_budget,
                              float(Q(base["numerics"]["physical_tolerance"])), point_capacity_stages=point_stages)
            row = grid_record(result, config, fine_budget, peak)
            arm["grid_results"].append(row)
            np.savez_compressed(args.output_dir / row["npz_filename"], **result.arrays)
            row["elapsed_seconds"], row["process_peak_rss_mib"] = fine_budget.elapsed_seconds, peak() / 1024
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} {row['grid_id']} {result.status}\n")
            if not result.complete or not all(result.physical_checks.values()):
                raise RuntimeError("new CTM release history prefix stopped: " + str(result.error))
            fine_budget.check()
            guard()
            arm.update({"complete": True, "status": "EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT"})
        except Exception as exc:
            error = {"arm_id": arm_id, "type": type(exc).__name__, "message": str(exc)}
            arm["status"] = "STOPPED"
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and arm["complete"] and exact_count == ctm_count == 1
        write_new(args.output_dir / "reference-boundaries.json", {
            "scope": config["scope"], "source_commit": args.source_commit,
            "input_source_commit": config["origin"]["source_commit"],
            "node_ids": ["SOURCE", "J1", "J2", "I_INTERNAL", "SINK"],
            "computational_link_ids": ["A", "B", "C_UP", "C_DOWN"],
            "arms": {arm_id: reference} if reference is not None else {},
        })
        summary = {"scope": config["scope"], "source_commit": args.source_commit,
                   "input_source_commit": config["origin"]["source_commit"],
                   "input_run_dir": str(args.input_run_dir), "config_path": str(args.config),
                   "environment": environment(), "elapsed_seconds": monotonic() - started,
                   "peak_rss_mib": peak() / 1024, "arms": {arm_id: arm}, "baseline_metadata": baseline,
                   "error": error, "all_requested_construction_completed": bool(complete),
                   "new_exact_solution_count": exact_count, "new_ctm_solution_count": ctm_count,
                   "scientific_status": "EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT" if complete
                                        else "CAUSAL_RELEASE_CONSTRUCTION_UNRESOLVED",
                   "independent_comparison_completed": False, "scientific_witness_validated": False,
                   "full_t1_or_gp2_validated": False, "formal_rplus_result_changed": False, "rw2700_enabled": False}
        write_new(args.output_dir / "simulation-summary.json", summary)
        log.write(f"{datetime.now(timezone.utc).isoformat()} {summary['scientific_status']}\n")
    print(json.dumps({key: summary[key] for key in (
        "all_requested_construction_completed", "new_exact_solution_count", "new_ctm_solution_count", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-run-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
