#!/usr/bin/env python3
"""v13.0 Stage V13-B: Zero-New-SUMO Server-Side Readout of Existing v10/v12 Assets.

Extracts directly from immutable archived HPC shards (no new traffic simulation):
  1. Exact unrounded two-sided Wilcoxon P-values for SLC n=200 single-event paired
     contrasts (SI Table S8; eliminates `round(p, 6) == 0.0` display, closes D07).
  2. Exact action-vector diff inventory (`a^I` vs `a^C` in `{0,1}^4`) across all 240
     shifts of `v12_r1/c1b_live` (slc_b0, slc_b20, bcn1875_b0), counting probe slots
     `P_slot`, endogenous adaptive flips `E_slot`, and distinct intermediate vectors
     needed for `V13-C2` zero-residual hybrid-policy decomposition (D03).
  3. Exact alerted vs non-alerted event counts and target-missingness breakdown on
     archived `v12` shards (D01).
  4. Exact `n = 20` independent-history simultaneous max-|t| movement-level 95% CIs
     and Holm-Bonferroni P-values for every dynamic arm vs `Baseline_Fixed` AND direct
     paired arm contrasts (`Always - ExAnte`, `Aug_IPW20 - Aug_Censored`) (D07).
  5. SLC 20%-bypass probability-model transfer diagnostic on archived `V12-C1a` `cal`
     baseline episodes (`n = 100` at 0% bypass vs `n = 100` at 20% bypass; shared
     0%-bypass L2 logistic regression): AUROC, Brier score, mean p_hat, prevalence,
     calibration gap, and score-quantile shift (D11).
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
from scipy.stats import wilcoxon

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v12_closure",
    _HERE.parent / "v11_closure",
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
    Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts"),
):
    if (_cand / "run_v12_b1_existing_live_audit.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v10_r3_fit_and_aci as fitmod  # noqa: E402
import run_v11_b1_identity_and_stats_audit as b1mod  # noqa: E402
import run_v12_b1_existing_live_audit as b1_12  # noqa: E402


def _fmt_p_exact(p: float) -> str:
    if p == 0.0:
        return "<1e-300"
    if p < 1e-4:
        return f"{p:.3e}"
    return f"{p:.6f}"


def audit_slc_n200_unrounded_p(stage_dir: Path) -> dict[str, Any]:
    """Re-read immutable v10 SLC n=200 shards to retain full scientific precision on Wilcoxon P."""
    import heapq

    r3_c1_dir = stage_dir / "results_r3_c1"
    r3_c3_dir = stage_dir / "results_r3_c3"
    bundle_p = stage_dir / "outputs" / "v10_r3_slc_model_bundle.json"
    if not (r3_c1_dir.exists() and r3_c3_dir.exists() and bundle_p.exists()):
        return {"available": False}

    c1_map: dict[int, dict] = {}
    for fp in sorted(r3_c1_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d.get("runs", d.get("records", d.get("results", []))):
            c1_map[int(r["inc_id"])] = r
    c3_map: dict[tuple[str, int], dict] = {}
    for fp in sorted(r3_c3_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d.get("runs", d.get("records", d.get("results", []))):
            ck = (f"b{int(round(100 * float(r['bypass_frac'])))}__{r['arm']}", int(r["inc_id"]))
            c3_map[ck] = r

    bnd = json.loads(bundle_p.read_text(encoding="utf-8"))
    test_ids = list(range(301, 501))
    ys = np.array(
        [int(c1_map[i].get("y_065", c1_map[i].get("y_true_065", c1_map[i].get("y_spill_065", 0)))) for i in test_ids],
        dtype=int,
    )
    lr = bnd["logreg"]
    mu = np.asarray(lr["scaler_mean"], dtype=np.float64)
    sc = np.asarray(lr["scaler_scale"], dtype=np.float64)
    w = np.asarray(lr["coef"], dtype=np.float64).ravel()
    b0 = float(np.asarray(lr["intercept"]).ravel()[0])
    key_f = "features_at_issue" if isinstance(c1_map[301].get("features_at_issue"), list) else "features_60s"
    feats = np.asarray([c1_map[i][key_f] for i in test_ids], dtype=np.float64)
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

    def run_aci(censored: bool) -> np.ndarray:
        a0 = a1 = 0.10
        gamma = 0.02
        hp: list[tuple[float, int, float]] = []
        acted = np.zeros(len(test_ids), dtype=bool)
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
            in0 = p <= q0
            in1 = (1.0 - p) <= q1
            s1_flag = in1 and (not in0)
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

    b0_base = np.array([_get_d(c1_map[i]) for i in test_ids])
    b20_base = np.array([_get_d(c3_map[("b20__Baseline_Fixed", i)]) for i in test_ids])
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
    out: dict[str, Any] = {"available": True, "n_events": 200, "cells": {}}
    for cell_lbl, ck_m, bd in (
        ("b0_SA_WH_Dir_Causal", "b0__SA_WH_Dir_Causal", b0_base),
        ("b0_FixedHold_Causal", "b0__FixedHold_Causal", b0_base),
        ("b20_SA_WH_Dir_Causal", "b20__SA_WH_Dir_Causal", b20_base),
        ("b20_FixedHold_Causal", "b20__FixedHold_Causal", b20_base),
    ):
        md = np.array([_get_d(c3_map[(ck_m, i)]) for i in test_ids])
        delays = {tk: np.where(mask, md, bd) for tk, mask in trigs.items()}
        delays["Baseline_Fixed"] = bd
        cres = {}
        for x, yk in pairs:
            pb = b1mod.paired_boot(delays[x], delays[yk], n_boot=10000, seed=20261276)
            df = delays[x] - delays[yk]
            nz = df[np.abs(df) > 1e-12]
            if len(nz) > 0:
                wres = wilcoxon(nz, zero_method="wilcox", alternative="two-sided")
                wp = float(wres.pvalue)
                wstat = float(wres.statistic)
                pos_n = int(np.sum(nz > 0))
                neg_n = int(np.sum(nz < 0))
                med_nz = float(np.median(nz))
            else:
                wp, wstat, pos_n, neg_n, med_nz = 1.0, 0.0, 0, 0, 0.0
            cres[f"{x}__minus__{yk}"] = {
                **pb,
                "n_discordant": int(len(nz)),
                "n_pos_diff": pos_n,
                "n_neg_diff": neg_n,
                "median_discordant_diff": round(med_nz, 4),
                "wilcoxon_stat": round(wstat, 2),
                "wilcoxon_p_exact": float(f"{wp:.6e}"),
                "wilcoxon_p_str": _fmt_p_exact(wp),
            }
        out["cells"][cell_lbl] = cres
    return out


def audit_slc_b20_model_shift(c1a_dir: Path, bundle_p: Path) -> dict[str, Any]:
    """Compare shared 0%-bypass logistic model calibration on SLC 0% vs 20% cal 101..200 (D11)."""
    bnd = json.loads(bundle_p.read_text(encoding="utf-8"))
    lr = bnd["strata"]["slc_b0"]["logreg"]
    mu = np.asarray(lr["scaler_mean"], dtype=np.float64)
    sc = np.asarray(lr["scaler_scale"], dtype=np.float64)
    w = np.asarray(lr["coef"], dtype=np.float64)
    b0 = float(lr["intercept"])

    seen: dict[tuple, dict] = {}
    for fp in sorted(c1a_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d["records"]:
            k = (r["city_tag"], round(float(r["bypass_frac"]), 2), r["mode_arm"], int(r["inc_id"]))
            seen[k] = r

    def eval_split(bf: float) -> dict[str, Any]:
        rows = [seen[("slc_700e_sb_osm", bf, "base", i)] for i in range(101, 201)]
        X = np.asarray([r["features_60s"] for r in rows], dtype=np.float64)
        y = np.asarray([int(r["y_conn_25m"]) for r in rows], dtype=int)
        p = 1.0 / (1.0 + np.exp(-np.clip(((X - mu) / sc) @ w + b0, -35.0, 35.0)))
        s0 = sorted(float(x) for x in p[y == 0])
        s1 = sorted(float(1.0 - x) for x in p[y == 1])
        # Compute paired G_cal and C_cal directly as cross-check
        g_list, c_list = [], []
        for i, r in zip(range(101, 201), rows):
            rm = seen[("slc_700e_sb_osm", bf, "meter", i)]
            db = float(r["common_od_delay_vehh"])
            dm = float(rm["common_od_delay_vehh"])
            if int(r["y_conn_25m"]) == 1:
                g_list.append(db - dm)
            else:
                c_list.append(dm - db)
        return {
            "n": len(rows),
            "n_pos": int(y.sum()),
            "n_neg": int((y == 0).sum()),
            "prevalence": round(float(y.mean()), 4),
            "mean_p_hat": round(float(p.mean()), 4),
            "calibration_bias_mean_p_minus_prev": round(float(p.mean() - y.mean()), 4),
            "auroc": round(float(fitmod.compute_auroc(y, p)), 4),
            "brier": round(float(np.mean((p - y) ** 2)), 4),
            "log_loss": round(float(np.mean(-(y * np.log(np.clip(p, 1e-12, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-12, 1))))), 4),
            "frac_p_gt_04043": round(float(np.mean(p > 0.404281)), 4),
            "q0_aug_alpha010": round(float(s0[int(math.ceil((len(s0) + 1) * 0.90)) - 1]) if int(math.ceil((len(s0) + 1) * 0.90)) <= len(s0) else 1.0, 5),
            "q1_aug_alpha010": round(float(s1[int(math.ceil((len(s1) + 1) * 0.90)) - 1]) if int(math.ceil((len(s1) + 1) * 0.90)) <= len(s1) else 1.0, 5),
            "G_cal_saved_vehh": round(float(np.mean(g_list)), 4),
            "C_cal_added_vehh": round(float(np.mean(c_list)), 4),
            "G_cal_median": round(float(np.median(g_list)), 4),
            "C_cal_median": round(float(np.median(c_list)), 4),
            "frac_y0_harmed_by_meter": round(float(np.mean(np.asarray(c_list) > 0)), 4),
        }

    b0_m = eval_split(0.0)
    b20_m = eval_split(0.2)
    # Count label agreement on same 100 incidents between 0% and 20% bypass
    y0 = np.asarray([int(seen[("slc_700e_sb_osm", 0.0, "base", i)]["y_conn_25m"]) for i in range(101, 201)])
    y20 = np.asarray([int(seen[("slc_700e_sb_osm", 0.2, "base", i)]["y_conn_25m"]) for i in range(101, 201)])
    return {
        "shared_model_source": "slc_700e_sb_osm 0% bypass train 1..100 + cal 101..200 conformal score pool",
        "slc_b0_cal100": b0_m,
        "slc_b20_cal100": b20_m,
        "label_flip_0pct_to_20pct_of_100": {
            "y0_1_to_y20_0": int(np.sum((y0 == 1) & (y20 == 0))),
            "y0_0_to_y20_1": int(np.sum((y0 == 0) & (y20 == 1))),
            "total_flipped": int(np.sum(y0 != y20)),
        },
        "note": "Shows both prevalence/score shift under 0%->20% bypass AND paired payoff shift on cal 101..200.",
    }


def audit_v12_c1b_shards(c1b_dir: Path) -> dict[str, Any]:
    """Extract action-vector inventory, missingness breakdown, and n=20 movement simultaneous CIs."""
    strata = ["slc_b0", "slc_b20", "bcn1875_b0"]
    arms = [
        "Baseline_Fixed", "Always_Meter", "PriorCal_Prob", "ExAnte_NetBenefit",
        "Mondrian_Aug_Censored", "Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20",
    ]
    seen_sh: dict[tuple, dict] = {}
    seen_ev: dict[tuple, dict] = {}
    dup_sh = dup_ev = 0
    shard_files = sorted(c1b_dir.glob("*.json"))
    for fp in shard_files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        st, tid = str(d["stratum"]), int(d["traj_id"])
        for ao in d["arm_results"]:
            arm = str(ao["arm"])
            for r in ao["shifts"]:
                sk = (st, tid, int(r["shift_idx"]), arm)
                if sk in seen_sh:
                    dup_sh += 1
                else:
                    seen_sh[sk] = r
            for er in ao["events"]:
                ek = (st, tid, int(er["global_idx"]), arm)
                if ek in seen_ev:
                    dup_ev += 1
                else:
                    seen_ev[ek] = er

    assert dup_sh == 0 and dup_ev == 0 and len(seen_sh) == 1680 and len(seen_ev) == 6720, (
        f"c1b_live mismatch sh={len(seen_sh)} ev={len(seen_ev)} dup=({dup_sh},{dup_ev})"
    )

    out: dict[str, Any] = {
        "n_shard_files": len(shard_files),
        "unique_shifts": len(seen_sh),
        "unique_events": len(seen_ev),
        "duplicates": {"shifts": dup_sh, "events": dup_ev},
        "strata": {},
    }
    for st in strata:
        cls_keys = sorted(seen_sh[(st, 1, 1, "Baseline_Fixed")]["class_delay_vehh"].keys())
        cls_keys = [
            c for c in cls_keys
            if any(seen_sh[(st, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) > 0 for t in range(1, 21) for s in range(1, 5))
        ]
        bb_t = {
            c: np.array([
                np.mean([seen_sh[(st, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) for s in range(1, 5)])
                for t in range(1, 21)
            ])
            for c in cls_keys
        }
        eq_vs_base = {}
        for arm in arms[1:]:
            db_t = {
                c: np.array([
                    np.mean([
                        seen_sh[(st, t, s, arm)]["class_delay_vehh"].get(c, 0.0)
                        - seen_sh[(st, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0)
                        for s in range(1, 5)
                    ])
                    for t in range(1, 21)
                ])
                for c in cls_keys
            }
            eq_vs_base[arm] = b1mod.simultaneous_class_stats(db_t, bb_t, n_boot=10000, seed=20261301)

        eq_direct = {}
        for a1, a2 in (
            ("Always_Meter", "ExAnte_NetBenefit"),
            ("Mondrian_Aug_IPW20", "Mondrian_Aug_Censored"),
            ("Always_Meter", "Mondrian_Aug_IPW20"),
            ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"),
        ):
            db_t = {
                c: np.array([
                    np.mean([
                        seen_sh[(st, t, s, a1)]["class_delay_vehh"].get(c, 0.0)
                        - seen_sh[(st, t, s, a2)]["class_delay_vehh"].get(c, 0.0)
                        for s in range(1, 5)
                    ])
                    for t in range(1, 21)
                ])
                for c in cls_keys
            }
            eq_direct[f"{a1}__minus__{a2}"] = b1mod.simultaneous_class_stats(db_t, bb_t, n_boot=10000, seed=20261302)

        # Action-vector diff inventory: Aug_IPW20 & Cap_IPW20 vs Aug_Censored
        pair_inv = {}
        for ipw_arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
            n_identical = 0
            n_probe_only = 0
            n_adapt_only = 0
            n_both = 0
            tot_p_slots = 0
            tot_e_slots = 0
            tot_e_q0_diff = 0
            tot_e_phat_only = 0
            tot_probed_where_ac0 = 0
            distinct_extra_vecs = 0
            for t in range(1, 21):
                for s in range(1, 5):
                    g0 = (s - 1) * 4
                    ec = [seen_ev[(st, t, g0 + k, "Mondrian_Aug_Censored")] for k in range(4)]
                    ei = [seen_ev[(st, t, g0 + k, ipw_arm)] for k in range(4)]
                    ac = tuple(int(bool(e["acted"])) for e in ec)
                    ai = tuple(int(bool(e["acted"])) for e in ei)
                    ps = [k for k in range(4) if bool(ei[k]["probed"]) and ai[k] == 0 and ac[k] == 1]
                    pr_ac0 = [k for k in range(4) if bool(ei[k]["probed"]) and ac[k] == 0]
                    es = [k for k in range(4) if ai[k] != ac[k] and k not in ps]
                    tot_p_slots += len(ps)
                    tot_e_slots += len(es)
                    tot_probed_where_ac0 += len(pr_ac0)
                    for k in es:
                        if abs(float(ei[k]["q0_at_issue"]) - float(ec[k]["q0_at_issue"])) > 1e-9 or abs(float(ei[k]["q1_at_issue"]) - float(ec[k]["q1_at_issue"])) > 1e-9:
                            tot_e_q0_diff += 1
                        else:
                            tot_e_phat_only += 1
                    if ac == ai:
                        n_identical += 1
                    elif ps and not es:
                        n_probe_only += 1
                    elif es and not ps:
                        n_adapt_only += 1
                    else:
                        n_both += 1
                    # Count distinct intermediate 4-bit vectors needed for Shapley + single-probe + chrono telescope
                    ah = tuple(0 if k in ps else ac[k] for k in range(4))
                    ahp = tuple(ai[k] if k in es else ac[k] for k in range(4))
                    need = {ah, ahp}
                    for k in ps:
                        need.add(tuple(0 if j == k else ac[j] for j in range(4)))
                    for m in range(1, 4):
                        need.add(ai[:m] + ac[m:])
                    need.discard(ac)
                    need.discard(ai)
                    distinct_extra_vecs += len(need)
            pair_inv[f"{ipw_arm}__vs__Aug_Censored"] = {
                "n_shifts_total": 80,
                "n_shifts_identical_actions": n_identical,
                "n_shifts_probe_only_diff": n_probe_only,
                "n_shifts_adapt_only_diff": n_adapt_only,
                "n_shifts_both_probe_and_adapt": n_both,
                "total_P_slots_withheld_vs_cens1": tot_p_slots,
                "total_probed_where_cens_already_0": tot_probed_where_ac0,
                "total_E_slots_endogenous_flip": tot_e_slots,
                "E_slots_with_quantile_diff": tot_e_q0_diff,
                "E_slots_with_phat_carryover_only": tot_e_phat_only,
                "distinct_intermediate_5400s_vectors": distinct_extra_vecs,
            }

        # v12 twin missingness audit across the 3 adaptive arms (D01)
        miss_inv = {}
        for arm in ("Mondrian_Aug_Censored", "Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
            n_tot = 320
            n_s1 = 0
            n_non_s1 = 0
            n_has_twin = 0
            n_missing_twin_non_s1_with_later_act = 0
            n_non_s1_slot3 = 0
            for t in range(1, 21):
                for s in range(1, 5):
                    g0 = (s - 1) * 4
                    evs_s = [seen_ev[(st, t, g0 + k, arm)] for k in range(4)]
                    for k in range(4):
                        e = evs_s[k]
                        if bool(e["is_s1"]):
                            n_s1 += 1
                        else:
                            n_non_s1 += 1
                            if k == 3:
                                n_non_s1_slot3 += 1
                            hor = min(5399, int(e["t_0"]) + 1200)
                            later_act = any(bool(evs_s[j]["acted"]) and (int(evs_s[j]["t_0"]) + 70) <= hor for j in range(k + 1, 4))
                            if later_act:
                                n_missing_twin_non_s1_with_later_act += 1
                        if e.get("y_twin_a0_pi0") is not None:
                            n_has_twin += 1
            miss_inv[arm] = {
                "n_events": n_tot,
                "n_alert_s1": n_s1,
                "n_non_alert": n_non_s1,
                "n_with_v12_twin_pi0": n_has_twin,
                "n_missing_v12_twin_pi0": n_tot - n_has_twin,
                "n_non_alert_with_later_act_in_label_window": n_missing_twin_non_s1_with_later_act,
                "n_non_alert_final_slot3": n_non_s1_slot3,
            }

        out["strata"][st] = {
            "movement_classes": cls_keys,
            "action_vector_inventory": pair_inv,
            "v12_target_missingness": miss_inv,
            "simultaneous_movement_equity_vs_base_n20": eq_vs_base,
            "simultaneous_movement_equity_direct_pairs_n20": eq_direct,
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-dir", type=Path, default=Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage"))
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()
    t0 = time.time()
    c1a_dir = args.stage_dir / "results_v12" / "v12_r1" / "c1a_cal"
    c1b_dir = args.stage_dir / "results_v12" / "v12_r1" / "c1b_live"
    bundle_p = args.stage_dir / "outputs" / "v12_c1a_connected_endpoint_bundles.json"
    res = {
        "stage": "v13_b_existing_c1_and_stats_audit",
        "elapsed_s": 0.0,
        "slc_n200_unrounded_paired_contrasts": audit_slc_n200_unrounded_p(args.stage_dir),
        "slc_b20_shared_model_shift": audit_slc_b20_model_shift(c1a_dir, bundle_p),
        "v12_c1b_inventory_and_movement_equity_n20": audit_v12_c1b_shards(c1b_dir),
    }
    res["elapsed_s"] = round(time.time() - t0, 2)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"V13-B OK in {res['elapsed_s']}s -> {args.out_json}")
    for st, sd in res["v12_c1b_inventory_and_movement_equity_n20"]["strata"].items():
        iv = sd["action_vector_inventory"]["Mondrian_Aug_IPW20__vs__Aug_Censored"]
        print(
            f"  {st}: id={iv['n_shifts_identical_actions']} p_only={iv['n_shifts_probe_only_diff']} "
            f"e_only={iv['n_shifts_adapt_only_diff']} both={iv['n_shifts_both_probe_and_adapt']} "
            f"P={iv['total_P_slots_withheld_vs_cens1']} E={iv['total_E_slots_endogenous_flip']} "
            f"extra_5400s_vecs={iv['distinct_intermediate_5400s_vectors']}"
        )
    ms = res["slc_b20_shared_model_shift"]
    print(f"  SLC cal100 shift: b0 prev={ms['slc_b0_cal100']['prevalence']} auroc={ms['slc_b0_cal100']['auroc']} vs b20 prev={ms['slc_b20_cal100']['prevalence']} auroc={ms['slc_b20_cal100']['auroc']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
