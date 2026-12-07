#!/usr/bin/env python3
"""v12.0 Stage V12-B1: Existing-Asset Server Audit (ZERO new traffic simulation).

Audits the archived post-fix 24 shards in `results_v11/c1_live_r2/` and the archived
SLC N=200 single-blockage counterfactual replay (`results_r3_c3/`) to close:
  - F11: Strict duplicate-rejecting event-key set audit across all 5,760 event records
         (4 strata x 6 trajectories x 8 shifts x 5 slots x 6 arms = 5,760; 960 exogenous
         disruption slots; 6 independent adaptive histories per stratum).
  - F01: Exact two-world label divergence audit comparing realized history-conditional
         `y_obs_sim` = Y_i(H_i, 0; pi_{>i}) on un-metered / probed episodes against the
         all-baseline counterfactual `base_y` = Y_i(0_bar), plus counting subsequent
         actuations landing inside the [t_issue, t_avail] maturation window, plus
         separate coverage evaluation vs `y_obs_sim` (unweighted & IPW) vs `base_y`.
  - F03: Honest trajectory-clustered paired inference (n = 6 independent adaptive
         histories per stratum): raw 6 trajectory means, exact paired t_5 95% CI,
         paired cluster bootstrap 95% CI (whole 8-shift trajectories preserving
         nominal->surge order), exact Wilcoxon/sign P-value, AND trajectory-clustered
         simultaneous max-|t| movement-class 95% CIs side-by-side with prior 48-row CIs.
  - F10: Direct paired arm-vs-arm difference CIs on both SLC N=200 static replay and
         v11 c1_live_r2 (n=6), so policies are NEVER ranked by comparing individual
         CIs against zero.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np
from scipy.stats import t as student_t, wilcoxon

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v11_closure",
    _HERE.parent / "v10_closure",
    Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts"),
):
    if (_cand / "run_v11_b1_identity_and_stats_audit.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v11_b1_identity_and_stats_audit as b1mod  # noqa: E402
import run_v10_r3_fit_and_aci as fitmod  # noqa: E402

STRATA = ("slc_b0", "slc_b20", "bcn1875_b0", "paris_b0")
ARMS = (
    "Baseline_Fixed",
    "Always_Meter",
    "PriorCal_Prob",
    "FullMondrian_Censored",
    "FullMondrian_IPW_Probe15",
    "Oracle_TrueLabel",
)


def trajectory_paired_stats(
    arm_traj_vals: np.ndarray,
    base_traj_vals: np.ndarray,
    n_boot: int = 10000,
    seed: int = 20261271,
) -> dict[str, Any]:
    """Exact paired cluster inference over n independent adaptive histories."""
    a = np.asarray(arm_traj_vals, dtype=np.float64)
    b = np.asarray(base_traj_vals, dtype=np.float64)
    assert a.shape == b.shape and a.ndim == 1 and len(a) >= 2
    n = len(a)
    diffs = a - b
    mean_d = float(np.mean(diffs))
    mean_b = float(np.mean(b))
    sd_d = float(np.std(diffs, ddof=1))
    se_d = sd_d / math.sqrt(n)
    t_crit = float(student_t.ppf(0.975, df=n - 1))
    t_ci = [mean_d - t_crit * se_d, mean_d + t_crit * se_d]
    pct_mean = 100.0 * mean_d / mean_b if abs(mean_b) > 1e-12 else 0.0
    pct_t_ci = [100.0 * x / mean_b if abs(mean_b) > 1e-12 else 0.0 for x in t_ci]

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    bd = diffs[idx].mean(axis=1)
    bb = b[idx].mean(axis=1)
    boot_ci = [float(np.quantile(bd, 0.025)), float(np.quantile(bd, 0.975))]
    bp = np.where(np.abs(bb) > 1e-12, 100.0 * bd / bb, 0.0)
    pct_boot_ci = [float(np.quantile(bp, 0.025)), float(np.quantile(bp, 0.975))]

    nz = diffs[np.abs(diffs) > 1e-12]
    if len(nz) == 0:
        w_p = 1.0
    else:
        try:
            w_p = float(wilcoxon(nz, alternative="two-sided", method="exact").pvalue)
        except Exception:
            w_p = float(wilcoxon(nz, alternative="two-sided").pvalue)
    n_neg = int(np.sum(diffs < -1e-12))
    n_pos = int(np.sum(diffs > 1e-12))
    n_tie = int(n - n_neg - n_pos)
    return {
        "n_independent_units": n,
        "base_mean": round(mean_b, 3),
        "arm_mean": round(float(np.mean(a)), 3),
        "diff_mean": round(mean_d, 3),
        "diff_sd": round(sd_d, 3),
        "diff_se": round(se_d, 3),
        "diff_t_ci95": [round(t_ci[0], 3), round(t_ci[1], 3)],
        "diff_cluster_boot_ci95": [round(boot_ci[0], 3), round(boot_ci[1], 3)],
        "pct_mean": round(pct_mean, 3),
        "pct_t_ci95": [round(pct_t_ci[0], 3), round(pct_t_ci[1], 3)],
        "pct_cluster_boot_ci95": [round(pct_boot_ci[0], 3), round(pct_boot_ci[1], 3)],
        "wilcoxon_p_exact": round(w_p, 6),
        "wins_neg": n_neg,
        "losses_pos": n_pos,
        "ties": n_tie,
        "unit_diffs": [round(float(x), 3) for x in diffs],
    }


def trajectory_simultaneous_equity(
    diff_by_cls: dict[str, np.ndarray],
    base_by_cls: dict[str, np.ndarray],
    n_boot: int = 10000,
    seed: int = 20261273,
) -> dict[str, Any]:
    """Trajectory-clustered simultaneous max-|t| studentized 95% CIs + Holm-Bonferroni."""
    return b1mod.simultaneous_class_stats(diff_by_cls, base_by_cls, n_boot=n_boot, seed=seed)


def audit_live_r2(res_dir: Path) -> dict[str, Any]:
    seen_sh: dict[tuple, dict] = {}
    seen_ev: dict[tuple, dict] = {}
    dup_sh = 0
    dup_ev = 0
    raw_sh = 0
    raw_ev = 0
    shard_files = sorted(res_dir.glob("*.json"))
    for fp in shard_files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        st_n = str(d["stratum"])
        tid = int(d["traj_id"])
        for arm_obj in d["arm_results"]:
            arm = str(arm_obj["arm"])
            for r in arm_obj["shifts"]:
                raw_sh += 1
                sk = (st_n, tid, int(r["shift_idx"]), arm)
                if sk in seen_sh:
                    dup_sh += 1
                else:
                    seen_sh[sk] = r
            for er in arm_obj["events"]:
                raw_ev += 1
                ek = (st_n, tid, int(er["global_idx"]), arm)
                if ek in seen_ev:
                    dup_ev += 1
                else:
                    seen_ev[ek] = er

    exp_sh = {(st, t, s, arm) for st in STRATA for t in range(1, 7) for s in range(1, 9) for arm in ARMS}
    exp_ev = {(st, t, g, arm) for st in STRATA for t in range(1, 7) for g in range(40) for arm in ARMS}
    miss_sh = len(exp_sh - set(seen_sh))
    unexp_sh = len(set(seen_sh) - exp_sh)
    miss_ev = len(exp_ev - set(seen_ev))
    unexp_ev = len(set(seen_ev) - exp_ev)

    strata_out: dict[str, Any] = {}
    for st in STRATA:
        base_y = {(t, g): int(seen_ev[(st, t, g, "Baseline_Fixed")]["y_obs_sim"]) for t in range(1, 7) for g in range(40)}
        # Per-trajectory mean shift delay (over 8 shifts; plus 4 nominal & 4 surge)
        base_traj_all = np.array([
            np.mean([seen_sh[(st, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for s in range(1, 9)])
            for t in range(1, 7)
        ])
        base_traj_nom = np.array([
            np.mean([seen_sh[(st, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for s in range(1, 5)])
            for t in range(1, 7)
        ])
        base_traj_srg = np.array([
            np.mean([seen_sh[(st, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for s in range(5, 9)])
            for t in range(1, 7)
        ])
        keys_48 = [(t, s) for t in range(1, 7) for s in range(1, 9)]
        b48 = np.array([seen_sh[(st, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for t, s in keys_48])

        cls_keys = sorted(seen_sh[(st, 1, 1, "Baseline_Fixed")]["class_delay_vehh"].keys())
        cls_keys = [c for c in cls_keys if any(seen_sh[(st, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) > 0 for t, s in keys_48)]

        arm_trajs: dict[str, np.ndarray] = {"Baseline_Fixed": base_traj_all}
        arms_info: dict[str, Any] = {}
        for arm in ARMS[1:]:
            at_all = np.array([np.mean([seen_sh[(st, t, s, arm)]["common_od_delay_vehh"] for s in range(1, 9)]) for t in range(1, 7)])
            at_nom = np.array([np.mean([seen_sh[(st, t, s, arm)]["common_od_delay_vehh"] for s in range(1, 5)]) for t in range(1, 7)])
            at_srg = np.array([np.mean([seen_sh[(st, t, s, arm)]["common_od_delay_vehh"] for s in range(5, 9)]) for t in range(1, 7)])
            arm_trajs[arm] = at_all
            a48 = np.array([seen_sh[(st, t, s, arm)]["common_od_delay_vehh"] for t, s in keys_48])

            # Two-world label divergence (F01) + subsequent action inside [t_issue, t_avail]
            n_unmet = n_unmet_dis = 0
            n_prob = n_prob_dis = 0
            n_act = n_act_dis = 0
            n_subseq_act_in_win = 0
            n_subseq_unmet_in_win = 0
            n_slot_0_unmet = n_slot_0_dis = 0
            n_slot_gt0_unmet = n_slot_gt0_dis = 0
            yobs_cov_unmet_all = []
            yobs_cov_unmet_neg = []
            yobs_cov_unmet_pos = []
            ipw_w_all = []
            ipw_cov_all = []
            ipw_w_neg = []
            ipw_cov_neg = []
            base_cov_all = []
            base_cov_neg = []
            for t in range(1, 7):
                evs_t = [seen_ev[(st, t, g, arm)] for g in range(40)]
                for g, er in enumerate(evs_t):
                    yo = int(er["y_obs_sim"])
                    yb = base_y[(t, g)]
                    acted = bool(er["acted"])
                    probed = bool(er["probed"])
                    is_s1 = bool(er["is_s1"])
                    cov_o = 1.0 if ((yo == 0 and er["in0"]) or (yo == 1 and er["in1"])) else 0.0
                    cov_b = 1.0 if ((yb == 0 and er["in0"]) or (yb == 1 and er["in1"])) else 0.0
                    base_cov_all.append(cov_b)
                    if yb == 0:
                        base_cov_neg.append(cov_b)
                    slot = g % 5
                    # Check if next event in the SAME shift actuated before this event's label matured
                    t_av = float(er.get("abs_t_avail", 0.0))
                    subseq_hit = False
                    for g2 in range(g + 1, (g // 5 + 1) * 5):
                        e2 = evs_t[g2]
                        t2_act = float(e2.get("abs_t_issue", 0.0)) + 10.0
                        if bool(e2["acted"]) and t2_act <= t_av:
                            subseq_hit = True
                            break
                    if subseq_hit:
                        n_subseq_act_in_win += 1
                    if acted:
                        n_act += 1
                        if yo != yb:
                            n_act_dis += 1
                    else:
                        n_unmet += 1
                        if yo != yb:
                            n_unmet_dis += 1
                        if subseq_hit:
                            n_subseq_unmet_in_win += 1
                        if slot == 0:
                            n_slot_0_unmet += 1
                            if yo != yb:
                                n_slot_0_dis += 1
                        else:
                            n_slot_gt0_unmet += 1
                            if yo != yb:
                                n_slot_gt0_dis += 1
                        yobs_cov_unmet_all.append(cov_o)
                        if yo == 0:
                            yobs_cov_unmet_neg.append(cov_o)
                        else:
                            yobs_cov_unmet_pos.append(cov_o)
                        if probed:
                            n_prob += 1
                            if yo != yb:
                                n_prob_dis += 1
                        w = (1.0 / 0.15) if (is_s1 and probed) else (1.0 if not is_s1 else 0.0)
                        if w > 0.0:
                            ipw_w_all.append(w); ipw_cov_all.append(cov_o)
                            if yo == 0:
                                ipw_w_neg.append(w); ipw_cov_neg.append(cov_o)

            # Trajectory-clustered movement equity (n = 6!)
            db_t = {
                c: np.array([
                    np.mean([seen_sh[(st, t, s, arm)]["class_delay_vehh"].get(c, 0.0) - seen_sh[(st, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) for s in range(1, 9)])
                    for t in range(1, 7)
                ])
                for c in cls_keys
            }
            bb_t = {
                c: np.array([
                    np.mean([seen_sh[(st, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) for s in range(1, 9)])
                    for t in range(1, 7)
                ])
                for c in cls_keys
            }
            eq_traj6 = trajectory_simultaneous_equity(db_t, bb_t, n_boot=10000, seed=20261273) if cls_keys else None

            arms_info[arm] = {
                "traj_n6_all": trajectory_paired_stats(at_all, base_traj_all, n_boot=10000, seed=20261271),
                "traj_n6_nom": trajectory_paired_stats(at_nom, base_traj_nom, n_boot=10000, seed=20261272),
                "traj_n6_surge": trajectory_paired_stats(at_srg, base_traj_srg, n_boot=10000, seed=20261274),
                "legacy_shift_48_row_boot_ref": b1mod.paired_boot(a48, b48, n_boot=10000, seed=20261222),
                "two_world_label_divergence": {
                    "n_events": 240,
                    "n_unmetered": n_unmet,
                    "n_unmetered_disagree_yobs_vs_base": n_unmet_dis,
                    "frac_unmetered_disagree": round(n_unmet_dis / n_unmet, 4) if n_unmet else None,
                    "n_slot0_unmetered": n_slot_0_unmet,
                    "n_slot0_unmetered_disagree": n_slot_0_dis,
                    "n_slot_gt0_unmetered": n_slot_gt0_unmet,
                    "n_slot_gt0_unmetered_disagree": n_slot_gt0_dis,
                    "n_probed": n_prob,
                    "n_probed_disagree_yobs_vs_base": n_prob_dis,
                    "frac_probed_disagree": round(n_prob_dis / n_prob, 4) if n_prob else None,
                    "n_acted": n_act,
                    "n_acted_disagree_yobs_vs_base": n_act_dis,
                    "n_events_with_subseq_act_in_label_window": n_subseq_act_in_win,
                    "frac_events_with_subseq_act_in_window": round(n_subseq_act_in_win / 240.0, 4),
                    "n_unmetered_with_subseq_act_in_window": n_subseq_unmet_in_win,
                    "cov_vs_realized_yobs_unmetered_marg": round(float(np.mean(yobs_cov_unmet_all)), 4) if yobs_cov_unmet_all else None,
                    "cov_vs_realized_yobs_unmetered_neg": round(float(np.mean(yobs_cov_unmet_neg)), 4) if yobs_cov_unmet_neg else None,
                    "cov_vs_realized_yobs_unmetered_pos": round(float(np.mean(yobs_cov_unmet_pos)), 4) if yobs_cov_unmet_pos else None,
                    "cov_vs_realized_yobs_ipw_marg": round(float(np.average(ipw_cov_all, weights=ipw_w_all)), 4) if ipw_w_all else None,
                    "cov_vs_realized_yobs_ipw_neg": round(float(np.average(ipw_cov_neg, weights=ipw_w_neg)), 4) if ipw_w_neg else None,
                    "cov_vs_external_base_y_all_marg": round(float(np.mean(base_cov_all)), 4),
                    "cov_vs_external_base_y_all_neg": round(float(np.mean(base_cov_neg)), 4) if base_cov_neg else None,
                },
                "simultaneous_movement_equity_traj_n6": eq_traj6,
            }

        # Direct paired arm-vs-arm contrasts across n = 6 independent trajectories (F10!)
        pair_defs = [
            ("Always_Meter", "FullMondrian_Censored"),
            ("Always_Meter", "FullMondrian_IPW_Probe15"),
            ("Always_Meter", "PriorCal_Prob"),
            ("FullMondrian_IPW_Probe15", "FullMondrian_Censored"),
            ("FullMondrian_Censored", "PriorCal_Prob"),
        ]
        paired_contrasts = {
            f"{a1}__minus__{a2}": trajectory_paired_stats(arm_trajs[a1], arm_trajs[a2], n_boot=10000, seed=20261275)
            for a1, a2 in pair_defs
        }
        strata_out[st] = {"arms": arms_info, "direct_paired_arm_contrasts_n6": paired_contrasts}

    return {
        "shard_files_read": len(shard_files),
        "shift_key_audit": {
            "expected": len(exp_sh), "raw_read": raw_sh, "unique": len(seen_sh),
            "duplicates": dup_sh, "missing": miss_sh, "unexpected": unexp_sh,
            "exact_1to1": (dup_sh == 0 and miss_sh == 0 and unexp_sh == 0 and raw_sh == len(exp_sh)),
        },
        "event_key_audit": {
            "expected": len(exp_ev), "raw_read": raw_ev, "unique": len(seen_ev),
            "duplicates": dup_ev, "missing": miss_ev, "unexpected": unexp_ev,
            "exact_1to1": (dup_ev == 0 and miss_ev == 0 and unexp_ev == 0 and raw_ev == len(exp_ev)),
            "exogenous_disruption_slots": 4 * 6 * 8 * 5,
            "independent_adaptive_histories_per_stratum": 6,
            "note": "5,760 equals 960 exogenous disruption slots replicated across 6 paired policy arms; independent adaptive units per stratum equal 6.",
        },
        "strata": strata_out,
    }


def audit_slc_static_paired_contrasts(stage_dir: Path) -> dict[str, Any]:
    """Direct paired strategy-vs-strategy contrasts on archived SLC N=200 static replay (F10)."""
    r3_c1_dir = stage_dir / "results_r3_c1"
    r3_c3_dir = stage_dir / "results_r3_c3"
    bundle_p = stage_dir / "outputs" / "v10_r3_model_bundle.json"
    if not (r3_c1_dir.exists() and r3_c3_dir.exists() and bundle_p.exists()):
        return {"available": False}
    # Reuse archived b1mod event reconstruction if available
    c1_map = {}
    for fp in sorted(r3_c1_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d.get("runs", d.get("records", d.get("results", []))):
            c1_map[int(r["inc_id"])] = r
    c3_map = {}
    for fp in sorted(r3_c3_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d.get("runs", d.get("records", d.get("results", []))):
            ck = (f"b{int(round(100*float(r['bypass_frac'])))}__{r['arm']}", int(r["inc_id"]))
            c3_map[ck] = r

    bnd = json.loads(bundle_p.read_text(encoding="utf-8"))
    test_ids = list(range(301, 501))
    ys = np.array([int(c1_map[i].get("y_065", c1_map[i].get("y_true_065", c1_map[i].get("y_spill_065", 0)))) for i in test_ids], dtype=int)
    lr = bnd["logreg"]
    mu = np.asarray(lr["scaler_mean"], dtype=np.float64)
    sc = np.asarray(lr["scaler_scale"], dtype=np.float64)
    w = np.asarray(lr["coef"], dtype=np.float64).ravel()
    b0 = float(np.asarray(lr["intercept"]).ravel()[0])
    if isinstance(c1_map[301].get("features_at_issue"), list):
        feats = np.asarray([c1_map[i]["features_at_issue"] for i in test_ids], dtype=np.float64)
    else:
        feats = np.asarray([c1_map[i]["features_60s"] for i in test_ids], dtype=np.float64)
    probs = 1.0 / (1.0 + np.exp(-np.clip(((feats - mu) / np.where(sc > 1e-12, sc, 1.0)) @ w + b0, -40.0, 40.0)))
    s0 = np.asarray(bnd.get("cal_scores_y0_sorted") or bnd["cal_s0_sorted"], dtype=np.float64)
    s1 = np.asarray(bnd.get("cal_scores_y1_sorted") or bnd["cal_s1_sorted"], dtype=np.float64)
    prior_thr = float(bnd.get("q0_single_1_prob_thresh", fitmod.conformal_quantile(s0, 0.10)))
    t_iss_arr = np.array([
        (float(c1_map[i]["dispatch_clock_s"]) if float(c1_map[i].get("dispatch_clock_s", -1)) >= 0 else float(k) * 1800.0 + float(c1_map[i]["t_0"])) + 60.0
        for k, i in enumerate(test_ids)
    ], dtype=np.float64)
    t_av_arr = np.array([
        (float(c1_map[i]["dispatch_clock_s"]) if float(c1_map[i].get("dispatch_clock_s", -1)) >= 0 else float(k) * 1800.0 + float(c1_map[i]["t_0"]))
        + (float(c1_map[i]["t_hit_065"]) - float(c1_map[i]["t_0"]) if (ys[k] == 1 and c1_map[i].get("t_hit_065") is not None) else 1200.0)
        for k, i in enumerate(test_ids)
    ], dtype=np.float64)

    # Exact replay triggers matching run_v10_r3_fit_and_aci.py & run_v11_b1
    import heapq
    def run_aci(censored: bool) -> np.ndarray:
        a0 = a1 = 0.10; gamma = 0.02; hp = []; acted = np.zeros(len(test_ids), dtype=bool)
        for k in range(len(test_ids)):
            p, y = float(probs[k]), int(ys[k])
            while hp and hp[0][0] <= t_iss_arr[k]:
                _, yy, err = heapq.heappop(hp)
                if yy == 0:
                    a0 = float(np.clip(a0 + gamma * (0.10 - err), 0.0, 1.0))
                else:
                    a1 = float(np.clip(a1 + gamma * (0.10 - err), 0.0, 1.0))
            q0 = float(fitmod.conformal_quantile(s0, a0))
            q1 = float(fitmod.conformal_quantile(s1, a1))
            in0 = p <= q0; in1 = (1.0 - p) <= q1
            s1_flag = (in1 and not in0)
            acted[k] = s1_flag
            err = 0.0 if ((y == 0 and in0) or (y == 1 and in1)) else 1.0
            if (not censored) or (not s1_flag):
                heapq.heappush(hp, (float(t_av_arr[k]), y, err))
        return acted

    trigs = {
        "Always_Meter": np.ones(200, dtype=bool),
        "PriorCal_Prob": probs > prior_thr,
        "Delayed_ACI_Ref_1": run_aci(False),
        "ActionCensored_ACI_1": run_aci(True),
        "Label_Oracle": ys == 1,
    }
    def _get_d(rec: dict) -> float:
        if "metrics" in rec and isinstance(rec["metrics"], dict):
            return float(rec["metrics"]["common_od_delay_vehh"])
        return float(rec["common_od_delay_vehh"])
    b0_base_vec = np.array([_get_d(c1_map[i]) for i in test_ids])
    b20_base_vec = np.array([_get_d(c3_map[("b20__Baseline_Fixed", i)]) for i in test_ids]) if ("b20__Baseline_Fixed", 301) in c3_map else None
    out = {"available": True, "n_events": 200, "trigger_counts": {k: int(v.sum()) for k, v in trigs.items()}, "cells": {}}
    for cell_lbl, ck_m, bd in (
        ("b0_SA_WH_Dir_Causal", "b0__SA_WH_Dir_Causal", b0_base_vec),
        ("b0_FixedHold_Causal", "b0__FixedHold_Causal", b0_base_vec),
        ("b20_SA_WH_Dir_Causal", "b20__SA_WH_Dir_Causal", b20_base_vec),
        ("b20_FixedHold_Causal", "b20__FixedHold_Causal", b20_base_vec),
    ):
        if bd is None or (ck_m, 301) not in c3_map:
            continue
        md = np.array([_get_d(c3_map[(ck_m, i)]) for i in test_ids])
        cell = cell_lbl
        delays = {tk: np.where(mask, md, bd) for tk, mask in trigs.items()}
        delays["Baseline_Fixed"] = bd
        pairs = [
            ("Always_Meter", "Delayed_ACI_Ref_1"),
            ("Always_Meter", "ActionCensored_ACI_1"),
            ("Always_Meter", "PriorCal_Prob"),
            ("Delayed_ACI_Ref_1", "ActionCensored_ACI_1"),
            ("Delayed_ACI_Ref_1", "PriorCal_Prob"),
            ("Delayed_ACI_Ref_1", "Baseline_Fixed"),
            ("Always_Meter", "Baseline_Fixed"),
            ("ActionCensored_ACI_1", "Baseline_Fixed"),
        ]
        c_res = {}
        for x, y_k in pairs:
            pb = b1mod.paired_boot(delays[x], delays[y_k], n_boot=10000, seed=20261276)
            df = delays[x] - delays[y_k]
            nz = df[np.abs(df) > 1e-12]
            wp = float(wilcoxon(nz).pvalue) if len(nz) > 0 else 1.0
            c_res[f"{x}__minus__{y_k}"] = {**pb, "n_discordant": int(len(nz)), "wilcoxon_p": round(wp, 6)}
        out["cells"][cell] = c_res
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-dir", type=Path, default=Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage"))
    ap.add_argument("--live-dir", type=Path, default=None)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()
    t0 = time.time()
    ldir = args.live_dir or (args.stage_dir / "results_v11" / "c1_live_r2")
    res = {
        "stage": "v12_b1_existing_live_and_paired_audit",
        "elapsed_s": 0.0,
        "v11_live_r2_audit": audit_live_r2(ldir),
        "slc_n200_direct_paired_contrasts": audit_slc_static_paired_contrasts(args.stage_dir),
    }
    res["elapsed_s"] = round(time.time() - t0, 2)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    ev_a = res["v11_live_r2_audit"]["event_key_audit"]
    print(f"V12-B1 OK in {res['elapsed_s']}s | events={ev_a['unique']}/{ev_a['expected']} dup={ev_a['duplicates']} exact={ev_a['exact_1to1']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
