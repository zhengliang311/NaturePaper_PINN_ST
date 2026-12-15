#!/usr/bin/env python3
"""Build Nature Cities v20.0 Manuscript Markdown (`paper/manuscript_v20_nature_cities.md`).

Substantive final pre-submission revision addressing every finding of GPT-6.3 Astra's 20-chapter
independent review of commit `0e05bcb` (`v19.0`, M01-M14):
  - Incorporates the pre-specified bounded 800-run Paris Rue Danton movement-classification fix
    re-verification (OLD vs FIXED reported side-by-side in Table S4b; 3-city 1-to-1 route-movement
    conservation verified).
  - Elevates Barcelona's single-probe time x approach cross-decomposition (affected arterial +0.006
    in-window -> +5.111 post-window vs critical cross +1.304 -> +2.744) as the unifying mechanistic
    centerpiece connecting propagation, information and intervention boundaries.
  - Strictly separates 0/44 positive probe agreement (44/208 = 21.15% realized probes vs pi_0) from
    the +13.96 [+6.42, +21.49] policy cost and its exact 4-approach sum (+5.74 + +5.19 + +3.03 +
    +0.0004 = +13.96), with unified `former - latter` sign convention (+50.76 vs Always meter) and
    explicit raw vs Holm-adjusted Wilcoxon P values.
  - Corrects California broad-shadow integer ratios (1.68-1.98x; Nov 2024 1.96x from 628/321),
    separate Phi >= 3 incident (35.65%) vs control (34.37%) counts, upstream unrounded 2a ratios
    (e.g. 2.910), Paris 4-state temporal breakdown (27/21/9/92 vs 9/5/22/113), M61 overstatement
    wording (33.43 veh-h/action), full SLC 2x2 directional soft hold (2/5, 1/5, 3/6, 5/6) and
    directional pressure disclosure (+49.53%, -5.30%), Barcelona 2x2 interactions (-53.32 / -39.85),
    and summed colliding-vehicle-step wording (10 steps = 6 + 4).
  - Refines Title (61 ch), Abstract (<=150 w), 3-paragraph Introduction adding Haidar-Wehbe et al.
    (2025) (50/50 sequential citations), trims MainProse to ~3,250-3,350 w, and eliminates
    internal accounting/code jargon ("same-ledger", "unmixed", "stored 0.404339", "Unmet. disagr.").
"""

from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v20"))
import build_v20_bibliography_and_archive as bibmod  # noqa: E402

EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
EV15 = ROOT / "artifacts/remote_evidence/v15_closure_20261210"
EV16 = ROOT / "artifacts/remote_evidence/v16_closure_20261210"
EV20 = ROOT / "artifacts/remote_evidence/v20_closure_20261214"
BIB_PATH = ROOT / "paper/v20_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v20_nature_cities.md"


def word_count(text: str) -> int:
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\$\$?[^\$]+\$\$?", " MATH ", clean)
    clean = re.sub(r"[#*_`|]", " ", clean)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-–—]*", clean))


