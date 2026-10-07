#!/usr/bin/env python3
"""Server-only bounded whole-panel resample--move traffic supply inference."""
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
from cascade_pinn.physics.tempered_supply_smc import supply_from_unit_latents, run_tempered_supply_smc
from cascade_pinn.physics.supply_probability import log_observation_likelihood
from cascade_pinn.observations.finite_supply_measurement import (
    candidate_prediction, candidate_targets, score_predictions,
)
from run_t1_independent_supply_probability import stages
from run_t1_two_signal_supply_loss_reference import load_design, write_new
from run_t1_two_signal_finite_measurement import environment

ACK = "ACK_SERVER_ONLY_T1_TEMPERED_SUPPLY_SMC"
POPULATION = ROOT / "configs/physics/t1_independent_supply_probability_development_design.json"


def json_line(handle, row):
    handle.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
    handle.flush()


def physical_key(parameters):
    return tuple(parameters[k] for k in ("onset_s", "a0", "t1_s", "a1", "t2_s"))


def select_inputs(contents, config):
    """Only the six canonical visible panels, never their evaluation labels."""
    selected = {}
    for row in contents["panels"]:
        if row["event_id"] != config["event_id"]:
            continue
        if set(row) != {"event_id", "role", "issue_time_s", "design_id", "observation_panel"}:
            raise ValueError("inference input contains non-input fields")
        key = str(row["issue_time_s"]), row["design_id"]
        if row["role"] != "tune" or key in selected:
            raise ValueError("canonical tuning input role or panel is duplicated")
        panel = row["observation_panel"]
        issue = float(Q(key[0]))
        if panel["issue_time_s"] != issue or panel["design_id"] != key[1]:
            raise ValueError("panel prediction time or observation scheme differs")
        if float(Q(panel["report"]["available_at_s"])) > issue:
            raise ValueError("report was not yet visible")
        if any(r["available_at_s"] > issue or r["observed_at_s"] > issue
               for r in panel["observations"]):
            raise ValueError("future detector information in inference")
        if any(r["available_at_s"] > issue or r["end_s"] > issue
               for r in panel["phase_history"]):
            raise ValueError("future executed phase in inference")
        selected[key] = panel
    expected = {(t, d) for t in config["issue_times_s"] for d in config["observation_designs"]}
    if set(selected) != expected:
        raise ValueError("canonical tuning input panel set differs")
    return selected


def check_design(config):
    """The one prospective experiment, not a configurable tuning interface."""
    b, m = config["budget"], config["method"]
    if (config["event_id"] != "TUNE_00" or config["particle_counts"] != [32, 64]
            or config["issue_times_s"] != ["1270", "1470", "2170"]
            or config["initial_prior_seed"] != 619041
            or config["move_seed_components"][0] != 619201
            or m["conditional_ess_target_fraction"] != .8
            or m["maximum_tempering_bridges"] != 16 or m["tempering_bisections"] != 40
            or m["resampling_ess_fraction"] != .5 or m["moves_per_bridge"] != 1
            or m["reflected_gaussian_sigma_per_latent"] != .1
            or m["independent_uniform_mixture_probability"] != .1
            or b["maximum_likelihood_callback_evaluations"] != 9792
            or b["maximum_new_continuous_solutions"] != 9792
            or b["maximum_new_ctm_solutions"] != 0
            or b["maximum_constructor_wall_seconds"] != 2700
            or b["maximum_independent_wall_seconds"] != 2700
            or b["maximum_wall_seconds_per_forward"] != 15
            or b["maximum_segments_and_root_events_per_forward"] != 20000
            or b["maximum_peak_rss_mib"] != 512 or b["threads"] != 1):
        raise ValueError("bounded SMC design differs from its prospective specification")


