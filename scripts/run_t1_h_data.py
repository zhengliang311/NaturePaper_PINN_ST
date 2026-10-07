#!/usr/bin/env python3
"""Server-only bounded conservative learned proposal and direct marginal fitting."""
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
from cascade_pinn.observations.same_information_features import build_feature_schema, encode_visible_panel
from cascade_pinn.observations.direct_marginal_ridge import fit_direct_marginals, predict_direct_marginals
from cascade_pinn.observations.learned_supply_proposal import (
    training_supply_labels, fit_supply_proposal, proposal_context,
    draw_supply_proposals, proposal_parameters, importance_weights,
)
from cascade_pinn.observations.finite_supply_measurement import candidate_prediction, candidate_targets, score_predictions
from cascade_pinn.physics.supply_probability import log_observation_likelihood
from cascade_pinn.physics.serial_signal_reference import (
    RateProfile, RateSegment, SerialBudget, SerialDesign, solve_serial_reference,
    serial_boundary_record, UnresolvedSerialReference,
)
from run_t1_independent_supply_probability import stages
from run_t1_two_signal_supply_loss_reference import load_design, write_new
from run_t1_two_signal_finite_measurement import environment

ACK = "ACK_SERVER_ONLY_T1_H_DATA"
COMPONENTS = ("state", "severity", "recovery")


