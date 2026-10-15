#!/usr/bin/env python3
"""One server-only supply SMC panel on the preserved U53 prior lattice."""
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
    build_supply_design, exact_observation_means, issue_prefix_horizons, select_inputs,
)
from cascade_pinn.observations.finite_supply_measurement import candidate_targets
from cascade_pinn.physics.lattice_supply_smc import initial_branch_lattice, lattice_bounds, run_lattice_branch
from cascade_pinn.physics.serial_signal_reference import (
    SerialBudget, UnresolvedSerialReference, serial_boundary_record, solve_serial_reference,
)
from cascade_pinn.physics.stratified_supply_smc import BRANCHES, DIMENSIONS, combine_branch_evidence, supply_from_branch_latents
from cascade_pinn.physics.supply_probability import log_observation_likelihood
from run_t1_stratified_supply_smc import EvidenceStreams, physical_key, prefix_key
from run_t1_two_signal_finite_measurement import environment
from run_t1_two_signal_supply_loss_reference import load_design, write_new

ACK = "ACK_SERVER_ONLY_T1_LATTICE_SUPPLY_SMC"
ISSUES = ["1270", "1470", "2170"]
DESIGNS = ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]


def panel_spec(index):
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < 12:
        raise ValueError("panel index must select exactly one of the twelve fixed panels")
    issue_index, remainder = divmod(index, 4)
    design_index, particle_index = divmod(remainder, 2)
    return issue_index, design_index, (32, 64)[particle_index]


def check_design(config):
    expected = {"particle_counts": [32, 64], "event_id": "TUNE_00", "issue_times_s": ISSUES,
                "observation_designs": DESIGNS, "initial_prior_seed": 619041,
                "input_path": "dataset-results/inference-inputs.json", "evaluation_labels_opened": False,
                "initial_draw_order": "ONE_GENERATOR_ZERO_THEN_POSITIVE_COORDINATE_COLUMNS_OF_64",
                "initial_32_is_prefix_of_initial_64_in_each_branch": True,
                "move_seed_components": [619201, "PARTICLE_COUNT", "ISSUE_INDEX", "DESIGN_INDEX", "BRANCH_INDEX"]}
    method = {"conditional_ess_target_fraction": .8, "maximum_tempering_bridges": 16,
              "tempering_bisections": 40, "resampling_ess_fraction": .5,
              "coordinate_sweeps_per_bridge": 1, "coordinate_step_width_fraction": "1/10",
              "independent_uniform_mixture_probability": .1}
    budget = {"panel_cb_per_particle": 114, "panel_forecast_per_particle": 2,
              "panel_new_continuous_per_particle": 116, "maximum_likelihood_callback_evaluations": 65664,
              "maximum_new_prefix_solutions": 65664, "maximum_new_full_horizon_solutions": 1152,
              "maximum_new_continuous_solutions": 66816, "maximum_new_ctm_solutions": 0,
              "maximum_constructor_wall_seconds": 16200, "maximum_independent_wall_seconds": 16200,
              "constructor_wall_seconds_by_particle_count": {"32": 900, "64": 1800},
              "independent_wall_seconds_by_particle_count": {"32": 900, "64": 1800},
              "maximum_wall_seconds_per_forward": 15, "maximum_segments_and_root_events_per_forward": 20000,
              "maximum_peak_rss_mib": 512, "threads": 1}
    if (any(config.get(k) != v for k, v in expected.items())
            or any(config["method"].get(k) != v for k, v in method.items())
            or any(config["budget"].get(k) != v for k, v in budget.items())
            or [(b["branch_id"], b["prior_mass"], b["dimension"]) for b in config["branches"]]
                != [("ZERO", .25, 3), ("POSITIVE", .75, 4)]):
        raise ValueError("new lattice SMC differs from the bounded numerical design")


