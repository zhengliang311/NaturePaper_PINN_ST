#!/usr/bin/env python3
"""Independent server readout of same-information H and data development.

No constructor, feature encoder or fitted-estimator implementation is imported.
Only new streamed forward trajectories are physically checked; the completed
training/tuning dataset is used through its receipt and role-separated files.
Artificial tests exercise finite arrays and hand-set probability arithmetic.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
import json
import math
import os
from pathlib import Path
import platform
from time import monotonic

import numpy as np

import analyze_t1_independent_supply_probability as probability
from analyze_t1_two_signal_supply_loss_reference import verify_reference_arm

ROOT = Path(__file__).resolve().parents[1]
finite, need, equal = probability.finite, probability.need, probability.equal
DATASET_SOURCE = "6a18a97b8e36789346d57c7cce95609b973998fe"
COMPONENTS = ("state", "severity", "recovery")


def vector(target):
    need("complete declared state/severity/recovery target lengths", [len(target[c]) for c in COMPONENTS] == [3, 1, 3])
    values = [v for component in COMPONENTS for v in target[component]]
    need("seven complete normalized training targets", len(values) == 7
         and all(v is not None and math.isfinite(v) and 0 <= v <= 1 for v in values))
    return values


def components(values):
    values = list(map(float, values))
    need("seven marginal target values", len(values) == 7)
    return {"state": values[:3], "severity": values[3:4], "recovery": values[4:]}


def schema_from_design(population, base):
    """Independent finite schedules, geometry and known fixed timing context."""
    issues = tuple(float(Q(t)) for t in population["issue_times_s"])
    schedule, signal = population["observations"], base["signals"]
    scale = max(1., max(issues))
    slots = []
    for row in probability.schedule(population):
        slot = {k: v for k, v in row.items() if k != "revised_at_s"}
        slot["value_scale"] = (float(Q(base["fundamental_diagram"]["capacity_veh_per_s"]))
            * float(Q(schedule["interval_s"])) if row["kind"] == "COUNT_INCREMENT"
            else float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"])))
        slots.append(slot)
    phase_keys = set()
    for issue in issues:
        phase_keys.update((r["node_id"], r["start_s"], r["end_s"]) for r in finite.phase_panel(
            base, Q(schedule["start_s"]), max(Q(schedule["start_s"]), Q(str(issue)) - 5)))
    phases = [{"node_id": key[0], "start_s": key[1], "end_s": key[2]} for key in sorted(phase_keys)]
    plan = {"cycle_seconds": signal["cycle_seconds"],
        "phase_durations_seconds": list(signal["phase_durations_seconds"]),
        "movement_service_factors": list(signal["movement_service_factors"]),
        "offset_seconds": [n["offset_seconds"] for n in base["nodes"][:2]],
        "assumption": "ISSUE_TIME_KNOWN_FIXED_PLAN_ASSUMED_UNCHANGED"}
    plan_names = ["cycle_seconds"] + [f"duration:{i}" for i in range(len(plan["phase_durations_seconds"]))]
    plan_names += [f"service_factor:{i}" for i in range(len(plan["movement_service_factors"]))]
    plan_names += [f"offset:{i}" for i in range(len(plan["offset_seconds"]))]
    plan_values = [float(Q(plan["cycle_seconds"])) / scale]
    plan_values += [float(Q(v)) / scale for v in plan["phase_durations_seconds"]]
    plan_values += [float(Q(v)) for v in plan["movement_service_factors"]]
    plan_values += [float(Q(v)) / scale for v in plan["offset_seconds"]]
    names = ["issue_time", "density_design", "report:mask", "report:observed", "report:available",
             "report:revised", "report:revision_mask"] + [f"plan:{v}" for v in plan_names]
    for row in slots:
        prefix = f"observation:{row['channel_id']}:{row['observed_at_s']}"
        names += [f"{prefix}:{v}" for v in ("value", "mask", "observed", "available", "revised", "revision_mask")]
    for row in phases:
        prefix = f"phase:{row['node_id']}:{row['start_s']}:{row['end_s']}"
        names += [f"{prefix}:{v}" for v in ("index", "permission", "mask", "observed", "available", "revised", "revision_mask")]
    return {"issues": issues, "designs": tuple(schedule["designs"]), "time_scale": scale,
        "observation_slots": slots, "phase_slots": phases,
        "phase_count": len(plan["phase_durations_seconds"]), "report": dict(population["synthetic_report"]),
        "known_fixed_timing_plan": plan, "plan_values": plan_values, "feature_names": tuple(names)}


def clocks(row, issue, scale):
    observed, available = float(Q(str(row["observed_at_s"]))), float(Q(str(row["available_at_s"])))
    revision = row.get("revised_at_s")
    revision = None if revision is None else float(Q(str(revision)))
    need("record clocks are issue-visible", observed <= issue and available <= issue
         and (revision is None or revision <= issue))
    return [observed / scale, available / scale, 0. if revision is None else revision / scale, float(revision is not None)]


def encoded(panel, schema):
    """Replay each retained value, missingness indicator and timestamp."""
    issue, design, scale = float(Q(str(panel["issue_time_s"]))), panel["design_id"], schema["time_scale"]
    need("declared prediction issue and design", issue in schema["issues"] and design in schema["designs"])
    equal("fixed report categories", {k: v for k, v in panel["report"].items() if k != "revised_at_s"}, schema["report"])
    equal("known future timing plan, not future executed phases", panel["known_fixed_timing_plan"], schema["known_fixed_timing_plan"])
    result = [issue / scale, float(design != "BOUNDARY_COUNTS"), 1.]
    result += clocks(panel["report"], issue, scale) + schema["plan_values"]
    slots = {(r["channel_id"], r["observed_at_s"]): r for r in schema["observation_slots"]}
    observed = {}
    for row in panel["observations"]:
        key = row["channel_id"], float(Q(str(row["observed_at_s"])))
        need("one original record per declared observation slot", key in slots and key not in observed)
        slot = slots[key]
        for name, value in slot.items():
            if name != "value_scale":
                equal("original observation geometry and clock " + name, row[name], value)
        need("count-only scheme does not gain density", design != "BOUNDARY_COUNTS" or row["kind"] == "COUNT_INCREMENT")
        need("finite observed detector value", math.isfinite(row["value"]))
        observed[key] = [row["value"] / slot["value_scale"], 1.] + clocks(row, issue, scale)
    for row in schema["observation_slots"]:
        result += observed.get((row["channel_id"], row["observed_at_s"]), [0.] * 6)
    phase_slots = {(r["node_id"], r["start_s"], r["end_s"]) for r in schema["phase_slots"]}
    phases = {}
    for row in panel["phase_history"]:
        key = row["node_id"], float(Q(str(row["start_s"]))), float(Q(str(row["end_s"])))
        need("one executed phase per declared phase slot", key in phase_slots and key not in phases)
        phase = row["phase_index"]
        need("phase index within known plan", phase == int(phase) and 0 <= phase < schema["phase_count"])
        equal("executed phase observed clock", float(Q(str(row["observed_at_s"]))), key[2])
        equal("executed phase availability clock", float(Q(str(row["available_at_s"]))), key[2] + 5.)
        phases[key] = [phase / max(1, schema["phase_count"] - 1), float(row["movement_permitted"]), 1.] + clocks(row, issue, scale)
    for row in schema["phase_slots"]:
        result += phases.get((row["node_id"], row["start_s"], row["end_s"]), [0.] * 7)
    need("every declared feature accounted for", len(result) == len(schema["feature_names"]))
    return np.asarray(result, float)


def ordered_inputs(contents, config):
    info, mapping = config["information"], {}
    for row in contents["panels"]:
        need("only shared original inference fields", set(row) == {"event_id", "role", "issue_time_s", "design_id", "observation_panel"})
        key = row["event_id"], str(row["issue_time_s"]), row["design_id"]
        need("no duplicate original panel", key not in mapping)
        expected_role = "train" if row["event_id"].startswith("TRAIN_") else "tune"
        need("original whole-event role", row["role"] == expected_role)
        need("truth-free inner panel", set(row["observation_panel"]) == {"issue_time_s", "design_id", "report", "observations", "phase_history", "known_fixed_timing_plan"})
        equal("inner panel issue", row["observation_panel"]["issue_time_s"], float(Q(key[1])))
        equal("inner panel design", row["observation_panel"]["design_id"], key[2])
        mapping[key] = row["observation_panel"]
    order = {role: [(f"{prefix}_{i:02d}", issue, design) for i in range(count)
                   for issue in info["issue_times_s"] for design in info["observation_designs"]]
             for role, prefix, count in (("train", "TRAIN", 8), ("tune", "TUNE", 4))}
    need("exact original 48 train and 24 tune panels", set(mapping) == set(order["train"] + order["tune"]))
    return mapping, order


def target_labels(contents, keys, role):
    mapping = {}
    for row in contents["targets"]:
        need("only role-separated target fields", set(row) == {"event_id", "role", "issue_time_s", "design_id", "evaluation_truth"}
             and row["role"] == role)
        key = row["event_id"], str(row["issue_time_s"]), row["design_id"]
        need("one supervised target per requested panel", key in keys and key not in mapping)
        vector(row["evaluation_truth"])
        mapping[key] = row["evaluation_truth"]
    need("complete role-separated targets", set(mapping) == set(keys))
    return mapping


def supply_labels(events):
    rows = []
    for event in events:
        if event["role"] != "train":
            continue
        need("completed training reference label", event["status"] == "SERIAL_BOUNDARIES_CLOSED")
        p = event["parameters"]
        onset, a0, a1, first, second = (Q(p[k]) for k in ("onset_s", "a0", "a1", "t1_s", "t2_s"))
        atom = p["initial_zero_atom"]
        need("legal original training supply trajectory", isinstance(atom, bool) and onset == 1200
             and 0 <= a0 < 1 and a0 <= a1 <= 1 and (not atom or a0 == 0))
        unit = [None if atom else float(a0), float((first - onset - 180) / 1020),
                float((a1 - a0) / (1 - a0)), float((second - first - 120) / 780)]
        need("training supply labels lie in original support", all(v is None or 0 <= v <= 1 for v in unit))
        rows.append({"event_id": event["candidate_id"], "role": "train", "initial_zero_atom": atom, "unit_supply": unit})
    need("only the eight original training event labels", [r["event_id"] for r in rows] == [f"TRAIN_{i:02d}" for i in range(8)])
    return {"scope": "COMMON_H_AND_DATA_TRAIN_SUPPLY_SUPERVISION", "labels": rows}


def ridge_fit(x, y, penalty=1.):
    """Independent centered normal equations, with unpenalized intercept."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if y.ndim == 1:
        y = y[:, None]
    need("finite matching ridge data", x.ndim == y.ndim == 2 and len(x) == len(y)
         and len(x) > 0 and np.isfinite(x).all() and np.isfinite(y).all() and penalty > 0)
    xm, ym = np.mean(x, axis=0), np.mean(y, axis=0)
    xc, yc = x - xm, y - ym
    gram = xc @ xc.T
    alpha = np.linalg.solve(gram + penalty * np.eye(len(x)), yc)
    coefficients = xc.T @ alpha
    # A wrong solve must not be converted into a fitted model.
    need("ridge dual equation residual", np.allclose((gram + penalty * np.eye(len(x))) @ alpha,
         yc, rtol=1e-11, atol=1e-11))
    return {"x_mean": xm.tolist(), "y_mean": ym.tolist(), "coefficients": coefficients.tolist(), "ridge": float(penalty)}


