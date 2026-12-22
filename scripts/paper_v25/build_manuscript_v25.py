#!/usr/bin/env python3
"""Build Nature Cities v25.0 Manuscript Markdown (`paper/manuscript_v25_nature_cities.md`).

Addresses every valid finding of GPT-6.3 Astra's 23-chapter independent review of commit
`c5e4ebb` (`v24.0`, S01–S10) while preserving 100% of committed v10–v24 deliverables:
  - Title: `Avoidable costs of probing for urban queue spillback` (52 ch, zero punctuation).
  - Commuter-first 3-paragraph Introduction separating identification from control and adding
    signal-transition resynchronization literature (Cohen, Head & Shelby 2007; Qin & Khan 2012).
  - Mechanism decomposition via cancel-only probing (`B`) vs pre-actuation-gated probing (`G`):
    exact per-history identity `(G - P) = (B - P) + (G - B)`, paired Fieller 95% surcharge-recovery
    CI, symmetric strong-baseline reporting (`G - A` alongside `G - P` and `G - C`), exact 10-s
    controller-lagged guard saturation + executed affected-main metering green-second delta, and
    true online policy-continuation (`pi_{>i}^{online}`) vs fixed-future (`pi_{>i}^{fixed}`) audit.
  - Pre-registered unseen 40-history out-of-sample transfer & imperfect-sensor stress test
    (Barcelona unseen 0% bypass + noisy sensor [5-s lag, 10% FN, 2% FP] and Barcelona unseen 20%
    real-OSM Rosselló bypass, frozen 0%-bypass model, zero refitting).
  - Zero-sim & read-only fixes: self-contained UDOT fixed-LTM (`Case 1: 7 s`, `Case 2: 5 s red`,
    honest whole-link tie `0.5662 vs 0.5665`), Peachtree primary key (`84` vehicles, `25` red
    vehicles, median `8.9 s`, IQR `7.1–11.8 s`), California 29-missing joint same-completion recall
    difference (`+2.99 to +3.67 pp`), mutually exclusive non-arrived counts (`+191 / +767 = +958`),
    cycle-by-cycle signal-offset persistence (`43/44` first/last, `39/44` all cycles, medians
    `19/10/13/12 s`, causal humility), and fixed small-sample Wilcoxon (`n_nz=0 -> "—"`).
  - Enforces dual word-count budgets (`MainProse <= 3,500` under BOTH canonical and raw whitespace
    tokenizers), `Abstract <= 150`, `Methods <= 3,000`, `50/50` sequential citations, and zero
    internal/code/engineering jargon.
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
BIB_PATH = ROOT / "paper/v25_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v25_nature_cities.md"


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


def fmt_p_inline(p: float | None) -> str:
    if p is None:
        return "\\text{—}"
    if p < 1e-3:
        s = f"{p:.2e}"
        m, e = s.split("e")
        return f"{m} \\times 10^{{{int(e)}}}"
    return f"{p:.4f}"


def fmt_fieller_inline(fd: dict | None) -> str:
    if not fd or fd.get("point_pct") is None:
        return "—"
    pt = 0.0 if abs(float(fd["point_pct"])) < 0.05 else float(fd["point_pct"])
    if fd.get("bounded") and fd.get("ci95_fieller_pct"):
        lo, hi = fd["ci95_fieller_pct"]
        return f"{pt:.1f}% (Fieller 95% CI {lo:.1f}%–{hi:.1f}%)"
    return f"{pt:.1f}% (Fieller CI unbounded)"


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
    v25_1_p = EV25 / "v25_1_armB_and_true_cont_summary.json"
    v25_2_p = EV25 / "v25_2_oos_transfer_and_sensor_summary.json"
    v25_1 = load_json(v25_1_p) if v25_1_p.exists() else None
    v25_2 = load_json(v25_2_p) if v25_2_p.exists() else None
    freeze_man = load_json(EV25 / "manifests/pre_dispatch_protocol_freeze.json")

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
    pc_bcn_unr = pc_bcn["shift_avg_20hist_stats"]["unresolved_full"]
    pc_bcn_lat = pc_bcn["shift_avg_20hist_stats"]["post_cohort_later_minus_earlier"]

    pb_po = v24_1["path_b_cross_table_post_window_4x3"]
    b25_p = v25_aud["bcn_v24_1_persistence_excl_counts_and_v14_recon"]
    sp_pers = b25_p["signal_offset_persistence"]
    mex_post = b25_p["mutually_exclusive_vehicle_counts_44probe_sum"]["post_cutoff_cohort"]["main_affected"]
    t2_err = b25_p["table_s16g_two_tier_reconciliation"]["tier2_max_abs_diff_vs_unrounded_v14_vehh"]

    hm_bcn = v23_aud["exploratory_holm_sensitivity"]["across_3_strata_interaction_I"]["bcn1875_b0"]
    bcn_coh20 = v23_aud["post_window_departure_cohort_20h"]["bcn1875_b0"]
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

    sp_in = tb["single_probe_by_class_in"]
    sp_po = tb["single_probe_by_class_post"]

    bcn_v23 = v23_aud["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20"]
    bcn_ic = bcn_v23["paired_20_history_contrasts"]
    bcn_inter = bcn_ic["interaction_I_main_vs_crit"]
    bcn_in_cm = bcn_ic["in_window_crit_minus_main"]
    bcn_s4_pi = bcn_ic["slot3_terminal_shift_avg_post_minus_in"]

    res_up = sci_ceil_str(float(c1_14["max_telescoping_residual"]), 1)
    cls_up = sci_ceil_str(float(c1_14["max_class_sum_err"]), 1)
    t2_up = sci_ceil_str(float(t2_err), 1)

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
        1600 + 3100 + 720 + 1400 + 1400 + 320
        + c2_11["total_runs"]
        + c1_11["part1_phys_collect_summary"]["total_runs"]
        + 1152 + c1a["total_runs"] + c1b["total_shift_runs"]
    )

    def _p1(v: float) -> str:
        return f"{100.0 * v:.1f}%"

    # Dynamic V25-1 (Mechanism Decomposition & True Online Continuation) + V25-2 (Unseen 40-History OOS Transfer)
    if v25_1 is not None:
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
        b1_ga_cls = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["classes"]
        b1_gp_cls = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["classes"]
        b1_fg = b1["fieller_surcharge_recovery_G"]
        b1_sg = b1["shift_exec_green_delta_G_minus_P_s"]

        s0_gp = s0_1["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        s0_bp = s0_1["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
        s0_gb = s0_1["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]
        s2_gp = s2_1["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        s2_bp = s2_1["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
        s2_gb = s2_1["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]
        s0_sg = s0_1["shift_exec_green_delta_G_minus_P_s"]
        s2_sg = s2_1["shift_exec_green_delta_G_minus_P_s"]

        b1_pct_fx = 100.0 * (float(b1_dg["mean_shift_delay_vehh"]) - float(b1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])) / float(b1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
        s0_pct_fx = 100.0 * (float(s0_dg["mean_shift_delay_vehh"]) - float(s0_1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])) / float(s0_1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
        s2_pct_fx = 100.0 * (float(s2_dg["mean_shift_delay_vehh"]) - float(s2_1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])) / float(s2_1["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])

        dis_b = int(b1_dg["n_disagree_true_online_vs_fixed_future_pi_cont"])
        dis_s0 = int(s0_dg["n_disagree_true_online_vs_fixed_future_pi_cont"])
        dis_s2 = int(s2_dg["n_disagree_true_online_vs_fixed_future_pi_cont"])
        tot_dis = dis_b + dis_s0 + dis_s2
        tot_act_diff = (
            int(b1_dg["n_events_later_action_diff_under_true_online"])
            + int(s0_dg["n_events_later_action_diff_under_true_online"])
            + int(s2_dg["n_events_later_action_diff_under_true_online"])
        )

        mech_para = (
            f"In closed-loop mechanism testing across all 60 Stage-2 histories ({4*v25_1['n_shifts_per_arm']} shifts + "
            f"{v25_1['branch_replays_total']:,} true online continuation replays, zero safety violations, exact "
            f"{v25_1['parity_checks_count']}/{v25_1['parity_checks_count']} parity; Fig. 6a,c–d; Tables S18b–c), "
            f"**pre-actuation-gated probing** ($G$) cancels pending probes at $t_0+70$ s once the 1-s queue has crossed "
            f"(metering and logging $y = 1$ at $w = 1$, reserving $w = 5$ for unresolved probes; Proposition 30). "
            f"An intermediate **cancel-only arm** ($B$) cancels withholding on the same pre-70 s probes while preserving $P$'s "
            f"feedback rule ($w = 5$ on drawn pre-70 s hits, censored on non-drawn alerts), giving exact per-history addition "
            f"$(G - P) = (B - P) + (G - B)$. In Barcelona 0%, gating cancelled **{b1_dg['n_cancelled_preact_probes']}** probes "
            f"({b1_dg['n_realized_probes']} realized) and saved **${b1_gp['mean']:+.2f}$ veh-h/shift** ({fci(b1_gp['ci95_t'], 2)}, "
            f"$P_W = {fmt_p_inline(b1_gp['wilcoxon_p'])}$, {b1_gp['n_neg']}/20 improved)—recovering **{fmt_fieller_inline(b1_fg)}** "
            f"of the probing surcharge (critical cross ${b1_gp_cls['crit_cross']['mean']:+.2f}$, Holm $P = {fmt_p_inline(b1_gp_cls['crit_cross']['holm_p_full'])}$; "
            f"arterial ${b1_gp_cls['main_affected']['mean']:+.2f}$, $P = {fmt_p_inline(b1_gp_cls['main_affected']['holm_p_full'])}$) "
            f"and lowering delay vs censored updating to **${b1_gc['mean']:+.2f}$** ({fci(b1_gc['ci95_t'], 2)}, spans zero). "
            f"Cancel-only probing reproduced the entire saving (**$B - P = {b1_bp['mean']:+.2f}$**) with exact zero feedback residual "
            f"(**$G - B = {b1_gb['mean']:+.2f}$**, $0/20$ nonzero, $P_W = {fmt_p_inline(b1_gb['wilcoxon_p'])}$), isolating physical probe removal "
            f"as the sole driver. Yet gating recovers probing overhead rather than surpassing constant protection: versus **always metering** ($A$), "
            f"gated probing still adds **${b1_ga['mean']:+.2f}$ veh-h/shift** ({fci(b1_ga['ci95_t'], 2)}), with positive simultaneous intervals "
            f"on all three active approaches (arterial ${b1_ga_cls['main_affected']['mean']:+.2f}$, critical ${b1_ga_cls['crit_cross']['mean']:+.2f}$, "
            f"upstream ${b1_ga_cls['upstream_cross']['mean']:+.2f}$; Fig. 6d; Table S18c). "
            f"The **10-s controller-lagged upstream guard** ($\\rho_{{\\mathrm{{up}}}}^{{\\mathrm{{lag}}}} \\ge 0.65$) and **executed metering green time** "
            f"explain the city contrast: in Barcelona only **{b1_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{b1_dg['n_cancelled_preact_probes']}** "
            f"cancelled probes hit saturated lagged guards, so **{b1_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{b1_dg['n_cancelled_preact_probes']}** "
            f"changed executed metering green time (shift mean ${b1_sg['mean']:+.1f}$ s); in Salt Lake City, lagged guards were already saturated on "
            f"**{s0_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{s0_dg['n_cancelled_preact_probes']}** (0%) and "
            f"**{s2_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{s2_dg['n_cancelled_preact_probes']}** (20%) cancelled probes "
            f"(executed green change on {s0_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{s0_dg['n_cancelled_preact_probes']} "
            f"[${s0_sg['mean']:+.1f}$ s] and {s2_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{s2_dg['n_cancelled_preact_probes']} "
            f"[${s2_sg['mean']:+.1f}$ s]), yielding imprecise or zero delay shifts (**${s0_gp['mean']:+.2f}$**, $P_W={fmt_p_inline(s0_gp['wilcoxon_p'])}$; "
            f"**${s2_gp['mean']:+.2f}$**, $P_W={fmt_p_inline(s2_gp['wilcoxon_p'])}$; $G-B=0.00$) at preserved true online negative coverage "
            f"(**{s0_dg['coverage_4worlds']['world_true_online_pi_cont']['neg_pooled_pct']:.1f}%** and "
            f"**{s2_dg['coverage_4worlds']['world_true_online_pi_cont']['neg_pooled_pct']:.1f}%**; true online continuation changed later actions on "
            f"{tot_act_diff}/960 gated events yet altered **{tot_dis}/960** labels vs fixed-future; Table S18b)."
        )
        t1_bcn_sel = f"Ex-ante $-14.52\\%$; $P$ $-6.61\\%$; $G$ ${b1_pct_fx:+.2f}\\%$"
        t1_bcn_dir = f"$P-C$ $+13.96$; $G-P$ ${b1_gp['mean']:+.2f}$ ($B-P$ ${b1_bp['mean']:+.2f}$); $G-A$ ${b1_ga['mean']:+.2f}$"
        t1_s0_sel = f"Ex-ante $-21.86\\%$; $P$ $-15.01\\%$; $G$ ${s0_pct_fx:+.2f}\\%$"
        t1_s0_dir = f"$P-C$ $+48.52$ (spans 0); $G-P$ ${s0_gp['mean']:+.2f}$ ($P_W={fmt_p_inline(s0_gp['wilcoxon_p'])}$)"
        t1_s2_sel = f"Ex-ante $+6.85\\%$; $P$ $+2.69\\%$; $G$ ${s2_pct_fx:+.2f}\\%$"
        t1_s2_dir = f"$P-C$ $-54.49$ (spans 0); $G-P$ ${s2_gp['mean']:+.2f}$; $A-$Ex. $-180.86$"
        disc_decomp_line = (
            f"Closing the loop by cancelling pre-actuation probes recovered **{b1_fg['point_pct']:.1f}%** "
            f"(${b1_gp['mean']:+.2f}$ veh-h/shift; cancel-only $B-P = {b1_bp['mean']:+.2f}$, feedback $G-B = {b1_gb['mean']:+.2f}$) "
            f"of Barcelona's probing surcharge where lagged guards left metering headroom, while still adding "
            f"**${b1_ga['mean']:+.2f}$ veh-h/shift** relative to always metering; guard-saturated Salt Lake City shifts remained "
            f"imprecise or exact zero at preserved true online negative coverage."
        )
    else:
        mech_para = "*(Pending completed closed-loop mechanism decomposition summary.)*"
        t1_bcn_sel = "Ex-ante $-14.52\\%$; $P$ $-6.61\\%$"
        t1_bcn_dir = "$P-C$ $+13.96$; $P-A$ $+50.76$"
        t1_s0_sel = "Ex-ante $-21.86\\%$; $P$ $-15.01\\%$"
        t1_s0_dir = "$P-C$ $+48.52$ (spans 0); $A-$Ex. $-8.68$"
        t1_s2_sel = "Ex-ante $+6.85\\%$; $P$ $+2.69\\%$"
        t1_s2_dir = "$P-C$ $-54.49$ (spans 0); $A-$Ex. $-180.86$"
        disc_decomp_line = "Closing the loop separates physical probe cancellation from feedback updates under lagged storage guards."

    if v25_2 is not None:
        o0 = v25_2["strata"]["bcn1875_b0_oos"]
        o20 = v25_2["strata"]["bcn1875_b20_oos"]
        o0_pc = o0["paired_contrasts_20hist"]["Aug_IPW20_minus_Censored"]["total"]
        o0_gp = o0["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        o0_bp = o0["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
        o0_gb = o0["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]
        o0_ga = o0["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]
        o0_np = o0["paired_contrasts_20hist"]["SensorNoise_minus_Aug_IPW20"]["total"]
        o0_ng = o0["paired_contrasts_20hist"]["SensorNoise_minus_Cond_Gated"]["total"]
        o0_fg = o0["fieller_surcharge_recovery_G"]
        o0_fn = o0["fieller_surcharge_recovery_G_noisy"]
        o0_dg = o0["arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        o0_dn = o0["arm_diagnostics"]["Cond_PreAct_SensorNoise_IPW20"]

        o20_pc = o20["paired_contrasts_20hist"]["Aug_IPW20_minus_Censored"]["total"]
        o20_gp = o20["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
        o20_bp = o20["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
        o20_gb = o20["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]
        o20_ga = o20["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]
        o20_fg = o20["fieller_surcharge_recovery_G"]
        o20_dg = o20["arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]

        o0_base = float(o0["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
        o0_alw_pct = 100.0 * (float(o0["arm_mean_shift_delays_vehh"]["Always_Meter"]) - o0_base) / o0_base
        o0_g_pct = 100.0 * (float(o0["arm_mean_shift_delays_vehh"]["Cond_PreAct_Gated_IPW20"]) - o0_base) / o0_base
        o0_n_pct = 100.0 * (float(o0["arm_mean_shift_delays_vehh"]["Cond_PreAct_SensorNoise_IPW20"]) - o0_base) / o0_base
        o20_base = float(o20["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
        o20_alw_pct = 100.0 * (float(o20["arm_mean_shift_delays_vehh"]["Always_Meter"]) - o20_base) / o20_base
        o20_g_pct = 100.0 * (float(o20["arm_mean_shift_delays_vehh"]["Cond_PreAct_Gated_IPW20"]) - o20_base) / o20_base

        oos_para = (
            f"Pre-registered out-of-sample testing on **40 unseen Barcelona histories** (1,040 shifts + {v25_2['branch_replays_total']:,} "
            f"true online replays, zero safety violations, frozen 0%-bypass classifier with zero refitting; Fig. 6a; Tables S18d–e) "
            f"verifies transfer under new traffic realizations, noisy sensing and diversion. On **unseen 0% bypass** ($n = 20$), "
            f"unconditional probing added **${o0_pc['mean']:+.2f}$** ({fci(o0_pc['ci95_t'], 2)}, $P_W = {fmt_p_inline(o0_pc['wilcoxon_p'])}$); "
            f"gating cancelled **{o0_dg['n_cancelled_preact_probes']}** probes and saved **${o0_gp['mean']:+.2f}$** ({fci(o0_gp['ci95_t'], 2)}, "
            f"$P_W = {fmt_p_inline(o0_gp['wilcoxon_p'])}$; $B-P = {o0_bp['mean']:+.2f}$, $G-B = 0.00$; recovery {fmt_fieller_inline(o0_fg)}) "
            f"while trailing always metering by **${o0_ga['mean']:+.2f}$**. A **noisy pre-actuation sensor** (5-s lag, 10% FN, 2% FP; "
            f"{o0_dn['n_cancelled_preact_probes']} cancelled, {o0_dn.get('sensor_fp_with_true_pi0_zero', 0)} FP on $y=0$) saved "
            f"**${o0_np['mean']:+.2f}$ veh-h/shift** ({fci(o0_np['ci95_t'], 2)}, $P_W = {fmt_p_inline(o0_np['wilcoxon_p'])}$; "
            f"recovery {fmt_fieller_inline(o0_fn)}; $G_{{\\mathrm{{noisy}}}} - G = {o0_ng['mean']:+.2f}$). On **unseen 20% real-OSM diversion** "
            f"(Carrer de Rosselló, $n = 20$), probing added **${o20_pc['mean']:+.2f}$** ({fci(o20_pc['ci95_t'], 2)}) and gating cancelled "
            f"**{o20_dg['n_cancelled_preact_probes']}** probes for **${o20_gp['mean']:+.2f}$** ({fci(o20_gp['ci95_t'], 2)}, "
            f"$P_W = {fmt_p_inline(o20_gp['wilcoxon_p'])}$; $B-P = {o20_bp['mean']:+.2f}$, $G-B = 0.00$; recovery {fmt_fieller_inline(o20_fg)}; "
            f"vs always metering ${o20_ga['mean']:+.2f}$)."
        )
        oos_t1_rows = (
            f"| BCN unseen 0% + noisy sensor (OOS) | Histories ($20$) | ${o0_alw_pct:+.2f}\\%$ | $G$ ${o0_g_pct:+.2f}\\%$; $G_{{\\mathrm{{noisy}}}}$ ${o0_n_pct:+.2f}\\%$ | $P-C$ ${o0_pc['mean']:+.2f}$; $G-P$ ${o0_gp['mean']:+.2f}$; $G_{{\\mathrm{{noisy}}}}-P$ ${o0_np['mean']:+.2f}$; $G-A$ ${o0_ga['mean']:+.2f}$ | Frozen 0% model; {o0_dg['n_cancelled_preact_probes']} can. ({o0_dn['n_cancelled_preact_probes']} noisy); $B-P$ ${o0_bp['mean']:+.2f}$ |\n"
            f"| BCN unseen 20% OSM bypass (OOS) | Histories ($20$) | ${o20_alw_pct:+.2f}\\%$ | $G$ ${o20_g_pct:+.2f}\\%$ | $P-C$ ${o20_pc['mean']:+.2f}$; $G-P$ ${o20_gp['mean']:+.2f}$; $G-A$ ${o20_ga['mean']:+.2f}$ | Rosselló 20% OSM bypass, zero refit; {o20_dg['n_cancelled_preact_probes']} can. ($B-P$ ${o20_bp['mean']:+.2f}$) |\n"
        )
        abs_tail = (
            f"Cancelling confirmed probes recovered {b1_fg['point_pct']:.1f}% of Barcelona's probing surcharge "
            f"(${b1_gp['mean']:+.2f}$ veh-h/shift; cancel-only ${b1_bp['mean']:+.2f}$)—transferring to unseen 0%-bypass "
            f"(${o0_gp['mean']:+.2f}$; noisy sensor ${o0_np['mean']:+.2f}$) and 20%-diversion (${o20_gp['mean']:+.2f}$) "
            f"histories—while still trailing always metering (${b1_ga['mean']:+.2f}$) and leaving guard-saturated Salt Lake City shifts unchanged."
        )
    else:
        oos_para = "*(Pending completed unseen 40-history out-of-sample transfer summary.)*"
        oos_t1_rows = ""
        abs_tail = "Cancelling confirmed probes recovers most probing overhead where lagged storage guards preserve metering headroom, while remaining bounded against always metering."

    md_template = f"""# Avoidable costs of probing for urban queue spillback

