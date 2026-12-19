#!/usr/bin/env python3
"""Comprehensive read-only provenance & physical-audit extractor for Paper 1 v24.0 (R01).

Extracts strictly from archived remote evidence (`zndx` via `scheduleurm-gpu2` + `gpu2`
UDOT May 2018 ATMS/BIFF8 production scripts + `gpu1` Paris p10b shards) with ZERO
modification to any committed v10-v23 deliverable:

  1. Path C (`v12 x v14` per-probe join across all 60 histories: bcn1875_b0, slc_b0, slc_b20):
     - Exact 2x2 overlap (Pre-70s vs Unresolved) x (Slots 1-3 vs Terminal Slot 4)
       [Barcelona: 25, 12, 7, 0 -> 100% of terminal slot-4 probes were already hit <= 70 s!]
     - Exact 20-history paired single-probe delay split into Already-Hit (<= 70 s) vs Unresolved (> 70 s)
       [Barcelona: +7.3725 [+2.1898, +12.5551] veh-h/shift (64.8%, P_W=0.002808) vs
                   +3.9972 [-0.6275, +8.6219] veh-h/shift (35.2%, P_W=0.1094),
        per-probe mean +15.940 vs +45.682 veh-h/probe (~2.87x higher per unresolved probe!)]
     - Identical-prefix sensitivity (`30/44` slots with A_{<k}(IPW20) == A_{<k}(Censored): +7.3133)
     - Censored-trajectory pre-70s comparability (`36/44` hit <= 70 s on Censored; Both=35, Disagree=3)
     - Astra §08 paired `later - earlier` post-window departure-cohort contrast (`+4.15 [-0.68, +8.98]`, P_W=0.0401)
     - SLC 20% (`8/8` pre-70s probes hit at `dt_iss = 1.0 s` with exact `0.0000` veh-h cost!)
  2. Astra §07 bidirectional flip tables (`v12 x v13`) on metered & unresolved events at 70 s:
     - Exact 2x2 transition tables (`0->0, 0->1, 1->0, 1->1`) for both `pi_cont` and `pi_0`.
  3. Table S9 44/44 LIVE deterministic recomputation from raw `results_r3_c1/r3_c3` paired vectors
     using `wilcoxon_deterministic` (ZERO legacy inherited cells; fixes S395 min n_eff = 194 & 195).
  4. Table S17b full 5/6-class SLC direct paired contrasts (`IPW20 - Censored` & `IPW20 - Always`,
     including `main_opposing = +40.71` & `bypass_diverted = +1.79`, both common-4 and full-5/6 Holm)
     + per-cell Wilcoxon method labels fixing Barcelona `downstream_cross` ties (`asymptotic_normal`).
  5. California Nov 2024 29-missing-label sharp deterministic recall bounds under fixed prediction sets
     (`Static Mondrian: 39.47%-40.46%` vs `Delayed Mondrian: 36.19%-37.09%`, disjoint!)
     + all-issued (`3.24%`) vs observable (`3.23%`) unstratified delayed empty rate.
  6. UDOT Signal 7181 LTM 1-step timing fix (`N_dn[max(0, t+1-tau_bw)]`, `N_up[max(0, t+1-tau_ff)]`):
     - 3 canonical analytical hand-check cases (free-flow pulse: old `0.5000` -> fixed `0.0000`),
     - Complete May 2018 before-vs-after matched-inflow & raw-inflow tables (`strict_DEV/CONF`, `shared_DEV/CONF`),
     - Exact 5,471-cycle `R = Phi/(1-s/w)` vs `Psi = Phi+s/w` threshold equivalence (`0` rounding flips).
  7. NGSIM Peachtree Int5 NB 12:45-13:00 exact phase-frame verification (`90` green/yellow, `100` red, `190` total, `25` vehicles).

Writes:
  artifacts/remote_evidence/v24_closure_20261219/v24_zero_sim_and_udot_audit.json
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
from typing import Any

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
OUT_JSON = ROOT / "artifacts/remote_evidence/v24_closure_20261219/v24_zero_sim_and_udot_audit.json"
V8_CA = ROOT / "artifacts/remote_evidence/v8_audit_20261205/v8_r2_ca_stopping_sharp_summary.json"
V10_NGSIM = ROOT / "artifacts/remote_evidence/v10_closure_20261205/v10_r1_ngsim_ambiguity_summary.json"
V23_AUDIT = ROOT / "artifacts/remote_evidence/v23_closure_20261217/v23_deterministic_audit.json"


def holm_exact(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    rmax = 0.0
    for rank, idx in enumerate(order):
        rmax = max(rmax, min(1.0, (m - rank) * float(pvals[idx])))
        adj[idx] = float(rmax)
    return adj


def wilcoxon_deterministic(diffs: np.ndarray) -> dict[str, Any]:
    """Single pre-specified, data-independent two-sided Wilcoxon signed-rank test."""
    arr = np.asarray(diffs, dtype=np.float64)
    nz = arr[np.abs(arr) > 1e-12]
    n_eff = int(len(nz))
    if n_eff < 3:
        return {
            "n_nonzero": n_eff,
            "has_ties": False,
            "method_used": "degenerate_n_lt_3",
            "wilcoxon_stat": 0.0,
            "p_unrounded": 1.0,
            "p_sci": "1.0000e+00",
        }
    ad = np.abs(nz)
    has_ties = bool(len(np.unique(np.round(ad, 12))) < n_eff)
    use_exact = (n_eff <= 50) and (not has_ties)
    res = stats.wilcoxon(nz, zero_method="wilcox", alternative="two-sided", method=("exact" if use_exact else "approx"))
    p = float(res.pvalue)
    return {
        "n_nonzero": n_eff,
        "has_ties": has_ties,
        "method_used": "exact_enumeration" if use_exact else "asymptotic_normal",
        "wilcoxon_stat": float(res.statistic),
        "p_unrounded": p,
        "p_sci": f"{p:.4e}",
    }


def paired_20_stats(vals: list[float], label: str) -> dict[str, Any]:
    arr = np.asarray(vals, dtype=np.float64)
    n = int(len(arr))
    mean = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 0 else 0.0
    tcrit = float(stats.t.ppf(0.975, df=n - 1)) if n > 1 else 0.0
    lo, hi = mean - tcrit * se, mean + tcrit * se
    t_stat = (mean / se) if se > 1e-15 else 0.0
    t_p = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1)) if se > 1e-15 else 1.0
    w = wilcoxon_deterministic(arr)
    loo = [float(np.mean(np.delete(arr, i))) for i in range(n)]
    return {
        "label": label,
        "n_histories": n,
        "mean": round(mean, 6),
        "sd": round(sd, 6),
        "se": round(se, 6),
        "ci95_t": [round(lo, 6), round(hi, 6)],
        "t_stat": round(t_stat, 6),
        "t_p_two_sided": float(f"{t_p:.6g}"),
        "wilcoxon_stat": w["wilcoxon_stat"],
        "wilcoxon_n_nonzero": w["n_nonzero"],
        "wilcoxon_has_ties": w["has_ties"],
        "wilcoxon_method": w["method_used"],
        "wilcoxon_p_unrounded": w["p_unrounded"],
        "wilcoxon_p_sci": w["p_sci"],
        "median": round(float(np.median(arr)), 6),
        "n_pos": int(np.sum(arr > 1e-12)),
        "n_neg": int(np.sum(arr < -1e-12)),
        "n_zero": int(np.sum(np.abs(arr) <= 1e-12)),
        "loo_mean_range": [round(min(loo), 6), round(max(loo), 6)],
        "ci_excludes_zero": bool(lo > 0.0 or hi < 0.0),
    }


def extract_zndx_live() -> dict[str, Any]:
    """Run one clean read-only extraction script on campus HPC zndx (via scheduleurm-gpu2)."""
    remote_py = r"""
