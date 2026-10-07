#!/usr/bin/env python3
"""Independent server readout of role-separated synthetic train/tune events.

The dataset constructor and its sampler are never imported. Local tests use
artificial records with stubbed traffic readouts, not physical evolution.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

import numpy as np

import analyze_t1_independent_supply_probability as probability
from analyze_t1_two_signal_supply_loss_reference import verify_reference_arm

ROOT = Path(__file__).resolve().parents[1]
finite, need = probability.finite, probability.need
ALLOCATIONS = [
    {"role": "train", "prefix": "TRAIN", "event_count": 8,
     "event_seed": 618101, "observation_seed": 618201},
    {"role": "tune", "prefix": "TUNE", "event_count": 4,
     "event_seed": 618102, "observation_seed": 618202},
]


def exact(name, recorded, expected):
    """Compare the actual declared fields without a numerical rescue tolerance."""
    need(name, recorded == expected)


def specifications(config, population_config, horizon):
    """Independently replay atom, optional a0, d1, U and d2 U53 draws."""
    result, population = [], population_config["population"]
    d1 = list(map(Q, population["first_recovery_delay_s"]))
    d2 = list(map(Q, population["second_recovery_delay_s"]))
    for allocation in config["allocations"]:
        rng = np.random.default_rng(allocation["event_seed"])
        uniform = lambda: Q.from_float(float(rng.random()))
        for index in range(allocation["event_count"]):
            atom = uniform() < Q(population["initial_zero_probability"])
            initial = Q(0) if atom else uniform()
            first = Q(population["onset_s"]) + d1[0] + (d1[1] - d1[0]) * uniform()
            restored = initial + (1 - initial) * uniform()
            second = first + d2[0] + (d2[1] - d2[0]) * uniform()
            parameters = {"onset_s": population["onset_s"], "t1_s": str(first), "t2_s": str(second),
                          "a0": str(initial), "a1": str(restored), "initial_zero_atom": atom,
                          "sampling_rule": "U53_UNIT_UNIFORMS_EXACT_AFFINE_FRACTIONS"}
            cuts = ["0", population["onset_s"], str(first), str(second), str(horizon)]
            stages = [{"start_s": a, "end_s": b, "capacity_fraction": fraction}
                      for a, b, fraction in zip(cuts[:-1], cuts[1:], ["1", str(initial), str(restored), "1"])]
            result.append({"candidate_id": f"{allocation['prefix']}_{index:02d}", "role": allocation["role"],
                           "parameters": parameters, "capacity_stages": stages})
    return result


def validate_config(config):
    exact("fixed train/tune allocation", config["allocations"], ALLOCATIONS)
    need("no calibration or holdout generation", all(config["future_roles"][role]["generated_count"] == 0
         and config["future_roles"][role]["seed"] is None for role in ("calibration", "locked_test")))
    expected = {"maximum_new_continuous_solutions": 12, "maximum_new_ctm_solutions": 0,
                "maximum_wall_seconds_construction_total": 60,
                "maximum_independent_readout_wall_seconds_total": 60,
                "maximum_wall_seconds_per_new_candidate": 15,
                "maximum_segments_and_root_events_per_new_candidate": 20000,
                "maximum_peak_rss_mib": 512, "threads": 1}
    for key, value in expected.items():
        exact("fixed budget " + key, config["budget"][key], value)


def analyse(full, config, population_config, base, partitions, check=lambda: None):
    validate_config(config)
    specs = specifications(config, population_config, base["horizon_seconds"])
    events = full["events"]
    need("twelve completed new continuous events", len(events) == len(specs) == 12
         and full["all_requested_candidates_completed"] is True and full["new_exact_solution_count"] == 12
         and full["new_ctm_solution_count"] == 0 and full["error"] is None)
    need("unique whole-event trajectories and roles", len({s["candidate_id"] for s in specs}) == 12
         and len({tuple((r["start_s"], r["end_s"], r["capacity_fraction"])
                        for r in s["capacity_stages"]) for s in specs}) == 12)
    curves, physical = {}, []
    for event, spec in zip(events, specs):
        check()
        for key, value in spec.items():
            exact("independent event draws " + key, event[key], value)
        need("new event remains within per-solution bounds", event["new_exact_solution"] is True
             and event["analytic_event_count"] <= 20000 and event["elapsed_seconds"] <= 15)
        altered = deepcopy(base)
        next(a for a in altered["arms"] if a["arm_id"] == "EVENT_INTERNAL_CLOSURE")["capacity_stages"] = spec["capacity_stages"]
        report = verify_reference_arm(event, altered, "EVENT_INTERNAL_CLOSURE", check)
        need("independent whole-trajectory physics", report["summary"]["all_exact_interval_checks_passed"] is True)
        curves[event["candidate_id"]] = report["curves"]
        physical.append({"event_id": event["candidate_id"], "role": event["role"], **report["summary"]})
    template, streams = probability.schedule(population_config), {}
    sigma = float(Q(population_config["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    for allocation in config["allocations"]:
        rng = np.random.default_rng(allocation["observation_seed"])
        for event in (r for r in events if r["role"] == allocation["role"]):
            check()
            event_id, stream, means = event["candidate_id"], [], []
            for row in template:
                mean = finite.predict(curves[event_id], row, base)
                value = int(rng.poisson(mean)) if row["kind"] == "COUNT_INCREMENT" else probability.sample_density(rng, mean, sigma, jam)
                stream.append({**row, "value": value})
                means.append(mean)
            exact("role-seeded observation stream " + event_id, full["observation_streams"][event_id], stream)
            exact("evaluation-only generating means " + event_id, full["evaluation_observation_means"][event_id], means)
            streams[event_id] = stream
    need("only the twelve declared event streams", set(full["observation_streams"]) == set(streams)
         and set(full["evaluation_observation_means"]) == set(streams))
    expected_panels = []
    for event in events:
        for issue in population_config["issue_times_s"]:
            for design in population_config["observations"]["designs"]:
                check()
                visible = probability.panel(streams[event["candidate_id"]], population_config, issue, design, base)
                need("only issue-available observations and executed phases", all(row["available_at_s"] <= float(Q(issue))
                     for row in visible["observations"] + visible["phase_history"]))
                expected_panels.append({"event_id": event["candidate_id"], "role": event["role"],
                    "issue_time_s": issue, "design_id": design, "observation_panel": visible,
                    "evaluation_truth": finite.targets(event, curves[event["candidate_id"]], issue, population_config, base)})
    exact("seventy-two ordered independent visible panels and targets", full["panels"], expected_panels)
    inputs = [{k: v for k, v in row.items() if k != "evaluation_truth"} for row in expected_panels]
    exact("truth-free shared inference inputs", partitions["inference"], {"panels": inputs})
    for role in ("train", "tune"):
        targets = [{k: row[k] for k in ("event_id", "role", "issue_time_s", "design_id", "evaluation_truth")}
                   for row in expected_panels if row["role"] == role]
        exact(role + " labels contain only that whole-event role", partitions[role], {"targets": targets})
    return {"all_requested_checks_passed": True, "all_independent_physical_checks_passed": True,
            "event_count": 12, "train_event_count": 8, "tune_event_count": 4,
            "inference_panel_count": len(inputs), "train_target_panel_count": len(partitions["train"]["targets"]),
            "tune_target_panel_count": len(partitions["tune"]["targets"]),
            "calibration_events_generated": 0, "locked_test_events_generated": 0,
            "new_reference_physical_readout": physical}


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("train/tune readout requires its admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, readout, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        need("independent train/tune 60 s and 512 MiB budget", monotonic() - started <= 60 and peak() <= 512 * 1024)
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        validate_config(config)
        population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
        base = json.loads((ROOT / population["base_design_path"]).read_text(encoding="utf-8"))
        guard()
        full = json.loads((args.input_dir / "dataset-readout.json").read_text(encoding="utf-8"))
        summary = json.loads((args.input_dir / "dataset-summary.json").read_text(encoding="utf-8"))
        for record in (full, summary):
            need("actual source and allocation match", record["source_commit"] == args.source_commit
                 and record["environment"]["measurement_allocation_id"] == args.allocation_id)
            exact("actual bounded scope", record["scope"], config["scope"])
            need("actual construction within shared budget", record["elapsed_seconds"] <= 60 and record["peak_rss_mib"] <= 512)
        for key in ("all_requested_candidates_completed", "new_exact_solution_count", "new_ctm_solution_count", "error"):
            exact("actual construction summary " + key, summary[key], full[key])
        partitions = {key: json.loads((args.input_dir / filename).read_text(encoding="utf-8"))
                      for key, filename in (("inference", "inference-inputs.json"), ("train", "train-supervision.json"),
                                            ("tune", "tune-evaluation.json"))}
        readout = analyse(full, config, population, base, partitions, guard)
        for key, value in (("panel_count", 72), ("train_event_count", 8), ("tune_event_count", 4),
                           ("train_supervision_count", 48), ("tune_evaluation_count", 24),
                           ("calibration_events_generated", 0), ("locked_test_events_generated", 0)):
            exact("actual role summary " + key, summary[key], value)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and readout.get("all_requested_checks_passed") is True
    metadata = {"source_commit": args.source_commit, "environment": finite.environment(args.allocation_id),
                "scope": "T1_SAME_INFORMATION_TRAIN_TUNE_PREPARATION_ONLY", "error": error,
                "all_requested_checks_passed": complete, "all_independent_physical_checks_passed": complete,
                "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
                "formal_rplus_result_changed": False, "rw2700_enabled": False, "gp3_pinn_or_real_validation": False}
    finite.write_new(args.output_dir / "independent-readout.json", {**readout, **metadata})
    small = {k: v for k, v in readout.items() if k != "new_reference_physical_readout"}
    finite.write_new(args.output_dir / "independent-summary.json", {**small, **metadata,
                     "physical_readout_count": len(readout.get("new_reference_physical_readout", []))})
    print(json.dumps({"all_requested_checks_passed": complete, "event_count": readout.get("event_count"), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