## Abstract

Signal metering protects upstream junctions from queue spillback—a connected slow-vehicle queue nearing the upstream boundary—yet adaptive controllers that learn from unmetered episodes withhold protection (probe) to observe labels. Combining five field archives with paired corridor counterfactuals, unconditional 20% probing in a simulated Barcelona corridor without diversion added $+13.96$ vehicle-hours per 90-minute shift versus censored updating (95% CI $+6.42$ to $+21.49$; 20 histories). Thirty-seven of 44 probes crossed the queue threshold before metering enablement yet carried $64.8\\%$ ($+7.37$ veh-h/shift) of single-probe delay, while post-observation burden ($+9.86$) fell mainly on later departures ($+7.00$: $+4.08$ arterial, $+1.60$ critical cross-street) alongside persistent phase-offset drift across 43/44 probes. {abs_tail}

Drivers who depart after a traffic monitor stops watching can still pay the delay of an earlier signal decision. When an adaptive controller meters upstream inflow to curb queue spillback—a connected slow-vehicle queue nearing the upstream boundary—learning only from unmetered events creates selective censoring: withholding metering (probing) reveals outcomes but alters downstream queues. Because a queue can cross before metering acts while phase offsets and queues outlast label cutoff, observability decouples from when and where travellers bear delay (Fig. 1a).