def ridge_predict(model, x):
    x = np.asarray(x, float)
    coefficients = np.asarray(model["coefficients"], float)
    return (x - np.asarray(model["x_mean"], float)) @ coefficients + np.asarray(model["y_mean"], float)


def data_fit(x, y, ids, auxiliary):
    x, y, ids, auxiliary = np.asarray(x, float), np.asarray(y, float), np.asarray(ids), np.asarray(auxiliary, float)
    events, counts = np.unique(ids, return_counts=True)
    need("balanced complete mother-event deletion", len(events) >= 2 and np.all(counts == counts[0]))
    residuals = np.empty_like(y)
    for event in events:
        kept, held = ids != event, ids == event
        residuals[held] = y[held] - ridge_predict(ridge_fit(x[kept], y[kept]), x[held])
    heads = []
    for column in range(5):
        used = auxiliary[:, 0] == 0 if column == 1 else np.ones(len(x), bool)
        heads.append({"status": "FITTED" if used.any() else "UNOBSERVED",
                      "fit": ridge_fit(x[used], auxiliary[used, column]) if used.any() else None,
                      "training_rows": int(used.sum())})
    return {"mean_model": ridge_fit(x, y), "residuals": residuals.tolist(), "residual_event_ids": ids.tolist(),
        "training_event_count": len(events), "panels_per_event": int(counts[0]), "joint_law_claimed": False,
        "calibration_claimed": False, "auxiliary_heads": heads}


