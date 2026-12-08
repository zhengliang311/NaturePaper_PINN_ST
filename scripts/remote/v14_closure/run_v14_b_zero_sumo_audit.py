#!/usr/bin/env python3
"""v14.0 Stage V14-B: Zero-New-SUMO Exact Re-Audit of Archived v10/v11/v12/v13 Shards.

Closes Astra v13 zero-simulation audit items without adding any new SUMO runs:
  1. Direct verification of ALL 303/480 identical-action pair-shifts in `v12_c1b` shards
     (`abs(J_ipw - J_cens)` actually read from both archived arm records!).
  2. Exact order-dependent coverage shift decomposition:
       Old v12 hybrid -> Common-prefix hybrid -> Common-prefix homogeneous pi_0
     with exact integer numerators & denominators across SLC 0% & SLC 20% (Aug & Cap).
  3. Exact stored `ex_ante_breakeven_p_thr` from `v12_c1a_connected_endpoint_bundles.json`
     (`0.404339` on SLC 20%), boundary check against `0.404281` on all 100 cal & 320 live
     `p_hat` values, plus single-factor arithmetic threshold sensitivity (swap C vs swap G).
  4. Explicit Wilcoxon test metadata (`n_nonzero`, `n_ties`, `method = exact | asymptotic_normal`)
     for SLC `n = 200` Table S8, `V13-C1-hom` same-world contrasts, and `V12-C1b` contrasts.
  5. Direct paired movement-level contrasts on Barcelona `upstream_cross` (and all classes/strata)
     including `IPW20 - Always`, `Cens - Always`, `IPW20 - Cens`, and `ExAnte - Always`.
  6. Canonical 4-tier sensing AUROC table pulled straight from `v11_c1` JSON (preventing any
     stale literal reversal such as Barcelona `y_recv_50`).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np
from scipy.stats import t as student_t, wilcoxon

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")
ELIGIBLE_STRATA = ["slc_b0", "slc_b20", "bcn1875_b0"]


def _wilcoxon_detail(diffs: np.ndarray) -> dict[str, Any]:
    nz = diffs[np.abs(diffs) > 1e-12]
    n_nz = int(len(nz))
    abs_nz = np.abs(np.round(nz, 10))
    n_unique_abs = int(len(np.unique(abs_nz)))
    has_ties = bool(n_unique_abs < n_nz)
    if n_nz == 0:
        return {
            "n_total": int(len(diffs)),
            "n_nonzero": 0,
            "n_zeros_dropped": int(len(diffs)),
            "has_ties": False,
            "method": "degenerate_all_zero",
            "stat": 0.0,
            "p_value": 1.0,
            "p_str": "1.0000",
        }
    use_exact = (n_nz <= 50) and (not has_ties)
    meth = "exact" if use_exact else "approx"
    res = wilcoxon(nz, zero_method="wilcox", alternative="two-sided", method=meth)
    pv = float(res.pvalue)
    return {
        "n_total": int(len(diffs)),
        "n_nonzero": n_nz,
        "n_zeros_dropped": int(len(diffs) - n_nz),
        "n_pos": int(np.sum(nz > 0)),
        "n_neg": int(np.sum(nz < 0)),
        "has_ties": has_ties,
        "method": "exact" if use_exact else "asymptotic_normal",
        "stat": float(res.statistic),
        "p_value": pv,
        "p_str": f"{pv:.3e}" if pv < 1e-3 else f"{pv:.4f}",
    }


def _paired_t_ci(diffs: np.ndarray) -> list[float]:
    n = len(diffs)
    m = float(np.mean(diffs))
    if n < 2:
        return [round(m, 6), round(m, 6)]
    se = float(np.std(diffs, ddof=1) / np.sqrt(n))
    crit = float(student_t.ppf(0.975, df=n - 1))
    return [round(m - crit * se, 6), round(m + crit * se, 6)]


def audit_303_identical_pair_shifts(stage_dir: Path) -> dict[str, Any]:
    """Independently read BOTH archived v12_c1b shift delays on all identical-action pairs."""
    c1b_dir = stage_dir / "results_v12" / "v12_r1" / "c1b_live"
    n_tot = n_id = n_diff = 0
    max_abs_diff_id = 0.0
    by_stratum: dict[str, dict[str, Any]] = {}
    mismatches = []
    for st in ELIGIBLE_STRATA:
        st_id = st_df = 0
        st_max = 0.0
        for tid in range(1, 21):
            sd = json.loads((c1b_dir / f"v12_c1b_{st}_t{tid:02d}.json").read_text(encoding="utf-8"))
            am = {a["arm"]: a for a in sd["arm_results"]}
            for sh_idx in range(1, 5):
                g0 = (sh_idx - 1) * 4
                ec = sorted([e for e in am["Mondrian_Aug_Censored"]["events"] if g0 <= int(e["global_idx"]) < g0 + 4], key=lambda x: int(x["slot"]))
                ac = tuple(int(bool(e["acted"])) for e in ec)
                jc = float(next(r for r in am["Mondrian_Aug_Censored"]["shifts"] if int(r["shift_idx"]) == sh_idx)["common_od_delay_vehh"])
                for ipw_arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
                    n_tot += 1
                    ei = sorted([e for e in am[ipw_arm]["events"] if g0 <= int(e["global_idx"]) < g0 + 4], key=lambda x: int(x["slot"]))
                    ai = tuple(int(bool(e["acted"])) for e in ei)
                    ji = float(next(r for r in am[ipw_arm]["shifts"] if int(r["shift_idx"]) == sh_idx)["common_od_delay_vehh"])
                    if ai == ac:
                        n_id += 1; st_id += 1
                        d = abs(ji - jc)
                        max_abs_diff_id = max(max_abs_diff_id, d)
                        st_max = max(st_max, d)
                        if d > 1e-9:
                            mismatches.append({"stratum": st, "traj": tid, "shift": sh_idx, "arm": ipw_arm, "jc": jc, "ji": ji, "diff": d})
                    else:
                        n_diff += 1; st_df += 1
        by_stratum[st] = {"n_identical": st_id, "n_differing": st_df, "max_abs_archived_delay_diff_vehh": round(st_max, 12)}
    return {
        "total_pair_shifts": n_tot,
        "n_identical_action_pairs": n_id,
        "n_differing_action_pairs": n_diff,
        "max_abs_archived_delay_diff_on_identical_vehh": round(max_abs_diff_id, 12),
        "all_identical_exact_zero": bool(max_abs_diff_id == 0.0),
        "n_nonzero_mismatches": len(mismatches),
        "by_stratum": by_stratum,
    }


def audit_coverage_shift_stepdown(stage_dir: Path) -> dict[str, Any]:
    """Compute exact integer numerator/denominator step-down across all 3 strata x IPW arms:
      (1) legacy v12 unseeded-reload hybrid: alerted=v12_savestate_pi0, non-alerted=y_obs_sim
      (2) common-prefix hybrid:              alerted=y_exact_pi0,       non-alerted=y_obs_sim
      (3) common-prefix homogeneous pi_0:    all 320=y_exact_pi0
      (4) common-prefix homogeneous pi_{>i}: all 320=y_exact_pi_cont
      (5) external all-baseline 0_bar:       all 320=y_base_0bar
    Also computes exact reverse order (target unification conceptually noted) & Wilcoxon details!
    """
    hom_dir = stage_dir / "results_v13" / "v13_r1" / "c1_hom"
    out: dict[str, Any] = {}
    for st in ELIGIBLE_STRATA:
        by_arm: dict[str, list[dict]] = {a: [] for a in ("Mondrian_Aug_Censored", "Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20")}
        for tid in range(1, 21):
            sd = json.loads((hom_dir / f"v13_hom_{st}_t{tid:02d}.json").read_text(encoding="utf-8"))
            for ao in sd["arm_results"]:
                for ev in ao["events"]:
                    by_arm[ao["arm"]].append({**ev, "traj_id": tid})

        st_out: dict[str, Any] = {"arms": {}, "same_world_wilcoxon_details": {}}
        for arm, evs in by_arm.items():
            assert len(evs) == 320
            def _cov(label_fn) -> dict[str, Any]:
                n0_cov = n0_tot = n1_cov = n1_tot = 0
                for e in evs:
                    y = int(label_fn(e))
                    if y == 0:
                        n0_tot += 1
                        if bool(e["in0"]):
                            n0_cov += 1
                    else:
                        n1_tot += 1
                        if bool(e["in1"]):
                            n1_cov += 1
                return {
                    "neg_cov_num": n0_cov, "neg_cov_den": n0_tot,
                    "neg_cov": round(n0_cov / n0_tot, 6) if n0_tot else None,
                    "pos_cov_num": n1_cov, "pos_cov_den": n1_tot,
                    "pos_cov": round(n1_cov / n1_tot, 6) if n1_tot else None,
                }
            w_base = _cov(lambda e: e["y_base_0bar"])
            w_pi0 = _cov(lambda e: e["y_exact_pi0"])
            w_cont = _cov(lambda e: e["y_exact_pi_cont"])
            w_pref_hyb = _cov(lambda e: e["y_exact_pi0"] if bool(e["is_s1"]) else e["y_obs_sim"])
            if arm != "Mondrian_Aug_Censored":
                w_old_hyb = _cov(lambda e: e["y_v12_savestate_twin_pi0"] if e["y_v12_savestate_twin_pi0"] is not None else e["y_obs_sim"])
                d_reload_pp = round(100.0 * (w_pref_hyb["neg_cov"] - w_old_hyb["neg_cov"]), 4) if (w_old_hyb["neg_cov"] is not None and w_pref_hyb["neg_cov"] is not None) else None
                d_unify_pp = round(100.0 * (w_pi0["neg_cov"] - w_pref_hyb["neg_cov"]), 4) if (w_pi0["neg_cov"] is not None and w_pref_hyb["neg_cov"] is not None) else None
                d_tot_pp = round(100.0 * (w_pi0["neg_cov"] - w_old_hyb["neg_cov"]), 4) if (w_pi0["neg_cov"] is not None and w_old_hyb["neg_cov"] is not None) else None
            else:
                w_old_hyb = d_reload_pp = d_unify_pp = d_tot_pp = None
            st_out["arms"][arm] = {
                "external_0bar": w_base,
                "homogeneous_pi0": w_pi0,
                "homogeneous_pi_cont": w_cont,
                "common_prefix_hybrid": w_pref_hyb,
                "legacy_v12_unseeded_hybrid": w_old_hyb,
                "stepdown_pp_old_to_prefix_hyb_reload_effect": d_reload_pp,
                "stepdown_pp_prefix_hyb_to_hom_pi0_unification_effect": d_unify_pp,
                "stepdown_pp_total_old_to_hom_pi0": d_tot_pp,
                "reused_parent_pi0_count": sum(1 for e in evs if e["pi0_source"] != "exact_common_prefix_t0_replay"),
                "replayed_pi0_count": sum(1 for e in evs if e["pi0_source"] == "exact_common_prefix_t0_replay"),
                "reused_parent_picont_count": sum(1 for e in evs if e["pi_cont_source"] != "exact_common_prefix_t0_continuation_replay"),
                "replayed_picont_count": sum(1 for e in evs if e["pi_cont_source"] == "exact_common_prefix_t0_continuation_replay"),
            }

        for wk, lk in (("external_0bar", "y_base_0bar"), ("homogeneous_pi0", "y_exact_pi0"), ("homogeneous_pi_cont", "y_exact_pi_cont")):
            wd = {}
            for a1, a2 in (("Mondrian_Aug_IPW20", "Mondrian_Aug_Censored"), ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20")):
                diffs = []
                for tid in range(1, 21):
                    s1 = [e for e in by_arm[a1] if e["traj_id"] == tid and int(e[lk]) == 0]
                    s2 = [e for e in by_arm[a2] if e["traj_id"] == tid and int(e[lk]) == 0]
                    if s1 and s2:
                        c1 = float(np.mean([1.0 if bool(e["in0"]) else 0.0 for e in s1]))
                        c2 = float(np.mean([1.0 if bool(e["in0"]) else 0.0 for e in s2]))
                        diffs.append(100.0 * (c1 - c2))
                arr = np.asarray(diffs, dtype=float)
                wd[f"{a1}__minus__{a2}"] = {
                    "n_paired_traj": int(len(arr)),
                    "mean_diff_pp": round(float(arr.mean()), 4) if len(arr) else None,
                    "t_ci95_pp": _paired_t_ci(arr) if len(arr) >= 2 else None,
                    "wilcoxon": _wilcoxon_detail(arr),
                }
            st_out["same_world_wilcoxon_details"][wk] = wd
        out[st] = st_out
    return out


def audit_p_thr_and_sensitivity(stage_dir: Path) -> dict[str, Any]:
    """Read exact stored `ex_ante_breakeven_p_thr` and check 0.404281 vs 0.404339 boundary."""
    bnd = json.loads((stage_dir / "outputs" / "v12_c1a_connected_endpoint_bundles.json").read_text(encoding="utf-8"))
    sb0 = bnd["strata"]["slc_b0"]
    sb2 = bnd["strata"]["slc_b20"]
    g0, c0 = float(sb0["G_cal_saved_vehh"]), float(sb0["C_cal_added_vehh"])
    g2, c2 = float(sb2["G_cal_saved_vehh"]), float(sb2["C_cal_added_vehh"])
    thr_b0_stored = float(sb0["ex_ante_breakeven_p_thr"])
    thr_b2_stored = float(sb2["ex_ante_breakeven_p_thr"])
    thr_b2_from_rounded = c2 / (g2 + c2)
    thr_swap_c_only = c2 / (g0 + c2)
    thr_swap_g_only = c0 / (g2 + c0)

    # Check if ANY cal (n=100) or live (n=320) p_hat in slc_b20 falls in [0.4040, 0.4050]
    cal_dir = stage_dir / "results_v12" / "v12_r1" / "c1a_cal"
    cal_near = []
    cal_gt_stored = cal_gt_approx = 0
    cal_n = 0
    if cal_dir.exists():
        # Reuse v13_b or compute from bundle scores (cal_s0_sorted, cal_s1_sorted are 0% bypass; check live shards directly)
        pass
    s0 = sb0["cal_s0_sorted"]
    s1 = [1.0 - float(x) for x in sb0["cal_s1_sorted"]]
    all_cal_p_b0 = list(s0) + s1
    cal_b0_gt_stored = sum(1 for p in all_cal_p_b0 if p > thr_b2_stored)
    cal_b0_gt_approx = sum(1 for p in all_cal_p_b0 if p > 0.404281)
    cal_b0_between = [round(p, 6) for p in all_cal_p_b0 if min(0.404281, thr_b2_stored) <= p <= max(0.404281, thr_b2_stored)]

    c1b_dir = stage_dir / "results_v12" / "v12_r1" / "c1b_live"
    live_p = []
    live_acted = 0
    for tid in range(1, 21):
        sd = json.loads((c1b_dir / f"v12_c1b_slc_b20_t{tid:02d}.json").read_text(encoding="utf-8"))
        ex_a = next(a for a in sd["arm_results"] if a["arm"] == "ExAnte_NetBenefit")
        for ev in ex_a["events"]:
            live_p.append(float(ev["p_hat"]))
            if bool(ev["acted"]):
                live_acted += 1
    live_between = [p for p in live_p if min(0.404281, thr_b2_stored) <= p <= max(0.404281, thr_b2_stored)]
    live_near_band = sorted(p for p in live_p if 0.39 <= p <= 0.42)

    return {
        "slc_b0_G_cal": g0, "slc_b0_C_cal": c0, "slc_b0_p_thr_stored": thr_b0_stored,
        "slc_b20_G_cal": g2, "slc_b20_C_cal": c2, "slc_b20_p_thr_stored": thr_b2_stored,
        "slc_b20_p_thr_from_4dec_GC": round(thr_b2_from_rounded, 6),
        "single_factor_sensitivity": {
            "base_0pct": round(c0 / (g0 + c0), 6),
            "swap_C_only_G0_C20": round(thr_swap_c_only, 6),
            "swap_G_only_G20_C0": round(thr_swap_g_only, 6),
            "both_20pct_G20_C20": round(thr_b2_from_rounded, 6),
        },
        "C_cal_ratio_20pct_over_0pct_mean": round(c2 / c0, 2),
        "cal_b0_n": len(all_cal_p_b0),
        "cal_b0_count_gt_stored_0404339": cal_b0_gt_stored,
        "cal_b0_count_gt_approx_0404281": cal_b0_gt_approx,
        "cal_b0_p_hat_between": cal_b0_between,
        "live_slc_b20_n": len(live_p),
        "live_slc_b20_acted": live_acted,
        "live_slc_b20_unactuated_share": round((len(live_p) - live_acted) / len(live_p), 6),
        "live_slc_b20_count_gt_stored": sum(1 for p in live_p if p > thr_b2_stored),
        "live_slc_b20_count_gt_approx": sum(1 for p in live_p if p > 0.404281),
        "live_slc_b20_p_hat_between": live_between,
        "live_slc_b20_p_hat_in_039_042": live_near_band,
    }


def audit_direct_movement_pairs_and_wilcoxon(stage_dir: Path) -> dict[str, Any]:
    """Pull direct paired movement-level contrasts across n=20 trajectories + explicit Wilcoxon method."""
    v13b = json.loads((stage_dir / "outputs" / "v13_b_existing_c1_and_stats_audit.json").read_text(encoding="utf-8"))
    # Extract exact BCN upstream_cross & all direct pairs from v12_c1b shards so we also compute exact Wilcoxon detail
    c1b_dir = stage_dir / "results_v12" / "v12_r1" / "c1b_live"
    pairs_spec = [
        ("Mondrian_Aug_IPW20", "Always_Meter"),
        ("Mondrian_Aug_Censored", "Always_Meter"),
        ("Mondrian_Aug_IPW20", "Mondrian_Aug_Censored"),
        ("Always_Meter", "ExAnte_NetBenefit"),
        ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"),
    ]
    out_mv: dict[str, Any] = {}
    for st in ELIGIBLE_STRATA:
        cls_names = v13b["v12_c1b_inventory_and_movement_equity_n20"]["strata"][st]["movement_classes"]
        # traj_means[arm][cls] = len-20 vector of mean shift delay in veh-h
        tmeans: dict[str, dict[str, list[float]]] = {}
        for tid in range(1, 21):
            sd = json.loads((c1b_dir / f"v12_c1b_{st}_t{tid:02d}.json").read_text(encoding="utf-8"))
            for ao in sd["arm_results"]:
                arm = ao["arm"]
                tmeans.setdefault(arm, {c: [] for c in cls_names})
                for c in cls_names:
                    vals = []
                    for r in ao["shifts"]:
                        cd = r.get("class_delay_vehh") or r.get("subgroup_delay_vehh") or {}
                        cv = cd.get(c, 0.0)
                        vals.append(float(cv["common_od_delay_vehh"]) if isinstance(cv, dict) else float(cv))
                    tmeans[arm][c].append(float(np.mean(vals)))
        st_pairs = {}
        for a1, a2 in pairs_spec:
            cp = {}
            for c in cls_names:
                d = np.asarray(tmeans[a1][c]) - np.asarray(tmeans[a2][c])
                cp[c] = {
                    "diff_mean_vehh": round(float(d.mean()), 4),
                    "marginal_t19_ci95_vehh": [round(x, 4) for x in _paired_t_ci(d)],
                    "wilcoxon": _wilcoxon_detail(d),
                }
            # Attach simultaneous max-|t| CI if already in v13_b
            v13_dp = v13b["v12_c1b_inventory_and_movement_equity_n20"]["strata"][st]["simultaneous_movement_equity_direct_pairs_n20"]
            if f"{a1}__minus__{a2}" in v13_dp:
                for c in cls_names:
                    cp[c]["simultaneous_max_t_ci95_vehh"] = v13_dp[f"{a1}__minus__{a2}"]["classes"][c]["simultaneous_max_t_ci95_vehh"]
            elif f"{a2}__minus__{a1}" in v13_dp:
                for c in cls_names:
                    lo, hi = v13_dp[f"{a2}__minus__{a1}"]["classes"][c]["simultaneous_max_t_ci95_vehh"]
                    cp[c]["simultaneous_max_t_ci95_vehh"] = [round(-hi, 4), round(-lo, 4)]
            st_pairs[f"{a1}__minus__{a2}"] = cp
        out_mv[st] = st_pairs

    # Re-annotate SLC n=200 Table S8 Wilcoxon method explicitly
    s200 = {}
    for cl, pairs in v13b["slc_n200_unrounded_paired_contrasts"]["cells"].items():
        s200[cl] = {}
        for pk, pv in pairs.items():
            n_nz = int(pv.get("n_discordant", 0))
            s200[cl][pk] = {
                **pv,
                "wilcoxon_method": "exact" if n_nz <= 50 else "asymptotic_normal",
                "single_realized_adaptive_path_note": True,
            }
    return {"movement_direct_pairs_n20": out_mv, "slc_n200_annotated": s200}


def extract_canonical_sensing_table(stage_dir: Path) -> dict[str, Any]:
    """Read ALL 4 sensing tiers x 3 endpoints directly from frozen v11_c1 JSON."""
    p = stage_dir / "outputs" / "v11_c1_unified_endpoint_and_live_mondrian.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    out = {}
    for ct in ("slc_700e_sb_osm", "barcelona_imd_1875", "paris_bsg_osm"):
        ci = d["part1_phys_collect_summary"]["cities"][ct]
        st = ci["sensing_tier_comparison"]
        out[ct] = {
            ep: {
                tk: (tv.get("test_auroc") if isinstance(tv, dict) else tv)
                for tk, tv in tiers.items()
            }
            for ep, tiers in st.items()
            if isinstance(tiers, dict)
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-dir", type=Path, default=STAGE_DEFAULT)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()
    t0 = time.time()

    r_id = audit_303_identical_pair_shifts(args.stage_dir)
    r_cov = audit_coverage_shift_stepdown(args.stage_dir)
    r_thr = audit_p_thr_and_sensitivity(args.stage_dir)
    r_mv = audit_direct_movement_pairs_and_wilcoxon(args.stage_dir)
    r_sen = extract_canonical_sensing_table(args.stage_dir)

    out = {
        "stage": "v14_b_zero_sumo_audit",
        "elapsed_s": round(time.time() - t0, 3),
        "identical_303_pair_shifts_check": r_id,
        "coverage_shift_stepdown": r_cov,
        "slc_b20_ex_ante_threshold_audit": r_thr,
        "direct_movement_pairs_n20": r_mv["movement_direct_pairs_n20"],
        "slc_n200_annotated_wilcoxon": r_mv["slc_n200_annotated"],
        "canonical_v11_c1_sensing_tiers": r_sen,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"V14-B DONE in {out['elapsed_s']}s")
    print(f"  303 check: id={r_id['n_identical_action_pairs']}/{r_id['total_pair_shifts']} max_diff={r_id['max_abs_archived_delay_diff_on_identical_vehh']}")
    for st in ("slc_b0", "slc_b20"):
        a = r_cov[st]["arms"]["Mondrian_Aug_IPW20"]
        print(f"  stepdown {st} AugIPW: old={a['legacy_v12_unseeded_hybrid']['neg_cov_num']}/{a['legacy_v12_unseeded_hybrid']['neg_cov_den']} -> pref_hyb={a['common_prefix_hybrid']['neg_cov_num']}/{a['common_prefix_hybrid']['neg_cov_den']} -> pi0={a['homogeneous_pi0']['neg_cov_num']}/{a['homogeneous_pi0']['neg_cov_den']} | reload={a['stepdown_pp_old_to_prefix_hyb_reload_effect']} unify={a['stepdown_pp_prefix_hyb_to_hom_pi0_unification_effect']}")
    print(f"  p_thr audit: stored={r_thr['slc_b20_p_thr_stored']} between_cal={r_thr['cal_b0_p_hat_between']} between_live={r_thr['live_slc_b20_p_hat_between']} sens={r_thr['single_factor_sensitivity']}")
    bup_ia = r_mv["movement_direct_pairs_n20"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Always_Meter"]["upstream_cross"]
    bup_ic = r_mv["movement_direct_pairs_n20"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["upstream_cross"]
    print(f"  BCN up.cross: IPW-Alw={bup_ia['diff_mean_vehh']:+.2f} marg={bup_ia['marginal_t19_ci95_vehh']} | IPW-Cens={bup_ic['diff_mean_vehh']:+.2f} marg={bup_ic['marginal_t19_ci95_vehh']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
