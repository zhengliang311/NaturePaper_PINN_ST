#!/usr/bin/env python3
"""Server-only model-matched probability measurement on new synthetic events."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as Q
import json
import math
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
from cascade_pinn.physics.supply_probability import (
    draw_supply, sample_count, sample_density, log_observation_likelihood, score_predictions,
)
from cascade_pinn.observations.finite_supply_measurement import (
    candidate_prediction, candidate_targets, _phase_history,
)
from run_t1_two_signal_supply_loss_reference import load_design, write_new
from run_t1_two_signal_finite_measurement import environment

ACK = "ACK_SERVER_ONLY_T1_INDEPENDENT_SUPPLY_PROBABILITY"


def stages(parameters, horizon):
    cuts = ["0", parameters["onset_s"], parameters["t1_s"], parameters["t2_s"], str(horizon)]
    return [{"start_s": a, "end_s": b, "capacity_fraction": value}
            for a, b, value in zip(cuts[:-1], cuts[1:], ["1", parameters["a0"], parameters["a1"], "1"])]


def sample_specs(config, horizon):
    sampling = config["sampling"]
    output = []
    for role, prefix, seed, count in (
        ("PRIOR_PARTICLE", "P", sampling["prior_seed"], sampling["prior_particle_count"]),
        ("DEV_TRUTH", "DEV", sampling["development_seed"], sampling["development_event_count"]),
    ):
        rng = np.random.default_rng(seed)
        for index in range(count):
            parameters = draw_supply(rng, config["population"]["onset_s"])
            output.append({"candidate_id": f"{prefix}_{index:02d}", "role": role, "parameters": parameters,
                           "capacity_stages": stages(parameters, horizon)})
    return output


def schedule_rows(config):
    schedule = config["observations"]
    start, interval = Q(schedule["start_s"]), Q(schedule["interval_s"])
    last = max(map(Q, config["issue_times_s"]))
    rows = []
    channels = [(c, "COUNT_INCREMENT") for c in schedule["counts"]]
    channels += [(c, "SPATIAL_MEAN_DENSITY") for c in schedule["densities"]]
    for index in range(int((last - start) // interval)):
        observed = start + (index + 1) * interval
        for channel, kind in channels:
            available = observed + Q(channel["available_delay_s"])
            if index % schedule["temporal_retention_every_n"] != channel["retain_remainder"] or available > last:
                continue
            row = {"channel_id": channel["id"], "kind": kind,
                   "observed_at_s": float(observed), "available_at_s": float(available), "revised_at_s": None}
            if kind == "COUNT_INCREMENT":
                row.update(node_index=channel["node_index"], interval_start_s=float(observed - interval),
                           sampling_model="POISSON_INTERVAL_EXPECTED_PASSAGE")
            else:
                row.update(segment_index=channel["segment_index"], left_m=float(Q(channel["left_m"])),
                           right_m=float(Q(channel["right_m"])), sampling_model="TRUNCATED_NORMAL")
            rows.append(row)
    return rows


def observation_panel(stream, config, issue, design_id, base):
    issue_float = float(Q(issue))
    rows = [row for row in stream if row["available_at_s"] <= issue_float
            and (design_id != "BOUNDARY_COUNTS" or row["kind"] == "COUNT_INCREMENT")]
    signals = base["signals"]
    return {"issue_time_s": issue_float, "design_id": design_id, "report": dict(config["synthetic_report"]),
            "observations": rows,
            "phase_history": _phase_history(base, float(Q(config["observations"]["start_s"])), issue_float - 5),
            "known_fixed_timing_plan": {"cycle_seconds": signals["cycle_seconds"],
                "phase_durations_seconds": signals["phase_durations_seconds"],
                "movement_service_factors": signals["movement_service_factors"],
                "offset_seconds": [node["offset_seconds"] for node in base["nodes"][:2]],
                "assumption": "ISSUE_TIME_KNOWN_FIXED_PLAN_ASSUMED_UNCHANGED"}}


def condition(records, panel, means, atoms, config, base):
    sigma = float(Q(config["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    values = [log_observation_likelihood(panel["observations"], row, sigma=sigma, jam_density=jam) for row in means]
    finite = [value for value in values if math.isfinite(value)]
    weights = None
    if finite:
        maximum = max(finite)
        unnormalized = [math.exp(value - maximum) if math.isfinite(value) else 0. for value in values]
        total = math.fsum(unnormalized)
        weights = [value / total for value in unnormalized]
    return {"candidate_ids": [r["candidate_id"] for r in records], "prior_weights": [1 / len(records)] * len(records),
            "posterior_weights": weights, "log_likelihood": [v if math.isfinite(v) else None for v in values],
            "zero_likelihood_flags": [not math.isfinite(v) for v in values],
            "candidate_observation_predictions": means,
            "effective_support": 1 / math.fsum(w * w for w in weights) if weights is not None else None,
            "targets_by_candidate": atoms,
            "status": "EVALUABLE" if weights is not None else "ZERO_FINITE_SUPPORT"}


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("new probability evidence requires its declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    base, _parameters, references = load_design(ROOT / config["base_design_path"])
    sampling, budget = config["sampling"], config["budget"]
    if (sampling["prior_particle_count"] != 32 or sampling["development_event_count"] != 4
            or budget["maximum_new_continuous_solutions"] != 36
            or budget["maximum_new_ctm_solutions"] != 0
            or budget["maximum_wall_seconds_construction_total"] != 60
            or budget["maximum_wall_seconds_per_new_candidate"] != 15
            or budget["maximum_segments_and_root_events_per_new_candidate"] != 20000
            or budget["maximum_peak_rss_mib"] != 512 or budget["threads"] != 1):
        raise ValueError("the bounded probability pilot size or resource limit changed")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started = monotonic()
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 60 or peak() > 512 * 1024:
            raise UnresolvedSerialReference("probability pilot construction exceeded 60 s or 512 MiB")
    records, results, streams, observation_means, error = [], [], {}, {}, None
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            reference = references["NO_EVENT"]
            for spec in sample_specs(config, reference.horizon):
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
                    raise RuntimeError("new exact supply solution unresolved: " + str(record["error"]))
            candidates = [r for r in records if r["role"] == "PRIOR_PARTICLE"]
            dev_events = [r for r in records if r["role"] == "DEV_TRUTH"]
            rng = np.random.default_rng(sampling["observation_seed"])
            template = schedule_rows(config)
            # One forward prediction per particle and retained record, not per
            # repeated event/issue/design description of that same record.
            template_index = {(r["channel_id"], r["observed_at_s"]): i for i, r in enumerate(template)}
            particle_means = [[candidate_prediction(r, row, base) for row in template] for r in candidates]
            particle_targets = {issue: [candidate_targets(r, Q(issue), config, base) for r in candidates]
                                for issue in config["issue_times_s"]}
            sigma = float(Q(config["observation_model"]["density_sigma_veh_per_m"]))
            jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
            for event in dev_events:
                event_id = event["candidate_id"]
                stream, means = [], []
                for template_row in template:
                    mean = candidate_prediction(event, template_row, base)
                    value = (sample_count(rng, mean) if template_row["kind"] == "COUNT_INCREMENT" else
                             sample_density(rng, mean, sigma=sigma, jam_density=jam))
                    stream.append({**template_row, "value": value})
                    means.append(mean)
                streams[event_id], observation_means[event_id] = stream, means
                for issue in config["issue_times_s"]:
                    truth = candidate_targets(event, Q(issue), config, base)
                    for design_id in config["observations"]["designs"]:
                        panel = observation_panel(stream, config, issue, design_id, base)
                        indices = [template_index[(r["channel_id"], r["observed_at_s"])] for r in panel["observations"]]
                        selected = [[row[i] for i in indices] for row in particle_means]
                        posterior = condition(candidates, panel, selected, particle_targets[issue], config, base)
                        atoms, weights = posterior["targets_by_candidate"], posterior["posterior_weights"]
                        results.append({"development_event_id": event_id, "issue_time_s": issue, "design_id": design_id,
                            "observation_panel": panel, "posterior": posterior, "target_atoms": atoms,
                            "evaluation_truth": truth, "prior_score": score_predictions(atoms, [1 / 32] * 32, truth),
                            "posterior_score": score_predictions(atoms, weights, truth) if weights is not None else None})
                        guard()
                        log.write(f"{datetime.now(timezone.utc).isoformat()} {event_id} {issue} {design_id} {posterior['status']}\n")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        candidates = [r for r in records if r["role"] == "PRIOR_PARTICLE"]
        dev_events = [r for r in records if r["role"] == "DEV_TRUTH"]
        complete = error is None and len(records) == 36 and len(results) == 24
        metadata = {"scope": config["scope"], "source_commit": args.source_commit, "config_path": str(args.config),
                    "new_exact_solution_count": len(records), "new_ctm_solution_count": 0,
                    "all_requested_candidates_completed": complete, "all_requested_checks_passed": complete,
                    "scientific_status": "PROBABILITY_CONSTRUCTED_PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
                    "environment": environment(args.allocation_id), "elapsed_seconds": monotonic() - started,
                    "peak_rss_mib": peak() / 1024, "error": error, "formal_rplus_result_changed": False,
                    "rw2700_enabled": False, "gp3_pinn_or_real_validation": False}
        write_new(args.output_dir / "measurement-readout.json", {**metadata, "candidates": candidates,
                   "development_events": dev_events, "observation_streams": streams,
                   "evaluation_observation_means": observation_means, "results": results})
        write_new(args.output_dir / "measurement-summary.json", {**metadata, "measurement_panel_count": len(results),
                   "zero_finite_support_count": sum(r["posterior"]["status"] == "ZERO_FINITE_SUPPORT" for r in results),
                   "candidate_statuses": [{"candidate_id": r["candidate_id"], "role": r["role"],
                      "status": r["status"], "error": r["error"], "completed_until_s": r["completed_until_s"],
                      "analytic_event_count": r["analytic_event_count"], "elapsed_seconds": r["elapsed_seconds"]} for r in records]})
        log.write(f"{datetime.now(timezone.utc).isoformat()} {metadata['scientific_status']}\n")
    print(json.dumps({key: metadata[key] for key in ("all_requested_checks_passed", "new_exact_solution_count", "error")}))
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
