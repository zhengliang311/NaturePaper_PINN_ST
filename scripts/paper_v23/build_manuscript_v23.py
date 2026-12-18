#!/usr/bin/env python3
"""Build Nature Cities v23.0 Manuscript Markdown (`paper/manuscript_v23_nature_cities.md`).

Targeted zero-new-simulation pre-submission revision addressing every finding of
GPT-6.3 Astra's 20-section independent review of commit `b9a0acd` (`v22.0`, Q01-Q12):
  - Title & Abstract refocused on delayed traffic costs of probing for urban queue spillback,
    explicitly reporting 37/44 Barcelona probes already hitting the 1-s queue threshold before
    earliest actuation enablement (t_0 + 70 s), critical cross-street first-window load, and
    7.00 [1.86, 12.15] of 9.86 post-window veh-h/shift falling on later-departing trips.
  - Fig. 1a overview timeline placed upfront (t_0 -> +60 s -> (+60,+70] s -> +70 s -> +1,200 s
    -> 5,400 s shift end), followed by two-front kinematics (1b), NGSIM (1c), UDOT (1d) and
    five-model matched-inflow RMSE (1e).
  - California 2x2 conformal table & Fig. 3c add uniquely reconstructed singleton {1} alarm
    recall (40.22% static [502/1,248] vs 36.94% delayed [461/1,248]), separate static rank-92
    from delayed rank-91 finite-sample quantile rules (dropping "matched by"), fix AUROC subject
    attribution, and separate dual windows ([t_0, t_0+2*Delta) hit vs t_c+max(60m,Delta) 75%).
  - Stage-2 pre-actuation observability panel (Fig. 5b) and monotonicity logic (at most 7
    unresolved BCN probes; 176/208 = 84.6% BCN singleton alerts vs 18.4% / 27.6% SLC); retracts
    overclaim that stateful carryover breaks Yang et al. (ICLR 2026) semi-bandit guarantees;
    cites van Geloven et al. (2020) for prediction-under-interventions estimands.
  - Exploratory interaction I = +3.66 tagged exploratory on first mention; dual terminal slot-4
    numerators (8/12 post > 0, 7/12 post > in); Table 1 moves post-hoc no-hold (-0.73%) out of
    the selective/ex-ante column; SLC dev-shift zero-spanning restricted to adaptive arms;
    Methods fix UDOT open right endpoint, CA floor/round & default-zero fallback, evaluation
    typo, history-preserving prefix scope, Natural Earth 1:110 million scale, and 50/50 refs.
"""

from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v23"))
import build_v23_bibliography_and_archive as bibmod  # noqa: E402

EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"
EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
EV15 = ROOT / "artifacts/remote_evidence/v15_closure_20261210"
EV16 = ROOT / "artifacts/remote_evidence/v16_closure_20261210"
EV20 = ROOT / "artifacts/remote_evidence/v20_closure_20261214"
EV23 = ROOT / "artifacts/remote_evidence/v23_closure_20261217"
BIB_PATH = ROOT / "paper/v23_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v23_nature_cities.md"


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
    r2_ca = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    v101 = load_json(EV10 / "v10_1_multicity_same_clock_summary.json")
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
    p20_fix = load_json(EV20 / "v20_paris_danton_fix_summary.json")
    v23_aud = load_json(EV23 / "v23_deterministic_audit.json")

    ca11 = r2_ca["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]
    ca_st_mon = ca11["static_split_conformal"]["mondrian_class_conditional"]
    ca_dl_mon = ca11["online_aci_delayed_mondrian"]
    ca_st_uns = ca11["static_split_conformal"]["naive_marginal"]
    ca_dl_uns = ca11["online_aci_delayed_marginal"]

    ca_rec = v23_aud["california_nov2024_2x2_conformal_recall_audit"]["arms"]
    pa1 = v23_aud["stage1_and_stage2_pre_actuation_audit"]["stage1_c1a_cal"]
    pa2_tab = v23_aud["stage2_singleton_alert_pre_act_table"]
    bcn_pa = pa2_tab["bcn1875_b0"]
    slc0_pa = pa2_tab["slc_b0"]
    slc20_pa = pa2_tab["slc_b20"]
    hm_bcn = v23_aud["exploratory_holm_sensitivity"]["across_3_strata_interaction_I"]["bcn1875_b0"]
    bcn_coh20 = v23_aud["post_window_departure_cohort_20h"]["bcn1875_b0"]
    bcn_s4_dual = v23_aud["terminal_slot4_dual_numerators"]["bcn1875_b0"]

    un12 = b2_12["union_universe"]

    # Direct upstream lookups for Table 1 (zero hardcoded cross-bypass mix-ups)
    par0_c = v101["cities"]["paris_bsg_osm"]["counterfactuals_100_test"]
    par0_sw_alw = par0_c["b0_SA_WH_Causal"]["Always_Meter"]
    par0_sw_ref = par0_c["b0_SA_WH_Causal"]["Delayed_ACI_Ref_1"]
    par0_nh_alw = par0_c["b0_NoHold_Causal"]["Always_Meter"]
    bcn0_c = v101["cities"]["barcelona_imd_1875"]["counterfactuals_100_test"]
    bcn0_sw_alw = bcn0_c["b0_SA_WH_Causal"]["Always_Meter"]
    bcn0_sw_ref = bcn0_c["b0_SA_WH_Causal"]["Delayed_ACI_Ref_1"]

    p1 = c1_11["part1_phys_collect_summary"]["cities"]
    slc_s = p1["slc_700e_sb_osm"]["sensing_tier_comparison"]
    bcn_s = p1["barcelona_imd_1875"]["sensing_tier_comparison"]
    slc_loop_s5 = slc_s["y_phys_25m_sust5s"]["point_loop_only_no_nblk"]["test_auroc"]
    slc_lpn_s5 = slc_s["y_phys_25m_sust5s"]["point_loop_plus_nblk"]["test_auroc"]
    slc_full_s5 = slc_s["y_phys_25m_sust5s"]["full_link_plus_nblk"]["test_auroc"]
    bcn_lpn_r50 = bcn_s["y_recv_50"]["point_loop_plus_nblk"]["test_auroc"]
    bcn_full_r50 = bcn_s["y_recv_50"]["full_link_plus_nblk"]["test_auroc"]

    ba_b0 = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b0_SA_WH_Dir_Causal"]["triggers"]}
    ba_ref = ba_b0["Delayed_ACI_Ref_1"]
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
        return f"{c2c[cell]['arms'][arm]['pct_mean']:+.2f}\\%"

    bl0 = b1_11["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b0_0pct"]

    ca_slc = c1a["cities"]["slc_700e_sb_osm"]
    ca_bcn = c1a["cities"]["barcelona_imd_1875"]
    c2_slc = c2_15["cities"]["slc_700e_sb_osm"]
    c2_bcn = c2_15["cities"]["barcelona_imd_1875"]
    c2_par = c2_15["cities"]["paris_bsg_osm"]
    slc_ct = c2_slc["counts_of_200"]
    bcn_ct = c2_bcn["counts_of_200"]
    par_ct = c2_par["counts_of_200"]
    par_dead_chg = int(c2_par["diffs_summary"]["v14_with_dead_vs_v15_through_only_changed"])

    h_s0_ipw = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Aug_IPW20"]
    h_s2_ipw = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Aug_IPW20"]
    sw_s2_pi0 = s15_ex["strata"]["slc_b20"]["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]

    assert c1_14["hard_gate_passed"] is True
    tb = c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    tbc = tb["components_vehh_per_shift"]
    ts0c = c1_14["strata"]["slc_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]
    ts2c = c1_14["strata"]["slc_b20"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]

    bcn_tot = float(tbc["total_diff"]["mean"])
    bcn_in_j = float(tbc["sp_jpos_in"]["mean"])
    bcn_po_j = float(tbc["sp_jpos_post"]["mean"])
    bcn_sp_sum = bcn_in_j + bcn_po_j
    bcn_mu_tot = float(tbc["multi_jpos_total"]["mean"])
    bcn_fwd_e = float(tbc["fwd_adapt_given_probe"]["mean"])
    bcn_sh_p = float(tbc["shapley_probe"]["mean"])
    bcn_sh_e = float(tbc["shapley_adapt"]["mean"])
    bcn_coh_post = float(tbc["sp_cohort_post"]["mean"])
    bcn_coh_at_or_pre = bcn_po_j - bcn_coh_post

    sp_in = tb["single_probe_by_class_in"]
    sp_po = tb["single_probe_by_class_post"]

    # v23 exact 20-history paired interaction & terminal-slot split
    bcn_v23 = v23_aud["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20"]
    bcn_ic = bcn_v23["paired_20_history_contrasts"]
    bcn_inter = bcn_ic["interaction_I_main_vs_crit"]
    bcn_in_cm = bcn_ic["in_window_crit_minus_main"]
    bcn_po_mc = bcn_ic["post_window_main_minus_crit"]
    bcn_s4 = bcn_v23["terminal_vs_nonterminal_slots"]["terminal_slot4_zero_subsequent_blockage"]
    bcn_s4_sh = bcn_ic["slot3_terminal_shift_avg_post"]
    bcn_s4_pi = bcn_ic["slot3_terminal_shift_avg_post_minus_in"]
    bcn_s123_sh = bcn_ic["slot012_nonterminal_shift_avg_post"]
    bcn_s123_pi = bcn_ic["slot012_nonterminal_shift_avg_post_minus_in"]
    bcn_s123_share = 100.0 * bcn_s123_sh["mean"] / bcn_po_j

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
    sh_flp = shf["label_flip_0pct_to_20pct_of_100"]["total_flipped"]

    # Paris pressure summary (clean domain wording)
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
    p_min, p_max = min(p_vals), max(p_vals)
    p10b_g0 = p20_fix["p10b_static100_test"]["b0"]["arms"]["Gregoire_Exact"]
    p10b_g20 = p20_fix["p10b_static100_test"]["b20"]["arms"]["Gregoire_Exact"]
    p10b_v0 = p20_fix["p10b_static100_test"]["b0"]["arms"]["Varaiya_Exact"]

    tot_runs = (
        1600 + 3100 + 720 + 1400 + 1400 + 320
        + c2_11["total_runs"]
        + c1_11["part1_phys_collect_summary"]["total_runs"]
        + 1152 + c1a["total_runs"] + c1b["total_shift_runs"]
    )

    def _p1(v: float) -> str:
        return f"{100.0 * v:.1f}%"

    md_template = f"""# Delayed traffic costs of probing for urban queue spillback

## Abstract

Signal metering can protect upstream junctions during road blockages. When do other travellers bear the cost of temporarily withholding that protection? We combined traffic records with paired simulations of urban corridors. In a simulated Barcelona corridor without diversion, withholding metering with 20% probability on eligible alerts and reweighting feedback added $+13.96$ vehicle-hours per 90-minute shift compared with skipping feedback on metered events (95% confidence interval $+6.42$ to $+21.49$; 20 paired histories). The queue threshold was already met before the earliest intervention in 37 of 44 probes. In single-probe replays, additional delay initially concentrated on the critical cross-street. Per shift, trips scheduled to depart after observation ended accounted for $7.00$ of the $9.86$ additional vehicle-hours accrued thereafter. Estimates in Salt Lake City were imprecise. Evaluations of traffic learning policies should distinguish when labels become observable from when and where travellers incur delay.

Urban traffic managers face a recurring trade-off during arterial blockages: protecting an upstream junction from spillback while avoiding unnecessary delay when a queue clears on its own. Upstream metering protects that junction, whereas temporarily withholding metering on selected alerts—hereafter probing—alters both downstream queue growth and what feedback the controller records. Because queues persist across signal cycles and couple into competing streets, the delay burden can extend past label maturation.

Existing controls protect upstream junctions and redistribute queues among approaches [@geroliminis2011_spillover; @wu2010_oversaturated; @noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter], while adaptive and selective-label methods update predictions from selected observations [@huang2016_dualcontrol; @heydecker2004_feedback; @lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @vangeloven2020_predictimand]. Yet a queue may reach the monitored boundary before a signal change takes effect (Fig. 1a). The unresolved question is how much delay probing adds across approaches and departure cohorts, including after the observation window closes.

Here we pair kinematic bounds and five observational traffic archives with microscopic counterfactuals (Supplementary Table S1a): static replays in Salt Lake City, Paris and Barcelona, and continuous-shift learning comparisons in Salt Lake City and Barcelona (Paris exited dynamic testing under the class-balance rule). In Barcelona, single-probe additional delay during observation concentrated on the critical cross-street while mean additional arterial delay stayed near zero, before larger arterial delay accrued afterwards and shifted onto later departures; same-endpoint Salt Lake City estimates were imprecise and reversed sign across diversion levels.

## Results

### Event timeline, post-reopening queue extension and matched-inflow kinematics

Evaluating a probing policy separates four clocks along each disruption (Fig. 1a): prediction issuance ($t_0+60$ s), earliest metering enablement ($t_0+70$ s, after a 10-s gap in which 37/44 Barcelona probes already hit the queue threshold), observation cutoff ($t_0+1,200$ s) and shift end ($5,400$ s), across which residual queues spill onto cross-streets and later departures. Under kinematic-wave flow [@lighthill1955; @richards1956; @newell1993; @liu2009; @wu2011; @han2015] with a triangular fundamental diagram and complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ from initial queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 1b), inflow $(q_{{\\mathrm{{in}}}}, k_{{\\mathrm{{in}}}})$ grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. Reopening at $t_c = t_0 + \\Delta$ emits a release wave ($w > s$) overtaking the tail at

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

With reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, upstream contact begins strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ gives $x^* < L$). Across an intervening signal with effective green ratio $\\gamma \\in (0, 1)$, average-service slope $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$; under green-scaled demand ($q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$, whereas partial closure ($q_{{\\mathrm{{res}}}} > 0$) can reverse that ordering (Table S1b).

Sub-second field trajectories [@ngsim2017] show post-release sub-link growth (post-release peak minus full pre-release maximum; Methods) under two release clocks (Fig. 1c; Table S6). On **Peachtree** (official FHWA logs, $n = 148$), **111** cycles shorten, **2** stay unchanged and **35** grow (median **$-0.84$ m**, range $-23.31$ to $+44.72$ m); nominal lengths give **18** cycles $\\ge 10$ m, and double-precision bounds across 542 ambiguous-length entities enclose union counts in **$[{un12['ge_5m_outward_bound'][0]}, {un12['ge_5m_outward_bound'][1]}]$** ($\\ge 5$ m) and **$[{un12['ge_10m_outward_bound'][0]}, {un12['ge_10m_outward_bound'][1]}]$** ($\\ge 10$ m; $\\le {un12['max_growth_ub_outward_m']:.2f}$ m; **0/148** strict post-release first crossings). On **Lankershim** ($n = 246$; stop-to-move release), **12/246** grew $\\ge 10$ m, **20** crossed pre-release, **16** post-release and **0/246** first post-release.

At UDOT Signal 7181 (5,471 weekday evening cycles) [@smaglik2007; @samandar2023], **202/464 (43.5% of crossings; 3.69% of cycles)** advance-detector crossings (5-s occ. $\\ge 0.60$) arrived strictly post-green (median $+19.0$ s; Fig. 1d). Exact capacities give 0 routine wedge cycles; reducing southbound capacity to two lanes (691 wedge vs 4,776 subcritical; 22/46 common-support clusters) yields within-cluster weighted differences of $+2.67$ pp ($P = 0.067$, all) and $+0.75$ pp ($P = 0.409$, post-green), separate from pooled risk differences ($+5.53$ $[+3.22, +7.96]$ and $+2.07$ $[+0.50, +3.73]$ pp). Under matched CTM inflow (Fig. 1e), May 21–31 10-s stop-zone RMSE drops from 0.657 (4-h) to 0.500 (point-queue), 0.459 (Newell LTM) and **0.448** (Godunov CTM, $-31.8\\%$, $r = 0.634$) [@daganzo1994; @daganzo1995; @yperman2007]; whole-link mapping reverses the top two (LTM **0.5598** vs CTM **0.5662**; Note 4).

![Fig1](figures_v23/Fig1.pdf)
**Figure 1 | Disruption clock timeline, two-front kinematics, trajectory bounds and matched-inflow conservation.** **a**, Event timeline separating prediction issuance ($t_0+60$ s), the 10-s pre-actuation gap where 37/44 Barcelona probes already hit the 1-s queue threshold, earliest metering enablement ($t_0+70$ s), observation cutoff ($t_0+1,200$ s) and shift end ($5,400$ s), linking competing cross-streets and later-departing cohorts. **b**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and average-service secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$. **c**, Peak Peachtree rear-bumper trace (0.5-s display of 0.1-s trajectory under official FHWA signal logs; $+44.7$ m, top) and full 148/148 Peachtree distribution (111 shorten, 2 flat, 35 grow; median $-0.84$ m; range $-23.31$ to $+44.72$ m) with outward-rounded bounds plus Lankershim stop-to-move and link-boundary crossing counts (bottom). **d**, UDOT Signal 7181 arrival share (top) and separated within-cluster weighted (bars, permutation $P$) versus pooled risk-difference (diamonds, 95% cluster-bootstrap CI) contrasts under the southbound two-lane sensitivity (bottom). **e**, Five-model 10-s stop-zone RMSE under matched CTM inflow.

### Empirical phase structure and first-hit window reversal

Across five California freeway months (72,348 mother incidents; 67,249 matched pairs; 5-min loops over $[t_0, t_0+2\\Delta)$) [@skabardonis2003; @gou2025_traffident], upstream speed drops occur **2.39–2.77×** as often as in matched comparisons (monthly exact-integer ratios 2.721, 2.769, 2.666, 2.395, 2.677; Fig. 2c). Broad post-end shadow rises **1.68–1.98×** (Nov 2024: **628/321 = 1.96×**), while unconditional wedge crude ratios—comparing separate incident and comparison populations entering the wedge rather than same-pair entry—span **1.88–4.67** (Nov 2024: **30/597** vs **10/580**, **2.91**; conditional share reverses sign across months, Fig. 2b). Figure 2a crops $\\Phi \\le 2.2, s/w \\le 0.85$ ($n \\ge 15$/group; theoretical lines are unadjusted references): across all 31 cells (67,228 incident, 67,233 comparison records; Note 2), $\\Phi \\in [3, 100)$ holds **35.65%** of incidents and **34.37%** of comparisons, with count-derived ratios on 26 positive-control cells (e.g. **2.910**) and `NA` on five zero-control bins.

The municipal archives exhibit distinct temporal structures, including a **first-hit reversal across equal-length windows** in Paris (Fig. 2c; Table S2b). Across Paris 1-h loops ($n = 149$ closure pairs lasting 1–24 h, 62 day clusters; pair-level exact McNemar tests), overall upstream congestion rises from 24.16% (36/149) to 38.26% (57/149; $P = 0.0025$), broad post-end congestion detects no difference (20.13% vs 18.12%, $P = 0.74$; not equivalence), and narrow first-hit at or after the recorded end reverses—**6.04% (9/149) vs 14.77% (22/149)** ($-8.72$ pp, $[-15.48, -1.46]$, discordant **7 vs 20**, $P = 0.0192$). Four mutually exclusive states explain this split: closures coincide with congestion *during* closure on **48/149** pairs (**27** during-only, **21** both, vs **9** and **5** on comparisons), so $\\text{{first-hit diff}} = \\text{{broad diff}} - \\text{{both diff}} = (3 - 16)/149 = -8.72$ pp; in the conditional un-hit risk set (no longer 149-pair matched), post-end rates remain lower (**9/101** vs **22/135**). Austin 15-min Bluetooth segments ($n = 50$ pairs) detected no difference (18.0% vs 20.0%, $P = 1.0$).

![Fig2](figures_v23/Fig2.pdf)
**Figure 2 | Empirical phase diagram and grain-separated cross-city contrasts.** **a**, Cropped five-month California 5-min shadow proxy display ($\\Phi \\le 2.2, s/w \\le 0.85, n \\ge 15$/group; bins may straddle crop edges; $\\Phi \\in [3, 100)$ holds 35.65% of incident events and 34.37% of comparison windows in Source Data, with 16/13 sparse-bin and 5/3 $\\Phi \\ge 100$ omissions; count-derived ratios recorded to three decimals in Source Data Fig. 2 on 26 positive-control cells and `NA` on five zero-control cells). **b**, Monthly unconditional wedge crude ratios (left; Nov 2024: 30/597 vs 10/580, 2.91×) and conditional post-end share (right). **c**, Grain-separated matched contrasts: California 5-min speed drops from exact integer counts including Nov 2024 broad shadow (628/321, 1.96×; left), Paris 1-h occupancy showing the first-hit narrow-shadow reversal ($-8.72$ pp; middle) and Austin 15-min Bluetooth speed drops ($n = 50$; right).

### Loop thresholding, retrospective replay and four-regime break-even precision

Virtual 6-m midpoint loops on same-trajectory lane-time cells (not independent detectors; frame-level connected tail reaching half-segment with $\\ge 2$ slow vehicles; both indicators $\\ge 25/100$ frames at 10 s, non-contiguous) separate bin washout from matched-duration errors under a 25% occupancy rule (Fig. 3a). At 10-s bins, false positives are 10.7% (Peachtree) and 18.4% (Lankershim) while matched-duration false negatives stay $<1\\%$ (0.0% vs 0.36%), yielding **10-s alarm PPVs of 16.34% (76/465)** and **23.95% (273/1,140)**; widening bins from 0.1 s to 300 s drives washout false negatives from 1.0% to 68.2% (Peachtree) and 0.6% to 46.7% (Lankershim).

In California's November 2024 replay (**13,969** forecasts at $t_0 + 10$ min; variable $[t_0 + 10, t_0 + 2\\Delta)$ window spanning **10–470 min**; 13,940 observable, 1,248 positives [base rate **8.95%**], $M = 29$ censored), live 5-min loop features lifted AUROC from 0.5954 (geometry/clock) and 0.6143 (pre-flow) to **0.7484** (ECE 0.0071 [@guo2017]); across the $M = 29$ unobserved endpoints, exact fixed-score $2^M$ bounds spanned **$[0.7451, 0.7495]$** (Fig. 3b; Table S2), below catalog type (0.7583, unverified arrival), hindsight duration (0.7842) and severity (0.8516). Across the $2 \\times 2$ conformal comparison [@vovk2005; @angelopoulos2023; @gibbs2021; @lei2021_conformal_ite] (preprints [@elhalabi2026_preprint; @wang2026_preprint]; Fig. 3c; Table S2c), lifting positive coverage from **{100*ca_st_uns['positive_coverage']:.2f}%** (static unstratified) or **{100*ca_dl_uns['positive_coverage']:.2f}%** (delayed unstratified; **{100*ca_dl_uns['all_issued_sets']['empty_set_rate']:.2f}%** empty sets) to ~90% came from **class-conditional stratification**: **static Mondrian** reached **{100*ca_st_mon['positive_coverage']:.2f}%** positive coverage (**{100*ca_st_mon['singleton_pos_ppv']:.2f}%** $\\{{1\\}}$ PPV; **{100*ca_st_mon['all_issued_sets']['ambiguous_two_label_rate']:.2f}%** abstention), whereas **delayed Mondrian** reached **{100*ca_dl_mon['positive_coverage']:.2f}%** under a slightly different quantile rank rule (Methods; marginal / negative **{100*ca_dl_mon['marginal_coverage']:.2f}% / {100*ca_dl_mon['negative_coverage']:.2f}%**; **{100*ca_dl_mon['all_issued_sets']['singleton_pos_rate']:.2f}%** issued alarms [1,730/13,969], **{100*ca_dl_mon['all_issued_sets']['ambiguous_two_label_rate']:.2f}%** abstention, **{100*ca_dl_mon['singleton_pos_ppv']:.2f}%** PPV on 1,727 observable alarms). Because **{ca_rec['static_mondrian']['reconstructed_pos_in_ambiguous_01_int']}** and **{ca_rec['delayed_mondrian']['reconstructed_pos_in_ambiguous_01_int']}** covered positives fell in ambiguous $\\{{0,1\\}}$ sets, singleton $\\{{1\\}}$ alarms identified **{ca_rec['static_mondrian']['reconstructed_singleton_alarm_recall_pct']:.2f}%** (**{ca_rec['static_mondrian']['reconstructed_singleton_tp_int']}/1,248**) and **{ca_rec['delayed_mondrian']['reconstructed_singleton_alarm_recall_pct']:.2f}%** (**{ca_rec['delayed_mondrian']['reconstructed_singleton_tp_int']}/1,248**) of observable positives (uniquely reconstructed from archived rates and counts; Fig. 3c–d).

In Salt Lake City single-event replays, **higher precision does not universally raise expected benefit, and selective triggering reverses pool-average thresholds** (Fig. 3d, bottom; Tables S5, S8). Writing $B(p) = (G+C)p - C$ separates four regimes across 40 cells (960 runs; Table S5): across 20 incident-free cells, 18 have lower thresholds spanning **8.95%–53.40%** and 2 have none; across 20 short-blockage cells (120–180 s), 10 dominate for all $p \\ge 0$, 8 have lower thresholds (0.81%–6.72% plus **80.34%** at 20% 180 s), and **2 invert** ($G < 0, C < 0$, 0% frozen symmetric soft hold: $p < 39.03\\%$ at 120 s, $p < 0.17\\%$ at 180 s). Under selective triggering ($n = 200$; Table S8), exact per-acted benefit $B_A = p_A G_A - (1 - p_A) C_A$ reverses pool averages on 0% fixed hold (**${ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f}$** vs **$B_A = {ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$ veh-h**, gap **${ba_fh_ref['selection_gap_per_acted_vehh']:+.2f}$**); directional soft hold matches under reference alerting (**${ba_ref['B_A_saved_per_acted_vehh']:+.2f}$** vs ${ba_ref['B_naive_pool_per_acted_vehh']:+.2f}$), whereas under censoring pool averages **overstated savings by 33.43 veh-h per action** ($+52.30$ vs $+18.86$).

![Fig3](figures_v23/Fig3.pdf)
**Figure 3 | Loop thresholding, California retrospective replay and Salt Lake City selection reversal.** Panels compare distinct observational cohorts (**a**–**d** top) against single-event Salt Lake City simulations (**d** bottom). **a**, Same-trajectory virtual 6-m loop occupancy-rule false-positive rate versus washout false-negative rate on NGSIM with 10-s alarm PPVs (top) and UDOT sub-cycle correlation (bottom). **b**, California fixed-clock ($t_0+10$ min, variable 10–470 min window) gradient-boosted AUROC with exact fixed-score worst-case bounds across $2^M$ missing-label completions ($M = 37, 44, 29$). **c**, California November 2024 $2 \\times 2$ conformal comparison showing marginal coverage, positive-label set coverage and uniquely reconstructed singleton $\\{{1\\}}$ alarm recall (top: Static rank-92 vs Delayed rank-91 $\\times$ Unstratified/Mondrian; Table S2c), plus daily delayed-Mondrian coverage and abstention across 13,969 forecasts (bottom). **d**, California positive-only $\\{{1\\}}$ PPV frontier against 8.95% prevalence (top) and Salt Lake City simulated trigger-conditional benefit $B_A$ versus pool averages, highlighting the 0%-bypass fixed-hold sign reversal (bottom).

### Corridor geometry, movement-level pressure and demand–protocol factorization

Across three mapped SUMO corridors [@sumo2018; @kouvelas2017; @geroliminis2013] (Fig. 4a, 5-seed mean fixed-timing storage fraction over $[t_0+180, t_c+300)$ s)—SLC 700 East (402.1 m, 1,396.5 veh h$^{{-1}}$), Paris Boulevard Saint-Germain (201.9 m, 869.8 veh h$^{{-1}}$) and Barcelona Carrer de València (151.1 m; 1,350 and 1,874.9 veh h$^{{-1}}$)—signed Varaiya max-pressure [@varaiya2013] and Grégoire backpressure [@gregoire2015] separate corridor response sharply (Fig. 4b). On Paris, including the Rue Danton cross-to-arterial turn yields **${p_min:+.2f}\\%$ to ${p_max:+.2f}\\%$** excess delay across all eight 360-s comparisons (each CI $>0$; static $n = 100$ Grégoire **${p10b_g0['pct_mean']:+.2f}\\%$** [spans zero] at 0% and **${p10b_g20['pct_mean']:+.2f}\\%$** at 20%; 240 baselines and 560 pressure runs in Table S4b), while 0% static metering adds ${par0_nh_alw['pct_mean']:+.2f}\\%$ (no-hold) to **${par0_sw_alw['pct_mean']:+.2f}\\%$** (soft hold, {fci(par0_sw_alw['pct_ci95'], 2)}; $+3.43\\%$ at 20%). On Barcelona (1,350 veh h$^{{-1}}$, 360 s; seeds 601–620, separate from Table S4's 9001–9020 factorial), Grégoire adds $+9.59\\%$–$+10.21\\%$; frozen symmetric soft hold adds **$+6.64\\%$** (0%) and **$+0.93\\%$** (20%, spans zero), fixed hold **$+0.74\\%$** (20%) and post-hoc no-hold **$-0.73\\%$** (20%). On SLC 0%, symmetric 360-s CIs span zero—frozen symmetric soft hold averages **$+13.95\\%$** ($n = 30$) vs calibrated directional soft hold (**$-23.9\\%$ / $-45.88$ veh-h**, $n = 20$), directional Varaiya (**$+49.53\\%$**) and Grégoire (**$-5.30\\%$**, spans zero), while 20% fixed hold reaches **$-38.62\\%$**.

In Barcelona, **demand and the timing–exit bundle interact strongly** (800-run $2 \\times 2$ factorial, 360-s 4-lane closure, seeds 9001–9020; Fig. 4c; Table S4): raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ shifts soft hold by $+{c2f0['SA_WH']['pure_demand_under_P_old_vehh']:.2f}$ veh-h under fixed exit versus $-14.01$ veh-h under state exit (interaction **$-53.32$ veh-h**; **$-39.85$ veh-h** for fixed hold), with state exit at 1,874.9 reaching **${_c2p('d1875_P_new_b0','FixedHold')}$** and **${_c2p('d1875_P_new_b0','SA_WH')}$** (20/20 cap exits). Across 2–4-lane closures ($n = 100$; Fig. 4d; Table S11), soft-hold savings concentrate in partial closures (**${bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$** 2L, **${bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$** 3L at 0%), 4-lane closures span zero (**${bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$**) and no-hold harms all six strata (**$+5.40\\%$–$+12.99\\%$**). Across the SLC $2 \\times 2$ directional soft-hold matrix ($n = 200$; Fig. 4e; Table S9), simultaneously strictly negative approach classes number **{sim_b0_ref['n_simultaneous_strictly_neg']}/{sim_b0_ref['n_classes']}** (0% Ref. $\\{{1\\}}$), **{sim_b0_alw['n_simultaneous_strictly_neg']}/{sim_b0_alw['n_classes']}** (0% Always), **{sim_b20_ref['n_simultaneous_strictly_neg']}/{sim_b20_ref['n_classes']}** (20% Ref. $\\{{1\\}}$) and **{sim_b20_alw['n_simultaneous_strictly_neg']}/{sim_b20_alw['n_classes']}** (20% Always), whereas 0% fixed-hold Ref. $\\{{1\\}}$ adds $+1.05$ veh-h on downstream cross-streets. Across 40 global $4 \\times 4$ km OpenStreetMap cores [@daganzo2007; @boeing2025] (Fig. S1; Table S19), legal one-way routing yields **14,204** signal links (median **162.1 m**; 902 vs 911 simplified components).

![Fig4](figures_v23/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and approach delay.** **a**, Five-seed mean simulated vehicle storage fraction under fixed timing over $[t_0+180, t_c+300)$ s (all 174 positive-mean monitored edges mapped; grey streets denote zero-mean or unmonitored edges; saturates $\\ge 0.65$). **b**, Signed Varaiya and capacity-aware Grégoire benchmarks (Paris includes the Rue Danton intra-junction cross-to-arterial turn, Table S4b; $n = 20$ seeds; Barcelona 1,350 uses seeds 601–620) versus frozen symmetric soft-hold, fixed-hold and post-hoc no-hold (Barcelona 1,350 at 20%) arms (95% paired bootstrap CI; blanks not run). **c**, Barcelona $2 \\times 2$ demand $\\times$ protocol-bundle factorial (0%-bypass slice, 400 of 800 runs, seeds 9001–9020). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures by blocked-lane count ($n = 100$). **e**, Complete Salt Lake City $2 \\times 2$ directional soft-hold approach matrix ($n = 200$; thick: marginal, thin: simultaneous max-$|t|$ 95% CIs).

### Pre-actuation observability, queue endpoints and counterfactual feedback targets

Endpoint definitions separate **local slow-vehicle contact** from **connected queue extension**, whose **primary label $y_{{\\mathrm{{chain}},25}}$ fires on the first 1-s hit** of a downstream-seeded slow-vehicle chain on $E_{{\\mathrm{{crit}}}}$ during $(t_0+60, \\min(T_{{\\mathrm{{end}}}}-1, t_0+1200)]$ s (**5-s sustained contact is a separate sensitivity**; Fig. 5a; Table S7a), neither proving upstream intersection blocking. The two diverge on **79/200** SLC (142 vs 63; AUROC **{ca_slc['cal_auroc']:.4f}**) and **7/200** Barcelona episodes (184 vs 177; AUROC **{ca_bcn['cal_auroc']:.4f}**); legal through-lane tracks preserve identical 1-s hits (**{slc_ct['y_v15_strict_through_ext_25m']}**, **{bcn_ct['y_v15_strict_through_ext_25m']}**, **{par_ct['y_v15_strict_through_ext_25m']}** of 200; {par_dead_chg} dead-end shifts), whereas junction internal links shift 5-s sustained counts (through **{slc_ct['y_v15_strict_through_ext_sust5s']}→{slc_ct['y_v15_phys_int_through_sust5s']}**, **174→174**, **199→194**). Paris hits **199/200 (99.5%)** and exits dynamic testing; four-tier sensing (720 runs) shows loops plus blocked lanes lift SLC sustained-contact AUROC (**{slc_lpn_s5:.4f}** vs {slc_loop_s5:.4f}; full-link **{slc_full_s5:.4f}**; Barcelona entry occupancy **{bcn_lpn_r50:.4f}** vs **{bcn_full_r50:.4f}** across 6 negatives; Table S7b).

Because earliest metering enablement occurs at $t_0+70$ s (before any physical phase change), **any monotone “ever-hit” label $Y$ triggered during $(t_0+60, t_0+70]$ s is fixed to 1 on both history-preserving worlds before current-slot control acts** (Fig. 5b; Table S7a). Pre-actuation 1-s hits numbered **{pa1['slc_700e_sb_osm__b0']['all_200']['y_conn_25m_pre_act_61_70s']}/200** (SLC), **{pa1['barcelona_imd_1875__b0']['all_200']['y_conn_25m_pre_act_61_70s']}/200** (Barcelona) and **{pa1['paris_bsg_osm__b0']['all_200']['y_conn_25m_pre_act_61_70s']}/200** (Paris) in Stage 1, rising in Stage 2 (probe-weighted arm) to **{bcn_pa['aug_ipw20_singleton_alerts_pre_act']}/{bcn_pa['aug_ipw20_singleton_alerts_total']} ({bcn_pa['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** of Barcelona singleton alerts (**{bcn_pa['aug_ipw20_probed_pre_act']}/{bcn_pa['aug_ipw20_probed_total']}** probed, **{bcn_pa['aug_ipw20_acted_pre_act']}/{bcn_pa['aug_ipw20_acted_total']}** metered; **{bcn_pa['aug_ipw20_all_events_pre_act']}/320** all events; **{bcn_pa['censored_acted_pre_act']}/{bcn_pa['censored_acted_total']}** censored metered), versus **{slc0_pa['aug_ipw20_singleton_alerts_pre_act']}/{slc0_pa['aug_ipw20_singleton_alerts_total']} ({slc0_pa['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** in SLC 0% (**{slc0_pa['aug_ipw20_probed_pre_act']}/{slc0_pa['aug_ipw20_probed_total']}** probed) and **{slc20_pa['aug_ipw20_singleton_alerts_pre_act']}/{slc20_pa['aug_ipw20_singleton_alerts_total']} ({slc20_pa['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** in SLC 20% (**{slc20_pa['aug_ipw20_probed_pre_act']}/{slc20_pa['aug_ipw20_probed_total']}** probed). Thus **at most {bcn_pa['aug_ipw20_probed_unresolved_at_70s_upper_bound']} of 44 Barcelona probes remained unresolved at $t_0+70$ s** (without subtracting 12 terminal slot-4 probes, whose overlap is unarchived): continuous pre-actuation sensing would confirm those 37 positives without withholding metering, though hits after $t_0+60$ s cannot retroactively alter the $t_0+60$ s choice.

In static SLC replays ($n = 200$; Table S8), always metering minus reference alerting spans zero at 0% (**${pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f}$ veh-h/event**, Wilcoxon $P = 0.004$) and saves **${abs(pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']):.2f}$** veh-h/event at 20%. Action censoring lowers negative coverage from 92.1% to 81.4%; at $q = 20\\%$ (1,000 draws; Table S10), unweighted probing vs Horvitz–Thompson IPW ($w = 1/q$) [@horvitz1952] yields **83.3% vs 90.1%** negative coverage and **25.2% vs 17.5%** actuation. On developmental 110-min shifts ($n = 6$; Table S12), $t_5$ delay CIs span zero on the **two adaptive arms across both SLC bypass levels** (0% Always/PriorCal and 20% Always/Oracle exclude zero) and non-oracle Paris arms (Paris unmetered mismatch **26.7%**; **85.1%** unweighted, **46.2%** IPW vs **42.9%** baseline negative coverage; Fig. 5d).

Across 1,680 pre-specified continuous shifts ($n = 20$ histories/stratum; Table S14), common-prefix replay or action-identical reuse evaluates all **2,880/2,880** arm-events against three prediction-under-interventions targets [@vangeloven2020_predictimand; @murphy2003_dtr; @perdomo2020_performative; @brown2022_stateful; @bao2025_cap]—external $Y_i(\\bar{{0}})$, fixed-holdout $\\pi_0$ and live-continuation $\\pi_{{>i}}$ (Fig. 5c–d; Tables S13, S15). Negative-class coverage ranged from **67.0% to 73.0%** in SLC across all three targets: 0% **{_p1(h_s0_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi_cont']['neg_all'])}** and 20% **{_p1(h_s2_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi_cont']['neg_all'])}** (**{sw_s2_pi0['traj_mean_1dec_pp']:+.1f}** {fci(sw_s2_pi0['traj_t_ci95_1dec_pp'], 1)} pp over censored under $\\pi_0$, $P = {sw_s2_pi0['exact_sign_flip_detail']['exact_sign_flip_p']:.4f}$). These results quantify the shortfall under the tested feedback rules without isolating carryover from demand, class-balance or feedback shifts; unlike semi-bandit conformal settings [@yang2026_semibandit_conformal] where set membership governs disclosure, observability here is jointly governed by physical metering and monitoring clocks. Barcelona had 3–6 negatives/320 (100% covered). Continuation-vs-fixed disagreement spanned **21/320** (SLC 0%), **15/320** (SLC 20%) and **1/320** (Barcelona) across all events, versus **1/33**, **0/26** and **0/44** on probed events.

![Fig5](figures_v23/Fig5.pdf)
**Figure 5 | Connected queue geometry, pre-actuation observability, coverage step-down and single-target counterfactuals.** **a**, Top: single-seed gap rule ($[1, 6]$ vs $[24, 29]$ m cut by 18-m gap) and Paris legal through connections (curb drop lane excluded). Bottom: four endpoint tiers ($n = 600$ baseline episodes; Paris* stopped under the class-balance rule) comparing local contact against primary 1-s external pooled, legal through-lane and internal-link-inclusive counts, annotated with 5-s sustained sensitivities and pre-actuation $\\le 70$ s hits (Table S7a). **b**, Stage-2 pre-actuation observability split (probed alerts already hitting during $(t_0+60, t_0+70]$ s before earliest enablement vs unresolved at $t_0+70$ s, annotated with total singleton-alert pre-actuation shares). **c**, Order-dependent negative-coverage step-down separating state-restore differences from target unification with exact fractions. **d**, Left: three single-target all-event worlds ($n = 20$; annotations show $\\pi_0 - \\bar{{0}}$ in pp). Right (dashed frame): developmental Paris 0% ($n = 6$, $\\rho \\ge 0.45$).

### Delayed probing costs across time, departure cohorts and competing approaches

In Barcelona without diversion, the probe-weighted policy added **${bcn_tot:+.2f}$ veh-h per 90-min shift** relative to censored updating ({fci(tbc['total_diff']['t_ci95'], 2)} $t_{{19}}$ CI; Wilcoxon $P = {fmt_p_inline(tbc['total_diff']['wilcoxon_p'])}$; 17/2/1; LOO $+12.53$ to $+15.92$; Fig. 6a–d; Tables S16–S17), though both reduced delay versus fixed timing. On the **same endpoint in Salt Lake City** ($n = 20$ histories each; Fig. 6a, Table 1), estimates were imprecise and reversed sign: **${ts0c['total_diff']['mean']:+.2f}$** ({fci(ts0c['total_diff']['t_ci95'], 2)}) at 0% and **${ts2c['total_diff']['mean']:+.2f}$ veh-h/shift** ({fci(ts2c['total_diff']['t_ci95'], 2)}) at 20%. Barcelona's $+13.96$ veh-h/shift partitions across all four movement classes into **${bcn_ma_ic['diff_mean_vehh']:+.2f}$** (sim. {fci(bcn_ma_ic['simultaneous_max_t_ci95_vehh'], 2)}, Holm $P = 0.0085$) on the **affected arterial**, **${bcn_cc_ic['diff_mean_vehh']:+.2f}$** ({fci(bcn_cc_ic['simultaneous_max_t_ci95_vehh'], 2)}, Holm $P = 0.0007$) on the **critical cross-street**, **${bcn_up_ic['diff_mean_vehh']:+.2f}$** ({fci(bcn_up_ic['simultaneous_max_t_ci95_vehh'], 2)}, Holm $P = 0.120$) on the **upstream cross-street** and **${bcn_dn_ic['diff_mean_vehh']:+.4f}$** on the **downstream cross-street** (sum $13.9583$; Fig. 6d). All 44 probed Barcelona alerts were positive under both $\\pi_0$ and $\\pi_{{>i}}$ (0/44 flips; 37/44 pre-70 s); Shapley allocation [@shapley1953_value] ($P = {tb['n_P_slots']}$, $E = {tb['n_E_slots']}$; **${bcn_sh_p:+.2f}$** {fci(tbc['shapley_probe']['t_ci95'], 2)} probes, **${bcn_sh_e:+.2f}$** other) and telescoping partition the same total rather than forming independent confirmations.

Cross-tabulating **accrual window against approach** via finite-horizon cumulative excess travel time $J(h; a)$ (distinct from queue location)—motivated by spatiotemporal carryover in network experiments [@bojinov2023_switchback; @jia2023_clustered_switchback; @wen2025_switchback_carryover; @arora2026_nc]—shows why short-horizon arterial monitoring misses the main burden (Fig. 6b; Tables S16b–e). Starting from the censored action baseline (while the 44 realized probes occur on the probing trajectory), single-probe perturbations sum to **${bcn_in_j:+.2f}$ veh-h/shift** in $(t_1, t_2]$ and **${bcn_po_j:+.2f}$** in $(t_2, 5400]$ (**${bcn_sp_sum:+.2f}$** total; plus multi-probe **${bcn_mu_tot:+.2f}$** and forward other **${bcn_fwd_e:+.2f}$** $= {bcn_tot:+.2f}$). During $(t_1, t_2]$, mean **additional affected-arterial delay** stays near zero (**${sp_in['main_affected']['mean']:+.3f}$**, $P = 0.89$; not proof of zero harm) while the **critical cross-street** incurs **${sp_in['crit_cross']['mean']:+.3f}$** ($P = 7.2 \\times 10^{{-5}}$; paired critical minus arterial **${bcn_in_cm['mean']:+.3f}$**, {fci(bcn_in_cm['ci95_t'], 3)}, $P_W = {fmt_p_inline(bcn_in_cm['wilcoxon_p_exact_two_sided'])}$, 18/1/1). After $t_2$, **both** accrue substantial delay—**${sp_po['main_affected']['mean']:+.3f}$** ($P = 0.0020$) arterial and **${sp_po['crit_cross']['mean']:+.3f}$** ($P = 0.0046$) critical cross-street (paired difference **${bcn_po_mc['mean']:+.2f}$**, {fci(bcn_po_mc['ci95_t'], 2)}, $P_W = {bcn_po_mc['wilcoxon_p_exact_two_sided']:.3f}$, spanning zero; upstream cross $+2.003$). The **exploratory 20-history paired interaction** $I = (\\text{{Post}} - \\text{{In}})_{{\\mathrm{{main}}}} - (\\text{{Post}} - \\text{{In}})_{{\\mathrm{{crit}}}}$ is **${bcn_inter['mean']:+.2f}$ veh-h/shift** ({fci(bcn_inter['ci95_t'], 2)}; unadjusted $t_{{19}}$ $P = {bcn_inter['t_p_two_sided']:.4f}$, $P_W = {bcn_inter['wilcoxon_p_exact_two_sided']:.4f}$; post-hoc Holm $P_t = {hm_bcn['t_p_holm']:.3f}, P_W = {hm_bcn['wilcoxon_p_holm']:.3f}$; 15/4/1; LOO $[+3.03, +4.16]$; Table S16e), whereas SLC interactions span zero ($+11.04$, $-5.36$).

Separating **accrual window** from **departure cohort**, of the **${bcn_po_j:+.2f}$** veh-h/shift accrued after $t_2$, **${bcn_coh_post:+.2f}$** (exploratory 20-history CI **{fci(bcn_coh20['ci95_t'], 2)}**, $P_W = {bcn_coh20['wilcoxon_p_exact_two_sided']:.4f}$; **{coh_d['pct_of_single_probe_post_window_9_86']:.1f}%** of post-window, **{coh_d['pct_of_single_probe_full_shift_11_37']:.1f}%** of $+11.37$, **{coh_d['pct_of_full_policy_shift_diff_13_96']:.1f}%** of $+13.96$) falls on trips scheduled to depart after $t_2$ (including unentered vehicles) and **${bcn_coh_at_or_pre:+.2f}$** on earlier departures. On **terminal slot 4** ({bcn_s4['n_probes']} probes, zero later blockage), per-probe point estimates are positive ($+6.11$ vs $+1.86$, **{bcn_s4_dual['n_probes_post_gt_0']}/{bcn_s4_dual['n_probes']}** post $>0$, **{bcn_s4_dual['n_probes_post_gt_in']}/{bcn_s4_dual['n_probes']}** post $>$ in; shift-average post ${bcn_s4_sh['mean']:+.2f}$), yet paired post-minus-in is **${bcn_s4_pi['mean']:+.2f}$ {fci(bcn_s4_pi['ci95_t'], 2)}** ($P_W = {bcn_s4_pi['wilcoxon_p_exact_two_sided']:.3f}$, 6/4/10), inconclusive without later blockages. Slots 1–3 carry the remaining **{bcn_s123_share:.1f}%** accounting share (**${bcn_s123_sh['mean']:+.2f}$**; paired **${bcn_s123_pi['mean']:+.2f}$**, $P_W = 0.0056$), combining later blockages with longer remaining exposure (1,770–3,630 s vs 870–930 s; Table S16e). Comparing complete policies, 60–90 min halted queues rise $+3.13$ critical cross, $+1.98$ upstream arterial, $+1.41$ upstream cross, $+4.18$ unentered and $+13.39$ running vehicles.

Relative to **fixed timing** ($n = 20$; Fig. 6c; Table 1; Table S14), Barcelona always metering and ex-ante changed delay by **$-93.16$ veh-h/shift ($-14.52\\%$, $P = 2 \\times 10^{{-6}}$)**, censored by **$-56.35$** and probing by **$-42.40$**, so probing **added ${bcn_probe_minus_alw_mean:+.2f}$ veh-h/shift** ({fci(bcn_probe_minus_alw_ci, 2)}) versus **always metering** (Fig. 6d: arterial $+22.29$, critical cross $+22.74$, upstream cross **${bcn_up_ia['diff_mean_vehh']:+.2f}$**, downstream $+0.0003$). Against fixed timing, selective Barcelona arms added simultaneous delay on **upstream cross-streets** (**${bcn_up_cen['diff_mean_vehh']:+.2f}$** censored, **${bcn_up_ipw['diff_mean_vehh']:+.2f}$** probing vs **${bcn_up_alw['diff_mean_vehh']:+.2f}$** always); SLC 0% selective arms achieved **5/5** negative classes (always 3/5), dropping to **0/6** simultaneous upper bounds $<0$ at 20% (all 6 Always-meter point estimates $<0$). On SLC 0%, always metering ($-233.77$) minus ex-ante ($-225.09$) was ${s0_alw_ex['diff_mean']:+.2f}$ ($P = 0.938$). On SLC 20%—reusing the 0% model ({sh_flp}/100 flips; Table S18)—single-event $C_{{\\mathrm{{cal}}}}$ jumped 22-fold ($+1.09 \\to +23.79$ vs $+0.67$ median) while $G_{{\\mathrm{{cal}}}}$ fell ($+53.61 \\to +35.04$), lifting the threshold from 0.020 to 0.404; alongside seed, risk and diversion shifts, this **coincided with** always metering (**$-119.36$**) beating ex-ante (**$+61.50$**) by **$-180.86$ veh-h/shift** ($[-313.58, -48.14]$, $P = 0.0042$).

![Fig6](figures_v23/Fig6.pdf)
**Figure 6 | Full-policy probing cost, single-probe time-by-approach mechanism and paired approach contrasts.** **a**, Full-policy Probe $-$ Censored shift delay allocation ($H = 5,400$ s, $n = 20$ histories, $t_{{19}}$ 95% CI) for Barcelona 0% (left: $+13.96$ $[+6.42, +21.49]$; 44 probes, 37/44 pre-70 s hits, 0/44 target flips) and same-endpoint Salt Lake City 0% ($+48.52$) & 20% ($-54.49$, right; imprecise). **b**, Top: Barcelona 0% single-probe time $\\times$ approach cross-decomposition starting from the censored baseline ($t_{{19}}$ 95% CIs; exploratory $I = +3.66$ $[+0.77, +6.56]$, $P_t = 0.016, P_W = 0.023$; post-window later departures $+7.00$ $[+1.86, +12.15]$ of $+9.86$). Bottom: shift-clock 60-s cumulative excess travel time $\\Delta J(h)$ separating full-policy ($+13.96$) from single-probe sum ($+11.37$). **c**, Full-policy shift delay changes vs fixed timing ($n = 20$, $t_{{19}}$ 95% CI). **d**, Direct paired approach contrasts around zero on Barcelona 0% (veh-h/shift, simultaneous max-$|t|$ 95% CIs) for Probe $-$ Censored (primary, sum $+13.96$) and Probe $-$ Always meter (secondary, sum $+50.76$).

**Table 1 | Policy trade-offs across evaluated scenarios and comparison regimes (delay differences in veh-h/shift for shifts and veh-h/event for static replays unless marked %; Direct paired contrast reports only explicit same-unit $A - B$ delay contrasts; full evidence-tier matrix in Supplementary Table S1a).**

| Scenario & regime | Eval. unit ($n$) | Always meter | Selective / ex-ante arm | Direct paired contrast | Other benchmarks & key trade-off |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay ($\\rho \\ge 0.45$) | Events ($100$) | Soft hold ${par0_sw_alw['pct_mean']:+.2f}\\%$ (spans 0) | Ref. $\\{{1\\}}$ ${par0_sw_ref['pct_mean']:+.2f}\\%$ ($+1.57$ veh-h) | — | Same-bypass no-hold ${par0_nh_alw['pct_mean']:+.2f}\\%$; pressure ${p10b_g0['pct_mean']:+.2f}\\%$ (spans 0) to ${p10b_v0['pct_mean']:+.2f}\\%$ (Table S4b) |
| Paris 0% dev. shifts ($\\rho \\ge 0.45$) | Histories ($6$) | $+2.30\\%$ ($t_5$ spans 0) | IPW-15% $+3.95\\%$ ($t_5$ spans 0) | — | Unmetered mismatch 26.7%; realized neg. cov. 85.1% vs base 42.9% |
| BCN 1,350 fixed 360-s | Seeds ($20$) | Fixed $+0.74\\%$ (20%); Soft $+0.93\\%$ (20%, spans 0), $+6.64\\%$ (0%) | — | — | Post-hoc no-hold $-0.73\\%$ (20%); Grégoire $+9.6$–$+10.2\\%$ (seeds 601–620; Table S4 uses 9001–9020) |
| BCN 1,875 static ($n=100$, 0%) | Events ($100$) | Soft hold ${bcn0_sw_alw['pct_mean']:+.2f}\\%$ ($[-8.59, -3.96]\\%$) | Ref. $\\{{1\\}}$ ${bcn0_sw_ref['pct_mean']:+.2f}\\%$ (spans 0) | — | 2L $-10.24\\%$, 3L $-8.75\\%$, 4L $-2.88\\%$ (spans 0); no-hold $+7.3$–$+13.0\\%$; cap: soft 46/100 vs fixed/no-hold 3/100 |
| BCN 1,875 pre-spec. shifts | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | Ex-ante $-14.52\\%$; Probe $-6.61\\%$ | Probe $-$ Cens. $+13.96$ ($+5.74/+5.19/+3.03/+0.0004$); Probe $-$ Alw. $+50.76$ | 37/44 pre-70 s probes; explor. $I = +3.66$; up. cross $+3.86$–$+6.89$ vs fixed |
| SLC 0% static replay | Events ($200$, 1 path) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | Alw. $-$ Ref. $-3.25$ (spans 0; $P_W=0.004$) | Fixed hold $B_A$ flips ($+5.31 \\to -29.54$) |
| SLC 0% pre-spec. shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | Ex-ante $-21.86\\%$; Probe $-15.01\\%$ | Probe $-$ Cens. $+48.52$ (spans 0); Alw. $-$ Ex. $-8.68$ (spans 0) | 5/5 app. sim. $<0$ (sel.); $\\pi_0$ neg. cov. {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} |
| SLC 20% static replay | Events ($200$, 1 path) | $-22.63\\%$ ($-39.14$) | Ref. $\\{{1\\}}$ $-8.34\\%$ ($-14.42$) | Alw. $-$ Ref. $-24.72$ (CI $<0$) | Incident-free $\\mathrm{{PPV}}^*$ to 53.4%; 180 s 80.34% |
| SLC 20% pre-spec. shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | Ex-ante $+6.85\\%$; Probe $+2.69\\%$ | Probe $-$ Cens. $-54.49$ (spans 0); Alw. $-$ Ex. $-180.86$ ($P=0.0042$) | 0/6 app. sim. $<0$ (Alw. 6/6 pt. $<0$); skewed $C_{{\\mathrm{{cal}}}}$ ($+23.79$ vs $+0.67$) |

## Discussion

### Separating label observability from delayed probing costs

Short-horizon arterial evaluations conflate two distinct questions: which queue labels are already observable before control acts, and who bears the delay when protection is withheld. Prior work protects upstream junctions [@noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter], couples control with identification [@huang2016_dualcontrol; @heydecker2004_feedback], addresses selective labels and partial feedback [@lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @yang2026_semibandit_conformal], and models switchback carryover [@bojinov2023_switchback; @jia2023_clustered_switchback; @wen2025_switchback_carryover]. Unlike randomized switchback trials, our common-seed deterministic replays isolate probing-policy delay across windows, streets and departure cohorts. In Barcelona, 37/44 probes met the 1-s queue criterion before earliest enablement—meaning continuous pre-actuation sensing would confirm those positives without withholding metering—while the probing policy still added $+13.96$ veh-h/shift. Single-probe perturbations loaded in-window delay onto the critical cross-street while mean additional arterial delay stayed near zero, before larger arterial delay accrued afterwards (exploratory $I = +3.66$) and fell largely on later departures ($+7.00$ of $+9.86$ veh-h/shift). Terminal slot 4 was inconclusive ($+0.64$ $[-0.12, +1.40]$; 8/12 $>0$, 7/12 post $>$ in), while Salt Lake City estimates reversed sign across diversion levels, defining a conditional corridor mechanism rather than a universal law.

### Operational evaluation protocol and limits of precision rules

What transfers across corridors is a **four-step evaluation protocol**, not fixed green splits or an endorsement of 20% online probing: agencies should (i) anchor queue endpoints on legal through-lanes and separate pre-actuation observability from control-altered outcomes; (ii) distinguish external, fixed-holdout ($\\pi_0$) and live-continuation ($\\pi_{{>i}}$) targets [@vangeloven2020_predictimand; @murphy2003_dtr]; (iii) track finite-horizon scheduled-departure delay (including unentered demand) past the cutoff under one common definition; and (iv) audit every approach under explicit comparators [@arora2026_nc]. Without independent queue sensing, verified safety constraints and authority, agencies should retain existing controls rather than running exploratory holdouts. Precision alone cannot govern metering: negative $G, C$ invert break-even rules ($p < 39.03\\%$), selective triggering flips pool averages ($+5.31$ vs $-29.54$) and overstates censored savings ($+52.30$ vs $+18.86$), and skewed false-positive costs inflate thresholds ($+23.79$ mean vs $+0.67$ median).

### Evidence scope

Observational archives test propagation components and retrospective detection rather than in-road control (California 5-min loops, retrospective entry/tie-break, 10–470 min window; Peachtree logs vs Lankershim inferred release; UDOT lags; Paris 1-h reversal; Austin $n = 50$). Policy contrasts are SUMO counterfactuals rather than field trials [@arora2026_nc; @han2024_field_spillover], assuming dispatch at $t_0+60$ s, enablement at $t_0+70$ s (before physical phase divergence) and simulator-confirmed 1-s labels when $A_i = 0$ (omitting pedestrians, transit and unmodeled diversion; 10 summed colliding-vehicle steps in static runs, Table S20; Barcelona 1,874.9 scales daily counts via $K = 0.070$; SLC 20% reused the 0% model).

## Methods

### Two-front kinematic bounds and algebraic checks

Under a triangular fundamental diagram (free-flow speed $v_f$, backward release speed $w > s > 0$, jam density $k_b$, critical density $k_c$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L$ yields tail speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$, reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. Upstream contact occurs strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff both $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ yields $x^* < L$ without arrival). Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$; when $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$. Finite integer- and rational-scaled algebraic identities supporting our threshold, selection, Shapley [@shapley1953_value] and telescoping expressions were mechanically checked in Lean 4 (finite algebraic identities only, not continuous-time PDEs or field traffic; Table S1b).

### Empirical archives and measurement definitions

**NGSIM trajectories.** Raw 0.1-s trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min session baselines (resolving 1,659 identifier collisions) and bridged across intra-intersection links. At each 0.1-s frame, slow vehicles ($v \\le 1.5$ m s$^{{-1}}$, front bumper $\\ge -3$ m) were chained upstream from the downstream-most lead vehicle within 45 m of the stop line across $\\le 15$-m gaps. We retained a cycle if the **maximum queue-tail distance across the six frames from 0.5 s before release through the release frame reached at least 10 m** (ordinary filter $[-5, L+40]$ m vs extension rear-bumper gate $[L-10, L+60]$ m); reported cycle growth is **post-release maximum tail minus full pre-release maximum tail**, where both slices share the release frame. **Peachtree** cycles ($n = 148$ union; post-release to next red) aligned directly to official FHWA signal logs; on 542 ambiguous-length entities, every 0.1-s frame was checked in double precision ($\\varepsilon = 10^{{-9}}$ m outward margin) against $[L-10, L+60]$ m before computing outward-rounded enclosures (Table S6). For **Lankershim** ($n = 246$), release was inferred without executed signal logs from stop-to-move transitions (stopped duration $12\\text{{–}}180$ s with $\\ge 85\\%$ stopped over 10 s to $\\ge 50\\%$ moving over 2 s; post-release extends to the next stop searched from $+4$ s onward ($\\ge 85\\%$ over 3 s) or 45 s, requiring $\\ge 2$ s of post-release frames). Virtual 6-m midpoint loops evaluated a 25% occupancy rule over 0.1–300 s bins on same-trajectory lane-time cells (not independent detectors), defining frame-level physical queue presence as a connected tail reaching at least half the segment with $\\ge 2$ slow vehicles and requiring $\\ge 25\\%$ of bin frames (at least 25 of 100 frames at 10 s, not required contiguous) for both occupancy and physical presence, leaving empty-denominator false negatives undefined (10-s alarm PPV: Peachtree 76/465 = 16.34%, Lankershim 273/1,140 = 23.95%).

**UDOT Signal 7181.** May 2018 high-resolution logs [@smaglik2007; @samandar2023] joined to the signal workbook provided 5,471 weekday evening cycles (zero active preemptions). Advance-detector reach clipped pre-red 180-s inflow to $[0.02, 0.45\\,n_{{\\mathrm{{lanes}}}}]$ veh s$^{{-1}}$, required the **maximum of the 15 per-second 5-s trailing mean occupancies** immediately before red to stay $< 0.45$, searched the **half-open** interval $[t_{{\\mathrm{{red}}}}, \\min(t_{{\\mathrm{{next\\,red}}}}, t_{{\\mathrm{{green}}}} + \\min(\\mathrm{{round}}(\\text{{red dur.}}), 60)))$ for first 5-s trailing occupancy $\\ge 0.60$, flagged strictly post-green arrivals via $\\mathrm{{lag}} > 0$, and binned regimes on four-decimal rounded $(\\Phi, \\Psi)$ ($\\mathrm{{round}}(\\Psi, 4) \\ge 1.0$); within-cluster weighted differences ($n_1 n_0/(n_1+n_0)$ weights; permutation $P$) are reported separately from pooled risk differences and cluster-bootstrap 95% CIs (two-lane sensitivity reduces southbound capacity only: 691 southbound wedge, 4,776 subcritical, 4 supercritical cycles; 22/46 day-by-approach clusters with common support). Five conservation models ($v_f = 17.88$ m s$^{{-1}}$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, $\\Delta x_{{\\mathrm{{eff}}}} = 28.96/29.72$ m, CFL $\\le 0.618$) received identical CTM-admitted inflow (shared cap 3.9516% May 1–18 with 1.3417 veh [0.0012%] extra LTM rejection; 3.864% May 21–31 with zero extra; mass error $\\le 3.7 \\times 10^{{-10}}$); lumped/point-queue stop-zone proxies use $\\min(1, Q/K_{{\\mathrm{{zone}}}})$ alongside whole-link sensitivity (Note 4).

**Municipal archives.** California 5-min freeway records [@gou2025_traffident] spanned five months (fixed chronological split: May 2023 train, Oct 2023 cal, May/Oct/Nov 2024 eval; 72,348 mother incidents, 67,249 matched pairs in Fig. 2, 13,969 Nov 2024 forecasts in Fig. 3). Start timestamps were **floored** to the 5-min grid while durations were **rounded** to 5-min bins ($\\max(2, \\mathrm{{round}}(\\Delta/5))$); raw records were merged by 2-mi/15-min union-find clustering using archive-derived end times, filtered to $\\Delta \\in [10, 240]$ min before and after merging, tie-broken retrospectively by longest archived duration when multiple records shared a 5-min start slot (framed explicitly as a retrospective archive study; Note 2), required all three pre-incident 5-min slots to be valid and drop-free, mapped to the second upstream same-direction loop station (first $\\le 2.4$ km, spacing $\\ge 350$ m, second $\\le 6.5$ km, $\\ge 0.03$ mi), and paired to $-7/+7/-14/+14$-d comparison windows excluding other incidents within 3 mi on the same road and direction. Ex-post propagation uses **two distinct endpoints**: propagation hit, first-hit and peak are evaluated strictly inside $[t_0, t_0 + 2\\Delta)$, whereas the $\\ge 75\\%$ valid-data completeness screen spans $[t_0, t_c + \\max(60\\,\\mathrm{{min}}, \\Delta))$ (so for a 10-min incident, bins at $t_0+20$–$70$ min affect validity without counting as propagation hits). The proxy sets $w = 5$ m s$^{{-1}}$, $x_0 = 0$, $q_{{\\mathrm{{in}}}} \\le 0.99 q_{{\\mathrm{{cap}}}}$, $q_{{\\mathrm{{bot}}}}$ from the first-station 15-min minimum flow (default $0.50 q_{{\\mathrm{{cap}}}}$, capped $\\le 0.95 q_{{\\mathrm{{in}}}}$), $k_{{\\mathrm{{inc}}}} \\ge k_{{\\mathrm{{in}}}} + 0.005$, $s \\in [0.05, 0.95 w]$, $L \\ge 100$ m and $R = \\Phi / \\max(1 - s/w, 0.05) \\ge 1$. Baselines use prior-month same weekday/weekend 5-min median speed $v_0$ and 90th-percentile occupancy $o_{{90}}$ ($v > 0.5$, $v_0 > 15$ mph; hit requires $v < \\min(0.75 v_0, 45)$, $v_0 - v \\ge 12$ mph, and occupancy $> \\max(o_{{90}}, 0.08)$, $v < 35$ mph, or missing occupancy). Online S0 features take maxima over valid bins and fall back to default zero (as does missing pre-incident S1 flow) when all bins are missing, distinct from observed zeros. In Nov 2024, 14,333 incidents minus 364 pre-issue drops yielded 13,969 forecasts at $t_0 + 10$ min (9 partial pre-issue missingness); over variable $[t_0 + 10, t_0 + 2\\Delta)$ (10–470 min), first valid hit confirms $Y = 1$ at $t_{{\\mathrm{{hit}}}} + 1$ (slot end), whereas $Y = 0$ confirms at $t_0 + 2\\Delta$ only with $\\ge 75\\%$ valid coverage ($M = 37, 44, 29$ censored across May, Oct, Nov 2024; Note 2). For **Paris** 1-h records (`Ouvert -> Barré -> Ouvert`; 1–24 h; two-hop/$\\pm 1$-h clustering preferring longest then earliest; first qualifying upstream segment; clean pre-window; $-7/+7/-14/+14$-d first qualifying control; occupancy $> \\max(P_{{90}}, 15\\%)$ and $+5$ pp above past 45-day baseline; $n = 149$ pairs, 62 day clusters), we classified each matched pair across two equal-length hourly intervals—during closure $[t_s, t_c)$ and **at or after the recorded end** $[t_c, t_c + \\Delta)$ (including hour $t_c$, requiring $\\ge \\max(1, \\lfloor 0.75\\,\\Delta \\rfloor)$ valid slots each; pair-level exact two-sided McNemar tests). **Austin** 15-min Bluetooth records ($n = 50$ pairs after excluding 187 candidate control windows; same-month same-day-type slot baseline including contemporaneous/later records; report update time rather than physical clearance; sensor-chain inferred direction; pre-30-min clean check not requiring both pre-slots valid; separate 70% coverage window vs $2\\Delta$ hit window; $v_0 > 8$ mph, $v < \\min(0.75 v_0, P_{{15}})$, drop $\\ge 5$ mph) evaluated average-speed drops. December 2024 Barcelona weekday gauges supplied stations 4073 (27,013 veh day$^{{-1}}$), 4063 (26,556; mean $\\times 0.070 = 1,874.9$ veh h$^{{-1}}$) and 4047 (19,388 $\\times 0.070 = 1,357.2$ veh h$^{{-1}}$; synthetic cross-streets in Note 3).

### Conformal calibration, queue-extension endpoints and counterfactual replay

**California replay versus SUMO adaptive calibration.** On California ($n = 13,969$ Nov forecasts; $M = 37, 44, 29$), pairwise rank-swap sweeping computes exact worst-case min/max fixed-model AUROC bounds across $2^M$ missing-label completions. All four $2 \\times 2$ conformal arms share the same predictor, calibration pool and evaluation stream, but apply slightly different finite-sample quantile rank rules: static split-conformal computes $q = \\min(1, \\lceil(n + 1)(1 - \\alpha)\\rceil/n)$ with empirical “higher” quantile (1-based rank $1 + \\lceil(n - 1)q\\rceil$, rank 92 at $n = 100, \\alpha = 0.10$), whereas delayed ACI ($\\gamma = 0.01$, no probing) passes $1 - \\alpha_t$ directly (rank 91 at $n = 100, \\alpha_t = 0.10$; Table S2c). In SUMO continuous shifts ($\\gamma = 0.04$, clip $[0.001, 0.999]$), $(\\alpha_0, \\alpha_1)$ and the delayed feedback queue initialize once per 4-shift history and persist across shifts on cumulative time while traffic resets per shift. Class-$y$ thresholds use split-conformal rank $k = \\lceil(n_y + 1)(1 - \\alpha_{{t,y}})\\rceil$ (returning $1.0$ if $k > n_y$ under augmentation and $s_{{(n_y)}}$ under capping; Algorithm S2), updating $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\gamma w_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{C}}(x_i)]))$ at maturation ($T_{{\\mathrm{{avail}}}} \\le T_{{\\mathrm{{issue}}}}$) for both positive and negative realized labels (probed positives update $\\alpha_1$ with pre-clip step up to $0.04 \\times 5 \\times 0.10 = 0.02$), alerting iff $\\hat{{C}}_i = \\{{1\\}}$, with holdout probing ($q = 0.20$) exclusively on singleton $\\{{1\\}}$ alerts weighted by $w_i = 1/q$ [@horvitz1952].

**Simulation suites, endpoints and information roles.** Primary SUMO experiments total **{tot_runs:,} runs** (plus auxiliary stress tests and separately tabulated same-seed movement-sensitivity runs; Table S20). The **primary endpoint $y_{{\\mathrm{{chain}},25}}$ is the first 1-s observation** of a connected slow-vehicle chain ($v \\le 1.5$ m s$^{{-1}}$) on ordered external critical edges $E_{{\\mathrm{{crit}}}}$ during $(t_0 + 60, \\min(T_{{\\mathrm{{end}}}}-1, t_0 + 1200)]$ s, seeded exclusively from the single downstream-most slow vehicle $\\le 25$ m from the stop line and chained upstream across $\\le 15$-m gaps to $\\le 25$ m of the upstream entry ($d_r = d_f + \\mathrm{{len}}$; **5-s sustained contact is a separate sensitivity check**; hits inside the pre-actuation gap $(t_0+60, t_0+70]$ s are audited separately and never attributed as prevented by current-slot control; Algorithm S1, Table S7a), verified against legal end-to-end through tracks and junction internal links. Three information roles remain separate: (i) issue-time inputs (10-s summaries plus assumed dispatch at $t_0 + 60$ s, without future duration); (ii) online feedback measurement (simulator-confirmed 1-s label $y_{{\\mathrm{{obs}},i}}$ maturing at $\\min(t_{{\\mathrm{{hit}}}}, t_0+1200)$ s when $A_i = 0$); and (iii) offline counterfactual labels ($Y_i(\\bar{{0}}), \\pi_0, \\pi_{{>i}}$). Stage 1 ($n = 1,100$) fit five-fold L2 logistic models at $t_0 + 60$ s (admission $\\ge 5$ train, $\\ge 1$ cal per class: SLC 41/59, Barcelona 89/11, Paris stopped 100/0; SLC 20% reused the 0% model with 20%-bypass payoffs; Table S18). Stage 2 ran **20 independent adaptive histories** per eligible stratum $\\times$ 4 sequential 90-min (5,400-s) shifts (shifts 1–2 $[0.85, 1.15]$, shifts 3–4 $[1.00, 1.30]$; vehicle departures generated through $5,340$ s) $\\times$ 4 **non-overlapping** blockages ($\\Delta \\in [60, 480]$ s; independent $\\pm 30$ s jitter around $600+900k$ s onsets; enablement $t_0 + 70$ s) across 7 arms (1,680 shifts).

**Counterfactual replay and common-definition decomposition.** Because serialized reloads diverged on same-policy controls (Table S13), pure three-world evaluation assessed all $n = 2,880$ arm-events via common-prefix replay from $t = 0$ or exact action-identical reuse with identical seeds, demand and shift-start calibration state—preserving identical realized prefix actions $A_{{<i}}$ strictly for the **two history-preserving worlds** ($\\pi_0$ and $\\pi_{{>i}}$), whereas the external baseline $Y_i(\\bar{{0}})$ holds metering off from $t = 0$ (Algorithm S2). Across all 480 pair-shifts, differing slots between censored ($a^C$) and probing ($a^I$) vectors were partitioned into $P$ and $E$ and evaluated over $H = 5,400$ s (telescoping $\\le {res_up}$, approach-class sum $\\le {cls_up}$; Table S16) under

$$J(h; a) = \\frac{{1}}{{3600}} \\sum_{{i : t_{{\\mathrm{{dep}}, i}} < h}} \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}(a), h) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, h - t_{{\\mathrm{{dep}}, i}}\\right)\\right),$$

where $t_{{\\mathrm{{dep}}, i}}$ is each vehicle's **scheduled departure time** (including unentered vehicles, truncated at $H = 5,400$ s). Successive differences of cumulative excess travel time at $t_1 = t_{{\\mathrm{{issue}},p}}$, $t_2 = \\min(5399, t_{{0,p}}+1200)$ and $H$ recover full-shift delay ($J(5400) = D$), multi-probe interaction $M(h)$, signed excess delay $J_{{\\mathrm{{sig}}}}(h)$ and approach-class sums $\\sum_c J_c(h) = J(h)$. Per-history 4-cell values from the 60 archived per-history shift records yield the exploratory paired time-by-approach interaction $I = (\\text{{Post}} - \\text{{In}})_{{\\mathrm{{main}}}} - (\\text{{Post}} - \\text{{In}})_{{\\mathrm{{crit}}}}$, 20-history departure-cohort CIs and terminal-slot versus non-terminal-slot paired post-minus-in contrasts (Table S16e).

### Microscopic control, green-time mapping, statistical inference and 40-city OSM audit

All SUMO [@sumo2018] runs used decoupled paired departure schedules (`time-to-teleport = -1`). Dynamic blockages capped affected lanes to $0.001\\,\\mathrm{{m\\,s^{{-1}}}}$ over $[t_0, t_0 + \\Delta)$ and restored nominal limits at $t_0 + \\Delta$; dynamic bypass rerouted affected-arterial departures scheduled over $[t_0+30, t_c+120]$ s (static up to $t_c+180$ s). Signed Varaiya (Eq. 21) [@varaiya2013] and capacity-aware Grégoire (Eq. 5, Alg. 1; $m = 2$, work-conserving tie-break comparing unblocked weighted demand before retaining the active phase) [@gregoire2015] use link vehicle counts (including moving vehicles) and downstream aggregation as specified in Note 3; at Paris's joined signal on Boulevard Saint-Germain / Rue Danton, we included the Rue Danton intra-junction two-hop cross-to-arterial turn (159.2 veh h$^{{-1}}$) in cross-street phase pressure, verified 1-to-1 route-movement coverage across all 25 configured cross-street route-approach combinations (10 SLC, 7 Paris, 8 Barcelona), and confirmed exact 0.0 veh-h fixed-timing baseline identity across all 240 Paris baseline runs (40/40 per-seed + 200/200 per-event) alongside 560 pressure runs (800 runs total; Table S4b, Note 7). State-based recovery detection reads a ~10-s lagged buffer, suppresses exit for 30 s ($t < t_{{\\mathrm{{act}}}} + 30$ s), and ends active metering once 20-s trailing mean speed ($\\ge 0.50 v_{{\\mathrm{{ff}}}}$), 20-s trailing mean storage-ratio density ($\\rho \\le 0.25$, $7\\,\\mathrm{{m/veh}}$ storage) and instantaneous lagged halted count ($\\le 2$) persist jointly for 15 consecutive seconds, or at safety timeout $t_0 + 660$ s from onset (98/320 Always/Ex-ante, 83/207 Censored, 64/164 Probe-weighted Barcelona actuations; Table S14), entering a post-recovery hold (60 s SLC, 28 s Barcelona, 24 s configured Paris). Every 1 s during active or hold phases, nominal plans $(C, g_{{\\mathrm{{main}}}}, g_{{\\mathrm{{cross}}}}, y, a_r, g_{{\\min}}) = (108, 62, 36, 3, 2, 12)$ s (SLC), $(80, 50, 20, 3, 2, 12)$ s (Paris) and $(90, 52, 28, 3, 2, 12)$ s (Barcelona) ($G_{{\\mathrm{{tot}}}} = g_{{\\mathrm{{main}}}} + g_{{\\mathrm{{cross}}}}$) compute $h_d = \\mathrm{{clip}}((0.65 - \\rho_{{\\mathrm{{up}}}})/0.40, 0, 1)$ ($0.35\\times$ during hold when $\\rho_{{\\mathrm{{crit}}}} < 0.22$); when $h_d > 0.02$, upstream signals (hop weights $1.0, 0.72$) cut toward $\\max(g_{{\\min}}, \\mathrm{{round}}(0.20\\,G_{{\\mathrm{{tot}}}}))$ and the local signal (when active or $\\rho_{{\\mathrm{{crit}}}} > 0.35$) cuts at $0.75\\,h_d$ toward $\\max(g_{{\\min}}, \\mathrm{{round}}(0.45\\,G_{{\\mathrm{{tot}}}}))$—directionally on two-way SLC and symmetrically on one-way Barcelona/Paris (Note 2). Single-event CIs use 10,000 paired ratio-of-means bootstrap resamples (4,000 for 10 archived hold/no-hold arms in Fig. 4b; Note 3) and deterministic pre-specified two-sided Wilcoxon signed-rank tests (`zero_method="wilcox"`, exact mid-rank sign-flip iff nonzero count $\\le 50$ without ties in $|d_i|$, else asymptotic normal). Approach analyses report marginal and full-sample-SE centered bootstrap simultaneous max-$|t|$ CIs plus unrounded raw and Holm–Bonferroni Wilcoxon $P$-values. Dynamic adaptive CIs cluster by independent calibration history ($n = 6$ $t_5$; $n = 20$ $t_{{19}}$; Farey(16) exact rational ratios in Table S15). For the 40-city OpenStreetMap audit (`trunk`–`tertiary`, ramps excluded, $4 \\times 4$ km local projection, Liang–Barsky clipped), directed chains enforce `oneway`/roundabout tags with $\\le 45^\\circ$ deflection at multi-successor branches, collapsing degree-2 vertices before computing weakly connected components [@boeing2025].

## Data availability

Public empirical archives are available at USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796; https://github.com/XAITraffic/XTraffic; https://www.kaggle.com/datasets/gpxlcj/xtraffic/; May/Oct 2023 and May/Oct/Nov 2024) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`), City of Austin Open Data (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`: `f24b813b-f7ca-44fa-98e8-62efb35e72c5`, `5b2c39d8-2f51-4fc5-9478-a479b77f9a48`) and OpenStreetMap via Overpass API. Un-subsampled Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig6.csv`, `Source_Data_FigS1_osm40.csv` and `Source_Data_Dictionary.csv`) accompany this article, including event-timeline milestones, Lankershim stop-to-move counts, exact-integer California monthly ratios and count-derived grid ratios with `NA` zero-control cells, the California $2 \\times 2$ conformal table with uniquely reconstructed singleton alarm recall, Paris Rue Danton pressure benchmarks, Stage-2 pre-actuation alert counts, the Salt Lake City $2 \\times 2$ directional matrix, 6-decimal 20-history paired Barcelona delay differences, 20-history four-cell time-by-approach tables, exploratory interaction, departure-cohort and slot-level paired contrasts, and four-class direct paired approach contrasts. Compact numerical summaries, Natural Earth 1:110 million land geometry and the bibliography registry regenerate all manuscripts, tables and figures offline; raw preprocessing or microscopic rollouts require the archived public inputs and Eclipse SUMO 1.25.0.

## Code availability

Simulation, controller, counterfactual-replay, statistical-analysis, Lean 4 algebraic-check and figure-generation scripts are archived in the project repository for peer review and will be deposited in a permanent public archive with an open-source license upon publication.

## Acknowledgements

We thank the agencies maintaining open traffic archives (USDOT FHWA, UDOT, Caltrans/TraffiDent, Ville de Paris, City of Austin, Ajuntament de Barcelona) and OpenStreetMap contributors.

## Author information

Author affiliations, contributions and corresponding-author contact details will be finalized during journal submission.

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
