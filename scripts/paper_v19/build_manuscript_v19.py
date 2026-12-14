#!/usr/bin/env python3
"""Build Nature Cities v19.0 Manuscript Markdown (`paper/manuscript_v19_nature_cities.md`).

Substantive pre-submission revision addressing every finding of GPT-6.3 Astra's review of
commit `0cf75ee` (`v18.0`, zero new simulations; `L01-L12`):
  - Single-comparator Abstract and narrative anchored on Barcelona's 0/44 observed label flips
    vs +13.96 = +5.74 (affected) + +5.19 (critical cross) + +3.03 (upstream cross) veh-h/shift.
  - Complete 148/148 Peachtree distribution (including 5 negative shrinkages <-12.5 m),
    strictly separated UDOT within-cluster vs pooled contrasts, matched-inflow stop-zone vs
    whole-link ranking reversal, Fig. 2a zoom + NA zero-control disclosure, and California
    complete second-station / missing-occupancy / per-month censoring (M=37, 44, 29) rules.
  - Corrected Fig. 4a mean vehicle storage fraction (all 174 positive-mean monitored edges),
    Fig. 4b SLC 0% frozen symmetric soft hold (+13.95%) vs calibrated directional (-23.9%),
    four-regime Table S5 break-even classification (8.95%-53.40% incident-free; 2 inverted
    short-blockage cells <39.03%, <0.17%), and complete 1-s green-time actuation mapping.
  - Focused 50/50 nearest-neighbor bibliography adding Noaeen et al. (2021), Han et al. (2024)
    and Wei (2021) with explicit preprint labels and XTraffic GitHub repository link.
"""

from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v19"))
import build_v19_bibliography_and_archive as bibmod  # noqa: E402

EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
EV15 = ROOT / "artifacts/remote_evidence/v15_closure_20261210"
EV16 = ROOT / "artifacts/remote_evidence/v16_closure_20261210"
BIB_PATH = ROOT / "paper/v19_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v19_nature_cities.md"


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
    c0_14 = load_json(EV14 / "v14_c0_expanded_restoration_fidelity_gate.json")
    c1_14 = load_json(EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    vb15 = load_json(EV15 / "v15_b_surgical_audit.json")
    c2_15 = load_json(EV15 / "v15_c2_through_and_internal_lane_audit.json")
    s15_ex = load_json(EV16 / "v16_exact_unrounded_s15_audit.json")

    cm12 = b2_12["common_universe"]
    un12 = b2_12["union_universe"]
    bd_ev = un12["admission_boundary_details"][0]
    g_lo2 = out_floor(float(bd_ev["growth_lb_f64"]), 2)
    g_hi2 = out_ceil(float(bd_ev["growth_ub_f64"]), 2)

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

    sim_b0 = b1_11["slc_simultaneous_movement_class_stats"]["b0_SA_WH_Dir_Causal__Delayed_ACI_Ref_1"]
    sim_b20 = b1_11["slc_simultaneous_movement_class_stats"]["b20_SA_WH_Dir_Causal__Always_Meter"]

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
        f"{slc_tm['post_issue_gt_tc']} strictly after clearance ($t > t_c$, "
        f"$+{slc_tm['min_t_minus_tc_s']}$ to $+{slc_tm['max_t_minus_tc_s']}$ s; "
        f"{slc_tm['n_also_hit_in_first_60s']}/{slc_tm['total']} also hit during pre-issue $[t_0, t_0+60]$ s)"
    )

    c0_def = c0_14["summary"]["saveState_v12_default"]
    c0_rng = c0_14["summary"]["saveState_rng_prec8"]

    h_s0_ipw = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Aug_IPW20"]
    h_s0_cap = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Cap_IPW20"]
    h_s2_ipw = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Aug_IPW20"]
    h_s2_cap = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Cap_IPW20"]
    s0_dis = h_s0_ipw["label_disagreements_exact_rng_free"]
    s2_dis = h_s2_ipw["label_disagreements_exact_rng_free"]

    # Exact unrounded Farey(16) S15 stats
    sw_s0 = s15_ex["strata"]["slc_b0"]
    p_s0_ext = sw_s0["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]["exact_sign_flip_p"]
    p_s0_pi0 = sw_s0["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]["exact_sign_flip_p"]
    p_s0_cnt = sw_s0["homogeneous_pi_cont"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]["exact_sign_flip_p"]
    sw_s2_pi0 = s15_ex["strata"]["slc_b20"]["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    sw_s2_ext = s15_ex["strata"]["slc_b20"]["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]

    sd_s0 = vb14["coverage_shift_stepdown"]["slc_b0"]["arms"]["Mondrian_Aug_IPW20"]
    sd_s2 = vb14["coverage_shift_stepdown"]["slc_b20"]["arms"]["Mondrian_Aug_IPW20"]
    id303 = vb14["identical_303_pair_shifts_check"]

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

    pvi_bcn = vb15["post_minus_in_and_spatial_bins"]["paired_post_minus_in"]["bcn1875_b0"]
    coh_d = vb15["post_minus_in_and_spatial_bins"]["bcn_cohort_three_denominators"]
    res_up = sci_ceil_str(float(c1_14["max_telescoping_residual"]), 1)
    cls_up = sci_ceil_str(float(c1_14["max_class_sum_err"]), 1)
    par_raw = float(c1_14["max_v12_delay_parity_err"])
    par_ms_clause = "= 0.0" if par_raw == 0.0 else f"\\le {sci_ceil_str(par_raw, 1)}"

    s0_alw_ex = c1b["strata"]["slc_b0"]["direct_paired_arm_contrasts_n20"]["Always_Meter__minus__ExAnte_NetBenefit"]
    eq_bcn = b13["v12_c1b_inventory_and_movement_equity_n20"]["strata"]["bcn1875_b0"]["simultaneous_movement_equity_vs_base_n20"]
    bcn_up_alw = eq_bcn["Always_Meter"]["classes"]["upstream_cross"]
    bcn_up_cen = eq_bcn["Mondrian_Aug_Censored"]["classes"]["upstream_cross"]
    bcn_up_ipw = eq_bcn["Mondrian_Aug_IPW20"]["classes"]["upstream_cross"]
    dmv_bcn = vb14["direct_movement_pairs_n20"]["bcn1875_b0"]
    bcn_up_ia = dmv_bcn["Mondrian_Aug_IPW20__minus__Always_Meter"]["upstream_cross"]
    bcn_up_ic = dmv_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["upstream_cross"]
    bcn_ma_ic = dmv_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["main_affected"]
    bcn_cc_ic = dmv_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["crit_cross"]

    shf = b13["slc_b20_shared_model_shift"]
    sh_b0 = shf["slc_b0_cal100"]
    sh_b2 = shf["slc_b20_cal100"]
    sh_flp = shf["label_flip_0pct_to_20pct_of_100"]["total_flipped"]
    thr_au = vb14["slc_b20_ex_ante_threshold_audit"]
    p_st = float(thr_au["slc_b20_p_thr_stored"])
    p_sw_c = float(thr_au["single_factor_sensitivity"]["swap_C_only_G0_C20"])
    p_sw_g = float(thr_au["single_factor_sensitivity"]["swap_G_only_G20_C0"])

    tot_runs = (
        1600 + 3100 + 720 + 1400 + 1400 + 320
        + c2_11["total_runs"]
        + c1_11["part1_phys_collect_summary"]["total_runs"]
        + 1152 + c1a["total_runs"] + c1b["total_shift_runs"]
    )
    hom_rep_tot = int(hm13["explicit_replays_pi0"]) + int(hm13["explicit_replays_pi_cont"])

    def _p1(v: float) -> str:
        return f"{100.0 * v:.1f}%"

    md_template = f"""# Physical recovery and selective feedback in urban arterial control

## Abstract

An upstream signal can protect a blocked arterial, but protection conceals how far an unmetered queue would grow. Withholding metering reveals the queue under that decision, yet drivers arriving after observation ends still pay for it. Combining kinematic bounds, field trajectories and municipal archives with corridor counterfactuals in Salt Lake City, Paris and Barcelona, we quantify where and when this learning cost falls. Field records show post-release sub-link growth ($[16, 18]$ of 148 Peachtree cycles $\\ge 10$ m under official logs; 0/148 first crossings) and post-end freeway speed drops. In Barcelona simulations (20 histories), withholding metering on one in five positive-only alerts adds $+13.96$ veh-h per 90-min shift ($[+6.42, +21.49]$) versus censored updating despite 0/44 label flips—borne by affected ($+5.74$), critical cross ($+5.19$) and upstream cross ($+3.03$, spanning zero) approaches, mainly post-window ($+9.86$ vs $+1.51$)—while Salt Lake City negative coverage stays below 90% (67.0%–73.0%).

An upstream signal can protect a blocked arterial by trimming arterial green time, yet the resulting queue conceals how far it would have grown unprotected. On a monitored corridor, withholding metering reveals the queue under that decision, but drivers arriving after observation closes—or entering competing approaches—may still pay for it.

Spillback control asks how to protect an upstream intersection [@geroliminis2011_spillover; @wu2010_oversaturated; @noaeen2021_spillback; @han2024_field_spillover], building on kinematic-wave clearance models [@lighthill1955; @richards1956; @newell1993; @taylor2017; @liu2009; @wu2011; @han2015] and fixed-timing, pressure or perimeter schemes [@papageorgiou2003; @varaiya2013; @gregoire2015; @kouvelas2017; @geroliminis2013]. Dual traffic control also asks what a signal can teach operators by coupling signal adjustments with flow-sensitivity estimation [@huang2016_dualcontrol], while feedback control theory separates detector stimulus, state estimation and control objectives [@heydecker2004_feedback]. In statistics, separate literatures study selective labels [@lakkaraju2017_selective; @wei2021_selective_labels], performative and stateful shifts [@perdomo2020_performative; @brown2022_stateful], online selective coverage control [@bao2025_cap], delayed or capacity-constrained feedback (preprints [@elhalabi2026_preprint; @wang2026_preprint]), conformal calibration [@vovk2005; @angelopoulos2023; @gibbs2021; @lei2021_conformal_ite], inverse-probability weighting (IPW) [@horvitz1952], switchbacks [@bojinov2023_switchback] and dynamic treatment regimes [@murphy2003_dtr]. Recent field studies—including trajectory-driven spillover control across 13 intersections (before–after comparison) [@han2024_field_spillover] and ten-city routing-app switchbacks [@arora2026_nc]—highlight why corridor evaluations must pair target segments with surrounding approaches.

We ask where and when the cost of obtaining unmetered feedback appears, comparing policies on identical demand and incident histories with queue carryover and unentered vehicles. Separating observational archives from mapped corridor counterfactuals (Table 1), field trajectories and municipal feeds establish propagation components and detector lags [@skabardonis2003; @knoop2008; @smaglik2007; @ngsim2017; @samandar2023; @gou2025_traffident], while three mapped corridors reveal distinct boundaries: Paris exits under a pre-specified class-balance rule; Barcelona shows 0/44 observed probe label flips yet substantial post-window and cross-street delay; and Salt Lake City keeps negative coverage below 90% across all three unmixed counterfactual targets.

**Table 1 | Estimand, information clock, evaluation counterfactual and independent unit across evidence tiers.**

| Tier | Source / design | Target estimand | Info. clock / window | Eval. counterfactual | Continuity | Statistical unit ($n$) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Observational | NGSIM trajectories [@ngsim2017] | Rear-bumper growth & crossing | 0.1 s (PT logs; LK stop-to-move) | Observed cycles | Continuous 15 min | Sampled lane-cycles (148; 246; non-i.i.d.) |
| Observational | UDOT Signal 7181 [@samandar2023] | 5-s occ. $\\ge 0.60$; 5-model RMSE | 0.1 s / 10 s | Observed cycles | Continuous evenings | Signal cycles (5,471; day / day×app.) |
| Observational | California propagation (Fig. 2) [@gou2025_traffident] | Upstream drop / post-end shadow | 5 min from onset $t_0$ (5 months) | Matched pairs | Retrospective cohort | Matched pairs (67,249) |
| Observational | California forecasting (Fig. 3) [@gou2025_traffident] | Drop in $[t_0+10, t_0+2\\Delta)$ | $t_0+10$ min; 10–470 min var. window | Retrospective labels | Nov 2024 replay | Alerts (13,969; 13,940 obs.) |
| Observational | Paris Open Data | Upstream occ. / shadow proxy | 1 h | Matched pairs | Retrospective | Pairs (149; 62 day clusters) |
| Observational | Austin Open Data | Bluetooth avg.-speed drop proxy | 15 min | Matched pairs | Retrospective | Matched pairs (50) |
| Static sim. | 3-city pressure & BCN $2\\times 2$ | Full-demand excess delay | Known / $t_0+30,70$ s | Paired fixed timing | Independent event | Seeds (20–30 / cell; 2,720 runs) |
| Static replay | 3-city same-clock & IPW MC | $\\rho_{{\\mathrm{{crit}}}}$ / local contact; delay | $t_0+60$ s | Offline $Y_i(\\bar{{0}})$ | Independent event | Events (200; 100; 100; 1 path) |
| Developmental | Live 110-min shifts (capped) | Local $\\le 25$ m / $\\rho \\ge 0.45$ | $t_0+60$ s | Realized & $Y_i(\\bar{{0}})$ | Traffic in shift; cal. across 8 | Adaptive histories (6) |
| Pre-specified | Continuous 90-min shifts | Connected queue $\\le 25$ m | $t_0+60$ s | Unmixed $Y_i(\\bar{{0}}), \\pi_0, \\pi_{{>i}}$ | Traffic in shift; cal. across 4 | Adaptive histories (20) |
| Context | 40-city OpenStreetMap cores | Static arterial spacing | Static map | Descriptive only | None | Cities (40; 14,204 links) |

## Results

### Post-reopening queue extension and matched-inflow kinematics

Under a triangular fundamental diagram with complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ from initial queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 1a), inflow $(q_{{\\mathrm{{in}}}}, k_{{\\mathrm{{in}}}})$ grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. Reopening at $t_c = t_0 + \\Delta$ emits a release wave ($w > s$) overtaking the tail at [@taylor2017]

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

With reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, upstream contact starts strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff both $\\Phi < 1$ and $\\Psi > 1$ (with $\\Psi = 1$ zero-duration grazing and $\\Psi < 1$ giving $x^* < L$ without arrival). Across a signal with effective green ratio $\\gamma \\in (0, 1)$, average-service slope $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$; under green-scaled demand ($q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$, whereas a two-point partial-closure check ($q_{{\\mathrm{{res}}}} > 0$) reverses that ordering. Twenty-nine finite integer- or rational-scaled algebraic identities—including the integer equivalence and non-arrival numerical check for $\\Phi < 1$ alone—were verified in Lean 4 (Supplementary Table S1).

Sub-second trajectories [@ngsim2017] show post-release sub-link growth (post-release peak minus full pre-release maximum; Methods) under two distinct clocks (Fig. 1b; Supplementary Table S6). On **Peachtree** (official FHWA signal logs), all **148/148** cycles span $-23.31$ to $+44.72$ m (including five shrinkages $<-12.5$ m); double-precision checks across 542 length-ambiguous entities (zero gate crossings) yield deterministic candidate-length enclosures (not tracking CIs) of **$[{cm12['ge_5m_outward_bound'][0]}, {cm12['ge_5m_outward_bound'][1]}]$** ($\\ge 5$ m) and **$[{cm12['ge_10m_outward_bound'][0]}, {cm12['ge_10m_outward_bound'][1]}]$** ($\\ge 10$ m) on 147 common cycles, and **$[{un12['ge_5m_outward_bound'][0]}, {un12['ge_5m_outward_bound'][1]}]$** / **$[{un12['ge_10m_outward_bound'][0]}, {un12['ge_10m_outward_bound'][1]}]$** on the 148-cycle union ($\\le {un12['max_growth_ub_outward_m']:.2f}$ m), with **0/148** strict post-green first crossings (routine green is not an incident reopening). On **Lankershim**, without cycle-by-cycle executed signal logs (stop-to-move inferred release; Methods), **12/246** cycles grew $\\ge 10$ m, **20/246** crossed pre-release, **16/246** crossed post-release, and **0/246** appeared first post-release—not a second official signal-green check.

At UDOT Signal 7181 (5,471 weekday evening cycles, May 2018) [@smaglik2007; @samandar2023], **202/464 (43.5% of crossings; 3.69% of cycles)** advance-detector crossings (5-s occupancy $\\ge 0.60$) arrived strictly post-green (median $+19.0$ s; 262/464 on red or at green; Fig. 1c). Exact capacities give 0/5,471 routine wedge cycles; under a two-lane contrast, day-by-approach within-cluster weighted differences drop to $+2.67$ pp ($P = 0.067$, all) and $+0.75$ pp ($P = 0.409$, strict post-green), separate from pooled risk differences ($+5.53$ $[+3.22, +7.96]$ and $+2.07$ $[+0.50, +3.73]$ pp). Under identical CTM-admitted inflow (3.95% / 3.86% shared caps; Methods; Fig. 1d), May 21–31 10-s stop-zone RMSE drops from 0.657 (4-h) and 0.654 (108-s) to 0.500 (point-queue), 0.459 (Newell LTM) and **0.448** (Godunov CTM, $-31.8\\%$, $r = 0.634$) [@daganzo1994; @daganzo1995; @yperman2007; @gentile2010]; whole-link mapping reverses the top two (LTM **0.5598** vs CTM **0.5662**; Supplementary Note 4).

![Fig1](figures_v19/Fig1.pdf)
**Figure 1 | Two-front kinematics, complete trajectory bounds and matched-inflow conservation.** **a**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and average-service secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$. **b**, Peak Peachtree rear-bumper trace (0.5-s display of 0.1-s trajectory under official FHWA signal logs; $+44.7$ m, top) and full 148/148 Peachtree cycle distribution ($-23.31$ to $+44.72$ m, post-release peak minus full pre-release maximum, including 5 shrinkages $<-12.5$ m) with outward-rounded bounds plus separate Lankershim stop-to-move counts (bottom). **c**, UDOT Signal 7181 arrival share (top) and strictly separated within-cluster weighted (bars, permutation $P$) versus pooled risk-difference (diamonds, 95% cluster-bootstrap CI) contrasts (bottom). **d**, Five-model 10-s stop-zone RMSE under matched CTM inflow.

### Empirical phase structure and temporal-resolution reversal

Across five California freeway months (72,348 mother incidents; 67,249 matched pairs; 5-min loops from onset $t_0$) [@gou2025_traffident], upstream speed drops occur 2.39–2.77 times as often as in matched controls (Fig. 2a–c). Broad post-end shadow rises 1.69–1.99-fold, while unconditional wedge crude rate ratios span **1.88–4.67** (November 2024: **30/597** vs **10/580**, crude ratio **2.91** across separate classified denominators; conditional share flips sign, Fig. 2b). Figure 2a zooms to $\\Phi \\le 2.2, s/w \\le 0.85$ ($n \\ge 15$/group; 23,976 pairs or 35.65% lie in $\\Phi \\in [3, 100)$, while five zero-control bins in $\\Phi < 1.0$ leave rate ratios unestimable).

Coarser city feeds—differing simultaneously in city, grain and indicator—show attenuation and one reversal on grain-specific panels (Fig. 2c). In Paris 1-h loops ($n = 149$ pairs, 62 day clusters), overall upstream congestion rises from 24.16% to 38.26% (McNemar $P = 0.0025$; clustered $+4.79$ to $+23.45$ pp), broad shadow shows no shift (20.13% vs 18.12%, $P = 0.74$), and narrow post-end shadow reverses—**6.04% (9/149) vs 14.77% (22/149)** ($-8.72$ pp, $[-15.48, -1.46]$, $P = 0.0192$). Austin 15-min Bluetooth average-speed records ($n = 50$ pairs, inferred directions) show no shift (18.0% vs 20.0%, $P = 1.0$).

![Fig2](figures_v19/Fig2.pdf)
**Figure 2 | Empirical phase diagram and grain-separated cross-city contrasts.** **a**, Zoomed five-month California 5-min shadow proxy rate across model reach $\\Phi \\le 2.2$ and $s/w \\le 0.85$ ($n \\ge 15$/group; 35.65% in $\\Phi \\ge 3$ and exact bin counts with `NA` zero-control ratios in Source Data). **b**, Monthly unconditional wedge crude rate ratios across separate retrospectively classified denominators (left; Nov 2024: 30/597 vs 10/580, 2.91×) and conditional post-end share (right). **c**, Matched incident versus comparison cohorts displayed separately by temporal grain and indicator family: California 5-min speed drops (left), Paris 1-h occupancy indicators showing the narrow-shadow reversal ($-8.72$ pp, middle) and Austin 15-min Bluetooth average-speed drops ($n = 50$, right).

### Loop thresholding, retrospective replay and four-regime break-even precision

Virtual 6-m loops on NGSIM trajectories separate bin washout from matched-duration errors under a 25% occupancy rule (Fig. 3a). At 10-s bins, false positives are 10.7% (Peachtree) and 18.4% (Lankershim), while matched-duration false negatives stay $<1\\%$: 0.0% (0/76) vs 0.36% (1/274) at 10 s, 0.0% vs 0.89% at 30 s, and undefined (0/0) vs 0.0% at 300 s. Against any physical arrival, widening bins from 0.1 s to 300 s drives washout false negatives from 1.0% to 68.2% (Peachtree) and 0.6% to 46.7% (Lankershim).

In California's held-out November 2024 forecasting replay (**13,969** alerts issued at $t_0 + 10$ min; variable window $[t_0 + 10, t_0 + 2\\Delta)$ spanning **10–470 min**; 13,940 observable and $M = 29$ censored; $M = 37, 44, 29$ across May, Oct, Nov 2024; Methods), exact worst-case missing-label bounds across each month's $2^M$ completion space (Fig. 3b; Table S2) lift November AUROC from 0.5954 (geometry/clock) and 0.6143 (pre-flow) to **0.7484** ($[0.7451, 0.7495]$; ECE 0.0071 [@guo2017]) with live 5-min loops, and 0.7583 adding catalog type (unverified arrival timestamp; not real-time), below hindsight duration (0.7842, reflecting duration and follow-up length) and severity (0.8516); variable-window AUROC is not fixed-horizon skill. Delayed two-sided Mondrian calibration (empirical “higher” quantiles, no probing) [@vovk2005; @angelopoulos2023; @gibbs2021] attains **89.99% marginal, 89.58% positive and 90.03% negative coverage** (Fig. 3c), vs 1.2%–12.8% unstratified positive coverage. Positive-only $\\{{1\\}}$ warnings occurred on **12.38%** of all 13,969 alerts (1,730 alerts; **56.95%** abstention); among the 1,727 observed positive-only warnings, **26.69%** were positive versus **8.95%** observed prevalence (1,248/13,940; Fig. 3d, top).

In Salt Lake City single-event analyses, **higher precision does not universally increase expected benefit, and pool-average thresholds reverse sign under selective triggering** (Fig. 3d, bottom; Supplementary Tables S5, S8). Writing $B(p) = (G+C)p - C$ separates four regimes across 40 matched-policy cells (960 runs; Table S5, distinct from Table S8/S10 density labels): across 20 incident-free cells, 18 have lower thresholds ($p > \\mathrm{{PPV}}^*$) spanning **8.95%–53.40%** (up to 48.46%–53.40% for 20%-bypass frozen symmetric soft hold) while 2 cells (0%-bypass frozen symmetric soft hold, $G = -36.57, C = +6.57$) have none. Across 20 short-blockage cells (120–180 s), 10 dominate for all $p \\ge 0$ ($G > 0, C \\le 0$), 8 have standard lower thresholds (0.81%–6.72% plus **80.34%** at 20% 180 s, 48.8% bootstrap draws $G > 0, C > 0$), and **2 cells invert** ($G < 0, C < 0$, 0%-bypass frozen symmetric soft hold: $B(p) > 0 \\iff p < 39.03\\%$ at 120 s [$+5.42$ $[-29.02, +49.13]$ veh-h at $p = 0.30$] and $p < 0.17\\%$ at 180 s). Under selective triggering ($n = 200$; Table S8), exact per-acted benefit $B_A = p_A G_A - (1 - p_A) C_A$ departs from pool averages by $p_A(G_A - G_{{\\mathrm{{all}}}}) - (1 - p_A)(C_A - C_{{\\mathrm{{all}}}})$: on 0%-bypass fixed hold (pool $\\mathrm{{PPV}}^* = 58.8\\%$), reference alerting ($p_A = 74.4\\%$) predicts **${ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f}$ veh-h** yet realizes **$B_A = {ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$ veh-h** (gap **{ba_fh_ref['selection_gap_per_acted_vehh']:+.2f}**); directional soft hold matches pool averages under reference alerting (**{ba_ref['B_A_saved_per_acted_vehh']:+.2f}** vs {ba_ref['B_naive_pool_per_acted_vehh']:+.2f}) but loses **{ba_cen['selection_gap_per_acted_vehh']:+.2f} veh-h** under censoring.

![Fig3](figures_v19/Fig3.pdf)
**Figure 3 | Loop thresholding, retrospective replay and selection-driven benefit reversal.** **a**, Physical 6-m loop occupancy-rule false-positive rate versus washout false-negative rate (top) and UDOT sub-cycle correlation (bottom). **b**, California fixed-clock ($t_0+10$ min, variable 10–470 min $[t_0+10, t_0+2\\Delta)$ window) gradient-boosted AUROC with exact worst-case missing-label bounds across each month's $2^M$ completion space ($M = 37, 44, 29$ in May, Oct, Nov 2024), separating issue-time inputs from catalog type and hindsight reference. **c**, Daily coverage and abstention under delayed Mondrian calibration (empirical “higher” quantile). **d**, California positive-only $\\{{1\\}}$ PPV frontier against the 8.95% observed prevalence (top) and Salt Lake City exact trigger-conditional benefit $B_A$ versus pool-average estimates, highlighting the 0%-bypass fixed-hold sign reversal (bottom).

### Corridor geometry, movement-level pressure and demand-protocol factorization

Across three SUMO corridors [@sumo2018] (Fig. 4a, 5-seed mean fixed-timing vehicle storage fraction over $[t_0+180, t_c+300)$ s)—SLC 700 East (402.1 m, 1,396.5 veh h$^{{-1}}$), Paris Boulevard Saint-Germain (201.9 m; adjacent 86–140 m; 869.8 veh h$^{{-1}}$) and Barcelona Carrer de València (151.1 m; 1,350 matching station 4047 $\\approx 1,357$, and daily-scaled 1,874.9 veh h$^{{-1}}$ via $K = 0.070$; synthetic cross-streets)—signed Varaiya max-pressure [@varaiya2013] and Grégoire backpressure [@gregoire2015] separate corridor response sharply (Fig. 4b; 35 evaluated cells, blanks not run). On Paris, mean delay rises across all tested arms (pressure $+4.48\\%$–$+19.11\\%$; frozen symmetric soft hold $+3.75\\%$ at 0%, $+5.71\\%$ at 20%; fixed hold $+1.39\\%$ at 20%), with 95% CIs spanning zero for 0% Grégoire, 0% soft hold and 20% fixed hold. On Barcelona (1,350 veh h$^{{-1}}$, 360 s), Grégoire adds $+9.59\\%$–$+10.21\\%$; frozen symmetric soft hold adds **$+6.64\\%$** ($[+5.02\\%, +8.17\\%]$) at 0% and **$+0.93\\%$** ($[-0.25\\%, +2.35\\%]$) at 20%; fixed hold adds **$+0.74\\%$** ($[+0.08\\%, +1.44\\%]$) at 20%; and post-hoc no-hold yields **$-0.73\\%$** ($[-1.20\\%, -0.21\\%]$) at 20%. On SLC 0%, frozen symmetric soft hold plotted in Fig. 4b averages **$+13.95\\%$** ($[-14.27\\%, +51.86\\%]$, $n = 30$), distinct from calibrated directional soft hold (**$-45.88$ veh-h / $-23.9\\%$**, $[-117.9, +26.4]$ veh-h, $n = 20$), Varaiya ($-8.78\\%$), Grégoire ($-8.84\\%$) and fixed hold ($-28.83\\%$); disabling only the blocked phase worsens delay ($+36.81\\%$, $+35.83\\%$); all 0%-bypass 360-s CIs span zero, while 20% fixed hold is strictly negative (**$-38.62\\%$**, $[-54.67\\%, -14.56\\%]$).

In Barcelona, **the timing-and-exit bundle shifts metering impact more than demand alone** (800-run $2 \\times 2$ factorial, 360-s 4-lane closure; Fig. 4c; Table S4). Under fixed exit (68/12 s, $t_0+30$ s; 0%), raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ shifts delay by $+{c2f0['NoHold']['pure_demand_under_P_old_vehh']:.2f}$ (No-hold), $+{c2f0['FixedHold']['pure_demand_under_P_old_vehh']:.2f}$ (Fixed hold), $+{c2f0['SA_WH']['pure_demand_under_P_old_vehh']:.2f}$ (Soft hold) and $+{c2f0['Gregoire_Exact']['pure_demand_under_P_old_vehh']:.2f}$ veh-h (Grégoire), whereas switching to state exit (52/28 s, $t_0+70$ s, cap $t_0+660$ s) at 1,874.9 shifts fixed hold by **{c2f0['FixedHold']['pure_protocol_under_d1875_vehh']:+.2f}** and soft hold by **{c2f0['SA_WH']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** (to **{_c2p('d1875_P_new_b0','FixedHold')}** and **{_c2p('d1875_P_new_b0','SA_WH')}** vs baseline; 20/20 cap exits). Across 2–4-lane closures ($n = 100$; Fig. 4d; Table S11), soft-hold savings concentrate in partial closures—**{bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (2L) and **{bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (3L) at 0% ({bl2['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% / {bl2['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% at 20%)—while 4-lane closures span zero (**{bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%**, {fci(bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_ci95'])}, 0%; **{bl2['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%**, 20%) and no-hold harms all six strata (**$+5.40\\%$–$+12.99\\%$**). On SLC ($n = 200$; Fig. 4e; Table S9), directional soft hold cuts delay across all classes ({sim_b0['n_simultaneous_strictly_neg']}/{sim_b0['n_classes']} simultaneous max-$|t|$ CIs $<0$ for 0% reference alerting; {sim_b20['n_simultaneous_strictly_neg']}/{sim_b20['n_classes']} for 20% always metering).

Across 40 global $4 \\times 4$ km OpenStreetMap cores [@daganzo2007; @geroliminis2008; @loder2019; @boeing2025] (Supplementary Fig. S1; Table S19; 132,590 arterial segments, 78.38% one-way), legal one-way routing yields **14,204** signal links across **40/40** cities (median **162.1 m**; ${bdir[0]}/{bdir[1]}/{bdir[2]}$ in $<140$ / $140\\text{{–}}260$ / $\\ge 260$ m), positioning our corridors geometrically rather than as multi-city control replication (degree-2 simplification: 902 vs 911 components; Note 6).

![Fig4](figures_v19/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and approach delay.** **a**, Five-seed mean simulated vehicle storage fraction under fixed timing over $[t_0+180, t_c+300)$ s (96 5-s samples; $\\min(1, N_e / \\max(1, L_e n_e / 7))$) on mapped OpenStreetMap networks: Salt Lake City (0% bypass), Paris (0% bypass) and Barcelona (20% bypass); all 174 archived positive-mean monitored edges are mapped (pale blue for low storage, saturating at $\\ge 0.65$ on 4 Paris and 2 Barcelona edges) and grey streets denote zero-mean or unmonitored edges. **b**, Signed Varaiya and capacity-aware Grégoire benchmarks ($n = 20$ seeds, 10,000 resamples) versus strictly separated frozen symmetric soft-hold, fixed-hold and post-hoc no-hold (`*`, Barcelona 1,350 at 20% bypass) arms ($n = 20$–$30$ seeds, 4,000–10,000 resamples per Source Data; blanks not run; 360-s closure, 95% bootstrap CI). **c**, Single-factor Barcelona $2 \\times 2$ demand $\\times$ protocol-bundle factorial (0%-bypass slice of the 800-run design; 400 runs shown). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures stratified by blocked-lane count ($n = 100$). **e**, Salt Lake City static approach-level delay changes ($n = 200$) showing marginal (thick) and simultaneous max-$|t|$ (thin) 95% CIs.

### Connected queue endpoints and counterfactual feedback targets

Endpoint definitions separate **local slow-vehicle contact** near an upstream entry from **connected queue extension** ($y_{{\\mathrm{{chain}},25}}$, downstream-seeded $\\le 25$ m, $\\le 15$-m gaps on $E_{{\\mathrm{{crit}}}}$ in $(t_0+60, t_0+1200]$ s; Fig. 5a; Table S7a), neither of which alone proves **upstream intersection blocking**. The two diverge on **79/200** SLC baseline episodes (142 vs 63; 31.5%, AUROC **{ca_slc['cal_auroc']:.4f}**) and **7/200** Barcelona episodes (184 vs 177; 88.5%, AUROC **{ca_bcn['cal_auroc']:.4f}**, $n_0 = 11$). Restricting to legal end-to-end through tracks (excluding Paris's curb drop lane) preserves identical 1-s hits (**{slc_ct['y_v15_strict_through_ext_25m']}/200** SLC, $\\rho = {c2_slc['spearman_ext_through_vs_rho'][0]:.4f}$; **{bcn_ct['y_v15_strict_through_ext_25m']}/200** Barcelona, $\\rho = {c2_bcn['spearman_ext_through_vs_rho'][0]:.4f}$; **{par_ct['y_v15_strict_through_ext_25m']}/200** Paris, {par_dead_chg} dead-end shifts). Inserting junction internal links (+49.99, +3.00, +6.32 m) keeps 1-s counts identical (**63/177/199**), while 5-s sustained counts shift under fixed definitions: pooled **61 → 61** (SLC), **174 → 174** (Barcelona), **199 → 194** (Paris); legal through **{slc_ct['y_v15_strict_through_ext_sust5s']} → {slc_ct['y_v15_phys_int_through_sust5s']}** (SLC), **174 → 174** (Barcelona), **199 → 194** (Paris). SLC's {slc_tm['total']} positives without blocked-link slow traffic first hit {slc_clr_clause}. Paris hits **{par_ct['y_primary_ext_pool_25m']}/200 (99.5%)** and exits dynamic testing. Across four sensing tiers (720 runs; Table S7b), adding blocked-lane count to 6-m loops lifts SLC sustained-contact AUROC (**{slc_lpn_s5:.4f}** vs {slc_loop_s5:.4f}; full-link **{slc_full_s5:.4f}**); Barcelona entry occupancy $\\ge 50\\%$ gives **{bcn_lpn_r50:.4f}** (loops+lanes) and **{bcn_full_r50:.4f}** (full-link+lanes; loops {bcn_loop_r50:.4f}) across 6 test negatives ($74/80$ positive, unranked); Paris separates single-class targets (240/240, 239/240; 80/0 test) from entry occupancy (4/240, unfitted).

In static SLC replays ($n = 200$, density-proxy endpoint, shared 0%-bypass alert mask; Table S8), always metering differs from reference alerting by {pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f} veh-h/event ({fci(pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}) at 0% and leads by **{pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f}** ({fci(pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}) at 20%. Action censoring cuts negative coverage from 92.1% to 81.4%; across 1,000 Monte Carlo draws at the **same nominal $q = 20\\%$** (Table S10, 9-point grid incl. $q = 25\\%$), unweighted probing versus HT-IPW ($w = 1/q$) gives **83.3% vs 90.1%** negative coverage, **90.0% vs 88.5%** surge positive coverage, and **25.2% vs 17.5%** actual actuation (equal nominal probing $\\neq$ equal protection; $q = 100\\%$ gives 92.1% at 0% actuation). On developmental 110-min shifts ($n = 6$; Table S12), $t_5$ CIs for Paris adaptive delay ($+39.4$, $[-12.6, +91.3]$), SLC 20% prior-calibrated ({d_slc2_pri['diff_mean']:+.1f}, {fci(d_slc2_pri['diff_t_ci95'])}) and BCN IPW-15% minus censored ({d_bcn_dp['diff_mean']:+.2f}, $P = 0.156$) span zero, while Paris showed **{d_par_ipw_tw['n_unmetered_disagree_yobs_vs_base']}/{d_par_ipw_tw['n_unmetered']} (26.7%)** unmetered baseline disagreement (**85.1%** unweighted, **46.2%** IPW vs **42.9%** baseline negative coverage; Fig. 5c, right).

In the pre-specified continuous-shift study (1,680 shifts, 960 slots, $n = 20$ histories/stratum; Table S14), common-prefix replay from $t = 0$ evaluates all **2,880/2,880** adaptive arm-events against three pure targets (Fig. 5b–c; Tables S13, S15): external $Y_i(\\bar{{0}})$, fixed-holdout $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ and live-continuation $Y_i(\\mathcal{{H}}_i, 0; \\pi_{{>i}})$ [@murphy2003_dtr]. Because prior actions shift which events are negative (e.g., SLC 0% $\\pi_0$ $n_0 = 153$ vs 155; Barcelona 5 vs 4), same-world contrasts compare two full policies under one target definition (Fig. 5b; Table S15b). Across all three targets, SLC probe-weighted negative coverage stays below 90% (**67.0%–73.0%**): 0% **{_p1(h_s0_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi_cont']['neg_all'])}** (exact $P = {p_s0_ext:.4f}, {p_s0_pi0:.4f}, {p_s0_cnt:.4f}$ vs censored); 20% **{_p1(h_s2_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi_cont']['neg_all'])}** (**{sw_s2_pi0['traj_mean_1dec_pp']:+.1f}** {fci(sw_s2_pi0['traj_t_ci95_1dec_pp'], 1)} pp history mean over censored under $\\pi_0$, exact $P = {sw_s2_pi0['exact_sign_flip_detail']['exact_sign_flip_p']:.4f}$; external $\\bar{{0}}$ $P = {sw_s2_ext['exact_sign_flip_detail']['exact_sign_flip_p']:.4f}$). Barcelona has only 3–6 negatives/320 across 2–3 histories (100% covered). Under augmented probe weighting, all-event continuation-vs-fixed interference is **21/320** (SLC 0%), **15/320** (SLC 20%) and **1/320** (Barcelona), whereas disagreement on **actually probed events** vs $\\pi_0$ is only **1/33** (SLC 0%), **0/26** (SLC 20%) and **0/44** (Barcelona). Crossing $\\alpha_0 < 1/(n_0+1)$ under IPW-20% ($n_0 = 59$), standard augmentation trims SLC alerts (57.8% $\\to$ 54.4%; 52.8% $\\to$ 48.8%) and slightly lifts $\\pi_0$ negative coverage ({_p1(h_s0_cap['world_homogeneous_pi0']['neg_all'])} $\\to$ {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])}; {_p1(h_s2_cap['world_homogeneous_pi0']['neg_all'])} $\\to$ {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])}); Barcelona has zero negative probes (65.0% both).

![Fig5](figures_v19/Fig5.pdf)
**Figure 5 | Connected queue geometry, coverage step-down and unmixed counterfactual targets.** **a**, Top: single-seed gap rule ($[1, 6]$ vs $[24, 29]$ m cut by 18-m gap) and Paris legal through connections (1 → 0, 2 → 1; curb drop lane excluded). Bottom: four plotted endpoint tiers ($n = 600$ baseline episodes; asterisk on Paris* marks pre-specified stop under the class-balance rule) comparing local slow-vehicle contact, primary external-edge pooled connected queue, legal through-lane external and internal-link-inclusive pooled 1-s counts (internal-link legal through-lane matches identically at 1 s and is tabulated alongside 5-s sustained counts—SLC 60→59 through, Paris 199→194—in Supplementary Table S7a and Source Data). **b**, Order-dependent negative-coverage step-down for augmented probe-weighted calibration separating state-restore differences from target unification with exact integer fractions. **c**, Left: three unmixed all-event counterfactual targets ($n = 20$ independent histories; annotations show $\\pi_0 - \\bar{{0}}$ in pp). Right (dashed frame): developmental Paris 0% ($n = 6$, $\\rho \\ge 0.45$).

### Traffic cost of learning, same-ledger dynamics and approach-level incidence

In Barcelona simulations, **withholding protection to observe feedback incurs large cross-window and cross-approach delay costs even with zero label flips across all 44 actual probes (`0/44` vs $\\pi_0$)** (Fig. 6a–d; Tables S16–S17). Relative to censored adaptation, 20% holdout probing adds **${bcn_tot:+.2f}$ veh-h per 90-min shift** ({fci(tbc['total_diff']['t_ci95'], 2)} $t_{{19}}$ CI; exact Wilcoxon $P = {fmt_p_inline(tbc['total_diff']['wilcoxon_p'])}$; $n = 20$; leave-one-out $+12.53$ to $+15.92$; 17 positive, 2 negative, 1 zero). Under this **single comparator (probe-weighted minus censored)**, $+13.96$ veh-h/shift splits identically across approaches into **${bcn_ma_ic['diff_mean_vehh']:+.2f}$** (sim. max-$|t|$ {fci(bcn_ma_ic['simultaneous_max_t_ci95_vehh'], 2)}, $P = 0.0028$) on the **affected arterial**, **${bcn_cc_ic['diff_mean_vehh']:+.2f}$** (sim. {fci(bcn_cc_ic['simultaneous_max_t_ci95_vehh'], 2)}, $P = 1.64 \\times 10^{{-4}}$) on the **critical cross-street**, and **${bcn_up_ic['diff_mean_vehh']:+.2f}$** (sim. {fci(bcn_up_ic['simultaneous_max_t_ci95_vehh'], 2)}, marg. {fci(bcn_up_ic['marginal_t19_ci95_vehh'], 2)}, spanning zero) on the **upstream cross-street** ($5.74 + 5.19 + 3.03 = 13.96$; Fig. 6d). Partitioning action differences into probe overrides ($P = {tb['n_P_slots']}$) and other differences ($E = {tb['n_E_slots']}$, 2/20 histories), symmetric Shapley allocation [@shapley1953_value] assigns **${bcn_sh_p:+.2f}$** ({fci(tbc['shapley_probe']['t_ci95'], 2)}, $P = {fmt_p_inline(tbc['shapley_probe']['wilcoxon_p'])}$) to probes and **${bcn_sh_e:+.2f}$** ({fci(tbc['shapley_adapt']['t_ci95'], 2)}, $P = {fmt_p_inline(tbc['shapley_adapt']['wilcoxon_p'])}$) to other decisions (forward $\\mathrm{{other}}\\mid\\mathrm{{probe}}$ **${bcn_fwd_e:+.2f}$**; augmented and capped share identical Barcelona actions). Salt Lake City $t_{{19}}$ intervals span zero: 0% **${ts0c['total_diff']['mean']:+.2f}$** ({fci(ts0c['total_diff']['t_ci95'], 2)}; probes **${ts0c['shapley_probe']['mean']:+.2f}$**, other **${ts0c['shapley_adapt']['mean']:+.2f}$**); 20% **${ts2c['total_diff']['mean']:+.2f}$** ({fci(ts2c['total_diff']['t_ci95'], 2)}; **${ts2c['shapley_probe']['mean']:+.2f}$** vs **${ts2c['shapley_adapt']['mean']:+.2f}$**).

Evaluating $J(h; a)$ (indexed by scheduled departure time, including unentered vehicles, truncated at $H = 5,400$ s) at $t_1 = t_{{\\mathrm{{issue}},p}}$, $t_2 = \\min(5399, t_{{0,p}}+1200)$ and $H$ resolves **when** probing delay accrues (Fig. 6b; Methods; Table S16b–c). On Barcelona, single-probe perturbations sum to **${bcn_in_j:+.2f}$ veh-h** in $(t_1, t_2]$ (19 min to onset $+20$ min) and **${bcn_po_j:+.2f}$** in $(t_2, 5400]$ (sum **${bcn_sp_sum:+.2f}$**; multi-probe **${bcn_mu_tot:+.2f}$** [$P = {fmt_p_inline(tbc['multi_jpos_total']['wilcoxon_p'])}$; **${bcn_mu_in:+.2f}$** vs **${bcn_mu_po:+.2f}$**] plus forward other **${bcn_fwd_e:+.2f}$** gives **${bcn_tot:+.2f}$**). In an exploratory paired readout across unequal windows (cumulative delay, not intensity), post-window exceeds in-window by **${pvi_bcn['post_minus_in_mean']:+.2f}$ veh-h/shift** ({fci(pvi_bcn['formula_t19_ci95'], 2)}; SLC spans zero). Demand **scheduled to depart after $t_2$ (including unentered vehicles)** bears **${bcn_coh_post:+.2f}$ veh-h** (**{coh_d['pct_of_single_probe_full_shift_11_37']:.1f}%** of $+11.37$; {coh_d['pct_of_single_probe_post_window_9_86']:.1f}% of $+9.86$; {coh_d['pct_of_full_policy_shift_diff_13_96']:.1f}% of $+13.96$). Over 60–90 min, probing sustains higher 30-s halted queues (critical cross $+3.13$, upstream arterial $+1.98$, upstream cross $+1.41$, critical $+0.58$) plus system-wide unentered ($+4.18$) and running ($+13.39$) vehicles (60/60 bins on critical cross, unentered and running; Fig. 6b)—carryover compounded across subsequent blockages and cycles.

Relative to **fixed timing** ($n = 20$; Fig. 6c; Table 2; Table S14), Barcelona metering still saves corridor delay: always metering and ex-ante ($C_{{\\mathrm{{cal}}}} = -5.30$, 100% acted) save **$-93.16$ veh-h/shift ($-14.52\\%$, $P = 2 \\times 10^{{-6}}$, 20/20)**, censored saves **$-56.35$**, and probing saves **$-42.40$** (trailing always metering by **$-50.76$**). On SLC 0% ($p_{{\\mathrm{{thr}}}} = 0.020$, 97.8% acted), ex-ante saved **$-225.09$ ($-21.86\\%$)** vs always metering **$-233.77$ ($-22.70\\%$; diff. {s0_alw_ex['diff_mean']:+.2f}, $P = 0.938$)**. On SLC 20%—reusing the 0% model ({sh_flp}/100 flips; AUROC {sh_b0['auroc']:.4f} $\\to$ {sh_b2['auroc']:.4f}; Brier {sh_b0['brier']:.4f} $\\to$ {sh_b2['brier']:.4f}; Table S18)—single-event $C_{{\\mathrm{{cal}}}}$ jumped 22-fold ($+1.09 \\to +23.79$ veh-h; 35-fold above $+0.67$ median) while $G_{{\\mathrm{{cal}}}}$ fell ($+53.61 \\to +35.04$); in $p_{{\\mathrm{{thr}}}} = C/(G+C)$ (stored {p_st:.6f}), swapping $C$ alone gives {p_sw_c:.4f} vs {p_sw_g:.4f} for $G$. Withholding 46.9%, ex-ante averaged **$+61.50$ veh-h** vs always metering **$-119.36$** (diff. **$-180.86$**, $[-313.58, -48.14]$, $P = 0.0042$).

Switching the approach comparator to **fixed timing** or **always metering** further separates harm (Fig. 6d; Table S17). On SLC 0%, selective arms achieve **5/5** simultaneously strictly negative class means vs fixed timing (always metering 3/5; class averages, not per-traveler guarantees), dropping to **0/6** at 20%. On Barcelona 0%, selective arms add strictly positive simultaneous delay on **upstream cross-streets** vs fixed timing—**${bcn_up_cen['diff_mean_vehh']:+.2f}$** ({fci(bcn_up_cen['simultaneous_max_t_ci95_vehh'], 2)}; Holm $P \\approx 0.0655$) censored and **${bcn_up_ipw['diff_mean_vehh']:+.2f}$** ({fci(bcn_up_ipw['simultaneous_max_t_ci95_vehh'], 2)}) probe-weighted—vs no shift under always metering (**${bcn_up_alw['diff_mean_vehh']:+.2f}$**, {fci(bcn_up_alw['simultaneous_max_t_ci95_vehh'], 2)}), giving a secondary paired contrast of **${bcn_up_ia['diff_mean_vehh']:+.2f}$ veh-h** (sim. {fci(bcn_up_ia['simultaneous_max_t_ci95_vehh'], 2)}, marg. {fci(bcn_up_ia['marginal_t19_ci95_vehh'], 2)}) for probe-weighted vs **always metering**.

![Fig6](figures_v19/Fig6.pdf)
**Figure 6 | Probing cost allocation, same-ledger dynamics, shift outcomes and approach-level incidence.** **a**, Symmetric two-factor Shapley allocation ($\\phi_P$ probe overrides, $\\phi_E$ other action differences, $I_{{PE}}$ interaction; $H = 5,400$ s, $n = 20$ histories, $t_{{19}}$ 95% mean CI; comparator: censored adaptation) for Barcelona 0% (left; 44 actual probes with 0/44 label disagreement vs fixed-holdout $\\pi_0$) and Salt Lake City (right). **b**, Top: Barcelona 0% event timeline and exact same-ledger cumulative excess-delay difference $\\Delta J(h)$ versus censored adaptation on a 60-s grid (shaded band: $t_{{19}}$ 95% CI on total; exploratory paired single-probe post minus in $= +8.35$ $[+2.87, +13.83]$ veh-h/shift). Bottom: full-policy 30-s mean halted-vehicle (link groups) and system-wide unentered waiting-vehicle differentials across the 90-min shift (dotted lines: 4 non-overlapping blockages with independent $\\pm 30$ s jitter around nominal $600+900k$ s onsets). **c**, Full-policy shift delay changes versus fixed timing ($n = 20$ histories, $t_{{19}}$ 95% CI). **d**, Barcelona 0% approach-level delay shifts versus fixed timing (simultaneous max-$|t|$ 95% CIs); callout separates the same-comparator decomposition (Probe − Censored: $+5.74$ affected arterial $+5.19$ critical cross $+3.03$ upstream cross $= +13.96$) from the secondary upstream cross-street contrast versus always metering ($+5.73$). `Source_Data_Fig6.csv` includes the archived 20-history paired differences ($0.001$ veh-h/shift resolution) for Barcelona $+13.96$ plus plotted summary points and intervals for all panels.

**Table 2 | Policy trade-offs across evaluated scenarios and comparison regimes (direct paired contrasts shown explicitly; delay differences in veh-h/shift for shifts and veh-h/event for static replays unless marked %).**

| Scenario & regime | Eval. unit ($n$) | Always meter | Selective / ex-ante arm | Direct paired contrast | Key trade-off / unfavorable outcome |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay ($\\rho \\ge 0.45$) | Events ($100$) | $+3.43\\%$ | Ref. $\\{{1\\}}$ $+1.57$ veh-h | Fixed timing lower | All metering increases delay ($+0.5$–$+3.4\\%$) |
| Paris 0% dev. shifts ($\\rho \\ge 0.45$) | Histories ($6$) | $+2.30\\%$ ($t_5$ spans 0) | IPW-15% $+3.95\\%$ ($t_5$ spans 0) | Unmet. disagr. 26.7% | Realized neg. cov. 85.1% vs base 42.9% |
| BCN 1,350 fixed 360-s | Seeds ($20$) | Fixed $+0.74\\%$ (20%); Soft $+0.93\\%$ (20%), $+6.64\\%$ (0%) | Post-hoc no-hold $-0.73\\%$ (20%) | Bundle-sensitive | Wave-hold $>0$; Grégoire $+9.6$–$+10.2\\%$ |
| BCN 1,875 static ($n=100$) | Events ($100$) | Soft hold $-6.39\\%$ | 2L $-10.2\\%$; 3L $-8.8\\%$ | 4L $-2.88\\%$ (spans 0) | No-hold $+5.4$–$+13.0\\%$; cap 37–46% |
| BCN 1,875 pre-spec. shifts | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | Ex-ante $-14.52\\%$; Probe $-6.61\\%$ | Probe−Cens. $+13.96$ ($+5.74/+5.19/+3.03$) | 0/44 probe flips vs $\\pi_0$; up. cross $+5.73$ vs Alw. |
| SLC 0% static replay | Events ($200$, 1 path) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | Alw.−Ref. $-3.25$ (spans 0) | Fixed hold $B_A$ flips ($+5.31 \\to -29.54$) |
| SLC 0% pre-spec. shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | Ex-ante $-21.86\\%$; Probe $-15.01\\%$ | Alw.−Ex. $-8.68$ ($P=0.94$) | 5/5 app. $<0$ (sel.); $\\pi_0$ neg. cov. {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} |
| SLC 20% static replay | Events ($200$, 1 path) | $-22.63\\%$ ($-39.14$) | Ref. $\\{{1\\}}$ $-8.34\\%$ ($-14.42$) | Alw.−Ref. $-24.72$ ($<0$) | Incident-free $\\mathrm{{PPV}}^*$ to 53.4%; 180 s 80.34% |
| SLC 20% pre-spec. shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | Ex-ante $+6.85\\%$; Probe $+2.69\\%$ | Alw.−Ex. $-180.86$ ($P=0.004$) | 0/6 app. $<0$; right-tail $C_{{\\mathrm{{cal}}}}$ ($+23.79$ vs $+0.67$) |

## Discussion

### Learning costs persist even when binary labels do not flip

Withholding arterial protection to observe an unmetered outcome imposes cross-window and cross-approach delay costs even when binary indicators never flip. Spillback controllers mitigate congestion [@noaeen2021_spillback; @han2024_field_spillover], dual traffic control couples signals with flow-sensitivity estimation [@huang2016_dualcontrol], feedback theory separates stimulus from objectives [@heydecker2004_feedback], and selective-label or switchback studies balance exploration against utility [@lakkaraju2017_selective; @wei2021_selective_labels; @bojinov2023_switchback]. On Barcelona, 44 actual probes produced **0/44** label disagreements against $\\pi_0$ yet added **$+13.96$ veh-h/shift** over censored updating—because binary arrival misses waiting shifted onto later scheduled departures ($+9.86$ vs $+1.51$; $+7.00$ post-$t_2$) and competing approaches ($+5.74$, $+5.19$, $+3.03$).

### Evaluation protocol before fixed city thresholds

What transfers across cities is a **four-step evaluation protocol**, not fixed green splits: before withholding protection to learn, operators should (i) anchor queue endpoints on legal through-lanes and specify what sensor confirms the label and when (withholding control does not automatically supply a queue-tail sensor); (ii) separate external, fixed-holdout ($\\pi_0$) and continuation ($\\pi_{{>i}}$) targets [@murphy2003_dtr]; (iii) track scheduled-departure delay past the observation cutoff on one ledger; and (iv) audit every approach under the same comparator [@arora2026_nc]. Against fixed timing, Barcelona metering still saved $-42.40$ to $-93.16$ veh-h/shift while shifting $+3.86$–$+6.89$ onto upstream cross-streets under selective triggering ($+5.73$ above always metering).

### Break-even direction, selection heterogeneity and skewed costs

Evaluating $B(p) = (G+C)p - C$ at both endpoints shows why classifier precision cannot universally govern metering: when $G < 0$ and $C < 0$, higher precision algebraically lowers expected benefit ($p < 39.03\\%$ at 120 s), while selective triggering reverses pool-average thresholds ($+5.31$ vs $-29.54$ veh-h on SLC 0% fixed hold) and skewed false-positive costs ($+23.79$ mean vs $+0.67$ median on SLC 20%) inflate thresholds. Augmented quantiles turn conservative once $\\alpha_0 < 1/(n_0+1)$, slightly lifting SLC $\\pi_0$ negative coverage ($66.0\\% \\to 67.1\\%$; $69.3\\% \\to 71.4\\%$), yet coverage stays below 90%.

### Scope and generalizability

Empirical archives establish propagation components and retrospective detection rather than an in-road control loop: California uses 5-min freeway loops with variable 10–470 min $[t_0+10, t_0+2\\Delta)$ follow-up and archive-derived ends; trajectories test Peachtree official logs (0/148 first crossings) and Lankershim stop-to-move release (0/246); UDOT shows advance-detector lags; Paris shows a 1-h narrow-shadow reversal ($-8.72$ pp); Austin has $n = 50$ pairs. Policy contrasts are SUMO counterfactuals across three mapped corridors rather than randomized field switchbacks [@arora2026_nc] or before–after field deployments [@han2024_field_spillover], assuming contemporaneous dispatch at $t_0+60$ s and simulator-confirmed labels when $A_i = 0$ (scheduled motorized demand omits pedestrians, transit and unmodeled diversion; 10 static single-event collision warnings, Table S20). Barcelona 1,874.9 veh h$^{{-1}}$ scales daily counts via $K = 0.070$; SLC 20% reused the 0% model; learning-based controllers were excluded; the 40-city map is geometric.

## Methods

### Two-front kinematic bounds and formal checks

Under a triangular fundamental diagram (free-flow speed $v_f$, backward release speed $w > s > 0$, jam density $k_b$, critical density $k_c$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L$ yields tail speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$ [@taylor2017], reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. The queue has not reached $L$ by reopening iff $\\Phi < 1$, and contacts $L$ strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff both $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ yields $x^* < L$ without arrival). Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$; when $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$. Twenty-nine finite integer- or rational-scaled algebraic identities—including the integer equivalence and numerical counterexample for Proposition 29, selection discrepancy, two-factor Shapley summation [@shapley1953_value], cumulative cutoff telescoping and paired window-contrast variance—were checked in Lean 4; formal checks verify algebraic identities only, not continuous-time PDE trajectories, field traffic, coverage or control stability (Supplementary Table S1).

### Empirical archives and outward-rounded gate checks

**NGSIM trajectories.** Raw 0.1-s vehicle trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min session baselines (resolving 1,659 identifier collisions) and bridged across intra-intersection links. At each 0.1-s frame, slow vehicles ($v \\le 1.5$ m s$^{{-1}}$, front bumper $\\ge -3$ m) were chained upstream from the downstream-most lead vehicle within 45 m of the stop line across $\\le 15$-m gaps; reported cycle growth is **post-release maximum tail minus full pre-release maximum tail** (not instantaneous at-release change). **Peachtree** cycles ($n = 148$ union; post-release to next red) aligned directly to official FHWA signal phase logs; on 542 ambiguous-length entities, every 0.1-s frame was checked in double precision ($\\varepsilon = 10^{{-9}}$ m outward margin) against the $[L-10, L+60]$ m rear-bumper admission gate before computing outward-rounded mixed-assignment count enclosures (Supplementary Table S6). For **Lankershim** ($n = 246$), our analysis did not use cycle-by-cycle executed signal logs and instead identified release from trajectory stop-to-move transitions (author heuristic: sustained stop $\\ge 85\\%$ over 10 s to resumed movement $\\ge 50\\%$ over 2 s, post-release window extending to the next stop or at most 45 s). Virtual 6-m vehicle-body loops evaluated a 25% occupancy rule over 0.1–300 s bins, leaving empty-denominator false negatives undefined.

**UDOT Signal 7181.** May 2018 high-resolution logs [@smaglik2007; @samandar2023] joined to the signal configuration workbook provided 5,471 weekday evening cycles (zero active preemptions). Advance-detector crossings used a causal 5-s trailing occupancy threshold $\\ge 0.60$, with day and day-by-approach clustered permutation tests (within-cluster weighted differences) reported separately from pooled risk differences and their cluster-bootstrap 95% CIs. Five conservation models ($v_f = 17.88$ m s$^{{-1}}$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, $\\Delta x_{{\\mathrm{{eff}}}} = 28.96/29.72$ m, CFL $\\le 0.618$) received identical CTM-admitted inflow (shared cap 3.9516% May 1–18 with 1.3417 veh [0.0012%] extra LTM rejection; 3.864% May 21–31 with zero extra; mass error $\\le 3.7 \\times 10^{{-10}}$); lumped/point-queue stop-zone proxies use $\\min(1, Q/K_{{\\mathrm{{zone}}}})$ alongside whole-link sensitivity (Supplementary Note 4).

**Municipal archives.** California 5-min freeway records [@gou2025_traffident] spanned five months (May and October 2023; May, October and November 2024; 72,348 retrospectively admitted mother incidents and 67,249 matched pairs for onset-indexed propagation in Fig. 2, plus 13,969 held-out November 2024 forecasting alerts in Fig. 3). Each incident maps to the second upstream same-direction loop station (first station $\\le 2.4$ km, inter-station spacing $\\ge 350$ m, second station $\\le 6.5$ km), benchmarked against the prior month's same weekday/weekend and 5-min slot median speed $v_0$ and 90th-percentile occupancy $o_{{90}}$ (speeds in mph). Valid slots require $v > 0.5$ and $v_0 > 15$ mph; a speed-drop hit requires $v < \\min(0.75 v_0, 45)$, $v_0 - v \\ge 12$ mph, and at least one of occupancy $> \\max(o_{{90}}, 0.08)$, $v < 35$ mph, or occupancy unavailable (disclosing the missing-occupancy relaxation). Raw records were admitted by final archived duration ($\\Delta \\in [10, 240]$ min) and remaining month-end window, merged by union-find clustering using final archived end times on the 5-min grid (archive-derived end, not a field reopening record) and re-filtered to 10–240 min. In November 2024, 14,333 admitted incidents minus 364 pre-issue drops yielded 13,969 alerts at fixed $t_{{\\mathrm{{issue}}}} = t_0 + 10$ min (9 with partial pre-issue missingness); over the variable target window $[t_0 + 10,\\, t_0 + 2\\Delta)$ (**10–470 min**), the first valid hit confirms $Y = 1$ at $t_{{\\mathrm{{hit}}}} + 1$, whereas $Y = 0$ is confirmed at $t_0 + 2\\Delta$ only when valid coverage is $\\ge 75\\%$ (otherwise censored: $M = 37, 44, 29$ across May, Oct, Nov 2024; catalog incident type lacks a verified arrival timestamp). Propagation comparisons run from $t_0$ with completeness through $t_c + \\max(60\\text{{ min}}, \\Delta)$ (Supplementary Note 2). Hourly Paris records (`comptages-routiers-permanents`, `chantiers-perturbants`) used past 45-day baselines ($n = 149$ pairs, 62 day clusters; exact two-sided McNemar test). Austin 15-min Bluetooth segment average-speed records flagged drops $\\ge 5$ mph below weekday/weekend baselines after excluding 187 incident-overlapped comparison windows ($n = 50$ pairs, inferred directions). December 2024 Barcelona weekday gauging supplied stations 4073 (27,013 veh day$^{{-1}}$), 4063 (26,556 veh day$^{{-1}}$; mean $\\times 0.070 = 1,874.9$ veh h$^{{-1}}$) and 4047 (19,388 $\\times 0.070 = 1,357.2$ veh h$^{{-1}}$).

### Conformal calibration, queue-extension endpoints and counterfactual replay

**California replay versus SUMO adaptive calibration.** The two online calibration pipelines differ explicitly (Supplementary Table S3). On California ($n = 13,969$ Nov alerts; $M = 37, 44, 29$ censored across May, Oct, Nov 2024), pairwise rank-swap sweeping computes exact minimum and maximum fixed-model AUROC across each month's $2^M$ completion space without brute-force enumeration; delayed two-sided Mondrian calibration ($\\gamma = 0.01$, no probing) uses empirical “higher” quantiles ($1 + \\lceil(n_y - 1)(1 - \\alpha_{{t,y}})\\rceil$ 1-indexed). In SUMO continuous shifts ($\\gamma = 0.04$, clip $[0.001, 0.999]$), class levels $(\\alpha_0, \\alpha_1)$ and the delayed feedback queue initialize once per 4-shift history and carry across shifts on cumulative shift time while traffic resets per shift. Class-$y$ thresholds use split-conformal rank $k = \\lceil(n_y + 1)(1 - \\alpha_{{t,y}})\\rceil$, returning $1.0$ when $k > n_y$ under standard augmentation and $s_{{(n_y)}}$ under capping (Supplementary Algorithm S2); updates apply $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\gamma w_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{C}}(x_i)]))$ upon label maturation ($T_{{\\mathrm{{avail}}}} \\le T_{{\\mathrm{{issue}}}}$), alerting strictly when $\\hat{{C}}_i = \\{{1\\}}$, with holdout probing ($q = 0.20$) applied exclusively to singleton $\\{{1\\}}$ alerts and updated with Horvitz–Thompson weight $w_i = 1/q$ [@horvitz1952].

**Simulation suites, endpoints and three-tier information taxonomy.** Cumulative primary SUMO experiments total **{tot_runs:,} runs** across developmental and pre-specified stages (plus 1,000 auxiliary exogenous-alert runs and separately tabulated same-seed counterfactual replays; not independent samples; Supplementary Table S20). The primary connected-queue endpoint $y_{{\\mathrm{{chain}},25}}$ tracks vehicles moving $\\le 1.5$ m s$^{{-1}}$ on ordered external critical-approach edges $E_{{\\mathrm{{crit}}}}$ during $(t_0 + 60,\\, \\min(T_{{\\mathrm{{end}}}}-1,\\, t_0 + 1200)]$ s, seeded exclusively from the single downstream-most slow vehicle $\\le 25$ m from the stop line and chained upstream across $\\le 15$-m gaps to $\\le 25$ m of the upstream entry ($d_r = d_f + \\mathrm{{len}}$; 5-s sustained requires all 5 consecutive seconds inside the post-issue window; Supplementary Algorithm S1). Secondary audits restrict same-lane chains to legal end-to-end road-network through tracks (excluding dead-end drop lanes) and insert exact junction internal lengths and internal-lane slow vehicles. Information availability separates three roles: (i) **issue-time inputs** (10-s link/detector summaries plus assumed contemporaneous dispatch at $t_0 + 60$ s: damaged lane count and active blockage status, without future duration); (ii) **online feedback measurement** (when $A_i = 0$, the simulator-confirmed vehicle-by-vehicle label $y_{{\\mathrm{{obs}},i}}$ matures at $\\min(t_{{\\mathrm{{hit}}}}, t_0+1200)$ s—field holdout does not automatically supply such a sensor); and (iii) **offline counterfactual evaluation labels** ($Y_i(\\bar{{0}}), \\pi_0, \\pi_{{>i}}$). Stage 1 ($n = 1,100$ runs) fit five-fold L2 logistic models at $t_0 + 60$ s; SLC 20% reused the 0% model while estimating $(G_{{\\mathrm{{cal}}}}, C_{{\\mathrm{{cal}}}})$ on 20%-bypass calibration pairs ($p_{{\\mathrm{{thr}}}} = C_{{\\mathrm{{cal}}}} / (G_{{\\mathrm{{cal}}}} + C_{{\\mathrm{{cal}}}})$; Table S18). Admission required $\\ge 5$ training and $\\ge 1$ calibration events per class (SLC 41/59, Barcelona 89/11; Paris stopped at 100/0). Stage 2 executed **20 independent adaptive histories** per eligible stratum (separate seeds across strata) $\\times$ 4 sequential 90-min (5,400-s) shifts (shifts 0–1 factors $[0.85, 1.15]$, shifts 2–3 surge $[1.00, 1.30]$) $\\times$ 4 **non-overlapping** blockages ($\\Delta \\in [60, 480]$ s; independent $\\pm 30$ s jitter around nominal $600+900k$ s onsets giving 840–960 s spacing and $\\ge 360$ s separation, with overlapping 1,200-s outcome windows and carryover; actuation at $t_{{\\mathrm{{act}}}} = t_0 + 70$ s) across 7 arms (1,680 shifts).

**Counterfactual replay and same-ledger decomposition.** Because serialized state reloads introduced stochastic divergence on same-policy controls (Table S13), unmixed three-world evaluation replayed all $n = 2,880$ adaptive arm-events from $t = 0$ with identical seeds, demand files, shift-start calibration states and realized prefix actions $A_{{<i}}$ (reusing parent labels whenever realized actions match through $\\tau_{{\\mathrm{{hor}},i}}$ under $\\pi_0$ or when $A_i = 0$ under $\\pi_{{>i}}$; under forced holdout of an alerted slot in $\\pi_{{>i}}$, probing arms push matured errors with $w_i = 1/q$ whereas the censored arm suppresses the update; Supplementary Algorithm S2). For same-ledger decomposition across all 480 pair-shifts, differing slots between censored ($a^C$) and probing ($a^I$) action vectors were partitioned into $P$ and $E$ and evaluated over $H = 5,400$ s (telescoping $\\le {res_up}$, approach-class sum $\\le {cls_up}$; Table S16) under

$$J(h; a) = \\frac{{1}}{{3600}} \\sum_{{i : t_{{\\mathrm{{dep}}, i}} < h}} \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}(a), h) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, h - t_{{\\mathrm{{dep}}, i}}\\right)\\right),$$

where $t_{{\\mathrm{{dep}}, i}}$ is each vehicle's **scheduled departure (attempted entry) time** (including unentered vehicles, truncated at $H = 5,400$ s). Independent increments at $t_1 = t_{{\\mathrm{{issue}},p}}$, $t_2 = \\min(5399, t_{{0,p}}+1200)$ and $H$ recover full-shift excess delay ($J(5400) = D$), multi-probe interaction $M(h)$, signed excess delay $J_{{\\mathrm{{sig}}}}(h)$ and approach-class sums $\\sum_c J_c(h) = J(h)$.

### Microscopic control, green-time mapping, statistical inference and 40-city OSM audit

All SUMO [@sumo2018] runs used decoupled paired departure schedules (`time-to-teleport = -1`). Dynamic lane blockages capped affected lanes to $0.001\\,\\mathrm{{m\\,s^{{-1}}}}$ over $[t_0, t_0 + \\Delta)$ and restored nominal speed limits at $t_0 + \\Delta$. Signed Varaiya (Eq. 21) [@varaiya2013] and capacity-aware Grégoire (Eq. 5, Alg. 1; $m = 2$, work-conserving tie-break) [@gregoire2015] are specified in Supplementary Note 3. State-based recovery detection reads a ~10-s lagged buffer, suppresses exit during the first 30 s of actuation ($t < t_{{\\mathrm{{act}}}} + 30$ s), and ends the active phase once the **20-s trailing mean** of lagged incident-link speed ($\\ge 0.50 v_{{\\mathrm{{ff}}}}$), the **20-s trailing mean** of lagged **storage-ratio density** ($\\rho \\le 0.25$, vehicle count divided by $7\\,\\mathrm{{m/veh}}$ storage, not loop occupancy), and the **instantaneous** lagged halted count ($\\le 2$) persist jointly for 15 consecutive seconds, OR until the safety timeout at $t_0 + 660$ s measured from **incident onset** (reached on 98/320 Always/Ex-ante, 83/207 Censored and 64/164 Probe-weighted Barcelona shift actuations; Table S14); active exit enters a **post-recovery hold phase** (60 s SLC, 28 s Barcelona; 24 s configured Paris) before full return to nominal timing. During active or hold phases ($A_i = 1$), green-time actuation updates every 1 s using nominal cycle/green plans $(C, g_{{\\mathrm{{main}}}}, g_{{\\mathrm{{cross}}}}, y, a_r, g_{{\\min}}) = (108, 62, 36, 3, 2, 12)$ s (SLC), $(80, 50, 20, 3, 2, 12)$ s (Paris) and $(90, 52, 28, 3, 2, 12)$ s (Barcelona), total green $G_{{\\mathrm{{tot}}}} = g_{{\\mathrm{{main}}}} + g_{{\\mathrm{{cross}}}}$, and upstream intensity $h_d = \\mathrm{{clip}}((0.65 - \\rho_{{\\mathrm{{up}}}})/0.40, 0, 1)$ (multiplied by $0.35$ during hold when $\\rho_{{\\mathrm{{crit}}}} < 0.22$). Whenever $h_d > 0.02$, upstream signals (hop weights $1.0$ and $0.72$) cut toward $\\max(g_{{\\min}}, \\mathrm{{round}}(0.20\\,G_{{\\mathrm{{tot}}}}))$, and the local signal (when active or $\\rho_{{\\mathrm{{crit}}}} > 0.35$) cuts at $0.75\\,h_d$ toward $\\max(g_{{\\min}}, \\mathrm{{round}}(0.45\\,G_{{\\mathrm{{tot}}}}))$; SLC trims only the affected direction via an affected-yellow/opposing-green transition bounded by $g_{{\\max}}$, whereas one-way Barcelona and Paris apply symmetric splits (exact formulas and a hand-checkable worked trace appear in Supplementary Note 2). Single-event CIs use 10,000 paired bootstrap resamples (4,000 for 10 archived hold/no-hold arms in Fig. 4b, $n = 20$–$30$, noted per bar in Source Data) alongside two-sided Wilcoxon signed-rank tests (asymptotic normal approximation when discordant pairs $> 50$ or exact mid-rank sign-flip enumeration under paired-difference symmetry on small tied samples). Approach-level analyses report marginal and simultaneous max-$|t|$ studentized CIs plus Holm–Bonferroni Wilcoxon $P$-values. Dynamic adaptive CIs cluster strictly by independent calibration history ($n = 6$ developmental $t_5$; $n = 20$ pre-specified $t_{{19}}$; Farey(16) reduced rational per-history ratios in Table S15). For the 40-city OpenStreetMap audit (`trunk`, `primary`, `secondary`, `tertiary`; ramps excluded; $4 \\times 4$ km local projection, Liang–Barsky clipped), directed signal chains enforce `oneway` and roundabout tags with deflection $\\le 45^\\circ$ at multi-successor branches, and degree-2 vertices were collapsed before computing cluster-induced weakly connected components [@boeing2025].

## Data availability

Public empirical archives are available at USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796; project repository https://github.com/XAITraffic/XTraffic; author dataset portal https://www.kaggle.com/datasets/gpxlcj/xtraffic/; evaluated months May and October 2023 and May, October and November 2024) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`), City of Austin Open Data (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`: `f24b813b-f7ca-44fa-98e8-62efb35e72c5`, `5b2c39d8-2f51-4fc5-9478-a479b77f9a48`) and OpenStreetMap via Overpass API. Un-subsampled Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig6.csv`, `Source_Data_FigS1_osm40.csv`—containing all 40 cities across all four spacing scales alongside the 20-city panel-b display subset—and `Source_Data_Fig6.csv` containing archived $0.001$-veh-h/shift 20-history paired differences for the primary Barcelona $+13.96$ contrast plus same-comparator approach contrasts and plotted summary points/intervals for all panels) and `Source_Data_Dictionary.csv` accompany this article. Within a complete archive, the compact numerical summaries, Natural Earth 110-m land geometry and bibliography registry regenerate all manuscripts, tables and figures offline; reproducing raw empirical preprocessing, per-shift microscopic trajectories for secondary CIs or raw SUMO dynamic rollouts additionally requires the archived public inputs and Eclipse SUMO 1.25.0 runtime.

## Code availability

Simulation scripts, movement-level pressure controllers, single-seed queue-extension, legal through-lane and internal-link operators, recovery-exit modules, common-prefix counterfactual replay and same-ledger cumulative cutoff decomposition scripts, exact unrounded Table S15 audit scripts, double-precision NGSIM gate checks, directed OpenStreetMap simplification scripts, Lean 4 formal proofs, automated verification tests and figure builders are archived in the project repository for reviewer access and public archival deposit upon publication.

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
