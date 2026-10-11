#!/usr/bin/env python3
"""Server-only four-duration comparison; predictions precede new traffic."""
from __future__ import annotations

import argparse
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
from cascade_pinn.physics.closure_duration_predictors import predict
from cascade_pinn.physics.serial_signal_reference import (
    RateProfile, RateSegment, SerialBudget, SerialDesign, serial_boundary_record, solve_serial_reference,
)
from cascade_pinn.physics.serial_signal_ctm import SerialArmBudget, run_grid
from run_t1_two_signal_supply_loss_reference import environment, load_design, write_new

ACK = "ACK_SERVER_ONLY_T1_CLOSURE_DURATION"
ARM_IDS = ("D060", "D180", "D300", "D420")


def prepare(config):
    """Only prescribed profiles, never traffic evolution."""
    b = config["budget"]
    if (config["closure_durations_s"] != ["60", "180", "300", "420"]
            or (Q(config["event_start_s"]), Q(config["horizon_s"])) != (Q(1200), Q(5400))
            or (Q(config["closed_capacity_fraction"]), Q(config["recovered_capacity_fraction"])) != (0, 1)
            or (Q(config["grid"]["dx_m"]), Q(config["grid"]["dt_s"])) != (Q(25, 4), Q(1, 4))
            or (b["new_continuous_solutions"], b["new_ctm_solutions"], b["threads"]) != (4, 4, 1)
            or (b["maximum_seconds_per_arm_reference_and_ctm_shared"], b["maximum_constructor_seconds_total"],
                b["maximum_reference_segments_and_root_events_per_arm"], b["maximum_peak_rss_mib"]) != (60, 240, 20000, 512)):
        raise ValueError("fixed duration study or budget changed")
    base, parameters, originals = load_design(ROOT / config["base_design_path"])
    original = originals["NO_EVENT"]
    designs, stage_rows = {}, {}
    for arm_id, duration in zip(ARM_IDS, map(Q, config["closure_durations_s"])):
        stages = ((Q(0), Q(1200), Q(1)), (Q(1200), Q(1200) + duration, Q(0)),
                  (Q(1200) + duration, Q(5400), Q(1)))
        caps = list(original.node_caps)
        caps[3] = RateProfile(tuple(RateSegment(a, z, fraction * original.links[0].capacity)
                                    for a, z, fraction in stages))
        designs[arm_id] = SerialDesign(original.links, tuple(caps), original.horizon, original.signal_nodes)
        stage_rows[arm_id] = stages
    return base, parameters, designs, stage_rows


