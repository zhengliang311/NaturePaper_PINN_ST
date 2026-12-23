#!/usr/bin/env python3
"""Build Nature Cities v26.2 Manuscript Markdown (`paper/manuscript_v26_nature_cities.md`).

Dual-Track Tier-S Audit Revision (zero new simulations, zero modifications to v10–v25):
  - Incorporates Track A (Gemini Web Neon Max, Mode A1+A2) & Track B2 (ChatGPT Web 6.3 Astra Pro
    Max, Mode B3 Blind 3-Referee + Hostile Kill-Argument):
    * Exact threshold-redundancy proof for G-B = 0.00 & S-C = 0.00 (Q_0 + Q_1 - 1 >= +0.0473 BCN,
      +0.0143 SLC), replacing empirical feedback-isolation claims while noting positive coverage changes.
    * Contracted Salt Lake City sparse-response framing (removing "statistically null" & causal
      "two-regime" overclaims; reporting 2/20 nonzero at 0% [-29.40 (-76.27, +17.46), P_W = 0.5000]
      and 0/20 exact sample zero at 20%, plus >=3 initially lag-saturated BCN green shifts).
    * Restored prespecified movement-level G-F adverse burdens (unseen 0% upstream cross +3.70
      [+1.41, +5.98]; unseen diversion bypass +1.21 [+0.52, +1.89], surviving Bonferroni & max-|t|)
      and explicit simultaneous-inference reconciliation (max-|t| vs Bonferroni on SLC 0%).
    * Complete 4-comparator transparency: G-A = (C-A)+(G-C) (87%-92% abstention), 0/60 BCN wins
      vs Always, unseen G-C = +6.67 (P_W = 0.0078) and +3.21 (P_W = 0.0547), both ratio denominators
      (P-G)/(P-C) and (P-G)/(P-A).
    * De-compressed 144-word Abstract, expanded ~275-word Introduction, 1-sentence narrative bridges
      opening Results §1–4, 8-symbol disambiguation (sans-serif policy arms, NB/g_TP/c_FP, T_cyc,
      \\hat{\\mathcal{C}}_i, \\eta, p_probe, \\omega_i), acronym definitions, SLC ~20 pp undercoverage
      diagnosis, <=236/960 effective continuation opportunities, noisy-sensor zero-eligible-negative
      disclosure, early-vs-unresolved & later-vs-earlier paired tests, within-corridor OOS replication
      framing, field-archive precision, and complete removal of engineering QA scars.
"""

from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v25"))
import build_v25_bibliography_and_archive as bibmod  # noqa: E402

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
EV25 = ROOT / "artifacts/remote_evidence/v25_closure_20261219"
BIB_PATH = ROOT / "paper/v26_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v26_nature_cities.md"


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


def fci(ci: list[float], dec: int = 2, sign: bool = True) -> str:
    a = f"{ci[0]:+.{dec}f}" if sign else f"{ci[0]:.{dec}f}"
    b = f"{ci[1]:+.{dec}f}" if sign else f"{ci[1]:.{dec}f}"
    return f"$[{a}, {b}]$"


def fmt_p_inline(p: float | None) -> str:
    if p is None:
        return "\\text{—}"
    if p < 1e-3:
        s = f"{p:.2e}"
        m, e = s.split("e")
        return f"{m} \\times 10^{{{int(e)}}}"
    return f"{p:.4f}"


def fmt_fieller_short(fd: dict | None) -> str:
    if not fd or fd.get("point_pct") is None:
        return "—"
    pt = 0.0 if abs(float(fd["point_pct"])) < 0.05 else float(fd["point_pct"])
    if fd.get("bounded") and fd.get("ci95_fieller_pct"):
        lo, hi = fd["ci95_fieller_pct"]
        return f"{pt:.1f}% [Fieller 95% CI {lo:.1f}%–{hi:.1f}%]"
    return f"{pt:.1f}% [unbounded]"