def load_json(p: pathlib.Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def fci(ci: list[float], dec: int = 1, sign: bool = True) -> str:
    a = f"{ci[0]:+.{dec}f}" if sign else f"{ci[0]:.{dec}f}"
    b = f"{ci[1]:+.{dec}f}" if sign else f"{ci[1]:.{dec}f}"
    return f"$[{a}, {b}]$"


def out_floor(x: float, dec: int) -> float:
    sc = 10 ** dec
    return math.floor(x * sc) / sc


def out_ceil(x: float, dec: int) -> float:
    sc = 10 ** dec
    return math.ceil(x * sc) / sc


def sci_ceil_str(x: float, sig_dec: int = 1) -> str:
    if x <= 0.0:
        return "0.0"
    exp = math.floor(math.log10(abs(x)))
    mant = abs(x) / (10.0 ** exp)
    sc = 10 ** sig_dec
    mant_up = math.ceil(mant * sc - 1e-12) / sc
    if mant_up >= 10.0:
        mant_up /= 10.0
        exp += 1
    return f"{mant_up:.{sig_dec}f} \\times 10^{{{exp}}}"


def fmt_p_inline(p: float) -> str:
    if p < 1e-3:
        s = f"{p:.2e}"
        m, e = s.split("e")
        return f"{m} \\times 10^{{{int(e)}}}"
    return f"{p:.4f}"


def main() -> int:
    b1_11 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")
    c2_11 = load_json(EV11 / "v11_c2_bcn_single_factor_demand.json")
    c1_11 = load_json(EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json")
    b1_12 = load_json(EV12 / "v12_b1_existing_live_and_paired_audit.json")
    b2_12 = load_json(EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json")
    b3_12 = load_json(EV12 / "v12_b3_40city_true_directed_and_simplified_wcc.json")
    c1a = load_json(EV12 / "v12_c1a_connected_endpoint_bundles.json")
    c1b = load_json(EV12 / "v12_c1b_decisive_causal_bifurcation.json")
    b13 = load_json(EV13 / "v13_b_existing_c1_and_stats_audit.json")
    hm13 = load_json(EV13 / "v13_c1_homogeneous_all_event_targets.json")
    vb14 = load_json(EV14 / "v14_b_zero_sumo_audit.json")
    c1_14 = load_json(EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    vb15 = load_json(EV15 / "v15_b_surgical_audit.json")
    c2_15 = load_json(EV15 / "v15_c2_through_and_internal_lane_audit.json")
    s15_ex = load_json(EV16 / "v16_exact_unrounded_s15_audit.json")
    p20_path = EV20 / "v20_paris_danton_fix_summary.json"
    p20_fix = load_json(p20_path) if p20_path.exists() else None

    cm12 = b2_12["common_universe"]
    un12 = b2_12["union_universe"]
    gt = b3_12["global_totals"]
    bdir = gt["sig_dir_city_bins_lt140_140to260_ge260"]

    p1 = c1_11["part1_phys_collect_summary"]["cities"]
    slc_s = p1["slc_700e_sb_osm"]["sensing_tier_comparison"]
    bcn_s = p1["barcelona_imd_1875"]["sensing_tier_comparison"]
    slc_loop_s5 = slc_s["y_phys_25m_sust5s"]["point_loop_only_no_nblk"]["test_auroc"]
    slc_lpn_s5 = slc_s["y_phys_25m_sust5s"]["point_loop_plus_nblk"]["test_auroc"]
    slc_full_s5 = slc_s["y_phys_25m_sust5s"]["full_link_plus_nblk"]["test_auroc"]
    bcn_loop_r50 = bcn_s["y_recv_50"]["point_loop_only_no_nblk"]["test_auroc"]
    bcn_lpn_r50 = bcn_s["y_recv_50"]["point_loop_plus_nblk"]["test_auroc"]
    bcn_full_r50 = bcn_s["y_recv_50"]["full_link_plus_nblk"]["test_auroc"]

    ba_b0 = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b0_SA_WH_Dir_Causal"]["triggers"]}
    ba_ref = ba_b0["Delayed_ACI_Ref_1"]
    ba_cen = ba_b0["ActionCensored_ACI_1"]
    ba_fh0 = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b0_FixedHold_Causal"]["triggers"]}
    ba_fh_ref = ba_fh0["Delayed_ACI_Ref_1"]

    pc_b0 = vb14["slc_n200_annotated_wilcoxon"]["b0_SA_WH_Dir_Causal"]
    pc_b20 = vb14["slc_n200_annotated_wilcoxon"]["b20_SA_WH_Dir_Causal"]

    sim_all = b1_11["slc_simultaneous_movement_class_stats"]
    sim_b0_ref = sim_all["b0_SA_WH_Dir_Causal__Delayed_ACI_Ref_1"]
    sim_b0_alw = sim_all["b0_SA_WH_Dir_Causal__Always_Meter"]
    sim_b20_ref = sim_all["b20_SA_WH_Dir_Causal__Delayed_ACI_Ref_1"]
    sim_b20_alw = sim_all["b20_SA_WH_Dir_Causal__Always_Meter"]

    c2f0 = c2_11["factorial_decomposition"]["b0"]
    c2c = c2_11["cells"]

    def _c2p(cell: str, arm: str) -> str:
        return f"{c2c[cell]['arms'][arm]['pct_mean']:+.2f}%"

    bl0 = b1_11["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b0_0pct"]
    bl2 = b1_11["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b20_20pct"]

    d_par = b1_12["v11_live_r2_audit"]["strata"]["paris_b0"]["arms"]
    d_par_ipw_tw = d_par["FullMondrian_IPW_Probe15"]["two_world_label_divergence"]
    d_slc2_pri = b1_12["v11_live_r2_audit"]["strata"]["slc_b20"]["arms"]["PriorCal_Prob"]["traj_n6_all"]
    d_bcn_dp = b1_12["v11_live_r2_audit"]["strata"]["bcn1875_b0"]["direct_paired_arm_contrasts_n6"]["FullMondrian_IPW_Probe15__minus__FullMondrian_Censored"]

    ca_slc = c1a["cities"]["slc_700e_sb_osm"]
    ca_bcn = c1a["cities"]["barcelona_imd_1875"]
    c2_slc = c2_15["cities"]["slc_700e_sb_osm"]
    c2_bcn = c2_15["cities"]["barcelona_imd_1875"]
    c2_par = c2_15["cities"]["paris_bsg_osm"]
    slc_ct = c2_slc["counts_of_200"]
    bcn_ct = c2_bcn["counts_of_200"]
    par_ct = c2_par["counts_of_200"]
    par_dead_chg = int(c2_par["diffs_summary"]["v14_with_dead_vs_v15_through_only_changed"])
    slc_tm = c2_slc["noblk_pos_timing_and_pre60s"]
    slc_clr_clause = (
        f"{slc_tm['post_issue_lt_tc']} during blockage ($t < t_c$), "
        f"{slc_tm['post_issue_eq_tc']} at clearance ($t = t_c$) and "
        f"{slc_tm['post_issue_gt_tc']} strictly post-clearance ($+{slc_tm['min_t_minus_tc_s']}$ to "
        f"$+{slc_tm['max_t_minus_tc_s']}$ s; {slc_tm['n_also_hit_in_first_60s']}/{slc_tm['total']} also hit in $[t_0, t_0+60]$ s)"
    )

    h_s0_ipw = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Aug_IPW20"]
    h_s0_cap = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Cap_IPW20"]
    h_s2_ipw = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Aug_IPW20"]
    h_s2_cap = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Cap_IPW20"]

    sw_s0 = s15_ex["strata"]["slc_b0"]
    p_s0_ext = sw_s0["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]["exact_sign_flip_p"]
    p_s0_pi0 = sw_s0["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]["exact_sign_flip_p"]
    p_s0_cnt = sw_s0["homogeneous_pi_cont"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]["exact_sign_flip_p"]
    sw_s2_pi0 = s15_ex["strata"]["slc_b20"]["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    sw_s2_ext = s15_ex["strata"]["slc_b20"]["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]

    assert c1_14["hard_gate_passed"] is True
    tb = c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    tbc = tb["components_vehh_per_shift"]
    ts0 = c1_14["strata"]["slc_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    ts0c = ts0["components_vehh_per_shift"]
    ts2 = c1_14["strata"]["slc_b20"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    ts2c = ts2["components_vehh_per_shift"]

    bcn_tot = float(tbc["total_diff"]["mean"])
    bcn_in_j = float(tbc["sp_jpos_in"]["mean"])
    bcn_po_j = float(tbc["sp_jpos_post"]["mean"])
    bcn_sp_sum = bcn_in_j + bcn_po_j
    bcn_mu_tot = float(tbc["multi_jpos_total"]["mean"])
    bcn_mu_in = float(tbc["multi_jpos_in_any_win"]["mean"])
    bcn_mu_po = float(tbc["multi_jpos_after_all_win"]["mean"])
    bcn_fwd_e = float(tbc["fwd_adapt_given_probe"]["mean"])
    bcn_sh_p = float(tbc["shapley_probe"]["mean"])
    bcn_sh_e = float(tbc["shapley_adapt"]["mean"])
    bcn_coh_post = float(tbc["sp_cohort_post"]["mean"])

    # Time x approach cross-decomposition (Barcelona single probes, J14)
    sp_in = tb["single_probe_by_class_in"]
    sp_po = tb["single_probe_by_class_post"]

    pvi_bcn = vb15["post_minus_in_and_spatial_bins"]["paired_post_minus_in"]["bcn1875_b0"]
    coh_d = vb15["post_minus_in_and_spatial_bins"]["bcn_cohort_three_denominators"]
    res_up = sci_ceil_str(float(c1_14["max_telescoping_residual"]), 1)
    cls_up = sci_ceil_str(float(c1_14["max_class_sum_err"]), 1)

    s0_alw_ex = c1b["strata"]["slc_b0"]["direct_paired_arm_contrasts_n20"]["Always_Meter__minus__ExAnte_NetBenefit"]
    bcn_ipw_alw = c1b["strata"]["bcn1875_b0"]["direct_paired_arm_contrasts_n20"]["Always_Meter__minus__Mondrian_Aug_IPW20"]
    bcn_probe_minus_alw_mean = -float(bcn_ipw_alw["diff_mean"])
    bcn_probe_minus_alw_ci = [-float(bcn_ipw_alw["diff_t_ci95"][1]), -float(bcn_ipw_alw["diff_t_ci95"][0])]

    eq_bcn = b13["v12_c1b_inventory_and_movement_equity_n20"]["strata"]["bcn1875_b0"]["simultaneous_movement_equity_vs_base_n20"]
    bcn_up_alw = eq_bcn["Always_Meter"]["classes"]["upstream_cross"]
    bcn_up_cen = eq_bcn["Mondrian_Aug_Censored"]["classes"]["upstream_cross"]
    bcn_up_ipw = eq_bcn["Mondrian_Aug_IPW20"]["classes"]["upstream_cross"]
    dmv_bcn = vb14["direct_movement_pairs_n20"]["bcn1875_b0"]
    bcn_up_ia = dmv_bcn["Mondrian_Aug_IPW20__minus__Always_Meter"]["upstream_cross"]
    bcn_up_ic = dmv_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["upstream_cross"]
    bcn_ma_ic = dmv_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["main_affected"]
    bcn_cc_ic = dmv_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["crit_cross"]
    bcn_dn_ic = dmv_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["downstream_cross"]

    shf = b13["slc_b20_shared_model_shift"]
    sh_b0 = shf["slc_b0_cal100"]
    sh_b2 = shf["slc_b20_cal100"]
    sh_flp = shf["label_flip_0pct_to_20pct_of_100"]["total_flipped"]
    thr_au = vb14["slc_b20_ex_ante_threshold_audit"]
    p_sw_c = float(thr_au["single_factor_sensitivity"]["swap_C_only_G0_C20"])
    p_sw_g = float(thr_au["single_factor_sensitivity"]["swap_G_only_G20_C0"])

    # Paris pressure summary (FIXED Danton movement classification when pulled)
    if p20_fix is not None:
        p10f = p20_fix["p10_fixed360_20seed"]
        p_vals = [
            float(p10f[sm]["policies"][pk]["pct_mean"])
            for sm in ("main_b0", "div_b1_20")
            for pk in (
                "Varaiya_2013_MP_Exact",
                "Varaiya_2013_MP_IncAware_Exact",
                "Gregoire_2015_CA_BP_Exact",
                "Gregoire_2015_CA_BP_IncAware_Exact",
            )
        ]
        p_span_zero = [
            f"{'0%' if sm == 'main_b0' else '20%'} {pk.split('_')[0]}{' (inc.)' if 'IncAware' in pk else ''}"
            for sm in ("main_b0", "div_b1_20")
            for pk in (
                "Varaiya_2013_MP_Exact",
                "Varaiya_2013_MP_IncAware_Exact",
                "Gregoire_2015_CA_BP_Exact",
                "Gregoire_2015_CA_BP_IncAware_Exact",
            )
            if p10f[sm]["policies"][pk]["pct_ci95"][0] <= 0.0 <= p10f[sm]["policies"][pk]["pct_ci95"][1]
        ]
        p_min, p_max = min(p_vals), max(p_vals)
        p10b_g0 = p20_fix["p10b_static100_test"]["b0"]["arms"]["Gregoire_Exact"]
        p10b_g20 = p20_fix["p10b_static100_test"]["b20"]["arms"]["Gregoire_Exact"]
        if not p_span_zero:
            span_clause = (
                f"all eight 360-s Paris pressure arms are strictly positive (**{p_min:+.2f}% to {p_max:+.2f}%**; "
                f"static $n = 100$ Grégoire ${p10b_g0['pct_mean']:+.2f}\\%$ [spans zero] at 0% and ${p10b_g20['pct_mean']:+.2f}\\%$ at 20%)"
            )
        else:
            span_clause = (
                f"Paris pressure arms span **{p_min:+.2f}% to {p_max:+.2f}%** "
                f"(95% CIs spanning zero on {', '.join(p_span_zero)})"
            )
        paris_press_txt = (
            f"after fixing the Rue Danton intra-junction cross-movement classification (Table S4b; 3-city 1-to-1 movement "
            f"conservation verified), {span_clause}"
        )
    else:
        paris_press_txt = "Paris pressure arms span +4.48% to +19.11% (pending Danton-fix re-verification in Table S4b)"

    tot_runs = (
        1600 + 3100 + 720 + 1400 + 1400 + 320
        + c2_11["total_runs"]
        + c1_11["part1_phys_collect_summary"]["total_runs"]
        + 1152 + c1a["total_runs"] + c1b["total_shift_runs"]
    )

    def _p1(v: float) -> str:
        return f"{100.0 * v:.1f}%"

    md_template = f"""# Delayed traffic costs of learning from unmetered urban queues

## Abstract

Upstream metering protects a blocked arterial, but intervening hides how far an unmetered queue would grow. Combining kinematic bounds, field trajectories and municipal archives with corridor counterfactuals in Salt Lake City, Paris and Barcelona, we locate where and when withholding metering to learn costs delay. Field trajectories show post-release sub-link growth (Peachtree: 111 shorten, 35 grow, $[16, 18]/148 \\ge 10$ m under official logs; 0/148 first crossings) and post-end freeway drops. In Barcelona simulations (20 histories), withholding metering on one in five positive-only alerts adds $+13.96$ veh-h per 90-min shift ($[+6.42, +21.49]$) versus censored adaptation—split across affected ($+5.74$), critical cross ($+5.19$), upstream cross ($+3.03$, spanning zero) and downstream ($+0.0004$) approaches. All 44 probes were positive and matched fixed-holdout replay (0/44 flips); single probes show near-zero in-window main-arterial delay ($+0.01$) while critical cross-streets pay ($+1.30$), before post-window surges ($+5.11$ main, $+2.74$ cross); Salt Lake City negative coverage stays 67.0%–73.0%.

Protecting a blocked urban arterial requires trimming upstream green time before the queue reaches the preceding intersection, yet protection hides whether the unmetered queue would have cleared on its own. Withholding metering on selected alerts restores an unmetered observation, but traffic states persist across signal cycles: the resulting extra delay can land on competing approaches while observation is open and on later travelers after observation closes.

Prior work addresses these mechanisms separately. Spillback and perimeter controllers focus on protecting upstream junctions from queue overflow [@geroliminis2011_spillover; @wu2010_oversaturated; @noaeen2021_spillback; @han2024_field_spillover], whereas dual traffic control and feedback theory couple signal adjustments with online estimation and detector design [@huang2016_dualcontrol; @heydecker2004_feedback]. In statistics, separate literatures analyze selective labels [@lakkaraju2017_selective; @wei2021_selective_labels], holdout sets for safe model updating [@haidarwehbe2025_holdout], performative and stateful shifts [@perdomo2020_performative; @brown2022_stateful], adaptive selective coverage [@bao2025_cap] and delayed feedback (preprints [@elhalabi2026_preprint; @wang2026_preprint]), while ten-city routing-app switchbacks demonstrate why corridor evaluations must pair target segments with surrounding streets [@arora2026_nc]. What remains unmeasured is how withholding arterial protection to learn propagates across both observation cutoffs and competing approaches under a shared traffic clock.

We address this gap by linking field propagation archives to mapped corridor counterfactuals across Salt Lake City, Paris and Barcelona (Table 1). Field trajectories and municipal feeds quantify propagation timing and detector lags, while continuous-shift counterfactuals reveal three distinct city boundaries: Paris exits under a pre-specified class-balance rule; Barcelona exposes a sharp temporal–directional split in which critical cross-streets pay during observation while the affected arterial pays after observation ends; and Salt Lake City keeps negative-class coverage below 90% across all three counterfactual targets.

**Table 1 | Estimand, information clock, evaluation counterfactual and independent unit across evidence tiers.**

| Tier | Source / design | Target estimand | Info. clock / window | Eval. counterfactual | Continuity | Statistical unit ($n$) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Observational | NGSIM trajectories [@ngsim2017] | Rear-bumper growth & crossing | 0.1 s (Peachtree logs; Lankershim stop-to-move) | Observed cycles | Continuous 15 min | Sampled lane-cycles (148; 246; non-i.i.d.) |
| Observational | UDOT Signal 7181 [@samandar2023] | 5-s occ. $\\ge 0.60$; 5-model RMSE | 0.1 s / 10 s | Observed cycles | Continuous evenings | Signal cycles (5,471; day / day×app.) |
| Observational | California propagation (Fig. 2) [@gou2025_traffident] | Upstream drop / post-end shadow | 5 min from onset $t_0$ (5 months) | Matched pairs | Retrospective cohort | Matched pairs (67,249) |
| Observational | California forecasting (Fig. 3) [@gou2025_traffident] | Drop in $[t_0+10, t_0+2\\Delta)$ | $t_0+10$ min; 10–470 min var. window | Retrospective labels | Nov 2024 replay | Alerts (13,969; 13,940 obs.) |
| Observational | Paris Open Data | Upstream occ. / shadow proxy | 1 h | Matched pairs | Retrospective | Pairs (149; 62 day clusters) |
| Observational | Austin Open Data | Bluetooth avg.-speed drop proxy | 15 min | Matched pairs | Retrospective | Matched pairs (50) |
| Static sim. | 3-city pressure & BCN $2\\times 2$ | Full-demand excess delay | Known / $t_0+30,70$ s | Paired fixed timing | Independent event | Seeds (20–30 / cell; 2,400 runs) |
| Static replay | 3-city same-clock & IPW MC | $\\rho_{{\\mathrm{{crit}}}}$ / local contact; delay | $t_0+60$ s | Offline $Y_i(\\bar{{0}})$ | Independent event | Events (200; 100; 100; 1 path) |
| Developmental | Live 110-min shifts (capped) | Local $\\le 25$ m / $\\rho \\ge 0.45$ | $t_0+60$ s | Realized & $Y_i(\\bar{{0}})$ | Traffic in shift; cal. across 8 | Adaptive histories (6) |
| Pre-specified | Continuous 90-min shifts | Connected queue $\\le 25$ m | $t_0+60$ s | Pure $Y_i(\\bar{{0}}), \\pi_0, \\pi_{{>i}}$ | Traffic in shift; cal. across 4 | Adaptive histories (20) |
| Context | 40-city OpenStreetMap cores | Static arterial spacing | Static map | Descriptive only | None | Cities (40; 14,204 links) |

## Results

### Post-reopening queue extension and matched-inflow kinematics

Under kinematic-wave traffic flow [@lighthill1955; @richards1956; @newell1993; @liu2009; @wu2011; @han2015] with a triangular fundamental diagram and complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ from initial queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 1a), inflow $(q_{{\\mathrm{{in}}}}, k_{{\\mathrm{{in}}}})$ grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. Reopening at $t_c = t_0 + \\Delta$ emits a release wave ($w > s$) overtaking the tail at [@taylor2017]

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

With reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, upstream contact starts strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff both $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ gives $x^* < L$ without arrival). Across an intervening signal with effective green ratio $\\gamma \\in (0, 1)$, average-service slope $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$; under green-scaled demand ($q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$, whereas partial closure ($q_{{\\mathrm{{res}}}} > 0$) can reverse that ordering. Twenty-nine finite algebraic identities supporting these bounds and our policy decompositions were checked in Lean 4 (not network-level physical laws; Supplementary Table S1).

Sub-second field trajectories [@ngsim2017] show post-release sub-link growth (post-release peak minus full pre-release maximum; Methods) under two separate clocks (Fig. 1b; Table S6). On **Peachtree** (official FHWA logs, $n = 148$), **111** cycles shorten ($<0$ m), **2** stay unchanged and **35** grow (median **$-0.84$ m**, range $-23.31$ to $+44.72$ m, five shrinkages $<-12.5$ m); tie-break lengths give **18** cycles $\\ge 10$ m, and double-precision checks across 542 length-ambiguous entities (zero gate crossings) enclose counts in **$[{cm12['ge_5m_outward_bound'][0]}, {cm12['ge_5m_outward_bound'][1]}]$** ($\\ge 5$ m) and **$[{cm12['ge_10m_outward_bound'][0]}, {cm12['ge_10m_outward_bound'][1]}]$** ($\\ge 10$ m) on 147 common cycles, and **$[{un12['ge_5m_outward_bound'][0]}, {un12['ge_5m_outward_bound'][1]}]$** / **$[{un12['ge_10m_outward_bound'][0]}, {un12['ge_10m_outward_bound'][1]}]$** on the 148-cycle union ($\\le {un12['max_growth_ub_outward_m']:.2f}$ m; **0/148** strict post-green first crossings). On **Lankershim** ($n = 246$; stop-to-move release without executed logs, exported in Source Data), **12/246** grew $\\ge 10$ m, **20/246** crossed pre-release, **16/246** post-release and **0/246** first post-release.

At UDOT Signal 7181 (5,471 weekday evening cycles) [@smaglik2007; @samandar2023], **202/464 (43.5% of crossings; 3.69% of cycles)** advance-detector crossings (5-s occ. $\\ge 0.60$) arrived strictly post-green (median $+19.0$ s; Fig. 1c). Exact capacities give 0/5,471 routine wedge cycles; under a two-lane contrast (691 wedge vs 4,776 subcritical), day-by-approach within-cluster weighted differences drop to $+2.67$ pp ($P = 0.067$, all) and $+0.75$ pp ($P = 0.409$, post-green), distinct from pooled risk differences ($+5.53$ $[+3.22, +7.96]$ and $+2.07$ $[+0.50, +3.73]$ pp). Under matched CTM inflow (Fig. 1d), May 21–31 10-s stop-zone RMSE falls from 0.657 (4-h) and 0.654 (108-s) to 0.500 (point-queue), 0.459 (Newell LTM) and **0.448** (Godunov CTM, $-31.8\\%$, $r = 0.634$) [@daganzo1994; @daganzo1995; @yperman2007; @gentile2010]; whole-link mapping reverses the top two (LTM **0.5598** vs CTM **0.5662**; Note 4).

![Fig1](figures_v20/Fig1.pdf)
**Figure 1 | Two-front kinematics, complete trajectory bounds and matched-inflow conservation.** **a**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and average-service secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$. **b**, Peak Peachtree rear-bumper trace (0.5-s display of 0.1-s trajectory under official FHWA signal logs; $+44.7$ m, top) and full 148/148 Peachtree distribution (111 shorten, 2 flat, 35 grow; median $-0.84$ m; range $-23.31$ to $+44.72$ m) with outward-rounded bounds plus exported Lankershim stop-to-move counts (bottom). **c**, UDOT Signal 7181 arrival share (top) and separated within-cluster weighted (bars, permutation $P$) versus pooled risk-difference (diamonds, 95% cluster-bootstrap CI) contrasts (bottom). **d**, Five-model 10-s stop-zone RMSE under matched CTM inflow.

### Empirical phase structure and first-hit window reversal

Across five California freeway months (72,348 mother incidents; 67,249 matched pairs; 5-min loops from onset $t_0$) [@skabardonis2003; @knoop2008; @gou2025_traffident], upstream speed drops occur 2.39–2.77 times as often as in matched comparisons (Fig. 2a–c). Broad post-end shadow rises **1.68–1.98-fold** from exact monthly integer counts (November 2024: **628/321 = 1.96×**), while unconditional wedge crude rate ratios span **1.88–4.67** (November 2024: **30/597** vs **10/580**, crude ratio **2.91**; conditional share flips sign, Fig. 2b). Figure 2a displays the cropped region $\\Phi \\le 2.2, s/w \\le 0.85$ ($n \\ge 15$/group): incident and comparison cohorts bin separately into **23,976** incident events (**35.65%**) and **23,112** comparison windows (**34.37%**) in $\\Phi \\in [3, 100)$ (67,228 / 67,233 inside grid bounds), with upstream unrounded ratios on all 26 positive-control cells (e.g. **2.910**) and `NA` on five zero-control bins in $\\Phi < 1.0$.

Coarser city feeds show attenuation and a **first-hit reversal under different observation windows** (Fig. 2c; Table S2b). In Paris 1-h loops ($n = 149$ pairs, 62 day clusters), overall upstream congestion rises from 24.16% (36/149) to 38.26% (57/149; McNemar $P = 0.0025$; clustered $+4.79$ to $+23.45$ pp), broad shadow stays flat (20.13% vs 18.12%, $P = 0.74$), and narrow post-end shadow reverses—**6.04% (9/149) vs 14.77% (22/149)** ($-8.72$ pp, $[-15.48, -1.46]$, discordant **7 vs 20**, $P = 0.0192$). Four mutually exclusive temporal states explain why: closures trigger congestion *during* closure on **48/149** pairs (**27** during-only, **21** both, vs **9** and **5** on comparisons), leaving fewer pairs un-hit before reopening to record a *first* post-end hit (**9** vs **22**; **92** vs **113** neither). Austin 15-min Bluetooth speeds ($n = 50$ pairs) show no shift (18.0% vs 20.0%, $P = 1.0$).

![Fig2](figures_v20/Fig2.pdf)
**Figure 2 | Empirical phase diagram and grain-separated cross-city contrasts.** **a**, Cropped five-month California 5-min shadow proxy display ($\\Phi \\le 2.2, s/w \\le 0.85, n \\ge 15$/group; 35.65% of incident events and 34.37% of comparison windows lie in $\\Phi \\ge 3$; upstream unrounded ratios on 26 positive-control cells and `NA` on five zero-control cells in Source Data). **b**, Monthly unconditional wedge crude ratios (left; Nov 2024: 30/597 vs 10/580, 2.91×) and conditional post-end share (right). **c**, Grain-separated matched contrasts: California 5-min speed drops including exact integer Nov 2024 broad shadow (628/321, 1.96×; left), Paris 1-h occupancy showing the first-hit narrow-shadow reversal ($-8.72$ pp; middle) and Austin 15-min Bluetooth speed drops ($n = 50$; right).

### Loop thresholding, retrospective replay and four-regime break-even precision

Virtual 6-m midpoint loops on NGSIM trajectories separate bin washout from matched-duration errors under a 25% occupancy rule (Fig. 3a). At 10-s bins, false positives are 10.7% (Peachtree) and 18.4% (Lankershim), while matched-duration false negatives stay $<1\\%$ (0.0% vs 0.36% at 10 s; 0.0% vs 0.89% at 30 s; undefined vs 0.0% at 300 s). Against any physical arrival, widening bins from 0.1 s to 300 s drives washout false negatives from 1.0% to 68.2% (Peachtree) and 0.6% to 46.7% (Lankershim).

In California's held-out November 2024 replay (**13,969** alerts at $t_0 + 10$ min; variable window $[t_0 + 10, t_0 + 2\\Delta)$ spanning **10–470 min**; 13,940 observable, $M = 29$ censored; $M = 37, 44, 29$ across May, Oct, Nov 2024), exact $2^M$ bounds (Fig. 3b; Table S2) lift November AUROC from 0.5954 (geometry/clock) and 0.6143 (pre-flow) to **0.7484** ($[0.7451, 0.7495]$; ECE 0.0071 [@guo2017]) with live 5-min loops and 0.7583 adding catalog type (unverified arrival timestamp), below hindsight duration (0.7842) and severity (0.8516). Delayed Mondrian calibration [@vovk2005; @angelopoulos2023; @gibbs2021; @lei2021_conformal_ite] attains **89.99% marginal, 89.58% positive and 90.03% negative coverage** (Fig. 3c), vs 1.2%–12.8% unstratified positive coverage. Positive-only $\\{{1\\}}$ alerts fired on **12.38%** of all 13,969 alerts (**56.95%** abstention); among 1,727 observed positive-only alerts, **26.69%** were positive vs **8.95%** prevalence (1,248/13,940; Fig. 3d, top).

In Salt Lake City single-event analyses, **higher precision does not universally increase expected benefit, and selective triggering reverses pool-average thresholds** (Fig. 3d, bottom; Tables S5, S8). Writing $B(p) = (G+C)p - C$ separates four regimes across 40 cells (960 runs; Table S5): across 20 incident-free cells, 18 have lower thresholds ($p > \\mathrm{{PPV}}^*$) spanning **8.95%–53.40%** while 2 (0% frozen symmetric soft hold) have none. Across 20 short-blockage cells (120–180 s), 10 dominate for all $p \\ge 0$, 8 have lower thresholds (0.81%–6.72% plus **80.34%** at 20% 180 s, 48.8% draws $G > 0, C > 0$), and **2 invert** ($G < 0, C < 0$, 0% frozen symmetric soft hold: $p < 39.03\\%$ at 120 s, $p < 0.17\\%$ at 180 s). Under selective triggering ($n = 200$; Table S8), exact per-acted benefit $B_A = p_A G_A - (1 - p_A) C_A$ departs sharply from pool averages: on 0% fixed hold ($\\mathrm{{PPV}}^* = 58.8\\%$), reference alerting ($p_A = 74.4\\%$) predicts **${ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f}$ veh-h** yet realizes **$B_A = {ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$** (gap **{ba_fh_ref['selection_gap_per_acted_vehh']:+.2f}**); directional soft hold matches pool averages under reference alerting (**{ba_ref['B_A_saved_per_acted_vehh']:+.2f}** vs {ba_ref['B_naive_pool_per_acted_vehh']:+.2f}), whereas under censoring the pooled estimate **overstated savings by 33.43 veh-h per action** ($+52.30$ predicted vs $+18.86$ realized, while corridor delay still fell $-6.32$ veh-h/event).

![Fig3](figures_v20/Fig3.pdf)
**Figure 3 | Loop thresholding, retrospective replay and selection-driven benefit reversal.** **a**, Physical 6-m loop occupancy-rule false-positive rate versus washout false-negative rate (top) and UDOT sub-cycle correlation (bottom). **b**, California fixed-clock ($t_0+10$ min, variable 10–470 min window) gradient-boosted AUROC with exact worst-case bounds across $2^M$ missing-label completions ($M = 37, 44, 29$). **c**, Daily coverage and abstention under delayed Mondrian calibration. **d**, California positive-only $\\{{1\\}}$ PPV frontier against the 8.95% prevalence (top) and Salt Lake City exact trigger-conditional benefit $B_A$ versus pool averages, highlighting the 0%-bypass fixed-hold sign reversal (bottom).

### Corridor geometry, movement-level pressure and demand–protocol factorization

Across three mapped SUMO corridors [@sumo2018; @papageorgiou2003; @kouvelas2017; @geroliminis2013] (Fig. 4a, 5-seed mean fixed-timing vehicle storage fraction over $[t_0+180, t_c+300)$ s)—SLC 700 East (402.1 m, 1,396.5 veh h$^{{-1}}$), Paris Boulevard Saint-Germain (201.9 m; adjacent 86–140 m; 869.8 veh h$^{{-1}}$) and Barcelona Carrer de València (151.1 m; 1,350 and daily-scaled 1,874.9 veh h$^{{-1}}$; synthetic cross-streets)—signed Varaiya max-pressure [@varaiya2013] and Grégoire backpressure [@gregoire2015] separate corridor response sharply (Fig. 4b; 35 evaluated cells). On Paris, {paris_press_txt}, alongside frozen symmetric soft hold ($+3.75\\%$ at 0% [spans zero], $+5.71\\%$ at 20%) and fixed hold ($+1.39\\%$ at 20% [spans zero]). On Barcelona (1,350 veh h$^{{-1}}$, 360 s), Grégoire adds $+9.59\\%$–$+10.21\\%$; frozen symmetric soft hold adds **$+6.64\\%$** ($[+5.02\\%, +8.17\\%]$) at 0% and **$+0.93\\%$** ($[-0.25\\%, +2.35\\%]$) at 20%; fixed hold adds **$+0.74\\%$** ($[+0.08\\%, +1.44\\%]$) at 20%; and post-hoc no-hold yields **$-0.73\\%$** ($[-1.20\\%, -0.21\\%]$) at 20%. On SLC 0%, all plotted symmetric 360-s CIs span zero—frozen symmetric soft hold averages **$+13.95\\%$** ($n = 30$; paired 20-seed $+19.06\\%$) vs calibrated directional soft hold (**$-23.9\\%$ / $-45.88$ veh-h**, $n = 20$), Varaiya ($-8.78\\%$), Grégoire ($-8.84\\%$) and fixed hold ($-28.83\\%$); directional incident-aware pressure gives **$+49.53\\%$** ($[+5.92\\%, +109.66\\%]$, Varaiya) and **$-5.30\\%$** ($[-36.90\\%, +39.75\\%]$, Grégoire), while 20% fixed hold is strictly negative (**$-38.62\\%$**, $[-54.67\\%, -14.56\\%]$).

In Barcelona, **demand and the timing–exit bundle interact strongly** (800-run $2 \\times 2$ factorial, 360-s 4-lane closure; Fig. 4c; Table S4). Raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ shifts Soft hold by $+{c2f0['SA_WH']['pure_demand_under_P_old_vehh']:.2f}$ veh-h under fixed exit (68/12 s, $t_0+30$ s) versus $-14.01$ veh-h under state exit (52/28 s, $t_0+70$ s, cap $t_0+660$ s)—a demand $\\times$ bundle interaction of **$-53.32$ veh-h** (and **$-39.85$ veh-h** for Fixed hold). Switching to state exit at 1,874.9 shifts Fixed hold by **{c2f0['FixedHold']['pure_protocol_under_d1875_vehh']:+.2f}** and Soft hold by **{c2f0['SA_WH']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** (vs $-16.27$ at 1,350; reaching **{_c2p('d1875_P_new_b0','FixedHold')}** and **{_c2p('d1875_P_new_b0','SA_WH')}** vs baseline, with **20/20** cap exits specifically for Soft hold). Across 2–4-lane closures ($n = 100$; Fig. 4d; Table S11), soft-hold savings concentrate in partial closures—**{bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (2L) and **{bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (3L) at 0% ({bl2['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% / {bl2['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% at 20%)—while 4-lane closures span zero (**{bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%**, {fci(bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_ci95'])}) and no-hold harms all six strata (**$+5.40\\%$–$+12.99\\%$**). Across the complete Salt Lake City $2 \\times 2$ directional soft-hold matrix ($n = 200$; Fig. 4e; Table S9), simultaneously strictly negative approach classes number **{sim_b0_ref['n_simultaneous_strictly_neg']}/{sim_b0_ref['n_classes']}** (0% Ref. $\\{{1\\}}$), **{sim_b0_alw['n_simultaneous_strictly_neg']}/{sim_b0_alw['n_classes']}** (0% Always), **{sim_b20_ref['n_simultaneous_strictly_neg']}/{sim_b20_ref['n_classes']}** (20% Ref. $\\{{1\\}}$, where bypass diverted shifts $+0.0369$ $[-0.1771, +0.2508]$ veh-h) and **{sim_b20_alw['n_simultaneous_strictly_neg']}/{sim_b20_alw['n_classes']}** (20% Always); by contrast, 0% fixed-hold Ref. $\\{{1\\}}$ raises downstream cross-street delay by $+1.0489$ $[+0.0640, +2.0337]$ veh-h.

Across 40 global $4 \\times 4$ km OpenStreetMap cores [@daganzo2007; @loder2019; @boeing2025] (Supplementary Fig. S1; Table S19; 132,590 arterial segments, 78.38% one-way), legal one-way routing yields **14,204** signal links across **40/40** cities (median **162.1 m**; ${bdir[0]}/{bdir[1]}/{bdir[2]}$ in $<140$ / $140\\text{{–}}260$ / $\\ge 260$ m), situating our three corridors geometrically (degree-2 simplification: 902 vs 911 components; Note 6).

![Fig4](figures_v20/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and approach delay.** **a**, Five-seed mean simulated vehicle storage fraction under fixed timing over $[t_0+180, t_c+300)$ s (all 174 positive-mean monitored edges mapped; grey streets denote zero-mean or unmonitored edges; saturates $\\ge 0.65$). **b**, Signed Varaiya and capacity-aware Grégoire benchmarks (Paris* denotes the fixed Rue Danton movement classification, Table S4b; $n = 20$ seeds) versus frozen symmetric soft-hold, fixed-hold and post-hoc no-hold (Barcelona 1,350 at 20%) arms (95% paired bootstrap CI; blanks not run). **c**, Barcelona $2 \\times 2$ demand $\\times$ protocol-bundle factorial (0%-bypass slice, 400 of 800 runs). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures by blocked-lane count ($n = 100$). **e**, Complete Salt Lake City $2 \\times 2$ directional soft-hold approach matrix ($n = 200$; thick: marginal, thin: simultaneous max-$|t|$ 95% CIs).

### Connected queue endpoints and counterfactual feedback targets

Endpoint definitions separate **local slow-vehicle contact** from **connected queue extension** ($y_{{\\mathrm{{chain}},25}}$, downstream-seeded $\\le 25$ m, $\\le 15$-m gaps on $E_{{\\mathrm{{crit}}}}$ in $(t_0+60, t_0+1200]$ s; Fig. 5a; Table S7a), neither of which alone proves **upstream intersection blocking**. The two diverge on **79/200** SLC baseline episodes (142 vs 63; AUROC **{ca_slc['cal_auroc']:.4f}**) and **7/200** Barcelona episodes (184 vs 177; AUROC **{ca_bcn['cal_auroc']:.4f}**, $n_0 = 11$). Legal end-to-end through tracks (excluding Paris's curb drop lane) preserve identical 1-s hits (**{slc_ct['y_v15_strict_through_ext_25m']}/200** SLC, **{bcn_ct['y_v15_strict_through_ext_25m']}/200** Barcelona, **{par_ct['y_v15_strict_through_ext_25m']}/200** Paris; {par_dead_chg} dead-end shifts); adding junction internal links keeps 1-s counts identical (**63/177/199**) while shifting 5-s sustained counts (pooled **61→61**, **174→174**, **199→194**; through **{slc_ct['y_v15_strict_through_ext_sust5s']}→{slc_ct['y_v15_phys_int_through_sust5s']}**, **174→174**, **199→194**). SLC's {slc_tm['total']} positives without blocked-link slow traffic first hit {slc_clr_clause}. Paris hits **199/200 (99.5%)** and exits dynamic testing. Across four sensing tiers (720 runs; Table S7b), adding blocked-lane count to 6-m loops lifts SLC sustained-contact AUROC (**{slc_lpn_s5:.4f}** vs {slc_loop_s5:.4f}; full-link **{slc_full_s5:.4f}**); Barcelona entry occupancy gives **{bcn_lpn_r50:.4f}** (loops+lanes) and **{bcn_full_r50:.4f}** (full-link+lanes; loops {bcn_loop_r50:.4f}) across 6 test negatives (unranked); Paris separates single-class targets (240/240, 239/240) from entry occupancy (4/240, unfitted).

In static SLC replays ($n = 200$; Table S8), always metering differs from reference alerting by {pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f} veh-h/event ({fci(pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}) at 0% and saves **{pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f}** ({fci(pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}) more at 20%. Action censoring cuts negative coverage from 92.1% to 81.4%; at the **same nominal $q = 20\\%$** (1,000 Monte Carlo draws; Table S10), unweighted probing vs Horvitz–Thompson IPW ($w = 1/q$) [@horvitz1952] yields **83.3% vs 90.1%** negative coverage, **90.0% vs 88.5%** surge positive coverage and **25.2% vs 17.5%** actuation. On developmental 110-min shifts ($n = 6$; Table S12), $t_5$ CIs for Paris adaptive delay ($+39.4$), SLC 20% prior-calibrated ({d_slc2_pri['diff_mean']:+.1f}) and BCN IPW-15% minus censored ({d_bcn_dp['diff_mean']:+.2f}, $P = 0.156$) span zero, while Paris showed **26.7%** unmetered mismatch (**85.1%** unweighted, **46.2%** IPW vs **42.9%** baseline negative coverage; Fig. 5c).

In the pre-specified continuous-shift study (1,680 shifts, $n = 20$ histories/stratum; Table S14), common-prefix replay evaluates all **2,880/2,880** arm-events against external $Y_i(\\bar{{0}})$, fixed-holdout $\\pi_0$ and live-continuation $\\pi_{{>i}}$ targets [@murphy2003_dtr] (Fig. 5b–c; Tables S13, S15). Across all three targets, SLC probe-weighted negative coverage stays **67.0%–73.0%**: 0% **{_p1(h_s0_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi_cont']['neg_all'])}** (exact $P = {p_s0_ext:.4f}, {p_s0_pi0:.4f}, {p_s0_cnt:.4f}$ vs censored); 20% **{_p1(h_s2_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi_cont']['neg_all'])}** (**{sw_s2_pi0['traj_mean_1dec_pp']:+.1f}** {fci(sw_s2_pi0['traj_t_ci95_1dec_pp'], 1)} pp over censored under $\\pi_0$, $P = {sw_s2_pi0['exact_sign_flip_detail']['exact_sign_flip_p']:.4f}$; external $P = {sw_s2_ext['exact_sign_flip_detail']['exact_sign_flip_p']:.4f}$). Barcelona has 3–6 negatives/320 across 2–3 histories (100% covered). All-event continuation-vs-fixed interference is **21/320** (SLC 0%), **15/320** (SLC 20%) and **1/320** (Barcelona), whereas disagreement on **actually probed events** vs $\\pi_0$ is **1/33**, **0/26** and **0/44** (Barcelona: 44/208 = 21.15% realized probe rate, all 44 positive). Augmentation slightly lifts SLC $\\pi_0$ negative coverage over capping ({_p1(h_s0_cap['world_homogeneous_pi0']['neg_all'])} $\\to$ {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])}; {_p1(h_s2_cap['world_homogeneous_pi0']['neg_all'])} $\\to$ {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])}).

![Fig5](figures_v20/Fig5.pdf)
**Figure 5 | Connected queue geometry, coverage step-down and single-target counterfactuals.** **a**, Top: single-seed gap rule ($[1, 6]$ vs $[24, 29]$ m cut by 18-m gap) and Paris legal through connections (curb drop lane excluded). Bottom: four endpoint tiers ($n = 600$ baseline episodes; Paris* stopped under the class-balance rule) comparing local contact, external pooled chain, legal through-lane and internal-link-inclusive 1-s counts (5-s sustained counts in Table S7a and Source Data). **b**, Order-dependent negative-coverage step-down separating state-restore differences from target unification with exact fractions. **c**, Left: three single-target all-event worlds ($n = 20$; annotations show $\\pi_0 - \\bar{{0}}$ in pp). Right (dashed frame): developmental Paris 0% ($n = 6$, $\\rho \\ge 0.45$).

### Delayed learning costs across time and competing approaches

In Barcelona continuous-shift counterfactuals, **withholding arterial metering on one in five positive-only alerts incurs large cross-window and cross-approach delay costs** (Fig. 6a–d; Tables S16–S17). Relative to censored adaptation ($n = 20$ histories), 20% probing adds **${bcn_tot:+.2f}$ veh-h/shift** ({fci(tbc['total_diff']['t_ci95'], 2)} $t_{{19}}$ CI; Wilcoxon $P = {fmt_p_inline(tbc['total_diff']['wilcoxon_p'])}$; 17 positive, 2 negative, 1 zero; leave-one-out $+12.53$ to $+15.92$). Under this **primary comparator (probe-weighted minus censored)**, $+13.96$ veh-h/shift partitions identically across all four movement classes into **${bcn_ma_ic['diff_mean_vehh']:+.2f}$** (sim. {fci(bcn_ma_ic['simultaneous_max_t_ci95_vehh'], 2)}, raw $P = 0.0028$, Holm $P = 0.0085$) on the **affected arterial**, **${bcn_cc_ic['diff_mean_vehh']:+.2f}$** (sim. {fci(bcn_cc_ic['simultaneous_max_t_ci95_vehh'], 2)}, raw $P = 1.64 \\times 10^{{-4}}$, Holm $P = 0.0007$) on the **critical cross-street**, **${bcn_up_ic['diff_mean_vehh']:+.2f}$** (sim. {fci(bcn_up_ic['simultaneous_max_t_ci95_vehh'], 2)}, raw $P = 0.0602$, Holm $P = 0.1204$) on the **upstream cross-street**, and **${bcn_dn_ic['diff_mean_vehh']:+.4f}$** (sim. {fci(bcn_dn_ic['simultaneous_max_t_ci95_vehh'], 4)}, raw $P = 1.0000$, Holm $P = 1.0000$) on the **downstream cross-street** (sum $13.9583$; Fig. 6d). Separately on fixed-history replays, all 44 realized probes (44/208 = 21.15% of alerts) were positive and matched fixed-holdout $\\pi_0$ (**0/44** flips; 316/320 under $\\pi_0$ vs 315/320 under $\\pi_{{>i}}$). Symmetric Shapley allocation [@shapley1953_value] ($P = {tb['n_P_slots']}$, $E = {tb['n_E_slots']}$) assigns **${bcn_sh_p:+.2f}$** ({fci(tbc['shapley_probe']['t_ci95'], 2)}) to probes and **${bcn_sh_e:+.2f}$** to other differences (forward **${bcn_fwd_e:+.2f}$**); SLC $t_{{19}}$ CIs span zero (0% **${ts0c['total_diff']['mean']:+.2f}$**, 20% **${ts2c['total_diff']['mean']:+.2f}$**).

Cross-tabulating **time window against approach** via successive differences of cumulative delay $J(h; a)$ (scheduled departure time, truncated at $H = 5,400$ s) exposes the unifying mechanism (Fig. 6b; Table S16b–d). Single-probe perturbations sum to **${bcn_in_j:+.2f}$ veh-h** in $(t_1, t_2]$ and **${bcn_po_j:+.2f}$** in $(t_2, 5400]$ (**${bcn_sp_sum:+.2f}$** total; multi-probe **${bcn_mu_tot:+.2f}$** [$P = {fmt_p_inline(tbc['multi_jpos_total']['wilcoxon_p'])}$] plus forward other **${bcn_fwd_e:+.2f}$** equals **${bcn_tot:+.2f}$**; action, time and approach views are orthogonal, not additive). Crucially, **the affected arterial and critical cross-street pay on opposite sides of $t_2$**: during $(t_1, t_2]$, the **affected arterial** registers near-zero extra delay (**${sp_in['main_affected']['mean']:+.3f}$** {fci(sp_in['main_affected']['t_ci95'], 3)}, $P = 0.89$) while the **critical cross-street** already incurs **${sp_in['crit_cross']['mean']:+.3f}$** ({fci(sp_in['crit_cross']['t_ci95'], 3)}, $P = 7.2 \\times 10^{{-5}}$); after $t_2$, delay surges on the **affected arterial** (**${sp_po['main_affected']['mean']:+.3f}$**, {fci(sp_po['main_affected']['t_ci95'], 3)}, $P = 0.0020$) alongside **critical cross** (**${sp_po['crit_cross']['mean']:+.3f}$**, $P = 0.0046$) and **upstream cross** (**${sp_po['upstream_cross']['mean']:+.3f}$**, spanning zero; downstream $+0.0004/+0.0008$). Exploratorily across unequal windows, post-window exceeds in-window delay by **${pvi_bcn['post_minus_in_mean']:+.2f}$ veh-h/shift** ({fci(pvi_bcn['formula_t19_ci95'], 2)}), and **trips scheduled to start after the observation window** ($t_{{\\mathrm{{dep}},i}} > t_2$, including unentered vehicles) bear **${bcn_coh_post:+.2f}$ veh-h** (**{coh_d['pct_of_single_probe_full_shift_11_37']:.1f}%** of $+11.37$). Over 60–90 min, probing sustains higher halted queues on critical cross ($+3.13$ veh), upstream arterial ($+1.98$) and upstream cross ($+1.41$) plus system-wide unentered ($+4.18$) and running ($+13.39$) vehicles (60/60 bins on critical cross, unentered and running).

Relative to **fixed timing** ($n = 20$; Fig. 6c; Table 2; Table S14), Barcelona always metering and ex-ante ($C_{{\\mathrm{{cal}}}} = -5.30$, 100% acted) save **$-93.16$ veh-h/shift ($-14.52\\%$, $P = 2 \\times 10^{{-6}}$, 20/20)**, censored saves **$-56.35$**, and probing saves **$-42.40$**—so under *former minus latter*, probing **adds ${bcn_probe_minus_alw_mean:+.2f}$ veh-h/shift** ({fci(bcn_probe_minus_alw_ci, 2)}) vs **always metering** (Fig. 6d: affected $+22.29$, critical cross $+22.74$, upstream cross **${bcn_up_ia['diff_mean_vehh']:+.2f}$** [sim. {fci(bcn_up_ia['simultaneous_max_t_ci95_vehh'], 2)}], downstream $+0.0003$). Against fixed timing, selective Barcelona arms add strictly positive simultaneous delay on **upstream cross-streets** (**${bcn_up_cen['diff_mean_vehh']:+.2f}$** censored, **${bcn_up_ipw['diff_mean_vehh']:+.2f}$** probing vs **${bcn_up_alw['diff_mean_vehh']:+.2f}$** always), while SLC 0% selective arms achieve **5/5** negative classes (always 3/5), dropping to **0/6** at 20%. On SLC 0%, always metering saved **$-233.77$** vs ex-ante **$-225.09$** (Always $-$ Ex-ante: {s0_alw_ex['diff_mean']:+.2f}, $P = 0.938$). On SLC 20%—reusing the 0% model ({sh_flp}/100 flips; AUROC {sh_b0['auroc']:.4f} $\\to$ {sh_b2['auroc']:.4f}; Table S18)—single-event $C_{{\\mathrm{{cal}}}}$ jumped 22-fold ($+1.09 \\to +23.79$ veh-h; 35-fold above $+0.67$ median) while $G_{{\\mathrm{{cal}}}}$ fell ($+53.61 \\to +35.04$), lifting the threshold from 0.020 to 0.404 (swapping $C$ alone gives {p_sw_c:.4f} vs {p_sw_g:.4f} for $G$). Withholding 46.9%, always metering averaged **$-119.36$ veh-h** vs ex-ante **$+61.50$** (Always $-$ Ex-ante: **$-180.86$**, $[-313.58, -48.14]$, $P = 0.0042$).

![Fig6](figures_v20/Fig6.pdf)
**Figure 6 | Probing cost allocation, time-by-approach mechanism, shift outcomes and paired approach incidence.** **a**, Two-factor Shapley allocation ($\\phi_P$ probe overrides, $\\phi_E$ other differences, $I_{{PE}}$ interaction; $H = 5,400$ s, $n = 20$ histories, $t_{{19}}$ 95% CI; comparator: censored adaptation) for Barcelona 0% (left; 44/44 positive probes, 0/44 flips vs $\\pi_0$) and Salt Lake City (right). **b**, Top: Barcelona 0% single-probe time $\\times$ approach cross-decomposition ($t_{{19}}$ 95% CIs) showing near-zero in-window delay on the affected arterial ($+0.01$) alongside immediate critical cross-street delay ($+1.30$), followed by post-window surges ($+5.11$ affected, $+2.74$ critical cross; sum $+1.51 + +9.86 = +11.37$; exploratory post minus in $+8.35$ $[+2.87, +13.83]$). Bottom: 60-s cumulative excess delay $\\Delta J(h)$ (total $+13.96$ = single $+11.37$ + multi-probe $+3.08$ + other $-0.49$). **c**, Full-policy shift delay changes vs fixed timing ($n = 20$, $t_{{19}}$ 95% CI). **d**, Zero-centered direct paired approach contrasts on Barcelona 0% (simultaneous max-$|t|$ 95% CIs) comparing Probe − Censored (primary, 4-class sum $+13.96$) and Probe − Always meter (secondary, 4-class sum $+50.76$).

**Table 2 | Policy trade-offs across evaluated scenarios and comparison regimes (delay differences in veh-h/shift for shifts and veh-h/event for static replays unless marked %).**

| Scenario & regime | Eval. unit ($n$) | Always meter | Selective / ex-ante arm | Direct paired contrast | Key trade-off / unfavorable outcome |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay ($\\rho \\ge 0.45$) | Events ($100$) | $+3.43\\%$ | Ref. $\\{{1\\}}$ $+1.57$ veh-h | Fixed timing lower | Metering $+0.5$–$+3.4\\%$; fixed-fix pressure $+1.6\\%$ (spans 0) to $+10.3\\%$ (Table S4b) |
| Paris 0% dev. shifts ($\\rho \\ge 0.45$) | Histories ($6$) | $+2.30\\%$ ($t_5$ spans 0) | IPW-15% $+3.95\\%$ ($t_5$ spans 0) | Unmetered mismatch 26.7% | Realized neg. cov. 85.1% vs base 42.9% |
| BCN 1,350 fixed 360-s | Seeds ($20$) | Fixed $+0.74\\%$ (20%); Soft $+0.93\\%$ (20%), $+6.64\\%$ (0%) | Post-hoc no-hold $-0.73\\%$ (20%) | Demand $\\times$ bundle $-53.32$ | Fixed/soft hold $>0$; Grégoire $+9.6$–$+10.2\\%$ |
| BCN 1,875 static ($n=100$) | Events ($100$) | Soft hold $-6.39\\%$ | 2L $-10.2\\%$; 3L $-8.8\\%$ | 4L $-2.88\\%$ (spans 0) | No-hold $+5.4$–$+13.0\\%$; cap 37–46% |
| BCN 1,875 pre-spec. shifts | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | Ex-ante $-14.52\\%$; Probe $-6.61\\%$ | Probe−Cens. $+13.96$ ($+5.74/+5.19/+3.03/+0.0004$) | Main $+0.01\\to +5.11$, cross $+1.30\\to +2.74$; $+50.76$ vs Alw. |
| SLC 0% static replay | Events ($200$, 1 path) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | Alw.−Ref. $-3.25$ (spans 0) | Fixed hold $B_A$ flips ($+5.31 \\to -29.54$) |
| SLC 0% pre-spec. shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | Ex-ante $-21.86\\%$; Probe $-15.01\\%$ | Alw.−Ex. $-8.68$ ($P=0.94$) | 5/5 app. $<0$ (sel.); $\\pi_0$ neg. cov. {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} |
| SLC 20% static replay | Events ($200$, 1 path) | $-22.63\\%$ ($-39.14$) | Ref. $\\{{1\\}}$ $-8.34\\%$ ($-14.42$) | Alw.−Ref. $-24.72$ ($<0$) | Incident-free $\\mathrm{{PPV}}^*$ to 53.4%; 180 s 80.34% |
| SLC 20% pre-spec. shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | Ex-ante $+6.85\\%$; Probe $+2.69\\%$ | Alw.−Ex. $-180.86$ ($P=0.004$) | 0/6 app. $<0$; right-tail $C_{{\\mathrm{{cal}}}}$ ($+23.79$ vs $+0.67$) |

## Discussion

### Why short observation windows hide who pays to learn

Evaluating holdout learning only while the outcome label matures systematically misses its main arterial burden. Spillback controllers mitigate overflow [@noaeen2021_spillback; @han2024_field_spillover], dual traffic control couples signals with estimation [@huang2016_dualcontrol], feedback theory separates stimulus from objectives [@heydecker2004_feedback], and holdout-set, selective-label or switchback frameworks weigh exploration against utility [@lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @bojinov2023_switchback]. On Barcelona, the temporal–directional split explains why a short evaluation window misleads operators: during $(t_1, t_2]$, the affected arterial shows near-zero extra delay ($+0.006$ veh-h/shift) while the critical cross-street is already losing ($+1.304$); only after $t_2$ does residual queue carryover hit later departures on the affected arterial ($+5.111$) and critical cross-street ($+2.744$), producing $+13.96$ veh-h/shift across the full shift even though all 44 probes were positive and matched fixed-holdout replay.

### Four-step operational evaluation protocol

What transfers across urban corridors is a **four-step evaluation protocol**, not fixed green splits: before withholding protection to learn, agencies should (i) anchor queue endpoints on legal through-lanes and specify what field sensor confirms the label and when (withholding control does not automatically supply a queue-tail sensor); (ii) separate external, fixed-holdout ($\\pi_0$) and live-continuation ($\\pi_{{>i}}$) targets [@murphy2003_dtr]; (iii) track scheduled-departure excess delay past the observation cutoff under one common definition; and (iv) audit every approach under explicit comparators [@arora2026_nc]. Against fixed timing, Barcelona metering still saved $-42.40$ to $-93.16$ veh-h/shift while shifting $+3.86$–$+6.89$ onto upstream cross-streets under selective triggering ($+5.73$ above always metering).

### When classifier precision fails as a metering rule

Evaluating $B(p) = (G+C)p - C$ at both endpoints shows why higher classifier precision cannot universally govern signal intervention: when $G < 0$ and $C < 0$, higher precision algebraically lowers expected benefit ($p < 39.03\\%$ at 120 s), selective triggering reverses pool-average thresholds ($+5.31$ vs $-29.54$ veh-h on SLC 0% fixed hold) and overstates censored savings ($+52.30$ vs $+18.86$), and skewed false-positive costs ($+23.79$ mean vs $+0.67$ median on SLC 20%) inflate break-even thresholds. Standard augmentation slightly lifts SLC $\\pi_0$ negative coverage over capping ($66.0\\% \\to 67.1\\%$; $69.3\\% \\to 71.4\\%$), yet coverage stays below 90% under carryover.

### Evidence scope

Empirical archives verify propagation components and retrospective detection rather than an in-road control loop: California uses 5-min loops with variable 10–470 min $[t_0+10, t_0+2\\Delta)$ follow-up and archive-derived ends; trajectories separate Peachtree official logs (0/148 first crossings) from Lankershim stop-to-move release (0/246); UDOT tracks advance-detector lags; Paris shows a 1-h first-hit reversal ($-8.72$ pp); Austin has $n = 50$ pairs. Policy contrasts are SUMO counterfactuals across three mapped corridors rather than randomized field switchbacks [@arora2026_nc] or field deployments [@han2024_field_spillover], assuming contemporaneous dispatch at $t_0+60$ s and simulator-confirmed labels when $A_i = 0$ (motorized demand omits pedestrians, transit and unmodeled diversion; 10 summed per-second colliding-vehicle steps [6 + 4] in static single-event runs, Table S20; Barcelona 1,874.9 scales daily counts via $K = 0.070$; SLC 20% reused the 0% model).

## Methods

### Two-front kinematic bounds and formal checks

Under a triangular fundamental diagram (free-flow speed $v_f$, backward release speed $w > s > 0$, jam density $k_b$, critical density $k_c$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L$ yields tail speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$ [@taylor2017], reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. The queue has not reached $L$ by reopening iff $\\Phi < 1$, and contacts $L$ strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff both $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ yields $x^* < L$ without arrival). Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$; when $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$. Twenty-nine finite integer- or rational-scaled algebraic identities—including the integer equivalence and numerical counterexample for Proposition 29, selection discrepancy, two-factor Shapley summation [@shapley1953_value], cumulative cutoff telescoping and paired window-contrast variance—were checked in Lean 4; formal checks verify finite algebraic identities only, not continuous-time PDEs, field traffic or control stability (Supplementary Table S1).

### Empirical archives and outward-rounded gate checks

**NGSIM trajectories.** Raw 0.1-s vehicle trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min session baselines (resolving 1,659 identifier collisions) and bridged across intra-intersection links. At each 0.1-s frame, slow vehicles ($v \\le 1.5$ m s$^{{-1}}$, front bumper $\\ge -3$ m) were chained upstream from the downstream-most lead vehicle within 45 m of the stop line across $\\le 15$-m gaps; cycle admission required $\\ge 6$ frames in $[-0.5, 0]$ s before release with tail $\\ge 10$ m (ordinary filter $[-5, L+40]$ m vs extension rear-bumper gate $[L-10, L+60]$ m); reported cycle growth is **post-release maximum tail minus full pre-release maximum tail**. **Peachtree** cycles ($n = 148$ union; post-release to next red) aligned directly to official FHWA signal logs; on 542 ambiguous-length entities, every 0.1-s frame was checked in double precision ($\\varepsilon = 10^{{-9}}$ m outward margin) against $[L-10, L+60]$ m before computing outward-rounded count enclosures (Table S6). For **Lankershim** ($n = 246$), our analysis did not use cycle-by-cycle executed signal logs and instead inferred release from stop-to-move transitions (sustained stop $\\ge 85\\%$ over 10 s to movement $\\ge 50\\%$ over 2 s, post-release to next stop or $\\le 45$ s). Virtual 6-m midpoint loops evaluated a 25% occupancy rule over 0.1–300 s bins requiring $\\ge 2$ slow vehicles for physical queue presence, leaving empty-denominator false negatives undefined.

**UDOT Signal 7181.** May 2018 high-resolution logs [@smaglik2007; @samandar2023] joined to the signal workbook provided 5,471 weekday evening cycles (zero active preemptions). Advance-detector reach required pre-15-s occupancy $< 0.45$ and tracked first 5-s trailing occupancy $\\ge 0.60$ through $\\min(\\text{{next red}}, \\text{{green}}+\\text{{red}}, +60\\text{{ s}})$; within-cluster weighted differences ($n_1 n_0/(n_1+n_0)$ weights; permutation $P$) are reported separately from pooled risk differences and cluster-bootstrap 95% CIs (2-lane sensitivity: 691 wedge, 4,776 subcritical, 4 supercritical). Five conservation models ($v_f = 17.88$ m s$^{{-1}}$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, $\\Delta x_{{\\mathrm{{eff}}}} = 28.96/29.72$ m, CFL $\\le 0.618$) received identical CTM-admitted inflow (shared cap 3.9516% May 1–18 with 1.3417 veh [0.0012%] extra LTM rejection; 3.864% May 21–31 with zero extra; mass error $\\le 3.7 \\times 10^{{-10}}$); lumped/point-queue stop-zone proxies use $\\min(1, Q/K_{{\\mathrm{{zone}}}})$ alongside whole-link sensitivity (Note 4).

**Municipal archives.** California 5-min freeway records [@gou2025_traffident] spanned five months (May/Oct 2023; May/Oct/Nov 2024; 72,348 mother incidents, 67,249 matched pairs in Fig. 2, 13,969 Nov 2024 alerts in Fig. 3). Each incident maps to the second upstream same-direction loop station (first $\\le 2.4$ km, spacing $\\ge 350$ m, second $\\le 6.5$ km, $\\ge 0.03$ mi), merged by 2-mi/15-min union-find clustering using archive-derived end times, filtered to $\\Delta \\in [10, 240]$ min before and after merging, and paired to $-7/+7/-14/+14$-d incident-free comparison windows ($w = 5$ m s$^{{-1}}$, $x_0 = 0$; empirical proxy uses $\\ge$ vs strict $>$ in theory). Baselines use prior-month same weekday/weekend 5-min median speed $v_0$ and 90th-percentile occupancy $o_{{90}}$ ($v > 0.5$, $v_0 > 15$ mph; hit requires $v < \\min(0.75 v_0, 45)$, $v_0 - v \\ge 12$ mph, and occupancy $> \\max(o_{{90}}, 0.08)$, $v < 35$ mph, or missing occupancy). In Nov 2024, 14,333 incidents minus 364 pre-issue drops yielded 13,969 alerts at $t_0 + 10$ min (9 partial pre-issue missingness); over variable $[t_0 + 10, t_0 + 2\\Delta)$ (10–470 min), first valid hit confirms $Y = 1$ at $t_{{\\mathrm{{hit}}}} + 1$, whereas $Y = 0$ confirms at $t_0 + 2\\Delta$ only with $\\ge 75\\%$ valid coverage ($M = 37, 44, 29$ censored across May, Oct, Nov 2024; Note 2). Paris 1-h records (`Ouvert -> Barré -> Ouvert`; occupancy $> \\max(P_{{90}}, 15\\%)$ and $+5$ pp above past 45-day baseline; $n = 149$ pairs, 62 day clusters) used exact two-sided McNemar tests. Austin 15-min Bluetooth records ($v_0 > 8$ mph, $\\ge 70\\%$ coverage, $v < \\min(0.75 v_0, P_{{15}})$, drop $\\ge 5$ mph; $n = 50$ pairs after excluding 187 incident-overlapped controls) evaluated average-speed drops. December 2024 Barcelona weekday gauges supplied stations 4073 (27,013 veh day$^{{-1}}$), 4063 (26,556; mean $\\times 0.070 = 1,874.9$ veh h$^{{-1}}$) and 4047 (19,388 $\\times 0.070 = 1,357.2$ veh h$^{{-1}}$; synthetic cross-street flows in Note 3).

### Conformal calibration, queue-extension endpoints and counterfactual replay

**California replay versus SUMO adaptive calibration.** On California ($n = 13,969$ Nov alerts; $M = 37, 44, 29$), pairwise rank-swap sweeping computes exact min/max fixed-model AUROC across $2^M$ completions; delayed two-sided Mondrian calibration ($\\gamma = 0.01$, no probing) uses empirical “higher” quantiles ($1 + \\lceil(n_y - 1)(1 - \\alpha_{{t,y}})\\rceil$). In SUMO continuous shifts ($\\gamma = 0.04$, clip $[0.001, 0.999]$), $(\\alpha_0, \\alpha_1)$ and the delayed feedback queue initialize once per 4-shift history and persist across shifts on cumulative time while traffic resets per shift. Class-$y$ thresholds use split-conformal rank $k = \\lceil(n_y + 1)(1 - \\alpha_{{t,y}})\\rceil$ (returning $1.0$ if $k > n_y$ under augmentation and $s_{{(n_y)}}$ under capping; Algorithm S2), updating $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\gamma w_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{C}}(x_i)]))$ at maturation ($T_{{\\mathrm{{avail}}}} \\le T_{{\\mathrm{{issue}}}}$), alerting iff $\\hat{{C}}_i = \\{{1\\}}$, with holdout probing ($q = 0.20$) exclusively on singleton $\\{{1\\}}$ alerts weighted by $w_i = 1/q$ [@horvitz1952].

**Simulation suites, endpoints and three-tier information taxonomy.** Cumulative primary SUMO experiments total **{tot_runs:,} runs** (plus 1,000 auxiliary stress-test runs and separately tabulated same-seed audits including the 800-run Paris Danton re-verification; Table S20). The primary endpoint $y_{{\\mathrm{{chain}},25}}$ tracks vehicles moving $\\le 1.5$ m s$^{{-1}}$ on ordered external critical edges $E_{{\\mathrm{{crit}}}}$ during $(t_0 + 60, \\min(T_{{\\mathrm{{end}}}}-1, t_0 + 1200)]$ s, seeded exclusively from the single downstream-most slow vehicle $\\le 25$ m from the stop line and chained upstream across $\\le 15$-m gaps to $\\le 25$ m of the upstream entry ($d_r = d_f + \\mathrm{{len}}$; 5-s sustained inside the post-issue window; Algorithm S1), audited against legal end-to-end through tracks and junction internal links. Three information roles stay separated: (i) issue-time inputs (10-s summaries plus assumed dispatch at $t_0 + 60$ s, without future duration); (ii) online feedback measurement (simulator-confirmed label $y_{{\\mathrm{{obs}},i}}$ maturing at $\\min(t_{{\\mathrm{{hit}}}}, t_0+1200)$ s when $A_i = 0$); and (iii) offline counterfactual labels ($Y_i(\\bar{{0}}), \\pi_0, \\pi_{{>i}}$). Stage 1 ($n = 1,100$) fit five-fold L2 logistic models at $t_0 + 60$ s (admission $\\ge 5$ train, $\\ge 1$ cal per class: SLC 41/59, Barcelona 89/11, Paris stopped 100/0; SLC 20% reused the 0% model with 20%-bypass payoffs; Table S18). Stage 2 ran **20 independent adaptive histories** per eligible stratum $\\times$ 4 sequential 90-min (5,400-s) shifts (factors $[0.85, 1.15] \\to [1.00, 1.30]$) $\\times$ 4 **non-overlapping** blockages ($\\Delta \\in [60, 480]$ s; independent $\\pm 30$ s jitter around $600+900k$ s onsets; actuation $t_0 + 70$ s) across 7 arms (1,680 shifts).

**Counterfactual replay and common-definition decomposition.** Because serialized reloads diverged on same-policy controls (Table S13), pure three-world evaluation replayed all $n = 2,880$ arm-events from $t = 0$ with identical seeds, demand, shift-start calibration state and prefix actions $A_{{<i}}$ (Algorithm S2). Across all 480 pair-shifts, differing slots between censored ($a^C$) and probing ($a^I$) vectors were partitioned into $P$ and $E$ and evaluated over $H = 5,400$ s (telescoping $\\le {res_up}$, approach-class sum $\\le {cls_up}$; Table S16) under

$$J(h; a) = \\frac{{1}}{{3600}} \\sum_{{i : t_{{\\mathrm{{dep}}, i}} < h}} \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}(a), h) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, h - t_{{\\mathrm{{dep}}, i}}\\right)\\right),$$

where $t_{{\\mathrm{{dep}}, i}}$ is each vehicle's **scheduled departure time** (including unentered vehicles, truncated at $H = 5,400$ s). Successive differences of cumulative delay at $t_1 = t_{{\\mathrm{{issue}},p}}$, $t_2 = \\min(5399, t_{{0,p}}+1200)$ and $H$ recover full-shift delay ($J(5400) = D$), multi-probe interaction $M(h)$, signed excess delay $J_{{\\mathrm{{sig}}}}(h)$ and approach-class sums $\\sum_c J_c(h) = J(h)$.

### Microscopic control, green-time mapping, statistical inference and 40-city OSM audit

All SUMO [@sumo2018] runs used decoupled paired departure schedules (`time-to-teleport = -1`). Dynamic blockages capped affected lanes to $0.001\\,\\mathrm{{m\\,s^{{-1}}}}$ over $[t_0, t_0 + \\Delta)$ and restored nominal limits at $t_0 + \\Delta$. Signed Varaiya (Eq. 21) [@varaiya2013] and capacity-aware Grégoire (Eq. 5, Alg. 1; $m = 2$, work-conserving tie-break) [@gregoire2015] are specified in Note 3; an audit of the Paris joined signal at Rue Danton and Boulevard Saint-Germain fixed an intra-junction two-hop cross-to-affected turn omission (one-lane Rue Danton approach, 159.2 veh h$^{{-1}}$), verified 3-city 1-to-1 route-movement conservation (zero dropped/duplicated routes), and re-verified all 800 affected Paris pressure runs (OLD vs FIXED in Table S4b). State-based recovery detection reads a ~10-s lagged buffer, suppresses exit for 30 s ($t < t_{{\\mathrm{{act}}}} + 30$ s), and ends active metering once 20-s trailing mean speed ($\\ge 0.50 v_{{\\mathrm{{ff}}}}$), 20-s trailing mean storage-ratio density ($\\rho \\le 0.25$, $7\\,\\mathrm{{m/veh}}$ storage) and instantaneous lagged halted count ($\\le 2$) persist jointly for 15 consecutive seconds, or at safety timeout $t_0 + 660$ s from onset (98/320 Always/Ex-ante, 83/207 Censored, 64/164 Probe-weighted Barcelona actuations; Table S14), entering a post-recovery hold (60 s SLC, 28 s Barcelona, 24 s configured Paris). Every 1 s during active or hold phases, nominal plans $(C, g_{{\\mathrm{{main}}}}, g_{{\\mathrm{{cross}}}}, y, a_r, g_{{\\min}}) = (108, 62, 36, 3, 2, 12)$ s (SLC), $(80, 50, 20, 3, 2, 12)$ s (Paris) and $(90, 52, 28, 3, 2, 12)$ s (Barcelona) ($G_{{\\mathrm{{tot}}}} = g_{{\\mathrm{{main}}}} + g_{{\\mathrm{{cross}}}}$) compute $h_d = \\mathrm{{clip}}((0.65 - \\rho_{{\\mathrm{{up}}}})/0.40, 0, 1)$ ($0.35\\times$ during hold when $\\rho_{{\\mathrm{{crit}}}} < 0.22$); when $h_d > 0.02$, upstream signals (hop weights $1.0, 0.72$) cut toward $\\max(g_{{\\min}}, \\mathrm{{round}}(0.20\\,G_{{\\mathrm{{tot}}}}))$ and the local signal (when active or $\\rho_{{\\mathrm{{crit}}}} > 0.35$) cuts at $0.75\\,h_d$ toward $\\max(g_{{\\min}}, \\mathrm{{round}}(0.45\\,G_{{\\mathrm{{tot}}}}))$—directionally on two-way SLC and symmetrically on one-way Barcelona/Paris (exact equations and worked trace in Note 2). Single-event CIs use 10,000 paired ratio-of-means bootstrap resamples (4,000 for 10 archived hold/no-hold arms in Fig. 4b; Note 3) and two-sided Wilcoxon signed-rank tests (asymptotic normal when discordant $> 50$ or exact mid-rank sign-flip enumeration). Approach analyses report marginal and simultaneous max-$|t|$ CIs plus raw and Holm–Bonferroni Wilcoxon $P$-values. Dynamic adaptive CIs cluster by independent calibration history ($n = 6$ $t_5$; $n = 20$ $t_{{19}}$; Farey(16) exact rational ratios in Table S15). For the 40-city OpenStreetMap audit (`trunk`–`tertiary`, ramps excluded, $4 \\times 4$ km local projection, Liang–Barsky clipped), directed chains enforce `oneway`/roundabout tags with $\\le 45^\\circ$ deflection at multi-successor branches, collapsing degree-2 vertices before computing weakly connected components [@boeing2025].

## Data availability

Public empirical archives are available at USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796; https://github.com/XAITraffic/XTraffic; https://www.kaggle.com/datasets/gpxlcj/xtraffic/; May/Oct 2023 and May/Oct/Nov 2024) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`), City of Austin Open Data (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`: `f24b813b-f7ca-44fa-98e8-62efb35e72c5`, `5b2c39d8-2f51-4fc5-9478-a479b77f9a48`) and OpenStreetMap via Overpass API. Un-subsampled Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig6.csv`, `Source_Data_FigS1_osm40.csv` and `Source_Data_Dictionary.csv`) accompany this article, including exported Lankershim stop-to-move counts (`1b_lankershim_summary`), upstream unrounded California grid ratios with `NA` zero-control cells, fixed Paris Rue Danton pressure benchmarks, the complete Salt Lake City $2 \\times 2$ directional matrix, archived 20-history paired differences for Barcelona $+13.96$, single-probe time $\\times$ approach cross-decompositions and complete 4-class direct paired approach contrasts. Compact numerical summaries, Natural Earth 110-m land geometry and the bibliography registry regenerate all manuscripts, tables and figures offline; raw preprocessing or microscopic rollouts require the archived public inputs and Eclipse SUMO 1.25.0.

## Code availability

Simulation scripts, movement-level pressure controllers (including the verified Paris Rue Danton 2-hop intra-junction classification module and 3-city conservation check), queue-extension and through-lane operators, recovery-exit modules, common-prefix counterfactual replay and cumulative cutoff decomposition scripts, exact Table S15 audit scripts, double-precision NGSIM gate checks, directed OpenStreetMap scripts, Lean 4 formal proofs, automated verification tests and figure builders are archived in the project repository for reviewer access and public archival deposit upon publication.

## Acknowledgements

We thank the agencies maintaining open traffic archives (USDOT FHWA, UDOT, Caltrans/TraffiDent, Ville de Paris, City of Austin, Ajuntament de Barcelona) and OpenStreetMap contributors.

## Author information and declarations

*To be completed and signed off by the submitting authors on the journal submission portal:* full author list, institutional affiliations, corresponding author contact details, CRediT author contributions, funding statement, open-source software license and disclosure of any AI-assisted tools in accordance with *Nature Cities* policy.

## Competing interests

The authors declare no competing interests.

<!-- REFERENCES_AUTO -->
"""

    bib_entries = json.loads(BIB_PATH.read_text(encoding="utf-8"))
    final_md, ordered = bibmod.renumber_markdown_citations(md_template.strip() + "\n", bib_entries)
    cited_keys = {e["key"] for e in ordered}
    all_keys = {e["key"] for e in bib_entries}
    missing = sorted(all_keys - cited_keys)
    if missing:
        print(f"ERROR: Uncited bibliography keys ({len(missing)}): {missing}")
        return 1
    OUT_MD.write_text(final_md, encoding="utf-8")
    bibmod.write_internal_archive(bib_entries, ordered)
    print(f"Wrote {OUT_MD} ({len(ordered)}/{len(bib_entries)} sequential citations) & updated internal archive.")

    m_title = re.match(r"^#\s+(.+)$", final_md, flags=re.M)
    m_abs = re.search(r"^##\s+Abstract\s*$", final_md, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", final_md, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", final_md, flags=re.M)
    after_abs = final_md[m_abs.end():m_meth.start()].strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", after_abs) if p.strip()]
    abs_wc = word_count(paras[0])
    body_paras = [p for p in paras[1:] if not p.startswith(("![Fig", "**Fig", "| ", "**Table "))]
    prose_wc = word_count("\n\n".join(body_paras))
    tot_wc = word_count("\n\n".join(paras[1:]))
    meth_wc = word_count(final_md[m_meth.end():m_da.start()])
    intro_txt = final_md[m_abs.end():final_md.index("## Results")].strip()
    intro_wc = word_count("\n\n".join(p for p in re.split(r"\n\s*\n", intro_txt)[1:] if not p.startswith(("| ", "**Table "))))
    disc_wc = word_count(final_md[final_md.index("## Discussion"):m_meth.start()])
    t_str = m_title.group(1).strip()
    print(f"Title ({len(t_str)} ch, punct={bool(re.search(r'[,;:.!?—–()\\[\\]]', t_str))}): {t_str}")
    print(f"Abstract={abs_wc} w (<=150) | Intro={intro_wc} w | Discussion={disc_wc} w")
    print(f"MainProse={prose_wc} w (<=3500) | MainInclCapsTables={tot_wc} w | Methods={meth_wc} w (<=3000)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