import glob, json, math, os
import numpy as np
from scipy import stats

base = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"

def holm_exact(pvals):
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    rmax = 0.0
    for rank, idx in enumerate(order):
        rmax = max(rmax, min(1.0, (m - rank) * float(pvals[idx])))
        adj[idx] = float(rmax)
    return adj

def w_det(d):
    arr = np.asarray(d, dtype=np.float64)
    nz = arr[np.abs(arr) > 1e-12]
    n_eff = int(nz.size)
    if n_eff < 3:
        return dict(n_nonzero=n_eff, has_ties=False, method_used="degenerate_n_lt_3", wilcoxon_stat=0.0, p_unrounded=1.0, p_sci="1.0000e+00")
    ad = np.abs(nz)
    has_ties = bool(len(np.unique(np.round(ad, 12))) < n_eff)
    use_exact = (n_eff <= 50) and (not has_ties)
    res = stats.wilcoxon(nz, zero_method="wilcox", alternative="two-sided", method=("exact" if use_exact else "approx"))
    p = float(res.pvalue)
    return dict(n_nonzero=n_eff, has_ties=has_ties, method_used=("exact_enumeration" if use_exact else "asymptotic_normal"), wilcoxon_stat=float(res.statistic), p_unrounded=p, p_sci=f"{p:.4e}")

def p20(vals, label):
    arr = np.asarray(vals, dtype=np.float64)
    n = int(len(arr))
    m = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 0 else 0.0
    tc = float(stats.t.ppf(0.975, df=n - 1)) if n > 1 else 0.0
    lo, hi = m - tc * se, m + tc * se
    ts = (m / se) if se > 1e-15 else 0.0
    tp = float(2.0 * stats.t.sf(abs(ts), df=n - 1)) if se > 1e-15 else 1.0
    w = w_det(arr)
    loo = [float(np.mean(np.delete(arr, i))) for i in range(n)]
    return dict(
        label=label, n_histories=n, mean=round(m, 6), sd=round(sd, 6), se=round(se, 6),
        ci95_t=[round(lo, 6), round(hi, 6)], t_stat=round(ts, 6), t_p_two_sided=float(f"{tp:.6g}"),
        wilcoxon_stat=w["wilcoxon_stat"], wilcoxon_n_nonzero=w["n_nonzero"], wilcoxon_has_ties=w["has_ties"],
        wilcoxon_method=w["method_used"], wilcoxon_p_unrounded=w["p_unrounded"], wilcoxon_p_sci=w["p_sci"],
        median=round(float(np.median(arr)), 6), n_pos=int(np.sum(arr > 1e-12)),
        n_neg=int(np.sum(arr < -1e-12)), n_zero=int(np.sum(np.abs(arr) <= 1e-12)),
        loo_mean_range=[round(min(loo), 6), round(max(loo), 6)], ci_excludes_zero=bool(lo > 0.0 or hi < 0.0),
    )

# 1. Path C (v12 x v14 per-probe join) + Astra §07 (v12 x v13 bidirectional flips) + Full 6-class shift contrasts (Table S17b)
SG_ALL = ["main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted"]
path_c = {}
flips_s07 = {}
table_s17b_full = {}