def h_fit(x, auxiliary):
    x, auxiliary = np.asarray(x, float), np.asarray(auxiliary, float)
    atom, unit = auxiliary[:, 0].astype(bool), auxiliary[:, 1:]
    need("nonzero supply training support exists", np.any(~atom))
    heads = []
    for column in range(4):
        used = ~atom if column == 0 else np.ones(len(x), bool)
        z = np.clip(unit[used, column], .0001, .9999)
        heads.append(ridge_fit(x[used], np.log(z / (1 - z))))
    return {"gate": ridge_fit(x, atom.astype(float)), "heads": heads, "ridge": 1.,
        "logit_training_clip": .0001, "logit_mean_bound": 6., "logit_standard_deviation": 1.5,
        "prior_mixture_probability": .1, "initial_prior_atom_mass": .25}


def context(model, x):
    x = np.asarray(x, float).reshape(1, -1)
    return {"atom_mass": float(np.clip(ridge_predict(model["gate"], x)[0, 0], .05, .95)),
        "logit_mean": np.clip([ridge_predict(h, x)[0, 0] for h in model["heads"]], -6., 6.).tolist(), "sigma": 1.5}


def proposal_logs(ctx, atom, unit):
    """Mass-density on disjoint atom and non-atom measures, including Jacobian."""
    active = (1, 2, 3) if atom else (0, 1, 2, 3)
    need("proposal unit coordinates in physical support", all(0 < unit[i] < 1 for i in active))
    terms = []
    for i in active:
        z = float(unit[i])
        logit = math.log(z) - math.log1p(-z)
        terms.append(-.5 * ((logit - ctx["logit_mean"][i]) / ctx["sigma"]) ** 2
            - math.log(ctx["sigma"] * math.sqrt(2 * math.pi)) - math.log(z) - math.log1p(-z))
    prior = math.log(.25 if atom else .75)
    learned = math.log(ctx["atom_mass"] if atom else 1 - ctx["atom_mass"]) + math.fsum(terms)
    proposal = float(np.logaddexp(math.log(.9) + learned, math.log(.1) + prior))
    return prior, proposal


