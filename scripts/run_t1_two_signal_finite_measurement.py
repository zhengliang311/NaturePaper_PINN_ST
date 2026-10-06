#!/usr/bin/env python3
"""Server-only seven new exact candidates and bounded finite measurement."""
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
from run_t1_two_signal_supply_loss_reference import load_design, write_new

ACK = "ACK_SERVER_ONLY_T1_TWO_SIGNAL_FINITE_MEASUREMENT"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")
ARRAY_KEYS = ("time_s", "node_cumulative_veh", "step_density_veh_per_m", "road_inventory_veh",
              "segment_cell_offsets", "dx_m")


def environment(allocation):
    return {"hostname": platform.node(), "machine": platform.machine(), "kernel_release": platform.release(),
        "python_executable": sys.executable, "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
        "cpu_affinity": sorted(os.sched_getaffinity(0)), "pid": os.getpid(), "ppid": os.getppid(),
        "measurement_allocation_id": allocation, "thread_environment": {key: os.environ.get(key) for key in THREAD_KEYS}}


def candidate_specs(config):
    library = config["candidate_library"]
    for initial_index, initial in enumerate(library["initial_capacity_fractions"]):
        for profile in library["recovery_profiles"]:
            stages = [{"start_s": "0", "end_s": library["onset_s"], "capacity_fraction": "1"},
                      {"start_s": library["onset_s"], "end_s": "2100", "capacity_fraction": initial}]
            stages.extend({"start_s": a, "end_s": b, "capacity_fraction": initial if factor == "INITIAL" else factor}
                          for a, b, factor in profile["stages"])
            yield {"candidate_id": f"S{initial_index}_{profile['id']}", "initial_capacity_fraction": initial,
                   "capacity_stages": stages}