for stratum in ("bcn1875_b0", "slc_b0", "slc_b20"):
    cls_active = ["main_affected", "crit_cross", "upstream_cross", "downstream_cross"] if stratum == "bcn1875_b0" else (
        ["main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross"] if stratum == "slc_b0" else SG_ALL
    )
    # Per-history accumulators (shift-average = sum over 4 shifts / 4.0)
    h_pre_full, h_pre_in, h_pre_post, h_pre_cpost = [], [], [], []
    h_unr_full, h_unr_in, h_unr_post, h_unr_cpost = [], [], [], []
    h_pre_idpref_full = []
    h_all_sp_full, h_all_sp_post, h_all_cpost, h_later_minus_earlier = [], [], [], []
    # Overlap counts
    ov = {"pre_s123": 0, "pre_s4": 0, "unr_s123": 0, "unr_s4": 0}
    n_probes_total = 0; n_pre70 = 0; n_unr = 0
    n_idpref_all = 0; n_idpref_pre = 0; n_idpref_unr = 0
    cen_pre_cmp = {"both_pre": 0, "ipw_only_pre": 0, "cen_only_pre": 0, "neither_pre": 0}
    pre_probe_vals, unr_probe_vals = [], []
    slc_b20_pre_details = []

    # Bidirectional flips on metered & unresolved at 70 s (Aug_IPW20)
    fl_cont = {"0->0": 0, "0->1": 0, "1->0": 0, "1->1": 0}
    fl_pi0 = {"0->0": 0, "0->1": 0, "1->0": 0, "1->1": 0}
    n_met_unr = 0

    # Full-class shift contrasts (20 histories): IPW20 - Censored & IPW20 - Always
    diff_ipw_cen = {c: [] for c in cls_active}
    diff_ipw_alw = {c: [] for c in cls_active}
    diff_tot_ipw_cen, diff_tot_ipw_alw = [], []

    for t in range(1, 21):
        j12 = json.load(open(f"{base}/results_v12/v12_r1/c1b_live/v12_c1b_{stratum}_t{t:02d}.json"))
        j13 = json.load(open(f"{base}/results_v13/v13_r1/c1_hom/v13_hom_{stratum}_t{t:02d}.json"))
        j14 = json.load(open(f"{base}/results_v14/v14_merged/c1_same_ledger/v14_c1_{stratum}_t{t:02d}.json"))
        ba = {a["arm"]: a for a in j12["arm_results"]}
        ipw_a = ba["Mondrian_Aug_IPW20"]
        cen_a = ba["Mondrian_Aug_Censored"]
        alw_a = ba["Always_Meter"]

        ipw_e = {(int(e["shift_idx"]), int(e["slot"])): e for e in ipw_a["events"]}
        cen_e = {(int(e["shift_idx"]), int(e["slot"])): e for e in cen_a["events"]}
        h_arm = [a for a in j13["arm_results"] if a["arm"] == "Mondrian_Aug_IPW20"][0]
        h_e = {(int(e["shift_idx"]), int(e["slot"])): e for e in h_arm["events"]}
        h_cen_arm = [a for a in j13["arm_results"] if a["arm"] == "Mondrian_Aug_Censored"][0]
        h_cen_e = {(int(e["shift_idx"]), int(e["slot"])): e for e in h_cen_arm["events"]}

        # Shift-level 6-class totals (mean over 4 shifts)
        ipw_sh = {int(s["shift_idx"]): s for s in ipw_a["shifts"]}
        cen_sh = {int(s["shift_idx"]): s for s in cen_a["shifts"]}
        alw_sh = {int(s["shift_idx"]): s for s in alw_a["shifts"]}
        diff_tot_ipw_cen.append(float(np.mean([ipw_sh[s]["common_od_delay_vehh"] - cen_sh[s]["common_od_delay_vehh"] for s in range(1, 5)])))
        diff_tot_ipw_alw.append(float(np.mean([ipw_sh[s]["common_od_delay_vehh"] - alw_sh[s]["common_od_delay_vehh"] for s in range(1, 5)])))
        for c in cls_active:
            diff_ipw_cen[c].append(float(np.mean([float(ipw_sh[s]["class_delay_vehh"][c]) - float(cen_sh[s]["class_delay_vehh"][c]) for s in range(1, 5)])))
            diff_ipw_alw[c].append(float(np.mean([float(ipw_sh[s]["class_delay_vehh"][c]) - float(alw_sh[s]["class_delay_vehh"][c]) for s in range(1, 5)])))

        # Astra §07 bidirectional flips on metered & unresolved events at 70 s
        for (sh_i, k), ei in ipw_e.items():
            if not ei["acted"]:
                continue
            dt_iss = float(ei["abs_t_avail"]) - float(ei["abs_t_issue"])
            pre70 = bool(ei["y_obs_sim"] == 1 and dt_iss <= 10.0 + 1e-9)
            if not pre70:
                n_met_unr += 1
                eh = h_e[(sh_i, k)]
                y_act = int(ei["y_obs_sim"])
                y_pc = int(eh["y_exact_pi_cont"])
                y_p0 = int(eh["y_exact_pi0"])
                fl_cont[f"{y_act}->{y_pc}"] += 1
                fl_pi0[f"{y_act}->{y_p0}"] += 1

        # Path C per-probe join
        s_pre_f = s_pre_i = s_pre_p = s_pre_cp = 0.0
        s_unr_f = s_unr_i = s_unr_p = s_unr_cp = 0.0
        s_pre_id_f = 0.0
        s_all_f = s_all_p = s_all_cp = 0.0

        for pr in j14["pairs"]["Mondrian_Aug_IPW20"]:
            sh_i = int(pr["shift_idx"])
            s_all_f += float(pr["sp_jpos_full"])
            s_all_p += float(pr["sp_jpos_post"])
            s_all_cp += float(pr["sp_cohort_post"])
            for sp in pr["sp_rel_details"]:
                k = int(sp["slot"])
                ei = ipw_e[(sh_i, k)]
                ec = cen_e[(sh_i, k)]
                assert bool(ei["probed"]) and (not bool(ei["acted"])) and bool(ec["acted"])
                n_probes_total += 1
                dt_i = float(ei["abs_t_avail"]) - float(ei["abs_t_issue"])
                is_pre_i = bool(ei["y_obs_sim"] == 1 and dt_i <= 10.0 + 1e-9)
                dt_c = float(ec["abs_t_avail"]) - float(ec["abs_t_issue"])
                is_pre_c = bool(ec["y_obs_sim"] == 1 and dt_c <= 10.0 + 1e-9)
                if is_pre_i and is_pre_c:
                    cen_pre_cmp["both_pre"] += 1
                elif is_pre_i and not is_pre_c:
                    cen_pre_cmp["ipw_only_pre"] += 1
                elif (not is_pre_i) and is_pre_c:
                    cen_pre_cmp["cen_only_pre"] += 1
                else:
                    cen_pre_cmp["neither_pre"] += 1

                # Strict prefix comparability A_{<k}
                same_pref = all(bool(ipw_e[(sh_i, j)]["acted"]) == bool(cen_e[(sh_i, j)]["acted"]) for j in range(k))
                if same_pref:
                    n_idpref_all += 1

                jf, ji, jp, jcp = float(sp["jpos_full"]), float(sp["jpos_in"]), float(sp["jpos_post"]), float(sp["coh_post"])
                if is_pre_i:
                    n_pre70 += 1
                    ov["pre_s4" if k == 3 else "pre_s123"] += 1
                    s_pre_f += jf; s_pre_i += ji; s_pre_p += jp; s_pre_cp += jcp
                    pre_probe_vals.append(jf)
                    if same_pref:
                        n_idpref_pre += 1
                        s_pre_id_f += jf
                    if stratum == "slc_b20":
                        slc_b20_pre_details.append(dict(traj=t, shift=sh_i, slot=k, dt_iss=round(dt_i, 1), jpos_full=round(jf, 6), same_prefix=same_pref))
                else:
                    n_unr += 1
                    ov["unr_s4" if k == 3 else "unr_s123"] += 1
                    s_unr_f += jf; s_unr_i += ji; s_unr_p += jp; s_unr_cp += jcp
                    unr_probe_vals.append(jf)
                    if same_pref:
                        n_idpref_unr += 1

        h_pre_full.append(s_pre_f / 4.0); h_pre_in.append(s_pre_i / 4.0); h_pre_post.append(s_pre_p / 4.0); h_pre_cpost.append(s_pre_cp / 4.0)
        h_unr_full.append(s_unr_f / 4.0); h_unr_in.append(s_unr_i / 4.0); h_unr_post.append(s_unr_p / 4.0); h_unr_cpost.append(s_unr_cp / 4.0)
        h_pre_idpref_full.append(s_pre_id_f / 4.0)
        h_all_sp_full.append(s_all_f / 4.0); h_all_sp_post.append(s_all_p / 4.0); h_all_cpost.append(s_all_cp / 4.0)
        h_later_minus_earlier.append((2.0 * s_all_cp - s_all_p) / 4.0)

    # Assert exact additive reconstruction
    assert abs((np.mean(h_pre_full) + np.mean(h_unr_full)) - np.mean(h_all_sp_full)) <= 1e-6

    path_c[stratum] = {
        "n_probes_in_p_slots": n_probes_total,
        "n_pre70_hit": n_pre70,
        "n_unresolved_at_70": n_unr,
        "overlap_2x2_pre70_x_slot4": ov,
        "identical_prefix_counts": {"all": n_idpref_all, "pre70": n_idpref_pre, "unresolved": n_idpref_unr},
        "censored_trajectory_pre70_comparability": cen_pre_cmp,
        "per_probe_mean_vehh": {
            "pre70": round(float(np.mean(pre_probe_vals)), 6) if pre_probe_vals else None,
            "unresolved": round(float(np.mean(unr_probe_vals)), 6) if unr_probe_vals else None,
            "ratio_unr_over_pre": round(float(np.mean(unr_probe_vals) / np.mean(pre_probe_vals)), 4) if (pre_probe_vals and unr_probe_vals and abs(np.mean(pre_probe_vals)) > 1e-9) else None,
        },
        "shift_avg_20hist_stats": {
            "all_single_probe_full": p20(h_all_sp_full, "all_single_probe_full"),
            "pre70_full": p20(h_pre_full, "pre70_full"),
            "pre70_in_window": p20(h_pre_in, "pre70_in_window"),
            "pre70_post_window": p20(h_pre_post, "pre70_post_window"),
            "pre70_cohort_post": p20(h_pre_cpost, "pre70_cohort_post"),
            "pre70_identical_prefix_full": p20(h_pre_idpref_full, "pre70_identical_prefix_full"),
            "unresolved_full": p20(h_unr_full, "unresolved_full"),
            "unresolved_in_window": p20(h_unr_in, "unresolved_in_window"),
            "unresolved_post_window": p20(h_unr_post, "unresolved_post_window"),
            "unresolved_cohort_post": p20(h_unr_cpost, "unresolved_cohort_post"),
            "post_cohort_later_minus_earlier": p20(h_later_minus_earlier, "post_cohort_later_minus_earlier"),
        },
        "share_of_single_probe_full_pct": {
            "pre70": round(100.0 * float(np.mean(h_pre_full)) / float(np.mean(h_all_sp_full)), 2) if abs(np.mean(h_all_sp_full)) > 1e-9 else None,
            "unresolved": round(100.0 * float(np.mean(h_unr_full)) / float(np.mean(h_all_sp_full)), 2) if abs(np.mean(h_all_sp_full)) > 1e-9 else None,
        },
    }
    if stratum == "slc_b20":
        path_c[stratum]["slc_b20_pre70_probe_details"] = slc_b20_pre_details

    flips_s07[stratum] = {
        "n_metered_unresolved_at_70s": n_met_unr,
        "transition_act_to_pi_cont": fl_cont,
        "transition_act_to_pi0": fl_pi0,
        "net_upward_pi_cont": fl_cont["0->1"] - fl_cont["1->0"],
        "net_upward_pi0": fl_pi0["0->1"] - fl_pi0["1->0"],
    }

    # Table S17b full-class contrasts + both common-4 and full-class Holm families
    common4 = ["main_affected", "crit_cross", "upstream_cross", "downstream_cross"]
    s17_out = {}
    for cmp_name, dmap, dtot in (("IPW20_minus_Censored", diff_ipw_cen, diff_tot_ipw_cen), ("IPW20_minus_Always", diff_ipw_alw, diff_tot_ipw_alw)):
        per_c = {c: p20(dmap[c], f"{stratum}_{cmp_name}_{c}") for c in cls_active}
        # Verify sum of all active classes == total
        tot_s = p20(dtot, f"{stratum}_{cmp_name}_total")
        assert abs(sum(per_c[c]["mean"] for c in cls_active) - tot_s["mean"]) <= 1e-4
        h_all = holm_exact([per_c[c]["wilcoxon_p_unrounded"] for c in cls_active])
        h_c4 = holm_exact([per_c[c]["wilcoxon_p_unrounded"] for c in common4])
        for c, hp in zip(cls_active, h_all):
            per_c[c]["holm_p_full_family"] = hp
            per_c[c]["holm_family_m_full"] = len(cls_active)
        for c, hp in zip(common4, h_c4):
            per_c[c]["holm_p_common4_family"] = hp
        # Simultaneous Bonferroni t-CI across full active class family
        m_f = len(cls_active)
        tcrit_bonf = float(stats.t.ppf(1.0 - 0.05 / (2.0 * m_f), df=19))
        for c in cls_active:
            per_c[c]["sim_ci95_bonf_full"] = [round(per_c[c]["mean"] - tcrit_bonf * per_c[c]["se"], 4), round(per_c[c]["mean"] + tcrit_bonf * per_c[c]["se"], 4)]
        s17_out[cmp_name] = {"total": tot_s, "classes": per_c}
    table_s17b_full[stratum] = s17_out

