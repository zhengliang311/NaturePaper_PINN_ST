#!/usr/bin/env python3
"""Server-only atom-stratified supply inference with causal LTM likelihoods."""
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
from cascade_pinn.observations.causal_supply_prefix import (
    build_supply_design, exact_observation_means, issue_prefix_horizons,
    select_inputs, supply_stages,
)
from cascade_pinn.observations.finite_supply_measurement import candidate_targets
from cascade_pinn.physics.serial_signal_reference import (
    SerialBudget, UnresolvedSerialReference, serial_boundary_record, solve_serial_reference,
)
from cascade_pinn.physics.stratified_supply_smc import (
    BRANCHES, DIMENSIONS, combine_branch_evidence, run_branch_smc, supply_from_branch_latents,
)
from cascade_pinn.physics.supply_probability import log_observation_likelihood
from run_t1_two_signal_finite_measurement import environment
from run_t1_two_signal_supply_loss_reference import load_design, write_new

ACK = "ACK_SERVER_ONLY_T1_STRATIFIED_SUPPLY_SMC"
PARAMETER_KEYS = ("onset_s", "a0", "t1_s", "a1", "t2_s")


def check_design(config):
    b, m = config["budget"], config["method"]
    expected = {"maximum_likelihood_callback_evaluations": 19584,
        "maximum_new_prefix_solutions": 19584, "maximum_new_full_horizon_solutions": 1152,
        "maximum_new_continuous_solutions": 20736, "maximum_new_ctm_solutions": 0,
        "maximum_constructor_wall_seconds": 5400, "maximum_independent_wall_seconds": 5400,
        "maximum_wall_seconds_per_forward": 15, "maximum_segments_and_root_events_per_forward": 20000,
        "maximum_peak_rss_mib": 512, "threads": 1}
    settings = {"conditional_ess_target_fraction": .8, "maximum_tempering_bridges": 16,
        "tempering_bisections": 40, "resampling_ess_fraction": .5, "moves_per_bridge": 1,
        "reflected_gaussian_sigma_per_latent": .1, "independent_uniform_mixture_probability": .1}
    if (any(b.get(k) != v for k, v in expected.items()) or any(m.get(k) != v for k, v in settings.items())
            or config["particle_counts"] != [32, 64] or config["event_id"] != "TUNE_00"
            or config["issue_times_s"] != ["1270", "1470", "2170"]
            or config["observation_designs"] != ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]
            or config["initial_prior_seed"] != 619041 or config["move_seed_components"][0] != 619201
            or [(v["branch_id"], v["prior_mass"], v["dimension"]) for v in config["branches"]]
                != [("ZERO", .25, 3), ("POSITIVE", .75, 4)]
            or config["input_path"] != "dataset-results/inference-inputs.json"
            or config["evaluation_labels_opened"]):
        raise ValueError("atom-stratified inference differs from its fixed finite numerical design")


def physical_key(parameters):
    return tuple(parameters[k] for k in PARAMETER_KEYS)


def prefix_key(parameters, horizon):
    return str(horizon), tuple(tuple(s[k] for k in ("start_s", "end_s", "capacity_fraction"))
                              for s in supply_stages(parameters, horizon))


def initial_branch_particles(seed=619041):
    rng = np.random.default_rng(seed)
    return {branch: rng.random((64, DIMENSIONS[branch])) for branch in BRANCHES}


class EvidenceStreams:
    def __init__(self, handles):
        self.handles, self.counts = handles, {key: 0 for key in handles}

    def append(self, kind, row):
        self.handles[kind].write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
        self.handles[kind].flush()
        self.counts[kind] += 1

    def ranges(self, starts):
        return {k: [starts[k], self.counts[k]] for k in self.counts}