def read_origin(input_dir, config):
    origin = config["origin"]
    if input_dir.resolve() != Path(origin["run_dir"]).resolve():
        raise ValueError("origin directory differs from the prospective measurement design")
    traffic = input_dir / "traffic-results"
    receipt = json.loads((input_dir / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
    records = json.loads((traffic / "reference-boundaries.json").read_text(encoding="utf-8"))
    if (records["source_commit"] != origin["source_commit"] or receipt["source_commit"] != origin["source_commit"]
            or not receipt["all_independent_physical_checks_passed"] or not receipt["all_requested_cells_analyzed"]):
        raise ValueError("original exact/CTM evidence does not have its recorded independent completion")
    filename = f"{origin['arm_id']}_{origin['observation_grid_id']}.npz"
    with np.load(traffic / filename, allow_pickle=False) as archive:
        arrays = {key: archive[key] for key in ARRAY_KEYS}
    return records["arms"][origin["arm_id"]], arrays


def evaluation_truth(arrays, config, base):
    """Truth remains separate from each observation panel and posterior call."""
    original_stages = base["arms"][1]["capacity_stages"]
    def loss(time):
        for stage in original_stages:
            if Q(stage["start_s"]) <= time < Q(stage["end_s"]):
                return 1 - float(Q(stage["capacity_fraction"]))
        raise ValueError("evaluation time is outside the original capacity trajectory")
    result = {}
    for value in config["issue_times_s"]:
        time = Q(value)
        indices = np.flatnonzero(arrays["time_s"] == float(time))
        if len(indices) != 1:
            raise ValueError("independent synthetic state truth does not exist at actual issue time")
        result[value] = {"state": (arrays["road_inventory_veh"][indices[0]] / 37.5).tolist(),
                         "severity": [loss(time)],
                         "recovery": [loss(Q(t)) for t in config["targets"]["future_times_s"]]}
    return result


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("finite physical measurement requires its admitted server allocation")
    import resource
    import signal
    from cascade_pinn.observations.finite_supply_measurement import (
        extract_observation_panel, candidate_targets, condition_candidates, score_predictions,
    )
    config = json.loads(args.config.read_text(encoding="utf-8"))
    base, _parameters, serial_designs = load_design(ROOT / config["base_design_path"])
    budget = config["budget"]
    if (config["scope"] != "T1_TWO_SIGNAL_FINITE_CANDIDATE_MEASUREMENT_DEVELOPMENT_ONLY"
            or budget["maximum_new_exact_candidates"] != 7 or budget["maximum_wall_seconds_construction_total"] != 60
            or budget["maximum_wall_seconds_per_new_candidate"] != 15
            or budget["maximum_segments_and_root_events_per_new_candidate"] != 20000
            or budget["maximum_peak_rss_mib"] != 512 or budget["threads"] != 1):
        raise ValueError("registered finite candidate scope or budget changed")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started = monotonic()
    records, results, truth, new_count, error = [], [], {}, 0, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    def guard(_signum=None, _frame=None):
        if monotonic() - started > 60 or peak() > 512 * 1024:
            raise UnresolvedSerialReference("finite measurement construction exceeded 60 s or 512 MiB")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            original, arrays = read_origin(args.input_run_dir, config)
            reference = serial_designs[config["origin"]["arm_id"]]
            for spec in candidate_specs(config):
                guard()
                reused = spec["candidate_id"] == config["origin"]["reuse_original_exact_candidate"]
                if reused:
                    record = {**original, **spec, "new_exact_solution": False}
                else:
                    caps = list(reference.node_caps)
                    caps[3] = RateProfile(tuple(RateSegment(Q(s["start_s"]), Q(s["end_s"]),
                        reference.links[0].capacity * Q(s["capacity_fraction"])) for s in spec["capacity_stages"]))
                    design = SerialDesign(reference.links, tuple(caps), reference.horizon, reference.signal_nodes)
                    current_budget = SerialBudget(20000, 15., 512., peak)
                    solution = solve_serial_reference(design, current_budget)
                    record = {**serial_boundary_record(solution), **spec, "new_exact_solution": True}
                    new_count += 1
                records.append(record)
                log.write(f"{datetime.now(timezone.utc).isoformat()} {spec['candidate_id']} {record['status']} reused={reused}\n")
                if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
                    raise RuntimeError("candidate exact boundaries unresolved: " + str(record["error"]))
            guard()
            truth = evaluation_truth(arrays, config, base)
            for issue in config["issue_times_s"]:
                atoms = [candidate_targets(record, Q(issue), config, base) for record in records]
                for design_id in config["observations"]["designs"]:
                    panel = extract_observation_panel(arrays, config, Q(issue), design_id, base)
                    posterior = condition_candidates(records, panel, config, base)
                    weights = posterior["posterior_weights"]
                    results.append({"issue_time_s": issue, "design_id": design_id, "observation_panel": panel,
                        "posterior": posterior, "target_atoms": atoms,
                        "prior_score": score_predictions(atoms, [1 / 8] * 8, truth[issue]),
                        "posterior_score": score_predictions(atoms, weights, truth[issue])})
                    guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(records) == 8 and new_count == 7 and len(results) == 6
        metadata = {"scope": config["scope"], "source_commit": args.source_commit,
                    "input_source_commit": config["origin"]["source_commit"],
                    "input_run_dir": str(args.input_run_dir), "config_path": str(args.config),
                    "original_exact_solution_reused": config["origin"]["reuse_original_exact_candidate"],
                    "new_exact_solution_count": new_count, "new_ctm_solution_count": 0,
                    "all_requested_candidates_completed": complete,
                    "scientific_status": "FINITE_MEASUREMENT_CONSTRUCTED_PENDING_INDEPENDENT_READOUT" if complete else "FINITE_MEASUREMENT_UNRESOLVED",
                    "environment": environment(args.allocation_id), "elapsed_seconds": monotonic() - started,
                    "peak_rss_mib": peak() / 1024, "error": error,
                    "formal_rplus_result_changed": False, "rw2700_enabled": False,
                    "gp3_pinn_or_real_validation": False}
        write_new(args.output_dir / "measurement-readout.json", {**metadata, "candidates": records,
                   "results": results, "evaluation_truth": truth})
        write_new(args.output_dir / "measurement-summary.json", {**metadata,
            "candidate_statuses": [{"candidate_id": r["candidate_id"], "status": r["status"], "error": r["error"],
                "completed_until_s": r["completed_until_s"], "analytic_event_count": r["analytic_event_count"],
                "elapsed_seconds": r["elapsed_seconds"]} for r in records], "measurement_panel_count": len(results)})
        log.write(f"{datetime.now(timezone.utc).isoformat()} {metadata['scientific_status']}\n")
    print(json.dumps({key: metadata[key] for key in ("all_requested_candidates_completed", "new_exact_solution_count", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-run-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