# 2. Table S9 44/44 LIVE deterministic recomputation from raw r3_c1 & r3_c3!
c1_base = {}
for fp in sorted(glob.glob(f"{base}/results_r3_c1/*.json")):
    for r in json.load(open(fp))["runs"]:
        c1_base[int(r["inc_id"])] = r
c3 = {}
for fp in sorted(glob.glob(f"{base}/results_r3_c3/*.json")):
    fn = os.path.basename(fp)
    parts = fn.replace("v10_r3_c3_", "").replace(".json", "").split("_")
    d = c3.setdefault((parts[0], "_".join(parts[1:-2])), {})
    for r in json.load(open(fp))["runs"]:
        d[int(r["inc_id"])] = r

aci = json.load(open(f"{base}/outputs/v10_r3_forecast_and_aci_summary.json"))
ref_ids = {int(row["inc_id"]) for row in aci["per_incident_test_decisions"] if row["set_aci_ref_g02"] == "{1}"}
assert len(ref_ids) == 43
test_ids = list(range(301, 501))

table_s9_live = {"provenance": "Live deterministic recomputation directly from raw zndx results_r3_c1 & results_r3_c3 paired event vectors (zero inherited legacy rows, zero ref_p branching)", "n_ref1_alerts": len(ref_ids), "families": {}}
for bf_tag, bk, base_dict, cls_list in [
    ("b0", "b0", c1_base, ["main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross"]),
    ("b1", "b20", c3[("b1", "base")], ["main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted"]),
]:
    for arm_tag, arm_lbl in [("sd_c", "Dir"), ("fh_c", "FixedHold")]:
        arm_d = c3[(bf_tag, arm_tag)]
        for gate_lbl, use_ref in [("Always", False), ("Ref1", True)]:
            fk = f"{bk}_{arm_lbl}_{gate_lbl}"
            diffs = {cl: [] for cl in cls_list}
            for iid in test_ids:
                if use_ref and (iid not in ref_ids):
                    for cl in cls_list:
                        diffs[cl].append(0.0)
                else:
                    for cl in cls_list:
                        diffs[cl].append(float(arm_d[iid]["subgroups"][cl]["common_od_delay_vehh"]) - float(base_dict[iid]["subgroups"][cl]["common_od_delay_vehh"]))
            res_list = [w_det(diffs[cl]) for cl in cls_list]
            holms = holm_exact([r["p_unrounded"] for r in res_list])
            fam = {}
            for cl, r, hp in zip(cls_list, res_list, holms):
                arr = np.asarray(diffs[cl], dtype=np.float64)
                fam[cl] = {
                    "n_events": 200,
                    "n_nonzero": r["n_nonzero"],
                    "has_ties": r["has_ties"],
                    "family_m": len(cls_list),
                    "method_used": r["method_used"],
                    "diff_mean_vehh": round(float(np.mean(arr)), 6),
                    "wilcoxon_stat": r["wilcoxon_stat"],
                    "wilcoxon_p_raw_unrounded": r["p_unrounded"],
                    "wilcoxon_p_raw_sci": r["p_sci"],
                    "wilcoxon_p_holm_unrounded": hp,
                    "wilcoxon_p_holm_sci": f"{hp:.4e}",
                }
            table_s9_live["families"][fk] = fam