class ForwardCache:
    """Cache only small predictions and targets; stream full new physics to disk."""
    def __init__(self, reference, base, population, panels, handle, guard, peak):
        self.reference, self.base, self.population = reference, base, population
        self.observation_templates = {key: [{k: v for k, v in r.items() if k != "value"}
                                           for r in panel["observations"]]
                                      for key, panel in panels.items()}
        self.handle, self.guard, self.peak = handle, guard, peak
        self.cache, self.count = {}, 0

    def evaluate(self, latent):
        parameters = supply_from_unit_latents(latent, self.population["population"]["onset_s"])
        key = physical_key(parameters)
        if key in self.cache:
            return self.cache[key]
        self.guard()
        if self.count >= 9792:
            raise UnresolvedSerialReference("new physical solution allocation exhausted")
        forward_id = f"F{self.count:05d}"
        self.count += 1
        capacity_stages = stages(parameters, self.reference.horizon)
        caps = list(self.reference.node_caps)
        caps[3] = RateProfile(tuple(RateSegment(Q(s["start_s"]), Q(s["end_s"]),
            self.reference.links[0].capacity * Q(s["capacity_fraction"])) for s in capacity_stages))
        design = SerialDesign(self.reference.links, tuple(caps), self.reference.horizon, self.reference.signal_nodes)
        result = solve_serial_reference(design, SerialBudget(20000, 15., 512., self.peak))
        record = {**serial_boundary_record(result), "parameters": parameters,
                  "capacity_stages": capacity_stages, "new_exact_solution": True}
        json_line(self.handle, {"forward_id": forward_id, "parameters": parameters, "record": record})
        if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
            raise UnresolvedSerialReference("new physical reference unresolved: " + str(record["error"]))
        means = {key: [candidate_prediction(record, r, self.base) for r in observations]
                 for key, observations in self.observation_templates.items()}
        targets = {t: candidate_targets(record, t, self.population, self.base)
                   for t in self.population["issue_times_s"]}
        entry = {"forward_id": forward_id, "means": means, "targets": targets}
        self.cache[key] = entry
        self.guard()
        return entry