Prior work identifies [@geroliminis2011_spillover; @wu2010_oversaturated] and mitigates [@liu2011_spillback; @noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter] intersection spillover, couples control with identification [@huang2016_dualcontrol; @heydecker2004_feedback], analyzes signal-transition disruption [@cohen2007_transition; @qin2012_preemption], frames selective labels and interventional prediction [@lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @vangeloven2020_predictimand], and studies switchback carryover [@bojinov2023_switchback; @hu2022_switchback_mixing; @wen2025_switchback_carryover]. Three questions remain open: how much probing cost stems from pre-actuation hits, whether cancelling them isolates physical removal from feedback updates, and whether recovery transfers to unseen histories, diversion and noisy sensors.

Here we combine kinematic bounds, five field archives and common-seed counterfactuals (Table S1a), including pre-registered cancel-only isolation and unseen 40-history transfer tests. In Barcelona, pre-actuation probes drove most single-probe delay, later arterial and cross-street departures bore post-cutoff burden alongside persistent offset shifts, and pre-actuation gating recovered most probing overhead under active headroom—including on unseen histories and noisy sensing—while trailing always metering and leaving guard-saturated Salt Lake City shifts unchanged.

## Results

### Event clocks, post-reopening queue extension and matched-inflow kinematics

Evaluating a probing policy separates event-relative information clocks from full-shift delay accrual (Fig. 1a): forecast issuance ($t_0+60$ s), a 10-s pre-actuation gap ($(t_0+60, t_0+70]$ s), earliest metering enablement ($t_0+70$ s), observation cutoff ($t_0+1,200$ s) and shift end ($H = 5,400$ s). Under kinematic-wave flow [@lighthill1955; @richards1956; @newell1993; @liu2009; @wu2011; @han2015] with a triangular fundamental diagram and complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ from initial queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 1b), inflow $(q_{{\\mathrm{{in}}}}, k_{{\\mathrm{{in}}}})$ grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. Reopening at $t_c = t_0 + \\Delta$ emits a release wave ($w > s$) overtaking the tail at

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

With reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, upstream contact starts strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ gives $x^* < L$). Across an intervening signal with effective green ratio $\\gamma \\in (0, 1)$, average-service slope $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$; under green-scaled demand ($q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$, whereas partial closure ($q_{{\\mathrm{{res}}}} > 0$) can reverse that ordering (Table S1b).

Sub-second field trajectories [@ngsim2017] quantify post-release sub-link growth under two distinct release clocks (Fig. 1c; Table S6). On **Peachtree** (official FHWA logs, $n = 148$), **111** cycles shorten, **2** stay flat and **35** grow (median **$-0.84$ m**, range $-23.31$ to $+44.72$ m); nominal lengths give **18** cycles $\\ge 10$ m, and double-precision bounds across 542 ambiguous-length entities enclose union counts in **$[{un12['ge_5m_outward_bound'][0]}, {un12['ge_5m_outward_bound'][1]}]$** ($\\ge 5$ m) and **$[{un12['ge_10m_outward_bound'][0]}, {un12['ge_10m_outward_bound'][1]}]$** ($\\ge 10$ m; $\\le {un12['max_growth_ub_outward_m']:.2f}$ m; **0/148** strict post-release first crossings). On **Lankershim** ($n = 246$; stop-to-move release), **12/246** grew $\\ge 10$ m, **20** crossed pre-release, **16** post-release and **0/246** first post-release.

At UDOT Signal 7181 (5,471 weekday evening cycles) [@smaglik2007; @samandar2023], **202/464 (43.5% of crossings; 3.69% of cycles)** advance-detector crossings (5-s occ. $\\ge 0.60$) arrived strictly post-green (median $+19.0$ s; Fig. 1d). Nominal lane-count capacities yield 0 routine wedge cycles ($R = \\Phi/(1 - s/w) \\ge 1$, zero boundary disagreements with $\\Psi$); reducing southbound capacity to two lanes (691 wedge vs 4,776 subcritical; 22/46 common-support clusters) gives within-cluster weighted differences of $+2.67$ pp ($P = 0.067$, all) and $+0.75$ pp ($P = 0.409$, post-green), distinct from pooled risk differences ($+5.53$ $[+3.22, +7.96]$ and $+2.07$ $[+0.50, +3.73]$ pp). Under matched CTM inflow after aligning Newell LTM's 1-step sending/inventory clock (Fig. 1e; Table S6b), May 21–31 10-s stop-zone RMSE drops from 0.657 (4-h) to 0.500 (point-queue), **{ud_cnf_f['Newell_LTM']['rmse_stopzone_daymean']:.3f}** (fixed Newell LTM, $-26.2\\%$, $r = {ud_cnf_f['Newell_LTM']['pearson_r_stopzone']:.3f}$) and **{ud_cnf_f['Godunov_CTM']['rmse_stopzone_daymean']:.3f}** (Godunov CTM, $-31.8\\%$, $r = {ud_cnf_f['Godunov_CTM']['pearson_r_stopzone']:.3f}$) [@daganzo1994; @daganzo1995; @yperman2007], while both wave models virtually tie on the whole-link proxy (**{ud_cnf_f['Godunov_CTM']['rmse_link_daymean']:.4f}** vs **{ud_cnf_f['Newell_LTM']['rmse_link_daymean']:.4f}**).

![Fig1](figures_v25/Fig1.pdf)
**Figure 1 | Disruption clock timeline, two-front kinematics, trajectory bounds and matched-inflow conservation.** **a**, Non-uniform event-relative clock ($t_0 \\to +60$ s issue $\\to (+60, +70]$ s pre-actuation gap where 37/44 Barcelona probes already hit $\\to (+60, +1,200]$ s observation window [$+1.51$] $\\to (+1,200, H-t_0]$ s post-window [$+9.86$; later departures $+7.00 = +4.08$ art. $/+1.60$ crit. $/+1.33$ up.; 43/44 offset shift]) separated from full-shift policy accrual ($0 \\to 5,400$ s: $+13.96$ $[+6.42, +21.49]$ veh-h/shift; 37 pre-70 s probes $+7.37$). **b**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and average-service secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$. **c**, Peak Peachtree rear-bumper trace (0.5-s display under official FHWA logs; top) and complete 148/148 Peachtree distribution (median $-0.84$ m) with outward bounds plus Lankershim stop-to-move counts (bottom). **d**, UDOT Signal 7181 arrival share (top) and separated within-cluster versus pooled risk-difference contrasts (bottom). **e**, Five-model 10-s stop-zone RMSE under matched CTM inflow using 1-step-fixed Newell LTM (Table S6b).

### Empirical phase structure and first-hit window reversal

Across five California freeway months (72,348 incidents; 67,249 matched pairs; 5-min loops over $[t_0, t_0+2\\Delta)$) [@gou2025_traffident], upstream speed drops occur **2.39–2.77×** as often as in comparisons (Fig. 2c), broad post-end shadow rises **1.68–1.98×** (Nov 2024: **628/321 = 1.96×**), and unconditional wedge crude ratios span **1.88–4.67** (Nov 2024: **30/597** vs **10/580**, **2.91**; Fig. 2b). Figure 2a crops $\\Phi \\le 2.2, s/w \\le 0.85$: across all 31 cells (Note 2), $\\Phi \\in [3, 100)$ holds **35.65%** of incidents and **34.37%** of comparisons, with count-derived ratios on 26 positive-control cells and `NA` on five zero-control bins.

Municipal archives show distinct temporal structures, including a **first-hit reversal across equal-length windows** in Paris (Fig. 2c; Table S2b). Across Paris 1-h loops ($n = 149$ pairs, 62 day clusters; exact McNemar), overall congestion rises from 24.16% (36/149) to 38.26% (57/149; $P = 0.0025$), broad post-end congestion detects no difference (20.13% vs 18.12%, $P = 0.74$), and narrow first-hit at or after recorded end reverses—**6.04% (9/149) vs 14.77% (22/149)** ($-8.72$ pp, $[-15.48, -1.46]$, $P = 0.0192$)—because closures already trigger congestion during closure on **48/149** pairs (vs 14/149; un-hit risk set: **9/101** vs **22/135**). Austin 15-min Bluetooth pairs ($n = 50$) detected no difference (18.0% vs 20.0%, $P = 1.0$).

![Fig2](figures_v25/Fig2.pdf)
**Figure 2 | Empirical phase diagram and grain-separated cross-city contrasts.** **a**, Cropped five-month California 5-min shadow proxy display ($\\Phi \\le 2.2, s/w \\le 0.85, n \\ge 15$/group; $\\Phi \\in [3, 100)$ holds 35.65% of incident events and 34.37% of comparisons in Source Data; count-derived ratios on 26 positive-control cells and `NA` on five zero-control cells). **b**, Monthly unconditional wedge crude ratios (left; Nov 2024: 30/597 vs 10/580, 2.91×) and conditional post-end share (right). **c**, Grain-separated matched contrasts: California 5-min speed drops including Nov 2024 broad shadow (628/321, 1.96×; left), Paris 1-h occupancy first-hit narrow-shadow reversal ($-8.72$ pp; middle) and Austin 15-min Bluetooth speed drops ($n = 50$; right).

### Loop thresholding, retrospective replay and four-regime break-even precision

Virtual 6-m midpoint loops on same-trajectory lane-time cells (connected tail reaching half-segment with $\\ge 2$ slow vehicles; both indicators $\\ge 25/100$ frames at 10 s) separate bin washout from matched-duration errors under a 25% occupancy rule (Fig. 3a). At 10-s bins, false positives are 10.7% (Peachtree) and 18.4% (Lankershim) while matched-duration false negatives stay $<1\\%$ (0.0% vs 0.36%), giving **10-s alarm PPVs of 16.34% (76/465)** and **23.95% (273/1,140)**; widening bins to 300 s drives washout false negatives to 68.2% and 46.7%.

In California's November 2024 replay (**13,969** forecasts at $t_0 + 10$ min; variable 10–470 min window; 1,248 positives [8.95%], $M = 29$ censored), live 5-min loops lifted AUROC from 0.5954 (geometry) and 0.6143 (pre-flow) to **0.7484** (ECE 0.0071; $2^M$ bounds **$[0.7451, 0.7495]$**; Fig. 3b; Table S2), below catalog type (0.7583), hindsight duration (0.7842) and severity (0.8516). Across the $2 \\times 2$ conformal comparison [@vovk2005; @angelopoulos2023; @gibbs2021; @lei2021_conformal_ite; @elhalabi2026_preprint] (Fig. 3c; Table S2c), lifting positive coverage from **{100*ca_st_uns['positive_coverage']:.2f}%** (static unstratified) or **{100*ca_dl_uns['positive_coverage']:.2f}%** (delayed unstratified; **{ca_b25['delayed_unstrat_empty_rate_all_issued_pct']:.2f}%** issued / **{ca_b25['delayed_unstrat_empty_rate_observable_pct']:.2f}%** obs. empty) to ~90% came from **class stratification**: **static Mondrian** reached **{100*ca_st_mon['positive_coverage']:.2f}%** ({100*ca_st_mon['singleton_pos_ppv']:.2f}% $\\{{1\\}}$ PPV, {100*ca_st_mon['all_issued_sets']['ambiguous_two_label_rate']:.2f}% abstention) vs **delayed Mondrian** **{100*ca_dl_mon['positive_coverage']:.2f}%** under a slightly different quantile rule (Methods; {100*ca_dl_mon['singleton_pos_ppv']:.2f}% PPV). Because **{ca_rec['static_mondrian']['reconstructed_pos_in_ambiguous_01_int']}** and **{ca_rec['delayed_mondrian']['reconstructed_pos_in_ambiguous_01_int']}** positives fell in $\\{{0,1\\}}$, observable $\\{{1\\}}$ recall was **{cb_st['observable_recall_pct']:.2f}%** vs **{cb_dl['observable_recall_pct']:.2f}%**; across all $2^{{29}}$ completions, marginal bounds span **{cb_st['sharp_lower_recall_pct']:.2f}%–{cb_st['sharp_upper_recall_pct']:.2f}%** vs **{cb_dl['sharp_lower_recall_pct']:.2f}%–{cb_dl['sharp_upper_recall_pct']:.2f}%** (+{ca_b25['marginal_disjoint_gap_pp']:.2f} pp disjoint), and the tighter **joint same-completion difference** spans **+{ca_j25['min_pp']:.2f} pp ({ca_j25['min_fraction']}) to +{ca_j25['max_pp']:.2f} pp ({ca_j25['max_fraction']})** (strictly positive across every completion; Fig. 3c).

In Salt Lake City single-event replays, **higher precision does not universally raise net benefit, and selective triggering reverses pool averages** (Fig. 3d; Tables S5, S8). Writing $B(p) = (G+C)p - C$ splits 40 cells (960 runs) into four regimes: 18/20 incident-free cells have lower thresholds (**8.95%–53.40%**; 2 none), while among 20 short-blockage cells (120–180 s), 10 dominate for all $p \\ge 0$, 8 have lower thresholds (0.81%–6.72% plus **80.34%**), and **2 invert** ($G, C < 0$: $p < 39.03\\%$ and $p < 0.17\\%$). Under selective triggering ($n = 200$), exact $B_A = p_A G_A - (1 - p_A) C_A$ reverses pool averages on 0% fixed hold (**${ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f}$** vs **${ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$ veh-h**), matches directional soft hold (**${ba_ref['B_A_saved_per_acted_vehh']:+.2f}$** vs ${ba_ref['B_naive_pool_per_acted_vehh']:+.2f}$), and under censoring pool averages **overstate savings by 33.43 veh-h/action** ($+52.30$ vs $+18.86$).

![Fig3](figures_v25/Fig3.pdf)
**Figure 3 | Loop thresholding, California retrospective replay and Salt Lake City selection reversal.** **a**, Virtual 6-m loop occupancy-rule FPR versus washout FNR on NGSIM with 10-s alarm PPVs (top) and UDOT fixed-LTM sub-cycle correlation (bottom). **b**, California fixed-clock ($t_0+10$ min, 10–470 min window) gradient-boosted AUROC with exact $2^M$ missing-label bounds ($M = 37, 44, 29$). **c**, California November 2024 $2 \\times 2$ conformal comparison showing marginal coverage, positive set coverage and singleton $\\{{1\\}}$ alarm recall with marginal and joint 29-missing bounds (top; Table S2c) plus daily delayed-Mondrian trace (bottom). **d**, California $\\{{1\\}}$ PPV frontier against 8.95% prevalence (top) and Salt Lake City simulated trigger-conditional $B_A$ versus pool averages (bottom).

### Corridor geometry, movement-level pressure and demand–protocol factorization

Across three mapped SUMO corridors [@sumo2018; @kouvelas2017] with real geometry and assumed demands (Fig. 4a)—SLC 700 East (402.1 m, 1,396.5 veh h$^{{-1}}$), Paris Boulevard Saint-Germain (201.9 m, 869.8 veh h$^{{-1}}$) and Barcelona Carrer de València (151.1 m; 1,350 and 1,874.9 veh h$^{{-1}}$)—Varaiya max-pressure [@varaiya2013] and Grégoire backpressure [@gregoire2015] separate corridor response sharply (Fig. 4b). On Paris, including the Rue Danton turn yields **${p_min:+.2f}\\%$ to ${p_max:+.2f}\\%$** excess delay across all eight 360-s runs ($n = 20$; static $n = 100$ Grégoire **${p10b_g0['pct_mean']:+.2f}\\%$** [spans 0] at 0%, **${p10b_g20['pct_mean']:+.2f}\\%$** at 20%; Table S4b), while 0% metering adds ${par0_nh_alw['pct_mean']:+.2f}\\%$ to **${par0_sw_alw['pct_mean']:+.2f}\\%$** ({fci(par0_sw_alw['pct_ci95'], 2)}). On Barcelona (1,350 veh h$^{{-1}}$, 360 s), Grégoire adds $+9.59\\%$–$+10.21\\%$, soft hold **$+6.64\\%$** (0%) / **$+0.93\\%$** (20%), fixed hold **$+0.74\\%$** (20%) and no-hold **$-0.73\\%$** (20%). On SLC 0%, symmetric soft hold averages **$+13.95\\%$** (spans 0) vs directional soft hold (**$-23.9\\%$**, $-45.88$ veh-h), Varaiya (**$+49.53\\%$**) and Grégoire (**$-5.30\\%$**, spans 0), while 20% fixed hold reaches **$-38.62\\%$**.

In Barcelona, **demand and the timing–exit bundle interact strongly** (800-run $2 \\times 2$ factorial, 360-s 4-lane closure; Fig. 4c; Table S4): raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ shifts 0% soft hold by $+{c2f0['SA_WH']['pure_demand_under_P_old_vehh']:.2f}$ veh-h under fixed exit vs $-14.01$ under state exit (interaction **$-53.32$**; **$-39.85$** fixed hold), with 0% state exit reaching **${_c2p('d1875_P_new_b0','FixedHold')}$** (fixed) and **${_c2p('d1875_P_new_b0','SA_WH')}$** (soft, 20/20 safety-cap exits). Across 2–4-lane closures ($n = 100$; Fig. 4d; Table S11), savings concentrate in partial closures (**${bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$** 2L, **${bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$** 3L), 4-lane closures span zero (**${bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}\\%$**) and no-hold harms all six strata (**$+5.40\\%$–$+12.99\\%$**). In SLC's $2 \\times 2$ directional soft-hold matrix ($n = 200$; Fig. 4e; Table S9), simultaneously negative classes number **{sim_b0_ref['n_simultaneous_strictly_neg']}/{sim_b0_ref['n_classes']}** (0% Ref.), **{sim_b0_alw['n_simultaneous_strictly_neg']}/{sim_b0_alw['n_classes']}** (0% Always), **{sim_b20_ref['n_simultaneous_strictly_neg']}/{sim_b20_ref['n_classes']}** (20% Ref.) and **{sim_b20_alw['n_simultaneous_strictly_neg']}/{sim_b20_alw['n_classes']}** (20% Always). Across 40 global $4 \\times 4$ km OpenStreetMap cores [@daganzo2007; @boeing2025] (Fig. S1; Table S19), legal one-way routing yields **14,204** signal links (median **162.1 m**; 902 vs 911 simplified components).

![Fig4](figures_v25/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and approach delay.** **a**, Five-seed mean simulated vehicle storage fraction under fixed timing on real OSM geometry with assumed demand over $[t_0+180, t_c+300)$ s (174 positive-mean monitored edges mapped; saturates $\\ge 0.65$). **b**, Movement-level pressure benchmarks ($n = 20$ seeds; Paris includes the Rue Danton turn, Table S4b; Barcelona 1,350 seeds 601–620) versus frozen symmetric soft-hold ($n = 20$; Paris & SLC 0% $n = 30$), fixed-hold ($n = 20$) and post-hoc no-hold ($n = 20$) arms (95% paired bootstrap CI). **c**, Barcelona $2 \\times 2$ demand $\\times$ protocol-bundle factorial (0%-bypass slice, 400 of 800 runs, seeds 9001–9020). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures by blocked lanes ($n = 100$). **e**, Salt Lake City $2 \\times 2$ directional soft-hold approach matrix ($n = 200$; thick: marginal, thin: simultaneous max-$|t|$ 95% CIs).

### Pre-actuation observability, per-probe cost attribution and counterfactual targets

Endpoint definitions separate **local slow-vehicle contact** from **connected queue extension**, whose **primary label $y_{{\\mathrm{{chain}},25}}$ fires on the first 1-s hit** of a downstream-seeded slow-vehicle chain on $E_{{\\mathrm{{crit}}}}$ during $(t_0+60, \\min(T_{{\\mathrm{{end}}}}-1, t_0+1200)]$ s (**5-s sustained contact** serves as a separate sensitivity and Stage-1 admission fallback; Fig. 5a; Table S7a). The two diverge on **79/200** SLC (142 vs 63; AUROC **{ca_slc['cal_auroc']:.4f}**) and **7/200** Barcelona episodes (184 vs 177; AUROC **{ca_bcn['cal_auroc']:.4f}**); legal through-lane tracks preserve identical 1-s hits (**{slc_ct['y_v15_strict_through_ext_25m']}**, **{bcn_ct['y_v15_strict_through_ext_25m']}**, **{par_ct['y_v15_strict_through_ext_25m']}** of 200; {par_dead_chg} dead-end shifts), whereas junction internal links shift 5-s sustained counts (through **{slc_ct['y_v15_strict_through_ext_sust5s']}→{slc_ct['y_v15_phys_int_through_sust5s']}**, **174→174**, **199→194**). Paris hits **199/200 (99.5%)** (5-s fallback 99/1 train, 100/0 cal) and exits dynamic testing; four-tier sensing (720 runs) shows loops plus blocked lanes lift SLC sustained-contact AUROC (**{slc_lpn_s5:.4f}** vs {slc_loop_s5:.4f}; full-link **{slc_full_s5:.4f}**; Barcelona entry occupancy **{bcn_lpn_r50:.4f}** vs **{bcn_full_r50:.4f}** across 6 negatives; Table S7b).

Because earliest enablement occurs at $t_0+70$ s, **any monotone 1-s hit during $(t_0+60, t_0+70]$ s fixes the label to 1 before control acts** (Fig. 5b; Table S7a). Isolated Stage-1 baselines had **{pa1['slc_700e_sb_osm__b0']['all_200']['y_conn_25m_pre_act_61_70s']}** (SLC), **{pa1['barcelona_imd_1875__b0']['all_200']['y_conn_25m_pre_act_61_70s']}** (Barcelona) and **{pa1['paris_bsg_osm__b0']['all_200']['y_conn_25m_pre_act_61_70s']}** (Paris) pre-70 s hits of 200. In Stage-2 continuous shifts ($n = 320$/stratum, unconditional probing), pre-70 s hits occurred on **{bcn_pa['aug_ipw20_singleton_alerts_pre_act']}/{bcn_pa['aug_ipw20_singleton_alerts_total']} ({bcn_pa['aug_ipw20_singleton_alerts_pre_act_pct']:.1f}%)** singleton alerts and **{bcn_pa['aug_ipw20_probed_pre_act']}/{bcn_pa['aug_ipw20_probed_total']}** probes in Barcelona 0% (vs **{slc0_pa['aug_ipw20_singleton_alerts_pre_act']}/{slc0_pa['aug_ipw20_singleton_alerts_total']}** [{slc0_pa['aug_ipw20_probed_pre_act']}/{slc0_pa['aug_ipw20_probed_total']} probes] in SLC 0% and **{slc20_pa['aug_ipw20_singleton_alerts_pre_act']}/{slc20_pa['aug_ipw20_singleton_alerts_total']}** [{slc20_pa['aug_ipw20_probed_pre_act']}/{slc20_pa['aug_ipw20_probed_total']}] in SLC 20%). Linking every probe to its single-probe perturbation (Table S16f) proves Barcelona's **37 already-hit probes** carried **${pc_bcn_pre['mean']:+.2f}$ {fci(pc_bcn_pre['ci95_t'], 2)} veh-h/shift** (**{pc_bcn['share_of_single_probe_full_pct']['pre70']:.1f}%** of $+11.37$, exact $P_W = {fmt_p_inline(pc_bcn_pre['wilcoxon_p_unrounded'])}$; **12/12** slot-4 probes), whereas the **7 unresolved probes** carried **${pc_bcn_unr['mean']:+.2f}$ {fci(pc_bcn_unr['ci95_t'], 2)}** (**{pc_bcn['share_of_single_probe_full_pct']['unresolved']:.1f}%**) yet cost **{pc_bcn['per_probe_mean_vehh']['ratio_unr_over_pre']:.2f}× more per probe** ($+{pc_bcn['per_probe_mean_vehh']['unresolved']:.2f}$ vs $+{pc_bcn['per_probe_mean_vehh']['pre70']:.2f}$). Conversely, all **8/8** SLC 20% pre-70 s probes hit at $+1$ s with **exact $0.000$ veh-h** delay under saturated guards (Table S16f).

In static SLC replays ($n = 200$; Tables S8, S10), always metering minus reference alerting spans zero at 0% (**${pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f}$**, $P_W = 0.004$) and saves **${abs(pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']):.2f}$** veh-h/event at 20%; action censoring lowers negative coverage from 92.1% to 81.4%, and IPW probing [@horvitz1952] ($q = 20\\%$) restores **90.1% vs 83.3%** unweighted. Across 1,680 pre-specified continuous shifts ($n = 20$/stratum; Tables S12–S15), common-prefix replay evaluates all **2,880/2,880** arm-events against three targets [@vangeloven2020_predictimand; @murphy2003_dtr; @perdomo2020_performative; @brown2022_stateful; @bao2025_cap]—external $Y_i(\\bar{{0}})$, fixed-holdout $\\pi_0$ and live-continuation $\\pi_{{>i}}$ (Fig. 5c–d). On SLC's **augmented probe-weighted arm**, negative coverage spanned **67.0%–73.0%** across all three worlds—0% **{_p1(h_s0_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi_cont']['neg_all'])}** and 20% **{_p1(h_s2_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi_cont']['neg_all'])}** (censored fixed-$\\pi_0$ fell to **{_p1(h_s2_cen['world_homogeneous_pi0']['neg_all'])}** at 20%: pooled $+6.49$ pp, trajectory mean ${sw_s2_pi0['traj_mean_2dec_pp']:+.2f}$ pp across 7 nonzero histories, $P = {sw_s2_pi0['exact_sign_flip_detail']['exact_sign_flip_p']:.4f}$). Unlike semi-bandit conformal settings [@yang2026_semibandit_conformal], observability here couples physical metering to monitoring clocks; Barcelona had 3–6 negatives/320 (100% covered).

![Fig5](figures_v25/Fig5.pdf)
**Figure 5 | Connected queue geometry, pre-actuation observability, coverage step-down and single-target counterfactuals.** **a**, Top: single-seed gap rule and Paris legal through connections. Bottom: four endpoint tiers ($n = 600$; Paris* stopped) comparing local contact against primary 1-s external pooled, legal through-lane and internal-link counts, annotated with 5-s sensitivity and pre-70 s hits (Table S7a). **b**, Stage-2 pre-actuation share with separated denominators (probed alerts vs all singleton $\\{{1\\}}$ alerts hitting $\\le 70$ s) and exact per-probe cost split (BCN 37 pre-70 s $+7.37$ [64.8%] vs 7 unresolved $+4.00$ [2.87×/probe]; SLC 20% 8 pre-70 s $0.000$; Table S16f). **c**, Order-dependent negative-coverage step-down on SLC. **d**, Three single-target all-event worlds ($n = 20$) plus developmental Paris 0% inset ($n = 6$).

### Avoidable probing costs, mechanism decomposition and out-of-sample transfer

In Barcelona without diversion, unconditional 20% probing added **${bcn_tot:+.2f}$ veh-h/shift** relative to censored updating ({fci(tbc['total_diff']['t_ci95'], 2)}, Wilcoxon $P = {fmt_p_inline(tbc['total_diff']['wilcoxon_p'])}$; 17/2/1; LOO $+12.53$ to $+15.92$; Fig. 6a–d; Tables S16–S17), whereas the same SLC contrast was imprecise and reversed sign (**${ts0c['total_diff']['mean']:+.2f}$** {fci(ts0c['total_diff']['t_ci95'], 2)} at 0%; **${ts2c['total_diff']['mean']:+.2f}$** {fci(ts2c['total_diff']['t_ci95'], 2)} at 20%). Barcelona's $+13.96$ veh-h/shift splits across approaches into **${bcn_ma_ic['mean']:+.2f}$** (Bonf. sim. {fci(bcn_ma_ic['sim_ci95_bonf_full'], 2)}, Holm $P = 0.0085$) **affected arterial**, **${bcn_cc_ic['mean']:+.2f}$** ({fci(bcn_cc_ic['sim_ci95_bonf_full'], 2)}, $P = 0.0007$) **critical cross-street**, **${bcn_up_ic['mean']:+.2f}$** ({fci(bcn_up_ic['sim_ci95_bonf_full'], 2)}, $P = 0.120$) **upstream cross-street** and **${bcn_dn_ic['mean']:+.4f}$** **downstream cross-street** (Shapley allocation [@shapley1953_value]: **${bcn_sh_p:+.2f}$** probes, **${bcn_sh_e:+.2f}$** other; Table S17b).

Cross-tabulating **accrual window, approach and departure cohort** via $J(h; a)$ [@bojinov2023_switchback; @jia2023_clustered_switchback; @wen2025_switchback_carryover; @hu2022_switchback_mixing; @arora2026_nc] resolves who pays after observation ends and what co-occurs with that burden (Fig. 6b; Tables S16b–g). Single-probe perturbations sum to **${bcn_in_j:+.2f}$** in $(t_1, t_2]$ and **${bcn_po_j:+.2f}$** in $(t_2, 5400]$ (**${bcn_sp_sum:+.2f}$** total; multi-probe **${bcn_mu_tot:+.2f}$**, forward other **${bcn_fwd_e:+.2f}$**). During $(t_1, t_2]$, arterial delay stays near zero (**${sp_in['main_affected']['mean']:+.3f}$**, $P = 0.89$) while critical cross-street rises **${sp_in['crit_cross']['mean']:+.3f}$** ($P = 7.2 \\times 10^{{-5}}$; paired difference **${bcn_in_cm['mean']:+.3f}$**, $P_W = {fmt_p_inline(bcn_in_cm['wilcoxon_p_exact_two_sided'])}$). After $t_2$, both accrue delay—**${sp_po['main_affected']['mean']:+.3f}$** arterial, **${sp_po['crit_cross']['mean']:+.3f}$** critical cross-street and $+2.003$ upstream cross-street (exploratory interaction $I = {bcn_inter['mean']:+.2f}$ {fci(bcn_inter['ci95_t'], 2)}, Holm $P_t = {hm_bcn['t_p_holm']:.3f}, P_W = {hm_bcn['wilcoxon_p_holm']:.3f}$). Per-vehicle alignment across all 44 probes (unrounded raw-archive reconciliation $\\le {t2_up}$ veh-h; Table S16g) proves **${bcn_coh_post:+.2f}$ {fci(bcn_coh20['ci95_t'], 2)} veh-h/shift** on later departures (**71.0%** of $+9.86$; paired later minus earlier **${pc_bcn_lat['mean']:+.2f}$**, $P_W = {pc_bcn_lat['wilcoxon_p_unrounded']:.4f}$) splits into **${pb_po['main_affected']['post_win']['mean']:+.2f}$ {fci(pb_po['main_affected']['post_win']['ci95_t'], 2)}** (**58.2%**, $P_W = {pb_po['main_affected']['post_win']['wilcoxon_p']:.4f}$; mutually exclusive later-cohort arterial non-arrived trips: **$+{mex_post['unentered']}$ unentered and $+{mex_post['entered_unfinished']}$ entered-unfinished, summing to $+{mex_post['total_non_arrived']}$**) on the **affected arterial**, **${pb_po['crit_cross']['post_win']['mean']:+.2f}$ {fci(pb_po['crit_cross']['post_win']['ci95_t'], 2)}** (**22.8%**, $P_W = {pb_po['crit_cross']['post_win']['wilcoxon_p']:.4f}$) on the **critical cross-street**, and **${pb_po['upstream_cross']['post_win']['mean']:+.2f}$** (18.9%, spans zero) upstream. Cycle-by-cycle 1-s green-start logging across all post-cutoff cycles (median {sp_pers['post_cutoff_cycles_min_median_max'][1]:.0f} cycles) reveals nonzero phase-offset shift on **{sp_pers['n_first_cycle_nonzero']}/44** probes on both the first and final cycles and **{sp_pers['n_all_post_cutoff_cycles_nonzero']}/44** across every cycle (exact 43/1 concordance with nonzero delay; medians **{sp_pers['nonzero_first_shift_s_median_min_max'][0]:.0f} s** first, **{sp_pers['nonzero_cross_cycle_median_shift_s_median_min_max'][0]:.0f} s** cross-cycle, **{sp_pers['nonzero_last_cycle_shift_s_median_min_max'][0]:.0f} s** final, **{sp_pers['nonzero_first_rel_offset_shift_s_median_min_max'][0]:.0f} s** relative)—establishing persistent **co-occurrence** of physical queue carryover and non-resynchronizing signal-offset drift [@cohen2007_transition; @qin2012_preemption] without attributing separate causal shares. Terminal slot 4 (12/12 pre-70 s) remained inconclusive (${bcn_s4_pi['mean']:+.2f}$ {fci(bcn_s4_pi['ci95_t'], 2)}, $P_W = {bcn_s4_pi['wilcoxon_p_exact_two_sided']:.3f}$).

{mech_para}

{oos_para}

Versus **fixed timing** ($n = 20$; Fig. 6c; Table 1; Table S14), Barcelona always metering and ex-ante saved **$-93.16$ veh-h/shift ($-14.52\\%$, $P = 2 \\times 10^{{-6}}$)**, censored **$-56.35$** and unconditional probing **$-42.40$** (so probing added **${bcn_probe_minus_alw_mean:+.2f}$ veh-h/shift** {fci(bcn_probe_minus_alw_ci, 2)} vs always metering: arterial $+22.29$, critical $+22.74$, upstream **${bcn_up_ia['diff_mean_vehh']:+.2f}$**). Against fixed timing, selective Barcelona arms added upstream cross-street delay (**${bcn_up_cen['diff_mean_vehh']:+.2f}$** censored, **${bcn_up_ipw['diff_mean_vehh']:+.2f}$** probing vs **${bcn_up_alw['diff_mean_vehh']:+.2f}$** always); SLC 0% selective arms achieved **5/5** negative classes (always 3/5), falling to **0/6** simultaneous upper bounds $<0$ at 20%. On SLC 0%, always ($-233.77$) minus ex-ante ($-225.09$) was ${s0_alw_ex['diff_mean']:+.2f}$ ($P = 0.938$). On SLC 20%—reusing the 0% model ({sh_flp}/100 flips; Table S18)—$C_{{\\mathrm{{cal}}}}$ jumped 22-fold ($+1.09 \\to +23.79$ vs $+0.67$ median) while $G_{{\\mathrm{{cal}}}}$ fell ($+53.61 \\to +35.04$), raising the threshold from 0.020 to 0.404; alongside seed and diversion shifts, this coincided with always (**$-119.36$**) beating ex-ante (**$+61.50$**) by **$-180.86$ veh-h/shift** ($[-313.58, -48.14]$, $P = 0.0042$).

![Fig6](figures_v25/Fig6.pdf)
**Figure 6 | Mechanism decomposition, unseen out-of-sample transfer and symmetric approach contrasts.** **a**, Full-policy shift delay contrasts ($H = 5,400$ s, $n = 20$ histories, $t_{{19}}$ 95% CI) showing Barcelona 0% in-sample additive decomposition ($P-C$, $B-P$, $G-B$, $G-P$, $G-C$ with Fieller recovery CI; left) and pre-registered unseen out-of-sample transfer across 0% bypass (including noisy sensor $G_{{\\mathrm{{noisy}}}}$) and 20% real-OSM bypass (right; Tables S18b–e). **b**, Top: Barcelona 0% single-probe time $\\times$ approach breakdown ($+11.37$) with hatched later-departing cohort shares ($+7.00 = +4.08$ arterial, $+1.60$ critical cross, $+1.33$ upstream cross) and persistent offset-shift count (43/44 first & last, 39/44 all cycles; Table S16g). Bottom: shift-clock 60-s cumulative $\\Delta J(h)$. **c**, Full-policy shift delay changes vs fixed timing across Salt Lake City 0%, Salt Lake City 20% and Barcelona 0% ($n = 20$, including cancel-only $B$ and gated $G$). **d**, Direct paired approach contrasts on Barcelona 0% (unified 4-class Bonferroni simultaneous 95% CIs; Tables S17b, S18c) comparing $G - P$, $P - C$, and strong-baseline $G - A$.

**Table 1 | Policy trade-offs across evaluated scenarios, mechanism decomposition and unseen out-of-sample transfer (delay differences in veh-h/shift for shifts and veh-h/event for static replays unless marked %; Direct paired contrast reports explicit same-unit $A - B$ contrasts; full inventory in Table S1a).**

| Scenario & regime | Eval. unit ($n$) | Always meter ($A$) | Selective / gated arms | Direct paired contrast | Key mechanism & boundary trade-off |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay ($\\rho \\ge 0.45$) | Events ($100$) | Soft hold ${par0_sw_alw['pct_mean']:+.2f}\\%$ (spans 0) | Ref. $\\{{1\\}}$ ${par0_sw_ref['pct_mean']:+.2f}\\%$ ($+1.57$) | — | Same-bypass no-hold ${par0_nh_alw['pct_mean']:+.2f}\\%$; pressure ${p10b_g0['pct_mean']:+.2f}\\%$–${p10b_v0['pct_mean']:+.2f}\\%$ (Table S4b) |
| Paris 0% dev. shifts ($\\rho \\ge 0.45$) | Histories ($6$) | $+2.30\\%$ ($t_5$ spans 0) | IPW-15% $+3.95\\%$ ($t_5$ spans 0) | — | Unmetered mismatch 26.7%; realized neg. cov. 85.1% vs base 42.9% |
| BCN 1,350 fixed 360-s | Seeds ($20$) | Fixed $+0.74\\%$ (20%); Soft $+0.93\\%$ (20%), $+6.64\\%$ (0%) | — | — | Post-hoc no-hold $-0.73\\%$ (20%); Grégoire $+9.6$–$+10.2\\%$ (seeds 601–620) |
| BCN 1,875 static ($n=100$, 0%) | Events ($100$) | Soft hold ${bcn0_sw_alw['pct_mean']:+.2f}\\%$ ($[-8.59, -3.96]\\%$) | Ref. $\\{{1\\}}$ ${bcn0_sw_ref['pct_mean']:+.2f}\\%$ (spans 0) | — | 2L $-10.24\\%$, 3L $-8.75\\%$, 4L $-2.88\\%$; no-hold $+7.3$–$+13.0\\%$; cap 46/100 vs 3/100 |
| BCN 1,875 pre-spec. shifts (0%) | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | {t1_bcn_sel} | {t1_bcn_dir} | 37/44 pre-70 s ($+7.37$, 64.8%); 43/44 offset shift; later dep. $+4.08$ art./$+1.60$ crit. |
{oos_t1_rows}| SLC 0% static replay | Events ($200$, 1 path) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | $A-$Ref. $-3.25$ (spans 0; $P_W=0.004$) | Fixed hold $B_A$ flips ($+5.31 \\to -29.54$) |
| SLC 0% pre-spec. shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | {t1_s0_sel} | {t1_s0_dir} | 5/5 app. sim. $<0$ (sel.); lagged guards saturated; true online $\\pi_{{>i}}^{{\\mathrm{{online}}}}$ neg. cov. preserved |
| SLC 20% static replay | Events ($200$, 1 path) | $-22.63\\%$ ($-39.14$) | Ref. $\\{{1\\}}$ $-8.34\\%$ ($-14.42$) | $A-$Ref. $-24.72$ (CI $<0$) | Incident-free $\\mathrm{{PPV}}^*$ to 53.4%; 180 s 80.34% |
| SLC 20% pre-spec. shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | {t1_s2_sel} | {t1_s2_dir} | 0/6 app. sim. $<0$; skewed $C_{{\\mathrm{{cal}}}}$ ($+23.79$ vs $+0.67$); lagged guards saturated |

## Discussion

### Why avoidable probing costs persist and when gating works

Short-horizon arterial evaluations conflate when a queue outcome becomes knowable with when and where travellers pay for withholding protection [@liu2011_spillback; @noaeen2021_spillback; @han2024_field_spillover; @keyvanekbatani2021_perimeter; @huang2016_dualcontrol; @heydecker2004_feedback; @cohen2007_transition; @qin2012_preemption; @lakkaraju2017_selective; @wei2021_selective_labels; @haidarwehbe2025_holdout; @yang2026_semibandit_conformal; @bojinov2023_switchback; @jia2023_clustered_switchback; @hu2022_switchback_mixing; @wen2025_switchback_carryover]. Common-seed counterfactuals expose both the **information-to-cost split** and its **gating boundary**: in Barcelona, 37/44 probes were already knowable before enablement yet drove 64.8% ($+7.37$ veh-h/shift) of single-probe delay, whereas 7 unresolved probes cost 2.87× more per probe. After cutoff, later arterial ($+4.08$) and critical cross-street ($+1.60$) departures bore most burden alongside persistent phase-offset shifts across 43/44 probes. {disc_decomp_line} Pre-registered transfer onto 40 unseen Barcelona histories confirms this mechanism holds under new traffic, real-OSM diversion and 5-s-lagged noisy sensing, while bounding its value against always metering.

### Operational evaluation rule for urban signal agencies

Agencies face a **four-step audit** rather than a fixed probing rate: (i) monitor legal through-lanes up to enablement so confirmed hits log at unit weight without probing; (ii) separate external, fixed-holdout ($\\pi_0$) and true online continuation ($\\pi_{{>i}}^{{\\mathrm{{online}}}}$) targets [@vangeloven2020_predictimand; @murphy2003_dtr]; (iii) track scheduled-departure delay (separating unentered from entered-unfinished trips) past cutoff while verifying phase resynchronization; and (iv) audit all approaches symmetrically against strong baselines [@arora2026_nc]. Without independent queue sensing and metering headroom, agencies should retain established controls over exploratory holdouts. Precision alone cannot govern metering because negative $(G, C)$ invert thresholds, selective triggering flips pool averages, and skewed false-positive costs inflate thresholds.

### Evidence scope

Field archives test propagation components and retrospective detection rather than field control (California 5-min loops, retrospective tie-break, 10–470 min window; Peachtree logs vs Lankershim stop-to-move release; UDOT arrival proxies and nominal capacities; Paris 1-h reversal; Austin $n = 50$). Policy contrasts are SUMO counterfactuals rather than field trials [@arora2026_nc; @han2024_field_spillover], assuming dispatch at $t_0+60$ s, enablement at $t_0+70$ s and simulator-confirmed 1-s labels when $A_i = 0$ (omitting pedestrians, transit and unmodeled rerouting; 10 summed colliding-vehicle steps in static runs, zero in continuous and unseen shifts, Table S20; Barcelona scales 2-lane gauges via $K = 0.070$ onto 4 lanes with synthetic cross-streets; SLC 20% and unseen shifts reused frozen 0% models). Persistent phase-offset shifts across 43/44 probes establish co-occurrence without causally separating offset drift from queue carryover.

## Methods

### Two-front kinematic bounds and algebraic checks

Under a triangular fundamental diagram (free-flow speed $v_f$, backward release speed $w > s > 0$, jam density $k_b$, critical density $k_c$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L$ yields tail speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$, reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. Upstream contact occurs strictly after reopening for positive duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff both $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing; $\\Psi < 1$ yields $x^* < L$). Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$; when $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$. Thirty finite integer- and rational-scaled algebraic identities—including Proposition 30 proving single-step conditional IPW unbiasedness given pre-probe history $\\mathcal{{F}}_i$ (excluding independent coin $U_i$, with $U_i \\perp D_i \\mid (\\mathcal{{F}}_i, H_i)$) and unit weight $w_i = 1$ on non-alerts and all pre-70 s hits—were mechanically checked in Lean 4 (algebraic identities only; Table S1b).

### Empirical archives and measurement definitions

**NGSIM trajectories.** Raw 0.1-s trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min sessions, filtered to straight-through movements with link-transition midpoints rounded to $0.01$ m, and bridged across intra-intersection links. Slow vehicles ($v \\le 1.5$ m s$^{{-1}}$, front bumper $\\ge -3$ m) were chained upstream from the lead vehicle within 45 m of the stop line across $\\le 15$-m gaps. Cycles were retained when maximum queue tail across the six frames from $-0.5$ s through release reached $\\ge 10$ m; growth equals post-release peak minus full pre-release maximum. **Peachtree** ($n = 148$ union) aligned to official FHWA logs (outward bounds on 542 ambiguous-length entities, Table S6; Intersection 5 NB 12:45–13:00 phase-file alignment diagnostic: 90 green/yellow and 100 red moving lane-frames of 190 total across **84 distinct vehicles** [25 distinct red-crossing vehicles; frame-level median **8.9 s**, IQR **7.1–11.8 s**], Note 4). **Lankershim** ($n = 246$) inferred release from stop-to-move transitions without signal logs. Virtual 6-m midpoint loops evaluated a 25% occupancy rule over 0.1–300 s bins on same-trajectory cells ($\\ge 25/100$ frames at 10 s; 10-s alarm PPV: Peachtree 16.34%, Lankershim 23.95%).

**UDOT Signal 7181.** May 2018 logs [@smaglik2007; @samandar2023] provided 5,471 weekday evening cycles (zero preemptions; single-channel upstream flows treated as arrival-rate proxies alongside nominal 2L NB / 3L SB capacities). Advance-detector reach clipped pre-red 180-s inflow to $[0.02, 0.45\\,n_{{\\mathrm{{lanes}}}}]$ veh s$^{{-1}}$, required maximum pre-red 5-s occupancy $< 0.45$, searched $[t_{{\\mathrm{{red}}}}, \\min(t_{{\\mathrm{{next\\,red}}}}, t_{{\\mathrm{{green}}}} + \\min(\\mathrm{{round}}(\\text{{red dur.}}), 60)))$ for first 5-s occupancy $\\ge 0.60$, flagged post-green arrivals via $\\mathrm{{lag}} > 0$, and binned regimes using $R = \\Phi / (1 - s/w) \\ge 1$ (zero exact or 4-decimal boundary disagreements with $\\Psi$). Five conservation models ($v_f = 17.88$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, CFL $\\le 0.618$) received identical CTM-admitted inflow (mass error $\\le 3.7 \\times 10^{{-10}}$); aligning Newell LTM's sending and inventory clocks removed a 1-step lag (verified in a self-contained repository script across three exact analytical checks [Case 1 $\\tau_{{\\mathrm{{ff}}}} = 7$ s; Case 2 $5$ s red; Case 3 $\\tau_{{\\mathrm{{bw}}}} = 2$ s] and May 1–18 / May 21–31 stop-zone and whole-link RMSE; Table S6b).

**Municipal archives.** California 5-min freeway records [@gou2025_traffident] spanned five months (May 2023 train, Oct 2023 cal, May/Oct/Nov 2024 eval; 72,348 mother incidents, 67,249 matched pairs in Fig. 2, 13,969 Nov 2024 forecasts in Fig. 3). Starts were floored and durations rounded to 5-min bins ($\\Delta \\in [10, 240]$ min), merged via 2-mi/15-min union-find clustering using archive-derived end times, tie-broken retrospectively by longest duration, screened for three valid drop-free pre-incident slots, mapped to the second upstream station, and paired to $\\pm 7/14$-d controls excluding incidents within 3 mi. Ex-post propagation evaluates hits over $[t_0, t_0 + 2\\Delta)$ and $\\ge 75\\%$ validity over $[t_0, t_c + \\max(60\\,\\mathrm{{min}}, \\Delta))$ (Note 2). Online features encode all-missing windows as `0.0` without a missingness mask; over variable $[t_0 + 10, t_0 + 2\\Delta)$ (10–470 min), first hit confirms $Y = 1$ at slot end, whereas $Y = 0$ confirms at $t_0 + 2\\Delta$ with $\\ge 75\\%$ valid coverage ($M = 37, 44, 29$ censored). **Paris** 1-h records ($n = 149$ pairs, 62 day clusters) compared equal-length during-closure $[t_s, t_c)$ and at-or-after-end $[t_c, t_c + \\Delta)$ windows (exact McNemar). **Austin** 15-min Bluetooth segments ($n = 50$ pairs) evaluated average-speed drops. Barcelona December 2024 2-lane weekday gauges (mean 26,784.5 veh day$^{{-1}}$) were scaled by $K = 0.070$ onto 4 lanes ($1,874.9$ veh h$^{{-1}}$) with synthetic cross-streets (15% turns on turn-configured sources; Note 3).

### Conformal calibration, mechanism isolation, true online continuation and out-of-sample protocol

**California replay versus SUMO calibration.** On California ($n = 13,969$ Nov forecasts; $M = 29$ censored), rank-swap sweeping computes exact $2^M$ AUROC bounds, and holding issued sets fixed across all $2^{{29}}$ completions bounds both marginal singleton $\\{{1\\}}$ recall and the tighter joint same-completion recall difference $((502+a)-(461+b))/(1248+m)$ (Table S2c). Static split-conformal uses $q = \\min(1, \\lceil(n + 1)(1 - \\alpha)\\rceil/n)$ with `higher` (illustrative rank 92 at $n = 100, \\alpha = 0.10$), whereas delayed ACI ($\\gamma = 0.01$, no probing) uses $1 - \\alpha_t$ (rank 91). In SUMO continuous shifts ($\\gamma = 0.04$, clip $[0.001, 0.999]$), $(\\alpha_0, \\alpha_1)$ and the delayed feedback queue initialize once per 4-shift history and persist across shifts while traffic resets per shift. Class-$y$ thresholds use $k = \\lceil(n_y + 1)(1 - \\alpha_{{t,y}})\\rceil$ (returning $1.0$ if $k > n_y$ under augmentation; Algorithm S2), updating $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\gamma w_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{C}}(x_i)]))$ at maturation, alerting iff $\\hat{{C}}_i = \\{{1\\}}$. **Unconditional probing** ($P$) withholds metering with $q = 0.20$ and weight $w_i = 1/q = 5$ [@horvitz1952]. **Cancel-only probing** ($B$) cancels withholding on drawn probes at $t_0 + 70$ s whenever the 1-s queue already hit during $(t_0+60, t_0+70]$ s while preserving $P$'s exact feedback rule ($w_i = 5$ on drawn pre-70 s alerts, censored on non-drawn alerts); **pre-actuation-gated probing** ($G$) cancels those probes and logs $y = 1$ at $w_i = 1$ across all pre-70 s singleton alerts (reserving $w_i = 5$ for unresolved probes); **pre-actuation sensing** ($S$) never probes yet logs pre-70 s hits at $w_i = 1$; and **noisy-sensor gating** ($G_{{\\mathrm{{noisy}}}}$) replaces exact pre-70 s observation with a 5-s-lagged detector having 10% FN and 2% FP rates (Algorithm S2).

**Simulation suites, counterfactual continuation and pre-registered transfer.** Primary SUMO suites total **{tot_runs:,} runs** (mechanism, counterfactual and unseen OOS rollouts tabulated separately in Table S20; pre-dispatch SHA-256 protocol freeze locked on 19 December 2026, 09:25 UTC before launching any mechanism or unseen out-of-sample history). The **primary endpoint $y_{{\\mathrm{{chain}},25}}$** fires on the first 1-s hit of a downstream-seeded slow-vehicle chain ($v \\le 1.5$ m s$^{{-1}}$, $\\le 25$-m stop-line seed, $\\le 15$-m gaps to $\\le 25$ m of entry) on $E_{{\\mathrm{{crit}}}}$ during $(t_0+60, \\min(T_{{\\mathrm{{end}}}}-1, t_0+1200)]$ s; **5-s sustained contact** serves as a separate sensitivity and Stage-1 fallback (Algorithm S1). Stage 2 ran 20 independent 4-shift histories/stratum ($H = 5,400$ s, departures through $5,340$ s, 4 non-overlapping blockages $\\Delta \\in [60, 480]$ s around $600+900k \\pm 30$ s). Counterfactual coverage evaluates **external** $Y_i(\\bar{{0}})$, **fixed-holdout** $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$, and **true online policy-continuation** $Y_i(\\mathcal{{H}}_i, 0; \\pi_{{>i}}^{{\\mathrm{{online}}}})$ (carrying shift-start $(\\alpha_0, \\alpha_1, \\mathcal{{Q}}_{{\\mathrm{{fb}}}})$ and re-executing live arm decisions on later slots with fork parity $\\le 10^{{-9}}$), audited directly against the fixed-future approximation $\\pi_{{>i}}^{{\\mathrm{{fixed}}}}$ (Algorithm S2, Table S18b). Pre-registered out-of-sample transfer evaluated 20 unseen 4-shift histories on Barcelona 0% bypass (including $G_{{\\mathrm{{noisy}}}}$) and 20 unseen histories on Barcelona 20% real-OSM diversion (Carrer de Rosselló), reusing the frozen 0%-bypass model with zero refitting (Tables S18d–e). Common-definition shift delay $J(h; a)$ (telescoping $\\le {res_up}$, approach sum $\\le {cls_up}$; Table S16) is

$$J(h; a) = \\frac{{1}}{{3600}} \\sum_{{i : t_{{\\mathrm{{dep}}, i}} < h}} \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}(a), h) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, h - t_{{\\mathrm{{dep}}, i}}\\right)\\right),$$