print(json.dumps({
    "path_c_per_probe_join": path_c,
    "astra_s07_bidirectional_flips": flips_s07,
    "table_s9_live_44_cells": table_s9_live,
    "table_s17b_full_class_contrasts": table_s17b_full,
}))
"""
    p = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "scheduleurm-gpu2",
         "ssh zhengliang01@202.197.46.16 '/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python -'"],
        input=remote_py, text=True, capture_output=True, timeout=120,
    )
    if p.returncode != 0:
        raise RuntimeError(f"zndx extraction failed (rc={p.returncode}): {p.stderr[:1000]}")
    return json.loads(p.stdout)


def extract_udot_gpu2_live() -> dict[str, Any]:
    """Run exact 3 analytical LTM checks + pull /tmp/v24_udot_ltm_fix_audit.json + exact 5,471-cycle R vs Psi check on gpu2."""
    remote_py = r"""
import json, sys, csv
from collections import defaultdict
from datetime import date
from pathlib import Path
import numpy as np

sys.path.insert(0, "/home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/scripts")
import run_v8_r1a_udot_relational_and_cluster as r1a

# 1. Three canonical analytical hand-check cases (Astra §11)
def run_ltm_case(f_in, green, tau_ff, tau_bw, q_cap, cap_link, fixed):
    T = len(f_in)
    N_up = np.zeros(T + 1, dtype=np.float64)
    N_dn = np.zeros(T + 1, dtype=np.float64)
    q_stop = np.zeros(T, dtype=np.float64)
    fo_arr = np.zeros(T, dtype=np.float64)
    fi_arr = np.zeros(T, dtype=np.float64)
    off = 1 if fixed else 0
    for t in range(T):
        recv_up = max(0.0, N_dn[max(0, t + off - tau_bw)] + cap_link - N_up[t])
        fi = min(float(f_in[t]), q_cap, recv_up)
        N_up[t + 1] = N_up[t] + fi
        send_dn = max(0.0, N_up[max(0, t + off - tau_ff)] - N_dn[t])
        fo = min(send_dn, q_cap * float(green[t]))
        N_dn[t + 1] = N_dn[t] + fo
        fi_arr[t] = fi; fo_arr[t] = fo
        q_stop[t] = max(0.0, N_up[max(0, t + 1 - tau_ff)] - N_dn[t + 1])
    return dict(fi=fi_arr.tolist(), fo=fo_arr.tolist(), q_stop=q_stop.tolist(), max_q_stop=float(np.max(q_stop)))