def target_records(latents, cache, issue):
    keys = [physical_key(supply_from_unit_latents(z)) for z in latents]
    return [cache[k]["forward_id"] for k in keys], [cache[k]["targets"][issue] for k in keys]


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("traffic SMC requires its declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    check_design(config)
    population = json.loads(POPULATION.read_text(encoding="utf-8"))
    base, _parameters, references = load_design(ROOT / population["base_design_path"])
    dataset = Path(config["dataset_run_dir"])
    panels = select_inputs(json.loads((dataset / config["input_path"]).read_text(encoding="utf-8")), config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, results, error, callback_count = monotonic(), [], None, 0
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 2700 or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise UnresolvedSerialReference("SMC construction exceeded 2700 s or 512 MiB")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log, \
         (args.output_dir / "forward-records.jsonl").open("x", encoding="utf-8") as physical, \
         (args.output_dir / "likelihood-calls.jsonl").open("x", encoding="utf-8") as calls, \
         (args.output_dir / "transitions.jsonl").open("x", encoding="utf-8") as transitions:
        cache = ForwardCache(references["NO_EVENT"], base, population, panels, physical, guard, peak)
        try:
            initial = np.random.default_rng(config["initial_prior_seed"]).random((64, 5))
            sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
            jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
            for issue_index, issue in enumerate(config["issue_times_s"]):
                for design_index, design_id in enumerate(config["observation_designs"]):
                    key, panel = (issue, design_id), panels[(issue, design_id)]
                    for n in config["particle_counts"]:
                        guard()
                        panel_id = f"{config['event_id']}:{issue}:{design_id}:N{n}"
                        local_calls = 0
                        def likelihood(latent):
                            nonlocal callback_count, local_calls
                            local_calls += 1
                            callback_count += 1
                            evidence = {"panel_id": panel_id, "call_index": local_calls,
                                "latent": latent.tolist(), "forward_id": None, "means": None,
                                "log_likelihood": None, "zero_likelihood": False, "error": None}
                            try:
                                guard()
                                if callback_count > 9792:
                                    raise UnresolvedSerialReference("global likelihood callback allocation exhausted")
                                forward = cache.evaluate(latent)
                                means = forward["means"][key]
                                value = log_observation_likelihood(panel["observations"], means,
                                                                   sigma=sigma, jam_density=jam)
                                evidence.update(forward_id=forward["forward_id"], means=means,
                                    log_likelihood=value if math.isfinite(value) else None,
                                    zero_likelihood=value == -math.inf)
                                json_line(calls, evidence)
                                return value
                            except Exception as exc:
                                evidence["error"] = {"type": type(exc).__name__, "message": str(exc)}
                                json_line(calls, evidence)
                                raise
                        sampler = run_tempered_supply_smc(likelihood, n_particles=n,
                            rng=np.random.default_rng(np.random.SeedSequence([619201, n, issue_index, design_index])),
                            evaluation_limit=min(n * 17, 9792 - callback_count), initial_latents=initial[:n],
                            trace_callback=lambda row: json_line(transitions, {"panel_id": panel_id, **row}))
                        row = {"panel_id": panel_id, "event_id": config["event_id"], "issue_time_s": issue,
                               "design_id": design_id, "n_particles": n, "sampler": sampler,
                               "issue_index": issue_index, "design_index": design_index,
                               "initial_seed": 619041, "move_seed": [619201, n, issue_index, design_index],
                               "forward_ids": [], "targets": [], "score": None}
                        if sampler["status"] == "COMPLETE":
                            row["forward_ids"], row["targets"] = target_records(sampler["latents"], cache.cache, issue)
                        results.append(row)
                        log.write(f"{datetime.now(timezone.utc).isoformat()} {panel_id} {sampler['status']} "
                                  f"callbacks={callback_count} forwards={cache.count}\n")
                        # A scientific support or bridge failure is retained and the
                        # other prescribed panels remain eligible; physical/time
                        # failures cannot consume fresh allocations in later panels.
                        if sampler["status"] in ("UNRESOLVED_LIKELIHOOD", "BUDGET_STOPPED"):
                            raise UnresolvedSerialReference(str(sampler["error"]))
            # Evaluation is first opened after every inference target, never
            # captured by the likelihood callback or particle proposals.
            labels = json.loads((dataset / config["evaluation_path"]).read_text(encoding="utf-8"))["targets"]
            truths = {(str(r["issue_time_s"]), r["design_id"]): r["evaluation_truth"] for r in labels
                      if r["event_id"] == config["event_id"] and r["role"] == "tune"}
            for row in results:
                if row["sampler"]["status"] == "COMPLETE":
                    row["score"] = score_predictions(row["targets"], row["sampler"]["weights"],
                                                       truths[(row["issue_time_s"], row["design_id"])])
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(results) == 12 and all(r["sampler"]["status"] == "COMPLETE" for r in results)
        metadata = {"scope": config["scope"], "source_commit": args.source_commit,
            "config_path": str(args.config), "environment": environment(args.allocation_id),
            "all_requested_checks_passed": complete, "all_requested_panels_completed": complete,
            "likelihood_callback_count": callback_count, "new_exact_solution_count": cache.count,
            "cached_physical_parameters": len(cache.cache), "new_ctm_solution_count": 0,
            "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024, "error": error,
            "scientific_status": "SMC_CONSTRUCTED_PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
            "formal_rplus_result_changed": False, "rw2700_enabled": False,
            "strong_r_calibration_pinn_or_real_validation": False}
        write_new(args.output_dir / "smc-readout.json", {**metadata, "panels": results})
        write_new(args.output_dir / "smc-summary.json", {**metadata, "panel_count": len(results),
            "panels": [{k: r[k] for k in ("panel_id", "event_id", "issue_time_s", "design_id", "n_particles")}
                       | {k: r["sampler"][k] for k in ("status", "beta", "evaluation_count", "ess", "unique_ancestors",
                            "unique_latents", "unique_supply_parameters", "atom_occupancy", "atom_probability",
                            "moves_attempted", "moves_accepted", "bridges", "support_conditioning", "error")}
                       | {"score": r["score"]} for r in results]})
        log.write(f"{datetime.now(timezone.utc).isoformat()} {metadata['scientific_status']}\n")
    print(json.dumps({k: metadata[k] for k in ("all_requested_checks_passed", "likelihood_callback_count",
                                               "new_exact_solution_count", "error")}))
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