def read_baseline(input_dir, config):
    origin = config["origin"]
    if input_dir.resolve() != Path(origin["run_dir"]).resolve():
        raise ValueError("not the specified completed no-event source")
    host = json.loads((input_dir / "host-completion.json").read_text(encoding="utf-8"))
    done = json.loads((input_dir / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
    if (host["status"] != "COMPLETED" or host["source"]["commit"] != origin["source_commit"]
            or host["actual_child_exit_code"] != 0 or host["actual_independent_exit_code"] != 0
            or done["source_commit"] != origin["source_commit"] or done["error"] is not None
            or not done["all_independent_physical_checks_passed"] or not done["all_requested_cells_analyzed"]):
        raise ValueError("no-event source lacks its completed independent physical result")
    record = json.loads((input_dir / origin["boundary_file"]).read_text(encoding="utf-8"))
    if record["status"] != "SERIAL_BOUNDARIES_CLOSED" or Q(record["completed_until_s"]) != 5400:
        raise ValueError("no-event boundary file is incomplete")
    return record


def run(args):
    if platform.system() != "Linux" or args.server_execution_ack != ACK or not os.environ.get("T1_REFERENCE_ALLOCATION_ID"):
        raise RuntimeError("actual duration comparison requires the declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    base, parameters, designs, stages = prepare(config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, arm_started = monotonic(), None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    arms = {key: {"status": "NOT_RUN", "complete": False, "grid_results": []} for key in ARM_IDS}
    error, arm_id, exact_count, ctm_count = None, None, 0, 0

    def guard(_signum=None, _frame=None):
        now = monotonic()
        if now - started > 240 or peak() > 512 * 1024 or (arm_started is not None and now - arm_started > 60):
            raise RuntimeError("fixed duration-study time or memory budget exhausted")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            baseline = read_baseline(args.input_run_dir, config)
            # No event trajectory exists or is read when these predictions are formed.
            predictions = {key: predict(baseline["boundaries"], config, duration)
                           for key, duration in zip(ARM_IDS, config["closure_durations_s"])}
            write_new(args.output_dir / "predictions.json", {"source_commit": args.source_commit,
                      "input_source_commit": config["origin"]["source_commit"], "predictions": predictions,
                      "new_traffic_solutions_before_prediction_write": 0})
            log.write("ALL_FIXED_PREDICTIONS_SAVED_BEFORE_FIRST_NEW_TRAFFIC\n")
            guard()
            for arm_id in ARM_IDS:
                arm_started = monotonic()
                arm = arms[arm_id]
                arm["status"] = "STARTED"
                log.write(arm_id + " START\n")
                exact_count += 1
                solution = solve_serial_reference(designs[arm_id], SerialBudget(20000, 60., 512., peak, started=arm_started))
                record = serial_boundary_record(solution)
                write_new(args.output_dir / (arm_id + "_reference-boundaries.json"), record)
                arm["reference"] = {key: record[key] for key in ("status", "error", "completed_until_s", "analytic_event_count", "elapsed_seconds")}
                if solution.status != "SERIAL_BOUNDARIES_CLOSED":
                    raise RuntimeError("continuous reference incomplete: " + str(solution.error))
                guard()
                shared = SerialArmBudget(60., 512., peak, started=arm_started)
                grid = config["grid"]
                ctm_count += 1
                result = run_grid(parameters, arm_id, float(Q(grid["dx_m"])), float(Q(grid["dt_s"])), 5400.,
                    np.arange(0, 5401, 10), shared, float(Q(base["numerics"]["physical_tolerance"])),
                    point_capacity_stages=tuple(tuple(map(float, row)) for row in stages[arm_id]))
                filename = arm_id + "_" + grid["grid_id"] + ".npz"
                np.savez_compressed(args.output_dir / filename, **result.arrays)
                arm["grid_results"].append({**grid, "npz_filename": filename, "complete": result.complete,
                    "status": result.status, "error": result.error, "physical_checks": result.physical_checks,
                    "step_count": len(result.arrays["step_time_start_s"]), "cell_count": result.arrays["step_density_veh_per_m"].shape[1],
                    "completed_until_s": float(result.arrays["time_s"][-1]), "shared_arm_elapsed_seconds": shared.elapsed_seconds})
                if not result.complete or not all(result.physical_checks.values()):
                    raise RuntimeError("fine CTM incomplete: " + str(result.error))
                guard()
                arm.update({"complete": True, "status": "PENDING_INDEPENDENT_READOUT"})
                log.write(arm_id + " COMPLETE\n")
                del result, solution, record
                arm_started = None
        except Exception as exc:
            error = {"arm_id": arm_id, "type": type(exc).__name__, "message": str(exc)}
            if arm_id is not None:
                arms[arm_id]["status"] = "STOPPED"
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and all(row["complete"] for row in arms.values()) and exact_count == ctm_count == 4
        summary = {"scope": config["scope"], "source_commit": args.source_commit,
                   "input_source_commit": config["origin"]["source_commit"], "environment": environment(),
                   "arms": arms, "error": error, "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
                   "actual_new_reference_count": exact_count, "actual_new_ctm_count": ctm_count,
                   "all_requested_construction_completed": complete, "old_traffic_resolved_again": False,
                   "independent_comparison_completed": False, "full_t1_or_gp2_validated": False}
        write_new(args.output_dir / "simulation-summary.json", summary)
        log.write("CONSTRUCTION_COMPLETE\n" if complete else "PARTIAL\n")
    print(json.dumps({"complete": complete, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "input-run-dir", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