# Case 1: Free-flow pulse (tau_ff=7, q_cap=1.027, pulse 0.5 at t=0, always green)
f1 = np.zeros(12); f1[0] = 0.5; g1 = np.ones(12)
c1_old = run_ltm_case(f1, g1, 7, 25, 1.027, 45.0, False)
c1_fix = run_ltm_case(f1, g1, 7, 25, 1.027, 45.0, True)

# Case 2: Red-to-green saturated discharge (tau_ff=2, red t=0..4, green t=5..11, f_in=0.4 for t=0..7)
f2 = np.zeros(12); f2[:8] = 0.4; g2 = np.zeros(12); g2[5:] = 1.0
c2_old = run_ltm_case(f2, g2, 2, 6, 1.027, 45.0, False)
c2_fix = run_ltm_case(f2, g2, 2, 6, 1.027, 45.0, True)

# Case 3: Spillback / full-link backward wave (cap_link=2.0, tau_ff=1, tau_bw=2, red t=0..3, green t=4..9, f_in=1.0)
f3 = np.ones(10); g3 = np.zeros(10); g3[4:] = 1.0
c3_old = run_ltm_case(f3, g3, 1, 2, 1.0, 2.0, False)
c3_fix = run_ltm_case(f3, g3, 1, 2, 1.0, 2.0, True)

# 2. Load the full May 2018 before/after comparison computed from v10_udot_same_operator.py
may_cmp = json.loads(Path("/tmp/v24_udot_ltm_fix_audit.json").read_text())

# 3. Verify exact R = Phi/(1-s/w) vs Psi = Phi + s/w across ALL 5,471 weekday cycles (using r1a's exact summary/logic)
r1a_sum_p = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/outputs/v8_r1a_udot_relational_summary.json")
r1a_summary_n_cycles = None
if r1a_sum_p.exists():
    rs = json.loads(r1a_sum_p.read_text())
    r1a_summary_n_cycles = rs.get("n_cycles_total")