def necessary_domain_observation(issue, panel, base, population):
    """Check the fixed physical premises before applying the late ZERO outer domain."""
    if issue != "2170":
        return None
    links, fd = base["computational_links"], base["fundamental_diagram"]
    if (Q(population["population"]["onset_s"]) != 1200
            or base["initial_state"] != "EMPTY_ALL_COMPUTATIONAL_LINKS"
            or links[-1]["link_id"] != "C_DOWN" or Q(links[-1]["length_m"]) != 125
            or Q(links[-1]["free_flow_time_s"]) != 9
            or Q(fd["free_flow_speed_m_per_s"]) != Q(125, 9)
            or Q(base["sink"]["supply_capacity_fraction"]) != 1
            or any(n["upstream_link"] == "C_DOWN" for n in base["nodes"])
            or not any(n["node_id"] == "I_INTERNAL" and n["type"] == "INTERNAL_POINT_CAPACITY"
                       and n["downstream_link"] == "C_DOWN" for n in base["nodes"])):
        raise ValueError("late ZERO necessary-domain physical premises differ")
    matched = [r for r in panel["observations"] if r["kind"] == "COUNT_INCREMENT"
               and r["channel_id"] == "COUNT_SINK" and r["node_index"] == len(links)
               and Q(str(r["interval_start_s"])) == 1530 and Q(str(r["observed_at_s"])) == 1545
               and Q(str(r["available_at_s"])) <= Q(issue)
               and (r.get("revised_at_s") is None or Q(str(r["revised_at_s"])) <= Q(issue))
               and math.isfinite(float(r["value"])) and float(r["value"]) > 0]
    if len(matched) != 1:
        raise ValueError("late ZERO necessary domain lacks its unique issue-visible positive sink count")
    return dict(matched[0])


class ForwardCache:
    """Panel-local small prediction cache; new exact curves are streamed once."""
    def __init__(self, reference, base, population, panels, streams, guard, peak, n_particles):
        self.reference, self.base, self.population, self.panels = reference, base, population, panels
        self.streams, self.guard, self.peak = streams, guard, peak
        self.horizons = issue_prefix_horizons(panels)
        self.callback_limit, self.forecast_limit = 114 * n_particles, 2 * n_particles
        self.prefix_cache, self.full_cache = {}, {}
        self.prefix_count, self.full_count, self.forecast_requests, self.callback_count = 0, 0, 0, 0
        self.prefix_cost, self.full_cost = 0., 0.

    def forward(self, parameters, horizon, kind, panel_id, key):
        self.guard()
        if kind == "PREFIX":
            if self.prefix_count >= self.callback_limit:
                raise UnresolvedSerialReference("panel causal prefix allocation exhausted")
            identifier = f"P{self.prefix_count:06d}"
            self.prefix_count += 1
        else:
            if self.full_count >= self.forecast_limit:
                raise UnresolvedSerialReference("panel full forecast allocation exhausted")
            identifier = f"F{self.full_count:06d}"
            self.full_count += 1
        design, stages = build_supply_design(self.reference, parameters, horizon)
        solution = solve_serial_reference(design, SerialBudget(20000, 15., 512., self.peak))
        record = serial_boundary_record(solution)
        self.streams.append("forward", {"panel_id": panel_id, "forward_id": identifier,
            "supply_parameters": parameters, "kind": kind, "horizon_s": str(horizon),
            "capacity_stages": stages, "cache_key": key, "record": record})
        if kind == "PREFIX":
            self.prefix_cost += record["elapsed_seconds"]
        else:
            self.full_cost += record["elapsed_seconds"]
        if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
            raise UnresolvedSerialReference("exact supply trajectory unresolved: " + str(record["error"]))
        return identifier, record, stages

    def prefix(self, parameters, issue, panel_id):
        key = prefix_key(parameters, self.horizons[issue])
        if key not in self.prefix_cache:
            identifier, record, _stages = self.forward(parameters, self.horizons[issue], "PREFIX", panel_id, key)
            means = {scheme: list(map(float, exact_observation_means(record, panel, self.base)))
                     for (time, scheme), panel in self.panels.items() if time == issue}
            self.prefix_cache[key] = {"forward_id": identifier, "means": means}
            self.guard()
        return self.prefix_cache[key]

    def callback(self, panel_id, branch_id, issue, scheme):
        index, panel = 0, self.panels[(issue, scheme)]
        sigma = float(Q(self.population["observation_model"]["density_sigma_veh_per_m"]))
        jam = float(Q(self.base["fundamental_diagram"]["jam_density_veh_per_m"]))
        def evaluate(latent):
            nonlocal index
            parameters = supply_from_branch_latents(branch_id, latent, self.population["population"]["onset_s"])
            row = {"panel_id": panel_id, "branch_id": branch_id, "call_index": index,
                "global_callback_index": self.callback_count, "latent": latent.tolist(), "parameters": parameters,
                "forward_id": None, "means": [], "log_likelihood": None, "zero_likelihood": False, "error": None}
            if self.callback_count >= self.callback_limit:
                raise UnresolvedSerialReference("panel visible callback allocation exhausted")
            index += 1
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
        if self.forecast_requests >= self.forecast_limit:
            raise UnresolvedSerialReference("panel retained-particle forecast allocation exhausted")
        self.forecast_requests += 1
        key = physical_key(parameters)
        if key not in self.full_cache:
            identifier, record, stages = self.forward(parameters, self.reference.horizon, "FULL", panel_id, key)
            record["capacity_stages"] = stages
            targets = {t: candidate_targets(record, t, self.population, self.base) for t in self.population["issue_times_s"]}
            self.full_cache[key] = {"forward_id": identifier, "targets": targets}
            self.guard()
        entry = self.full_cache[key]
        return entry["forward_id"], entry["targets"][issue]