class ForwardCache:
    """Stream each new exact solution and retain only its small predicted values."""
    def __init__(self, reference, base, population, panels, streams, guard, peak):
        self.reference, self.base, self.population, self.panels = reference, base, population, panels
        self.streams, self.guard, self.peak = streams, guard, peak
        self.horizons = issue_prefix_horizons(panels)
        self.prefix_cache, self.full_cache = {}, {}
        self.prefix_count, self.full_count, self.forecast_requests = 0, 0, 0
        self.callback_count, self.prefix_cost, self.full_cost = 0, 0., 0.

    def forward(self, parameters, horizon, kind, panel_id, key):
        self.guard()
        if kind == "PREFIX":
            if self.prefix_count == 19584:
                raise UnresolvedSerialReference("new causal prefix allocation exhausted")
            forward_id = f"P{self.prefix_count:06d}"
            self.prefix_count += 1
        else:
            if self.full_count == 1152:
                raise UnresolvedSerialReference("new full forecast allocation exhausted")
            forward_id = f"F{self.full_count:06d}"
            self.full_count += 1
        design, stages = build_supply_design(self.reference, parameters, horizon)
        solution = solve_serial_reference(design, SerialBudget(20000, 15., 512., self.peak))
        record = serial_boundary_record(solution)
        self.streams.append("forward", {"panel_id": panel_id, "forward_id": forward_id,
            "supply_parameters": parameters, "kind": kind, "horizon_s": str(horizon),
            "capacity_stages": stages, "cache_key": key, "record": record})
        if kind == "PREFIX":
            self.prefix_cost += record["elapsed_seconds"]
        else:
            self.full_cost += record["elapsed_seconds"]
        if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
            raise UnresolvedSerialReference("exact supply trajectory unresolved: " + str(record["error"]))
        return forward_id, record, stages

    def prefix(self, parameters, issue, panel_id):
        key = prefix_key(parameters, self.horizons[issue])
        if key not in self.prefix_cache:
            forward_id, record, _stages = self.forward(parameters, self.horizons[issue], "PREFIX", panel_id, key)
            means = {scheme: list(map(float, exact_observation_means(record, panel, self.base)))
                     for (time, scheme), panel in self.panels.items() if time == issue}
            self.prefix_cache[key] = {"forward_id": forward_id, "means": means}
            self.guard()
        return self.prefix_cache[key]

    def callback(self, panel_id, branch_id, issue, scheme):
        index = 0
        panel = self.panels[(issue, scheme)]
        sigma = float(Q(self.population["observation_model"]["density_sigma_veh_per_m"]))
        jam = float(Q(self.base["fundamental_diagram"]["jam_density_veh_per_m"]))
        def evaluate(latent):
            nonlocal index
            parameters = supply_from_branch_latents(branch_id, latent, self.population["population"]["onset_s"])
            row = {"panel_id": panel_id, "branch_id": branch_id, "call_index": index,
                "global_callback_index": self.callback_count, "latent": latent.tolist(), "parameters": parameters,
                "forward_id": None, "means": [], "log_likelihood": None, "zero_likelihood": False, "error": None}
            index += 1
            if self.callback_count >= 19584:
                raise UnresolvedSerialReference("visible likelihood callback allocation exhausted")
            self.callback_count += 1
            try:
                self.guard()
                entry = self.prefix(parameters, issue, panel_id)
                row["forward_id"], row["means"] = entry["forward_id"], entry["means"][scheme]
                value = log_observation_likelihood(panel["observations"], row["means"], sigma=sigma, jam_density=jam)
                if math.isnan(value) or value == math.inf:
                    raise ValueError("original likelihood is neither finite nor negative infinity")
                row["log_likelihood"] = value if math.isfinite(value) else None
                row["zero_likelihood"] = value == -math.inf
                self.streams.append("likelihood", row)
                return value
            except Exception as exc:
                row["error"] = {"type": type(exc).__name__, "message": str(exc)}
                self.streams.append("likelihood", row)
                raise
        return evaluate

    def forecast(self, parameters, issue, panel_id):
        self.guard()
        if self.forecast_requests >= 1152:
            raise UnresolvedSerialReference("retained-particle full forecast allocation exhausted")
        self.forecast_requests += 1
        key = physical_key(parameters)
        if key not in self.full_cache:
            forward_id, record, stages = self.forward(parameters, self.reference.horizon, "FULL", panel_id, key)
            record["capacity_stages"] = stages
            targets = {t: candidate_targets(record, t, self.population, self.base)
                       for t in self.population["issue_times_s"]}
            self.full_cache[key] = {"forward_id": forward_id, "targets": targets}
            self.guard()
        entry = self.full_cache[key]
        return entry["forward_id"], entry["targets"][issue]


