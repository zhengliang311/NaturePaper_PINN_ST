#!/usr/bin/env python3
"""Server-only preparation of disjoint synthetic training and tuning events."""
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
from cascade_pinn.physics.supply_probability import draw_supply, sample_count, sample_density
from cascade_pinn.observations.finite_supply_measurement import candidate_prediction, candidate_targets
from run_t1_independent_supply_probability import stages, schedule_rows, observation_panel
from run_t1_two_signal_supply_loss_reference import load_design, write_new
from run_t1_two_signal_finite_measurement import environment

ACK = "ACK_SERVER_ONLY_T1_SUPPLY_TRAIN_TUNE"


def sample_specs(config, population, horizon):
    rows = []
    for allocation in config["allocations"]:
        rng = np.random.default_rng(allocation["event_seed"])
        for index in range(allocation["event_count"]):
            parameters = draw_supply(rng, population["population"]["onset_s"])
            rows.append({"candidate_id": f"{allocation['prefix']}_{index:02d}",
                         "role": allocation["role"], "parameters": parameters,
                         "capacity_stages": stages(parameters, horizon)})
    return rows


def split_records(panels):
    inputs = [{key: value for key, value in row.items() if key != "evaluation_truth"} for row in panels]
    labels = [{key: row[key] for key in ("event_id", "role", "issue_time_s", "design_id", "evaluation_truth")}
              for row in panels]
    return {"panels": inputs}, {"targets": [r for r in labels if r["role"] == "train"]}, {
        "targets": [r for r in labels if r["role"] == "tune"]}


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("training/tuning data require their declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
    base, _parameters, references = load_design(ROOT / population["base_design_path"])
    budget = config["budget"]
    if ([(a["role"], a["event_count"]) for a in config["allocations"]] != [("train", 8), ("tune", 4)]
            or budget["maximum_new_continuous_solutions"] != 12 or budget["maximum_new_ctm_solutions"] != 0
            or budget["maximum_wall_seconds_construction_total"] != 60
            or budget["maximum_wall_seconds_per_new_candidate"] != 15
            or budget["maximum_segments_and_root_events_per_new_candidate"] != 20000
            or budget["maximum_peak_rss_mib"] != 512 or budget["threads"] != 1
            or any(config["future_roles"][r]["generated_count"] for r in ("calibration", "locked_test"))):
        raise ValueError("the bounded training/tuning allocation differs")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, records, panels, streams, means_by_event, error = monotonic(), [], [], {}, {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 60 or peak() > 512 * 1024:
            raise UnresolvedSerialReference("training/tuning construction exceeded 60 s or 512 MiB")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            reference = references["NO_EVENT"]
            template = schedule_rows(population)
            rngs = {a["role"]: np.random.default_rng(a["observation_seed"]) for a in config["allocations"]}
            sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
            jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
            for spec in sample_specs(config, population, reference.horizon):
                guard()
                caps = list(reference.node_caps)
                caps[3] = RateProfile(tuple(RateSegment(Q(s["start_s"]), Q(s["end_s"]),
                    reference.links[0].capacity * Q(s["capacity_fraction"])) for s in spec["capacity_stages"]))
                design = SerialDesign(reference.links, tuple(caps), reference.horizon, reference.signal_nodes)
                solution = solve_serial_reference(design, SerialBudget(20000, 15., 512., peak))
                record = {**serial_boundary_record(solution), **spec, "new_exact_solution": True}
                records.append(record)
                log.write(f"{datetime.now(timezone.utc).isoformat()} {spec['candidate_id']} {record['status']}\n")
                if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
                    raise RuntimeError("new training/tuning reference unresolved: " + str(record["error"]))
                event_id, stream, means = spec["candidate_id"], [], []
                rng = rngs[spec["role"]]
                for row in template:
                    mean = candidate_prediction(record, row, base)
                    value = (sample_count(rng, mean) if row["kind"] == "COUNT_INCREMENT" else
                             sample_density(rng, mean, sigma=sigma, jam_density=jam))
                    stream.append({**row, "value": value})
                    means.append(mean)
                streams[event_id], means_by_event[event_id] = stream, means
                for issue in population["issue_times_s"]:
                    target = candidate_targets(record, Q(issue), population, base)
                    for scheme in population["observations"]["designs"]:
                        panels.append({"event_id": event_id, "role": spec["role"], "issue_time_s": issue,
                            "design_id": scheme, "observation_panel": observation_panel(stream, population, issue, scheme, base),
                            "evaluation_truth": target})
                guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(records) == 12 and len(panels) == 72
        metadata = {"scope": config["scope"], "source_commit": args.source_commit, "config_path": str(args.config),
            "environment": environment(args.allocation_id), "all_requested_candidates_completed": complete,
            "all_requested_checks_passed": complete, "new_exact_solution_count": len(records), "new_ctm_solution_count": 0,
            "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024, "error": error,
            "scientific_status": "TRAIN_TUNE_PREPARED_PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
            "formal_rplus_result_changed": False, "rw2700_enabled": False, "pinn_or_real_validation": False}
        write_new(args.output_dir / "dataset-readout.json", {**metadata, "events": records, "panels": panels,
            "observation_streams": streams, "evaluation_observation_means": means_by_event})
        inputs, train, tune = split_records(panels)
        write_new(args.output_dir / "inference-inputs.json", inputs)
        write_new(args.output_dir / "train-supervision.json", train)
        write_new(args.output_dir / "tune-evaluation.json", tune)
        write_new(args.output_dir / "dataset-summary.json", {**metadata, "panel_count": len(panels),
            "train_event_count": sum(r["role"] == "train" for r in records),
            "tune_event_count": sum(r["role"] == "tune" for r in records),
            "train_supervision_count": len(train["targets"]), "tune_evaluation_count": len(tune["targets"]),
            "calibration_events_generated": 0, "locked_test_events_generated": 0,
            "candidate_statuses": [{k: r[k] for k in ("candidate_id", "role", "status", "error", "elapsed_seconds",
                                   "analytic_event_count", "completed_until_s")} for r in records]})
        log.write(f"{datetime.now(timezone.utc).isoformat()} {metadata['scientific_status']}\n")
    print(json.dumps({k: metadata[k] for k in ("all_requested_checks_passed", "new_exact_solution_count", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