def draw_proposals(ctx, seed, count=32):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    rows = []
    for _ in range(count):
        prior_component = bool(rng.random() < .1)
        atom = bool(rng.random() < (.25 if prior_component else ctx["atom_mass"]))
        unit = (rng.random(4) if prior_component else
                1 / (1 + np.exp(-rng.normal(ctx["logit_mean"], ctx["sigma"]))))
        if atom:
            unit[0] = 0.
        lp, lq = proposal_logs(ctx, atom, unit)
        rows.append({"initial_zero_atom": atom, "unit_supply": unit.tolist(),
            "prior_component": prior_component, "log_prior": lp, "log_proposal": lq})
    return rows


def parameters(proposal):
    a0, d1, u, d2 = (Q.from_float(float(z)) for z in proposal["unit_supply"])
    a0 = Q(0) if proposal["initial_zero_atom"] else a0
    first = 1380 + 1020 * d1
    return {"onset_s": "1200", "a0": str(a0), "a1": str(a0 + (1 - a0) * u),
            "t1_s": str(first), "t2_s": str(first + 120 + 780 * d2),
            "initial_zero_atom": proposal["initial_zero_atom"]}


def supply_key(p):
    return tuple(p[k] for k in ("onset_s", "a0", "t1_s", "a1", "t2_s"))


def posterior(proposals, likelihoods):
    terms = [p["log_prior"] - p["log_proposal"] + ll for p, ll in zip(proposals, likelihoods)]
    need("one valid likelihood per proposal", len(proposals) == len(likelihoods) > 0
         and all(not math.isnan(t) and t != math.inf for t in terms))
    live = [t for t in terms if math.isfinite(t)]
    if not live:
        return {"status": "ZERO_FINITE_SUPPORT", "weights": None, "ess": 0.,
            "unique_supply_parameters": len({supply_key(parameters(p)) for p in proposals}), "atom_probability": None}
    unnormalized = [math.exp(t - max(live)) if math.isfinite(t) else 0. for t in terms]
    total = math.fsum(unnormalized)
    weights = [v / total for v in unnormalized]
    return {"status": "EVALUABLE", "weights": weights,
        "ess": 1 / math.fsum(w * w for w in weights),
        "unique_supply_parameters": len({supply_key(parameters(p)) for p in proposals}),
        "atom_probability": math.fsum(w for w, p in zip(weights, proposals) if p["initial_zero_atom"])}


def data_prediction(model, x):
    means = ridge_predict(model["mean_model"], np.asarray(x).reshape(1, -1))[0]
    residuals = np.asarray(model["residuals"], float)
    auxiliary = {str(i): float(np.clip(ridge_predict(head["fit"], np.asarray(x).reshape(1, -1))[0, 0], 0., 1.))
                 for i, head in enumerate(model["auxiliary_heads"]) if head["status"] == "FITTED"}
    return {"atoms": np.clip(means[None, :] + residuals, 0., 1.).tolist(),
        "weights": [1 / len(residuals)] * len(residuals), "means": means.tolist(), "auxiliary_means": auxiliary}


def check_design(config):
    info, models, budget = config["information"], config["models"], config["budget"]
    need("fixed same-information input roles", info["fit_roles"] == ["train"] and info["evaluation_roles"] == ["tune"]
         and info["train_event_count"] == 8 and info["tune_event_count"] == 4
         and info["issue_times_s"] == ["1270", "1470", "2170"]
         and info["observation_designs"] == ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]
         and info["training_supply_shared_by_h_and_data"] is True and info["unused_a0_zero_branch_masked"] is True)
    h = models["h"]
    need("fixed nonadaptive model and proposal", models["common_ridge"] == 1. and models["parameter_search_count"] == 0
         and h["proposals_per_panel"] == 32 and h["proposal_seed_entropy"] == 620401
         and h["logit_training_clip"] == .0001 and h["logit_mean_bound"] == 6.
         and h["gate_probability_bounds"] == [.05, .95] and h["logit_standard_deviation"] == 1.5
         and h["prior_mixture_probability"] == .1 and h["existing_finite_supply_catalogue_reused"] is False)
    need("fixed independent traffic and resource allocation", budget["threads"] == 1
         and budget["maximum_training_events"] == 8 and budget["maximum_tuning_panels"] == 24
         and budget["maximum_new_continuous_solutions"] == 768 and budget["maximum_new_ctm_solutions"] == 0
         and budget["maximum_construction_wall_seconds"] == 1800 and budget["maximum_independent_wall_seconds"] == 1800
         and budget["maximum_wall_seconds_per_forward"] == 15
         and budget["maximum_segments_and_root_events_per_forward"] == 20000 and budget["maximum_peak_rss_mib"] == 512)
    need("completed dataset source retained", config["dataset_source_commit"] == DATASET_SOURCE)


