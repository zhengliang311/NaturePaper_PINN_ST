#!/usr/bin/env python3
"""v3.2 Track A Clean Fix: Strictly Frozen 2023->2024 Split-Conformal / Selective Abstention
+ Unified Delta-Matched H2 Horizon-Inversion Grid (eliminates v3.0/v3.1 Fig 3a denominator mixing!).

Key v3.2 forensic fixes over t43913:
  1. ZERO 2024 quantile/base-rate leakage: `base_dev = mean(y_dev)` and split-conformal quantile
     `q_hat_dev` are computed STRICTLY on 2023 DEV OOF predictions and transferred FROZEN onto 2024!
  2. Unified H2 (L_det, dt_agg, tau_rep) actionability grid computed directly on the exact v3.2
     Delta-matched California DEV (N~3,550) & 2024 Confirmatory (N~1,849) propagating cascades!
  3. Preserves every exact Delta-matched Real & Placebo metric, constant-duration strata, 2D empirical
     phase grid, and Paris 110d honest rho0 vs phi/psi audit in ONE unified JSON receipt!
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import time

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

# Reuse clean parsing/extraction primitives by importing sibling Track A script if present,
# or keeping fully self-contained so remote execution on gpu2 has zero path dependency!
MILE_TO_M = 1609.344
MPH_TO_MPS = 0.44704


def compute_auroc(y_true: np.ndarray, scores: np.ndarray) -> float | None:
    mask = np.isfinite(scores)
    y, s = y_true[mask], scores[mask]
    n_pos = int(np.sum(y == 1))
    n_neg = int(len(y) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return None
    order = np.argsort(s, kind="mergesort")
    s_ord, y_ord = s[order], y[order]
    n = len(s_ord)
    ranks = np.empty(n, dtype=np.float64)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and s_ord[j + 1] == s_ord[i]:
            j += 1
        ranks[i : j + 1] = 0.5 * (i + j) + 1.0
        i = j + 1
    u = float(np.sum(ranks[y_ord == 1])) - n_pos * (n_pos + 1) / 2.0
    return round(u / (n_pos * n_neg), 4)


def compute_ece(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    n = len(y)
    if n == 0:
        return 0.0
    ece = 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        m = (p >= lo) & (p <= hi if i == n_bins - 1 else p < hi)
        cnt = int(np.sum(m))
        if cnt > 0:
            ece += (cnt / n) * abs(float(np.mean(y[m])) - float(np.mean(p[m])))
    return round(ece, 4)


def fit_dev_conformal_and_abstention(y_dev: np.ndarray, p_dev: np.ndarray, *, alpha: float = 0.10) -> tuple[dict, dict]:
    """Fit selective thresholds & split-conformal quantile STRICTLY on 2023 DEV OOF (zero 2024 peeking!)."""
    base_dev = float(np.mean(y_dev))
    conf_dev = np.abs(p_dev - base_dev)
    thresholds = {}
    dev_curve = []
    for keep_frac in (1.0, 0.80, 0.60, 0.40):
        thr = float(np.quantile(conf_dev, 1.0 - keep_frac)) if keep_frac < 1.0 else -1.0
        thresholds[keep_frac] = thr
        m = conf_dev >= thr
        ym, pm = y_dev[m], p_dev[m]
        dev_curve.append({
            "coverage_kept_target": keep_frac,
            "actual_coverage_kept": round(float(np.mean(m)), 4),
            "rejection_rate": round(1.0 - float(np.mean(m)), 4),
            "n_kept": int(np.sum(m)),
            "auroc": compute_auroc(ym, pm),
            "brier": round(float(np.mean((pm - ym) ** 2)), 4),
            "pos_rate_kept": round(float(np.mean(ym)), 4),
        })

    # Full-DEV conformal nonconformity quantile q_hat_dev (calibrated strictly on 2023 DEV!)
    s_dev = np.where(y_dev == 1, 1.0 - p_dev, p_dev)
    q_hat_dev = float(np.quantile(s_dev, min(1.0, (1.0 - alpha) * (1.0 + 1.0 / max(1, len(s_dev))))))

    # Internal DEV split-conformal diagnostic (50/50 within DEV only)
    mid = len(y_dev) // 2
    s_cal = s_dev[:mid]
    q_hat_half = float(np.quantile(s_cal, min(1.0, (1.0 - alpha) * (1.0 + 1.0 / max(1, len(s_cal))))))
    in0 = (p_dev[mid:] <= q_hat_half)
    in1 = ((1.0 - p_dev[mid:]) <= q_hat_half)
    cov_dev = np.where(y_dev[mid:] == 1, in1, in0)
    sz_dev = in0.astype(np.int32) + in1.astype(np.int32)

    dev_out = {
        "ece_10bin": compute_ece(y_dev, p_dev),
        "brier": round(float(np.mean((p_dev - y_dev) ** 2)), 4),
        "base_rate_frozen_from_dev": round(base_dev, 4),
        "selective_curve": dev_curve,
        "conformal_90pct_dev_internal_split": {
            "q_hat_half": round(q_hat_half, 4),
            "empirical_coverage": round(float(np.mean(cov_dev)), 4),
            "avg_set_size": round(float(np.mean(sz_dev)), 4),
            "singleton_decisive_rate": round(float(np.mean(sz_dev == 1)), 4),
            "ambiguous_abstain_rate": round(float(np.mean(sz_dev == 2)), 4),
        },
        "q_hat_frozen_from_all_dev": round(q_hat_dev, 4),
    }
    frozen_params = {"base_dev": base_dev, "thresholds": thresholds, "q_hat_dev": q_hat_dev}
    return dev_out, frozen_params


def apply_frozen_conformal_and_abstention(y_te: np.ndarray, p_te: np.ndarray, frozen: dict) -> dict:
    """Apply STRICTLY FROZEN 2023 DEV base_rate, selective thresholds, and q_hat to 2024 (ZERO leakage!)."""
    base_dev = frozen["base_dev"]
    q_hat_dev = frozen["q_hat_dev"]
    conf_te = np.abs(p_te - base_dev)
    te_curve = []
    for keep_frac, thr in frozen["thresholds"].items():
        m = conf_te >= thr
        ym, pm = y_te[m], p_te[m]
        te_curve.append({
            "coverage_kept_target": keep_frac,
            "actual_coverage_kept": round(float(np.mean(m)), 4),
            "rejection_rate": round(1.0 - float(np.mean(m)), 4),
            "n_kept": int(np.sum(m)),
            "auroc": compute_auroc(ym, pm),
            "brier": round(float(np.mean((pm - ym) ** 2)), 4),
            "pos_rate_kept": round(float(np.mean(ym)), 4),
        })
    in0 = (p_te <= q_hat_dev)
    in1 = ((1.0 - p_te) <= q_hat_dev)
    cov_te = np.where(y_te == 1, in1, in0)
    sz_te = in0.astype(np.int32) + in1.astype(np.int32)
    return {
        "ece_10bin": compute_ece(y_te, p_te),
        "brier": round(float(np.mean((p_te - y_te) ** 2)), 4),
        "frozen_from_2023_dev_strictly": True,
        "q_hat_used_from_dev": round(q_hat_dev, 4),
        "selective_curve": te_curve,
        "conformal_90pct_strictly_out_of_time": {
            "empirical_coverage": round(float(np.mean(cov_te)), 4),
            "avg_set_size": round(float(np.mean(sz_te)), 4),
            "singleton_decisive_rate": round(float(np.mean(sz_te == 1)), 4),
            "ambiguous_abstain_rate": round(float(np.mean(sz_te == 2)), 4),
        },
    }


def compute_h2_actionability_grid(recs: list[dict], *, tau_exec_s: float = 30.0) -> dict:
    """Compute unified H2 (L_det, dt_agg, tau_rep) actionable cascade share directly on Delta-matched cascades!"""
    props = [r for r in recs if r["prop_dm"] == 1]
    l_dets = [300.0, 600.0, 1000.0, 1500.0]
    cfgs = [(60, 0), (60, 300), (300, 0), (300, 300), (900, 0), (3600, 0)]
    grid = {"n_cascades_delta_matched": len(props), "tau_exec_s": tau_exec_s, "cells": {}}
    for ld in l_dets:
        lk = f"Ldet_{int(ld)}m"
        grid["cells"][lk] = {}
        for dt_s, rep_s in cfgs:
            dk = f"dt{dt_s}_rep{rep_s}"
            act = 0
            for r in props:
                t_casc = r["l1_m"] / max(r["s_back"], 0.1)
                tau_blind = (ld / max(r["s_back"], 0.1)) + dt_s + rep_s
                if (t_casc - (tau_blind + tau_exec_s)) > 0.0:
                    act += 1
            grid["cells"][lk][dk] = round(act / max(1, len(props)), 4)
    return grid


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--track-a-script", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v31_audit/scripts/run_v31_ca_paris_deconfounded.py")
    parser.add_argument("--prev-json", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v31_audit/track_a_deconfounded/track_a_deconfounded_summary.json")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v32_audit/track_a")
    args = parser.parse_args()

    t0 = time.monotonic()
    import importlib.util
    spec = importlib.util.spec_from_file_location("ta_mod", args.track_a_script)
    ta_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ta_mod)

    td_dir = Path(args.s0_root) / "traffident_xtraffic" / "range_extracted"
    corridors = ta_mod.load_ca_topology(td_dir)
    r_m05, p_m05 = ta_mod.extract_ca_month(td_dir, corridors, 2023, 5, "2023_p05.npy", "incidents_y2023.csv")
    r_m10, p_m10 = ta_mod.extract_ca_month(td_dir, corridors, 2023, 10, "2023_p10.npy", "incidents_y2023.csv")
    dev_reals, dev_plcs = r_m05 + r_m10, p_m05 + p_m10
    conf_reals, conf_plcs = ta_mod.extract_ca_month(td_dir, corridors, 2024, 5, "2024_p05.npy", "incidents_y2024.csv")

    # Add exact s_back = sow * w (w = 5.0 m/s in CA mainline FD)
    for r in dev_reals + conf_reals:
        r["s_back"] = r["sow"] * 5.0

    # 1. Unified Delta-matched H2 Actionability Grid (eliminates v3.0/v3.1 mixing in Fig. 3a!)
    h2_grid_dev = compute_h2_actionability_grid(dev_reals)
    h2_grid_2024 = compute_h2_actionability_grid(conf_reals)

    # 2. Zero-Overlap Strictly Frozen 2023->2024 H2 Ladder + Conformal + Selective Abstention
    top_types = ["Hazard", "NoInj", "UnknInj", "1141", "Other"]

    def build_features(recs: list[dict], lead_min: int):
        filt = [r for r in recs if (r["onset_min_f60"] is None or r["onset_min_f60"] >= float(lead_min))]
        y = np.array([1 if (r["onset_min_f60"] is not None and r["onset_min_f60"] >= float(lead_min)) else 0 for r in filt], dtype=np.int64)
        g = np.array([r["cid"] for r in filt])
        X0 = np.array([[r["l1_m"] / 1000.0, math.sin(2 * math.pi * r["hour"] / 24.0), math.cos(2 * math.pi * r["hour"] / 24.0), r["wk"]] for r in filt], dtype=np.float64)
        X1 = np.hstack([X0, np.array([[r["rho0"]] for r in filt], dtype=np.float64)])
        X2 = np.hstack([X1, np.array([[r["s0_dv_5m"], r["s0_occ_5m"]] if lead_min == 5 else [r["s0_dv_10m"], r["s0_occ_10m"]] for r in filt], dtype=np.float64)])
        toh = np.array([[1.0 if r["type"] == tp else 0.0 for tp in top_types] for r in filt], dtype=np.float64)
        X3 = np.hstack([X2, toh])
        X4 = np.hstack([X3, np.array([[r["dur_min"] / 60.0, r["s0_dv_full"], min(r["psi"], 10.0), r["sow"]] for r in filt], dtype=np.float64)])
        return {"Info-0": X0, "Info-1": X1, "Info-2": X2, "Info-3": X3, "Info-4_expost_ceiling": X4}, y, g

    ladder_v32 = {}
    for suite_name, lead_min in (("strict_5m_lead_0pct_overlap", 5), ("strict_10m_lead_0pct_overlap", 10)):
        Xd, yd, gd = build_features(dev_reals, lead_min)
        Xc, yc, _ = build_features(conf_reals, lead_min)
        gkf = GroupKFold(n_splits=5)
        suite_res = {
            "n_dev_eligible": int(len(yd)),
            "pos_rate_dev": round(float(np.mean(yd)), 4),
            "n_2024_eligible": int(len(yc)),
            "pos_rate_2024": round(float(np.mean(yc)), 4),
            "strictly_frozen_2023_conformal_and_thresholds": True,
            "rungs": {},
        }
        for rung in ("Info-0", "Info-1", "Info-2", "Info-3", "Info-4_expost_ceiling"):
            oof = np.zeros(len(yd), dtype=np.float64)
            for tr, te in gkf.split(Xd[rung], yd, gd):
                sc = StandardScaler()
                clf = LogisticRegression(max_iter=300, C=1.0)
                clf.fit(sc.fit_transform(Xd[rung][tr]), yd[tr])
                oof[te] = clf.predict_proba(sc.transform(Xd[rung][te]))[:, 1]
            sc_f = StandardScaler()
            clf_f = LogisticRegression(max_iter=300, C=1.0)
            clf_f.fit(sc_f.fit_transform(Xd[rung]), yd)
            p_2024 = clf_f.predict_proba(sc_f.transform(Xc[rung]))[:, 1]
            entry = {
                "dev_oof_auroc": compute_auroc(yd, oof),
                "dev_oof_brier": round(float(np.mean((oof - yd) ** 2)), 4),
                "conf_2024_auroc": compute_auroc(yc, p_2024),
                "conf_2024_brier": round(float(np.mean((p_2024 - yc) ** 2)), 4),
            }
            if rung == "Info-3":
                dev_cal, frozen = fit_dev_conformal_and_abstention(yd, oof)
                c24_cal = apply_frozen_conformal_and_abstention(yc, p_2024, frozen)
                entry["dev_calibration_and_abstention"] = dev_cal
                entry["conf_2024_calibration_and_abstention"] = c24_cal
            suite_res["rungs"][rung] = entry
        ladder_v32[suite_name] = suite_res

    # Merge seamlessly with existing verified Track A JSON (keeping exact CA23/CA24/Paris blocks!)
    prev = json.loads(Path(args.prev_json).read_text(encoding="utf-8"))
    prev["stage"] = "v32_TrackA_deconfounded_H1_and_strictly_frozen_H2"
    prev["governance"]["strictly_frozen_2023_conformal_zero_2024_leakage"] = True
    prev["governance"]["unified_delta_matched_h2_actionability_grid"] = True
    prev["california_zero_overlap_causal_ladder"] = ladder_v32
    prev["h2_actionability_grid_delta_matched_dev"] = h2_grid_dev
    prev["h2_actionability_grid_delta_matched_2024"] = h2_grid_2024
    prev["elapsed_v32_patch_s"] = round(time.monotonic() - t0, 2)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(prev, indent=2)
    (out_dir / "track_a_v32_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