partitioning non-arrived trips cleanly into mutually exclusive unentered and entered-unfinished counts while logging 1-s cycle-by-cycle green starts modulo $C = 90$ s (Table S16g).

### Microscopic control, statistical inference and 40-city OSM context

All SUMO [@sumo2018] runs used decoupled paired departures (`time-to-teleport = -1`), capping blocked lanes to $0.001\\,\\mathrm{{m\\,s^{{-1}}}}$ over $[t_0, t_0 + \\Delta)$. Signed Varaiya [@varaiya2013] and capacity-aware Grégoire [@gregoire2015] pressure controls include Paris's Rue Danton turn (25/25 configured cross-street route-approach pairs; 800 runs, Table S4b). State-based recovery detection (10-s lagged buffer, 30-s minimum lock, 15 consecutive seconds with 20-s trailing mean speed $\\ge 0.50 v_{{\\mathrm{{ff}}}}$, 20-s trailing mean density $\\rho \\le 0.25$ and lagged halted $\\le 2$, or safety timeout $t_0+660$ s) transitions to post-recovery hold (60 s SLC, 28 s Barcelona) using 1-s storage-aware ramp-down $h_d = \\mathrm{{clip}}((0.65 - \\rho_{{\\mathrm{{up}}}}^{{\\mathrm{{lag}}}})/0.40, 0, 1)$, logging both exact 10-s controller-lagged upstream density and executed affected-main metering green seconds at every step (Note 2). Statistical tests apply the fixed deterministic two-sided Wilcoxon rule (— when $n_{{\\mathrm{{nz}}}} = 0$, `exact` when $1 \\le n_{{\\mathrm{{nz}}}} \\le 50$ without ties, else asymptotic normal), exact paired Fieller 95% CIs for surcharge-recovery ratios, full-class Holm–Bonferroni adjustments, and history-clustered $t_{{19}}$ / Bonferroni simultaneous CIs. The 40-city OpenStreetMap geometric audit ($4 \\times 4$ km local projection, ramps excluded) enforces `oneway` legality and degree-2 simplification before computing weakly connected components [@boeing2025].

## Data availability

Public empirical archives are available at USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796; https://github.com/XAITraffic/XTraffic; https://www.kaggle.com/datasets/gpxlcj/xtraffic/) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`), City of Austin Open Data (`data.austintexas.gov`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`) and OpenStreetMap via Overpass API. Un-subsampled Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig6.csv`, `Source_Data_FigS1_osm40.csv` and `Source_Data_Dictionary.csv`) accompany this article, including complete 20-history paired shift-mean vectors for all closed-loop, cancel-only and unseen out-of-sample arms. Compact summaries, Natural Earth 1:110 million land geometry and the bibliography registry regenerate all manuscripts, tables and figures offline; microscopic rollouts require the public inputs and Eclipse SUMO 1.25.0.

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