def main() -> int:
    r2_ca = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    v101 = load_json(EV10 / "v10_1_multicity_same_clock_summary.json")
    b1_11 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")
    c2_11 = load_json(EV11 / "v11_c2_bcn_single_factor_demand.json")
    c1_11 = load_json(EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json")
    b2_12 = load_json(EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json")
    c1a = load_json(EV12 / "v12_c1a_connected_endpoint_bundles.json")
    c1b = load_json(EV12 / "v12_c1b_decisive_causal_bifurcation.json")
    b13 = load_json(EV13 / "v13_b_existing_c1_and_stats_audit.json")
    hm13 = load_json(EV13 / "v13_c1_homogeneous_all_event_targets.json")
    vb14 = load_json(EV14 / "v14_b_zero_sumo_audit.json")
    c1_14 = load_json(EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    c2_15 = load_json(EV15 / "v15_c2_through_and_internal_lane_audit.json")
    s15_ex = load_json(EV16 / "v16_exact_unrounded_s15_audit.json")
    p20_fix = load_json(EV20 / "v20_paris_danton_fix_summary.json")
    v23_aud = load_json(EV23 / "v23_deterministic_audit.json")
    v24_1 = load_json(EV24 / "v24_1_bcn_path_ab_summary.json")
    v25_aud = load_json(EV25 / "v25_zero_sim_and_readonly_audit.json")
    v25_1 = load_json(EV25 / "v25_1_armB_and_true_cont_summary.json")
    v25_2 = load_json(EV25 / "v25_2_oos_transfer_and_sensor_summary.json")

    ca11 = r2_ca["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]
    ca_st_mon = ca11["static_split_conformal"]["mondrian_class_conditional"]
    ca_dl_mon = ca11["online_aci_delayed_mondrian"]
    ca_st_uns = ca11["static_split_conformal"]["naive_marginal"]
    ca_dl_uns = ca11["online_aci_delayed_marginal"]

    ca_rec = v23_aud["california_nov2024_2x2_conformal_recall_audit"]["arms"]
    ca_b25 = v25_aud["california_29_missing_joint_and_marginal_bounds"]
    cb_st = ca_b25["variants"]["static_mondrian"]
    cb_dl = ca_b25["variants"]["delayed_mondrian"]
    ca_j25 = ca_b25["joint_same_completion_diff_pp"]

    ud_cnf_f = v25_aud["udot_ltm_self_contained_audit"]["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]

    pa1 = v23_aud["stage1_and_stage2_pre_actuation_audit"]["stage1_c1a_cal"]
    pa2_tab = v23_aud["stage2_singleton_alert_pre_act_table"]
    bcn_pa = pa2_tab["bcn1875_b0"]
    slc0_pa = pa2_tab["slc_b0"]
    slc20_pa = pa2_tab["slc_b20"]

    pc_bcn = v25_aud["path_c_per_probe_join"]["bcn1875_b0"]
    pc_bcn_pre = pc_bcn["shift_avg_20hist_stats"]["pre70_full"]
    pc_bcn_pre_id = pc_bcn["shift_avg_20hist_stats"]["pre70_identical_prefix_full"]
    pc_bcn_pre_lat = pc_bcn["shift_avg_20hist_stats"]["pre70_cohort_post"]
    pc_bcn_unr = pc_bcn["shift_avg_20hist_stats"]["unresolved_full"]
    pc_bcn_lat = pc_bcn["shift_avg_20hist_stats"]["post_cohort_later_minus_earlier"]

    pb_po = v24_1["path_b_cross_table_post_window_4x3"]
    b25_p = v25_aud["bcn_v24_1_persistence_excl_counts_and_v14_recon"]
    sp_pers = b25_p["signal_offset_persistence"]
    mex_post = b25_p["mutually_exclusive_vehicle_counts_44probe_sum"]["post_cutoff_cohort"]["main_affected"]

    hm_bcn = v23_aud["exploratory_holm_sensitivity"]["across_3_strata_interaction_I"]["bcn1875_b0"]
    bcn_coh20 = v23_aud["post_window_departure_cohort_20h"]["bcn1875_b0"]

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
    bcn_mu_tot = float(tbc["multi_jpos_total"]["mean"])
    bcn_fwd_e = float(tbc["fwd_adapt_given_probe"]["mean"])
    bcn_sh_p = float(tbc["shapley_probe"]["mean"])
    bcn_sh_e = float(tbc["shapley_adapt"]["mean"])
    bcn_coh_post = float(tbc["sp_cohort_post"]["mean"])

    sp_in = tb["single_probe_by_class_in"]
    sp_po = tb["single_probe_by_class_post"]

    bcn_v23 = v23_aud["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20"]
    bcn_ic = bcn_v23["paired_20_history_contrasts"]
    bcn_inter = bcn_ic["interaction_I_main_vs_crit"]
    bcn_in_cm = bcn_ic["in_window_crit_minus_main"]
    bcn_s4_pi = bcn_ic["slot3_terminal_shift_avg_post_minus_in"]

    s0_alw_ex = c1b["strata"]["slc_b0"]["direct_paired_arm_contrasts_n20"]["Always_Meter__minus__ExAnte_NetBenefit"]
    bcn_ipw_alw = c1b["strata"]["bcn1875_b0"]["direct_paired_arm_contrasts_n20"]["Always_Meter__minus__Mondrian_Aug_IPW20"]
    bcn_probe_minus_alw_mean = -float(bcn_ipw_alw["diff_mean"])

    s17_bcn_ic = v25_aud["table_s17b_full_class_contrasts"]["bcn1875_b0"]["IPW20_minus_Censored"]["classes"]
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
        1600 + 3100 + 3120 + c2_11["total_runs"]
        + c1_11["part1_phys_collect_summary"]["total_runs"]
        + c1a["total_runs"] + c1b["total_shift_runs"]
    )

    def _p1(v: float) -> str:
        return f"{100.0 * v:.1f}%"

    # Closed-loop mechanism decomposition (V25-1)
    b1 = v25_1["strata"]["bcn1875_b0"]
    s0_1 = v25_1["strata"]["slc_b0"]
    s2_1 = v25_1["strata"]["slc_b20"]
    b1_dg = b1["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    s0_dg = s0_1["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    s2_dg = s2_1["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]

    b1_gp = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    b1_bp = b1["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
    b1_gb = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]
    b1_gc = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Censored"]["total"]
    b1_ga = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]
    b1_gf = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Baseline_Fixed"]["total"]
    b1_ga_cls = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["classes"]
    b1_gp_cls = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["classes"]
    b1_fg = b1["fieller_surcharge_recovery_G"]
    b1_sg = b1["shift_exec_green_delta_G_minus_P_s"]

    b1_ca = float(b1["arm_mean_shift_delays_vehh"]["Mondrian_Aug_Censored"]) - float(b1["arm_mean_shift_delays_vehh"]["Always_Meter"])
    b1_ca_share = 100.0 * b1_ca / float(b1_ga["mean"])

    s0_gp = s0_1["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    s2_gp = s2_1["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    s0_sg = s0_1["shift_exec_green_delta_G_minus_P_s"]
    s2_sg = s2_1["shift_exec_green_delta_G_minus_P_s"]

    b1_pct_fx = 100.0 * (float(b1_dg["mean_shift_delay_vehh"]) - float(b1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])) / float(b1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
    s0_pct_fx = 100.0 * (float(s0_dg["mean_shift_delay_vehh"]) - float(s0_1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])) / float(s0_1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
    s2_pct_fx = 100.0 * (float(s2_dg["mean_shift_delay_vehh"]) - float(s2_1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])) / float(s2_1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
    s0_base_hp = float(s0_1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
    s0_alw_hp = float(s0_1["arm_mean_shift_delays_vehh"]["Always_Meter"])
    s0_ex_diff_hp = (s0_alw_hp - s0_base_hp) - float(s0_alw_ex["diff_mean"])
    s0_ex_pct_hp = 100.0 * s0_ex_diff_hp / s0_base_hp

    tot_dis = (
        int(b1_dg["n_disagree_true_online_vs_fixed_future_pi_cont"])
        + int(s0_dg["n_disagree_true_online_vs_fixed_future_pi_cont"])
        + int(s2_dg["n_disagree_true_online_vs_fixed_future_pi_cont"])
    )
    tot_act_diff = (
        int(b1_dg["n_events_later_action_diff_under_true_online"])
        + int(s0_dg["n_events_later_action_diff_under_true_online"])
        + int(s2_dg["n_events_later_action_diff_under_true_online"])
    )

    # Pre-registered unseen 40-history within-corridor replication (V25-2)
    o0 = v25_2["strata"]["bcn1875_b0_oos"]
    o20 = v25_2["strata"]["bcn1875_b20_oos"]
    o0_pc = o0["paired_contrasts_20hist"]["Aug_IPW20_minus_Censored"]["total"]
    o0_gp = o0["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    o0_bp = o0["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
    o0_gc = o0["paired_contrasts_20hist"]["Cond_Gated_minus_Censored"]["total"]
    o0_ga = o0["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]
    o0_gf = o0["paired_contrasts_20hist"]["Cond_Gated_minus_Baseline_Fixed"]["total"]
    o0_gf_up = o0["paired_contrasts_20hist"]["Cond_Gated_minus_Baseline_Fixed"]["classes"]["upstream_cross"]
    o0_np = o0["paired_contrasts_20hist"]["SensorNoise_minus_Aug_IPW20"]["total"]
    o0_ng = o0["paired_contrasts_20hist"]["SensorNoise_minus_Cond_Gated"]["total"]
    o0_fg = o0["fieller_surcharge_recovery_G"]
    o0_fn = o0["fieller_surcharge_recovery_G_noisy"]
    o0_dg = o0["arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    o0_dn = o0["arm_diagnostics"]["Cond_PreAct_SensorNoise_IPW20"]

    o20_pc = o20["paired_contrasts_20hist"]["Aug_IPW20_minus_Censored"]["total"]
    o20_gp = o20["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    o20_bp = o20["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
    o20_gc = o20["paired_contrasts_20hist"]["Cond_Gated_minus_Censored"]["total"]
    o20_ga = o20["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]
    o20_gf = o20["paired_contrasts_20hist"]["Cond_Gated_minus_Baseline_Fixed"]["total"]
    o20_gf_by = o20["paired_contrasts_20hist"]["Cond_Gated_minus_Baseline_Fixed"]["classes"]["bypass_diverted"]
    o20_fg = o20["fieller_surcharge_recovery_G"]
    o20_dg = o20["arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]

    o0_base = float(o0["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
    o0_alw_pct = 100.0 * (float(o0["arm_mean_shift_delays_vehh"]["Always_Meter"]) - o0_base) / o0_base
    o0_g_pct = 100.0 * (float(o0["arm_mean_shift_delays_vehh"]["Cond_PreAct_Gated_IPW20"]) - o0_base) / o0_base
    o0_n_pct = 100.0 * (float(o0["arm_mean_shift_delays_vehh"]["Cond_PreAct_SensorNoise_IPW20"]) - o0_base) / o0_base
    o20_base = float(o20["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
    o20_alw_pct = 100.0 * (float(o20["arm_mean_shift_delays_vehh"]["Always_Meter"]) - o20_base) / o20_base
    o20_g_pct = 100.0 * (float(o20["arm_mean_shift_delays_vehh"]["Cond_PreAct_Gated_IPW20"]) - o20_base) / o20_base

    md_template = f"""# Avoidable costs of probing for urban queue spillback

## Abstract

When a lane blockage stalls city traffic, the growing queue can spill into an upstream intersection and trap drivers on green. Adaptive signals meter upstream inflow to block spillback, yet learning only from unmetered episodes creates selective censoring, prompting controllers to withhold metering (probe) to observe unmetered outcomes. Combining kinematic wave theory, five municipal archives and paired corridor simulations, we show that unconditional 20% probing in a simulated Barcelona corridor adds $+13.96$ vehicle-hours per 90-minute shift over censored updating. Queues on 37 of 44 probed episodes crossed the spillback threshold before metering could activate; single-probe counterfactuals placed $+9.86$ vehicle-hours beyond the 19-minute observation window—including $+7.00$ on later departures—alongside persistent signal-offset drift. Cancelling confirmed probes saved 10.84 vehicle-hours per shift (6.49–10.70 across unseen traffic, diversion and noisy sensors), yet always metering beat gating in all 60 Barcelona histories, and Salt Lake City responses remained sparse under storage constraints.

Drivers entering a street after a traffic monitor stops watching can still pay for an earlier signal decision. Picture a rush-hour arterial block where a brief lane closure—a crash, stalled bus or work zone—cuts capacity for two minutes. Vehicles immediately pack backward from the bottleneck. Even after the lane reopens, the stopped queue tail can keep rolling upstream until it spills into the preceding intersection. Once the junction fills, upstream drivers face a green light they cannot enter (*de facto* red), and cross-street traffic can stall across the grid.

Adaptive signals try to prevent this lock-up by metering—shortening upstream green time so incoming vehicles wait outside the critical block before spillback forms. Intervening, however, creates a control-versus-observation dilemma. Every time metering succeeds, it erases the counterfactual: the agency cannot see whether spillback would have occurred unmetered (selective censoring), unless the queue had already crossed beforehand. Predictors trained only on unmetered episodes can lose calibration. To keep learning, controllers may withhold metering on a fraction of alarms (probing) simply to observe unprotected traffic.

On signalized streets, probing hits three misaligned clocks (Fig. 1a). First, sensing and actuation lag means fast queues often spill back *before* metering can act, making many probes redundant. Second, monitoring closes before congestion clears. Third, leftover queues and shifted green-wave offsets delay later arrivals. Three literatures examine pieces of this problem without quantifying its urban toll: traffic-flow work diagnoses spillover [@geroliminis2011_spillover; @wu2010_oversaturated], designs metering and pressure controls [@liu2011_spillback; @noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter] and measures transition penalties back to green waves [@cohen2007_transition; @qin2012_preemption]; dual-control and causal-prediction studies formalize selective labels [@huang2016_dualcontrol; @heydecker2004_feedback; @lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @vangeloven2020_predictimand]; and experimentation theory characterizes switchback carryover [@bojinov2023_switchback; @hu2022_switchback_mixing; @wen2025_switchback_carryover]. Three practical questions remain: when do queues outlast reopening (**Q1**), how often is spillback observable before control acts and how does censoring skew calibration (**Q2**), and who pays after monitoring ends—and what delay does cancelling confirmed probes save against every baseline (**Q3**)?

We combine kinematic wave theory, five municipal archives and paired corridor counterfactuals across four stages (Fig. 1b; Table S1), including pre-registered cancel-only isolations and 40 unseen Barcelona histories. Cancelling confirmed probes removes most probing overhead across unseen traffic, partial diversion and noisy sensing, while threshold redundancy insulates alerts from positive feedback. Yet always metering wins 60/60 Barcelona histories, aggregate gains hide cross-street and bypass losses, and Salt Lake City responses stay sparse under storage constraints (Fig. 1c).

![Fig1](figures_v26/Fig1.pdf)
**Figure 1 | Urban queue-spillback probing dilemma, multi-scale research design and headroom versus sparse-response synthesis.** **a**, Isometric arterial corridor under a lane closure starting at onset $t_0$, showing how backward shockwave kinematics (**Q1**), pre-actuation detection (**Q2**) and upstream metering (**Q3**, guarded by lagged upstream link occupancy $\\rho_{{\\mathrm{{up}}}}^{{\\mathrm{{lag}}}} < 0.65$) separate three clocks: observation ($t_0+60$ to $t_0+1{{,}}200$ s), possible metering (from $t_0+70$ s; 37/44 Barcelona probes already hit beforehand) and full-shift delay accrual (5,400 s: $+13.96$ veh-h/shift; post-cutoff $+9.86$; later departures $+7.00$, including $+4.25$ from early hits; 43/44 persistent offset shifts). **b**, Four-stage architecture integrating kinematic wave bounds (30 Lean 4 algebraic checks), five municipal field archives (0.1 s to 1 h, plus 40-city OpenStreetMap context), three mapped corridor replays and pre-registered within-corridor closed-loop replication. **c**, Active-headroom versus sparse-response synthesis: in Barcelona, cancelling confirmed pre-actuation probes recovers 61.6%–77.7% of probing overhead under exact sensing and 50.8% under noisy sensing (zero difference versus cancel-only under threshold redundancy), while trailing always metering across all 60 histories ($+31.12$ to $+52.99$ veh-h/shift, 87%–92% from selective alerting); in Salt Lake City, frequent upstream storage constraints coincided with sparse responses (2/20 nonzero at 0%, 0/20 at 20%), motivating a four-step agency audit.

## Results

### Why queues outlast blockages: wave physics and five city archives

Can a queue reach an upstream junction *after* the blockage or red light forming it ends? Under kinematic-wave theory [@lighthill1955; @richards1956; @newell1993; @liu2009; @wu2011; @han2015] with a triangular flow–density relation, traffic arrives at flow $q_{{\\mathrm{{in}}}}$ (veh s$^{{-1}}$) and density $k_{{\\mathrm{{in}}}}$ (veh m$^{{-1}}$). When a full blockage halts discharge ($q_{{\\mathrm{{res}}}} = 0$), arriving cars pack at jam density $k_b$. Vehicle conservation across the queue tail dictates backward shockwave speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$ (Fig. 2a).

Suppose blockage lasts from onset $t_0$ to reopening $t_c = t_0 + \\Delta$ from initial queue $x_0 \\ge 0$ below a junction at distance $L > x_0$. At reopening, the tail stands at $x_0 + s\\Delta$, yet clearing is not instant: a backward release wave at speed $w > s$ chases the retreating tail at relative speed $w - s$, overtaking it at

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

Two dimensionless ratios govern post-reopening contact. The **reach ratio** $\\Phi = (x_0 + s\\Delta)/L$ is the block share filled at reopening ($\\Phi < 1$: junction still clear). The **shadow index** $\\Psi = \\Phi + s/w$ adds $s/w = [s(L/w)]/L$—the block share the tail glides during the release wave's block transit time $L/w$. Thus $\\Psi > 1$ means the tail beats the release wave to $L$, defining the **post-reopening wedge** ($\\Phi < 1, \\Psi > 1$; $\\Psi = 1$: grazing) of duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$. Across an idealized intervening signal with green share $\\gamma \\in (0, 1)$, the constructed mean-service secant speed obeys $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$ ($v_f$: free-flow speed). Under inflow proportional to green share $\\gamma$ ($q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ falls with $\\gamma$, whereas $q_{{\\mathrm{{res}}}} > 0$ can reverse that ordering (Methods & Table S1).

Five municipal archives test these components across grains from 0.1 s to 1 h (Fig. 2b–e; Tables S2–S3; Methods). In 0.1-s Next Generation Simulation (NGSIM) trajectories [@ngsim2017], Peachtree Street (Federal Highway Administration [FHWA] logs) grows post-green in 35/148 cycles (median $-0.84$ m, 0/148 crossings); Lankershim Boulevard (stop-to-move release) grows $\\ge 10$ m in 12/246 cycles with 0/226 new crossings among at-risk cycles (Fig. 2b). On Utah Department of Transportation (UDOT) Signal 7181 (5,471 weekday evening cycles) [@smaglik2007; @samandar2023], 43.5% (202/464) of advance-detector activations—tracking detector timing rather than direct tail arrival—occur post-green (median $+19.0$ s; Fig. 2c), while nominal capacities stay subcritical. Under matched May 21–31 inflows, finite wave speed cuts stop-zone occupancy RMSE from 0.657 (4-h cycle-averaged) and 0.500 (point-queue) to {ud_cnf_f['Newell_LTM']['rmse_stopzone_daymean']:.3f} for the Newell-type Link Transmission Model (LTM, $-26.2\\%$) and {ud_cnf_f['Godunov_CTM']['rmse_stopzone_daymean']:.3f} for the Godunov-type Cell Transmission Model (CTM, $-31.8\\%$; whole-link ties in Methods) [@daganzo1994; @daganzo1995; @yperman2007].

Coarser feeds blur timing further (Fig. 2d–e). Across five California months (67,249 matched 5-min pairs) [@gou2025_traffident], upstream speed drops occur 2.39–2.77× above controls (wedge ratios 1.88–4.67). Paris 1-h loops (149 pairs) detect higher overall congestion (24.16% to 38.26%, $P = 0.0025$), leave broad post-end congestion unseparated ($P = 0.74$) and reverse narrow post-closure first-hits ($-8.72$ percentage points [pp], $P = 0.0192$), coinciding with elevated during-closure congestion (48/149 vs 14/149); Austin 15-min Bluetooth pairs ($n = 50$, $P = 1.0$) are inconclusive. Queues can outlast blockages, yet coarse sensors obscure onset.

![Fig2](figures_v26/Fig2.pdf)
**Figure 2 | Two-front kinematics and empirical propagation evidence across five field archives.** **a**, Space–time queue reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and intervening-signal secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$ (Table S1). **b**, Peak Peachtree rear-bumper trace under official FHWA logs (top) and full 148-cycle Peachtree distribution (median $-0.84$ m) with outward bounds plus Lankershim stop-to-move counts (bottom; Table S3). **c**, UDOT Signal 7181 post-green detector share (43.5%; top) and five-model matched-inflow stop-zone RMSE comparing Newell-type LTM and Godunov-type CTM (bottom; Table S3). **d**, Cropped five-month California 5-min shadow proxy ($\\Phi \\le 2.2, s/w \\le 0.85$; 35.7% of incidents and 34.4% of controls in $\\Phi \\in [3, 100)$ archived in Source Data; left) and monthly unconditional wedge crude ratios (right). **e**, Grain-separated matched contrasts across California 5-min loops, Paris 1-h narrow first-hit reversal ($-8.72$ pp) and Austin 15-min Bluetooth pairs (Table S2).

### Detector averaging, uncertainty-aware alarms and when action pays off

Because agencies use point detectors rather than trajectories, we ask how averaging shapes alarm precision, conformal recall and metering payoff. Virtual 6-m loops on NGSIM (25% occupancy; Fig. 3a) expose a jitter-versus-washout trade-off: 10-s bins catch nearly every queue ($<1\\%$ misses) yet raise false alarms (10.7% Peachtree, 18.4% Lankershim; positive predictive values [PPVs] 16.34%, 23.95%), whereas 300-s bins suppress noise but miss 68.2% and 46.7% of queues.

In California's November 2024 replay, 13,969 forecasts issue 10 min after onset over a 10–470 min window (8.95% prevalence; $M = 29$ censored; Methods & Table S2). Live 5-min loops lift area under the receiver operating characteristic curve (AUROC) from 0.5954 (geometry) to 0.7484 (exact $2^M$ bounds $[0.7451, 0.7495]$; Fig. 3b). Calibrated to target miscoverage $\\alpha$ ($90\\%$ coverage at $\\alpha = 0.10$), conformal predictors [@vovk2005; @angelopoulos2023; @gibbs2021; @elhalabi2026_preprint; @lei2021_conformal_ite] output definite alarms ($\\{{1\\}}$), clears ($\\{{0\\}}$), abstentions ($\\{{0,1\\}}$) or rarely empty sets ($\\emptyset$) (Fig. 3c). Comparing fixed offline (**static**) splits against online (**delayed**) updating, unstratified rules fail on rare positives ({100*ca_st_uns['positive_coverage']:.2f}% static, {100*ca_dl_uns['positive_coverage']:.2f}% delayed). Class-stratified (Mondrian) calibration restores ~90% positive coverage—{100*ca_st_mon['positive_coverage']:.2f}% static (28.60% PPV, 56.60% abstention) vs {100*ca_dl_mon['positive_coverage']:.2f}% delayed—yet places half of positives in $\\{{0,1\\}}$, leaving definite $\\{{1\\}}$ recall at {cb_st['observable_recall_pct']:.2f}% vs {cb_dl['observable_recall_pct']:.2f}% (delayed updating does not cut recall at $\\alpha = 0.05$). Across all $2^{{29}}$ completions with issued sets fixed, recall stays separated (outer same-completion gap $+{ca_j25['min_pp']:.2f}$ to $+{ca_j25['max_pp']:.2f}$ pp; Fig. 3c & Methods).

Higher precision still does not guarantee delay savings (Salt Lake City single-event replays; Fig. 3d; Table S5). With alarm precision $p$, true-spillback gain $g_{{\\mathrm{{TP}}}}$ and false-alarm cost $c_{{\\mathrm{{FP}}}}$, expected net benefit $\\mathrm{{NB}}(p) = p\\,g_{{\\mathrm{{TP}}}} - (1 - p)\\,c_{{\\mathrm{{FP}}}}$ is linear in $p$ (slope $g_{{\\mathrm{{TP}}}} + c_{{\\mathrm{{FP}}}}$). Across 40 regimes (960 runs), 18/20 incident-free settings need precision above 8.95%–53.40% to break even; 20 short-blockage settings split into 10 always beneficial ($p > 0$), 8 lower-threshold (up to 80.34%) and 2 inverted cases where metering harms spillbacks ($g_{{\\mathrm{{TP}}}} < 0$) while helping false alarms ($c_{{\\mathrm{{FP}}}} < 0$), flipping the breakeven slope (Methods). Under selective triggering on high-risk episodes ($A$), triggered precision $p_A$, gain $g_A$ and cost $c_A$ diverge from pool averages: exact $\\mathrm{{NB}}_A = p_A g_A - (1 - p_A) c_A$ ($n = 200$, 0% bypass [no rerouting]) flips constant-duration post-recovery **fixed-hold** metering from $+5.31$ to $-29.54$ veh-h/action, while censoring overstates occupancy-ramped **soft-hold** savings by 33.43 veh-h/action.

![Fig3](figures_v26/Fig3.pdf)
**Figure 3 | Loop thresholding, California retrospective replay and Salt Lake City selection reversal.** **a**, Virtual 6-m loop occupancy false-positive rate versus any-queue washout false-negative rate on NGSIM with 10-s alarm PPVs (top) and UDOT Newell-type LTM sub-cycle correlation (bottom). **b**, California fixed-clock ($t_0+10$ min, 10–470 min window) gradient-boosted AUROC with exact $2^M$ missing-label bounds ($M = 37, 44, 29$). **c**, California November 2024 $2 \\times 2$ conformal comparison showing marginal coverage, positive set coverage and singleton $\\{{1\\}}$ alarm recall with fixed-issued-set marginal and outer same-completion 29-missing bounds (top; Table S2) plus daily delayed-Mondrian trace (bottom). **d**, California $\\{{1\\}}$ PPV frontier against 8.95% prevalence (top) and Salt Lake City simulated trigger-conditional $\\mathrm{{NB}}_A$ versus pool averages (bottom; Table S5).

### Mapping three real corridors to locate where metering works

To test closed-loop control, we map three OpenStreetMap (OSM) corridors in Simulation of Urban MObility (SUMO) [@sumo2018] under stress-test volumes (not calibrated origin–destination matrices), comparing queue-difference pressure controls—Varaiya max-pressure [@varaiya2013] and Grégoire backpressure [@gregoire2015]—against fixed timing and metering [@kouvelas2017] (Fig. 4a–b; Table S4). The corridors span contrasting block lengths—Salt Lake City 700 East (402.1 m), Paris Boulevard Saint-Germain (201.9 m, Rue Danton turn included) and Barcelona Carrer de València (151.1 m)—within a 40-city OSM audit [@daganzo2007; @boeing2025] of 14,204 directed links (city median 162.1 m, pooled 137.1 m; Supplementary Fig. S1).

Performance diverges across streets. On Paris, eight 360-s pressure runs add ${p_min:+.2f}\\%$ to ${p_max:+.2f}\\%$ delay vs fixed timing, and 100-event 0% metering adds ${par0_nh_alw['pct_mean']:+.2f}\\%$ to ${par0_sw_alw['pct_mean']:+.2f}\\%$. On Barcelona at moderate demand (1,350 veh h$^{{-1}}$), Grégoire and metering both add modest delay (Table S4). On Salt Lake City 0%, directional soft hold shifts mean delay by $-23.91\\%$ ($[-49.42, +16.99]\\%$, spans zero; 20 seeds), while Fig. 4b plots symmetric soft-hold and pressure benchmarks (Methods).

Payoff depends tightly on demand and controller settings. In Barcelona's 800-run $2 \\times 2$ factorial (Fig. 4c), raising demand to 1,874.9 veh h$^{{-1}}$ produces a $-53.32$ veh-h soft-hold interaction with the joint protocol bundle (splits, lag, activation, exit; 0% state-exit ${_c2p('d1875_P_new_b0','SA_WH')}$ soft with 20/20 safety-cap exits vs ${_c2p('d1875_P_new_b0','FixedHold')}$ fixed). Across 2- to 4-lane blockages ($n = 100$; Fig. 4d), gains concentrate in partial closures (${bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$ 2-lane, ${bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$ 3-lane; 4-lane spans zero; omitting hold harms all). On Salt Lake City ($n = 200$; Fig. 4e), directional soft hold improves {sim_b0_ref['n_simultaneous_strictly_neg']}/5 (selective) and {sim_b0_alw['n_simultaneous_strictly_neg']}/5 (always) approaches simultaneously at 0% bypass, and {sim_b20_ref['n_simultaneous_strictly_neg']}/6 and {sim_b20_alw['n_simultaneous_strictly_neg']}/6 at 20% diversion.

![Fig4](figures_v26/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and approach delay.** **a**, Five-seed mean simulated vehicle storage fraction under fixed timing on real OpenStreetMap geometry with assumed demand over $[t_0+180, t_c+300)$ s (174 positive-mean monitored edges mapped; saturates $\\ge 0.65$). **b**, Movement-level pressure benchmarks ($n = 20$ seeds; Paris 0% and Salt Lake City 0% soft hold use $n = 30$; Paris includes the Rue Danton turn, Table S4) versus symmetric soft-hold, fixed-hold and post-hoc no-hold arms (95% paired bootstrap CI). **c**, Barcelona $2 \\times 2$ demand $\\times$ protocol-bundle factorial (0%-bypass slice, 400 of 800 runs). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures by blocked lanes ($n = 100$). **e**, Salt Lake City $2 \\times 2$ directional soft-hold approach matrix ($n = 200$; thick: marginal, thin: simultaneous max-$|t|$ 95% CIs).

### The probing paradox: early spillbacks and diverging counterfactuals

With viable metering mapped in Barcelona and Salt Lake City—while Paris suffers 199/200 baseline spillbacks (99.5%) and exits shift testing—we run 90-minute shifts with four spaced lane blockages. In Barcelona, these shifts expose our central paradox: *most spillbacks that probing leaves unprotected to observe have already crossed the boundary before metering can turn on.*

To separate junction-blocking spillback from local crowding, our primary binary endpoint ($y_{{\\mathrm{{chain}},25}}$) fires on the first 1-s instant a downstream-anchored slow-vehicle chain ($\\le 15$-m gaps) reaches within 25 m of the upstream junction during observation ($t_0 + 60$ to $t_0 + 1{{,}}200$ s or shift end; 5-s contact as sensitivity; Fig. 5a; Table S6; Algorithm S1). Local crowding diverges from connected chains on 79/200 Salt Lake City and 7/200 Barcelona episodes; legal through-lanes keep identical 1-s counts, whereas junction internal links alter 5-s counts. In a separate 720-run local-contact sensing benchmark, adding blocked-lane status to 6-m loops lifts Salt Lake City 5-s AUROC from {slc_loop_s5:.4f} to {slc_lpn_s5:.4f} (Methods).

Why are so many probes settled before control acts? Because buffered alerts issue at $t_0 + 60$ s with a 10-s communication and control-step lag, metering activates no earlier than $t_0 + 70$ s. Any queue crossing 25 m during $(t_0+60, t_0+70]$ s fixes $y = 1$ *before metering is possible* (Fig. 5b; Table S8a). In Barcelona 0%, early crossings hit {bcn_pa['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}% ({bcn_pa['aug_ipw20_singleton_alerts_pre_act']}/{bcn_pa['aug_ipw20_singleton_alerts_total']}) of singleton alarms and **{bcn_pa['aug_ipw20_probed_pre_act']}/{bcn_pa['aug_ipw20_probed_total']} actual probes**, versus {slc0_pa['aug_ipw20_probed_pre_act']}/{slc0_pa['aug_ipw20_probed_total']} (0%) and {slc20_pa['aug_ipw20_probed_pre_act']}/{slc20_pa['aug_ipw20_probed_total']} (20%) in Salt Lake City. Single-probe perturbations (Fig. 5c) attribute **${pc_bcn_pre['mean']:+.2f}$ veh-h/shift** ({fci(pc_bcn_pre['ci95_t'], 2)}, Wilcoxon $P_W = {fmt_p_inline(pc_bcn_pre['wilcoxon_p_unrounded'])}$; {pc_bcn['share_of_single_probe_full_pct']['pre70']:.1f}% of $+11.37$) to Barcelona's 37 early probes, including **${pc_bcn_pre_lat['mean']:+.2f}$ veh-h/shift** ({fci(pc_bcn_pre_lat['ci95_t'], 2)}, $P_W = {pc_bcn_pre_lat['wilcoxon_p_unrounded']:.4f}$) on later departures. The 7 unresolved probes added ${pc_bcn_unr['mean']:+.2f}$ veh-h/shift ({fci(pc_bcn_unr['ci95_t'], 2)}); paired early-minus-unresolved shift delay is uncertain ($+3.38$ $[-4.19, +10.94]$, paired $t$-test $P_t = 0.362$), and all 12 final-slot probes were early hits, confounding unresolved probes' {pc_bcn['per_probe_mean_vehh']['ratio_unr_over_pre']:.2f}× higher per-probe average with remaining shift time (Methods).

Continuous shifts also complicate what "unmetered outcome" means. In static replays ($n = 200$), withholding metering on 20% of alarms ($p_{{\\mathrm{{probe}}}} = 0.20$) with inverse-probability weighting (IPW) [@horvitz1952]—weight $\\omega_i = 1 / p_{{\\mathrm{{probe}}}} = 5$ so each probe stands for five alarms—lifts Salt Lake City negative coverage from 81.4% to 90.1% (Table S5). In continuous shifts (1,920 events; Fig. 5d; Table S7), however, an incident's unmetered outcome depends on *other* incidents: metering off all shift ($Y_i(\\bar{{0}})$), off from that incident onward (fixed-holdout $\\pi_0$) or resuming live control afterward ($\\pi_{{>i}}^{{\\mathrm{{online}}}}$) [@vangeloven2020_predictimand; @murphy2003_dtr; @perdomo2020_performative; @brown2022_stateful; @bao2025_cap]. Under unconditional probing, Salt Lake City negative coverage reached 67.0%–73.0% across all three worlds, beating 20% censored fixed-$\\pi_0$ ({_p1(h_s2_cen['world_homogeneous_pi0']['neg_all'])}) by $+5.6$ pp paired (Wilcoxon $W = 2$, $P = {sw_s2_pi0['exact_sign_flip_detail']['exact_sign_flip_p']:.4f}$). Prevalence rose from 41.0% in calibration to 52.5%–52.8% all-off and 45.0%–47.2% live continuation; short 16-slot histories, delayed step size ($\\eta = 0.04$) [@elhalabi2026_preprint] and sparse $\\omega_i = 5$ draws may jointly contribute without separating shares (unlike semi-bandits [@yang2026_semibandit_conformal]; Barcelona had 3–6 negatives/320, 100% covered).

![Fig5](figures_v26/Fig5.pdf)
**Figure 5 | Connected queue geometry, pre-actuation observability, per-probe delay split and three-world coverage.** **a**, Single-seed gap rule, Paris legal through lanes and four endpoint tiers ($n = 600$; Paris* stopped) comparing local contact against primary 1-s and 5-s sensitivity counts (Table S6). **b**, Continuous-shift pre-actuation share with separated denominators (probed alerts versus all singleton $\\{{1\\}}$ alerts hitting $\\le 70$ s). **c**, Direct per-probe shift-average delay split (Student's $t_{{19}}$ 95% CI): Barcelona's 37 pre-70 s probes carried $+7.37$ veh-h/shift (64.8% sample share) versus 7 unresolved ($+4.00$, $2.87\\times$/probe), whereas Salt Lake City 20%'s 8 pre-70 s probes carried exact $0.000$ veh-h (Table S8a). **d**, Single-target negative-class coverage across external $Y(\\bar{{0}})$, fixed $\\pi_0$ and live $\\pi_{{>i}}^{{\\mathrm{{online}}}}$ worlds combining Censored, Probe-weighted and Pre-actuation-gated arms on Salt Lake City ($n = 20$; Tables S7, S9a).

### Avoidable probing costs, threshold redundancy and honest limits

Next we quantify the full-shift toll of probing, locate where it lands and test how much delay cancelling confirmed probes removes. In Barcelona without diversion, unconditional 20% probing (arm $\\mathsf{{P}}$) adds **${bcn_tot:+.2f}$ veh-h/shift** ({fci(tbc['total_diff']['t_ci95'], 2)}, $P_W = {fmt_p_inline(tbc['total_diff']['wilcoxon_p'])}$; 17/20 higher; Fig. 6a,d; Tables S7, S9b) over censored updating (arm $\\mathsf{{C}}$), hitting the arterial (${bcn_ma_ic['mean']:+.2f}$, $P = 0.0085$), critical cross-street (${bcn_cc_ic['mean']:+.2f}$, $P = 0.0007$) and upstream cross-streets (${bcn_up_ic['mean']:+.2f}$, spans zero). Shapley attribution [@shapley1953_value] traces this surcharge to probe holdouts (${bcn_sh_p:+.2f}$ vs ${bcn_sh_e:+.2f}$ other actions), while Salt Lake City contrasts stay imprecise (${ts0c['total_diff']['mean']:+.2f}$ at 0%, ${ts2c['total_diff']['mean']:+.2f}$ at 20%; Table 1).

Short observation windows miss most of this burden. Inspired by switchback carryover [@bojinov2023_switchback; @jia2023_clustered_switchback; @wen2025_switchback_carryover; @hu2022_switchback_mixing], we track cumulative delay $J(h; a)$—total travel time above elapsed-time-capped free-flow across trips scheduled by clock $h$ under action sequence $a$ (Methods)—during single-probe perturbations (Fig. 6b; Tables S8a–b). Inside observation $(t_1, t_2] = (t_0+60, t_0+1{{,}}200]$ s, extra delay totals just **${bcn_in_j:+.2f}$ veh-h/shift**: the arterial barely moves ($+0.01$, $P = 0.89$) while the critical cross-street absorbs the shock ($+1.30$). Post-cutoff delay surges to **${bcn_po_j:+.2f}$ veh-h/shift** across arterial ($+5.11$), critical ($+2.74$) and upstream ($+2.00$) cross-streets. Spatio-temporal interaction $I = {bcn_inter['mean']:+.2f}$ veh-h/shift—measuring how much more sharply arterial delay jumps post-cutoff than critical cross-street delay—points to this transfer in exploratory testing (Holm $P_t = {hm_bcn['t_p_holm']:.3f}$, $P_W = {hm_bcn['wilcoxon_p_holm']:.3f}$). Grouping by departure time $t_{{\\mathrm{{dep}}}}$ places **${bcn_coh_post:+.2f}$ veh-h/shift** ({fci(bcn_coh20['ci95_t'], 2)}; later minus earlier $+4.15$ $[-0.68, +8.98]$, $P_W = {pc_bcn_lat['wilcoxon_p_unrounded']:.4f}$) on drivers departing *after* monitoring closes ($t_{{\\mathrm{{dep}}}} > t_2$), led by the arterial (${pb_po['main_affected']['post_win']['mean']:+.2f}$, 58.2%) and critical cross-street (${pb_po['crit_cross']['post_win']['mean']:+.2f}$, 22.8%). Resuming nominal splits without offset resynchronization leaves persistent green-wave shifts on **{sp_pers['n_first_cycle_nonzero']}/44 probes** across first and final post-cutoff cycles ({sp_pers['n_all_post_cutoff_cycles_nonzero']}/44 every cycle), co-occurring with queue carryover without separating causal shares [@cohen2007_transition; @qin2012_preemption] (Methods).

To remove redundant holdouts while preserving single-step conditional IPW unbiasedness under the stated assumptions, we test **pre-actuation-gated probing** (arm $\\mathsf{{G}}$). When a 1-s chain crosses 25 m during the 10-s gap, $y = 1$ is confirmed; $\\mathsf{{G}}$ cancels the probe at $t_0 + 70$ s, enables metering and logs $y = 1$ at $\\omega_i = 1$ (Proposition 30; Methods). Pairing $\\mathsf{{G}}$ with a **cancel-only** arm ($\\mathsf{{B}}$, keeping $\\mathsf{{P}}$'s feedback) yields $(\\mathsf{{G}}-\\mathsf{{P}}) = (\\mathsf{{B}}-\\mathsf{{P}}) + (\\mathsf{{G}}-\\mathsf{{B}})$ across 60 histories ({4*v25_1['n_shifts_per_arm']} shifts, {v25_1['branch_replays_total']:,} replays; Fig. 6a,c–d; Tables S9a–b). Remarkably, $\\mathsf{{G}}-\\mathsf{{B}}$ equals **exact zero ($0.00$) in 100/100 original and unseen histories**, as does sensing-only (arm $\\mathsf{{S}}$) minus censored updating ($\\mathsf{{S}}-\\mathsf{{C}} = 0.00$ in 60/60). This lock reflects **threshold redundancy**: let $Q_0$ be the calibration quantile of false-alarm scores $\\hat{{p}}$ on non-spillbacks and $Q_1$ the quantile of miss scores $1 - \\hat{{p}}$ on spillbacks. A singleton alarm $\\{{1\\}}$ requires $\\hat{{p}}_i > Q_0$ (ruling out "clear") and $\\hat{{p}}_i \\ge 1 - Q_1$ (retaining "spillback"). Whenever $Q_0 + Q_1 \\ge 1$, $1 - Q_1 \\le Q_0$, so $Q_0$ alone governs alerts even while positive feedback nudges coverage ($Q_0 + Q_1 - 1 \\ge +0.047$ Barcelona, $\\ge +0.014$ Salt Lake City; Methods). Thus $\\mathsf{{B}}-\\mathsf{{P}} = \\mathsf{{G}}-\\mathsf{{P}}$ isolates holdout cancellation cleanly.

In Barcelona 0%, gating cancels {b1_dg['n_cancelled_preact_probes']} probes and saves **${b1_gp['mean']:+.2f}$ veh-h/shift** ({fci(b1_gp['ci95_t'], 2)}, $P_W = {fmt_p_inline(b1_gp['wilcoxon_p'])}$; {b1_gp['n_neg']}/20 improved), recovering **{fmt_fieller_short(b1_fg)}** of $\\mathsf{{P}}-\\mathsf{{C}}$ and bringing delay within noise of censored updating ($\\mathsf{{G}}-\\mathsf{{C}} = {b1_gc['mean']:+.2f}$, spans zero). Against **always metering** (arm $\\mathsf{{A}}$), however, gating adds **${b1_ga['mean']:+.2f}$ veh-h/shift** ({fci(b1_ga['ci95_t'], 2)}, simultaneous CIs $>0$ on arterial ${b1_ga_cls['main_affected']['mean']:+.2f}$, critical ${b1_ga_cls['crit_cross']['mean']:+.2f}$, upstream ${b1_ga_cls['upstream_cross']['mean']:+.2f}$; Fig. 6d); $\\mathsf{{C}}-\\mathsf{{A}}$ accounts for {b1_ca_share:.1f}% of that gap. Signal logs clarify why Barcelona responds while Salt Lake City barely moves: metering acts only while the 10-s lagged upstream occupancy guard stays unsaturated ($\\rho_{{\\mathrm{{up}}}}^{{\\mathrm{{lag}}}} < 0.65$), though initial saturation can later clear. Cancellation altered green time on **{b1_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{b1_dg['n_cancelled_preact_probes']}** Barcelona windows (${b1_sg['mean']:+.1f}$ s/shift), whereas Salt Lake City's guard began saturated on {s0_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{s0_dg['n_cancelled_preact_probes']} (0%) and {s2_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{s2_dg['n_cancelled_preact_probes']} (20%) cancelled probes, shifting green on only {s0_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{s0_dg['n_cancelled_preact_probes']} and {s2_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{s2_dg['n_cancelled_preact_probes']}. Salt Lake City responses were thus sparse—2/20 nonzero at 0% (mean ${s0_gp['mean']:+.2f}$, smallest attainable $P_W = {fmt_p_inline(s0_gp['wilcoxon_p'])}$) and zero at 20%—with live negative coverage at 68.2% and 72.8% ({tot_act_diff} later action shifts, zero label disagreements; Methods).

Pre-registered replication across **40 unseen Barcelona histories** (same geometry, frozen 0% model; Fig. 6a; Table 1; Tables S10a–b) confirms both savings and trade-offs. On 20 unseen 0%-bypass histories, gating saves **${o0_gp['mean']:+.2f}$ veh-h/shift** (61.6% recovery, $P_W = {fmt_p_inline(o0_gp['wilcoxon_p'])}$); a 5-s-lagged noisy sensor (10% FN, 2% FP; arm $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$) saves **${o0_np['mean']:+.2f}$ veh-h/shift** (50.8%, $P_W = {fmt_p_inline(o0_np['wilcoxon_p'])}$), though zero eligible negative alerts left false-positive cancellation on negatives untested. Diverting 20% of window arterial trips (5.53% of shift arterial departures) onto Carrer de Rosselló ($n = 20$), gating saves **${o20_gp['mean']:+.2f}$ veh-h/shift** (66.9%, $P_W = {fmt_p_inline(o20_gp['wilcoxon_p'])}$; Table 1).

Yet strong baselines and approach equity qualify these gains. Across 60 Barcelona histories, gating beats probing 47/60 yet loses to always metering **60/60**. Against fixed timing (arm $\\mathsf{{F}}$; Fig. 6c), aggregate gating gains (${b1_gf['mean']:+.2f}$ in-sample, ${o0_gf['mean']:+.2f}$ unseen 0%, ${o20_gf['mean']:+.2f}$ diversion) mask losses surviving Bonferroni and max-$|t|$ CIs: upstream cross-streets lose **${o0_gf_up['mean']:+.2f}$** ({fci(o0_gf_up['sim_ci95_bonf_full'], 2)}) in unseen 0%, and diverted bypass loses **${o20_gf_by['mean']:+.2f}$ veh-h/shift** ({fci(o20_gf_by['sim_ci95_bonf_full'], 2)}) under diversion. On Salt Lake City 0%, adaptive arms improve 5/5 approaches under max-$|t|$ (3/5 for $\\mathsf{{G}}$, 0/5 for $\\mathsf{{A}}/\\mathsf{{C}}/\\mathsf{{P}}$ under Bonferroni; 0/6 at 20%). Under 20% diversion, extreme calibration negatives inflate mean false-alarm cost $c_{{\\mathrm{{cal}}}}$ 22-fold ($+1.09 \\to +23.79$, 59 vs 62 negatives) alongside 0%-model reuse, coinciding with always metering beating the ex-ante expected-net-benefit baseline by $-180.86$ veh-h/shift ($P = 0.0042$; Table 1 & Methods).

![Fig6](figures_v26/Fig6.pdf)
**Figure 6 | Mechanism decomposition, within-corridor out-of-sample replication and symmetric approach contrasts.** **a**, Full-policy shift delay contrasts (shift horizon $H = 5{{,}}400$ s, $n = 20$ histories, Student's $t_{{19}}$ 95% CI) showing Barcelona 0% in-sample decomposition ($\\mathsf{{P}}-\\mathsf{{C}}$, $\\mathsf{{B}}-\\mathsf{{P}}$, $\\mathsf{{G}}-\\mathsf{{B}}$, $\\mathsf{{G}}-\\mathsf{{P}}$, $\\mathsf{{G}}-\\mathsf{{C}}$ with Fieller recovery CI; left) and pre-registered within-corridor replication across unseen 0% bypass (including noisy sensor $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$) and 20% window-eligible real-OSM diversion (right; Tables S9a, S10a). **b**, Top: Barcelona 0% single-probe time $\\times$ approach breakdown ($+11.37$) with hatched later-departing cohort shares ($+7.00 = +4.08$ arterial, $+1.60$ critical cross, $+1.33$ upstream cross) and persistent offset-shift count (43/44 first & last, 39/44 all cycles; Table S8b). Bottom: shift-clock 60-s cumulative $\\Delta J(h)$. **c**, Full-policy shift delay changes versus fixed timing across Salt Lake City 0%, Salt Lake City 20% and Barcelona 0% ($n = 20$, including cancel-only $\\mathsf{{B}}$ and gated $\\mathsf{{G}}$). **d**, Direct paired approach contrasts on Barcelona 0% (4-class Bonferroni simultaneous 95% CIs; Table S9b) comparing $\\mathsf{{G}}-\\mathsf{{P}}$, $\\mathsf{{P}}-\\mathsf{{C}}$ and strong-baseline $\\mathsf{{G}}-\\mathsf{{A}}$.

**Table 1 | Headline policy trade-offs, cancel-only contrasts and within-corridor out-of-sample replication (veh-h/shift for shifts and veh-h/event for static replays unless marked %; BCN, Barcelona; SLC, Salt Lake City; OOS, out-of-sample; Ref., reference alerting; Ex-ante/Ex., expected-net-benefit baseline; nz, nonzero histories; lag-sat., lagged-guard saturated; Bonf., Bonferroni; sim., simultaneous; full suites in Tables S4–S10).**

| Scenario & regime | Eval. unit ($n$) | Always meter ($\\mathsf{{A}}$) | Selective / gated arms | Direct paired contrasts | Key mechanism & movement trade-off |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay (occ. $\\rho \\ge 0.45$) | Events ($100$) | Soft hold ${par0_sw_alw['pct_mean']:+.2f}\\%$ (spans 0) | Ref. $\\{{1\\}}$ ${par0_sw_ref['pct_mean']:+.2f}\\%$ ($+1.57$) | — | Same-bypass no-hold ${par0_nh_alw['pct_mean']:+.2f}\\%$; pressure ${p10b_g0['pct_mean']:+.2f}\\%$ to ${p10b_v0['pct_mean']:+.2f}\\%$ (Table S4) |
| BCN 1,875 static ($n=100$, 0%) | Events ($100$) | Soft hold ${bcn0_sw_alw['pct_mean']:+.2f}\\%$ ($[-8.59, -3.96]\\%$) | Ref. $\\{{1\\}}$ ${bcn0_sw_ref['pct_mean']:+.2f}\\%$ (spans 0) | — | 2-lane $-10.24\\%$, 3-lane $-8.75\\%$, 4-lane $-2.88\\%$; no-hold $+7.3\\%$ to $+13.0\\%$ |
| BCN 1,875 continuous shifts (0%) | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | Ex-ante $-14.52\\%$; $\\mathsf{{P}}$ $-6.61\\%$; $\\mathsf{{G}}$ ${b1_pct_fx:+.2f}\\%$ | $\\mathsf{{P}}-\\mathsf{{C}}$ $+13.96$; $\\mathsf{{G}}-\\mathsf{{P}}$ ${b1_gp['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{C}}$ ${b1_gc['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{A}}$ ${b1_ga['mean']:+.2f}$ | 37/44 pre-70 s ($+7.37$); $Q_0+Q_1>1$ locks $\\mathsf{{G}}-\\mathsf{{B}}=0$; 43/44 offset shift |
| BCN unseen 0% + noisy sensor (OOS) | Histories ($20$) | ${o0_alw_pct:+.2f}\\%$ | $\\mathsf{{G}}$ ${o0_g_pct:+.2f}\\%$; $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$ ${o0_n_pct:+.2f}\\%$ | $\\mathsf{{G}}-\\mathsf{{P}}$ ${o0_gp['mean']:+.2f}$; $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}-\\mathsf{{P}}$ ${o0_np['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{C}}$ ${o0_gc['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{A}}$ ${o0_ga['mean']:+.2f}$ | Frozen 0% model; 33 cancelled (28 noisy, 0 elig. neg.); $\\mathsf{{G}}-\\mathsf{{F}}$ upstream $+3.70$ |
| BCN unseen diversion (OOS) | Histories ($20$) | ${o20_alw_pct:+.2f}\\%$ | $\\mathsf{{G}}$ ${o20_g_pct:+.2f}\\%$ | $\\mathsf{{P}}-\\mathsf{{C}}$ ${o20_pc['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{P}}$ ${o20_gp['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{C}}$ ${o20_gc['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{A}}$ ${o20_ga['mean']:+.2f}$ | 20% window-elig. (5.53% shift) Rosselló bypass; 34 cancelled; $\\mathsf{{G}}-\\mathsf{{F}}$ bypass $+1.21$ |
| SLC 0% static replay | Events ($200$, 1 path) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | $\\mathsf{{A}}-$Ref. $-3.25$ (spans 0; $P_W=0.004$) | Fixed-hold $\\mathrm{{NB}}_A$ flips ($+5.31 \\to -29.54$); static IPW cov. $90.1\\%$ |
| SLC 0% continuous shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | Ex-ante ${s0_ex_pct_hp:+.2f}\\%$; $\\mathsf{{P}}$ $-15.01\\%$; $\\mathsf{{G}}$ ${s0_pct_fx:+.2f}\\%$ | $\\mathsf{{P}}-\\mathsf{{C}}$ $+48.52$ (spans 0); $\\mathsf{{G}}-\\mathsf{{P}}$ ${s0_gp['mean']:+.2f}$ ($P_W={fmt_p_inline(s0_gp['wilcoxon_p'])}$) | 5/5 max-$\\lvert t \\rvert$ vs 3/5 Bonf. ($\\mathsf{{G}}-\\mathsf{{F}}$); sparse 2/20 nz; online cov. 68.2% |
| SLC 20% continuous shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | Ex-ante $+6.85\\%$; $\\mathsf{{P}}$ $+2.69\\%$; $\\mathsf{{G}}$ ${s2_pct_fx:+.2f}\\%$ | $\\mathsf{{P}}-\\mathsf{{C}}$ $-54.49$ (spans 0); $\\mathsf{{G}}-\\mathsf{{P}}$ ${s2_gp['mean']:+.2f}$; $\\mathsf{{A}}-$Ex. $-180.86$ | 0/6 sim. $<0$; skewed $c_{{\\mathrm{{cal}}}}$ ($+23.79$ vs $+0.67$); 0/20 nz (7/8 lag-sat.) |

## Discussion

### Why avoidable probing costs arise and how cities should weigh them

Traffic-control and transition studies [@liu2011_spillback; @noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter; @huang2016_dualcontrol; @heydecker2004_feedback; @cohen2007_transition; @qin2012_preemption] rarely separate *when* spillback becomes knowable from *when and where* drivers pay to observe it—bridging selective-label, semi-bandit and switchback theory [@lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @yang2026_semibandit_conformal; @bojinov2023_switchback; @jia2023_clustered_switchback; @hu2022_switchback_mixing; @wen2025_switchback_carryover]. Withholding upstream protection to observe an event already visible before enablement shifts hidden delay onto cross-streets and later commuters.

Our results also counsel realism about probing. Always metering beat gating in 60/60 Barcelona histories, with shifting to censored alerting ($\\mathsf{{C}}-\\mathsf{{A}}$) explaining 87%–92% of $\\mathsf{{G}}-\\mathsf{{A}}$. Selective alerting thus fits regimes with steep false-alarm costs (Fig. 3d; Table S5). Where agencies probe, cancelling confirmed probes across Barcelona's three samples recovered 61.6%–77.7% of probing overhead (50.8% noisy), threshold redundancy ($Q_0+Q_1>1$) insulated alerts from positive feedback, and aggregate gains still masked adverse upstream ($+3.70$) and bypass ($+1.21$ veh-h/shift) burdens.

### Practical deployment requirements and four-step audit

Pre-actuation gating requires four checks (Fig. 1c). First, monitor through-lanes until enablement using cameras, radar or connected vehicles rather than 6-m loops (Fig. 3a), separating sensor lag from activation delay. Second, separate all-off, fixed-holdout ($\\pi_0$) and live continuation ($\\pi_{{>i}}^{{\\mathrm{{online}}}}$) targets before judging calibration [@vangeloven2020_predictimand; @murphy2003_dtr]. Third, audit post-cutoff departures alongside offset recovery—active resynchronization limits drift at transition-cycle cost [@cohen2007_transition; @qin2012_preemption]. Fourth, benchmark every approach symmetrically against strong baselines [@arora2026_nc]. Without corridor sensing and storage headroom, favor established controls over holdouts.

### Evidence scope

Our five archives test propagation, detector grain and retrospective forecasting rather than closed-loop probe cancellation. California uses 5-min loops, retrospective tie-breaking and a 10–470 min window; Lankershim infers release; UDOT tracks occupancy proxies; Paris uses 1-h bins; and Austin ($n = 50$) is inconclusive. Unlike field trials [@arora2026_nc; @han2024_field_spillover], policy contrasts are SUMO [@sumo2018] counterfactuals assuming $t_0+60$ s dispatch, $t_0+70$ s enablement and 1-s unmetered labels, omitting pedestrians, transit and unmodeled rerouting (10 summed colliding-vehicle steps in static runs; zero in continuous and unseen shifts; Table S11). Replication keeps one Barcelona geometry under scaled four-lane demand (daily-to-hourly factor $K = 0.070$), synthetic cross-streets and a frozen 0% model.

## Methods

### Two-front kinematic bounds and algebraic verification

We model traffic on a homogeneous link with a triangular fundamental diagram. Its parameters are free-flow speed $v_f$, backward release speed $w > s > 0$, jam density $k_b$, critical density $k_c$ and link capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$. Under a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) lasting $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$, vehicle conservation gives shockwave speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. The reopening wave overtakes the queue tail at maximum reach $x^* = w(x_0 + s\\Delta)/(w - s)$. Define reach ratio $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. Strictly post-reopening contact lasts $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ if and only if $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ yields $x^* < L$). Across an idealized intervening signal with green share $\\gamma \\in (0, 1)$, the constructed mean-service secant speed obeys $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$. When inflow scales with green share ($q_{{\\mathrm{{in}}}} = \\phi_{{\\mathrm{{in}}}} \\gamma q_{{\\mathrm{{cap}}}}$ for utilization $\\phi_{{\\mathrm{{in}}}} \\in (0,1)$ and $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$.

Thirty finite integer- and rational-scaled algebraic identities supporting these bounds and weighting rules were mechanically verified in Lean 4 using only standard foundational axioms (Table S1). Specifically, Proposition 30 verifies the three denominator-cleared weighting equalities behind single-step conditional IPW unbiasedness. Assume exact sensing, a fixed continuation policy, one pre-clipping update and conditional independence $U_i \\perp \\Delta_i(0) \\mid (\\mathcal{{F}}_i, D_i)$—meaning random probe draw $U_i$ is independent of potential unmetered quantile update $\\Delta_i(0)$ given pre-draw history $\\mathcal{{F}}_i$ and pre-actuation status $D_i \\in \\{{0, 1\\}}$. Under these conditions, setting $\\omega_i = 1$ on non-alerts and pre-70 s hits preserves conditional unbiasedness.

### Empirical archives and measurement definitions

**NGSIM trajectories.** Raw 0.1-s vehicle trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min sessions, filtered to straight-through movements with link-transition midpoints rounded to 0.01 m and bridged across intra-intersection links. Slow vehicles (speed $v \\le 1.5$ m s$^{{-1}}$, front bumper $\\ge -3$ m) were chained upstream from the lead vehicle within 45 m of the stop line across $\\le 15$-m gaps. Cycles were retained when the maximum queue tail across the six frames from $-0.5$ s through release reached $\\ge 10$ m, defining growth as post-release peak minus full pre-release maximum. Peachtree ($n = 148$ union) aligned to official FHWA logs with outward bounds on 542 ambiguous-length entities. At a 25-m inward threshold, 2/147 Peachtree and 2/201 Lankershim cycles crossed, though differing clocks preclude simulator calibration. An Intersection 5 northbound 12:45–13:00 phase-mapping diagnostic confirmed 90 green/yellow and 100 red moving lane-frames out of 190 total across 84 distinct vehicles (25 red-crossing; frame median 8.9 s, IQR 7.1–11.8 s; Table S3). Lankershim ($n = 246$; 226 at-risk at the official boundary) inferred release from stop-to-move transitions. Virtual 6-m midpoint loops evaluated a 25% occupancy rule over 0.1–300 s bins on same-trajectory cells (10-s alarm PPV: 16.34% Peachtree, 23.95% Lankershim).

**UDOT Signal 7181.** May 2018 logs [@smaglik2007; @samandar2023] provided 5,471 weekday evening cycles with zero preemptions, treating single-channel upstream flows as arrival-rate proxies alongside nominal 2-lane northbound and 3-lane southbound capacities. Advance-detector screening clipped pre-red 180-s inflow to $[0.02, 0.45\\,n_{{\\mathrm{{lanes}}}}]$ veh s$^{{-1}}$ (where $n_{{\\mathrm{{lanes}}}}$ is lane count) and required maximum pre-red 5-s occupancy $< 0.45$. Detection searched $[t_{{\\mathrm{{red}}}}, \\min(t_{{\\mathrm{{next\\,red}}}}, t_{{\\mathrm{{green}}}} + \\min(\\mathrm{{round}}(\\text{{red dur.}}), 60)))$ for the first 5-s occupancy $\\ge 0.60$, flagging post-green activations via positive lag. Regimes were binned by wave index $R = \\Phi / (1 - s/w) \\ge 1$, which is algebraically equivalent to $\\Psi \\ge 1$ rather than empirical validation. Under a two-lane southbound sensitivity (691 wedge cycles), advance hits lifted by $+2.67$ pp overall ($P = 0.067$) and $+0.75$ pp post-green ($P = 0.409$). Five conservation models ($v_f = 17.88$ m s$^{{-1}}$, $w = 4.5$ m s$^{{-1}}$, $k_b = 1/7.0$ veh m$^{{-1}}$, Courant–Friedrichs–Lewy number $\\mathrm{{CFL}} \\le 0.618$) received identical CTM-admitted inflow across 18 approach-days. Synchronizing Newell-type LTM sending and inventory clocks removes a one-step lag across three analytical checks and May 2018 benchmarks, while whole-link proxies against the 10-s stop-line target tie closely ({ud_cnf_f['Newell_LTM']['rmse_link_daymean']:.4f} LTM vs {ud_cnf_f['Godunov_CTM']['rmse_link_daymean']:.4f} CTM; Table S3).

**Municipal archives.** California 5-min freeway records [@gou2025_traffident] spanned five months (May 2023 training, Oct 2023 calibration, May/Oct/Nov 2024 evaluation), comprising 72,348 mother incidents and 67,249 matched pairs in Fig. 2. Across those pairs, broad shadows reach 1.68–1.98×, and 35.7% of incidents versus 34.4% of controls lie in $\\Phi \\in [3, 100)$. November 2024 forecasting screened 14,333 candidates (364 pre-issue exclusions) into 13,969 forecasts with 13,940 observed outcomes, 1,248 positives (8.95%) and $M = 29$ censored cases. Live 5-min AUROC (0.7484) sits alongside pre-flow (0.6143), catalog type (0.7583), hindsight duration (0.7842) and severity (0.8516); unstratified delayed empty sets were 3.24% issued (3.23% observable), Mondrian $\\{{0,1\\}}$ held 619 static and 657 delayed positives, and $\\alpha = 0.05$ yielded 315 vs 316 hits. Starts were floored and durations rounded to 5-min bins ($\\Delta \\in [10, 240]$ min), merged via 2-mi/15-min union-find clustering using archive-derived end times and tie-broken retrospectively by longest duration. Records required three valid drop-free pre-incident slots, mapped to the second upstream station and paired to $\\pm 7/14$-d controls excluding incidents within 3 mi. Ex-post propagation evaluates hits over $[t_0, t_0 + 2\\Delta)$ with $\\ge 75\\%$ validity over $[t_0, t_c + \\max(60\\,\\mathrm{{min}}, \\Delta))$ (Table S2). Online features encode all-missing windows as 0.0 without a missingness mask. Over variable $[t_0 + 10, t_0 + 2\\Delta)$ (10–470 min), first hit confirms $Y = 1$ at slot end, whereas $Y = 0$ confirms at $t_0 + 2\\Delta$ with $\\ge 75\\%$ valid coverage ($M = 37, 44, 29$ censored across evaluation months). Paris 1-h records ($n = 149$ pairs, 62 day clusters; during-closure congestion 48/149 vs 14/149; un-hit post-closure risk sets 9/101 vs 22/135) compared equal-length during-closure and at-or-after-end windows via exact McNemar tests. Austin 15-min Bluetooth segments ($n = 50$ pairs; 6 vs 7 discordances) evaluated average-speed drops. Barcelona 2024 two-lane weekday gauges (12-month station average 26,784.5 veh day$^{{-1}}$) were scaled by daily-to-hourly factor $K = 0.070$ onto 4 lanes (1,874.9 veh h$^{{-1}}$) with synthetic cross-streets (15% turns on turn-configured sources).

### Conformal calibration, threshold redundancy and counterfactual protocol

**California replay and static corridor benchmarks.** On California ($n = 13{{,}}969$ Nov forecasts; $M = 29$ censored), rank-swap sweeping computes exact $2^M$ AUROC bounds. Holding issued sets fixed across all $2^{{29}}$ completions yields marginal singleton $\\{{1\\}}$ recall bounds ({cb_st['sharp_lower_recall_pct']:.2f}%–{cb_st['sharp_upper_recall_pct']:.2f}% static vs {cb_dl['sharp_lower_recall_pct']:.2f}%–{cb_dl['sharp_upper_recall_pct']:.2f}% delayed). It also yields conservative outer same-completion recall differences $((502 + n_{{\\mathrm{{st}}}}) - (461 + n_{{\\mathrm{{dl}}}}))/(1248 + m)$ across missing positives $m \\le 29$, missing positives inside static or delayed $\\{{1\\}}$ alarms ($n_{{\\mathrm{{st}}}}, n_{{\\mathrm{{dl}}}}$) and feasible overlap $r \\in \\{{0, 1, 2, 3\\}}$ (excluding sampling variance and alternative feedback paths; Table S2). Illustratively at $n = 100$ and $\\alpha = 0.10$, static split-conformal uses rank 92 whereas delayed adaptive conformal inference ($\\eta = 0.01$, no probing) uses rank 91 (actual class pools and class-$y$ adaptive levels $\\alpha_{{t,y}}$ vary, with $\\alpha_{{t,1}}$ reaching 0.048). On Salt Lake City single-event replays (40 cells, 960 runs; Table S5), 2/20 incident-free cells never break even, while 20 short-blockage cells (120–180 s) include 8 lower-threshold cells (0.81%–6.72% plus 80.34%) and 2 inverted cells ($p < 39.03\\%$, $p < 0.17\\%$). In moderate-demand corridor benchmarks (Table S4), Barcelona 1,350 veh h$^{{-1}}$ Grégoire adds $+9.59\\%$ to $+10.21\\%$ and soft hold adds $+6.64\\%$ (0%) or $+0.93\\%$ (20%; fixed $+0.74\\%$). Salt Lake City Fig. 4b symmetric soft hold adds $+13.95\\%$ ($n = 30$), while directional pressure shifts delay by $+49.53\\%$ (Varaiya) and $-5.30\\%$ (Grégoire; 20% fixed $-38.62\\%$). Connected-chain AUROCs reach {ca_slc['cal_auroc']:.4f} (Salt Lake City) and {ca_bcn['cal_auroc']:.4f} (Barcelona), with legal through-lane 1-s counts {slc_ct['y_v15_strict_through_ext_25m']}, {bcn_ct['y_v15_strict_through_ext_25m']} and {par_ct['y_v15_strict_through_ext_25m']}/200. Adding junction internal links alters 5-s counts (Salt Lake City 60 to 59, Paris 199 to 194), and the separate 720-run local-contact sensing benchmark reaches full-link 5-s AUROC {slc_full_s5:.4f} (Table S6).

**Online conformal updating and threshold redundancy.** In SUMO continuous shifts (step size $\\eta = 0.04$, clipped to $[0.001, 0.999]$), class error budgets $(\\alpha_{{t,0}}, \\alpha_{{t,1}})$ and the delayed feedback queue initialize once per 4-shift history and persist across shifts while road traffic resets per shift. Let $n_y$ be the class-$y$ calibration count with sorted nonconformity scores ($\\hat{{p}}$ for true negatives $y = 0$; $1 - \\hat{{p}}$ for true positives $y = 1$). Quantile $Q_y$ takes augmented rank $k = \\lceil(n_y + 1)(1 - \\alpha_{{t,y}})\\rceil$ (returning $1.0$ if $k > n_y$; Algorithm S2). At label maturation, the issued prediction set $\\hat{{\\mathcal{{C}}}}_i$ updates $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\eta \\omega_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{\\mathcal{{C}}}}_i]))$, where $\\mathbf{{1}}[\\cdot]$ is the indicator function. A singleton alert fires iff $\\hat{{\\mathcal{{C}}}}_i = \\{{1\\}}$ ($\\hat{{p}}_i > Q_0$ and $\\hat{{p}}_i \\ge 1 - Q_1$). Whenever $Q_0 + Q_1 \\ge 1$, the inequality $1 - Q_1 \\le Q_0$ makes the negative-class bar $Q_0$ alone govern alerting. Over 16 shift decisions (at most 15 prior updates), $\\alpha_{{t,0}} \\le 0.160$ and worst-case weight-5 $\\alpha_{{t,1}} \\le 0.400$ guarantee $Q_0 + Q_1 - 1 \\ge +0.047270$ in Barcelona. Enumerating negative updates across the sampled Salt Lake City probe schedules ($\\le 6$ of first 15 draws $< 0.20$) guarantees $Q_0 + Q_1 - 1 \\ge +0.014329$ (Section 1 of Supplementary Information). Positive feedback still nudged prediction-set coverage (291/314 vs 292/314 original; 291/314 vs 289/314 unseen 0%) while physical actions stayed identical. Thus $\\mathsf{{B}}-\\mathsf{{P}} = \\mathsf{{G}}-\\mathsf{{P}}$ isolates holdout cancellation cleanly (including downstream alert shifts: 195 vs 198 in unseen 0%; 207 $\\{{1\\}}$, 90 $\\{{0,1\\}}$ and 23 $\\{{0\\}}$ sets in Barcelona $\\mathsf{{C}}$).

**Policy arms and ex-ante cost calibration.** Baseline and updating arms comprise fixed timing ($\\mathsf{{F}}$), always metering ($\\mathsf{{A}}$), censored updating ($\\mathsf{{C}}$) and unconditional probing ($\\mathsf{{P}}$, $p_{{\\mathrm{{probe}}}} = 0.20$, $\\omega_i = 5$) [@horvitz1952]. Pre-actuation arms add cancel-only ($\\mathsf{{B}}$, cancelling pre-70 s holdouts under $\\mathsf{{P}}$'s feedback) and pre-actuation-gated ($\\mathsf{{G}}$, cancelling pre-70 s holdouts and logging $y = 1$ at $\\omega_i = 1$). They also include sensing without probing ($\\mathsf{{S}}$, logging pre-70 s hits at $\\omega_i = 1$) and noisy-sensor gating ($\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$, 5-s lag, 10% FN, 2% FP; Algorithm S2). For ex-ante expected-net-benefit baselines, mean false-alarm cost $c_{{\\mathrm{{cal}}}}$ is estimated separately on calibration negatives (59 at 0% bypass vs 62 at 20% bypass in Salt Lake City). Under 20% bypass, extreme false-alarm outliers lift mean $c_{{\\mathrm{{cal}}}}$ from $+1.09$ to $+23.79$ (median $+0.67$; threshold 0.020 to 0.404) alongside reusing the 0% model ({sh_flp}/100 label flips; Table S7).

**Secondary closed-loop diagnostics.** Complete stratified counts appear in Tables S8–S10. In Barcelona 0%, full-policy $\\mathsf{{P}}-\\mathsf{{C}}$ downstream cross-street delay is $+0.0004$ veh-h/shift (single-probe full-shift $+0.0012$), upstream later-departing cohort delay is $+1.33$ (spanning zero), terminal slot-4 post-minus-in is $+0.64$ ($P_W = 0.160$) and unresolved later-departing delay is $+2.75$. Under gating, Barcelona 0% saves $-4.25$ on the critical cross-street and $-3.98$ on the arterial (21.4% of $\\mathsf{{P}}-\\mathsf{{A}} = +50.76$; always metering saves $-93.16$ or $-14.52\\%$ vs fixed), with 4/36 initially lag-constrained cancellations and 18/20 nonzero shift green deltas. In Salt Lake City 0%, the two nonzero gated histories save $-426.17$ and $-161.91$ veh-h/shift (95% CI $[-76.27, +17.46]$; $\\mathsf{{A}}-$Ex-ante $-8.68$; $\\mathsf{{A}}$/ex-ante 3/5 max-$|t|$); in Salt Lake City 20%, all 8 early probes crossed at $+1$ s with exact $0.000$ veh-h delay. On unseen Barcelona 0%, $\\mathsf{{P}}-\\mathsf{{C}} = +17.37$, $\\mathsf{{G}}-\\mathsf{{C}}$ spans $[+1.70, +11.64]$ ($P_W = 0.0078$), $\\mathsf{{C}}-\\mathsf{{A}}$ accounts for 87.4% of $\\mathsf{{G}}-\\mathsf{{A}}$ and $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}-\\mathsf{{G}} = +1.88$. On unseen diversion, $\\mathsf{{P}}-\\mathsf{{C}} = +9.70$ and $\\mathsf{{G}}-\\mathsf{{C}}$ has $P_W = 0.0547$. Across all 60 Barcelona histories, $\\mathsf{{G}}$ beat $\\mathsf{{P}}$ 47/60 (10 ties, 3 losses) and beat $\\mathsf{{C}}$ 6/60 (35 ties, 19 losses).

**Simulation suites, counterfactual continuation and pre-registration.** Primary core SUMO suites total {tot_runs:,} runs, with counterfactual replays and unseen rollouts tabulated separately in Table S11. The replication protocol and frozen model specifications were pre-registered and cryptographically hashed on 19 December 2026 before running the 40 unseen histories (manifests archived in the repository; checksums certify file contents rather than independently proving dispatch chronology). The primary endpoint $y_{{\\mathrm{{chain}},25}}$ fires on the first 1-s hit of a downstream-seeded slow-vehicle chain ($v \\le 1.5$ m s$^{{-1}}$, $\\le 25$-m stop-line seed, $\\le 15$-m gaps to $\\le 25$ m of upstream entry) during $(t_0+60, \\min(T_{{\\mathrm{{end}}}}-1, t_0+1200)]$ s, where $T_{{\\mathrm{{end}}}}$ is shift end. Five-second sustained contact serves as sensitivity and calibration fallback (Algorithm S1). Continuous-shift suites ran 20 independent 4-shift histories per stratum (shift horizon $H = 5{{,}}400$ s, departures through 5,340 s). Four non-overlapping blockages ($\\Delta \\in [60, 480]$ s) occur around $600 + 900j \\pm 30$ s for slot index $j \\in \\{{0, 1, 2, 3\\}}$ (full 20-feature logistic specification and demand parameters in Section 1 of Supplementary Information).

Counterfactual coverage evaluates three distinct unmetered targets given pre-incident traffic and controller history $\\mathcal{{H}}_i$: external all-off $Y_i(\\bar{{0}})$, fixed-holdout $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ and live continuation $Y_i(\\mathcal{{H}}_i, 0; \\pi_{{>i}}^{{\\mathrm{{online}}}})$ (at most 236/960 unresolved metered targets across original shifts). Branch replays reuse already-resolved labels or identical suffixes and stop upon a monotone 1-s hit (Algorithm S2; Table S9a). Verification confirms exact action and delay parity across 60 probing and 3 censored reference histories, plus five-decimal logged-score parity on live continuation branches (fixed-holdout branches replay fixed action vectors; earlier Table S7 replays ran to horizon). Pre-registered within-corridor replication evaluated 20 unseen Barcelona 0%-bypass histories (including $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$, with win/tie/loss counts 0/12/8 for $\\mathsf{{G}}-\\mathsf{{C}}$ and 0/16/4 for $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}-\\mathsf{{G}}$, covering all five negatives). A paired 20-history replication diverted 20% of disruption-window arterial departures (5.53% of shift affected-arterial departures) onto Carrer de Rosselló using the frozen 0% model (Tables S10a–b).

Common-definition cumulative shift delay $J(h; a)$ (in vehicle-hours) sums over every vehicle $i$ scheduled to depart before clock $h$ ($t_{{\\mathrm{{dep}}, i}} < h$, including still-unentered vehicles). For each trip with arrival time $t_{{\\mathrm{{arr}}, i}}(a)$ under action sequence $a$ and free-flow time $T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}}$, it subtracts free-flow travel time capped at elapsed time $h - t_{{\\mathrm{{dep}}, i}}$ (so trips still within free-flow progress accrue zero delay):

$$J(h; a) = \\frac{{1}}{{3600}} \\sum_{{i : t_{{\\mathrm{{dep}}, i}} < h}} \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}(a), h) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, h - t_{{\\mathrm{{dep}}, i}}\\right)\\right).$$

This definition conserves delay identically across windows and approaches (maximum within-replay rounded-cell discrepancy $2.9 \\times 10^{{-8}}$ veh-h; cross-archive mean discrepancy $6.25 \\times 10^{{-10}}$ veh-h; identical-prefix 24/37 early-hit subset $+7.31$ veh-h/shift; Tables S8a–b). Non-arrived arterial trips in the later-departing cohort split into mutually exclusive counts ($+{mex_post['unentered']}$ unentered and $+{mex_post['entered_unfinished']}$ entered-unfinished, total $+958$). One-second green starts are logged modulo signal cycle $T_{{\\mathrm{{cyc}}}} = 90$ s (43/1 concordance with nonzero delay; medians 19 s first cycle, 10 s cross-cycle median and 13 s final cycle; Table S8b).

### Microscopic control, statistical inference and 40-city OSM context

All SUMO [@sumo2018] runs used decoupled paired departures (`time-to-teleport = -1`), capping blocked lanes to $0.001\\,\\mathrm{{m\\,s^{{-1}}}}$ over $[t_0, t_0 + \\Delta)$. Signed Varaiya [@varaiya2013] and capacity-aware Grégoire [@gregoire2015] pressure controls include Paris's Rue Danton turn (25/25 configured cross-street route-approach pairs; Table S4). State-based recovery detection uses a 10-s lagged buffer and 30-s minimum lock, exiting at safety timeout $t_0 + 660$ s if recovery is unmet. Otherwise it exits after 15 consecutive seconds with 20-s trailing mean speed $\\ge 0.50\\,v_f$, 20-s trailing normalized density (fractional occupancy) $\\rho \\le 0.25$ and lagged halted vehicles $\\le 2$. Recovery transitions into a post-recovery hold (60 s Salt Lake City, 28 s Barcelona) governed by 1-s ramp-down factor $h_d = \\mathrm{{clip}}((0.65 - \\rho_{{\\mathrm{{up}}}}^{{\\mathrm{{lag}}}})/0.40, 0, 1)$, ramping linearly from 1 at 0.25 occupancy to 0 at 0.65. During hold, $h_d$ is attenuated by $0.35\\times$ whenever critical occupancy falls below 0.22 before testing $h_d > 0.02$. Nominal splits then resume without active offset resynchronization (Section 1 of Supplementary Information).

Statistical inference applies a deterministic two-sided Wilcoxon rule (reported as — when nonzero sample count $n_{{\\mathrm{{nz}}}} = 0$, exact enumeration when $1 \\le n_{{\\mathrm{{nz}}}} \\le 50$ without ties, and asymptotic normal with exact-decimal midrank tie correction otherwise). Uncertainty for surcharge-recovery ratios uses paired Fieller 95% CIs (which can exceed 100% due to denominator variance in $\\mathsf{{P}}-\\mathsf{{C}}$). Multi-approach tests apply full-class Holm–Bonferroni adjustments alongside both Bonferroni and max-$|t|$ bootstrap simultaneous 95% CIs (identified explicitly whenever reported). Finally, the 40-city OpenStreetMap audit ($4 \\times 4$ km local projection, ramps excluded) enforces `oneway` legality and degree-2 simplification before computing weakly connected components [@boeing2025].

## Data availability

Public empirical archives are available at USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796; https://github.com/XAITraffic/XTraffic; https://www.kaggle.com/datasets/gpxlcj/xtraffic/) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`), City of Austin Open Data (`data.austintexas.gov`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`) and OpenStreetMap via Overpass API. Accompanying Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig6.csv`, `Source_Data_FigS1_osm40.csv` and `Source_Data_Dictionary.csv`) include the 0.5-s exported Peachtree peak trace from 0.1-s trajectories, per-city one-way shares across all 40 OSM cores, and complete 20-history paired shift-mean vectors for all closed-loop, cancel-only and unseen out-of-sample arms (with ex-ante outcomes exported as shift-mean summaries). Compact frozen summaries, Natural Earth 1:110 million land geometry and the bibliography registry regenerate all manuscripts, tables and figures offline; reproducing upstream microscopic rollouts requires the public inputs and Eclipse SUMO 1.25.0.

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
    print(f"Wrote {OUT_MD} ({len(ordered)}/{len(bib_entries)} sequential citations).")

    m_title = re.match(r"^#\s+(.+)$", final_md, flags=re.M)
    m_abs = re.search(r"^##\s+Abstract\s*$", final_md, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", final_md, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", final_md, flags=re.M)
    after_abs = final_md[m_abs.end():m_meth.start()].strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", after_abs) if p.strip()]
    abs_wc = word_count(paras[0])
    abs_ws = len(paras[0].split())
    body_paras = [p for p in paras[1:] if not p.startswith(("![Fig", "**Fig", "| ", "**Table "))]
    prose_txt = "\n\n".join(body_paras)
    prose_wc = word_count(prose_txt)
    raw_ws_wc = raw_whitespace_wc(prose_txt)
    tot_wc = word_count("\n\n".join(paras[1:]))
    meth_wc = word_count(final_md[m_meth.end():m_da.start()])
    intro_txt = final_md[m_abs.end():final_md.index("## Results")].strip()
    intro_wc = word_count("\n\n".join(p for p in re.split(r"\n\s*\n", intro_txt)[1:] if not p.startswith(("![Fig", "**Fig", "| ", "**Table "))))
    disc_wc = word_count(final_md[final_md.index("## Discussion"):m_meth.start()])
    t_str = m_title.group(1).strip()
    print(f"Title ({len(t_str)} ch, punct={bool(re.search(r'[,;:.!?—–()\\[\\]]', t_str))}): {t_str}")
    print(f"Abstract={abs_wc} w (ws={abs_ws}, <=150) | Intro={intro_wc} w | Discussion={disc_wc} w")
    print(f"MainProse={prose_wc} w (<=3500) | RawWhitespaceProse={raw_ws_wc} w (<=3550) | MainInclCapsTables={tot_wc} w | Methods={meth_wc} w (<=3000)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
