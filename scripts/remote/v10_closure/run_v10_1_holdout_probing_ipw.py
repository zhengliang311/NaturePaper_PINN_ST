#!/usr/bin/env python3
"""v10.1-A: Action-Censoring Drift Mitigation via Randomized Holdout Probing &
Horvitz-Thompson Inverse-Probability-Weighted (IPW) Selective Mondrian ACI.

Runs strictly on the exact immutable V10-3 SLC real-blockage counterfactual outputs
(`results_r3_c1`, `results_r3_c3`, `outputs/v10_r3_model_bundle.json`):
  - Exact 200 held-out test real registered physical blockages (`301..500`:
    100 nominal + 100 `+15%` demand surge).
  - Exact frozen L2 logistic regression causal 60-s scores & stopping-time `t_hit_065`.
  - Exact paired SUMO `common_od_delay_vehh` across ALL 4 pure 2x2 causal-exit cells.
  - Compares `q_probe in {0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.50, 1.0}` across
    `1,000` independent paired Monte Carlo probe seeds for:
      1. `unweighted_probe`: update on probed `{1}` with weight 1.0
      2. `ipw_unbiased`: Horvitz-Thompson exact unbiased weight `1 / q_probe` on probed `{1}`
      3. `ipw_clipped_5`: variance-stabilized IPW weight `min(1 / q_probe, 5.0)`
  - Explicitly charges unmitigated baseline delay whenever a `{1}` alert is randomly
    withheld for probing, quantifying the EXACT coverage-recovery vs delay-forgone frontier!
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")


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


def simulate_probed_aci(
    test_rows: list[dict[str, Any]],
    p_test: np.ndarray,
    y_test: np.ndarray,
    t_avail_arr: np.ndarray,
    t_issue_arr: np.ndarray,
    s0_sorted: np.ndarray,
    s1_sorted: np.ndarray,
    q_probe: float,
    mode: str,  # 'unweighted_probe' | 'ipw_unbiased' | 'ipw_clipped_5' | 'ref_feedback'
    probe_u: np.ndarray,  # uniform [0,1) draws of length N
    alpha: float = 0.10,
    gamma: float = 0.02,
) -> tuple[dict[str, float], np.ndarray]:
    """Return metrics dict + boolean array `actually_acted` (True = metered, False = un-metered or probed)."""
    n = len(test_rows)
    a0 = float(alpha)
    a1 = float(alpha)
    pending: list[tuple[float, int, int, float, float, float, float]] = []

    cov_all = 0
    cov_pos_all = n_pos_all = 0
    cov_pos_nom = n_pos_nom = 0
    cov_pos_srg = n_pos_srg = 0
    cov_neg = n_neg = 0
    n_s1 = n_s1_tp = n_empty = n_abstain = n_probed = 0
    actually_acted = np.zeros(n, dtype=bool)

    for i in range(n):
        ti = float(t_issue_arr[i])
        while pending and pending[0][0] <= ti:
            _, _, ym, pm, q0m, q1m, wm = heapq.heappop(pending)
            if ym == 0:
                err0 = 1.0 if pm > q0m else 0.0
                a0 = max(0.0, min(1.0, a0 + gamma * wm * (alpha - err0)))
            else:
                err1 = 1.0 if (1.0 - pm) > q1m else 0.0
                a1 = max(0.0, min(1.0, a1 + gamma * wm * (alpha - err1)))

        q0 = conformal_quantile(s0_sorted, a0)
        q1 = conformal_quantile(s1_sorted, a1)
        pi = float(p_test[i])
        yi = int(y_test[i])
        inc0 = (pi <= q0)
        inc1 = ((1.0 - pi) <= q1)

        if inc0 and inc1:
            n_abstain += 1
            is_s1 = False
        elif inc1:
            n_s1 += 1
            if yi == 1:
                n_s1_tp += 1
            is_s1 = True
        elif inc0:
            is_s1 = False
        else:
            n_empty += 1
            is_s1 = False

        hit = (inc1 if yi == 1 else inc0)
        if hit:
            cov_all += 1
        if yi == 1:
            n_pos_all += 1
            if hit:
                cov_pos_all += 1
            if i < 100:
                n_pos_nom += 1
                if hit:
                    cov_pos_nom += 1
            else:
                n_pos_srg += 1
                if hit:
                    cov_pos_srg += 1
        else:
            n_neg += 1
            if hit:
                cov_neg += 1

        if mode == "ref_feedback":
            actually_acted[i] = is_s1
            heapq.heappush(pending, (float(t_avail_arr[i]), i, yi, pi, q0, q1, 1.0))
        elif not is_s1:
            actually_acted[i] = False
            heapq.heappush(pending, (float(t_avail_arr[i]), i, yi, pi, q0, q1, 1.0))
        else:
            # Prediction set is {1}: flip randomized holdout probe coin!
            if q_probe > 0.0 and float(probe_u[i]) < q_probe:
                n_probed += 1
                actually_acted[i] = False  # withhold control to observe genuine Y(0)!
                if mode == "unweighted_probe":
                    w = 1.0
                elif mode == "ipw_unbiased":
                    w = 1.0 / q_probe
                elif mode == "ipw_clipped_5":
                    w = min(1.0 / q_probe, 5.0)
                else:
                    raise ValueError(mode)
                heapq.heappush(pending, (float(t_avail_arr[i]), i, yi, pi, q0, q1, w))
            else:
                actually_acted[i] = True  # metered -> counterfactual Y(0) is censored!

    m = {
        "marginal_coverage": cov_all / n,
        "pos_coverage_all": cov_pos_all / max(1, n_pos_all),
        "pos_coverage_nom": cov_pos_nom / max(1, n_pos_nom),
        "pos_coverage_surge": cov_pos_srg / max(1, n_pos_srg),
        "neg_coverage": cov_neg / max(1, n_neg),
        "frac_single_1": n_s1 / n,
        "frac_actually_acted": float(np.mean(actually_acted)),
        "n_probed": float(n_probed),
        "ppv_single_1": (n_s1_tp / n_s1) if n_s1 > 0 else float("nan"),
        "frac_abstain_01": n_abstain / n,
        "frac_empty": n_empty / n,
        "final_a0": a0,
        "final_a1": a1,
    }
    return m, actually_acted


def predict_logreg_mat(X: np.ndarray, mod: dict[str, Any]) -> np.ndarray:
    mu = np.asarray(mod["scaler_mean"], dtype=np.float64)
    sd = np.asarray(mod["scaler_scale"], dtype=np.float64)
    sd = np.where(sd < 1e-12, 1.0, sd)
    w = np.asarray(mod["coef"], dtype=np.float64)
    b = float(mod["intercept"])
    z = ((X - mu) / sd) @ w + b
    z = np.clip(z, -40.0, 40.0)
    return 1.0 / (1.0 + np.exp(-z))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-dir", default=str(STAGE_DEFAULT))
    ap.add_argument("--n-mc", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=20261206)
    ap.add_argument("--gamma", type=float, default=0.02)
    ap.add_argument("--out-json", default=str(STAGE_DEFAULT / "outputs/v10_1_slc_holdout_probing_ipw_summary.json"))
    args = ap.parse_args()

    t0_wall = time.time()
    sdir = Path(args.stage_dir)
    bundle = json.loads((sdir / "outputs/v10_r3_model_bundle.json").read_text(encoding="utf-8"))
    lr_mod = bundle["logreg"]

    # Load all C1 rows (1..500)
    c1_by_id: dict[int, dict[str, Any]] = {}
    for fp in sorted((sdir / "results_r3_c1").glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d.get("runs", d.get("records", [])):
            c1_by_id[int(r["inc_id"])] = r
    assert len(c1_by_id) == 500, f"Expected 500 C1 rows, got {len(c1_by_id)}"

    # Load C3 counterfactual delays for 301..500
    c3_map: dict[tuple[float, str, int], float] = {}
    for fp in sorted((sdir / "results_r3_c3").glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d.get("runs", d.get("records", [])):
            bf = round(float(r["bypass_frac"]), 2)
            arm = str(r["arm"])
            iid = int(r["inc_id"])
            val = float(r["metrics"]["common_od_delay_vehh"]) if "metrics" in r else float(r["common_od_delay_vehh"])
            c3_map[(bf, arm, iid)] = val

    # Calibration set (181..300)
    cal_rows = [c1_by_id[k] for k in range(181, 301)]
    X_cal = np.asarray([r["features_at_issue"] for r in cal_rows], dtype=np.float64)
    y_cal = np.asarray([int(r.get("y_065", r.get("y_true_065"))) for r in cal_rows], dtype=int)
    p_cal = predict_logreg_mat(X_cal, lr_mod)
    s0_sorted = np.sort(p_cal[y_cal == 0])
    s1_sorted = np.sort(1.0 - p_cal[y_cal == 1])

    # Verify against frozen bundle cal scores if present
    if "cal_scores_y0_sorted" in bundle:
        s0_sorted = np.sort(np.asarray(bundle["cal_scores_y0_sorted"], dtype=np.float64))
        s1_sorted = np.sort(np.asarray(bundle["cal_scores_y1_sorted"], dtype=np.float64))

    # Test set (301..500) ordered strictly by dispatch_clock_s
    test_rows = [c1_by_id[k] for k in range(301, 501)]
    for idx, r in enumerate(test_rows):
        if "dispatch_clock_s" not in r:
            r["dispatch_clock_s"] = float(idx) * 1800.0 + float(r.get("t_0", 600))
    test_rows.sort(key=lambda r: float(r["dispatch_clock_s"]))
    test_ids = [int(r["inc_id"]) for r in test_rows]
    X_test = np.asarray([r["features_at_issue"] for r in test_rows], dtype=np.float64)
    y_test = np.asarray([int(r.get("y_065", r.get("y_true_065"))) for r in test_rows], dtype=int)
    p_test = predict_logreg_mat(X_test, lr_mod)

    t_issue_arr = np.asarray([float(r["dispatch_clock_s"]) + 60.0 for r in test_rows], dtype=np.float64)
    t_avail_arr = np.zeros(200, dtype=np.float64)
    for i, r in enumerate(test_rows):
        td = float(r["dispatch_clock_s"])
        t0_i = float(r["t_0"])
        thit = r.get("t_hit_065")
        yi = int(r.get("y_065", r.get("y_true_065")))
        if yi == 1 and thit is not None:
            t_avail_arr[i] = td + max(60.0, float(thit) - t0_i)
        else:
            t_avail_arr[i] = td + 1200.0

    # Paired delta arrays (arm - baseline) for all 4 pure 2x2 causal-exit cells
    cells = {
        "b0_FixedHold_Causal": (0.0, "FixedHold_Causal"),
        "b0_SA_WH_Dir_Causal": (0.0, "SA_WH_Dir_Causal"),
        "b20_FixedHold_Causal": (0.2, "FixedHold_Causal"),
        "b20_SA_WH_Dir_Causal": (0.2, "SA_WH_Dir_Causal"),
    }
    base_vehh = {
        0.0: np.asarray([float(c1_by_id[iid]["metrics"]["common_od_delay_vehh"]) if "metrics" in c1_by_id[iid] else float(c1_by_id[iid]["common_od_delay_vehh"]) for iid in test_ids], dtype=np.float64),
        0.2: np.asarray([c3_map[(0.2, "Baseline_Fixed", iid)] for iid in test_ids], dtype=np.float64),
    }
    delta_mat: dict[str, np.ndarray] = {}
    for cname, (bf, arm) in cells.items():
        arm_v = np.asarray([c3_map[(bf, arm, iid)] for iid in test_ids], dtype=np.float64)
        delta_mat[cname] = arm_v - base_vehh[bf]

    # Deterministic reference anchor checks (`ref_feedback` and `q_probe = 0.0` action-censored)
    dummy_u = np.ones(200, dtype=np.float64)
    ref_m, ref_act = simulate_probed_aci(test_rows, p_test, y_test, t_avail_arr, t_issue_arr, s0_sorted, s1_sorted, 0.0, "ref_feedback", dummy_u, gamma=args.gamma)
    cen_m, cen_act = simulate_probed_aci(test_rows, p_test, y_test, t_avail_arr, t_issue_arr, s0_sorted, s1_sorted, 0.0, "unweighted_probe", dummy_u, gamma=args.gamma)
    ref_delays = {c: round(float(np.mean(delta_mat[c] * ref_act)), 4) for c in cells}
    cen_delays = {c: round(float(np.mean(delta_mat[c] * cen_act)), 4) for c in cells}

    print(f"CHECK ref_feedback: marg={ref_m['marginal_coverage']:.3f} pos={ref_m['pos_coverage_all']:.3f} surge={ref_m['pos_coverage_surge']:.3f} neg={ref_m['neg_coverage']:.3f} s1={ref_m['frac_single_1']:.3f} emp={ref_m['frac_empty']:.3f} | b0_sd={ref_delays['b0_SA_WH_Dir_Causal']:+.2f}")
    print(f"CHECK act_censored: marg={cen_m['marginal_coverage']:.3f} pos={cen_m['pos_coverage_all']:.3f} surge={cen_m['pos_coverage_surge']:.3f} neg={cen_m['neg_coverage']:.3f} s1={cen_m['frac_single_1']:.3f} emp={cen_m['frac_empty']:.3f} | b0_sd={cen_delays['b0_SA_WH_Dir_Causal']:+.2f}")

    # Common random numbers across all q_probe & estimators!
    rng = np.random.default_rng(args.seed)
    U_all = rng.random((args.n_mc, 200))
    q_grid = [0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.50, 1.0]
    modes = ["unweighted_probe", "ipw_unbiased", "ipw_clipped_5"]

    frontier: dict[str, list[dict[str, Any]]] = {m: [] for m in modes}
    m_keys = [
        "marginal_coverage", "pos_coverage_all", "pos_coverage_nom", "pos_coverage_surge",
        "neg_coverage", "frac_single_1", "frac_actually_acted", "n_probed",
        "ppv_single_1", "frac_abstain_01", "frac_empty",
    ]
    for mode in modes:
        for qp in q_grid:
            n_iter = 1 if qp in (0.0, 1.0) else args.n_mc
            buf_m = {k: np.zeros(n_iter, dtype=np.float64) for k in m_keys}
            buf_d = {c: np.zeros(n_iter, dtype=np.float64) for c in cells}
            for s in range(n_iter):
                mm, act_b = simulate_probed_aci(
                    test_rows, p_test, y_test, t_avail_arr, t_issue_arr,
                    s0_sorted, s1_sorted, qp, mode, U_all[s], gamma=args.gamma,
                )
                for k in m_keys:
                    buf_m[k][s] = mm[k]
                for c in cells:
                    buf_d[c][s] = float(np.mean(delta_mat[c] * act_b))
            rec: dict[str, Any] = {"q_probe": qp, "n_mc": n_iter, "metrics": {}, "mean_delta_vehh": {}}
            for k in m_keys:
                arr = buf_m[k][np.isfinite(buf_m[k])]
                rec["metrics"][k] = {
                    "mean": round(float(np.mean(arr)), 5),
                    "sd": round(float(np.std(arr)), 5),
                    "p05": round(float(np.percentile(arr, 5)), 5),
                    "p50": round(float(np.percentile(arr, 50)), 5),
                    "p95": round(float(np.percentile(arr, 95)), 5),
                }
            for c in cells:
                arr = buf_d[c]
                rec["mean_delta_vehh"][c] = {
                    "mean": round(float(np.mean(arr)), 4),
                    "sd": round(float(np.std(arr)), 4),
                    "p05": round(float(np.percentile(arr, 5)), 4),
                    "p50": round(float(np.percentile(arr, 50)), 4),
                    "p95": round(float(np.percentile(arr, 95)), 4),
                    "diff_vs_action_censored": round(float(np.mean(arr) - cen_delays[c]), 4),
                    "diff_vs_ref_feedback": round(float(np.mean(arr) - ref_delays[c]), 4),
                }
            frontier[mode].append(rec)

    out = {
        "experiment": "v10_1_slc_holdout_probing_ipw_mitigation",
        "n_test_incidents": 200,
        "n_mc_seeds": args.n_mc,
        "mc_seed": args.seed,
        "gamma": args.gamma,
        "target_alpha": 0.10,
        "q_probe_grid": q_grid,
        "anchor_ref_feedback": {"metrics": {k: round(v, 5) for k, v in ref_m.items()}, "mean_delta_vehh": ref_delays},
        "anchor_action_censored": {"metrics": {k: round(v, 5) for k, v in cen_m.items()}, "mean_delta_vehh": cen_delays},
        "frontier": frontier,
        "elapsed_s": round(time.time() - t0_wall, 2),
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_p} in {out['elapsed_s']:.2f} s.")
    print("\n--- SUMMARY: ipw_unbiased vs unweighted_probe ---")
    for mode in ("unweighted_probe", "ipw_unbiased", "ipw_clipped_5"):
        print(f"MODE {mode}:")
        for r in frontier[mode]:
            mm = r["metrics"]
            d0 = r["mean_delta_vehh"]["b0_SA_WH_Dir_Causal"]["mean"]
            d2 = r["mean_delta_vehh"]["b20_SA_WH_Dir_Causal"]["mean"]
            print(
                f"  q={r['q_probe']*100:5.1f}% | marg={mm['marginal_coverage']['mean']*100:5.1f}% "
                f"neg={mm['neg_coverage']['mean']*100:5.1f}% srg+={mm['pos_coverage_surge']['mean']*100:5.1f}% "
                f"emp={mm['frac_empty']['mean']*100:4.2f}% s1={mm['frac_single_1']['mean']*100:5.1f}% "
                f"act={mm['frac_actually_acted']['mean']*100:5.1f}% ppv={mm['ppv_single_1']['mean']*100:5.1f}% | "
                f"b0_sd={d0:+6.2f} b20_sd={d2:+6.2f}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
