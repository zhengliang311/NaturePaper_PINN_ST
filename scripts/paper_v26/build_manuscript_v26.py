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

Adaptive signal controllers meter upstream intersections to block urban queue spillback, yet learning only from unmetered episodes creates selective censoring. To observe unmetered outcomes, controllers may temporarily withhold protection (probe). Combining kinematic bounds, five municipal archives and paired corridor counterfactuals, we show that unconditional 20% probing in a simulated Barcelona corridor adds $+13.96$ vehicle-hours per 90-minute shift over censored updating. Thirty-seven of 44 probes already crossed the spillback threshold before metering could activate, while single-probe counterfactuals placed $+9.86$ vehicle-hours beyond observation—including $+7.00$ on later departures ($+4.25$ from already-resolved probes) alongside persistent signal-offset drift. Cancelling confirmed probes reduced delay by 10.84 vehicle-hours per shift, with replicated savings of 6.49 to 10.70 across unseen Barcelona histories, diversion and noisy sensing, yet always metering still incurred less delay in all 60 Barcelona histories. Responses were sparse in Salt Lake City, where upstream storage frequently constrained metering.

Drivers departing after a traffic monitor stops watching can still pay the delay of an earlier signal decision. Across dense cities, adaptive controllers meter upstream inflow to prevent localized blockages from causing queue spillback onto cross-streets. Updating predictors only from unmetered episodes creates selective censoring, prompting controllers to withhold metering (probe) to observe unmetered outcomes. Yet on signalized arterials, three clocks misalign: queues cross thresholds before metering activates, observation closes before congestion clears, and residual queues alongside shifted signal offsets continue imposing delay afterward (Fig. 1a).

Three literatures illuminate parts of this dilemma without quantifying its urban burden: traffic-flow studies diagnose spillover [@geroliminis2011_spillover; @wu2010_oversaturated], design metering and pressure controls [@liu2011_spillback; @noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter] and document transition penalties [@cohen2007_transition; @qin2012_preemption]; dual-control and causal-prediction studies formalize selective labels [@huang2016_dualcontrol; @heydecker2004_feedback; @lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @vangeloven2020_predictimand]; and experimentation theory characterizes switchback carryover [@bojinov2023_switchback; @hu2022_switchback_mixing; @wen2025_switchback_carryover]. Three operational questions remain: how much probing delay stems from spillbacks observable before control acts, who pays after monitoring ends, and what delay cancelling confirmed probes removes—against every comparator—under unseen traffic, diversion and noisy sensors.

We integrate kinematic bounds, five municipal archives and paired microscopic counterfactuals across four stages (Fig. 1b; Table S1), including pre-registered cancel-only runs and 40 unseen Barcelona histories. Cancelling pre-actuation probes removes most probing overhead across unseen traffic, window-eligible diversion and noisy sensing—while threshold redundancy locks alerts against positive feedback—yet always metering still wins in all 60 Barcelona histories, aggregate savings mask adverse cross-street and diverted burdens, and Salt Lake City responses stay sparse alongside frequent storage constraints (Fig. 1c).

![Fig1](figures_v26/Fig1.pdf)
**Figure 1 | Urban queue-spillback probing dilemma, multi-scale research design and headroom versus sparse-response synthesis.** **a**, Signalized arterial under localized supply loss showing how propagation kinematics (**Q1**), pre-actuation observability (**Q2**) and upstream metering (**Q3**) separate three clocks: observation ($t_0+60$ to $t_0+1{{,}}200$ s), possible actuation ($t_0+70$ to $t_0+660$ s plus hold; 37/44 Barcelona probes already hit by $+70$ s) and full-shift delay accrual ($5{{,}}400$ s: $+13.96$ veh-h/shift; post-cutoff $+9.86$; later departures $+7.00$; 43/44 persistent offset shift). **b**, Four-stage architecture integrating kinematic bounds (30 Lean 4 algebraic checks), five observational field archives (PT, Peachtree; LK, Lankershim; plus 40-city OpenStreetMap context), three mapped corridors and pre-registered within-corridor replication, with explicit scope boundaries. **c**, Headroom versus sparse-response synthesis: in Barcelona, cancelling pre-actuation probes recovers 61.6%–77.7% of probing surcharge under exact sensing and 50.8% under noisy sensing (with $\\mathsf{{G}}-\\mathsf{{B}}=0.00$ forced by threshold redundancy $Q_0+Q_1>1$), while trailing always metering across all 60 histories ($\\mathsf{{G}}-\\mathsf{{A}}=+31.12$ to $+52.99$, with policy shift $\\mathsf{{C}}-\\mathsf{{A}}$ accounting for 87%–92%); in Salt Lake City, frequent storage constraints coincided with sparse responses (2/20 nonzero at 0%, 0/20 at 20%), motivating a four-step agency evaluation rule.

## Results

### Propagation kinematics and five empirical archives

To test whether queues outlast blockages and signal phases—the precondition for post-window probing costs—we combine two-front kinematics with five municipal archives. Under kinematic-wave flow [@lighthill1955; @richards1956; @newell1993; @liu2009; @wu2011; @han2015] with a triangular fundamental diagram and complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ from initial queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 2a), inflow grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$ until reopening at $t_c = t_0 + \\Delta$ emits a release wave ($w > s$) overtaking the tail at

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

With reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, first upstream contact starts strictly after reopening for $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives grazing). Across an idealized signal with green ratio $\\gamma \\in (0, 1)$, average-service slope $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$; under green-scaled inflow ($q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases in $\\gamma$, whereas partial residual flow ($q_{{\\mathrm{{res}}}} > 0$) can reverse that ordering (Table S1).

Sub-second Next Generation Simulation (NGSIM) trajectories [@ngsim2017] show post-release growth under two clocks (Fig. 2b; Table S3): Peachtree Street (Federal Highway Administration [FHWA] logs, $n = 148$) grows in 35/148 cycles (median $-0.84$ m; 0/148 first boundary crossings); Lankershim Boulevard (stop-to-move release, $n = 246$) grows $\\ge 10$ m in 12 cycles with 0/226 crossings (25-m inward threshold: 2/147 and 2/201; differing clocks preclude simulator calibration). At Utah Department of Transportation (UDOT) Signal 7181 (5,471 weekday evening cycles) [@smaglik2007; @samandar2023], 202/464 advance-detector hits (43.5%; median $+19.0$ s; Fig. 2c) occur post-green (detector timing, not tail arrival). Nominal capacities are subcritical (algebraic $R$/$\\Psi$ equivalence is not empirical validation); a 2-lane southbound sensitivity (691 wedge cycles) yields $+2.67$ pp ($P = 0.067$) overall and $+0.75$ pp ($P = 0.409$) post-green. Under matched inflows (Table S3), May 21–31 stop-zone RMSE drops from 0.657 (4-h) and 0.500 (point-queue) to {ud_cnf_f['Newell_LTM']['rmse_stopzone_daymean']:.3f} for Newell Link Transmission Model (LTM, $-26.2\\%$) and {ud_cnf_f['Godunov_CTM']['rmse_stopzone_daymean']:.3f} for Godunov Cell Transmission Model (CTM, $-31.8\\%$) [@daganzo1994; @daganzo1995; @yperman2007]; link-average occupancy proxies scored against the same 10-s stop-line observations gave similar RMSEs ({ud_cnf_f['Godunov_CTM']['rmse_link_daymean']:.4f} vs {ud_cnf_f['Newell_LTM']['rmse_link_daymean']:.4f} across 18 approach-days).

Across five California months (67,249 matched pairs; 5-min loops) [@gou2025_traffident], upstream speed drops occur 2.39–2.77× above controls (Fig. 2d–e), broad shadows 1.68–1.98× and wedge ratios 1.88–4.67 (35.7% of incidents and 34.4% of controls lie in $\\Phi \\in [3, 100)$). Coarser archives separate grain (Table S2): Paris 1-h loops ($n = 149$ pairs, 62 clusters) raise overall congestion from 24.16% to 38.26% ($P = 0.0025$), leave broad post-end unseparated ($P = 0.74$) and reverse narrow post-closure first-hits from 14.77% to 6.04% ($-8.72$ pp, $P = 0.0192$) alongside during-closure congestion (48/149 vs 14/149; risk sets 9/101 vs 22/135); Austin 15-min Bluetooth ($n = 50$, 6 vs 7 discordances, $P = 1.0$) is inconclusive.

![Fig2](figures_v26/Fig2.pdf)
**Figure 2 | Two-front kinematics and empirical propagation evidence across five field archives.** **a**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and intervening-signal secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$ (Table S1). **b**, Peak Peachtree rear-bumper trace under official FHWA logs (top) and full 148-cycle Peachtree distribution (median $-0.84$ m) with outward bounds plus Lankershim stop-to-move counts (bottom; Table S3). **c**, UDOT Signal 7181 post-green detector share (43.5%; top) and five-model matched-inflow stop-zone RMSE comparing Newell LTM and Godunov CTM (bottom; Table S3). **d**, Cropped five-month California 5-min shadow proxy ($\\Phi \\le 2.2, s/w \\le 0.85$; 35.7% of incidents and 34.4% of controls in $\\Phi \\in [3, 100)$ archived in Source Data; left) and monthly unconditional wedge crude ratios (right). **e**, Grain-separated matched contrasts across California 5-min loops, Paris 1-h narrow first-hit reversal ($-8.72$ pp) and Austin 15-min Bluetooth pairs (Table S2).

### Observation grain, conformal recall bounds and break-even regimes

Because agencies monitor queues via coarse detectors, we test how grain governs precision, conformal recall and break-even regimes. Virtual 6-m loops on NGSIM cells (25% occupancy; Fig. 3a) give 10-s false-positive rates of 10.7% (Peachtree) and 18.4% (Lankershim) with $<1\\%$ false negatives—10-s positive predictive values (PPVs) of 16.34% and 23.95%—while 300-s bins raise washout false negatives to 68.2% and 46.7%.

In California's November 2024 replay (14,333 candidates, 364 pre-issue excluded, 13,969 issued at $t_0 + 10$ min over 10–470 min; 13,940 observed, 1,248 positives [8.95%], $M = 29$ censored), 5-min loops lifted area under the receiver operating characteristic curve (AUROC) from 0.5954 (geometry) and 0.6143 (pre-flow) to 0.7484 (exact $2^M$ bounds $[0.7451, 0.7495]$; Fig. 3b; Table S2), below catalog type (0.7583), hindsight duration (0.7842) and severity (0.8516). Across the $2 \\times 2$ conformal matrix [@vovk2005; @angelopoulos2023; @gibbs2021; @elhalabi2026_preprint; @lei2021_conformal_ite] (Fig. 3c; Table S2), lifting positive coverage from {100*ca_st_uns['positive_coverage']:.2f}% (static) or {100*ca_dl_uns['positive_coverage']:.2f}% (delayed; {ca_b25['delayed_unstrat_empty_rate_all_issued_pct']:.2f}% issued / {ca_b25['delayed_unstrat_empty_rate_observable_pct']:.2f}% observable empty) to ~90% required class stratification: static Mondrian reached {100*ca_st_mon['positive_coverage']:.2f}% ({100*ca_st_mon['singleton_pos_ppv']:.2f}% PPV, {100*ca_st_mon['all_issued_sets']['ambiguous_two_label_rate']:.2f}% abstention) vs delayed Mondrian {100*ca_dl_mon['positive_coverage']:.2f}%. With {ca_rec['static_mondrian']['reconstructed_pos_in_ambiguous_01_int']} and {ca_rec['delayed_mondrian']['reconstructed_pos_in_ambiguous_01_int']} positives in $\\{{0,1\\}}$, observable $\\{{1\\}}$ recall at $\\alpha = 0.10$ was {cb_st['observable_recall_pct']:.2f}% vs {cb_dl['observable_recall_pct']:.2f}% ($\\alpha = 0.05$: 315 vs 316, so delayed updating does not universally cut recall). Fixed issued sets across $2^{{29}}$ completions bound recall to {cb_st['sharp_lower_recall_pct']:.2f}%–{cb_st['sharp_upper_recall_pct']:.2f}% vs {cb_dl['sharp_lower_recall_pct']:.2f}%–{cb_dl['sharp_upper_recall_pct']:.2f}% (outer same-completion difference $+{ca_j25['min_pp']:.2f}$ to $+{ca_j25['max_pp']:.2f}$ pp; Methods).

In Salt Lake City single-event replays, higher precision does not always raise net benefit, and selective triggering reverses pool averages (Fig. 3d; Table S5). Linear $\\mathrm{{NB}}(p) = (g_{{\\mathrm{{TP}}}} + c_{{\\mathrm{{FP}}}})p - c_{{\\mathrm{{FP}}}}$ divides 40 cells (960 runs) into four regimes: 18/20 incident-free cells have lower thresholds (8.95%–53.40%; 2 none); 20 short-blockage cells (120–180 s) split into 10 always positive ($p > 0$), 8 lower-threshold (0.81%–6.72%, 80.34%) and 2 inverted ($g_{{\\mathrm{{TP}}}}, c_{{\\mathrm{{FP}}}} < 0$: $p < 39.03\\%$, $p < 0.17\\%$). Under selective triggering ($n = 200$), $\\mathrm{{NB}}_A = p_A g_A - (1 - p_A) c_A$ reverses 0% fixed-hold pool averages (${ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f}$ vs ${ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$ veh-h/action), while censoring overstates directional soft-hold savings by 33.43 veh-h/action.

![Fig3](figures_v26/Fig3.pdf)
**Figure 3 | Loop thresholding, California retrospective replay and Salt Lake City selection reversal.** **a**, Virtual 6-m loop occupancy false-positive rate versus any-queue washout false-negative rate on NGSIM with 10-s alarm PPVs (top) and UDOT Newell-LTM sub-cycle correlation (bottom). **b**, California fixed-clock ($t_0+10$ min, 10–470 min window) gradient-boosted AUROC with exact $2^M$ missing-label bounds ($M = 37, 44, 29$). **c**, California November 2024 $2 \\times 2$ conformal comparison showing marginal coverage, positive set coverage and singleton $\\{{1\\}}$ alarm recall with fixed-issued-set marginal and outer same-completion 29-missing bounds (top; Table S2) plus daily delayed-Mondrian trace (bottom). **d**, California $\\{{1\\}}$ PPV frontier against 8.95% prevalence (top) and Salt Lake City simulated trigger-conditional $\\mathrm{{NB}}_A$ versus pool averages (bottom; Table S5).

### Corridor geometry, movement pressure and demand–protocol coupling

Before testing online probing, we map three corridors under stress-test demands (not calibrated origin–destination matrices) to locate where metering beats fixed timing and pressure baselines. Across three Simulation of Urban MObility (SUMO) [@sumo2018] corridors on OpenStreetMap (OSM) geometry (Fig. 4a)—Salt Lake City 700 East (402.1 m), Paris Boulevard Saint-Germain (201.9 m) and Barcelona Carrer de València (151.1 m)—Varaiya max-pressure [@varaiya2013], Grégoire backpressure [@gregoire2015] and metering [@kouvelas2017] diverge (Fig. 4b; Table S4). On Paris (Rue Danton turn included), eight 360-s pressure runs increased delay by ${p_min:+.2f}\\%$ to ${p_max:+.2f}\\%$ vs fixed timing; 0% 100-event metering changed delay by ${par0_nh_alw['pct_mean']:+.2f}\\%$ to ${par0_sw_alw['pct_mean']:+.2f}\\%$. On Barcelona (1,350 veh h$^{{-1}}$), Grégoire adds $+9.59\\%$ to $+10.21\\%$ and soft hold $+6.64\\%$ (0%) or $+0.93\\%$ (20%; fixed $+0.74\\%$). In a separate 20-seed Salt Lake City 0% fixed-timing comparison, directional soft hold changed delay by $-23.91\\%$ ($[-49.42, +16.99]\\%$; Table S4), whereas Fig. 4b shows symmetric soft hold ($+13.95\\%$, $n = 30$) and symmetric pressure (incident-aware directional pressure: $+49.53\\%$ Varaiya, $-5.30\\%$ Grégoire; 20% fixed $-38.62\\%$).

In Barcelona's 800-run $2 \\times 2$ factorial (Fig. 4c; Table S4), demand (1,874.9 veh h$^{{-1}}$) shows a $-53.32$ veh-h soft-hold demand-by-protocol interaction (20/20 high-demand timeouts; 0% new bundle ${_c2p('d1875_P_new_b0','FixedHold')}$ fixed, ${_c2p('d1875_P_new_b0','SA_WH')}$ soft). Across 2- to 4-lane closures ($n = 100$; Fig. 4d), gains concentrate in partial closures (${bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$ 2-lane, ${bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$ 3-lane; 4-lane spans zero; no-hold harms all). On Salt Lake City ($n = 200$; Fig. 4e), directional soft hold improves {sim_b0_ref['n_simultaneous_strictly_neg']}/5 (Ref.) and {sim_b0_alw['n_simultaneous_strictly_neg']}/5 (Always) approaches simultaneously at 0% and {sim_b20_ref['n_simultaneous_strictly_neg']}/6 and {sim_b20_alw['n_simultaneous_strictly_neg']}/6 at 20% (with bypass). A 40-city OSM audit [@daganzo2007; @boeing2025] (Supplementary Fig. S1) yields 14,204 directed signal-to-signal links (city median 162.1 m, pooled 137.1 m).

![Fig4](figures_v26/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and approach delay.** **a**, Five-seed mean simulated vehicle storage fraction under fixed timing on real OpenStreetMap geometry with assumed demand over $[t_0+180, t_c+300)$ s (174 positive-mean monitored edges mapped; saturates $\\ge 0.65$). **b**, Movement-level pressure benchmarks ($n = 20$ seeds; Paris 0% and Salt Lake City 0% soft hold use $n = 30$; Paris includes the Rue Danton turn, Table S4) versus symmetric soft-hold, fixed-hold and post-hoc no-hold arms (95% paired bootstrap CI). **c**, Barcelona $2 \\times 2$ demand $\\times$ protocol-bundle factorial (0%-bypass slice, 400 of 800 runs). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures by blocked lanes ($n = 100$). **e**, Salt Lake City $2 \\times 2$ directional soft-hold approach matrix ($n = 200$; thick: marginal, thin: simultaneous max-$|t|$ 95% CIs).

### Pre-actuation observability, per-probe delay and three-world coverage

Combining kinematics, sensing and corridor control in closed-loop shifts reveals why probing is costly: most probed Barcelona alerts were already resolved before metering activated. Our primary endpoint $y_{{\\mathrm{{chain}},25}}$ fires on the first 1-s hit of a downstream-seeded slow-vehicle chain on $E_{{\\mathrm{{crit}}}}$ over $(t_0+60, \\min(T_{{\\mathrm{{end}}}}-1, t_0+1200)]$ s, with 5-s sustained contact as a sensitivity and calibration fallback (Fig. 5a; Table S6; Algorithm S1). Local contact diverges from 1-s extension on 79/200 Salt Lake City (AUROC {ca_slc['cal_auroc']:.4f}) and 7/200 Barcelona calibration episodes (AUROC {ca_bcn['cal_auroc']:.4f}); legal through-tracks preserve identical 1-s counts ({slc_ct['y_v15_strict_through_ext_25m']}, {bcn_ct['y_v15_strict_through_ext_25m']}, {par_ct['y_v15_strict_through_ext_25m']}/200), whereas internal links shift 5-s counts (Table S6). Paris hits 199/200 (99.5%) and exits shift testing; four-tier sensing ($n = 720$) confirms loops plus blocked lanes raise Salt Lake City sustained-contact AUROC from {slc_loop_s5:.4f} to {slc_lpn_s5:.4f} (full-link {slc_full_s5:.4f}; Table S6).

Because metering enables no earlier than $t_0+70$ s, any monotone 1-s hit during $(t_0+60, t_0+70]$ s fixes the label to 1 before control acts (Fig. 5b; Tables S6, S8a). In continuous 90-min shifts ($n = 320$ slots/stratum under unconditional probing), pre-70 s hits occurred on {bcn_pa['aug_ipw20_singleton_alerts_pre_act']}/{bcn_pa['aug_ipw20_singleton_alerts_total']} ({bcn_pa['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%) singleton alerts and {bcn_pa['aug_ipw20_probed_pre_act']}/{bcn_pa['aug_ipw20_probed_total']} probes in Barcelona 0%, vs {slc0_pa['aug_ipw20_probed_pre_act']}/{slc0_pa['aug_ipw20_probed_total']} (0%) and {slc20_pa['aug_ipw20_probed_pre_act']}/{slc20_pa['aug_ipw20_probed_total']} (20%) in Salt Lake City. Joining probing labels to single-probe perturbations (Fig. 5c; Table S8a) attributes ${pc_bcn_pre['mean']:+.2f}$ {fci(pc_bcn_pre['ci95_t'], 2)} veh-h/shift ($P_W = {fmt_p_inline(pc_bcn_pre['wilcoxon_p_unrounded'])}$; identical-prefix 24/37 sensitivity subset ${pc_bcn_pre_id['mean']:+.2f}$) to Barcelona's 37 pre-70 s probes—a {pc_bcn['share_of_single_probe_full_pct']['pre70']:.1f}% sample share of $+11.37$, including ${pc_bcn_pre_lat['mean']:+.2f}$ {fci(pc_bcn_pre_lat['ci95_t'], 2)} veh-h/shift ($P_W = {pc_bcn_pre_lat['wilcoxon_p_unrounded']:.4f}$) specifically on later departures—vs ${pc_bcn_unr['mean']:+.2f}$ {fci(pc_bcn_unr['ci95_t'], 2)} for 7 unresolved probes ($+2.75$ later departures). The direct paired early-minus-unresolved difference is uncertain ($+3.38$ $[-4.19, +10.94]$, $P_t = 0.362$), and all 12 terminal-slot probes were already resolved, confounding the {pc_bcn['per_probe_mean_vehh']['ratio_unr_over_pre']:.2f}× higher per-probe cost of unresolved probes with remaining exposure. All 8 Salt Lake City 20% pre-70 s probes hit at $+1$ s with exact $0.000$ veh-h delay.

In static Salt Lake City replays ($n = 200$; Table S5), inverse-probability weighting (IPW) probing [@horvitz1952] ($p_{{\\mathrm{{probe}}}} = 0.20$) lifts negative coverage from 81.4% to 90.1%. Across continuous shifts ($n = 20$/stratum; 1,920 primary events, Table S7; Fig. 5d), single-target replay evaluates external $Y_i(\\bar{{0}})$, fixed-holdout $\\pi_0$ and live $\\pi_{{>i}}$ [@vangeloven2020_predictimand; @murphy2003_dtr; @perdomo2020_performative; @brown2022_stateful; @bao2025_cap]. Under unconditional probing, Salt Lake City negative coverage spanned 67.0%–73.0% across targets (exceeding censored fixed-$\\pi_0$ {_p1(h_s2_cen['world_homogeneous_pi0']['neg_all'])} at 20% by $+5.6$ pp history-paired [$+6.5$ pp pooled], $W = 2$, $P = {sw_s2_pi0['exact_sign_flip_detail']['exact_sign_flip_p']:.4f}$), with positive prevalence 41.0% (41/100) in calibration, 52.5%–52.8% external all-off and 45.0%–47.2% live continuation; short 16-slot histories (~7.6 negatives), delayed maturation at $\\eta = 0.04$ [@elhalabi2026_preprint] and sparse $\\omega_i = 5$ updates may contribute, though individual shares remain unresolved (unlike semi-bandit settings [@yang2026_semibandit_conformal]; Barcelona had 3–6 negatives/320, 100% covered).

![Fig5](figures_v26/Fig5.pdf)
**Figure 5 | Connected queue geometry, pre-actuation observability, per-probe delay split and three-world coverage.** **a**, Single-seed gap rule, Paris legal through lanes and four endpoint tiers ($n = 600$; Paris* stopped) comparing local contact against primary 1-s and 5-s sensitivity counts (Table S6). **b**, Continuous-shift pre-actuation share with separated denominators (probed alerts versus all singleton $\\{{1\\}}$ alerts hitting $\\le 70$ s). **c**, Direct per-probe shift-average delay split ($t_{{19}}$ 95% CI): Barcelona's 37 pre-70 s probes carried $+7.37$ veh-h/shift (64.8% sample share) versus 7 unresolved ($+4.00$, $2.87\\times$/probe), whereas Salt Lake City 20%'s 8 pre-70 s probes carried exact $0.000$ veh-h (Table S8a). **d**, Single-target negative-class coverage across external $Y(\\bar{{0}})$, fixed $\\pi_0$ and live $\\pi_{{>i}}^{{\\mathrm{{online}}}}$ worlds combining Censored, Probe-weighted and Pre-actuation-gated arms on Salt Lake City ($n = 20$; Tables S7, S9a).

### Avoidable probing costs, threshold redundancy and within-corridor replication

In Barcelona without diversion, unconditional 20% probing ($\\mathsf{{P}}$) added ${bcn_tot:+.2f}$ veh-h/shift over censored updating ($\\mathsf{{C}}$; {fci(tbc['total_diff']['t_ci95'], 2)}, $P_W = {fmt_p_inline(tbc['total_diff']['wilcoxon_p'])}$; 17/20 higher; Fig. 6a,d; Tables S7, S9b), splitting into ${bcn_ma_ic['mean']:+.2f}$ arterial ($P = 0.0085$), ${bcn_cc_ic['mean']:+.2f}$ critical cross ($P = 0.0007$), ${bcn_up_ic['mean']:+.2f}$ upstream ($P = 0.120$) and ${bcn_dn_ic['mean']:+.4f}$ downstream (Shapley [@shapley1953_value]: ${bcn_sh_p:+.2f}$ probes, ${bcn_sh_e:+.2f}$ other; Salt Lake City was imprecise at ${ts0c['total_diff']['mean']:+.2f}$ and ${ts2c['total_diff']['mean']:+.2f}$).

Motivated by switchback carryover [@bojinov2023_switchback; @jia2023_clustered_switchback; @wen2025_switchback_carryover; @hu2022_switchback_mixing], single-probe accounting via $J(h; a)$ separates when and where delay accrues—distinct from closed-loop gating savings below (Fig. 6b; Tables S8a–b). One-at-a-time perturbations sum to ${bcn_in_j:+.2f}$ inside observation $(t_1, t_2]$—where arterial delay stays near zero (${sp_in['main_affected']['mean']:+.3f}$, $P = 0.89$) while critical cross-street rises ${sp_in['crit_cross']['mean']:+.3f}$ ($P = 7.2 \\times 10^{{-5}}$)—and ${bcn_po_j:+.2f}$ afterward across arterial (${sp_po['main_affected']['mean']:+.3f}$), critical (${sp_po['crit_cross']['mean']:+.3f}$) and upstream ($+2.003$; interaction $I = {bcn_inter['mean']:+.2f}$, Holm $P_t = {hm_bcn['t_p_holm']:.3f}, P_W = {hm_bcn['wilcoxon_p_holm']:.3f}$). Per-vehicle alignment places ${bcn_coh_post:+.2f}$ {fci(bcn_coh20['ci95_t'], 2)} veh-h/shift on later departures ($t_{{\\mathrm{{dep}}}} > t_2$; paired later-minus-earlier mean ${pc_bcn_lat['mean']:+.2f}$ $[-0.68, +8.98]$, $P_W = {pc_bcn_lat['wilcoxon_p_unrounded']:.4f}$): ${pb_po['main_affected']['post_win']['mean']:+.2f}$ arterial (58.2%; $+{mex_post['unentered']}$ unentered and $+{mex_post['entered_unfinished']}$ entered-unfinished, sum $+{mex_post['total_non_arrived']}$), ${pb_po['crit_cross']['post_win']['mean']:+.2f}$ critical cross (22.8%) and ${pb_po['upstream_cross']['post_win']['mean']:+.2f}$ upstream (spans zero). Because the simulated controller lacks active offset resynchronization, 1-s green logs (median {sp_pers['post_cutoff_cycles_min_median_max'][1]:.0f} post-cutoff cycles) show nonzero phase-offset shifts on {sp_pers['n_first_cycle_nonzero']}/44 probes on first and final cycles and {sp_pers['n_all_post_cutoff_cycles_nonzero']}/44 across every cycle (43/1 concordance with nonzero delay; medians 19, 10 and 13 s), documenting co-occurrence without separating causal shares [@cohen2007_transition; @qin2012_preemption]; terminal slot 4 was inconclusive (${bcn_s4_pi['mean']:+.2f}$, $P_W = {bcn_s4_pi['wilcoxon_p_exact_two_sided']:.3f}$).

In closed-loop shifts ({4*v25_1['n_shifts_per_arm']} shifts plus {v25_1['branch_replays_total']:,} branch replays across 60 histories; Fig. 6a,c–d; Tables S9a–b), pre-actuation-gated probing ($\\mathsf{{G}}$) cancels pending probes at $t_0+70$ s once the 1-s queue crosses (logging $y = 1$ at $\\omega_i = 1$; Proposition 30), while cancel-only ($\\mathsf{{B}}$) cancels holdouts under $\\mathsf{{P}}$'s feedback rule so $(\\mathsf{{G}}-\\mathsf{{P}}) = (\\mathsf{{B}}-\\mathsf{{P}}) + (\\mathsf{{G}}-\\mathsf{{B}})$. Crucially, exact zero feedback residuals ($\\mathsf{{G}}-\\mathsf{{B}} = 0.00$ in 100/100 histories; $\\mathsf{{S}}-\\mathsf{{C}} = 0.00$ in 60/60) stem from threshold redundancy rather than empirical irrelevance of positive reweighting: alerting requires $\\hat{{p}}_i > Q_0$ and $\\hat{{p}}_i \\ge 1 - Q_1$, locking alerts whenever $Q_0 + Q_1 \\ge 1$. Over 16 decisions, $Q_0 + Q_1 - 1 \\ge +0.047270$ in Barcelona even under worst-case weight-5 updates and $\\ge +0.014329$ across sampled Salt Lake City schedules (Methods; Section 1 of Supplementary Information). Positive feedback shifted prediction sets (positive coverage 291/314 vs 292/314 original; 291/314 vs 289/314 unseen 0%), while physical decisions stayed identical—so $\\mathsf{{B}}-\\mathsf{{P}} = \\mathsf{{G}}-\\mathsf{{P}}$ measures closed-loop holdout cancellation, including downstream alert shifts (195 vs 198 in unseen 0%).

In Barcelona 0%, gating cancelled {b1_dg['n_cancelled_preact_probes']} probes and saved ${b1_gp['mean']:+.2f}$ veh-h/shift ({fci(b1_gp['ci95_t'], 2)}, $P_W = {fmt_p_inline(b1_gp['wilcoxon_p'])}$, {b1_gp['n_neg']}/20 improved; critical ${b1_gp_cls['crit_cross']['mean']:+.2f}$, arterial ${b1_gp_cls['main_affected']['mean']:+.2f}$)—recovering {fmt_fieller_short(b1_fg)} of surcharge $\\mathsf{{P}}-\\mathsf{{C}}$ (21.4% of $\\mathsf{{P}}-\\mathsf{{A}}$) with $\\mathsf{{G}}-\\mathsf{{C}} = {b1_gc['mean']:+.2f}$ (spans zero). Yet against always metering ($\\mathsf{{A}}$), gating added ${b1_ga['mean']:+.2f}$ veh-h/shift ({fci(b1_ga['ci95_t'], 2)}; simultaneous CIs $>0$ on arterial ${b1_ga_cls['main_affected']['mean']:+.2f}$, critical ${b1_ga_cls['crit_cross']['mean']:+.2f}$ and upstream ${b1_ga_cls['upstream_cross']['mean']:+.2f}$; Fig. 6d); $\\mathsf{{G}}-\\mathsf{{A}} = (\\mathsf{{C}}-\\mathsf{{A}}) + (\\mathsf{{G}}-\\mathsf{{C}})$ shows switching from always metering to censored alerting ($\\mathsf{{C}}-\\mathsf{{A}}$; 207 $\\{{1\\}}$, 90 $\\{{0,1\\}}$, 23 $\\{{0\\}}$ sets, plus downstream responses) accounts for {b1_ca_share:.1f}% ($+{b1_ca:.2f}$). Cancellation shifted executed green far more often in Barcelona ({b1_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{b1_dg['n_cancelled_preact_probes']}, ${b1_sg['mean']:+.1f}$ s/shift, 18/20 nonzero; {b1_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{b1_dg['n_cancelled_preact_probes']} initially lag-saturated—not a 1,200-s veto) than in Salt Lake City ({s0_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{s0_dg['n_cancelled_preact_probes']} at 0%, {s2_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{s2_dg['n_cancelled_preact_probes']} at 20%; {s0_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{s0_dg['n_cancelled_preact_probes']} and {s2_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{s2_dg['n_cancelled_preact_probes']} saturated). Salt Lake City responses were sparse—2/20 nonzero at 0% ($-426.17$, $-161.91$; mean ${s0_gp['mean']:+.2f}$ $[-76.27, +17.46]$, smallest attainable $P_W = {fmt_p_inline(s0_gp['wilcoxon_p'])}$, uncertain) and 0/20 sample zero at 20% (${s2_gp['mean']:+.2f}$)—with online negative coverage of 68.2% and 72.8%. Across 960 gated targets, at most 236 were unresolved and metered (26 Barcelona, 115 and 95 Salt Lake City); live continuation shifted {tot_act_diff} later actions (which can alter delay) with {tot_dis} binary label disagreements vs fixed-future replay.

Pre-registered within-corridor replication across 40 unseen Barcelona histories (same geometry, synthetic cross-streets, frozen 0% model; Fig. 6a; Tables S10a–b) confirms replicated savings alongside full trade-offs. On 20 unseen no-diversion histories, probing added ${o0_pc['mean']:+.2f}$ and gating saved ${o0_gp['mean']:+.2f}$ ($P_W = {fmt_p_inline(o0_gp['wilcoxon_p'])}$; 61.6% surcharge, 16.8% vs $\\mathsf{{A}}$), leaving a residual over $\\mathsf{{C}}$ ($\\mathsf{{G}}-\\mathsf{{C}} = {o0_gc['mean']:+.2f}$ {fci(o0_gc['ci95_t'], 2)}, $P_W = {fmt_p_inline(o0_gc['wilcoxon_p'])}$, 0/12/8) and trailing $\\mathsf{{A}}$ by ${o0_ga['mean']:+.2f}$ (87.4% $\\mathsf{{C}}-\\mathsf{{A}}$). On those same 20 histories, a 5-s-lagged noisy sensor (10% FN, 2% FP) saved ${o0_np['mean']:+.2f}$ (50.8%, $P_W = {fmt_p_inline(o0_np['wilcoxon_p'])}$; $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}-\\mathsf{{G}} = {o0_ng['mean']:+.2f}$, 0/16/4), though all five negatives were covered (zero eligible negative alerts, leaving true-negative false-positive cancellation untested). Diverting 20% of window arterial departures (5.53% of all affected-arterial departures) onto Carrer de Rosselló ($n = 20$), probing added ${o20_pc['mean']:+.2f}$ and gating saved ${o20_gp['mean']:+.2f}$ ($P_W = {fmt_p_inline(o20_gp['wilcoxon_p'])}$; 66.9%, 17.3% vs $\\mathsf{{A}}$; $\\mathsf{{G}}-\\mathsf{{C}} = {o20_gc['mean']:+.2f}$ {fci(o20_gc['ci95_t'], 2)}, $P_W = {fmt_p_inline(o20_gc['wilcoxon_p'])}$; $\\mathsf{{G}}-\\mathsf{{A}} = {o20_ga['mean']:+.2f}$). Across 60 Barcelona histories, gating beat $\\mathsf{{P}}$ 47/60 (10 ties, 3 losses), beat $\\mathsf{{C}}$ 6/60 (35 ties, 19 losses) and lost to $\\mathsf{{A}}$ 60/60.

Versus fixed timing ($\\mathsf{{F}}$; Fig. 6c; Table 1; Tables S7, S9b, S10b), aggregate Barcelona gating savings (${b1_gf['mean']:+.2f}$ original, ${o0_gf['mean']:+.2f}$ unseen 0%, ${o20_gf['mean']:+.2f}$ diversion; always metering $-93.16$ or $-14.52\\%$, $\\mathsf{{P}}-\\mathsf{{A}} = {bcn_probe_minus_alw_mean:+.2f}$) concealed adverse burdens under both Bonferroni and max-$|t|$ simultaneous intervals: upstream cross-streets lost ${o0_gf_up['mean']:+.2f}$ {fci(o0_gf_up['sim_ci95_bonf_full'], 2)} veh-h/shift in unseen 0%, and diverted bypass lost ${o20_gf_by['mean']:+.2f}$ {fci(o20_gf_by['sim_ci95_bonf_full'], 2)} under diversion. On Salt Lake City 0%, adaptive arms improved 5/5 approaches simultaneously under max-$|t|$ bootstrap ($\\mathsf{{A}}$/ex-ante 3/5; $\\mathsf{{A}}-$Ex-ante ${s0_alw_ex['diff_mean']:+.2f}$), vs 3/5 for $\\mathsf{{G}}$ and 0/5 for $\\mathsf{{A}}/\\mathsf{{C}}/\\mathsf{{P}}$ under Bonferroni (0/6 at 20% under either). Reusing the 0% model on Salt Lake City 20% ({sh_flp}/100 flips; Table S7) lifted mean $c_{{\\mathrm{{cal}}}}$ 22-fold ($+1.09 \\to +23.79$ vs $+0.67$ median), raising threshold 0.020 to 0.404 as $\\mathsf{{A}}$ beat ex-ante by $-180.86$ veh-h/shift ($P = 0.0042$).

![Fig6](figures_v26/Fig6.pdf)
**Figure 6 | Mechanism decomposition, within-corridor out-of-sample replication and symmetric approach contrasts.** **a**, Full-policy shift delay contrasts ($H = 5{{,}}400$ s, $n = 20$ histories, $t_{{19}}$ 95% CI) showing Barcelona 0% in-sample decomposition ($\\mathsf{{P}}-\\mathsf{{C}}$, $\\mathsf{{B}}-\\mathsf{{P}}$, $\\mathsf{{G}}-\\mathsf{{B}}$, $\\mathsf{{G}}-\\mathsf{{P}}$, $\\mathsf{{G}}-\\mathsf{{C}}$ with Fieller recovery CI; left) and pre-registered within-corridor replication across unseen 0% bypass (including noisy sensor $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$) and 20% window-eligible real-OSM diversion (right; Tables S9a, S10a). **b**, Top: Barcelona 0% single-probe time $\\times$ approach breakdown ($+11.37$) with hatched later-departing cohort shares ($+7.00 = +4.08$ arterial, $+1.60$ critical cross, $+1.33$ upstream cross) and persistent offset-shift count (43/44 first & last, 39/44 all cycles; Table S8b). Bottom: shift-clock 60-s cumulative $\\Delta J(h)$. **c**, Full-policy shift delay changes versus fixed timing across Salt Lake City 0%, Salt Lake City 20% and Barcelona 0% ($n = 20$, including cancel-only $\\mathsf{{B}}$ and gated $\\mathsf{{G}}$). **d**, Direct paired approach contrasts on Barcelona 0% (4-class Bonferroni simultaneous 95% CIs; Table S9b) comparing $\\mathsf{{G}}-\\mathsf{{P}}$, $\\mathsf{{P}}-\\mathsf{{C}}$ and strong-baseline $\\mathsf{{G}}-\\mathsf{{A}}$.

**Table 1 | Headline policy trade-offs, cancel-only contrasts and within-corridor out-of-sample replication (veh-h/shift for shifts and veh-h/event for static replays unless marked %; BCN, Barcelona; SLC, Salt Lake City; OOS, out-of-sample; Ref., reference alerting; full suites in Tables S4–S10).**

| Scenario & regime | Eval. unit ($n$) | Always meter ($\\mathsf{{A}}$) | Selective / gated arms | Direct paired contrasts | Key mechanism & movement trade-off |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay ($\\rho \\ge 0.45$) | Events ($100$) | Soft hold ${par0_sw_alw['pct_mean']:+.2f}\\%$ (spans 0) | Ref. $\\{{1\\}}$ ${par0_sw_ref['pct_mean']:+.2f}\\%$ ($+1.57$) | — | Same-bypass no-hold ${par0_nh_alw['pct_mean']:+.2f}\\%$; pressure ${p10b_g0['pct_mean']:+.2f}\\%$ to ${p10b_v0['pct_mean']:+.2f}\\%$ (Table S4) |
| BCN 1,875 static ($n=100$, 0%) | Events ($100$) | Soft hold ${bcn0_sw_alw['pct_mean']:+.2f}\\%$ ($[-8.59, -3.96]\\%$) | Ref. $\\{{1\\}}$ ${bcn0_sw_ref['pct_mean']:+.2f}\\%$ (spans 0) | — | 2-lane $-10.24\\%$, 3-lane $-8.75\\%$, 4-lane $-2.88\\%$; no-hold $+7.3\\%$ to $+13.0\\%$ |
| BCN 1,875 continuous shifts (0%) | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | Ex-ante $-14.52\\%$; $\\mathsf{{P}}$ $-6.61\\%$; $\\mathsf{{G}}$ ${b1_pct_fx:+.2f}\\%$ | $\\mathsf{{P}}-\\mathsf{{C}}$ $+13.96$; $\\mathsf{{G}}-\\mathsf{{P}}$ ${b1_gp['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{C}}$ ${b1_gc['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{A}}$ ${b1_ga['mean']:+.2f}$ | 37/44 pre-70 s ($+7.37$); $Q_0+Q_1>1$ locks $\\mathsf{{G}}-\\mathsf{{B}}=0$; 43/44 offset shift |
| BCN unseen 0% + noisy sensor (OOS) | Histories ($20$) | ${o0_alw_pct:+.2f}\\%$ | $\\mathsf{{G}}$ ${o0_g_pct:+.2f}\\%$; $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$ ${o0_n_pct:+.2f}\\%$ | $\\mathsf{{G}}-\\mathsf{{P}}$ ${o0_gp['mean']:+.2f}$; $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}-\\mathsf{{P}}$ ${o0_np['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{C}}$ ${o0_gc['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{A}}$ ${o0_ga['mean']:+.2f}$ | Frozen 0% model; 33 cancelled (28 noisy, 0 elig. neg.); $\\mathsf{{G}}-\\mathsf{{F}}$ upstream $+3.70$ |
| BCN unseen diversion (OOS) | Histories ($20$) | ${o20_alw_pct:+.2f}\\%$ | $\\mathsf{{G}}$ ${o20_g_pct:+.2f}\\%$ | $\\mathsf{{P}}-\\mathsf{{C}}$ ${o20_pc['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{P}}$ ${o20_gp['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{C}}$ ${o20_gc['mean']:+.2f}$; $\\mathsf{{G}}-\\mathsf{{A}}$ ${o20_ga['mean']:+.2f}$ | 20% window-elig. (5.53% shift) Rosselló bypass; 34 cancelled; $\\mathsf{{G}}-\\mathsf{{F}}$ bypass $+1.21$ |
| SLC 0% static replay | Events ($200$, 1 path) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | $\\mathsf{{A}}-$Ref. $-3.25$ (spans 0; $P_W=0.004$) | Fixed-hold $\\mathrm{{NB}}_A$ flips ($+5.31 \\to -29.54$); static IPW cov. $90.1\\%$ |
| SLC 0% continuous shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | Ex-ante ${s0_ex_pct_hp:+.2f}\\%$; $\\mathsf{{P}}$ $-15.01\\%$; $\\mathsf{{G}}$ ${s0_pct_fx:+.2f}\\%$ | $\\mathsf{{P}}-\\mathsf{{C}}$ $+48.52$ (spans 0); $\\mathsf{{G}}-\\mathsf{{P}}$ ${s0_gp['mean']:+.2f}$ ($P_W={fmt_p_inline(s0_gp['wilcoxon_p'])}$) | 5/5 max-$\\lvert t \\rvert$ vs 3/5 Bonf. ($\\mathsf{{G}}-\\mathsf{{F}}$); sparse 2/20 nz; online cov. 68.2% |
| SLC 20% continuous shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | Ex-ante $+6.85\\%$; $\\mathsf{{P}}$ $+2.69\\%$; $\\mathsf{{G}}$ ${s2_pct_fx:+.2f}\\%$ | $\\mathsf{{P}}-\\mathsf{{C}}$ $-54.49$ (spans 0); $\\mathsf{{G}}-\\mathsf{{P}}$ ${s2_gp['mean']:+.2f}$; $\\mathsf{{A}}-$Ex. $-180.86$ | 0/6 sim. $<0$; skewed $c_{{\\mathrm{{cal}}}}$ ($+23.79$ vs $+0.67$); 0/20 nz (7/8 lag-sat.) |

## Discussion

### Why avoidable probing costs arise and how agencies should evaluate them

Traffic-control and transition studies [@liu2011_spillback; @noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter; @huang2016_dualcontrol; @heydecker2004_feedback; @cohen2007_transition; @qin2012_preemption] rarely separate when queues become knowable from when and where travellers pay to observe them—linking selective-label, semi-bandit and switchback theory [@lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @yang2026_semibandit_conformal; @bojinov2023_switchback; @jia2023_clustered_switchback; @hu2022_switchback_mixing; @wen2025_switchback_carryover]. Withholding protection for information already observable before enablement shifts delay onto later travellers and cross-streets. Always metering incurred less delay than gating in all 60 Barcelona histories; switching from always metering to censored alerting ($\\mathsf{{C}}-\\mathsf{{A}}$) accounted for 87%–92% of $\\mathsf{{G}}-\\mathsf{{A}}$ (including subsequent traffic and decision responses). Selective triggering fits regimes where false-positive costs are substantial (Fig. 3d; Table S5); in the three Barcelona samples, cancelling pre-actuation probes recovered 61.6%–77.7% of probing surcharge (50.8% noisy), threshold redundancy ($Q_0+Q_1>1$) locked alerts against positive feedback, and aggregate fixed-timing savings still masked adverse upstream ($+3.70$) and diverted-bypass ($+1.21$ veh-h/shift) burdens.

### Practical deployment requirements and four-step audit

Pre-actuation gating requires four checks (Fig. 1c): (i) monitor through-lanes until enablement via cameras, radar or connected vehicles rather than 6-m loops (Fig. 3a), separating sensing latency from enablement delay (longer enablement widens pre-actuation detection for a fixed incident clock); (ii) separate external, fixed-holdout ($\\pi_0$) and live continuation ($\\pi_{{>i}}^{{\\mathrm{{online}}}}$) targets [@vangeloven2020_predictimand; @murphy2003_dtr]; (iii) audit post-cutoff departures alongside transition-to-coordination—resynchronization mitigates permanent drift at transition-cycle cost [@cohen2007_transition; @qin2012_preemption]; and (iv) evaluate every movement symmetrically against strong baselines [@arora2026_nc]. Without corridor sensing and headroom, prefer established controls over exploratory holdouts.

### Evidence scope

The five field archives test propagation, grain and retrospective forecasting, not closed-loop probe cancellation (California uses 5-min loops, retrospective tie-breaking and a 10–470 min window; Lankershim infers release; UDOT tracks occupancy proxies; Paris uses 1-h bins; Austin $n = 50$ is inconclusive). Unlike field interventions [@arora2026_nc; @han2024_field_spillover], policy comparisons are SUMO [@sumo2018] counterfactuals assuming $t_0+60$ s dispatch, $t_0+70$ s enablement and 1-s unmetered labels, omitting pedestrians, transit and unmodeled rerouting (10 summed colliding-vehicle steps in static runs, zero in continuous/unseen shifts; Table S11). Replication keeps one Barcelona geometry, scaled 4-lane demand ($K = 0.070$), synthetic cross-streets and a frozen 0% model.

## Methods

### Two-front kinematic bounds and algebraic verification

Under a triangular fundamental diagram (free-flow speed $v_f$, backward release speed $w > s > 0$, jam density $k_b$, critical density $k_c$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L$ yields tail speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$, reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. First upstream contact occurs strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ if and only if $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ yields $x^* < L$). Across an idealized intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$; when $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$. Thirty finite integer- and rational-scaled algebraic identities—including Proposition 30 checking the three denominator-cleared weighting equalities that, for exact sensing, a specified continuation and one pre-clipping update, yield single-step conditional IPW unbiasedness under the external probabilistic assumption $U_i \\perp \\Delta_i(0) \\mid (\\mathcal{{F}}_i, D_i)$ (probe draw independent of potential unmetered update $\\Delta_i(0)$ given pre-draw history $\\mathcal{{F}}_i$ and pre-actuation status $D_i \\in \\{{0, 1\\}}$) with $\\omega_i = 1$ on non-alerts and pre-70 s hits—were mechanically verified in Lean 4 using only standard foundational axioms (Table S1).

### Empirical archives and measurement definitions

**NGSIM trajectories.** Raw 0.1-s trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min sessions, filtered to straight-through movements with link-transition midpoints rounded to 0.01 m, and bridged across intra-intersection links. Slow vehicles ($v \\le 1.5$ m s$^{{-1}}$, front bumper $\\ge -3$ m) were chained upstream from the lead vehicle within 45 m of the stop line across $\\le 15$-m gaps. Cycles were retained when maximum queue tail across the six frames from $-0.5$ s through release reached $\\ge 10$ m; growth equals post-release peak minus full pre-release maximum. Peachtree ($n = 148$ union) aligned to official FHWA logs (outward bounds on 542 ambiguous-length entities; Intersection 5 northbound 12:45–13:00 diagnostic: 90 green/yellow and 100 red moving lane-frames of 190 total across 84 distinct vehicles [25 red-crossing; frame median 8.9 s, IQR 7.1–11.8 s]; Table S3). Lankershim ($n = 246$; 226 at-risk at the official boundary) inferred release from stop-to-move transitions. Virtual 6-m midpoint loops evaluated a 25% occupancy rule over 0.1–300 s bins on same-trajectory cells (10-s alarm PPV: Peachtree 16.34%, Lankershim 23.95%).

**UDOT Signal 7181.** May 2018 logs [@smaglik2007; @samandar2023] provided 5,471 weekday evening cycles (zero preemptions; single-channel upstream flows treated as arrival-rate proxies alongside nominal 2-lane northbound / 3-lane southbound capacities). Advance-detector reach clipped pre-red 180-s inflow to $[0.02, 0.45\\,n_{{\\mathrm{{lanes}}}}]$ veh s$^{{-1}}$, required maximum pre-red 5-s occupancy $< 0.45$, searched $[t_{{\\mathrm{{red}}}}, \\min(t_{{\\mathrm{{next\\,red}}}}, t_{{\\mathrm{{green}}}} + \\min(\\mathrm{{round}}(\\text{{red dur.}}), 60)))$ for first 5-s occupancy $\\ge 0.60$, flagged post-green detections via $\\mathrm{{lag}} > 0$, and binned regimes using $R = \\Phi / (1 - s/w) \\ge 1$ (algebraically equivalent to $\\Psi \\ge 1$). Five conservation models ($v_f = 17.88$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, CFL $\\le 0.618$) received identical CTM-admitted inflow; synchronizing Newell LTM's sending and inventory clocks removes a 1-step lag across three analytical checks and May 2018 benchmarks (Table S3).

**Municipal archives.** California 5-min freeway records [@gou2025_traffident] spanned five months (May 2023 training, Oct 2023 calibration, May/Oct/Nov 2024 evaluation; 72,348 mother incidents, 67,249 matched pairs in Fig. 2, 13,969 Nov 2024 forecasts in Fig. 3). Starts were floored and durations rounded to 5-min bins ($\\Delta \\in [10, 240]$ min), merged via 2-mi/15-min union-find clustering using archive-derived end times, tie-broken retrospectively by longest duration, screened for three valid drop-free pre-incident slots, mapped to the second upstream station and paired to $\\pm 7/14$-d controls excluding incidents within 3 mi. Ex-post propagation evaluates hits over $[t_0, t_0 + 2\\Delta)$ and $\\ge 75\\%$ validity over $[t_0, t_c + \\max(60\\,\\mathrm{{min}}, \\Delta))$ (Table S2). Online features encode all-missing windows as 0.0 without a missingness mask; over variable $[t_0 + 10, t_0 + 2\\Delta)$ (10–470 min), first hit confirms $Y = 1$ at slot end, whereas $Y = 0$ confirms at $t_0 + 2\\Delta$ with $\\ge 75\\%$ valid coverage ($M = 37, 44, 29$ censored). Paris 1-h records ($n = 149$ pairs, 62 day clusters) compared equal-length during-closure and at-or-after-end windows (exact McNemar). Austin 15-min Bluetooth segments ($n = 50$ pairs) evaluated average-speed drops. Barcelona December 2024 2-lane weekday gauges (mean 26,784.5 veh day$^{{-1}}$) were scaled by $K = 0.070$ onto 4 lanes (1,874.9 veh h$^{{-1}}$) with synthetic cross-streets (15% turns on turn-configured sources).

### Conformal calibration, threshold redundancy and counterfactual protocol

**California replay versus SUMO calibration.** On California ($n = 13{{,}}969$ Nov forecasts; $M = 29$ censored), rank-swap sweeping computes exact $2^M$ AUROC bounds, and holding issued sets fixed across all $2^{{29}}$ completions yields partial-identification bounds on marginal singleton $\\{{1\\}}$ recall and the conservative outer same-completion recall difference $((502+a)-(461+b))/(1248+m)$ across all feasible missing-alarm overlaps $r \\in \\{{0,1,2,3\\}}$ (excluding sampling variance and alternative feedback paths; Table S2). Illustratively at $n = 100, \\alpha = 0.10$, static split-conformal uses rank 92 whereas delayed ACI ($\\eta = 0.01$, no probing) uses rank 91 (actual class pools and adaptive $\\alpha_{{t,1}}$ vary, reaching 0.048). In SUMO continuous shifts ($\\eta = 0.04$, clip $[0.001, 0.999]$), $(\\alpha_0, \\alpha_1)$ and the delayed feedback queue initialize once per 4-shift history and persist across shifts while traffic resets per shift. Class-$y$ thresholds use $k = \\lceil(n_y + 1)(1 - \\alpha_{{t,y}})\\rceil$ (returning $1.0$ if $k > n_y$ under augmentation; Algorithm S2), updating $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\eta \\omega_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{\\mathcal{{C}}}}_i]))$ at maturation and alerting iff $\\hat{{\\mathcal{{C}}}}_i = \\{{1\\}}$ ($\\hat{{p}}_i > Q_0$ and $\\hat{{p}}_i \\ge 1 - Q_1$). Whenever $Q_0 + Q_1 \\ge 1$, the negative-class threshold alone determines alerting: over 16 decisions (at most 15 prior updates), $\\alpha_0 \\le 0.160$ and worst-case $\\alpha_1 \\le 0.400$ give $Q_0 + Q_1 - 1 \\ge +0.047270$ in Barcelona, and enumerating negative updates across the sampled Salt Lake City probe schedules ($\\le 6$ of first 15 draws $< 0.20$) gives $Q_0 + Q_1 - 1 \\ge +0.014329$ (Section 1 of Supplementary Information). Policy arms comprise unconditional probing ($\\mathsf{{P}}$, $p_{{\\mathrm{{probe}}}} = 0.20$, $\\omega_i = 5$) [@horvitz1952], cancel-only ($\\mathsf{{B}}$, cancelling pre-70 s holdouts under $\\mathsf{{P}}$'s feedback rule), pre-actuation-gated ($\\mathsf{{G}}$, cancelling pre-70 s holdouts and logging $y = 1$ at $\\omega_i = 1$), pre-actuation sensing ($\\mathsf{{S}}$, never probing, logging pre-70 s hits at $\\omega_i = 1$) and noisy-sensor gating ($\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$, 5-s lag, 10% FN, 2% FP; Algorithm S2).

**Simulation suites, counterfactual continuation and pre-registration.** Primary core SUMO suites total {tot_runs:,} runs (counterfactual replays and unseen rollouts tabulated separately in Table S11). The replication protocol and frozen model specifications were pre-registered and cryptographically hashed on 19 December 2026 prior to running the 40 unseen histories (manifests archived in the repository; checksums certify file contents rather than independently proving dispatch chronology). The primary endpoint $y_{{\\mathrm{{chain}},25}}$ fires on the first 1-s hit of a downstream-seeded slow-vehicle chain ($v \\le 1.5$ m s$^{{-1}}$, $\\le 25$-m stop-line seed, $\\le 15$-m gaps to $\\le 25$ m of entry) on $E_{{\\mathrm{{crit}}}}$ during $(t_0+60, \\min(T_{{\\mathrm{{end}}}}-1, t_0+1200)]$ s; 5-s sustained contact serves as a sensitivity and calibration fallback (Algorithm S1). Continuous-shift suites ran 20 independent 4-shift histories/stratum ($H = 5{{,}}400$ s, departures through 5,340 s, 4 non-overlapping blockages $\\Delta \\in [60, 480]$ s around $600+900k \\pm 30$ s; full 20-feature logistic specification and demand parameters in Section 1 of Supplementary Information). Counterfactual coverage evaluates external $Y_i(\\bar{{0}})$, fixed-holdout $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ and true online continuation $Y_i(\\mathcal{{H}}_i, 0; \\pi_{{>i}}^{{\\mathrm{{online}}}})$ (reusing resolved labels or identical suffixes, verifying exact action/delay parity across 60 probing and 3 censored reference histories and five-decimal logged-score parity on true online continuation branches [fixed-holdout branches replay fixed action vectors; earlier Table S7 replays ran to horizon], and stopping upon monotone 1-s hit; Algorithm S2; Table S9a). Pre-registered within-corridor replication evaluated 20 unseen Barcelona 0%-bypass histories (including $\\mathsf{{G}}_{{\\mathrm{{noisy}}}}$) and 20 unseen histories diverting 20% of disruption-window arterial departures (5.53% of all affected-arterial departures) onto Carrer de Rosselló using the frozen 0% model (Tables S10a–b). Common-definition shift delay $J(h; a)$ (exact conservation across windows and approaches; maximum within-replay rounded-cell discrepancy $2.9 \\times 10^{{-8}}$ veh-h and cross-archive mean discrepancy $6.25 \\times 10^{{-10}}$ veh-h; Tables S8a–b) is

$$J(h; a) = \\frac{{1}}{{3600}} \\sum_{{i : t_{{\\mathrm{{dep}}, i}} < h}} \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}(a), h) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, h - t_{{\\mathrm{{dep}}, i}}\\right)\\right),$$

partitioning non-arrived trips into mutually exclusive unentered and entered-unfinished counts while logging 1-s green starts modulo $T_{{\\mathrm{{cyc}}}} = 90$ s (Table S8b).

### Microscopic control, statistical inference and 40-city OSM context

All SUMO [@sumo2018] runs used decoupled paired departures (`time-to-teleport = -1`), capping blocked lanes to $0.001\\,\\mathrm{{m\\,s^{{-1}}}}$ over $[t_0, t_0 + \\Delta)$. Signed Varaiya [@varaiya2013] and capacity-aware Grégoire [@gregoire2015] pressure controls include Paris's Rue Danton turn (25/25 configured cross-street route-approach pairs; Table S4). State-based recovery detection (10-s lagged buffer, 30-s minimum lock, 15 consecutive seconds with 20-s trailing mean speed $\\ge 0.50 v_{{\\mathrm{{ff}}}}$, 20-s trailing mean density $\\rho \\le 0.25$ and lagged halted $\\le 2$, or safety timeout $t_0+660$ s) transitions to post-recovery hold (60 s in Salt Lake City, 28 s in Barcelona) using 1-s ramp-down $h_d = \\mathrm{{clip}}((0.65 - \\rho_{{\\mathrm{{up}}}}^{{\\mathrm{{lag}}}})/0.40, 0, 1)$, returning to nominal splits without active offset resynchronization (Section 1 of Supplementary Information). Statistical inference applies a deterministic two-sided Wilcoxon rule (— when $n_{{\\mathrm{{nz}}}} = 0$, exact enumeration when $1 \\le n_{{\\mathrm{{nz}}}} \\le 50$ without ties, else asymptotic normal with exact-decimal midrank tie correction), paired Fieller 95% CIs for surcharge-recovery ratios (which can exceed 100% from denominator variance in $\\mathsf{{P}}-\\mathsf{{C}}$), full-class Holm–Bonferroni adjustments, and both Bonferroni and max-$|t|$ bootstrap simultaneous 95% CIs (identified explicitly whenever reported). The 40-city OpenStreetMap audit ($4 \\times 4$ km local projection, ramps excluded) enforces `oneway` legality and degree-2 simplification before computing weakly connected components [@boeing2025].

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
    print(f"MainProse={prose_wc} w (<=3000) | RawWhitespaceProse={raw_ws_wc} w (<=3100) | MainInclCapsTables={tot_wc} w | Methods={meth_wc} w (<=1500)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
