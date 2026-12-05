#!/usr/bin/env python3
"""v10.0 Stage V10-3 Step C2: Pure NumPy/SciPy Frozen Probabilistic Forecast Fitting,
Calibration & Live Chronological Delayed-Feedback Mondrian ACI Evaluation.

Strictly separates:
  - Train (`inc_id 1..180`, nominal): model fitting + 5-fold stratified CV for L2 regularization
  - Calibration (`inc_id 181..300`, nominal): Mondrian class-conditional conformal score tables
    `S_0 = {p_hat_i : Y_i = 0}`, `S_1 = {1 - p_hat_i : Y_i = 1}` & fixed `EqualRate_ProbThreshold`
  - Held-out Chronological Test (`inc_id 301..500`):
      * `301..400`: nominal `1.0x` demand regime
      * `401..500`: `+15%` peak-surge distribution-shift regime

Runs TWO live delayed-feedback Mondrian ACI loops (`gamma = 0.02`, `alpha = 0.10`, plus sensitivity
grid `alpha in {0.05, 0.10, 0.15, 0.20}`) using a strict min-heap `t_avail <= T_issue(k)`:
  1. `Delayed_Mondrian_ACI_RefFeedback`: counterfactual baseline stopping time
     `t_avail = T_disp + (t_hit - t_0)` if `Y=1` else `T_disp + 1200 s`.
  2. `Delayed_Mondrian_ACI_ActionCensored`: updates ONLY on un-metered incidents (`{0}` or `{0,1}`),
     because metering on `{1}` censors the unmitigated counterfactual `Y(0)`!

Compares against:
  - `Static_Mondrian_Conformal` (`gamma = 0`)
  - `EqualRate_ProbThreshold_Cal` (calibration-locked threshold matching cal `{1}` rate)
  - `EqualRate_ProbThreshold_MatchedTest` (ex-post matched action count on test stream for strict
    conformal-vs-sparsity isolation, answering Astra `I9-08`!)
  - `NoAbstain_AllNonZero` (acts on `{1}` AND `{0,1}`)
  - `Always_Meter` & `LabelOracle_SameRule`

Exports compact `v10_r3_model_bundle.json` (used live inside TraCI for 90-min continuous shifts!)
and `v10_r3_forecast_and_aci_summary.json` (zero heavy arrays).
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np
from scipy.optimize import minimize


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35.0, 35.0)))


def fit_l2_logreg(X: np.ndarray, y: np.ndarray, lam: float = 1.0) -> tuple[np.ndarray, float]:
    n, d = X.shape
    y_f = y.astype(np.float64)

    def loss_grad(w_b: np.ndarray) -> tuple[float, np.ndarray]:
        w = w_b[:-1]
        b = w_b[-1]
        z = X @ w + b
        # Stable log-loss
        ll = np.mean(np.logaddexp(0.0, z) - y_f * z) + 0.5 * (lam / n) * float(np.dot(w, w))
        p = _sigmoid(z)
        diff = (p - y_f) / n
        gw = X.T @ diff + (lam / n) * w
        gb = float(np.sum(diff))
        return float(ll), np.append(gw, gb)

    res = minimize(loss_grad, np.zeros(d + 1, dtype=np.float64), jac=True, method="L-BFGS-B")
    return res.x[:-1], float(res.x[-1])


def fit_gbdt_stumps(X: np.ndarray, y: np.ndarray, n_trees: int = 80, lr: float = 0.08, reg: float = 5.0) -> dict[str, Any]:
    """Pure-NumPy regularized gradient-boosted decision stumps (depth-1 additive logistic trees)."""
    y_f = y.astype(np.float64)
    p0 = float(np.clip(np.mean(y_f), 1e-4, 1.0 - 1e-4))
    init_logit = math.log(p0 / (1.0 - p0))
    F = np.full(len(y_f), init_logit, dtype=np.float64)
    n, d = X.shape
    cand_splits = [np.unique(np.quantile(X[:, j], np.linspace(0.1, 0.9, 9))) for j in range(d)]
    stumps = []
    for _ in range(n_trees):
        p = _sigmoid(F)
        g = p - y_f
        h = np.maximum(1e-6, p * (1.0 - p))
        best_gain = -1e18
        best = None
        G_tot = float(np.sum(g))
        H_tot = float(np.sum(h))
        parent_score = (G_tot * G_tot) / (H_tot + reg)
        for j in range(d):
            col = X[:, j]
            for thr in cand_splits[j]:
                m = col <= thr
                GL = float(np.sum(g[m]))
                HL = float(np.sum(h[m]))
                GR = G_tot - GL
                HR = H_tot - HL
                if HL < 1.0 or HR < 1.0:
                    continue
                gain = (GL * GL) / (HL + reg) + (GR * GR) / (HR + reg) - parent_score
                if gain > best_gain:
                    best_gain = gain
                    best = (int(j), float(thr), float(-GL / (HL + reg)), float(-GR / (HR + reg)))
        if best is None or best_gain <= 1e-6:
            break
        j, thr, vL, vR = best
        F += lr * np.where(X[:, j] <= thr, vL, vR)
        stumps.append({"j": j, "thr": round(thr, 6), "vL": round(lr * vL, 6), "vR": round(lr * vR, 6)})
    return {"init_logit": round(init_logit, 6), "stumps": stumps}


def predict_gbdt(X: np.ndarray, mod: dict[str, Any]) -> np.ndarray:
    F = np.full(len(X), float(mod["init_logit"]), dtype=np.float64)
    for st in mod["stumps"]:
        F += np.where(X[:, st["j"]] <= st["thr"], st["vL"], st["vR"])
    return _sigmoid(F)


def compute_auroc(y: np.ndarray, p: np.ndarray) -> float | None:
    pos = p[y == 1]
    neg = p[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    diff = pos[:, None] - neg[None, :]
    return round(float(np.mean((diff > 0.0) + 0.5 * (diff == 0.0))), 4)


def compute_auprc(y: np.ndarray, p: np.ndarray) -> float | None:
    n_pos = int(np.sum(y == 1))
    if n_pos == 0:
        return None
    order = np.argsort(-p, kind="mergesort")
    ys = y[order]
    tp = np.cumsum(ys == 1)
    prec = tp / np.arange(1, len(ys) + 1)
    return round(float(np.sum(prec[ys == 1]) / n_pos), 4)


def compute_ece(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> float:
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = max(1, len(y))
    for i in range(n_bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < n_bins - 1 else p <= edges[i + 1])
        if np.any(m):
            ece += (float(np.sum(m)) / n) * abs(float(np.mean(y[m])) - float(np.mean(p[m])))
    return round(ece, 4)


def conformal_quantile(scores_sorted: np.ndarray, alpha_t: float) -> float:
    n = len(scores_sorted)
    if n == 0:
        return 1.0
    if alpha_t <= 0.0:
        return 1.0 + 1e-9
    if alpha_t >= 1.0:
        return -1e-9
    k = int(math.ceil((n + 1) * (1.0 - alpha_t)))
    k = max(1, min(n, k))
    return float(scores_sorted[k - 1])


def run_delayed_mondrian_aci(
    test_rows: list[dict[str, Any]],
    p_test: np.ndarray,
    y_test: np.ndarray,
    cal_s0: np.ndarray,
    cal_s1: np.ndarray,
    alpha: float = 0.10,
    gamma: float = 0.02,
    action_censored: bool = False,
    label_key_thit: str = "t_hit_065",
) -> dict[str, Any]:
    """Run strictly chronological delayed-feedback Mondrian ACI with min-heap `t_avail <= T_issue`."""
    s0_sorted = np.sort(cal_s0)
    s1_sorted = np.sort(cal_s1)
    a0 = float(alpha)
    a1 = float(alpha)
    pending: list[tuple[float, int, int, float, float, float]] = []  # (t_avail, idx, y, p, q0_used, q1_used)
    n_pending_at_issue: list[int] = []
    lags_pos: list[float] = []
    lags_neg: list[float] = []
    n_updates_y0 = n_updates_y1 = n_censored_skipped = 0

    sets_out: list[str] = []
    a0_trace: list[float] = []
    a1_trace: list[float] = []
    q0_trace: list[float] = []
    q1_trace: list[float] = []

    for i, row in enumerate(test_rows):
        t_disp = float(row["dispatch_clock_s"])
        t_issue_wall = t_disp + 60.0
        # 1. Drain ALL matured callbacks strictly with `t_avail <= t_issue_wall`!
        while pending and pending[0][0] <= t_issue_wall:
            _, _, y_m, p_m, q0_m, q1_m = heapq.heappop(pending)
            if y_m == 0:
                err0 = 1.0 if p_m > q0_m else 0.0
                a0 = max(0.0, min(1.0, a0 + gamma * (alpha - err0)))
                n_updates_y0 += 1
            else:
                err1 = 1.0 if (1.0 - p_m) > q1_m else 0.0
                a1 = max(0.0, min(1.0, a1 + gamma * (alpha - err1)))
                n_updates_y1 += 1

        n_pending_at_issue.append(len(pending))
        q0 = conformal_quantile(s0_sorted, a0)
        q1 = conformal_quantile(s1_sorted, a1)
        pi = float(p_test[i])
        inc_0 = (pi <= q0)
        inc_1 = ((1.0 - pi) <= q1)
        if inc_0 and inc_1:
            ps = "{0,1}"
        elif inc_1:
            ps = "{1}"
        elif inc_0:
            ps = "{0}"
        else:
            ps = "{}"
        sets_out.append(ps)
        a0_trace.append(round(a0, 5))
        a1_trace.append(round(a1, 5))
        q0_trace.append(round(q0, 5))
        q1_trace.append(round(q1, 5))

        yi = int(y_test[i])
        acted = (ps == "{1}")
        if action_censored and acted:
            n_censored_skipped += 1
            continue

        # Exact stopping-time maturation delay
        t_hit = row.get(label_key_thit)
        if yi == 1 and t_hit is not None:
            lag_s = max(1.0, float(t_hit) - float(row["t_issue"]))
            lags_pos.append(lag_s)
        else:
            lag_s = 1200.0 - 60.0  # 1,140 s after t_issue (= 1,200 s post-onset!)
            lags_neg.append(lag_s)
        heapq.heappush(pending, (t_issue_wall + lag_s, i, yi, pi, q0, q1))

    def _slice_stats(idxs: list[int]) -> dict[str, Any]:
        sub_y = y_test[idxs]
        sub_s = [sets_out[j] for j in idxs]
        n = len(idxs)
        cov = sum(1 for yv, sv in zip(sub_y, sub_s) if (str(int(yv)) in sv))
        pos_i = [k for k, yv in enumerate(sub_y) if yv == 1]
        neg_i = [k for k, yv in enumerate(sub_y) if yv == 0]
        cov_p = sum(1 for k in pos_i if "1" in sub_s[k])
        cov_n = sum(1 for k in neg_i if "0" in sub_s[k])
        n_s1 = sum(1 for sv in sub_s if sv == "{1}")
        n_s0 = sum(1 for sv in sub_s if sv == "{0}")
        n_s01 = sum(1 for sv in sub_s if sv == "{0,1}")
        n_emp = sum(1 for sv in sub_s if sv == "{}")
        tp_s1 = sum(1 for yv, sv in zip(sub_y, sub_s) if sv == "{1}" and yv == 1)
        fp_s1 = n_s1 - tp_s1
        return {
            "n": n,
            "n_pos": len(pos_i),
            "n_neg": len(neg_i),
            "base_rate": round(len(pos_i) / max(1, n), 4),
            "marginal_coverage": round(cov / max(1, n), 4),
            "pos_coverage": round(cov_p / len(pos_i), 4) if pos_i else None,
            "neg_coverage": round(cov_n / len(neg_i), 4) if neg_i else None,
            "frac_single_1": round(n_s1 / max(1, n), 4),
            "frac_single_0": round(n_s0 / max(1, n), 4),
            "frac_abstain_01": round(n_s01 / max(1, n), 4),
            "frac_empty": round(n_emp / max(1, n), 4),
            "n_single_1": n_s1,
            "tp_single_1": tp_s1,
            "fp_single_1": fp_s1,
            "ppv_single_1": round(tp_s1 / n_s1, 4) if n_s1 > 0 else None,
            "tpr_single_1": round(tp_s1 / len(pos_i), 4) if pos_i else None,
            "fpr_single_1": round(fp_s1 / len(neg_i), 4) if neg_i else None,
        }

    idx_all = list(range(len(test_rows)))
    idx_nom = [i for i, r in enumerate(test_rows) if r["regime"] == "test_nominal"]
    idx_srg = [i for i, r in enumerate(test_rows) if r["regime"] == "test_surge_15pct"]

    return {
        "alpha": alpha,
        "gamma": gamma,
        "action_censored": action_censored,
        "n_updates_y0": n_updates_y0,
        "n_updates_y1": n_updates_y1,
        "n_censored_acted_skipped": n_censored_skipped,
        "n_still_pending_at_stream_end": len(pending),
        "median_pending_at_issue": round(float(np.median(n_pending_at_issue)), 2),
        "max_pending_at_issue": int(max(n_pending_at_issue)) if n_pending_at_issue else 0,
        "median_pos_lag_s": round(float(np.median(lags_pos)), 1) if lags_pos else None,
        "median_neg_lag_s": round(float(np.median(lags_neg)), 1) if lags_neg else None,
        "overall": _slice_stats(idx_all),
        "test_nominal": _slice_stats(idx_nom),
        "test_surge_15pct": _slice_stats(idx_srg),
        "pred_sets": sets_out,
        "final_alpha0": round(a0, 5),
        "final_alpha1": round(a1, 5),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--c1-dir", required=True)
    ap.add_argument("--target-key", default="y_065", choices=["y_065", "y_055", "y_045"])
    ap.add_argument("--out-bundle", required=True)
    ap.add_argument("--out-summary", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    thit_key = args.target_key.replace("y_", "t_hit_")
    pre_key = args.target_key.replace("y_", "pre_hit_")

    rows: list[dict[str, Any]] = []
    for fp in sorted(Path(args.c1_dir).glob("v10_r3_c1_b0_*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        rows.extend(d["runs"])
    rows.sort(key=lambda r: int(r["inc_id"]))
    seen_ids = [int(r["inc_id"]) for r in rows]
    assert seen_ids == list(range(1, 501)), f"Expected inc_id 1..500, got {len(seen_ids)} unique={len(set(seen_ids))}"

    # Verify target threshold base rates transparently across ALL 3 candidate thresholds
    prevalence_audit = {}
    for split_lbl in ("train", "cal", "test_nominal", "test_surge_15pct"):
        sub = [r for r in rows if (r["split"] == split_lbl if split_lbl in ("train", "cal") else r["regime"] == split_lbl)]
        prevalence_audit[split_lbl] = {
            "n": len(sub),
            "y_065_pos": sum(int(r["y_065"]) for r in sub),
            "y_065_rate": round(sum(int(r["y_065"]) for r in sub) / len(sub), 4),
            "pre_hit_065": sum(int(r["pre_hit_065"]) for r in sub),
            "y_055_pos": sum(int(r["y_055"]) for r in sub),
            "y_055_rate": round(sum(int(r["y_055"]) for r in sub) / len(sub), 4),
            "y_045_pos": sum(int(r["y_045"]) for r in sub),
            "y_045_rate": round(sum(int(r["y_045"]) for r in sub) / len(sub), 4),
            "by_n_blk_y065": {
                str(nb): {
                    "n": sum(1 for r in sub if r["n_blk"] == nb),
                    "pos": sum(int(r["y_065"]) for r in sub if r["n_blk"] == nb),
                }
                for nb in (1, 2, 3)
            },
        }

    tr_rows = [r for r in rows if r["split"] == "train"]
    ca_rows = [r for r in rows if r["split"] == "cal"]
    te_rows = [r for r in rows if r["split"] == "test"]
    te_rows.sort(key=lambda r: int(r["dispatch_clock_s"]))

    X_tr_raw = np.array([r["features_at_issue"] for r in tr_rows], dtype=np.float64)
    y_tr = np.array([int(r[args.target_key]) for r in tr_rows], dtype=int)
    X_ca_raw = np.array([r["features_at_issue"] for r in ca_rows], dtype=np.float64)
    y_ca = np.array([int(r[args.target_key]) for r in ca_rows], dtype=int)
    X_te_raw = np.array([r["features_at_issue"] for r in te_rows], dtype=np.float64)
    y_te = np.array([int(r[args.target_key]) for r in te_rows], dtype=int)

    # Fit scaler STRICTLY on training set!
    mu = np.mean(X_tr_raw, axis=0)
    sd = np.where(np.std(X_tr_raw, axis=0) > 1e-8, np.std(X_tr_raw, axis=0), 1.0)
    X_tr = (X_tr_raw - mu) / sd
    X_ca = (X_ca_raw - mu) / sd
    X_te = (X_te_raw - mu) / sd

    # 5-fold deterministic CV on TRAIN ONLY for L2 penalty lambda
    best_lam, best_cv_ll = 5.0, 1e18
    for lam in (0.5, 1.0, 2.0, 5.0, 10.0, 25.0, 50.0):
        lls = []
        for fold in range(5):
            va_m = (np.arange(len(y_tr)) % 5) == fold
            w_f, b_f = fit_l2_logreg(X_tr[~va_m], y_tr[~va_m], lam=lam)
            pf = np.clip(_sigmoid(X_tr[va_m] @ w_f + b_f), 1e-7, 1.0 - 1e-7)
            lls.append(float(-np.mean(y_tr[va_m] * np.log(pf) + (1 - y_tr[va_m]) * np.log(1 - pf))))
        mll = float(np.mean(lls))
        if mll < best_cv_ll:
            best_cv_ll = mll
            best_lam = lam

    w_lr, b_lr = fit_l2_logreg(X_tr, y_tr, lam=best_lam)
    p_ca_lr = _sigmoid(X_ca @ w_lr + b_lr)
    p_te_lr = _sigmoid(X_te @ w_lr + b_lr)

    # Nonlinear GBDT comparator strictly on TRAIN ONLY
    gbdt_mod = fit_gbdt_stumps(X_tr_raw, y_tr, n_trees=60, lr=0.08, reg=8.0)
    p_ca_gb = predict_gbdt(X_ca_raw, gbdt_mod)
    p_te_gb = predict_gbdt(X_te_raw, gbdt_mod)

    # Primary frozen model: L2 Logistic Regression (also report GBDT side-by-side!)
    cal_s0_lr = np.sort(p_ca_lr[y_ca == 0])
    cal_s1_lr = np.sort(1.0 - p_ca_lr[y_ca == 1])
    q0_alpha10 = conformal_quantile(cal_s0_lr, 0.10)
    cal_rate_s1 = float(np.mean(p_ca_lr > q0_alpha10))
    # Matched-rate probability threshold locked strictly on calibration set (no test peeking!)
    eq_thr_cal = float(np.quantile(p_ca_lr, max(0.0, min(1.0, 1.0 - cal_rate_s1))))

    aci_static = run_delayed_mondrian_aci(te_rows, p_te_lr, y_te, cal_s0_lr, cal_s1_lr, alpha=0.10, gamma=0.0, action_censored=False, label_key_thit=thit_key)
    aci_ref_g02 = run_delayed_mondrian_aci(te_rows, p_te_lr, y_te, cal_s0_lr, cal_s1_lr, alpha=0.10, gamma=0.02, action_censored=False, label_key_thit=thit_key)
    aci_ref_g05 = run_delayed_mondrian_aci(te_rows, p_te_lr, y_te, cal_s0_lr, cal_s1_lr, alpha=0.10, gamma=0.05, action_censored=False, label_key_thit=thit_key)
    aci_cen_g02 = run_delayed_mondrian_aci(te_rows, p_te_lr, y_te, cal_s0_lr, cal_s1_lr, alpha=0.10, gamma=0.02, action_censored=True, label_key_thit=thit_key)

    # Exact ex-post test-matched action count threshold (answers Astra I9-08: separates conformal vs sparsity!)
    k_act_ref = int(aci_ref_g02["overall"]["n_single_1"])
    if k_act_ref <= 0:
        eq_thr_matched = 1.01
    elif k_act_ref >= len(p_te_lr):
        eq_thr_matched = -0.01
    else:
        sorted_p = np.sort(p_te_lr)[::-1]
        eq_thr_matched = float(0.5 * (sorted_p[k_act_ref - 1] + sorted_p[k_act_ref]))

    # Alpha frontier sensitivity
    alpha_frontier = {}
    for a_val in (0.05, 0.10, 0.15, 0.20):
        res_a = run_delayed_mondrian_aci(te_rows, p_te_lr, y_te, cal_s0_lr, cal_s1_lr, alpha=a_val, gamma=0.02, action_censored=False, label_key_thit=thit_key)
        alpha_frontier[f"{a_val:.2f}"] = {k: v for k, v in res_a.items() if k != "pred_sets"}

    # GBDT ACI check
    cal_s0_gb = np.sort(p_ca_gb[y_ca == 0])
    cal_s1_gb = np.sort(1.0 - p_ca_gb[y_ca == 1])
    aci_gb_ref = run_delayed_mondrian_aci(te_rows, p_te_gb, y_te, cal_s0_gb, cal_s1_gb, alpha=0.10, gamma=0.02, action_censored=False, label_key_thit=thit_key)

    nom_m = np.array([r["regime"] == "test_nominal" for r in te_rows])
    srg_m = ~nom_m

    def _m_eval(p_arr: np.ndarray) -> dict[str, Any]:
        return {
            "overall": {"auroc": compute_auroc(y_te, p_arr), "auprc": compute_auprc(y_te, p_arr), "ece": compute_ece(y_te, p_arr), "brier": round(float(np.mean((p_arr - y_te) ** 2)), 4)},
            "test_nominal": {"auroc": compute_auroc(y_te[nom_m], p_arr[nom_m]), "auprc": compute_auprc(y_te[nom_m], p_arr[nom_m]), "ece": compute_ece(y_te[nom_m], p_arr[nom_m])},
            "test_surge_15pct": {"auroc": compute_auroc(y_te[srg_m], p_arr[srg_m]), "auprc": compute_auprc(y_te[srg_m], p_arr[srg_m]), "ece": compute_ece(y_te[srg_m], p_arr[srg_m])},
        }

    # Per-incident decision table for exact counterfactual pairing on test 301..500
    per_inc_decisions = []
    for i, r in enumerate(te_rows):
        per_inc_decisions.append({
            "inc_id": int(r["inc_id"]),
            "regime": r["regime"],
            "n_blk": int(r["n_blk"]),
            "dur_s": int(r["dur_s"]),
            "load_factor": float(r["load_factor"]),
            "y_true": int(y_te[i]),
            "pre_hit": int(r[pre_key]),
            "p_lr": round(float(p_te_lr[i]), 6),
            "p_gbdt": round(float(p_te_gb[i]), 6),
            "set_static": aci_static["pred_sets"][i],
            "set_aci_ref_g02": aci_ref_g02["pred_sets"][i],
            "set_aci_ref_g05": aci_ref_g05["pred_sets"][i],
            "set_aci_cen_g02": aci_cen_g02["pred_sets"][i],
            "set_gbdt_aci_ref": aci_gb_ref["pred_sets"][i],
            "act_eqrate_cal": int(p_te_lr[i] >= eq_thr_cal),
            "act_eqrate_matched_test": int(p_te_lr[i] >= eq_thr_matched),
        })

    bundle = {
        "target_key": args.target_key,
        "alpha": 0.10,
        "best_cv_lambda": best_lam,
        "q0_single_1_prob_thresh": round(q0_alpha10, 6),
        "equal_rate_prob_thresh": round(eq_thr_cal, 6),
        "equal_rate_matched_test_thresh": round(eq_thr_matched, 6),
        "cal_scores_y0_sorted": [round(float(x), 6) for x in cal_s0_lr],
        "cal_scores_y1_sorted": [round(float(x), 6) for x in cal_s1_lr],
        "logreg": {
            "scaler_mean": [round(float(x), 6) for x in mu],
            "scaler_scale": [round(float(x), 6) for x in sd],
            "coef": [round(float(x), 6) for x in w_lr],
            "intercept": round(b_lr, 6),
        },
        "gbdt": gbdt_mod,
    }
    Path(args.out_bundle).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_bundle).write_text(json.dumps(bundle, indent=2), encoding="utf-8")

    summary = {
        "stage": "V10_3_C2_same_target_same_clock_forecast_and_delayed_aci",
        "primary_target": args.target_key,
        "clock_note": "Strictly causal 10-s live SUMO detector features on [t_0 - 300, t_issue = t_0 + 60 s]; actuation at t_act = t_0 + 70 s; ALL Y=0 and Y=1 are real registered physical blockages.",
        "prevalence_audit": prevalence_audit,
        "logreg_cv_best_lambda": best_lam,
        "logreg_cv_logloss": round(best_cv_ll, 4),
        "discrimination_and_calibration": {
            "logreg_l2": _m_eval(p_te_lr),
            "gbdt_stumps": _m_eval(p_te_gb),
            "cal_logreg_auroc": compute_auroc(y_ca, p_ca_lr),
            "cal_gbdt_auroc": compute_auroc(y_ca, p_ca_gb),
        },
        "thresholds": {
            "q0_static_alpha10": round(q0_alpha10, 5),
            "cal_single1_rate": round(cal_rate_s1, 4),
            "equal_rate_prob_thresh_cal": round(eq_thr_cal, 5),
            "equal_rate_prob_thresh_matched_test": round(eq_thr_matched, 5),
        },
        "conformal_variants_logreg": {
            "static_mondrian_g00": {k: v for k, v in aci_static.items() if k != "pred_sets"},
            "delayed_aci_ref_g02": {k: v for k, v in aci_ref_g02.items() if k != "pred_sets"},
            "delayed_aci_ref_g05": {k: v for k, v in aci_ref_g05.items() if k != "pred_sets"},
            "delayed_aci_action_censored_g02": {k: v for k, v in aci_cen_g02.items() if k != "pred_sets"},
        },
        "conformal_gbdt_delayed_aci_ref_g02": {k: v for k, v in aci_gb_ref.items() if k != "pred_sets"},
        "alpha_frontier_delayed_aci_ref_g02": alpha_frontier,
        "per_incident_test_decisions": per_inc_decisions,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    Path(args.out_summary).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_summary).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "prevalence": {k: f"{v['y_065_pos']}/{v['n']} ({v['y_065_rate']:.3f})" for k, v in prevalence_audit.items()},
        "lr_auroc": summary["discrimination_and_calibration"]["logreg_l2"]["overall"]["auroc"],
        "gbdt_auroc": summary["discrimination_and_calibration"]["gbdt_stumps"]["overall"]["auroc"],
        "static_srg_cov": aci_static["test_surge_15pct"]["pos_coverage"],
        "aci_ref_g02_overall": aci_ref_g02["overall"],
        "aci_ref_g02_surge": aci_ref_g02["test_surge_15pct"],
        "aci_cen_g02_overall": aci_cen_g02["overall"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
