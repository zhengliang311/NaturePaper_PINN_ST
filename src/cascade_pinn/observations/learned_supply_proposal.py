"""Finite learned proposal arithmetic; real fitting and decoding are server-only.

The proposal is not itself a posterior. Importance weights require the complete
visible-data likelihood, prior mass/density and proposal mass/density. Artificial
tests supply their own arrays; this module neither reads records nor solves traffic.
"""
from __future__ import annotations

from fractions import Fraction as Q
import math

import numpy as np

from .direct_marginal_ridge import fit_ridge, predict_ridge


def training_supply_labels(events):
    """Extract only the eight training labels, before inspecting any parameters."""
    result = []
    for event in events:
        if event["role"] != "train":
            continue
        if event["status"] != "SERIAL_BOUNDARIES_CLOSED":
            raise ValueError("training supply reference is incomplete")
        p = event["parameters"]
        onset, t1, t2, a0, a1 = map(Q, (p["onset_s"], p["t1_s"], p["t2_s"], p["a0"], p["a1"]))
        atom = p["initial_zero_atom"]
        units = [None if atom else float(a0), float((t1 - onset - 180) / 1020),
                 float((a1 - a0) / (1 - a0)), float((t2 - t1 - 120) / 780)]
        if (onset != 1200 or not 0 <= a0 < 1 or not a0 <= a1 <= 1
                or (atom and a0 != 0) or any(v is not None and not 0 <= v <= 1 for v in units)):
            raise ValueError("training label is outside the declared supply law")
        result.append({"event_id": event["candidate_id"], "role": "train",
                       "initial_zero_atom": atom, "unit_supply": units})
    if len(result) != 8 or len({r["event_id"] for r in result}) != 8:
        raise ValueError("exactly eight distinct training events are required")
    return {"scope": "COMMON_H_AND_DATA_TRAIN_SUPPLY_SUPERVISION", "labels": result}


def fit_supply_proposal(x, atom, unit_supply, *, ridge=1.):
    """Independent centered-ridge heads; unused atom-branch a0 is not supervised."""
    x, atom, unit = np.asarray(x, float), np.asarray(atom, bool), np.asarray(unit_supply, float)
    if (x.ndim != 2 or atom.shape != (len(x),) or unit.shape != (len(x), 4)
            or not np.isfinite(unit[:, 1:]).all() or not np.isfinite(unit[~atom, 0]).all()
            or np.any((unit[:, 1:] < 0) | (unit[:, 1:] > 1))
            or np.any((unit[~atom, 0] < 0) | (unit[~atom, 0] > 1))):
        raise ValueError("supply supervision must match its bounded coordinates")
    if not np.any(~atom):
        raise ValueError("no nonzero capacity supervision; proposal fitting is unresolved")
    heads = []
    for k in range(4):
        used = ~atom if k == 0 else np.ones(len(x), bool)
        # This fixed training transform is distinct from clipping a random draw.
        z = np.clip(unit[used, k], 1e-4, 1 - 1e-4)
        heads.append(fit_ridge(x[used], np.log(z / (1 - z))[:, None], ridge=ridge))
    return {"gate": fit_ridge(x, atom.astype(float)[:, None], ridge=ridge),
            "heads": heads, "ridge": ridge, "logit_training_clip": 1e-4,
            "logit_mean_bound": 6., "logit_standard_deviation": 1.5,
            "prior_mixture_probability": .1, "initial_prior_atom_mass": .25}


def proposal_context(model, x):
    x = np.asarray(x, float).reshape(1, -1)
    mass = float(np.clip(predict_ridge(model["gate"], x)[0, 0], .05, .95))
    mu = np.asarray([predict_ridge(h, x)[0, 0] for h in model["heads"]])
    return {"atom_mass": mass, "logit_mean": np.clip(mu, -6., 6.), "sigma": 1.5}


def log_prior_mass_density(atom, unit):
    unit = np.asarray(unit, float)
    used = unit[1:] if atom else unit
    if np.any((used < 0) | (used >= 1)):
        return -math.inf
    return math.log(.25 if atom else .75)


def log_proposal_mass_density(context, atom, unit):
    unit = np.asarray(unit, float)
    indices = [1, 2, 3] if atom else [0, 1, 2, 3]
    z = unit[indices]
    learned = -math.inf
    if np.all((z > 0) & (z < 1)):
        sigma = context["sigma"]
        logits = np.log(z) - np.log1p(-z)
        terms = (-.5 * ((logits - np.asarray(context["logit_mean"])[indices]) / sigma) ** 2
                 - math.log(sigma * math.sqrt(2 * math.pi)) - np.log(z) - np.log1p(-z))
        learned = math.log(context["atom_mass"] if atom else 1 - context["atom_mass"]) + float(np.sum(terms))
    return float(np.logaddexp(math.log(.9) + learned,
                             math.log(.1) + log_prior_mass_density(atom, unit)))


def draw_supply_proposals(context, rng, n=32):
    """Draw once without endpoint clipping, adaptive particle counts or redraws."""
    rows = []
    for _ in range(n):
        prior = bool(rng.random() < .1)
        atom = bool(rng.random() < (.25 if prior else context["atom_mass"]))
        unit = np.asarray(rng.random(4) if prior else
                          1 / (1 + np.exp(-rng.normal(context["logit_mean"], context["sigma"]))), float)
        if atom:
            unit[0] = 0.  # Unused coordinate is absent from physical proposal density.
        used = unit[1:] if atom else unit
        if np.any((used <= 0) | (used >= 1)):
            raise ArithmeticError("numerical proposal endpoint; preserve unresolved inference")
        rows.append({"initial_zero_atom": atom, "unit_supply": unit.tolist(),
                     "prior_component": prior, "log_prior": log_prior_mass_density(atom, unit),
                     "log_proposal": log_proposal_mass_density(context, atom, unit)})
    return rows


def proposal_parameters(row):
    a0, d1, u, d2 = map(lambda v: Q.from_float(float(v)), row["unit_supply"])
    if row["initial_zero_atom"]:
        a0 = Q(0)
    t1 = Q(1200 + 180) + 1020 * d1
    t2 = t1 + 120 + 780 * d2
    return {"onset_s": "1200", "a0": str(a0), "a1": str(a0 + (1 - a0) * u),
            "t1_s": str(t1), "t2_s": str(t2), "initial_zero_atom": row["initial_zero_atom"]}


def importance_weights(proposals, log_likelihood):
    """Full prior/proposal correction, retaining a legitimate zero-support outcome."""
    if len(proposals) != len(log_likelihood) or not proposals:
        raise ValueError("every proposal needs exactly one visible-data likelihood")
    logw = np.asarray([p["log_prior"] - p["log_proposal"] + ll
                       for p, ll in zip(proposals, log_likelihood)], float)
    if np.any(np.isnan(logw)) or np.any(np.isposinf(logw)):
        raise ArithmeticError("invalid importance likelihood or density")
    if not np.isfinite(logw).any():
        return {"status": "ZERO_FINITE_SUPPORT", "weights": None, "ess": 0.}
    w = np.exp(logw - np.max(logw))
    w /= np.sum(w)
    return {"status": "EVALUABLE", "weights": w.tolist(), "ess": float(1 / np.dot(w, w))}