def construct_panel(cache, streams, config, panel_index, initial):
    ii, di, n = panel_spec(panel_index)
    issue, scheme, identifier = ISSUES[ii], DESIGNS[di], f"P{panel_index:03d}"
    starts = dict(streams.counts)
    row = {"panel_id": identifier, "panel_index": panel_index, "event_id": config["event_id"],
        "issue_time_s": issue, "design_id": scheme, "n_particles": n, "initial_seed": 619041,
        "initial_draw_order": list(BRANCHES), "move_seed": {}, "branches": {}, "forecasts": [],
        "posterior": {"status": "PARTIAL", "targets": []}, "status": "PARTIAL", "error": None}
    try:
        for bi, branch in enumerate(BRANCHES):
            seed = [619201, n, ii, di, bi]
            row["move_seed"][branch] = seed
            def emit(event, b=branch):
                streams.append("transition", {"panel_id": identifier, "branch_id": b, **event})
            row["branches"][branch] = run_lattice_branch(cache.callback(identifier, branch, issue, scheme),
                branch_id=branch, n_particles=n, rng=np.random.default_rng(np.random.SeedSequence(seed)),
                evaluation_limit=n * (1 + 16 * DIMENSIONS[branch]), initial_lattice=initial[branch][:n],
                bounds=lattice_bounds(branch, int(issue)), trace_callback=emit)
            if row["branches"][branch]["status"] == "UNRESOLVED_LIKELIHOOD":
                raise UnresolvedSerialReference(row["branches"][branch]["error"])
        row["posterior"] = {**combine_branch_evidence(row["branches"]), "targets": []}
        if row["posterior"]["status"] == "COMPLETE":
            for branch in BRANCHES:
                for index, latent in enumerate(row["branches"][branch]["latents"]):
                    parameters = supply_from_branch_latents(branch, latent, cache.population["population"]["onset_s"])
                    forward_id, targets = cache.forecast(parameters, issue, identifier)
                    row["forecasts"].append({"branch_id": branch, "index": index, "forward_id": forward_id,
                                             "parameters": parameters, "targets": targets})
                    row["posterior"]["targets"].append(targets)
            row["status"] = "COMPLETE"
    except Exception as exc:
        row["error"] = {"type": type(exc).__name__, "message": str(exc)}
        row["posterior"]["status"] = "PARTIAL_FORECAST_OR_EVIDENCE"
    row.update(stream_ranges=streams.ranges(starts), new_prefix_cost_seconds=cache.prefix_cost,
               new_full_forecast_cost_seconds=cache.full_cost)
    return row


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("lattice traffic inference requires its declared server allocation")
    import resource
    import signal
    ii, di, n = panel_spec(args.panel_index)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    check_design(config)
    if args.dataset_dir.name != Path(config["dataset_run_dir"]).name:
        raise ValueError("inference dataset differs from the fixed development input")
    population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
    if Q(population["population"]["onset_s"]) != 1200:
        raise ValueError("fixed supply onset differs")
    base, _parameters, references = load_design(ROOT / config["base_design_path"])
    panels = select_inputs(json.loads((args.dataset_dir / config["input_path"]).read_text(encoding="utf-8")), config)
    premise = necessary_domain_observation(ISSUES[ii], panels[(ISSUES[ii], DESIGNS[di])], base, population)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, seconds = monotonic(), {32: 900, 64: 1800}[n]
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > seconds or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise UnresolvedSerialReference(f"lattice panel exceeded {seconds} s or 512 MiB")
    handles = {key: (args.output_dir / name).open("x", encoding="utf-8") for key, name in
               {"forward": "forward-records.jsonl", "likelihood": "likelihood-calls.jsonl", "transition": "transitions.jsonl"}.items()}
    streams = EvidenceStreams(handles)
    cache = ForwardCache(references["NO_EVENT"], base, population, panels, streams, guard, peak, n)
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        log.write(f"{datetime.now(timezone.utc).isoformat()} P{args.panel_index:03d} START\n")
        try:
            row = construct_panel(cache, streams, config, args.panel_index, initial_branch_lattice(int(ISSUES[ii]), 619041))
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            for handle in handles.values():
                handle.close()
        complete = row["error"] is None and row["status"] == "COMPLETE"
        metadata = {"scope": config["scope"], "source_commit": args.source_commit, "panel_index": args.panel_index,
            "environment": environment(args.allocation_id), "config_path": str(args.config), "event_id": config["event_id"],
            "dataset_run_dir": str(args.dataset_dir), "input_path": config["input_path"],
            "population_design_path": config["population_design_path"], "base_design_path": config["base_design_path"],
            "prefix_horizons_s": {t: str(h) for t, h in cache.horizons.items()}, "necessary_domain_observation": premise,
            "likelihood_callback_count": cache.callback_count, "new_prefix_solution_count": cache.prefix_count,
            "new_full_horizon_solution_count": cache.full_count, "full_forecast_request_count": cache.forecast_requests,
            "new_exact_solution_count": cache.prefix_count + cache.full_count, "new_ctm_solution_count": 0,
            "prefix_physical_cost_seconds": cache.prefix_cost, "full_physical_cost_seconds": cache.full_cost,
            "all_requested_checks_passed": complete, "error": row["error"], "elapsed_seconds": monotonic() - started,
            "peak_rss_mib": peak() / 1024, "stream_line_counts": streams.counts,
            "scientific_status": "LATTICE_SMC_PANEL_CONSTRUCTED_PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
            "numerical_agreement": None, "evaluation_labels_opened": False, "strong_r_calibration_or_pinn_claim": False,
            "new_dataset_or_labels_generated": False, "formal_rplus_result_changed": False, "rw2700_enabled": False}
        write_new(args.output_dir / "smc-readout.json", {**metadata, "panels": [row]})
        compact = {k: row[k] for k in ("panel_id", "panel_index", "issue_time_s", "design_id", "n_particles", "status", "error")}
        compact.update(branches={b: {k: v for k, v in r.items() if k not in
            ("latents", "lattice", "weights", "log_likelihood", "zero_likelihood_flags", "evaluated_flags", "ancestors", "bridges")}
            for b, r in row["branches"].items()}, branch_mass=row["posterior"].get("branch_mass"), forecast_count=len(row["forecasts"]))
        write_new(args.output_dir / "smc-summary.json", {**metadata, "panels": [compact]})
        log.write(f"{datetime.now(timezone.utc).isoformat()} {metadata['scientific_status']}\n")
    print(json.dumps({k: metadata[k] for k in ("all_requested_checks_passed", "scientific_status", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "dataset-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--panel-index", type=int, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