def construct_panel(cache, streams, config, initial, panel_id, issue_index, design_index, n_particles):
    issue, scheme = config["issue_times_s"][issue_index], config["observation_designs"][design_index]
    starts = dict(streams.counts)
    row = {"panel_id": panel_id, "event_id": config["event_id"], "issue_time_s": issue, "design_id": scheme,
        "n_particles": n_particles, "initial_seed": 619041, "initial_draw_order": list(BRANCHES),
        "move_seed": {}, "branches": {}, "forecasts": [], "posterior": {"status": "PARTIAL", "targets": []},
        "status": "PARTIAL", "error": None}
    costs_before = [cache.prefix_cost, cache.full_cost]
    try:
        for branch_index, branch in enumerate(BRANCHES):
            seed = [619201, n_particles, issue_index, design_index, branch_index]
            row["move_seed"][branch] = seed
            def emit(event, b=branch):
                streams.append("transition", {"panel_id": panel_id, "branch_id": b, **event})
            row["branches"][branch] = run_branch_smc(cache.callback(panel_id, branch, issue, scheme),
                branch_id=branch, n_particles=n_particles, rng=np.random.default_rng(np.random.SeedSequence(seed)),
                evaluation_limit=17 * n_particles, initial_latents=initial[branch][:n_particles], trace_callback=emit)
            if row["branches"][branch]["status"] == "UNRESOLVED_LIKELIHOOD":
                raise UnresolvedSerialReference(row["branches"][branch]["error"])
        row["posterior"] = {**combine_branch_evidence(row["branches"]), "targets": []}
        if row["posterior"]["status"] == "COMPLETE":
            for branch in BRANCHES:
                for index, latent in enumerate(row["branches"][branch]["latents"]):
                    parameters = supply_from_branch_latents(branch, latent, cache.population["population"]["onset_s"])
                    forward_id, targets = cache.forecast(parameters, issue, panel_id)
                    row["forecasts"].append({"branch_id": branch, "index": index, "forward_id": forward_id,
                                             "parameters": parameters, "targets": targets})
                    row["posterior"]["targets"].append(targets)
            row["status"] = "COMPLETE"
    except Exception as exc:
        row["error"] = {"type": type(exc).__name__, "message": str(exc)}
        row["posterior"]["status"] = "PARTIAL_FORECAST_OR_EVIDENCE"
    finally:
        row["stream_ranges"] = streams.ranges(starts)
        row["new_prefix_cost_seconds"] = cache.prefix_cost - costs_before[0]
        row["new_full_forecast_cost_seconds"] = cache.full_cost - costs_before[1]
    return row


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("stratified traffic inference requires its declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    check_design(config)
    population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
    base, _parameters, references = load_design(ROOT / config["base_design_path"])
    panels = select_inputs(json.loads((args.dataset_dir / config["input_path"]).read_text(encoding="utf-8")), config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    (args.output_dir / "panels").mkdir()
    started, results, error = monotonic(), [], None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 5400 or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise UnresolvedSerialReference("new stratified SMC exceeded 5400 s or 512 MiB")
    handles = {key: (args.output_dir / name).open("x", encoding="utf-8")
               for key, name in {"forward": "forward-records.jsonl", "likelihood": "likelihood-calls.jsonl",
                                 "transition": "transitions.jsonl"}.items()}
    streams = EvidenceStreams(handles)
    cache = ForwardCache(references["NO_EVENT"], base, population, panels, streams, guard, peak)
    initial = initial_branch_particles()
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            for issue_index in range(3):
                for design_index in range(2):
                    for n_particles in config["particle_counts"]:
                        guard()
                        panel_id = f"P{len(results):03d}"
                        log.write(f"{datetime.now(timezone.utc).isoformat()} {panel_id} START\n")
                        row = construct_panel(cache, streams, config, initial, panel_id, issue_index,
                                              design_index, n_particles)
                        results.append(row)
                        write_new(args.output_dir / "panels" / (panel_id + ".json"), row)
                        log.write(f"{datetime.now(timezone.utc).isoformat()} {panel_id} {row['status']}\n")
                        if row["error"] is not None:
                            raise UnresolvedSerialReference(str(row["error"]))
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            for handle in handles.values():
                handle.close()
        complete = error is None and len(results) == 12 and all(p["status"] == "COMPLETE" for p in results)
        metadata = {"scope": config["scope"], "source_commit": args.source_commit,
            "environment": environment(args.allocation_id), "config_path": str(args.config),
            "event_id": config["event_id"], "dataset_run_dir": str(args.dataset_dir), "input_path": config["input_path"],
            "population_design_path": config["population_design_path"], "base_design_path": config["base_design_path"],
            "prefix_horizons_s": {t: str(h) for t, h in cache.horizons.items()},
            "likelihood_callback_count": cache.callback_count, "new_prefix_solution_count": cache.prefix_count,
            "new_full_horizon_solution_count": cache.full_count, "full_forecast_request_count": cache.forecast_requests,
            "new_exact_solution_count": cache.prefix_count + cache.full_count, "new_ctm_solution_count": 0,
            "prefix_physical_cost_seconds": cache.prefix_cost, "full_physical_cost_seconds": cache.full_cost,
            "all_requested_checks_passed": complete, "error": error, "elapsed_seconds": monotonic() - started,
            "peak_rss_mib": peak() / 1024, "stream_line_counts": streams.counts,
            "scientific_status": "STRATIFIED_SMC_CONSTRUCTED_PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
            "numerical_agreement": None, "evaluation_labels_opened": False,
            "strong_r_calibration_or_pinn_claim": False, "new_dataset_or_labels_generated": False,
            "formal_rplus_result_changed": False, "rw2700_enabled": False}
        write_new(args.output_dir / "smc-readout.json", {**metadata, "panels": results})
        compact = [{k: p[k] for k in ("panel_id", "issue_time_s", "design_id", "n_particles", "status", "error")}
                   | {"branches": {b: {k: v for k, v in r.items() if k not in
                      ("latents", "weights", "log_likelihood", "zero_likelihood_flags", "evaluated_flags", "ancestors", "bridges")}
                      for b, r in p["branches"].items()}, "branch_mass": p["posterior"].get("branch_mass"),
                      "forecast_count": len(p["forecasts"]), "new_prefix_cost_seconds": p["new_prefix_cost_seconds"],
                      "new_full_forecast_cost_seconds": p["new_full_forecast_cost_seconds"]} for p in results]
        write_new(args.output_dir / "smc-summary.json", {**metadata, "panels": compact})
        log.write(f"{datetime.now(timezone.utc).isoformat()} {metadata['scientific_status']}\n")
    print(json.dumps({k: metadata[k] for k in ("all_requested_checks_passed", "scientific_status", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "dataset-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
