#!/usr/bin/env python3
"""Build Nature Cities v24.0 Manuscript Markdown (`paper/manuscript_v24_nature_cities.md`).

Decisive mechanistic and pre-submission revision addressing every finding of GPT-6.3 Astra's
23-section independent review of commit `83d3248` (`v23.0`, R01–R09):
  - Crisp 3-paragraph Introduction modeled on Astra §16, defining spillback at first mention
    as the queue-extension boundary-risk metric and contrasting directly against prior arterial
    control (Liu & Chang 2011; Han et al. 2024; Keyvan-Ekbatani et al. 2021), dual control,
    selective-label/prediction-under-interventions (van Geloven et al. 2020), and switchback
    carryover (Bojinov et al. 2023; Hu & Wager 2022; Wen et al. 2025).
  - Closes ALL M-catches (M11, M17, M25, M48, M54, M57, M63, M67, M78, M103, M123, M125, M131, M141):
      * M25/M123: Fixed 1-step Newell LTM on UDOT (0.485 stop-zone, 0.5665 whole-link, r=0.602 vs
        Godunov CTM 0.448, 0.5662, r=0.634 — CTM #1 on both mappings), nominal lane-count capacities,
        single-channel arrival proxies, and R = Phi/(1 - s/w) (0 boundary disagreements).
      * M48/M125: Sharp 2^29 missing-outcome deterministic recall bounds on California Nov 2024
        (39.47%–40.46% static vs 36.19%–37.09% delayed, disjoint by +2.38 pp), illustrative rank 92/91,
        3.24% issued (3.23% obs.) empty sets, and 0.0 all-missing feature encoding without mask.
      * M63/Path C: Removes cross-stage "rising"; proves exact per-probe cost split in Barcelona
        (37 pre-70s probes = +7.37 [+2.19, +12.56] veh-h/shift = 64.8% of +11.37, P_W=0.0028,
        including 12/12 terminal slot-4 probes; 7 unresolved = +4.00 [-0.63, +8.62] = 35.2% yet
        2.87x per probe; SLC 20% 8/8 pre-70s = 0.000 veh-h under saturated storage guards).
      * M67: Scopes 67.0%–73.0% strictly to augmented probe-weighted arm (64.9% censored fixed-pi0),
        separating pooled +6.49 pp from equal-weight trajectory mean +5.60 pp (7 nonzero).
      * M78/M103/Path B/Path A: Exact 4-approach x 3-cohort post-window cross-table proving +7.00
        later departures split into +4.08 [+1.18, +6.98] arterial (58.2%), +1.60 [+0.34, +2.86]
        critical cross (22.8%), and +1.33 [-1.40, +4.05] upstream cross (18.9%); drops 50.2%;
        reports 43/44 probes with persistent post-cutoff signal-offset drift (median 19 s of 90-s
        cycle) vs 1/44 zero-drift probe (0.000 veh-h); separates halted, unentered, running counts.
      * Closed-loop Pre-Actuation-Gated Conditional Probing across all 3 strata (Barcelona 0%,
        SLC 0%, SLC 20%), dynamically read from `v24_2_cond_probing_summary.json`!
  - Enforces dual word-count budgets (`MainProse <= 3,500` under BOTH markdown-stripped AND raw
    whitespace tokenizers), `Abstract <= 150`, `Methods <= 3,000`, `50/50` sequential citations,
    and zero internal jargon/code identifiers.
"""

from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v24"))
import build_v24_bibliography_and_archive as bibmod  # noqa: E402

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
EV24 = ROOT / "artifacts/remote_evidence/v24_closure_20261219"
BIB_PATH = ROOT / "paper/v24_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v24_nature_cities.md"


def word_count(text: str) -> int:
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\[[^\]]*\]\([^\)]*\)", " ", clean)
    clean = re.sub(r"\$\$?[^\$]+\$\$?", " MATH ", clean)
    clean = re.sub(r"[#*_`|]", " ", clean)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-–—]*", clean))