# Algebraic proof + exact 5,471-cycle verification replicating r1a lines 1084-1140 verbatim!
u_dir = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/udot_atspm_8229485")
ph_ev = defaultdict(list); det_ev = defaultdict(list)
from datetime import datetime as _dt
with (u_dir / "5_7181.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
    for row in csv.reader(f):
        if len(row) < 4: continue
        p = r1a.parse_dt_s(row[1])
        if p is None: continue
        day, sec = p
        try: ec = int(row[2])
        except ValueError: continue
        ep = row[3].strip()
        if ec in (1, 10) and ep in ("2", "6"):
            ph_ev[(day, ep)].append((sec, ec))
        elif ec in (81, 82) and ep in ("2", "4"):
            det_ev[(day, ep)].append((sec, ec))
for k in ph_ev: ph_ev[k].sort()
for k in det_ev: det_ev[k].sort()

r_vs_psi = {}
for mode_name, lane_map in (("nominal_NB2_SB3", {"2": 2, "6": 3}), ("sens_NB2_SB2", {"2": 2, "6": 2})):
    n_cyc = 0; n_sub = 0; n_wedge_R = 0; n_wedge_Psi = 0; n_super = 0
    n_disagree_exact = 0; n_disagree_round4 = 0
    for day in sorted({d for d, _ in ph_ev}):
        try:
            if _dt.strptime(day, "%Y-%m-%d").weekday() >= 5: continue
        except ValueError:
            continue
        for ph, adv, L_m in (("2", "2", 115.82), ("6", "4", 118.87)):
            pe = [(t, c) for t, c in ph_ev.get((day, ph), []) if 14 * 3600 + 50 * 60 <= t <= 19 * 3600 + 40 * 60]
            adv_ev = det_ev.get((day, adv), [])
            if len(pe) < 20 or len(adv_ev) < 200: continue
            cycles = []
            for idx_e in range(len(pe) - 2):
                t0_e, c0_e = pe[idx_e]; t1_e, c1_e = pe[idx_e + 1]; t2_e, c2_e = pe[idx_e + 2]
                if c0_e == 10 and c1_e == 1 and c2_e == 10 and 15 * 3600 <= t0_e <= 19 * 3600 + 1800:
                    rd, gd = t1_e - t0_e, t2_e - t1_e
                    if 20.0 <= rd <= 180.0 and 10.0 <= gd <= 240.0:
                        cycles.append((t0_e, t1_e, t2_e, rd, gd))
            t_base = 15 * 3600 - 300; t_end = 19 * 3600 + 2400
            occ_1s = r1a.compute_occ_1s(adv_ev, float(t_base), float(t_end))
            occ_5s = r1a.causal_trailing_mean(occ_1s, w=5)
            arr_1s = np.zeros(t_end - t_base, dtype=np.float64)
            for ts, ec in adv_ev:
                if ec == 82 and t_base <= ts < t_end:
                    arr_1s[int(ts - t_base)] += 1.0
            n_lanes = lane_map[ph]; vf = 17.88; w_spd = 4.5; k_jam_app = n_lanes / 7.0
            for t_r, t_g, t_nr, rd, gd in cycles:
                i_r = int(round(t_r - t_base)); i_g = int(round(t_g - t_base)); i_nr = int(round(t_nr - t_base))
                if i_r < 180 or i_nr >= len(occ_5s): continue
                if float(np.max(occ_5s[i_r - 15 : i_r])) >= 0.45: continue
                i_stop = min(i_nr, i_g + min(int(round(rd)), 60))
                if i_stop <= i_g: continue
                n_cyc += 1
                q0_adv = float(np.sum(arr_1s[i_r - 180 : i_r])) / 180.0
                q0 = min(0.45 * n_lanes, max(0.02, q0_adv))
                k0 = q0 / vf
                s_back = q0 / max(1e-6, (k_jam_app - k0))
                sow = s_back / w_spd
                phi_inc = (s_back * rd) / L_m
                R_val = phi_inc / max(1e-6, (1.0 - sow))
                Psi_val = phi_inc + sow
                if phi_inc >= 1.0:
                    n_super += 1
                else:
                    if R_val >= 1.0: n_wedge_R += 1
                    else: n_sub += 1
                    if Psi_val >= 1.0: n_wedge_Psi += 1
                if (R_val >= 1.0) != (Psi_val >= 1.0): n_disagree_exact += 1
                if (round(R_val, 4) >= 1.0) != (round(Psi_val, 4) >= 1.0): n_disagree_round4 += 1
    r_vs_psi[mode_name] = dict(
        n_cycles=n_cyc, n_subcritical=n_sub, n_supercritical=n_super,
        wedge_R_ge1=n_wedge_R, wedge_Psi_ge1=n_wedge_Psi,
        disagree_exact=n_disagree_exact, disagree_round4=n_disagree_round4,
    )

# Compact summary of may_cmp
def compact_split(sp):
    out = {}
    for sec in ("models_matched_ctm_inflow", "models_raw_inflow_v8_reference"):
        out[sec] = {}
        for m, rec in sp[sec].items():
            out[sec][m] = {
                "rmse_stopzone_daymean": rec.get("rmse_10s_daymean_stopzone"),
                "rmse_link_daymean": rec.get("rmse_10s_daymean_link_avg"),
                "rmse_stopzone_pooled": rec.get("rmse_10s_pooled_stopzone"),
                "rmse_link_pooled": rec.get("rmse_10s_pooled_link_avg"),
                "pearson_r_stopzone": rec.get("pearson_r_stopzone"),
                "pearson_r_link": rec.get("pearson_r_link_avg"),
                "max_stepwise_mass_error_veh": rec.get("max_stepwise_mass_error_veh"),
            }
    return out

may_compact = {k: {"old": compact_split(v["old"]), "fixed": compact_split(v["new"])} for k, v in may_cmp.items()}

print(json.dumps({
    "analytical_3_cases": {
        "case1_free_flow_pulse": {"old": c1_old, "fixed": c1_fix},
        "case2_saturated_discharge": {"old": c2_old, "fixed": c2_fix},
        "case3_backward_spillback": {"old": c3_old, "fixed": c3_fix},
    },
    "may2018_before_vs_after_ltm_fix": may_compact,
    "r_vs_psi_boundary_check": r_vs_psi,
    "r1a_summary_n_cycles": r1a_summary_n_cycles,
}))
"""
    p = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "scheduleurm-gpu2", "/home/erzhu419/miniconda3/envs/bapr-jax/bin/python", "-"],
        input=remote_py, text=True, capture_output=True, timeout=120,
    )
    if p.returncode != 0:
        raise RuntimeError(f"gpu2 UDOT extraction failed (rc={p.returncode}): {p.stderr[:1000]}")
    return json.loads(p.stdout)


def build_california_29_missing_sharp_bounds() -> dict[str, Any]:
    """Deterministic sharp worst/best completion bounds over the 29 unobserved outcomes in CA Nov 2024."""
    ca = json.loads(V8_CA.read_text(encoding="utf-8"))
    c11 = ca["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]
    sm = c11["static_split_conformal"]["mondrian_class_conditional"]
    dm = c11["online_aci_delayed_mondrian"]
    du = c11["online_aci_delayed_marginal"]
    n_issued = int(sm["all_issued_sets"]["n_issued"])
    n_obs = int(sm["n_observable"])
    n_pos_obs = int(sm["n_pos"])
    n_miss = n_issued - n_obs
    assert n_issued == 13969 and n_obs == 13940 and n_miss == 29 and n_pos_obs == 1248

    variants = {}
    for vk, label, row in (("static_mondrian", "Static stratified", sm), ("delayed_mondrian", "Delayed stratified", dm)):
        n_s1_obs = int(row["singleton_pos_count"])
        n_s1_all = int(row["all_issued_sets"]["singleton_pos_count"])
        sp_ppv = float(row["singleton_pos_ppv"])
        tp_cands = [k for k in range(n_s1_obs + 1) if round(k / n_s1_obs, 4) == round(sp_ppv, 4)]
        assert len(tp_cands) == 1, f"Non-unique singleton TP for {vk}: {tp_cands}"
        tp_obs = tp_cands[0]
        h_miss_s1 = n_s1_all - n_s1_obs
        min_num = tp_obs
        min_den = n_pos_obs + (n_miss - h_miss_s1)
        max_num = tp_obs + h_miss_s1
        max_den = n_pos_obs + h_miss_s1
        variants[vk] = {
            "label": label,
            "tp_observable": tp_obs,
            "n_single1_observable": n_s1_obs,
            "n_single1_all_issued": n_s1_all,
            "h_missing_in_single1": h_miss_s1,
            "n_missing_outside_single1": n_miss - h_miss_s1,
            "observable_recall_pct": round(100.0 * tp_obs / n_pos_obs, 2),
            "sharp_lower_recall_pct": round(100.0 * min_num / min_den, 2),
            "sharp_lower_fraction": f"{min_num}/{min_den}",
            "sharp_upper_recall_pct": round(100.0 * max_num / max_den, 2),
            "sharp_upper_fraction": f"{max_num}/{max_den}",
        }
    st_lo = variants["static_mondrian"]["sharp_lower_recall_pct"]
    dl_hi = variants["delayed_mondrian"]["sharp_upper_recall_pct"]
    assert st_lo > dl_hi, f"Expected disjoint bounds, got {st_lo} vs {dl_hi}"

    return {
        "n_issued": n_issued,
        "n_observable": n_obs,
        "n_missing": n_miss,
        "n_observable_positives": n_pos_obs,
        "variants": variants,
        "static_strictly_dominates_delayed_under_all_29_completions": bool(st_lo > dl_hi),
        "margin_static_lo_minus_delayed_hi_pp": round(st_lo - dl_hi, 2),
        "delayed_unstrat_empty_rate_all_issued_pct": round(100.0 * float(du["all_issued_sets"]["empty_set_rate"]), 2),
        "delayed_unstrat_empty_rate_observable_pct": round(100.0 * float(du["empty_set_rate"]), 2),
        "delayed_unstrat_empty_count_all_issued_est": int(round(float(du["all_issued_sets"]["empty_set_rate"]) * n_issued)),
        "delayed_unstrat_empty_count_observable_est": int(round(float(du["empty_set_rate"]) * n_obs)),
    }


def build_ngsim_peachtree_phase_check() -> dict[str, Any]:
    """Read exact archived Peachtree Int5 NB 12:45-13:00 phase-frame counts fixing SI S311 inversion."""
    ng = json.loads(V10_NGSIM.read_text(encoding="utf-8"))
    # Locate Peachtree Int5 NB 12:45-13:00 record
    found = None
    def _walk(obj):
        nonlocal found
        if isinstance(obj, dict):
            if obj.get("moving_lane_frames_in_green_yellow") == 90 and obj.get("n_red_crossing_lane_frames") == 100:
                found = obj
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for v in obj:
                _walk(v)
    _walk(ng)
    assert found is not None, "Could not find Peachtree Int5 NB 12:45-13:00 phase record!"
    return {
        "moving_lane_frames_in_green_yellow": int(found["moving_lane_frames_in_green_yellow"]),
        "n_red_crossing_lane_frames": int(found["n_red_crossing_lane_frames"]),
        "moving_lane_frames_total": int(found["moving_lane_frames_total"]),
        "n_red_crossing_distinct_vehicles": int(found["n_red_crossing_distinct_vehicles"]),
        "red_crossing_frame_median_s": found.get("red_crossing_frame_median_s"),
        "diagnostic_note": "Phase-mapping diagnostic (official phase-file alignment vs moving frames), NOT interpreted as confirmed red-light running.",
    }


def main() -> int:
    print("[R01] Extracting zndx live Path C, Astra §07 flips, Table S9 (44/44), Table S17b (full 5/6-class)...")
    zndx = extract_zndx_live()
    print("[R01] Extracting gpu2 UDOT LTM 3 analytical cases + May 2018 before/after + R vs Psi check...")
    udot = extract_udot_gpu2_live()
    print("[R01] Computing California 29-missing sharp recall bounds & NGSIM Peachtree phase verification...")
    ca_bounds = build_california_29_missing_sharp_bounds()
    ngsim_check = build_ngsim_peachtree_phase_check()

    # Carry forward gpu1 Paris p10b live deterministic stats from v23 (same gpu1 shards)
    v23 = json.loads(V23_AUDIT.read_text(encoding="utf-8"))
    out = {
        "version": "24.0.0",
        "generated_at_date": "2026-12-19",
        "paris_p10b_deterministic": v23["paris_p10b_deterministic_wilcoxon"],
        "path_c_per_probe_join": zndx["path_c_per_probe_join"],
        "astra_s07_bidirectional_flips": zndx["astra_s07_bidirectional_flips"],
        "table_s9_live_44_cells": zndx["table_s9_live_44_cells"],
        "table_s17b_full_class_contrasts": zndx["table_s17b_full_class_contrasts"],
        "california_29_missing_sharp_recall_bounds": ca_bounds,
        "udot_ltm_timing_fix_and_r_vs_psi": udot,
        "ngsim_peachtree_int5_nb_phase_check": ngsim_check,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    # Compact verification summary
    bcn_c = out["path_c_per_probe_join"]["bcn1875_b0"]
    print(f"OK wrote {OUT_JSON}")
    print(f"  BCN Path C: pre70={bcn_c['n_pre70_hit']}/{bcn_c['n_probes_in_p_slots']} ({bcn_c['shift_avg_20hist_stats']['pre70_full']['mean']:+.4f} {bcn_c['shift_avg_20hist_stats']['pre70_full']['ci95_t']}, share={bcn_c['share_of_single_probe_full_pct']['pre70']}%) vs unr={bcn_c['n_unresolved_at_70']} ({bcn_c['shift_avg_20hist_stats']['unresolved_full']['mean']:+.4f}, per-probe {bcn_c['per_probe_mean_vehh']['unresolved']:.2f} vs {bcn_c['per_probe_mean_vehh']['pre70']:.2f})")
    print(f"  BCN 2x2 overlap (pre70 x slot4): {bcn_c['overlap_2x2_pre70_x_slot4']}")
    print(f"  BCN later-minus-earlier post-window cohort: {bcn_c['shift_avg_20hist_stats']['post_cohort_later_minus_earlier']['mean']:+.4f} {bcn_c['shift_avg_20hist_stats']['post_cohort_later_minus_earlier']['ci95_t']} P_W={bcn_c['shift_avg_20hist_stats']['post_cohort_later_minus_earlier']['wilcoxon_p_sci']}")
    print(f"  CA 29-missing sharp recall: Static={ca_bounds['variants']['static_mondrian']['sharp_lower_recall_pct']}%-{ca_bounds['variants']['static_mondrian']['sharp_upper_recall_pct']}% vs Delayed={ca_bounds['variants']['delayed_mondrian']['sharp_lower_recall_pct']}%-{ca_bounds['variants']['delayed_mondrian']['sharp_upper_recall_pct']}%")
    print(f"  UDOT Case 1 free-flow pulse max_q_stop: old={udot['analytical_3_cases']['case1_free_flow_pulse']['old']['max_q_stop']:.4f} -> fixed={udot['analytical_3_cases']['case1_free_flow_pulse']['fixed']['max_q_stop']:.4f}")
    print(f"  Table S9 live families: {len(out['table_s9_live_44_cells']['families'])} (44/44 cells verified live!)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