def verify_models(record, shared, inputs, train_targets, old_events, config, population, base, check=lambda: None):
    check()
    visible, order = ordered_inputs(inputs, config)
    schema = schema_from_design(population, base)
    equal("all original declared feature columns", record["schema"], schema)
    labels = target_labels(train_targets, order["train"], "train")
    common = supply_labels(old_events)
    equal("shared training-only supply supervision", shared, common)
    supply = {r["event_id"]: r for r in common["labels"]}
    x = np.asarray([encoded(visible[key], schema) for key in order["train"]])
    y = np.asarray([vector(labels[key]) for key in order["train"]])
    auxiliary = [[float(supply[key[0]]["initial_zero_atom"])] + supply[key[0]]["unit_supply"] for key in order["train"]]
    equal("only complete original training keys", record["train_keys"], [list(key) for key in order["train"]])
    equal("every shared training feature value and clock", record["train_features"], x.tolist())
    equal("seven training targets, no tune targets", record["train_targets"], y.tolist())
    equal("unused atom coordinate omitted from shared auxiliary supervision", record["train_auxiliary"], auxiliary)
    aux = np.asarray(auxiliary, float)
    expected_h = h_fit(x, aux)
    equal("independent H gate and conditional logit-normal heads", record["h_model"], expected_h)
    check()
    expected_data = data_fit(x, y, [key[0] for key in order["train"]], aux)
    equal("independent direct heads and full event-deletion residuals", record["data_model"], expected_data)
    return visible, order, schema, expected_h, expected_data


def jsonl(path, check=lambda: None):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            check()
            yield json.loads(line)


def verify_forwards(rows, visible, uses, population, base, check=lambda: None, emit=lambda row: None):
    cache, physical_keys = {}, set()
    for entry in rows:
        check()
        identifier, p, record = entry["forward_id"], entry["parameters"], entry["record"]
        need("bounded ordered new physical records", identifier == f"F{len(cache):05d}" and len(cache) < 768)
        equal("record physical parameters", record["parameters"], p)
        onset, initial, first, restored, second = (Q(p[k]) for k in ("onset_s", "a0", "t1_s", "a1", "t2_s"))
        need("new forward inside declared supply support", onset == 1200 and 0 <= initial < 1 and initial <= restored <= 1
             and 1380 <= first <= 2400 and 120 <= second - first <= 900
             and (not p["initial_zero_atom"] or initial == 0))
        cuts = ["0", p["onset_s"], p["t1_s"], p["t2_s"], base["horizon_seconds"]]
        stages = [{"start_s": a, "end_s": b, "capacity_fraction": c}
            for a, b, c in zip(cuts[:-1], cuts[1:], ["1", p["a0"], p["a1"], "1"])]
        equal("independent new capacity stages", record["capacity_stages"], stages)
        need("new exact solution, no completed dataset re-solving", record["new_exact_solution"] is True)
        if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
            need("unresolved new physical trajectory retains error", record["error"] is not None)
            cache[identifier] = {"parameters": p, "error": record["error"]}
            emit({"forward_id": identifier, "physical_checks_passed": False, "error": record["error"]})
            continue
        need("new completed forward has bounded budget", record["analytic_event_count"] <= 20000
             and record["elapsed_seconds"] <= 15 and record["error"] is None)
        need("physical tuple solved only once", supply_key(p) not in physical_keys)
        physical_keys.add(supply_key(p))
        altered = deepcopy(base)
        next(a for a in altered["arms"] if a["arm_id"] == "EVENT_INTERNAL_CLOSURE")["capacity_stages"] = stages
        report = verify_reference_arm(record, altered, "EVENT_INTERNAL_CLOSURE", check)
        predictions, targets = {}, {}
        for key in uses.get(identifier, []):
            check()
            predictions[key] = [finite.predict(report["curves"], row, base) for row in visible[key]["observations"]]
            targets[key] = finite.targets(record, report["curves"], key[1], population, base)
        cache[identifier] = {"parameters": p, "error": None, "means": predictions, "targets": targets}
        emit({"forward_id": identifier, "physical_checks_passed": True, "error": None, **report["summary"]})
        del report, record, entry
    return cache