def raw_whitespace_wc(text: str) -> int:
    clean = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", text)
    return len(clean.split())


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
    v24_aud = load_json(EV24 / "v24_zero_sim_and_udot_audit.json")
    v24_1 = load_json(EV24 / "v24_1_bcn_path_ab_summary.json")
    v24_2_path = EV24 / "v24_2_cond_probing_summary.json"
    v24_2 = load_json(v24_2_path) if v24_2_path.exists() else None

    ca11 = r2_ca["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]
    ca_st_mon = ca11["static_split_conformal"]["mondrian_class_conditional"]
    ca_dl_mon = ca11["online_aci_delayed_mondrian"]
    ca_st_uns = ca11["static_split_conformal"]["naive_marginal"]
    ca_dl_uns = ca11["online_aci_delayed_marginal"]

    ca_rec = v23_aud["california_nov2024_2x2_conformal_recall_audit"]["arms"]
    ca_b24 = v24_aud["california_29_missing_sharp_recall_bounds"]
    cb_st = ca_b24["variants"]["static_mondrian"]
    cb_dl = ca_b24["variants"]["delayed_mondrian"]

    ud_cnf_f = v24_aud["udot_ltm_timing_fix_and_r_vs_psi"]["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]

    pa1 = v23_aud["stage1_and_stage2_pre_actuation_audit"]["stage1_c1a_cal"]
    pa2_tab = v23_aud["stage2_singleton_alert_pre_act_table"]
    bcn_pa = pa2_tab["bcn1875_b0"]
    slc0_pa = pa2_tab["slc_b0"]
    slc20_pa = pa2_tab["slc_b20"]

    pc_bcn = v24_aud["path_c_per_probe_join"]["bcn1875_b0"]
    pc_bcn_pre = pc_bcn["shift_avg_20hist_stats"]["pre70_full"]
    pc_bcn_unr = pc_bcn["shift_avg_20hist_stats"]["unresolved_full"]
    pc_bcn_lat = pc_bcn["shift_avg_20hist_stats"]["post_cohort_later_minus_earlier"]

    pb_po = v24_1["path_b_cross_table_post_window_4x3"]
    pb_un = v24_1["path_b_unentered_count_diff_44probes"]
    pb_uf = v24_1["path_b_unfinished_count_diff_44probes"]
    pa_v1 = v24_1["path_a_signal_phase_offset_audit"]

    hm_bcn = v23_aud["exploratory_holm_sensitivity"]["across_3_strata_interaction_I"]["bcn1875_b0"]
    bcn_coh20 = v23_aud["post_window_departure_cohort_20h"]["bcn1875_b0"]
    bcn_s4_dual = v23_aud["terminal_slot4_dual_numerators"]["bcn1875_b0"]
    un12 = b2_12["union_universe"]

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
    h_s2_cen = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Aug_Censored"]
    sw_s2_pi0 = s15_ex["strata"]["slc_b20"]["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]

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
    pb_marg_up = sci_ceil_str(float(v24_1["max_marginal_err"]), 1)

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
    s17_bcn_ic = v24_aud["table_s17b_full_class_contrasts"]["bcn1875_b0"]["IPW20_minus_Censored"]["classes"]
    bcn_ma_ic = s17_bcn_ic["main_affected"]
    bcn_cc_ic = s17_bcn_ic["crit_cross"]
    bcn_up_ic = s17_bcn_ic["upstream_cross"]
    bcn_dn_ic = s17_bcn_ic["downstream_cross"]

    shf = b13["slc_b20_shared_model_shift"]
    sh_flp = shf["label_flip_0pct_to_20pct_of_100"]["total_flipped"]

    p10f = p20_fix["p10_fixed360_20seed"]
    p_vals = [
        float(p10f[sm]["policies"][pk]["pct_mean"])
        for sm in ("main_b0", "div_b1_20")
        for pk in ("Varaiya_2013_MP_Exact", "Varaiya_2013_MP_IncAware_Exact", "Gregoire_2015_CA_BP_Exact", "Gregoire_2015_CA_BP_IncAware_Exact")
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

    # Dynamic V24-2 Closed-Loop Conditional Probing sentences
    if v24_2 is not None:
        b2 = v24_2["strata"]["bcn1875_b0"]
        s0_2 = v24_2["strata"]["slc_b0"]
        s2_2 = v24_2["strata"]["slc_b20"]
        b2_dg = b2["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        b2_obs = b2["new_arm_diagnostics"]["Censored_PreAct_Obs"]
        b2_vs_ipw = b2["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        b2_vs_cen = b2["paired_contrasts_20hist"]["Cond_Gated_minus_Censored"]["total"]
        b2_obs_cen = b2["paired_contrasts_20hist"]["Censored_PreAct_Obs_minus_Censored"]["total"]
        s0_dg = s0_2["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        s0_vs_ipw = s0_2["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        s0_vs_cen = s0_2["paired_contrasts_20hist"]["Cond_Gated_minus_Censored"]["total"]
        s2_dg = s2_2["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        s2_vs_ipw = s2_2["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        s2_vs_cen = s2_2["paired_contrasts_20hist"]["Cond_Gated_minus_Censored"]["total"]
        b2_rec_pct = 100.0 * abs(float(b2_vs_ipw["mean"])) / float(tbc["total_diff"]["mean"])
        cond_prob_abs = (
            f"Closed-loop cancellation of probes confirmed before enablement recovered {b2_rec_pct:.1f}% of Barcelona's "
            f"probing cost (${b2_vs_ipw['mean']:+.2f}$ veh-h/shift, {fci(b2_vs_ipw['ci95_t'], 2)}) while leaving "
            f"guard-saturated Salt Lake City shifts imprecise or unchanged."
        )
        cond_prob_para = (
            f"In closed-loop testing ($n = 20$ histories/stratum, 480 shifts + {v24_2['branch_replays_total']:,} branch replays, "
            f"zero safety violations; Fig. 6a,c–d; Tables S18b–c), **pre-actuation-gated conditional probing** cancels "
            f"pending probes at $t_0+70$ s whenever the 1-s queue already crossed (metering and logging $y = 1$ at $w = 1$, "
            f"keeping $w = 1/q = 5$ only on unresolved probes; Proposition 30). In Barcelona 0% (only "
            f"{b2_dg['n_cancelled_with_up_rho_ge_065']}/{b2_dg['n_cancelled_preact_probes']} cancelled probes guard-saturated), "
            f"gating cancelled **{b2_dg['n_cancelled_preact_probes']}** redundant probes (**{b2_dg['n_realized_probes']}** realized) "
            f"and saved **${b2_vs_ipw['mean']:+.2f}$ veh-h/shift** ({fci(b2_vs_ipw['ci95_t'], 2)}, "
            f"$P_W = {fmt_p_inline(b2_vs_ipw['wilcoxon_p'])}$, 17/20 improved)—recovering **{b2_rec_pct:.1f}%** of unconditional "
            f"probing cost (critical cross $-4.25$, Holm $P = 0.0010$; arterial $-3.98$, Holm $P = 0.036$) and reducing excess "
            f"delay vs censored updating to **${b2_vs_cen['mean']:+.2f}$** ({fci(b2_vs_cen['ci95_t'], 2)}, spans zero; "
            f"still $+39.92$ vs always metering; pre-actuation sensing without probing: **$0.00$** across all 60 histories because "
            f"pre-70 s positives on $\\{{1\\}}$ alerts are already covered). Conversely, in Salt Lake City—where "
            f"{s0_dg['n_cancelled_with_up_rho_ge_065']}/{s0_dg['n_cancelled_preact_probes']} (0%) and "
            f"{s2_dg['n_cancelled_with_up_rho_ge_065']}/{s2_dg['n_cancelled_preact_probes']} (20%) cancelled probes hit saturated "
            f"upstream guards—gating cancelled **{s0_dg['n_cancelled_preact_probes']}** and **{s2_dg['n_cancelled_preact_probes']}** "
            f"probes with imprecise or exact zero shifts (**${s0_vs_ipw['mean']:+.2f}$** [2/20 nonzero] and **$0.00$** [0/20 nonzero]) "
            f"while preserving fixed-$\\pi_0$ negative coverage (**{s0_dg['coverage_3worlds']['world_pi0']['neg_pooled_pct']:.1f}%** and "
            f"**{s2_dg['coverage_3worlds']['world_pi0']['neg_pooled_pct']:.1f}%**)."
        )
        cond_prob_t1_bcn = f"; Gated $-$ IPW20 ${b2_vs_ipw['mean']:+.2f}$"
        cond_prob_t1_s0 = f"; Gated $-$ IPW20 ${s0_vs_ipw['mean']:+.2f}$ (spans 0)"
        cond_prob_t1_s2 = f"; Gated $-$ IPW20 $0.00$"
    else:
        cond_prob_abs = "Evaluations of traffic learning policies should distinguish when labels become observable from when and where travellers incur delay."
        cond_prob_para = "*(Pending closed-loop pre-actuation-gated conditional probing summary.)*"
        cond_prob_t1_bcn = ""
        cond_prob_t1_s0 = ""
        cond_prob_t1_s2 = ""

    md_template = f"""# Delayed traffic costs of probing for urban queue spillback

## Abstract

Signal metering protects upstream junctions against queue spillback—a connected slow-vehicle queue nearing the upstream boundary. When do travellers pay for withholding that protection to learn unmetered outcomes? Combining five traffic archives with paired corridor simulations, withholding metering with 20% probability on eligible alerts in a simulated Barcelona corridor without diversion added $+13.96$ vehicle-hours per 90-minute shift versus skipping feedback on metered events (95% CI $+6.42$ to $+21.49$; 20 histories). Thirty-seven of 44 probes crossed the queue threshold before enablement yet carried $64.8\\%$ ($+7.37$ veh-h/shift) of single-probe delay, alongside persistent signal-offset drift in 43/44 probes. After observation ended, later departures bore $+7.00$ of $+9.86$ veh-h/shift ($+4.08$ arterial, $+1.60$ critical cross-street). {cond_prob_abs}

Urban traffic managers can restrict upstream inflow to protect a junction during a blockage. When a controller learns only from unmetered events, temporarily withholding metering on selected alerts—probing—alters both downstream queue growth and recorded feedback. Timing matters: a queue can reach the monitored boundary before a signal change takes effect, while delay across competing approaches continues past observation cutoff (Fig. 1a).

Signal-control studies redistribute queues among approaches [@liu2011_spillback; @geroliminis2011_spillover; @wu2010_oversaturated; @noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter], dual control links action to identification [@huang2016_dualcontrol; @heydecker2004_feedback], selective-label frameworks distinguish outcomes under alternative interventions [@lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @vangeloven2020_predictimand], and switchback designs analyze carryover [@bojinov2023_switchback; @hu2022_switchback_mixing; @wen2025_switchback_carryover]. What remains unresolved is how the clock at which a queue label becomes knowable relates to post-observation delay across approaches and departure cohorts, and whether cancelling already-confirmed probes in closed loop recovers that cost.

Here we combine kinematic bounds and five observational traffic archives with microscopic counterfactuals (Table S1a), including exact joint approach-by-cohort and signal-offset audits and closed-loop pre-actuation-gated conditional probing. In Barcelona, 37/44 probes were knowable before enablement yet carried most single-probe delay, while later arterial and critical cross-street departures bore post-window burden alongside persistent signal-offset drift; Salt Lake City estimates were imprecise and reversed sign across diversion levels.

## Results

### Event clocks, post-reopening queue extension and matched-inflow kinematics

Evaluating a probing policy separates event-relative information clocks from full-shift policy accrual (Fig. 1a): forecast issuance ($t_0+60$ s), a 10-s pre-actuation gap ($(t_0+60, t_0+70]$ s), earliest metering enablement ($t_0+70$ s), observation cutoff ($t_0+1,200$ s) and shift end ($H = 5,400$ s), across which delay on competing approaches continues past observation. Under kinematic-wave flow [@lighthill1955; @richards1956; @newell1993; @liu2009; @wu2011; @han2015] with a triangular fundamental diagram and complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ from initial queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 1b), inflow $(q_{{\\mathrm{{in}}}}, k_{{\\mathrm{{in}}}})$ grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. Reopening at $t_c = t_0 + \\Delta$ emits a release wave ($w > s$) overtaking the tail at

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

With reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, upstream contact begins strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ gives $x^* < L$). Across an intervening signal with effective green ratio $\\gamma \\in (0, 1)$, average-service slope $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$; under green-scaled demand ($q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$, whereas partial closure ($q_{{\\mathrm{{res}}}} > 0$) can reverse that ordering (Table S1b).

Sub-second field trajectories [@ngsim2017] show post-release sub-link growth (post-release peak minus full pre-release maximum; Methods) under two release clocks (Fig. 1c; Table S6). On **Peachtree** (official FHWA logs, $n = 148$), **111** cycles shorten, **2** stay unchanged and **35** grow (median **$-0.84$ m**, range $-23.31$ to $+44.72$ m); nominal lengths give **18** cycles $\\ge 10$ m, and double-precision bounds across 542 ambiguous-length entities enclose union counts in **$[{un12['ge_5m_outward_bound'][0]}, {un12['ge_5m_outward_bound'][1]}]$** ($\\ge 5$ m) and **$[{un12['ge_10m_outward_bound'][0]}, {un12['ge_10m_outward_bound'][1]}]$** ($\\ge 10$ m; $\\le {un12['max_growth_ub_outward_m']:.2f}$ m; **0/148** strict post-release first crossings). On **Lankershim** ($n = 246$; stop-to-move release), **12/246** grew $\\ge 10$ m, **20** crossed pre-release, **16** post-release and **0/246** first post-release.

At UDOT Signal 7181 (5,471 weekday evening cycles) [@smaglik2007; @samandar2023], **202/464 (43.5% of crossings; 3.69% of cycles)** advance-detector crossings (5-s occ. $\\ge 0.60$) arrived strictly post-green (median $+19.0$ s; Fig. 1d). Nominal capacities from configured lane counts yield 0 routine wedge cycles ($R = \\Phi/(1 - s/w) \\ge 1$, zero boundary disagreements with $\\Psi$); reducing southbound capacity to two lanes (691 wedge vs 4,776 subcritical; 22/46 common-support clusters) gives within-cluster weighted differences of $+2.67$ pp ($P = 0.067$, all) and $+0.75$ pp ($P = 0.409$, post-green), separate from pooled risk differences ($+5.53$ $[+3.22, +7.96]$ and $+2.07$ $[+0.50, +3.73]$ pp). Under matched CTM inflow after aligning the 1-step sending/inventory clock in Newell LTM (Fig. 1e; Table S6b), May 21–31 10-s stop-zone RMSE drops from 0.657 (4-h) to 0.500 (point-queue), **{ud_cnf_f['Newell_LTM']['rmse_stopzone_daymean']:.3f}** (fixed Newell LTM, $-26.2\\%$, $r = {ud_cnf_f['Newell_LTM']['pearson_r_stopzone']:.3f}$) and **{ud_cnf_f['Godunov_CTM']['rmse_stopzone_daymean']:.3f}** (Godunov CTM, $-31.8\\%$, $r = {ud_cnf_f['Godunov_CTM']['pearson_r_stopzone']:.3f}$) [@daganzo1994; @daganzo1995; @yperman2007]; CTM also leads whole-link RMSE (**{ud_cnf_f['Godunov_CTM']['rmse_link_daymean']:.4f}** vs fixed LTM **{ud_cnf_f['Newell_LTM']['rmse_link_daymean']:.4f}**; uncorrected 1-step-lagged values in Table S6b).

![Fig1](figures_v24/Fig1.pdf)
**Figure 1 | Two-row disruption clock timeline, two-front kinematics, trajectory bounds and matched-inflow conservation.** **a**, Non-uniform event-relative clock (top: $t_0 \\to +60$ s issue $\\to (+60, +70]$ s pre-actuation gap where 37/44 Barcelona probes already hit and carry $+7.37$ veh-h/shift $\\to (+60, +1,200]$ s observation window [$+1.51$] $\\to (+1,200, H-t_0]$ s post-window [$+9.86$; later departures $+7.00 = +4.08$ art. $/+1.60$ crit. $/+1.33$ up.; 43/44 offset drift]) separated from full-shift policy accrual (bottom: $0 \\to 5,400$ s, $+13.96$ $[+6.42, +21.49]$ veh-h/shift). **b**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and average-service secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$. **c**, Peak Peachtree rear-bumper trace (0.5-s display of 0.1-s trajectory under official FHWA logs; top) and complete 148/148 Peachtree distribution (111 shorten, 2 flat, 35 grow; median $-0.84$ m) with outward bounds plus Lankershim stop-to-move counts (bottom). **d**, UDOT Signal 7181 arrival share (top) and separated within-cluster weighted versus pooled risk-difference contrasts (bottom). **e**, Five-model 10-s stop-zone RMSE under matched CTM inflow using 1-step-fixed Newell LTM (Table S6b).

### Empirical phase structure and first-hit window reversal

Across five California freeway months (72,348 mother incidents; 67,249 matched pairs; 5-min loops over $[t_0, t_0+2\\Delta)$) [@gou2025_traffident], upstream speed drops occur **2.39–2.77×** as often as in matched comparisons (monthly exact ratios 2.721, 2.769, 2.666, 2.395, 2.677; Fig. 2c). Broad post-end shadow rises **1.68–1.98×** (Nov 2024: **628/321 = 1.96×**), while unconditional wedge crude ratios span **1.88–4.67** (Nov 2024: **30/597** vs **10/580**, **2.91**; conditional share flips sign across months, Fig. 2b). Figure 2a crops $\\Phi \\le 2.2, s/w \\le 0.85$ ($n \\ge 15$/group): across all 31 cells (67,228 incident, 67,233 comparison records; Note 2), $\\Phi \\in [3, 100)$ holds **35.65%** of incidents and **34.37%** of comparisons, with count-derived ratios on 26 positive-control cells (e.g. **2.910**) and `NA` on five zero-control bins.

Municipal archives show distinct temporal structures, including a **first-hit reversal across equal-length windows** in Paris (Fig. 2c; Table S2b). Across Paris 1-h loops ($n = 149$ closure pairs, 62 day clusters; exact McNemar), overall congestion rises from 24.16% (36/149) to 38.26% (57/149; $P = 0.0025$), broad post-end congestion detects no difference (20.13% vs 18.12%, $P = 0.74$), and narrow first-hit at or after recorded end reverses—**6.04% (9/149) vs 14.77% (22/149)** ($-8.72$ pp, $[-15.48, -1.46]$, discordant 7 vs 20, $P = 0.0192$)—because closures already trigger congestion *during* closure on **48/149** pairs (27 during-only, 21 both, vs 9 and 5 on comparisons; conditional un-hit risk set: **9/101** vs **22/135**). Austin 15-min Bluetooth pairs ($n = 50$) detected no difference (18.0% vs 20.0%, $P = 1.0$).

![Fig2](figures_v24/Fig2.pdf)
**Figure 2 | Empirical phase diagram and grain-separated cross-city contrasts.** **a**, Cropped five-month California 5-min shadow proxy display ($\\Phi \\le 2.2, s/w \\le 0.85, n \\ge 15$/group; $\\Phi \\in [3, 100)$ holds 35.65% of incident events and 34.37% of comparisons in Source Data; count-derived ratios on 26 positive-control cells and `NA` on five zero-control cells). **b**, Monthly unconditional wedge crude ratios (left; Nov 2024: 30/597 vs 10/580, 2.91×) and conditional post-end share (right). **c**, Grain-separated matched contrasts: California 5-min speed drops including Nov 2024 broad shadow (628/321, 1.96×; left), Paris 1-h occupancy first-hit narrow-shadow reversal ($-8.72$ pp; middle) and Austin 15-min Bluetooth speed drops ($n = 50$; right).

### Loop thresholding, retrospective replay and four-regime break-even precision

Virtual 6-m midpoint loops on same-trajectory lane-time cells (not independent detectors; connected tail reaching half-segment with $\\ge 2$ slow vehicles; both indicators $\\ge 25/100$ frames at 10 s) separate bin washout from matched-duration errors under a 25% occupancy rule (Fig. 3a). At 10-s bins, false positives are 10.7% (Peachtree) and 18.4% (Lankershim) while matched-duration false negatives stay $<1\\%$ (0.0% vs 0.36%), giving **10-s alarm PPVs of 16.34% (76/465)** and **23.95% (273/1,140)**; widening bins to 300 s drives washout false negatives to 68.2% and 46.7%.

In California's November 2024 replay (**13,969** forecasts at $t_0 + 10$ min; variable 10–470 min window; 13,940 observable, 1,248 positives [base rate **8.95%**], $M = 29$ censored), live 5-min loop features lifted AUROC from 0.5954 (geometry/clock) and 0.6143 (pre-flow) to **0.7484** (ECE 0.0071 [@guo2017]; exact $2^M$ bounds **$[0.7451, 0.7495]$**; Fig. 3b; Table S2), below catalog type (0.7583), hindsight duration (0.7842) and severity (0.8516). Across the $2 \\times 2$ conformal comparison [@vovk2005; @angelopoulos2023; @gibbs2021; @lei2021_conformal_ite] (preprints [@elhalabi2026_preprint; @wang2026_preprint]; Fig. 3c; Table S2c), lifting positive coverage from **{100*ca_st_uns['positive_coverage']:.2f}%** (static unstratified) or **{100*ca_dl_uns['positive_coverage']:.2f}%** (delayed unstratified; **{ca_b24['delayed_unstrat_empty_rate_all_issued_pct']:.2f}%** issued / **{ca_b24['delayed_unstrat_empty_rate_observable_pct']:.2f}%** obs. empty) to ~90% came from **class-conditional stratification**: **static Mondrian** reached **{100*ca_st_mon['positive_coverage']:.2f}%** (**{100*ca_st_mon['singleton_pos_ppv']:.2f}%** $\\{{1\\}}$ PPV; **{100*ca_st_mon['all_issued_sets']['ambiguous_two_label_rate']:.2f}%** abstention), whereas **delayed Mondrian** reached **{100*ca_dl_mon['positive_coverage']:.2f}%** under a slightly different quantile rank rule (Methods; marginal / negative **{100*ca_dl_mon['marginal_coverage']:.2f}% / {100*ca_dl_mon['negative_coverage']:.2f}%**; **{100*ca_dl_mon['all_issued_sets']['singleton_pos_rate']:.2f}%** issued alarms, **{100*ca_dl_mon['singleton_pos_ppv']:.2f}%** PPV). Because **{ca_rec['static_mondrian']['reconstructed_pos_in_ambiguous_01_int']}** and **{ca_rec['delayed_mondrian']['reconstructed_pos_in_ambiguous_01_int']}** positives fell in ambiguous $\\{{0,1\\}}$ sets, observable $\\{{1\\}}$ recall was **{cb_st['observable_recall_pct']:.2f}%** (502/1,248) vs **{cb_dl['observable_recall_pct']:.2f}%** (461/1,248); across all $2^{{29}}$ completions under fixed sets ($h = {cb_st['h_missing_in_single1']}$ vs ${cb_dl['h_missing_in_single1']}$), **sharp recall bounds span {cb_st['sharp_lower_recall_pct']:.2f}%–{cb_st['sharp_upper_recall_pct']:.2f}% vs {cb_dl['sharp_lower_recall_pct']:.2f}%–{cb_dl['sharp_upper_recall_pct']:.2f}% (disjoint by +{ca_b24['margin_static_lo_minus_delayed_hi_pp']:.2f} pp)** (Fig. 3c).

In Salt Lake City single-event replays, **higher precision does not universally raise expected benefit, and selective triggering reverses pool averages** (Fig. 3d; Tables S5, S8). Writing $B(p) = (G+C)p - C$ separates four regimes across 40 cells (960 runs): 18/20 incident-free cells have lower thresholds (**8.95%–53.40%**; 2 none); among 20 short-blockage cells (120–180 s), 10 dominate for all $p \\ge 0$, 8 have lower thresholds (0.81%–6.72% plus **80.34%** at 20% 180 s), and **2 invert** ($G, C < 0$: $p < 39.03\\%$ at 120 s, $p < 0.17\\%$ at 180 s). Under selective triggering ($n = 200$), exact $B_A = p_A G_A - (1 - p_A) C_A$ reverses pool averages on 0% fixed hold (**${ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f}$** vs **${ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$ veh-h**), matches directional soft hold under reference alerts (**${ba_ref['B_A_saved_per_acted_vehh']:+.2f}$** vs ${ba_ref['B_naive_pool_per_acted_vehh']:+.2f}$), and under censoring pool averages **overstate savings by 33.43 veh-h/action** ($+52.30$ vs $+18.86$).

![Fig3](figures_v24/Fig3.pdf)
**Figure 3 | Loop thresholding, California retrospective replay and Salt Lake City selection reversal.** **a**, Virtual 6-m loop occupancy-rule FPR versus washout FNR on NGSIM with 10-s alarm PPVs (top) and UDOT fixed-LTM sub-cycle correlation (bottom). **b**, California fixed-clock ($t_0+10$ min, 10–470 min window) gradient-boosted AUROC with exact $2^M$ missing-label bounds ($M = 37, 44, 29$). **c**, California November 2024 $2 \\times 2$ conformal comparison showing marginal coverage, positive set coverage and singleton $\\{{1\\}}$ alarm recall with sharp 29-missing deterministic recall bounds (top; static rank 92 vs delayed rank 91 illustrates $n=100, \\alpha=0.10$; Table S2c) plus daily delayed-Mondrian trace (bottom). **d**, California $\\{{1\\}}$ PPV frontier against 8.95% prevalence (top) and Salt Lake City simulated trigger-conditional $B_A$ versus pool averages (bottom).

### Corridor geometry, movement-level pressure and demand–protocol factorization

Across three mapped SUMO corridors [@sumo2018; @kouvelas2017] with real maps and assumed demands (Fig. 4a, 5-seed fixed-timing storage over $[t_0+180, t_c+300)$ s)—SLC 700 East (402.1 m, 1,396.5 veh h$^{{-1}}$), Paris Boulevard Saint-Germain (201.9 m, 869.8 veh h$^{{-1}}$) and Barcelona Carrer de València (151.1 m; 1,350 and 1,874.9 veh h$^{{-1}}$)—Varaiya max-pressure [@varaiya2013] and Grégoire backpressure [@gregoire2015] separate corridor response sharply (Fig. 4b). On Paris, including the Rue Danton turn yields **${p_min:+.2f}\\%$ to ${p_max:+.2f}\\%$** excess delay across all eight 360-s comparisons ($n = 20$; static $n = 100$ Grégoire **${p10b_g0['pct_mean']:+.2f}\\%$** [spans zero] at 0% and **${p10b_g20['pct_mean']:+.2f}\\%$** at 20%; Table S4b), while 0% static metering adds ${par0_nh_alw['pct_mean']:+.2f}\\%$ (no-hold) to **${par0_sw_alw['pct_mean']:+.2f}\\%$** (soft hold, {fci(par0_sw_alw['pct_ci95'], 2)}; $+3.43\\%$ at 20%). On Barcelona (1,350 veh h$^{{-1}}$, 360 s; seeds 601–620), Grégoire adds $+9.59\\%$–$+10.21\\%$; frozen symmetric soft hold adds **$+6.64\\%$** (0%) and **$+0.93\\%$** (20%, spans zero), fixed hold **$+0.74\\%$** (20%) and post-hoc no-hold **$-0.73\\%$** (20%). On SLC 0%, symmetric 360-s CIs span zero—soft hold averages **$+13.95\\%$** ($n = 30$) vs calibrated directional soft hold (**$-23.9\\%$ / $-45.88$ veh-h**, $n = 20$), Varaiya (**$+49.53\\%$**) and Grégoire (**$-5.30\\%$**, spans zero), while 20% fixed hold reaches **$-38.62\\%$**.

In Barcelona, **demand and the timing–exit bundle interact strongly** (800-run $2 \\times 2$ factorial, 360-s 4-lane closure, seeds 9001–9020; Fig. 4c; Table S4): raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ shifts 0% soft hold by $+{c2f0['SA_WH']['pure_demand_under_P_old_vehh']:.2f}$ veh-h under fixed exit versus $-14.01$ veh-h under state exit (interaction **$-53.32$**; **$-39.85$ veh-h** fixed hold), with 0% state exit at 1,874.9 reaching **${_c2p('d1875_P_new_b0','FixedHold')}$** (fixed) and **${_c2p('d1875_P_new_b0','SA_WH')}$** (soft, 20/20 safety-cap exits). Across 2–4-lane closures ($n = 100$; Fig. 4d; Table S11), savings concentrate in partial closures (**${bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$** 2L, **${bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$** 3L at 0%), 4-lane closures span zero (**${bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$**) and no-hold harms all six strata (**$+5.40\\%$–$+12.99\\%$**). In the SLC $2 \\times 2$ directional soft-hold matrix ($n = 200$; Fig. 4e; Table S9, live deterministic recomputation across all 44 cells), simultaneously strictly negative classes number **{sim_b0_ref['n_simultaneous_strictly_neg']}/{sim_b0_ref['n_classes']}** (0% Ref. $\\{{1\\}}$), **{sim_b0_alw['n_simultaneous_strictly_neg']}/{sim_b0_alw['n_classes']}** (0% Always), **{sim_b20_ref['n_simultaneous_strictly_neg']}/{sim_b20_ref['n_classes']}** (20% Ref. $\\{{1\\}}$) and **{sim_b20_alw['n_simultaneous_strictly_neg']}/{sim_b20_alw['n_classes']}** (20% Always), whereas 0% fixed-hold Ref. $\\{{1\\}}$ adds $+1.05$ veh-h on downstream cross-streets. Across 40 global $4 \\times 4$ km OpenStreetMap cores [@daganzo2007; @boeing2025] (Fig. S1; Table S19), legal one-way routing yields **14,204** signal links (median **162.1 m**; 902 vs 911 simplified components).

![Fig4](figures_v24/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and approach delay.** **a**, Five-seed mean simulated vehicle storage fraction under fixed timing on real OSM maps with assumed demand over $[t_0+180, t_c+300)$ s (174 positive-mean monitored edges mapped; grey = zero-mean or unmonitored; saturates $\\ge 0.65$). **b**, Movement-level pressure benchmarks ($n = 20$ seeds; Paris includes the Rue Danton turn, Table S4b; Barcelona 1,350 seeds 601–620) versus frozen symmetric soft-hold ($n = 20$; Paris & SLC 0% $n = 30$), fixed-hold ($n = 20$) and post-hoc no-hold ($n = 20$) arms (95% paired bootstrap CI; blanks not run). **c**, Barcelona $2 \\times 2$ demand $\\times$ protocol-bundle factorial (0%-bypass slice, 400 of 800 runs, seeds 9001–9020). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures by blocked lanes ($n = 100$). **e**, Salt Lake City $2 \\times 2$ directional soft-hold approach matrix ($n = 200$; thick: marginal, thin: simultaneous max-$|t|$ 95% CIs).

### Pre-actuation observability, per-probe cost attribution and counterfactual targets

Endpoint definitions separate **local slow-vehicle contact** from **connected queue extension**, whose **primary label $y_{{\\mathrm{{chain}},25}}$ fires on the first 1-s hit** of a downstream-seeded slow-vehicle chain on $E_{{\\mathrm{{crit}}}}$ during $(t_0+60, \\min(T_{{\\mathrm{{end}}}}-1, t_0+1200)]$ s (**5-s sustained contact is both a separate sensitivity and the pre-specified Stage-1 admission fallback**; Fig. 5a; Table S7a), neither proving upstream intersection blocking. The two diverge on **79/200** SLC (142 vs 63; AUROC **{ca_slc['cal_auroc']:.4f}**) and **7/200** Barcelona episodes (184 vs 177; AUROC **{ca_bcn['cal_auroc']:.4f}**); legal through-lane tracks preserve identical 1-s hits (**{slc_ct['y_v15_strict_through_ext_25m']}**, **{bcn_ct['y_v15_strict_through_ext_25m']}**, **{par_ct['y_v15_strict_through_ext_25m']}** of 200; {par_dead_chg} dead-end shifts), whereas junction internal links shift 5-s sustained counts (through **{slc_ct['y_v15_strict_through_ext_sust5s']}→{slc_ct['y_v15_phys_int_through_sust5s']}**, **174→174**, **199→194**). Paris hits **199/200 (99.5%)** (5-s fallback 99/1 train, 100/0 cal) and exits dynamic testing; four-tier sensing (720 runs) shows loops plus blocked lanes lift SLC sustained-contact AUROC (**{slc_lpn_s5:.4f}** vs {slc_loop_s5:.4f}; full-link **{slc_full_s5:.4f}**; Barcelona entry occupancy **{bcn_lpn_r50:.4f}** vs **{bcn_full_r50:.4f}** across 6 negatives; Table S7b).

Because earliest enablement occurs at $t_0+70$ s, **any monotone 1-s hit during $(t_0+60, t_0+70]$ s fixes the label to 1 across both history-preserving worlds before current-slot control acts** (Fig. 5b; Table S7a). Isolated Stage-1 baselines ($n = 200$/city) had **{pa1['slc_700e_sb_osm__b0']['all_200']['y_conn_25m_pre_act_61_70s']}** (SLC), **{pa1['barcelona_imd_1875__b0']['all_200']['y_conn_25m_pre_act_61_70s']}** (Barcelona) and **{pa1['paris_bsg_osm__b0']['all_200']['y_conn_25m_pre_act_61_70s']}** (Paris) pre-70 s hits. In Stage-2 continuous shifts ($n = 320$ events/stratum, probe-weighted), pre-70 s hits occurred on **{bcn_pa['aug_ipw20_all_events_pre_act']}/320** events, **{bcn_pa['aug_ipw20_singleton_alerts_pre_act']}/{bcn_pa['aug_ipw20_singleton_alerts_total']} ({bcn_pa['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** singleton alerts and **{bcn_pa['aug_ipw20_probed_pre_act']}/{bcn_pa['aug_ipw20_probed_total']}** realized probes in Barcelona 0% (vs **{slc0_pa['aug_ipw20_singleton_alerts_pre_act']}/{slc0_pa['aug_ipw20_singleton_alerts_total']} ({slc0_pa['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** and **{slc0_pa['aug_ipw20_probed_pre_act']}/{slc0_pa['aug_ipw20_probed_total']}** in SLC 0%; **{slc20_pa['aug_ipw20_singleton_alerts_pre_act']}/{slc20_pa['aug_ipw20_singleton_alerts_total']} ({slc20_pa['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** and **{slc20_pa['aug_ipw20_probed_pre_act']}/{slc20_pa['aug_ipw20_probed_total']}** in SLC 20%). Linking each realized probe to its exact single-probe perturbation (Table S16f) shows Barcelona's **37 already-hit probes** carried **${pc_bcn_pre['mean']:+.2f}$ {fci(pc_bcn_pre['ci95_t'], 2)} veh-h/shift** (**{pc_bcn['share_of_single_probe_full_pct']['pre70']:.1f}%** of $+11.37$, exact $P_W = {fmt_p_inline(pc_bcn_pre['wilcoxon_p_unrounded'])}$, 14/4/2; identical-prefix 24 probes: **$+{pc_bcn['shift_avg_20hist_stats']['pre70_identical_prefix_full']['mean']:.2f}$**; including **12/12** terminal slot-4 probes), whereas the **7 unresolved probes** carried **${pc_bcn_unr['mean']:+.2f}$ {fci(pc_bcn_unr['ci95_t'], 2)}** (**{pc_bcn['share_of_single_probe_full_pct']['unresolved']:.1f}%**) yet had **{pc_bcn['per_probe_mean_vehh']['ratio_unr_over_pre']:.2f}× larger delay per probe** ($+{pc_bcn['per_probe_mean_vehh']['unresolved']:.2f}$ vs $+{pc_bcn['per_probe_mean_vehh']['pre70']:.2f}$ veh-h). Conversely, all **8/8** pre-70 s probes in SLC 20% hit at $+1$ s with **exact $0.000$ veh-h** delay under saturated storage guards (Table S16f), while unresolved metered-alert flips concentrated in SLC (net $+15$ at 0%, $+9$ at 20% under $\\pi_{{>i}}$, vs $+1$ of 25 in Barcelona).

In static SLC replays ($n = 200$; Table S8), always metering minus reference alerting spans zero at 0% (**${pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f}$ veh-h/event**, Wilcoxon $P = 0.004$) and saves **${abs(pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']):.2f}$** veh-h/event at 20%. Action censoring lowers negative coverage from 92.1% to 81.4%; at $q = 20\\%$ (Table S10), unweighted vs IPW probing [@horvitz1952] gives **83.3% vs 90.1%** negative coverage and **25.2% vs 17.5%** actuation. On developmental 110-min shifts ($n = 6$; Table S12), $t_5$ CIs span zero on both adaptive SLC arms and non-oracle Paris arms (Paris unmetered mismatch **26.7%**; **85.1%** unweighted, **46.2%** IPW vs **42.9%** baseline negative coverage; Fig. 5d).

Across 1,680 pre-specified continuous shifts ($n = 20$/stratum; Table S14), common-prefix replay or identical-action reuse evaluates all **2,880/2,880** arm-events against three intervention targets [@vangeloven2020_predictimand; @murphy2003_dtr; @perdomo2020_performative; @brown2022_stateful; @bao2025_cap]—external $Y_i(\\bar{{0}})$, fixed-holdout $\\pi_0$ and live-continuation $\\pi_{{>i}}$ (Fig. 5c–d; Tables S13, S15). On SLC's **augmented probe-weighted arm**, negative coverage spanned **67.0%–73.0%** across all three worlds—0% **{_p1(h_s0_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi_cont']['neg_all'])}** and 20% **{_p1(h_s2_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi_cont']['neg_all'])}** (censored fixed-$\\pi_0$ fell to **{_p1(h_s2_cen['world_homogeneous_pi0']['neg_all'])}** at 20%: **pooled $+6.49$ pp**, **trajectory-mean ${sw_s2_pi0['traj_mean_2dec_pp']:+.2f}$ {fci(sw_s2_pi0['traj_t_ci95_2dec_pp'], 2)} pp** across **7** non-zero histories, $P = {sw_s2_pi0['exact_sign_flip_detail']['exact_sign_flip_p']:.4f}$). Unlike semi-bandit conformal settings [@yang2026_semibandit_conformal], observability here depends jointly on physical metering and monitoring clocks. Barcelona had 3–6 negatives/320 across arms (3/4/5 probe-weighted; 100% covered). Continuation-vs-fixed disagreement spanned **21/320** (SLC 0%), **15/320** (SLC 20%) and **1/320** (Barcelona) overall, versus **1/33**, **0/26** and **0/44** on probed events.

![Fig5](figures_v24/Fig5.pdf)
**Figure 5 | Connected queue geometry, separated pre-actuation observability, coverage step-down and single-target counterfactuals.** **a**, Top: single-seed gap rule and Paris legal through connections. Bottom: four endpoint tiers ($n = 600$; Paris* stopped) comparing local contact against primary 1-s external pooled, legal through-lane and internal-link-inclusive counts, annotated with 5-s sensitivity/fallback and pre-70 s hits (Table S7a). **b**, Stage-2 pre-actuation share with **separated denominators** (probed alerts vs all singleton $\\{{1\\}}$ alerts hitting $\\le 70$ s) and exact per-probe cost split (BCN 37 pre-70 s $+7.37$ [64.8%] vs 7 unresolved $+4.00$ [2.87×/probe]; SLC 20% 8 pre-70 s $0.000$; Table S16f). **c**, Order-dependent negative-coverage step-down on SLC. **d**, Three single-target all-event worlds ($n = 20$) plus developmental Paris 0% inset ($n = 6$).

### Delayed probing costs, signal-offset desynchronization and conditional gating

In Barcelona without diversion, unconditional 20% probing added **${bcn_tot:+.2f}$ veh-h/shift** relative to censored updating ({fci(tbc['total_diff']['t_ci95'], 2)}, Wilcoxon $P = {fmt_p_inline(tbc['total_diff']['wilcoxon_p'])}$; 17/2/1; LOO $+12.53$ to $+15.92$; Fig. 6a–d; Tables S16–S17), though both beat fixed timing. On the **same SLC endpoint** ($n = 20$ each; Fig. 6a, Table 1), shifts were imprecise and reversed sign: **${ts0c['total_diff']['mean']:+.2f}$** ({fci(ts0c['total_diff']['t_ci95'], 2)}) at 0% and **${ts2c['total_diff']['mean']:+.2f}$** ({fci(ts2c['total_diff']['t_ci95'], 2)}) at 20%. Barcelona's $+13.96$ veh-h/shift partitions across approaches into **${bcn_ma_ic['mean']:+.2f}$** (Bonf. sim. {fci(bcn_ma_ic['sim_ci95_bonf_full'], 2)}, Holm $P = 0.0085$) **affected arterial**, **${bcn_cc_ic['mean']:+.2f}$** ({fci(bcn_cc_ic['sim_ci95_bonf_full'], 2)}, $P = 0.0007$) **critical cross-street**, **${bcn_up_ic['mean']:+.2f}$** ({fci(bcn_up_ic['sim_ci95_bonf_full'], 2)}, $P = 0.120$) **upstream cross-street** and **${bcn_dn_ic['mean']:+.4f}$** **downstream cross-street** (sum $13.9583$; Fig. 6d; full 5/6-class SLC contrasts in Table S17b). Shapley allocation [@shapley1953_value] ($P = {tb['n_P_slots']}$, $E = {tb['n_E_slots']}$; **${bcn_sh_p:+.2f}$** probes, **${bcn_sh_e:+.2f}$** other) and telescoping partition this total.

Cross-tabulating **accrual window, approach and departure cohort** via $J(h; a)$ [@bojinov2023_switchback; @jia2023_clustered_switchback; @wen2025_switchback_carryover; @hu2022_switchback_mixing; @arora2026_nc] resolves who pays after observation ends and why delay persists (Fig. 6b; Tables S16b–g). Single-probe perturbations sum to **${bcn_in_j:+.2f}$** in $(t_1, t_2]$ and **${bcn_po_j:+.2f}$** in $(t_2, 5400]$ (**${bcn_sp_sum:+.2f}$** total; multi-probe **${bcn_mu_tot:+.2f}$**, forward other **${bcn_fwd_e:+.2f}$**). During $(t_1, t_2]$, arterial delay stays near zero (**${sp_in['main_affected']['mean']:+.3f}$**, $P = 0.89$) while critical cross-street rises **${sp_in['crit_cross']['mean']:+.3f}$** ($P = 7.2 \\times 10^{{-5}}$; paired difference **${bcn_in_cm['mean']:+.3f}$**, {fci(bcn_in_cm['ci95_t'], 3)}, $P_W = {fmt_p_inline(bcn_in_cm['wilcoxon_p_exact_two_sided'])}$). After $t_2$, **both** accrue delay—**${sp_po['main_affected']['mean']:+.3f}$** arterial, **${sp_po['crit_cross']['mean']:+.3f}$** critical cross-street and $+2.003$ upstream cross-street (exploratory interaction $I = {bcn_inter['mean']:+.2f}$ {fci(bcn_inter['ci95_t'], 2)}, post-hoc Holm $P_t = {hm_bcn['t_p_holm']:.3f}, P_W = {hm_bcn['wilcoxon_p_holm']:.3f}$; Table S16e). Per-vehicle alignment across all 44 probes (marginal error $\\le {pb_marg_up}$ veh-h; Table S16g) proves **${bcn_coh_post:+.2f}$ {fci(bcn_coh20['ci95_t'], 2)} veh-h/shift** on later departures (**71.0%** of $+9.86$, **61.6%** of $+11.37$; paired later minus earlier **${pc_bcn_lat['mean']:+.2f}$** {fci(pc_bcn_lat['ci95_t'], 2)}, $P_W = {pc_bcn_lat['wilcoxon_p_unrounded']:.4f}$) splits into **${pb_po['main_affected']['post_win']['mean']:+.2f}$ {fci(pb_po['main_affected']['post_win']['ci95_t'], 2)}** (**58.2%**, $P_W = {pb_po['main_affected']['post_win']['wilcoxon_p']:.4f}$; **79.8%** of post-window arterial; $+{pb_un['main_affected']['post_win']}$ unentered, $+{pb_uf['main_affected']['post_win']}$ unfinished later-cohort trips) on the **affected arterial**, **${pb_po['crit_cross']['post_win']['mean']:+.2f}$ {fci(pb_po['crit_cross']['post_win']['ci95_t'], 2)}** (**22.8%**, $P_W = {pb_po['crit_cross']['post_win']['wilcoxon_p']:.4f}$) on the **critical cross-street**, and **${pb_po['upstream_cross']['post_win']['mean']:+.2f}$ {fci(pb_po['upstream_cross']['post_win']['ci95_t'], 2)}** (**18.9%**, spans zero) upstream. Exact 1-s signal logging shows **{pa_v1['n_probes_nonzero_post_cutoff_drift']}/44 probes** (100% of nonzero-cost probes; **{pa_v1['n_probes_local_tls_drift']}/44** local, **{pa_v1['n_probes_meter_tls_drift']}/44** meter, **{pa_v1['n_probes_rel_local_minus_meter_offset_drift']}/44** relative offset, **median {pa_v1['nonzero_drift_shift_s_summary']['median']:.0f} s** of 90 s) carried persistent post-cutoff signal-offset drift vs 1/44 zero-drift ($0.000$ veh-h), proving post-window burden combines **queue carryover and persistent offset desynchronization**. Terminal slot 4 (12/12 pre-70 s) was inconclusive (${bcn_s4_pi['mean']:+.2f}$ {fci(bcn_s4_pi['ci95_t'], 2)}, $P_W = {bcn_s4_pi['wilcoxon_p_exact_two_sided']:.3f}$; 8/12 post $>0$, 7/12 post $>$ in), while 60–90 min differentials separate halted queues ($+3.13$ critical, $+1.98$ arterial, $+1.41$ upstream) from unentered ($+4.18$) and running ($+13.39$) vehicles.

{cond_prob_para}

Versus **fixed timing** ($n = 20$; Fig. 6c; Table 1; Table S14), Barcelona always metering and ex-ante saved **$-93.16$ veh-h/shift ($-14.52\\%$, $P = 2 \\times 10^{{-6}}$)**, censored **$-56.35$** and probing **$-42.40$**, so probing **added ${bcn_probe_minus_alw_mean:+.2f}$ veh-h/shift** ({fci(bcn_probe_minus_alw_ci, 2)}) vs **always metering** (Fig. 6d: arterial $+22.29$, critical $+22.74$, upstream **${bcn_up_ia['diff_mean_vehh']:+.2f}$**). Against fixed timing, selective Barcelona arms added upstream cross-street delay (**${bcn_up_cen['diff_mean_vehh']:+.2f}$** censored, **${bcn_up_ipw['diff_mean_vehh']:+.2f}$** probing vs **${bcn_up_alw['diff_mean_vehh']:+.2f}$** always); SLC 0% selective arms achieved **5/5** negative classes (always 3/5), falling to **0/6** simultaneous upper bounds $<0$ at 20% (Always 6/6 points $<0$). On SLC 0%, always ($-233.77$) minus ex-ante ($-225.09$) was ${s0_alw_ex['diff_mean']:+.2f}$ ($P = 0.938$). On SLC 20%—reusing the 0% model ({sh_flp}/100 flips; Table S18)—$C_{{\\mathrm{{cal}}}}$ jumped 22-fold ($+1.09 \\to +23.79$ vs $+0.67$ median) while $G_{{\\mathrm{{cal}}}}$ fell ($+53.61 \\to +35.04$), raising the threshold from 0.020 to 0.404; alongside seed, risk and diversion shifts, this coincided with always (**$-119.36$**) beating ex-ante (**$+61.50$**) by **$-180.86$ veh-h/shift** ($[-313.58, -48.14]$, $P = 0.0042$).

![Fig6](figures_v24/Fig6.pdf)
**Figure 6 | Closed-loop conditional probing, joint approach-by-cohort mechanism and paired contrasts.** **a**, Full-policy shift delay contrasts ($H = 5,400$ s, $n = 20$ histories, $t_{{19}}$ 95% CI) comparing unconditional probing (`IPW20`), pre-actuation-gated conditional probing (`Gated`), and pre-actuation sensing (`Sens.`) across Barcelona 0% (left) and Salt Lake City 0% & 20% (right). **b**, Top: Barcelona 0% single-probe time $\\times$ approach breakdown ($+11.37$) with exact hatched later-departing cohort shares ($+7.00 = +4.08$ arterial, $+1.60$ critical cross, $+1.33$ upstream cross) and signal-offset drift count (43/44 probes, median 19 s; Table S16g). Bottom: shift-clock 60-s cumulative $\\Delta J(h)$. **c**, Full-policy shift delay changes vs fixed timing ($n = 20$). **d**, Direct paired approach contrasts on Barcelona 0% (unified 4-class Bonferroni simultaneous 95% CIs; Tables S17b, S18c) for `Gated − IPW20`, `IPW20 − Censored` ($+13.96$) and `IPW20 − Always` ($+50.76$).

**Table 1 | Policy trade-offs across evaluated scenarios and comparison regimes (delay differences in veh-h/shift for shifts and veh-h/event for static replays unless marked %; Direct paired contrast reports explicit same-unit $A - B$ delay contrasts; full evidence-tier matrix in Table S1a).**

| Scenario & regime | Eval. unit ($n$) | Always meter | Selective / ex-ante arm | Direct paired contrast | Other benchmarks & key trade-off |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay ($\\rho \\ge 0.45$) | Events ($100$) | Soft hold ${par0_sw_alw['pct_mean']:+.2f}\\%$ (spans 0) | Ref. $\\{{1\\}}$ ${par0_sw_ref['pct_mean']:+.2f}\\%$ ($+1.57$) | — | Same-bypass no-hold ${par0_nh_alw['pct_mean']:+.2f}\\%$; pressure ${p10b_g0['pct_mean']:+.2f}\\%$–${p10b_v0['pct_mean']:+.2f}\\%$ (Table S4b) |
| Paris 0% dev. shifts ($\\rho \\ge 0.45$) | Histories ($6$) | $+2.30\\%$ ($t_5$ spans 0) | IPW-15% $+3.95\\%$ ($t_5$ spans 0) | — | Unmetered mismatch 26.7%; realized neg. cov. 85.1% vs base 42.9% |
| BCN 1,350 fixed 360-s | Seeds ($20$) | Fixed $+0.74\\%$ (20%); Soft $+0.93\\%$ (20%), $+6.64\\%$ (0%) | — | — | Post-hoc no-hold $-0.73\\%$ (20%); Grégoire $+9.6$–$+10.2\\%$ (seeds 601–620) |
| BCN 1,875 static ($n=100$, 0%) | Events ($100$) | Soft hold ${bcn0_sw_alw['pct_mean']:+.2f}\\%$ ($[-8.59, -3.96]\\%$) | Ref. $\\{{1\\}}$ ${bcn0_sw_ref['pct_mean']:+.2f}\\%$ (spans 0) | — | 2L $-10.24\\%$, 3L $-8.75\\%$, 4L $-2.88\\%$; no-hold $+7.3$–$+13.0\\%$; cap 46/100 vs 3/100 |
| BCN 1,875 pre-spec. shifts | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | Ex-ante $-14.52\\%$; IPW20 $-6.61\\%$; Gated $-8.30\\%$ | IPW20 $-$ Cens. $+13.96$; IPW20 $-$ Alw. $+50.76${cond_prob_t1_bcn} | 37/44 pre-70 s ($+7.37$, 64.8%); 43/44 offset drift; later dep. $+4.08$ art./$+1.60$ crit. |
| SLC 0% static replay | Events ($200$, 1 path) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | Alw. $-$ Ref. $-3.25$ (spans 0; $P_W=0.004$) | Fixed hold $B_A$ flips ($+5.31 \\to -29.54$) |
| SLC 0% pre-spec. shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | Ex-ante $-21.86\\%$; IPW20 $-15.01\\%$; Gated $-17.86\\%$ | IPW20 $-$ Cens. $+48.52$ (spans 0); Alw. $-$ Ex. $-8.68${cond_prob_t1_s0} | 5/5 app. sim. $<0$ (sel.); IPW20 $\\pi_0$ neg. cov. {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} |
| SLC 20% static replay | Events ($200$, 1 path) | $-22.63\\%$ ($-39.14$) | Ref. $\\{{1\\}}$ $-8.34\\%$ ($-14.42$) | Alw. $-$ Ref. $-24.72$ (CI $<0$) | Incident-free $\\mathrm{{PPV}}^*$ to 53.4%; 180 s 80.34% |
| SLC 20% pre-spec. shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | Ex-ante $+6.85\\%$; IPW20 $+2.69\\%$; Gated $+2.69\\%$ | IPW20 $-$ Cens. $-54.49$ (spans 0); Alw. $-$ Ex. $-180.86${cond_prob_t1_s2} | 0/6 app. sim. $<0$ (Alw. 6/6 pt. $<0$); skewed $C_{{\\mathrm{{cal}}}}$ ($+23.79$ vs $+0.67$) |

## Discussion

### Separating observability, signal-offset drift and avoidable probing costs

Short-horizon arterial evaluations conflate when a queue outcome becomes knowable with when and where travellers pay for withholding protection. Prior work protects junctions [@liu2011_spillback; @noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter], couples control with identification [@huang2016_dualcontrol; @heydecker2004_feedback], addresses selective labels and semi-bandit feedback [@lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @yang2026_semibandit_conformal], and examines switchback carryover effects [@bojinov2023_switchback; @jia2023_clustered_switchback; @hu2022_switchback_mixing; @wen2025_switchback_carryover]. Unlike randomized switchbacks, common-seed counterfactuals isolate both the **information-to-cost split** and its **physical-signal mechanism**: in Barcelona, 37/44 probes were confirmed before enablement yet drove 64.8% ($+7.37$ veh-h/shift) of single-probe delay, whereas the 7 unresolved probes carried 2.87× more delay per probe. After observation closed, later arterial ($+4.08$) and critical cross-street ($+1.60$) departures bore most post-window burden—co-occurring in 43/44 probes with persistent signal-offset drift (median 19 s). Closing the loop by cancelling pre-actuation probes recovered 77.7% ($-10.84$ veh-h/shift) of Barcelona's probing cost where metering headroom existed (3/36 guard-saturated), while guard-saturated Salt Lake City shifts remained imprecise or unchanged ($0.00$ at 20% bypass; 7/8 guard-saturated) at preserved negative coverage, confirming probing harm is a conditional corridor mechanism governed by headroom and coordination.

### Operational evaluation rule and limits of precision thresholds

Agencies face a **four-step evaluation order** rather than a universal probing rate: (i) monitor legal through-lanes up to actuation enablement so pre-actuation hits log at unit weight instead of triggering probes; (ii) separate external, fixed-holdout ($\\pi_0$) and live-continuation ($\\pi_{{>i}}$) targets [@vangeloven2020_predictimand; @murphy2003_dtr]; (iii) track scheduled-departure delay (including unentered trips) past label cutoff while verifying signal-offset resynchronization; and (iv) audit every approach under explicit comparators [@arora2026_nc]. Without independent queue sensing and verified safety constraints, agencies should retain existing controls rather than running exploratory holdouts. Precision alone cannot govern metering because negative $(G, C)$ invert thresholds, selective triggering flips pool averages, and skewed false-positive costs inflate calibration thresholds.

### Evidence scope

Observational archives test propagation components and retrospective detection rather than in-road signal intervention (California 5-min loops, retrospective entry/tie-break, 10–470 min window; Peachtree logs vs Lankershim inferred release; UDOT arrival proxies and nominal capacities; Paris 1-h reversal; Austin $n = 50$). Policy contrasts are SUMO counterfactuals rather than field trials [@arora2026_nc; @han2024_field_spillover], assuming dispatch at $t_0+60$ s, enablement at $t_0+70$ s and simulator-confirmed 1-s labels when $A_i = 0$ (omitting pedestrians, transit and unmodeled rerouting; 10 summed colliding-vehicle steps in static runs, Table S20; Barcelona 1,874.9 scales 2-lane daily counts via $K = 0.070$ onto 4 lanes with synthetic cross-streets; SLC 20% reused the 0% model).

## Methods

### Two-front kinematic bounds and algebraic checks

Under a triangular fundamental diagram (free-flow speed $v_f$, backward release speed $w > s > 0$, jam density $k_b$, critical density $k_c$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L$ yields tail speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$, reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. Upstream contact occurs strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff both $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ yields $x^* < L$). Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$; when $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$. Thirty finite integer- and rational-scaled algebraic identities—including Proposition 30 proving single-step conditional IPW unbiasedness for pre-actuation-gated conditional probing ($w_i = 1$ on pre-70 s hits and non-alerts, $w_i = 1/q$ on unresolved probed alerts)—were mechanically checked in Lean 4 (algebraic identities only, not continuous-time PDEs or field traffic; Table S1b).

### Empirical archives and measurement definitions

**NGSIM trajectories.** Raw 0.1-s trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min sessions (resolving 1,659 identifier collisions), filtered to straight-through movements with link-transition midpoints rounded to $0.01$ m, and bridged across intra-intersection links. Slow vehicles ($v \\le 1.5$ m s$^{{-1}}$, front bumper $\\ge -3$ m) were chained upstream from the lead vehicle within 45 m of the stop line across $\\le 15$-m gaps. Cycles were retained when maximum queue tail across the six frames from $-0.5$ s through release reached $\\ge 10$ m (ordinary filter $[-5, L+40]$ m vs extension gate $[L-10, L+60]$ m); growth equals post-release peak minus full pre-release maximum (both sharing the release frame). **Peachtree** ($n = 148$ union) aligned to official FHWA logs (double-precision $\\varepsilon = 10^{{-9}}$ m outward bounds on 542 ambiguous-length entities, Table S6; Intersection 5 NB 12:45–13:00 phase-mapping diagnostic: 90 green/yellow and 100 red moving frames of 190 total across 25 vehicles, Note 4). **Lankershim** ($n = 246$) inferred release from stop-to-move transitions without executed signal logs (Note 4). Virtual 6-m midpoint loops evaluated a 25% occupancy rule over 0.1–300 s bins on same-trajectory cells ($\\ge 25/100$ frames at 10 s for both occupancy and half-segment connected queue with $\\ge 2$ slow vehicles; 10-s alarm PPV: Peachtree 76/465 = 16.34%, Lankershim 273/1,140 = 23.95%).

**UDOT Signal 7181.** May 2018 logs [@smaglik2007; @samandar2023] provided 5,471 weekday evening cycles (zero preemptions; SB upstream channel 4 / stopbar 32–34 and NB upstream channel 2 treated as arrival-rate proxies alongside nominal capacities from configured 2L NB / 3L SB lane counts). Advance-detector reach clipped pre-red 180-s inflow to $[0.02, 0.45\\,n_{{\\mathrm{{lanes}}}}]$ veh s$^{{-1}}$, required the maximum of the 15 per-second 5-s trailing mean occupancies before red to stay $< 0.45$, searched $[t_{{\\mathrm{{red}}}}, \\min(t_{{\\mathrm{{next\\,red}}}}, t_{{\\mathrm{{green}}}} + \\min(\\mathrm{{round}}(\\text{{red dur.}}), 60)))$ for first 5-s trailing occupancy $\\ge 0.60$, flagged post-green arrivals via $\\mathrm{{lag}} > 0$, and binned regimes using $R = \\Phi / (1 - s/w) \\ge 1$ (zero exact or 4-decimal boundary disagreements with $\\Psi$; Note 4). Within-cluster weighted differences ($n_1 n_0/(n_1+n_0)$ weights; permutation $P$) are reported separately from pooled cluster-bootstrap risk differences (two-lane sensitivity reduces southbound capacity only: 691 wedge, 4,776 subcritical, 4 supercritical; 22/46 clusters with common support). Five conservation models ($v_f = 17.88$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, $\\Delta x_{{\\mathrm{{eff}}}} = 28.96/29.72$ m, CFL $\\le 0.618$) received identical CTM-admitted inflow (mass error $\\le 3.7 \\times 10^{{-10}}$); aligning Newell LTM's sending and stop-zone inventory clocks removed a 1-step free-flow lag (verified on three analytical hand-check cases and May 1–18 / May 21–31 stop-zone and whole-link RMSE; Table S6b).

**Municipal archives.** California 5-min freeway records [@gou2025_traffident] spanned five months (May 2023 train, Oct 2023 cal, May/Oct/Nov 2024 eval; 72,348 mother incidents, 67,249 matched pairs in Fig. 2, 13,969 Nov 2024 forecasts in Fig. 3). Starts were floored and durations rounded to 5-min bins ($\\Delta \\in [10, 240]$ min), merged via 2-mi/15-min union-find clustering using archive-derived end times, tie-broken retrospectively by longest duration, screened for three valid drop-free pre-incident slots, mapped to the second upstream loop station, and paired to $\\pm 7/14$-d controls excluding incidents within 3 mi. Ex-post propagation uses two right endpoints: hits evaluate strictly over $[t_0, t_0 + 2\\Delta)$, whereas $\\ge 75\\%$ validity spans $[t_0, t_c + \\max(60\\,\\mathrm{{min}}, \\Delta))$ (Note 2). Online features take maxima over valid bins and encode all-missing windows (and all-missing pre-incident upstream flow) as `0.0` with no separate missingness mask passed to the predictor (the 9 partial-missingness incidents are not 9 all-missing fallbacks). Over variable $[t_0 + 10, t_0 + 2\\Delta)$ (10–470 min), first hit confirms $Y = 1$ at slot end, whereas $Y = 0$ confirms at $t_0 + 2\\Delta$ with $\\ge 75\\%$ valid coverage ($M = 37, 44, 29$ censored). **Paris** 1-h records ($n = 149$ pairs, 62 day clusters; Note 2) compared equal-length during-closure $[t_s, t_c)$ and at-or-after-end $[t_c, t_c + \\Delta)$ windows (pair-level exact McNemar tests). **Austin** 15-min Bluetooth segments ($n = 50$ pairs after skipping 187 candidate controls; Note 2) evaluated average-speed drops. Barcelona December 2024 2-lane weekday gauges (stations 4073, 4063; mean 26,784.5 veh day$^{{-1}}$) were scaled by assumed $K = 0.070$ onto 4 lanes ($1,874.9$ veh h$^{{-1}}$) with synthetic cross-streets (15% turns on turn-configured sources; Note 3).

### Conformal calibration, queue-extension endpoints, counterfactual replay and conditional gating

**California replay versus SUMO calibration.** On California ($n = 13,969$ Nov forecasts; $M = 29$ censored), pairwise rank-swap sweeping computes exact $2^M$ fixed-score AUROC bounds, and holding prediction sets fixed across all $2^{{29}}$ outcome completions bounds singleton $\\{{1\\}}$ alarm recall via $[T/(1248+29-h),\\, (T+h)/(1248+h)]$ (Table S2c). Static split-conformal uses $q = \\min(1, \\lceil(n + 1)(1 - \\alpha)\\rceil/n)$ with `higher` (illustrative rank 92 at $n = 100, \\alpha = 0.10$), whereas delayed ACI ($\\gamma = 0.01$, no probing) uses $1 - \\alpha_t$ (illustrative rank 91). In SUMO continuous shifts ($\\gamma = 0.04$, clip $[0.001, 0.999]$), $(\\alpha_0, \\alpha_1)$ and the delayed feedback queue initialize once per 4-shift history and persist across shifts on cumulative time while traffic resets per shift. Class-$y$ thresholds use $k = \\lceil(n_y + 1)(1 - \\alpha_{{t,y}})\\rceil$ (returning $1.0$ if $k > n_y$ under augmentation; Algorithm S2), updating $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\gamma w_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{C}}(x_i)]))$ at maturation ($T_{{\\mathrm{{avail}}}} \\le T_{{\\mathrm{{issue}}}}$), alerting iff $\\hat{{C}}_i = \\{{1\\}}$. Under **unconditional probing**, singleton alerts are withheld with $q = 0.20$ and weighted $w_i = 1/q = 5$ [@horvitz1952]. Under **pre-actuation-gated conditional probing**, pending probe draws ($U_i < q$) are cancelled at $t_0 + 70$ s whenever the 1-s connected queue already hit during $(t_0+60, t_0+70]$ s, executing metering and logging $y = 1$ at **unit weight $w_i = 1$**, reserving $w_i = 1/q = 5$ strictly for genuinely unresolved probes; a matched **pre-actuation sensing control** never probes yet logs pre-70 s hits at $w_i = 1$ (Algorithm S2, Tables S18b–c).

**Simulation suites, endpoints and counterfactual replay.** Primary SUMO experiments total **{tot_runs:,} runs** (same-seed counterfactual audits and closed-loop mechanism rollouts tabulated separately in Table S20). The **primary endpoint $y_{{\\mathrm{{chain}},25}}$** fires on the first 1-s hit of a downstream-seeded slow-vehicle chain ($v \\le 1.5$ m s$^{{-1}}$, $\\le 25$-m stop-line seed, $\\le 15$-m gaps to $\\le 25$ m of entry) on $E_{{\\mathrm{{crit}}}}$ during $(t_0+60, \\min(T_{{\\mathrm{{end}}}}-1, t_0+1200)]$ s; **5-s sustained contact** serves as both a separate sensitivity and the pre-specified Stage-1 admission fallback (Algorithm S1, Table S7a). Stage 1 ($n = 1,100$) fit five-fold L2 logistic models at $t_0+60$ s (Paris stopped 100/0 cal). Stage 2 ran 20 independent 4-shift histories/stratum ($H = 5,400$ s, departures through $5,340$ s, 4 non-overlapping blockages $\\Delta \\in [60, 480]$ s with $\\pm 30$ s jitter around $600+900k$ s onsets). Pure three-world evaluation assessed all $n = 2,880$ arm-events via common-prefix replay from $t = 0$ or action-identical reuse (1,922 explicit fixed-holdout $\\pi_0$ action-vector replays; 1,466 explicit live-continuation $\\pi_{{>i}}$ replays verifying rounded $\\hat{{p}}_i, \\alpha_{{0,i}}, \\alpha_{{1,i}}$ at $t_{{\\mathrm{{issue}},i}}$; Algorithm S2). Differing shift action vectors between censored and probing arms were evaluated over $H = 5,400$ s (telescoping $\\le {res_up}$, approach sum $\\le {cls_up}$; Table S16) under

$$J(h; a) = \\frac{{1}}{{3600}} \\sum_{{i : t_{{\\mathrm{{dep}}, i}} < h}} \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}(a), h) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, h - t_{{\\mathrm{{dep}}, i}}\\right)\\right),$$

where $t_{{\\mathrm{{dep}}, i}}$ is scheduled departure time (including unentered vehicles, truncated at $H$). Per-vehicle alignment between each single-probe replay and its censored baseline yields the exact $4 \\times 3$ approach-by-cohort cross-table (marginal error $\\le {pb_marg_up}$ veh-h), while 1-s main-street green start logging measures circular post-cutoff phase-start and relative inter-junction offset shifts modulo $C = 90$ s (Table S16g).

### Microscopic control, statistical inference and 40-city OSM context

All SUMO [@sumo2018] runs used decoupled paired departures (`time-to-teleport = -1`), capping blocked lanes to $0.001\\,\\mathrm{{m\\,s^{{-1}}}}$ over $[t_0, t_0 + \\Delta)$. Bypass diversion activated over $[t_0+70, t_c+180]$ s in classical static same-clock suites versus $[t_0+30, t_c+120]$ s in Stage-1 SLC 20% calibration and Stage-2 continuous shifts (Note 5). Signed Varaiya [@varaiya2013] and capacity-aware Grégoire [@gregoire2015] pressure controls include the Rue Danton intra-junction cross-to-arterial turn on Paris (1-to-1 route-movement coverage across 25 cross-street route-approach combinations; 240 exact-parity baselines + 560 pressure runs = 800 runs, Table S4b). State-based recovery detection (~10-s lagged buffer, 30-s minimum lock, 15 consecutive seconds with 20-s trailing mean speed $\\ge 0.50 v_{{\\mathrm{{ff}}}}$, 20-s trailing mean storage ratio $\\rho \\le 0.25$ and lagged halted $\\le 2$, or safety timeout $t_0+660$ s) transitions to post-recovery hold (60 s SLC, 28 s Barcelona) using 1-s storage-aware ramp-down $h_d = \\mathrm{{clip}}((0.65 - \\rho_{{\\mathrm{{up}}}})/0.40, 0, 1)$ (Note 2). Statistical tests apply the deterministic two-sided Wilcoxon rule (`exact` iff $n_{{\\mathrm{{eff}}}} \\le 50$ without ties, else asymptotic normal; pre-specified vs exploratory contrasts explicitly distinguished in Tables S9, S15–S18c), full-class Holm–Bonferroni adjustments, and history-clustered $t_{{19}}$ / simultaneous max-$|t|$ CIs. The 40-city OpenStreetMap geometric audit ($4 \\times 4$ km local projection, ramps excluded) enforces `oneway` legality and degree-2 vertex simplification before computing weakly connected components [@boeing2025].

## Data availability

Public empirical archives are available at USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796; https://github.com/XAITraffic/XTraffic; https://www.kaggle.com/datasets/gpxlcj/xtraffic/) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`), City of Austin Open Data (`data.austintexas.gov`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`) and OpenStreetMap via Overpass API. Un-subsampled Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig6.csv`, `Source_Data_FigS1_osm40.csv` and `Source_Data_Dictionary.csv`) accompany this article, including two-row timeline milestones, fixed-LTM UDOT RMSE, sharp 29-missing California recall bounds, separated probe/alert pre-actuation shares and per-probe cost attribution, exact 4-approach $\\times$ 3-cohort and signal-offset drift series, and closed-loop conditional probing contrasts. Compact summaries, Natural Earth 1:110 million land geometry and the bibliography registry regenerate all manuscripts, tables and figures offline; microscopic rollouts require the public inputs and Eclipse SUMO 1.25.0.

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
    prose_txt = "\n\n".join(body_paras)
    prose_wc = word_count(prose_txt)
    raw_ws_wc = raw_whitespace_wc(prose_txt)
    tot_wc = word_count("\n\n".join(paras[1:]))
    meth_wc = word_count(final_md[m_meth.end():m_da.start()])
    intro_txt = final_md[m_abs.end():final_md.index("## Results")].strip()
    intro_wc = word_count("\n\n".join(p for p in re.split(r"\n\s*\n", intro_txt)[1:] if not p.startswith(("| ", "**Table "))))
    disc_wc = word_count(final_md[final_md.index("## Discussion"):m_meth.start()])
    t_str = m_title.group(1).strip()
    print(f"Title ({len(t_str)} ch, punct={bool(re.search(r'[,;:.!?—–()\\[\\]]', t_str))}): {t_str}")
    print(f"Abstract={abs_wc} w (<=150) | Intro={intro_wc} w | Discussion={disc_wc} w")
    print(f"MainProse={prose_wc} w (<=3500) | RawWhitespaceProse={raw_ws_wc} w (<=3500) | MainInclCapsTables={tot_wc} w | Methods={meth_wc} w (<=3000)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