def json_values(value):
    if isinstance(value, np.ndarray):
        return json_values(value.tolist())
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {k: json_values(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_values(v) for v in value]
    return value


def targets_vector(row):
    if [len(row[c]) for c in COMPONENTS] != [3, 1, 3]:
        raise ValueError("the seven declared normalized targets differ")
    values = [v for c in COMPONENTS for v in row[c]]
    if any(v is None or not math.isfinite(v) or not 0 <= v <= 1 for v in values):
        raise ValueError("training targets must be complete normalized values")
    return values


def vector_targets(row):
    return {"state": list(row[:3]), "severity": [row[3]], "recovery": list(row[4:])}


def ordered_inputs(contents, config):
    """Canonical role/panel selection, before any labels enter fitting."""
    info = config["information"]
    result = {}
    for row in contents["panels"]:
        if set(row) != {"event_id", "role", "issue_time_s", "design_id", "observation_panel"}:
            raise ValueError("non-input fields in inference records")
        key = (row["event_id"], str(row["issue_time_s"]), row["design_id"])
        if key in result:
            raise ValueError("duplicated event input panel")
        panel = row["observation_panel"]
        if panel["issue_time_s"] != float(Q(key[1])) or panel["design_id"] != key[2]:
            raise ValueError("input time or observation scheme differs")
        result[key] = row
    ordered = {"train": [], "tune": []}
    for role, count, prefix in (("train", 8, "TRAIN"), ("tune", 4, "TUNE")):
        for i in range(count):
            for t in info["issue_times_s"]:
                for d in info["observation_designs"]:
                    key = (f"{prefix}_{i:02d}", t, d)
                    if key not in result or result[key]["role"] != role:
                        raise ValueError("registered train/tune event panel is missing or differs")
                    ordered[role].append(result[key])
    if len(result) != 72:
        raise ValueError("only the prescribed 72 input panels are eligible")
    return ordered


def fit_models(inputs, labels, supply, schema, ridge=1.):
    """Shared training features/labels; tune labels are not an argument."""
    train = inputs["train"]
    keys = [(r["event_id"], str(r["issue_time_s"]), r["design_id"]) for r in train]
    target_map = {}
    for row in labels["targets"]:
        key = row["event_id"], str(row["issue_time_s"]), row["design_id"]
        if row["role"] != "train" or key in target_map:
            raise ValueError("training supervision role or duplicate differs")
        target_map[key] = targets_vector(row["evaluation_truth"])
    if set(target_map) != set(keys):
        raise ValueError("training supervision does not match all 48 training panels")
    supply_map = {r["event_id"]: r for r in supply["labels"]}
    if set(supply_map) != {r["event_id"] for r in train}:
        raise ValueError("shared supply labels differ from the eight training events")
    x = np.asarray([encode_visible_panel(r["observation_panel"], schema) for r in train])
    y = np.asarray([target_map[k] for k in keys])
    atom = np.asarray([supply_map[k[0]]["initial_zero_atom"] for k in keys], bool)
    units = np.asarray([[np.nan if v is None else v for v in supply_map[k[0]]["unit_supply"]]
                        for k in keys])
    auxiliary = np.column_stack((atom.astype(float), units))
    h = fit_supply_proposal(x, atom, units, ridge=ridge)
    data = fit_direct_marginals(x, y, [k[0] for k in keys], ridge=ridge,
                               auxiliary_targets=auxiliary)
    return {"schema": schema, "train_keys": keys, "train_features": x.tolist(),
            "train_targets": y.tolist(), "train_auxiliary": [
                [None if not math.isfinite(v) else float(v) for v in row] for row in auxiliary],
            "h_model": h, "data_model": data}


def physical_key(p):
    return tuple(p[k] for k in ("onset_s", "a0", "t1_s", "a1", "t2_s"))


class ForwardCache:
    """One new exact solution per tuple; only small predictions remain in memory."""
    def __init__(self, reference, base, population, templates, handle, guard, peak):
        self.reference, self.base, self.population = reference, base, population
        self.templates = {key: [{k: v for k, v in r.items() if k != "value"}
                                for r in panel["observations"]] for key, panel in templates.items()}
        self.handle, self.guard, self.peak = handle, guard, peak
        self.cache, self.count, self.written = {}, 0, 0

    def evaluate(self, parameters):
        key = physical_key(parameters)
        if key in self.cache:
            return self.cache[key]
        self.guard()
        if self.count >= 768:
            raise UnresolvedSerialReference("768 new solution budget exhausted")
        identifier = f"F{self.count:05d}"
        self.count += 1
        capacity_stages = stages(parameters, self.reference.horizon)
        caps = list(self.reference.node_caps)
        caps[3] = RateProfile(tuple(RateSegment(Q(s["start_s"]), Q(s["end_s"]),
            self.reference.links[0].capacity * Q(s["capacity_fraction"])) for s in capacity_stages))
        design = SerialDesign(self.reference.links, tuple(caps), self.reference.horizon, self.reference.signal_nodes)
        result = solve_serial_reference(design, SerialBudget(20000, 15., 512., self.peak))
        record = {**serial_boundary_record(result), "parameters": parameters,
                  "capacity_stages": capacity_stages, "new_exact_solution": True}
        self.handle.write(json.dumps({"forward_id": identifier, "parameters": parameters, "record": record},
                                     separators=(",", ":"), allow_nan=False) + "\n")
        self.handle.flush()
        self.written += 1
        if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
            raise UnresolvedSerialReference("new physical reference unresolved: " + str(record["error"]))
        entry = {"forward_id": identifier,
            "means": {k: [candidate_prediction(record, row, self.base) for row in rows]
                      for k, rows in self.templates.items()},
            "targets": {t: candidate_targets(record, t, self.population, self.base)
                        for t in self.population["issue_times_s"]}}
        self.cache[key] = entry
        self.guard()
        return entry


def fold_scores(panels):
    """Equal six panels then equal four mother events; never delete refusals."""
    result = {}
    for model in ("h", "data"):
        events = []
        for i in range(4):
            identifier = f"TUNE_{i:02d}"
            values = [r["score"][model] for r in panels if r["event_id"] == identifier]
            complete = len(values) == 6 and all(s is not None and s["status"] == "EVALUABLE" for s in values)
            events.append({"event_id": identifier, "status": "EVALUABLE" if complete else "NOT_EVALUABLE",
                "mean_three_component_crps": math.fsum(s["three_component_crps"] for s in values) / 6 if complete else None,
                "component_mean_crps": {c: math.fsum(s["component_scores"][c]["mean_crps"] for s in values) / 6
                                        for c in COMPONENTS} if complete else None})
        complete = all(r["status"] == "EVALUABLE" for r in events)
        result[model] = {"status": "EVALUABLE" if complete else "NOT_EVALUABLE", "events": events,
            "mean_three_component_crps": math.fsum(r["mean_three_component_crps"] for r in events) / 4 if complete else None,
            "component_mean_crps": {c: math.fsum(r["component_mean_crps"][c] for r in events) / 4
                                    for c in COMPONENTS} if complete else None}
    return result


def check_design(config):
    b, h, data, info = config["budget"], config["models"]["h"], config["models"]["data"], config["information"]
    if (info["train_event_count"] != 8 or info["tune_event_count"] != 4
            or info["issue_times_s"] != ["1270", "1470", "2170"]
            or info["observation_designs"] != ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]
            or config["models"]["common_ridge"] != 1 or config["models"]["parameter_search_count"] != 0
            or h["proposals_per_panel"] != 32 or h["proposal_seed_entropy"] != 620401
            or h["logit_training_clip"] != .0001 or h["logit_mean_bound"] != 6
            or h["gate_probability_bounds"] != [.05, .95] or h["logit_standard_deviation"] != 1.5
            or h["prior_mixture_probability"] != .1 or data["traffic_solver_calls"] != 0
            or b["threads"] != 1 or b["maximum_tuning_panels"] != 24
            or b["maximum_new_continuous_solutions"] != 768 or b["maximum_new_ctm_solutions"] != 0
            or b["maximum_construction_wall_seconds"] != 1800 or b["maximum_independent_wall_seconds"] != 1800
            or b["maximum_wall_seconds_per_forward"] != 15
            or b["maximum_segments_and_root_events_per_forward"] != 20000
            or b["maximum_peak_rss_mib"] != 512):
        raise ValueError("bounded H/data design differs from its prospective specification")


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("H/data fitting and traffic inference require their declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    check_design(config)
    population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
    base, _, references = load_design(ROOT / population["base_design_path"])
    dataset, info = Path(config["dataset_run_dir"]), config["information"]
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, panels, model_record, error, cache = monotonic(), [], {}, None, None
    training_seconds = inference_seconds = evaluation_seconds = None
    inference_finished = labels_first_open = None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 1800 or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise UnresolvedSerialReference("H/data construction exceeded 1800 s or 512 MiB")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log, \
         (args.output_dir / "forward-records.jsonl").open("x", encoding="utf-8") as physical:
        try:
            receipt = json.loads((dataset / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
            if (receipt["source_commit"] != config["dataset_source_commit"]
                    or not receipt["all_requested_checks_passed"] or receipt["error"] is not None):
                raise ValueError("the completed dataset receipt differs; no old physical replay")
            inputs = ordered_inputs(json.loads((dataset / info["input_path"]).read_text(encoding="utf-8")), config)
            train_labels = json.loads((dataset / info["train_target_path"]).read_text(encoding="utf-8"))
            events = json.loads((dataset / "dataset-results/dataset-readout.json").read_text(encoding="utf-8"))["events"]
            supply = training_supply_labels(events)
            del events
            write_new(args.output_dir / "train-supply-supervision.json", supply)
            schema = build_feature_schema(population, base)
            fit_started = monotonic()
            model_record = fit_models(inputs, train_labels, supply, schema, config["models"]["common_ridge"])
            training_seconds = monotonic() - fit_started
            guard()
            templates = {(str(r["issue_time_s"]), r["design_id"]): r["observation_panel"]
                         for r in inputs["tune"] if r["event_id"] == "TUNE_00"}
            cache = ForwardCache(references["NO_EVENT"], base, population, templates, physical, guard, peak)
            sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
            jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
            inference_started = monotonic()
            for input_row in inputs["tune"]:
                event, issue, design_id = input_row["event_id"], str(input_row["issue_time_s"]), input_row["design_id"]
                panel = input_row["observation_panel"]
                x = encode_visible_panel(panel, schema)
                indices = [int(event.split("_")[1]), info["issue_times_s"].index(issue), info["observation_designs"].index(design_id)]
                row = {"panel_id": f"{event}:{issue}:{design_id}", "event_id": event,
                       "issue_time_s": issue, "design_id": design_id, "context": None, "proposals": [],
                       "posterior": None, "data": None, "score": {"h": None, "data": None}, "error": None}
                panels.append(row)
                log.write(f"{datetime.now(timezone.utc).isoformat()} {row['panel_id']} START\n")
                data_started = monotonic()
                direct = predict_direct_marginals(model_record["data_model"], x[None, :])
                row["data"] = {"atoms": direct["atoms"][0].tolist(), "weights": direct["weights"].tolist(),
                               "means": direct["means"][0].tolist(),
                               "auxiliary_means": {str(k): float(v[0]) for k, v in direct.get("auxiliary_means", {}).items()}}
                row["data_seconds"] = monotonic() - data_started
                h_started = monotonic()
                context = proposal_context(model_record["h_model"], x)
                row["context"] = json_values(context)
                proposals = draw_supply_proposals(context, np.random.default_rng(np.random.SeedSequence([620401, *indices])), 32)
                for proposal in proposals:
                    entry = {**proposal, "parameters": proposal_parameters(proposal), "forward_id": None,
                             "means": None, "targets": None, "log_likelihood": None, "zero_likelihood": False, "error": None}
                    row["proposals"].append(entry)
                    try:
                        forward = cache.evaluate(entry["parameters"])
                        means = forward["means"][(issue, design_id)]
                        value = log_observation_likelihood(panel["observations"], means, sigma=sigma, jam_density=jam)
                        entry.update(forward_id=forward["forward_id"], means=means, targets=forward["targets"][issue],
                                     log_likelihood=value if math.isfinite(value) else None,
                                     zero_likelihood=value == -math.inf)
                        guard()
                    except Exception as exc:
                        entry["error"] = row["error"] = {"type": type(exc).__name__, "message": str(exc)}
                        raise
                posterior = importance_weights(proposals, [-math.inf if p["zero_likelihood"] else p["log_likelihood"]
                                                           for p in row["proposals"]])
                posterior["unique_supply_parameters"] = len({physical_key(p["parameters"]) for p in row["proposals"]})
                posterior["atom_probability"] = (math.fsum(w for w, p in zip(posterior["weights"], proposals)
                    if p["initial_zero_atom"]) if posterior["weights"] is not None else None)
                row["posterior"] = posterior
                row["h_seconds"] = monotonic() - h_started
                guard()
                log.write(f"{datetime.now(timezone.utc).isoformat()} {row['panel_id']} {posterior['status']} "
                          f"ess={posterior['ess']} forwards={cache.count}\n")
            inference_seconds = monotonic() - inference_started
            inference_finished = monotonic() - started
            labels_first_open = monotonic() - started
            evaluation_started = monotonic()
            labels = json.loads((dataset / info["tune_target_path"]).read_text(encoding="utf-8"))["targets"]
            truths = {(r["event_id"], str(r["issue_time_s"]), r["design_id"]): r["evaluation_truth"]
                      for r in labels if r["role"] == "tune"}
            if len(truths) != 24:
                raise ValueError("tuning evaluation labels differ from the 24 panels")
            for row in panels:
                truth = truths[(row["event_id"], row["issue_time_s"], row["design_id"])]
                posterior = row["posterior"]
                if posterior["status"] == "EVALUABLE":
                    row["score"]["h"] = score_predictions([p["targets"] for p in row["proposals"]], posterior["weights"], truth)
                row["score"]["data"] = score_predictions([vector_targets(a) for a in row["data"]["atoms"]], row["data"]["weights"], truth)
            evaluation_seconds = monotonic() - evaluation_started
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        inference_complete = inference_finished is not None and len(panels) == 24
        complete = error is None and inference_complete and labels_first_open is not None
        metadata = {"scope": config["scope"], "source_commit": args.source_commit,
            "dataset_source_commit": config["dataset_source_commit"], "environment": environment(args.allocation_id),
            "all_requested_checks_passed": complete, "all_requested_panels_completed": complete,
            "all_inference_panels_completed": inference_complete,
            "evaluation_labels_opened": labels_first_open is not None,
            "evaluation_labels_opened_after_inference": labels_first_open is not None and inference_complete,
            "all_inference_complete_elapsed_seconds": inference_finished,
            "evaluation_labels_first_open_elapsed_seconds": labels_first_open,
            "new_exact_solution_count": cache.count if cache else 0,
            "streamed_physical_records": cache.written if cache else 0,
            "cached_physical_parameters": len(cache.cache) if cache else 0, "new_ctm_solution_count": 0,
            "training_seconds": training_seconds, "inference_seconds": inference_seconds, "evaluation_seconds": evaluation_seconds,
            "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024, "error": error,
            "scientific_status": "H_DATA_CONSTRUCTED_PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
            "formal_rplus_result_changed": False, "rw2700_enabled": False,
            "strong_r_calibration_pinn_or_real_validation": False}
        write_new(args.output_dir / "model-record.json", json_values({**metadata, **model_record}))
        aggregate = fold_scores(panels)
        write_new(args.output_dir / "h-data-readout.json", {**metadata, "panels": panels, "aggregate": aggregate})
        small = [{k: r[k] for k in ("panel_id", "event_id", "issue_time_s", "design_id", "score", "error")}
                 | {"posterior": r["posterior"], "proposal_count": len(r["proposals"]),
                    "h_seconds": r.get("h_seconds"), "data_seconds": r.get("data_seconds")} for r in panels]
        # Large posterior weights stay in the complete record; small diagnostics suffice locally.
        for row in small:
            if row["posterior"] is not None:
                row["posterior"] = {k: v for k, v in row["posterior"].items() if k != "weights"}
        write_new(args.output_dir / "h-data-summary.json", {**metadata, "panel_count": len(panels), "panels": small, "aggregate": aggregate})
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