def verify_panels(full, visible, order, schema, h_model, data_model, cache, population, base, check=lambda: None,
                  emit=lambda row: None):
    """Validate inference before reading any tune target file in this readout."""
    rows = full["panels"]
    need("no additional tuning panels", len(rows) <= 24)
    sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    reconstructed = []
    for index, (row, key) in enumerate(zip(rows, order["tune"])):
        check()
        for name, expected in (("event_id", key[0]), ("issue_time_s", key[1]), ("design_id", key[2])):
            equal("original tuning panel order " + name, row[name], expected)
        need("unique result panel identifier", row["panel_id"] not in {r["panel_id"] for r in reconstructed})
        x = encoded(visible[key], schema)
        ctx = context(h_model, x)
        if row.get("context") is None:
            need("missing inference context retains failure", row.get("error") is not None)
            emit({"panel_id": row["panel_id"], "event_id": key[0], "issue_time_s": key[1], "design_id": key[2], "error": row["error"]})
            continue
        equal("only same-information learned proposal context", row["context"], ctx)
        seed = [620401, index // 6, (index % 6) // 2, index % 2]
        proposals = draw_proposals(ctx, seed)
        need("bounded retained proposal prefix", len(row["proposals"]) <= 32)
        likelihoods, target_atoms = [], []
        proposal_failed = False
        for actual, expected in zip(row["proposals"], proposals):
            check()
            for name, value in expected.items():
                equal("independent mixture random proposal " + name, actual[name], value)
            p = parameters(expected)
            equal("exact affine supply proposal", actual["parameters"], p)
            identifier = actual.get("forward_id")
            if actual.get("error") is not None:
                if identifier in cache:
                    equal("failed new physical parameters", cache[identifier]["parameters"], p)
                proposal_failed = True
                continue
            need("successful proposal uses retained new forward", identifier in cache and cache[identifier]["error"] is None)
            forward = cache[identifier]
            equal("cached proposal has its exact physical supply", forward["parameters"], p)
            means, target = forward["means"][key], forward["targets"][key]
            equal("independent visible observation predictions", actual["means"], means)
            equal("independent seven target marginal atoms", actual["targets"], target)
            likelihood = probability.log_likelihood(visible[key]["observations"], means, sigma, jam)
            equal("full Poisson and normalized density likelihood", actual["log_likelihood"], likelihood if math.isfinite(likelihood) else None)
            equal("hard zero is not a physical failure", actual["zero_likelihood"], likelihood == -math.inf)
            likelihoods.append(likelihood)
            target_atoms.append(target)
        inference_complete = (len(row["proposals"]) == 32 and not proposal_failed and row.get("posterior") is not None
                              and row.get("data") is not None and row.get("error") is None)
        if not inference_complete:
            need("incomplete panel keeps failure, not a substituted score", row.get("error") is not None)
            emit({"panel_id": row["panel_id"], "event_id": key[0], "issue_time_s": key[1], "design_id": key[2],
                  "error": row["error"], "proposal_count": len(row["proposals"])})
            continue
        post = posterior(proposals, likelihoods)
        equal("full prior/proposal-corrected posterior and physical diversity", row["posterior"], post)
        data = data_prediction(data_model, x)
        equal("independent bounded direct marginal CDF", row["data"], data)
        reconstructed.append({"panel_id": row["panel_id"], "key": key, "posterior": post,
            "h_atoms": target_atoms, "data": data, "recorded_score": row["score"]})
        emit({"panel_id": row["panel_id"], "event_id": key[0], "issue_time_s": key[1], "design_id": key[2],
            "posterior_status": post["status"], "ess": post["ess"], "unique_supply_parameters": post["unique_supply_parameters"],
            "atom_probability": post["atom_probability"], "zero_likelihood_count": sum(ll == -math.inf for ll in likelihoods), "error": None})
    return reconstructed


def folded_scores(panels, info):
    """Equal complete six-panel event folds, then four equally weighted events."""
    expected = len(info["issue_times_s"]) * len(info["observation_designs"])
    result = {}
    for model in ("h", "data"):
        events = []
        for index in range(info["tune_event_count"]):
            event = f"TUNE_{index:02d}"
            selected = [row["score"][model] for row in panels if row["event_id"] == event]
            complete = len(selected) == expected and all(s is not None and s["status"] == "EVALUABLE" for s in selected)
            events.append({"event_id": event, "status": "EVALUABLE" if complete else "NOT_EVALUABLE",
                "mean_three_component_crps": math.fsum(s["three_component_crps"] for s in selected) / expected if complete else None,
                "component_mean_crps": {c: math.fsum(s["component_scores"][c]["mean_crps"] for s in selected) / expected
                                        for c in COMPONENTS} if complete else None})
        complete = all(row["status"] == "EVALUABLE" for row in events)
        result[model] = {"status": "EVALUABLE" if complete else "NOT_EVALUABLE", "events": events,
            "mean_three_component_crps": math.fsum(e["mean_three_component_crps"] for e in events) / len(events) if complete else None,
            "component_mean_crps": {c: math.fsum(e["component_mean_crps"][c] for e in events) / len(events)
                                    for c in COMPONENTS} if complete else None}
    return result


def scored_panels(reconstructed, truth_labels, check=lambda: None):
    result = []
    for row in reconstructed:
        check()
        truth, weights = truth_labels[row["key"]], row["posterior"]["weights"]
        h_score = finite.scores(row["h_atoms"], weights, truth) if weights is not None else None
        data_score = finite.scores([components(v) for v in row["data"]["atoms"]], row["data"]["weights"], truth)
        scores = {"h": h_score, "data": data_score}
        equal("independent CDF-integrated proper scores and intervals", row["recorded_score"], scores)
        result.append({"panel_id": row["panel_id"], "event_id": row["key"][0], "issue_time_s": row["key"][1],
            "design_id": row["key"][2], "score": scores})
    return result


def scientific_source_data(scored, diagnostics, aggregate):
    """Retain all marginal results in domain terms, including absent support."""
    model_names = {"h": "Conservative traffic dynamics with learned supply proposals",
                   "data": "Direct marginal regression"}
    designs = {"BOUNDARY_COUNTS": "Boundary passage counts",
               "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES": "Boundary passage counts and two spatial density measurements"}
    target_names = {"state": ["Road A inventory fraction", "Road B inventory fraction", "Road C inventory fraction"],
                    "severity": ["Current local supply loss"],
                    "recovery": ["Local supply loss at 2250 s", "Local supply loss at 2450 s", "Local supply loss at 2650 s"]}
    rows = []
    for panel, diagnostic in zip(scored, diagnostics):
        event = "Synthetic event " + str(int(panel["event_id"].split("_")[1]) + 1)
        for model, name in model_names.items():
            score = panel["score"][model]
            for component in COMPONENTS:
                values = score["component_scores"][component]["targets"] if score is not None else []
                for index, target in enumerate(target_names[component]):
                    value = values[index] if len(values) > index else None
                    observed_truth = panel["score"]["data"]["component_scores"][component]["targets"][index]["truth"]
                    rows.append({"event": event, "issue_time_s": float(Q(panel["issue_time_s"])),
                        "observations": designs[panel["design_id"]], "model": name, "component": component, "target": target,
                        "truth": observed_truth,
                        "marginal_crps": value["crps"] if value is not None else None,
                        "predictive_mean": value["predictive_mean"] if value is not None else None,
                        "central_95_interval": value["central_95_interval"] if value is not None else None,
                        "interval_contains_truth": value["truth_in_interval"] if value is not None else None,
                        "predictive_distribution_available": value is not None,
                        "ensemble_effective_sample_size": diagnostic["ess"] if model == "h" else None,
                        "distinct_supply_trajectories": diagnostic["unique_supply_parameters"] if model == "h" else None,
                        "probability_zero_initial_capacity": diagnostic["atom_probability"] if model == "h" else None})
    averages = []
    for model, name in model_names.items():
        folded = aggregate[model]
        averages.append({"model": name, "mean_three_component_crps": folded["mean_three_component_crps"],
            "component_mean_crps": folded["component_mean_crps"], "events": [
                {"event": "Synthetic event " + str(int(event["event_id"].split("_")[1]) + 1),
                 "mean_three_component_crps": event["mean_three_component_crps"],
                 "component_mean_crps": event["component_mean_crps"]} for event in folded["events"]]})
    return {"measurement_task": "Traffic state, local road supply loss and supply recovery marginal prediction",
        "aggregation": "Equal issue times and observation designs within each event, then equal event weight",
        "semantic_component_weights": {"state": 1 / 3, "severity": 1 / 3, "recovery": 1 / 3},
        "marginal_predictions": rows, "event_weighted_scores": averages}


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("H/data readout requires its admitted server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, output, error, encoded_source = monotonic(), {"completed_physical_readout_count": 0, "new_forward_record_count": 0,
        "unresolved_forward_record_count": 0, "verified_panel_count": 0, "panels": [], "aggregate": None,
        "all_requested_checks_passed": False}, None, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 1800 or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise RuntimeError("independent H/data 1800 s/512 MiB budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        check_design(config)
        population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
        base = json.loads((ROOT / population["base_design_path"]).read_text(encoding="utf-8"))
        dataset = Path(config["dataset_run_dir"])
        receipt = json.loads((dataset / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
        need("original completed dataset receipt, no old physics analysis", receipt["source_commit"] == DATASET_SOURCE
             and receipt["all_requested_checks_passed"] is True and receipt["error"] is None)
        info = config["information"]
        inputs = json.loads((dataset / info["input_path"]).read_text(encoding="utf-8"))
        train = json.loads((dataset / info["train_target_path"]).read_text(encoding="utf-8"))
        old_events = json.loads((dataset / "dataset-results/dataset-readout.json").read_text(encoding="utf-8"))["events"]
        # No old boundaries are analyzed and tune parameters are never selected.
        shared = json.loads((args.input_dir / info["training_supply_output"]).read_text(encoding="utf-8"))
        models = json.loads((args.input_dir / "model-record.json").read_text(encoding="utf-8"))
        full = json.loads((args.input_dir / "h-data-readout.json").read_text(encoding="utf-8"))
        small = json.loads((args.input_dir / "h-data-summary.json").read_text(encoding="utf-8"))
        for record in (models, full, small):
            need("current source, scope and allocation", record["source_commit"] == args.source_commit
                 and record["scope"] == config["scope"]
                 and record["environment"]["measurement_allocation_id"] == args.allocation_id)
        for name in ("all_inference_panels_completed", "evaluation_labels_opened", "evaluation_labels_opened_after_inference",
                     "new_exact_solution_count", "new_ctm_solution_count", "streamed_physical_records", "cached_physical_parameters", "error"):
            equal("actual constructor summary " + name, small[name], full[name])
        need("no additional traffic allocation", full["new_ctm_solution_count"] == 0 and full["new_exact_solution_count"] <= 768)
        output["constructor_error"] = full["error"]
        output["constructor_costs"] = {key: full[key] for key in ("training_seconds", "inference_seconds", "evaluation_seconds",
                                                                  "elapsed_seconds", "peak_rss_mib")}
        visible, order, schema, hm, dm = verify_models(models, shared, inputs, train, old_events, config, population, base, guard)
        del old_events, train, inputs
        output["training_model_checks_passed"] = True
        uses = {}
        for row in full["panels"]:
            key = row["event_id"], str(row["issue_time_s"]), row["design_id"]
            need("new forward referenced only by declared tune inputs", key in order["tune"])
            for proposal in row["proposals"]:
                if proposal.get("forward_id") is not None:
                    uses.setdefault(proposal["forward_id"], set()).add(key)
        with (args.output_dir / "independent-forwards.jsonl").open("x", encoding="utf-8", buffering=1) as handle:
            def emit_physical(row):
                handle.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
                output["new_forward_record_count"] += 1
                output["completed_physical_readout_count" if row["physical_checks_passed"] else "unresolved_forward_record_count"] += 1
            cache = verify_forwards(jsonl(args.input_dir / "forward-records.jsonl", guard), visible, uses, population, base, guard, emit_physical)
        equal("streamed new forward count", output["new_forward_record_count"], full["streamed_physical_records"])
        equal("completed cached physical tuple count", output["completed_physical_readout_count"], full["cached_physical_parameters"])
        output["forward_records_not_retained_count"] = full["new_exact_solution_count"] - len(cache)
        need("attempted forwards include all retained records", output["forward_records_not_retained_count"] >= 0)
        inferred = verify_panels(full, visible, order, schema, hm, dm, cache, population, base, guard, output["panels"].append)
        output["verified_panel_count"] = len(inferred)
        need("all twenty-four inference panels completed before evaluation", full["all_inference_panels_completed"] is True
             and len(inferred) == 24 and full["evaluation_labels_opened"] is True
             and full["evaluation_labels_opened_after_inference"] is True)
        completion, opened = full["all_inference_complete_elapsed_seconds"], full["evaluation_labels_first_open_elapsed_seconds"]
        need("concrete inference and first tune-label access chronology", isinstance(completion, (int, float))
             and isinstance(opened, (int, float)) and 0 <= completion <= opened <= full["elapsed_seconds"])
        tune = json.loads((dataset / info["tune_target_path"]).read_text(encoding="utf-8"))
        labels = target_labels(tune, order["tune"], "tune")
        scored = scored_panels(inferred, labels, guard)
        aggregate = folded_scores(scored, info)
        equal("equal original event and panel score folding", full["aggregate"], aggregate)
        equal("small event score folding", small["aggregate"], aggregate)
        need("small summary retains every requested panel", len(small["panels"]) == len(full["panels"]) == 24)
        for summary_row, row in zip(small["panels"], full["panels"]):
            for key in ("panel_id", "event_id", "issue_time_s", "design_id", "score", "error"):
                equal("small scientific panel summary " + key, summary_row[key], row[key])
            equal("small posterior diagnostic fields", summary_row["posterior"],
                  {k: v for k, v in row["posterior"].items() if k != "weights"})
        for output_row, score_row in zip(output["panels"], scored):
            output_row["score"] = {model: probability.compact_score(score_row["score"][model]) for model in ("h", "data")}
        output["aggregate"] = aggregate
        output["all_requested_checks_passed"] = (full["error"] is None and output["unresolved_forward_record_count"] == 0
            and output["forward_records_not_retained_count"] == 0 and full["elapsed_seconds"] <= 1800
            and full["peak_rss_mib"] <= 512)
        need("construction and independent inference evidence complete", output["all_requested_checks_passed"])
        guard()
        source_data = scientific_source_data(scored, output["panels"], aggregate)
        encoded_source = json.dumps(source_data, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        need("bounded small scientific source data", len(encoded_source.encode("utf-8")) <= 196608)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and output["all_requested_checks_passed"]
    metadata = {"source_commit": args.source_commit, "scope": "T1_SAME_INFORMATION_H_DATA_DEVELOPMENT_ONLY",
        "environment": finite.environment(args.allocation_id), "all_requested_checks_passed": complete,
        "scientific_status": "H_DATA_INDEPENDENT_COMPLETE" if complete else "PARTIAL", "error": error,
        "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
        "formal_rplus_result_changed": False, "rw2700_enabled": False, "calibration_pinn_or_real_validation": False}
    finite.write_new(args.output_dir / "independent-readout.json", {**output, **metadata})
    finite.write_new(args.output_dir / "independent-summary.json", {**output, **metadata})
    if complete:
        with (args.output_dir / "source-data.json").open("x", encoding="utf-8") as handle:
            handle.write(encoded_source)
    print(json.dumps({"all_requested_checks_passed": complete, "error": error,
        "completed_physical_readout_count": output["completed_physical_readout_count"], "verified_panel_count": output["verified_panel_count"]}))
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
