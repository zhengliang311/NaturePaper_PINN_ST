#!/usr/bin/env python3
"""Build Nature Cities v15.0 Manuscript Markdown (`paper/manuscript_v15_nature_cities.md`).

Editorial & scientific closure (Astra v14 review G01-G12):
  - Title (66 chars, zero punctuation, zero active verb):
    `Physical recovery and selective feedback in urban arterial control`
  - Abstract (<=150 words): sharp urban blockage problem, unmistakable baselines
    (`+13.96` vs censored adaptation; `+1.51` in-window vs `+9.86` post-window;
    `+5.73` upstream cross-streets vs always metering, `+3.03` vs censored),
    exact 3-world SLC negative-coverage range (`67.0%-73.0%`; fixed-pi0 `67.1%-71.4%`),
    zero cumulative `13,992`, zero `"is worth its traffic cost"`.
  - Page-1 4-paragraph Introduction: opens `"When a lane blockage begins..."` (matching
    decision-at-`t_0+60s`), cites Lei & Candès (2021) (62/62 sequential refs), and
    places the Barcelona post-window learning cost & approach incidence right on Page 1.
  - Strict through-tracks-only (excluding Paris dead-end drop lane) + junction
    internal-link-inclusive sensitivity dynamically populated from V15-C2.
  - Corrected Paris 3-endpoint sensing separation (240/240, 239/240, 4/240 unfitted due
    to 2/100 train positives) and Barcelona 6-negative small-sample sensing caveat.
  - Corrected standard augmentation direction in Discussion (`66.0%->67.1%`, `69.3%->71.4%`,
    still <90% under carryover), `"switchback designs under finite carryover order"`,
    exploratory post-hoc paired post-minus-in readout (`+8.35 [+2.87, +13.83]`),
    explicit `+7.00` denominators, honest `256` vs `276` & 4-decimal archive parity note,
    exact upward-rounded error bounds (`<= 4.6e-13`, `<= 9.1e-13`), zero internal jargon.
"""

from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v15"))
import build_v15_bibliography_and_archive as bibmod  # noqa: E402
import verify_v15_scientific_integrity as vfy  # noqa: E402

EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
EV15 = ROOT / "artifacts/remote_evidence/v15_closure_20261210"
BIB_PATH = ROOT / "paper/v15_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v15_nature_cities.md"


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

    cm12 = b2_12["common_universe"]
    un12 = b2_12["union_universe"]
    bd_ev = un12["admission_boundary_details"][0]
    g_lo2 = out_floor(float(bd_ev["growth_lb_f64"]), 2)
    g_hi2 = out_ceil(float(bd_ev["growth_ub_f64"]), 2)

    gt = b3_12["global_totals"]
    bdir = gt["sig_dir_city_bins_lt140_140to260_ge260"]

    # Sensing tiers read straight from canonical 9-row V15-B audit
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

    # Strict through-tracks-only & internal-link-inclusive audit (V15-C2)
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

    if par_ct["y_v15_strict_through_ext_25m"] == par_ct["y_primary_ext_pool_25m"]:
        par_through_clause = (
            f"Paris's two legal through tracks (curb drop lane excluded) still reach "
            f"{par_ct['y_v15_strict_through_ext_25m']}/200 ({par_dead_chg} episode shifts vs dead-end inclusive)"
        )
    else:
        par_through_clause = (
            f"excluding Paris's curb drop lane reduces strict through-lane 1-s hits from "
            f"{par_ct['y_primary_ext_pool_25m']}/200 to **{par_ct['y_v15_strict_through_ext_25m']}/200** "
            f"({par_dead_chg} episodes relied exclusively on the drop lane)"
        )

    # Expanded restoration verification (V14-C0)
    c0_def = c0_14["summary"]["saveState_v12_default"]
    c0_rng = c0_14["summary"]["saveState_rng_prec8"]

    # Homogeneous 3-world coverage (V13-C1-hom) + V14-B step-down + V15-B exact sign-flip P
    h_s0_ipw = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Aug_IPW20"]
    h_s0_cap = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Cap_IPW20"]
    h_s2_ipw = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Aug_IPW20"]
    h_s2_cap = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Cap_IPW20"]
    s0_dis = h_s0_ipw["label_disagreements_exact_rng_free"]
    s2_dis = h_s2_ipw["label_disagreements_exact_rng_free"]
    s2_sw_pi0 = hm13["strata"]["slc_b20"]["same_world_neg_cov_contrasts"]["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    s2_sw_ext15 = vb15["same_world_exact_sign_flip"]["slc_b20"]["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]

    sd_s0 = vb14["coverage_shift_stepdown"]["slc_b0"]["arms"]["Mondrian_Aug_IPW20"]
    sd_s2 = vb14["coverage_shift_stepdown"]["slc_b20"]["arms"]["Mondrian_Aug_IPW20"]
    id303 = vb14["identical_303_pair_shifts_check"]

    # Exact same-ledger J(h) decomposition (V14-C1) + V15-B post-minus-in & 3 denominators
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
    bcn_nexp_in = float(tbc["sp_nexp_in_legacy"]["mean"])
    bcn_mu_tot = float(tbc["multi_jpos_total"]["mean"])
    bcn_mu_in = float(tbc["multi_jpos_in_any_win"]["mean"])
    bcn_mu_po = float(tbc["multi_jpos_after_all_win"]["mean"])
    bcn_fwd_e = float(tbc["fwd_adapt_given_probe"]["mean"])
    bcn_sh_p = float(tbc["shapley_probe"]["mean"])
    bcn_sh_e = float(tbc["shapley_adapt"]["mean"])
    bcn_clp = float(tbc["total_clamp_diff"]["mean"])
    bcn_coh_post = float(tbc["sp_cohort_post"]["mean"])
    bcn_in_pct = 100.0 * bcn_in_j / bcn_tot
    bcn_po_pct = 100.0 * bcn_po_j / bcn_tot

    pvi_bcn = vb15["post_minus_in_and_spatial_bins"]["paired_post_minus_in"]["bcn1875_b0"]
    coh_d = vb15["post_minus_in_and_spatial_bins"]["bcn_cohort_three_denominators"]
    res_up = sci_ceil_str(float(c1_14["max_telescoping_residual"]), 1)
    cls_up = sci_ceil_str(float(c1_14["max_class_sum_err"]), 1)
    par_raw = float(c1_14["max_v12_delay_parity_err"])
    par_ms_clause = "= 0.0" if par_raw == 0.0 else f"\\le {sci_ceil_str(par_raw, 1)}"

    # Dynamic shift stats & direct approach-level paired contrasts (n=20)
    s0_alw_ex = c1b["strata"]["slc_b0"]["direct_paired_arm_contrasts_n20"]["Always_Meter__minus__ExAnte_NetBenefit"]
    eq_bcn = b13["v12_c1b_inventory_and_movement_equity_n20"]["strata"]["bcn1875_b0"]["simultaneous_movement_equity_vs_base_n20"]
    bcn_up_alw = eq_bcn["Always_Meter"]["classes"]["upstream_cross"]
    bcn_up_cen = eq_bcn["Mondrian_Aug_Censored"]["classes"]["upstream_cross"]
    bcn_up_ipw = eq_bcn["Mondrian_Aug_IPW20"]["classes"]["upstream_cross"]
    dmv_bcn = vb14["direct_movement_pairs_n20"]["bcn1875_b0"]
    bcn_up_ia = dmv_bcn["Mondrian_Aug_IPW20__minus__Always_Meter"]["upstream_cross"]
    bcn_up_ic = dmv_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["upstream_cross"]

    # SLC 20% shared model & single-factor p_thr sensitivity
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

Withholding upstream metering during an arterial blockage to observe whether spillback occurs alters both downstream queues and the counterfactual world recorded for calibration. Combining two-front kinematic bounds, trajectories and municipal archives with corridor counterfactuals in Salt Lake City, Paris and Barcelona, we quantify when learning delay accrues, which approaches bear it and how actions shift targets. Field records verify propagation components—post-green sub-link growth ($[16, 18]$ of 148 Peachtree cycles $\\ge 10$ m) and California post-clearance speed drops—with zero strict post-green first crossings. Across 20 independent histories per corridor, Salt Lake City negative coverage stays below 90% across all three unmixed targets (67.0%–73.0% probe-weighted; 67.1%–71.4% fixed holdout). In Barcelona simulations, 20% probing adds $+13.96$ veh-h per 90-min shift ($[+6.42, +21.49]$) versus censored adaptation—$+1.51$ inside the 20-min window versus $+9.86$ afterward—and adds $+5.73$ veh-h ($[+0.79, +10.66]$) on upstream cross-streets versus always metering ($+3.03$ versus censored).

When a lane blockage begins on an urban arterial, traffic managers must decide whether to hold back upstream traffic, leave signals unchanged, or occasionally withhold metering to observe whether spillback would have occurred. At the network scale, vehicle accumulation degrades throughput [@daganzo2007; @geroliminis2008; @helbing2001; @mahmassani2013; @loder2019; @ambuhl2020], shaped by congestion contagion [@saberi2020], bottleneck trees [@duan2023], percolation [@zhang2019] and street topology [@boeing2019; @boeing2025; @louf2014]. Urban studies show that topographic fragmentation increases urban density while impeding transport [@wang2024_nc], floods transmit indirect economic losses [@fang2026_nc], and navigation-app nudges trim travel times in a ten-city switchback trial [@arora2026_nc].

At the corridor scale, physical clearance and queue recovery diverge. Reopening emits a backward release wave taking finite time to overtake the growing queue tail [@lighthill1955; @richards1956; @newell1993; @taylor2017]. Coarse loop bins delay and attenuate detection relative to decision time, while holding traffic censors the unmetered outcome and alters residual queues facing later disruptions. Learning from unmetered runs under one rule while evaluating against another mixes distinct counterfactual targets.

Related literatures treat parts of this loop separately. Traffic studies analyze shockwaves [@liu2009; @wu2011] and junction transients [@han2014; @han2015] using trajectories [@barmpounakis2020; @fonod2025; @ngsim2017], controller logs [@smaglik2007] and regional feeds [@skabardonis2003; @knoop2008; @chung2012; @gou2025_traffident; @haghani2010; @samandar2023], informing fixed timing [@papageorgiou2003], signed max-pressure [@varaiya2013], capacity-aware backpressure [@gregoire2015], perimeter feedback [@kouvelas2017; @geroliminis2013] and coordinated signals [@wu2025_nc]. Statistical studies address selective labels [@lakkaraju2017_selective], performative and stateful shift [@perdomo2020_performative; @brown2022_stateful], switchback carryover [@bojinov2023_switchback] and dynamic treatment regimes [@murphy2003_dtr]. Conformal calibration [@vovk2005; @angelopoulos2023; @gibbs2021], counterfactual conformal inference [@lei2021_conformal_ite], selective classification [@geifman2017], probability calibration [@guo2017], error control [@bao2025_cap] and Horvitz–Thompson inverse-probability weighting (IPW) [@horvitz1952]—with preprints on delayed [@elhalabi2026_preprint] and capacity-limited feedback [@wang2026_preprint]—do not transfer coverage guarantees directly to overlapping, conservation-coupled queues where withholding control incurs physical delay.

Here we couple downstream-anchored queue-extension endpoints, aligned label clocks and uniform full-demand delay accounting to measure both information gained and delay paid when withholding metering to learn, keeping empirical archives separate from simulated counterfactuals (Table 1). Across three corridors, we show that the traffic cost of learning extends well past the observation window—in Barcelona, single-probe excess delay rises from $+1.51$ veh-h inside the 20-min label window to $+9.86$ veh-h afterward within a $+13.96$ veh-h shift penalty over censored adaptation—while redistributing $+5.73$ veh-h onto upstream cross-streets above always metering and leaving negative coverage below 90% across all three unmixed counterfactual targets.

**Table 1 | Estimand, information clock, evaluation counterfactual and independent unit across evidence tiers.**

| Tier | Source / design | Target estimand | Info. clock | Eval. counterfactual | Continuity | Statistical unit ($n$) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Observational | NGSIM trajectories [@ngsim2017] | Rear-bumper growth & crossing | 0.1 s | Observed cycles | Continuous 15 min | Sampled lane-cycles (148; 246; non-i.i.d.) |
| Observational | UDOT Signal 7181 [@samandar2023] | 5-s occ. $\\ge 0.60$; 5-model RMSE | 0.1 s / 10 s | Observed cycles | Continuous evenings | Signal cycles (5,471; day / day×app.) |
| Observational | California archive [@gou2025_traffident] | Upstream drop / shadow proxy | 5 min | Matched pairs | Retrospective | Matched pairs (67,249) |
| Observational | Paris Open Data | Upstream occ. / shadow proxy | 1 h | Matched pairs | Retrospective | Pairs (149; 62 day clusters) |
| Observational | Austin Open Data | Travel-time drop proxy | 15 min | Matched pairs | Retrospective | Matched pairs (50) |
| Static sim. | 3-city pressure & BCN $2\\times 2$ | Full-demand excess delay | Known / $t_0+30,70$ s | Paired fixed timing | Independent event | Seeds (20 / cell; 2,720 runs) |
| Static replay | 3-city same-clock & IPW MC | $\\rho_{{\\mathrm{{crit}}}}$ / local contact; delay | $t_0+60$ s | Offline $Y_i(\\bar{{0}})$ | Independent event | Events (200; 100; 100; 1 path) |
| Developmental | Live 110-min shifts (capped) | Local $\\le 25$ m / $\\rho \\ge 0.45$ | $t_0+60$ s | Realized & $Y_i(\\bar{{0}})$ | Traffic in shift; cal. across 8 | Adaptive histories (6) |
| Pre-specified | Continuous 90-min shifts | Queue ext. $\\le 25$ m | $t_0+60$ s | Unmixed $Y_i(\\bar{{0}}), \\pi_0, \\pi_{{>i}}$ | Traffic in shift; cal. across 4 | Adaptive histories (20) |
| Context | 40-city OpenStreetMap cores | Static arterial spacing | Static map | Descriptive only | None | Cities (40; 14,204 links) |

## Results

### Post-reopening queue extension and matched-inflow kinematics

Under a triangular fundamental diagram with complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ from initial queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 1a), inflow $(q_{{\\mathrm{{in}}}}, k_{{\\mathrm{{in}}}})$ grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. Reopening at $t_c = t_0 + \\Delta$ emits a release wave ($w > s$) overtaking the tail at [@taylor2017]

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

With reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, upstream contact starts strictly after reopening for duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$. Across a signal with effective green ratio $\\gamma \\in (0, 1)$, average-service slope $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$; under green-scaled demand ($q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$, whereas a two-point partial-closure check ($q_{{\\mathrm{{res}}}} > 0$) reverses that ordering. Twenty-eight finite algebraic identities were machine-checked in Lean 4 (Supplementary Table S1).

Sub-second trajectories [@ngsim2017] capture post-green sub-link growth without full upstream crossings (Fig. 1b). Double-precision gate checks across 542 length-ambiguous Peachtree entities (zero gate crossings; Supplementary Table S6) yield outward-rounded enclosures of **$[{cm12['ge_5m_outward_bound'][0]}, {cm12['ge_5m_outward_bound'][1]}]$** ($\\ge 5$ m, margin {cm12['min_margin_to_5m_m']:.3f} m) and **$[{cm12['ge_10m_outward_bound'][0]}, {cm12['ge_10m_outward_bound'][1]}]$** ($\\ge 10$ m, {cm12['min_margin_to_10m_m']:.3f} m) on 147 common cycles, and **$[{un12['ge_5m_outward_bound'][0]}, {un12['ge_5m_outward_bound'][1]}]$** / **$[{un12['ge_10m_outward_bound'][0]}, {un12['ge_10m_outward_bound'][1]}]$** on the 148-cycle union (peak $+44.7$ m, upper bound $\\le {un12['max_growth_ub_outward_m']:.2f}$ m; boundary cycle $[{g_lo2:.2f}, {g_hi2:.2f}]$ m; 25 distinct vehicles across 100 red frames at Intersection 5 northbound). Routine green onset is not incident clearance, and neither arterial dataset recorded a strict post-resumption first crossing: Peachtree **0/148**; Lankershim **20/246** crossed before red onset, 16/246 still crossed after resumption, **0/246** strict post-resumption first crossings.

At UDOT Signal 7181 (May 2018; 5,471 weekday evening cycles) [@smaglik2007; @samandar2023], **202/464 (43.5%; 3.69% of all cycles)** advance-detector crossings (5-s occupancy $\\ge 0.60$) arrived after green onset (median $+19.0$ s; Fig. 1c). Exact lane capacities give 0/5,471 routine wedge cycles ($\\Psi \\ge 1$), and a two-lane contrast falls to $+0.75$ pp ($P = 0.409$) under day-by-approach clustering. Under identical admitted inflow (3.86% cap; Fig. 1d), 10-s stop-zone RMSE drops from 0.657 (4-h constant) and 0.654 (108-s rolling, $-0.50\\%$) to 0.500 (point-queue, $-23.93\\%$), 0.459 (Newell LTM, $-30.18\\%$) and 0.448 (Godunov CTM, $-31.78\\%$, $r = 0.634$) [@daganzo1994; @daganzo1995; @yperman2007; @gentile2010; @godunov1959; @nie2008], jointly reflecting wave dynamics and each model's occupancy mapping (Supplementary Note 4).

![Fig1](figures_v15/Fig1.pdf)
**Figure 1 | Two-front kinematics, double-precision trajectory bounds and matched-inflow conservation.** **a**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and average-service secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$. **b**, Peak Peachtree 0.1-s rear-bumper trace ($+44.7$ m; single peak event out of 148 cycles, top) and 148-cycle growth distribution with outward-rounded mixed-assignment bounds and Lankershim crossing counts (bottom). **c**, UDOT Signal 7181 post-green arrival share (top) and clustered sensitivity contrasts (bottom). **d**, Five-model 10-s stop-zone RMSE under identical admitted inflow.

### Empirical phase structure and temporal-resolution reversal

Across five California freeway months (72,348 eligible incidents; 67,249 matched pairs; 5-min loops) [@gou2025_traffident], upstream congestion occurs 2.39–2.77 times as often as in matched incident-free windows (Fig. 2a–c). Broad post-clearance shadow rises 1.69–1.99-fold and unconditional wedge excess 1.87–4.67-fold (2.92-fold in November 2024), while conditional post-clearance share flips sign across months (Fig. 2b).

Coarser city feeds show attenuation and one reversal on grain-specific panels (Fig. 2c). In Paris 1-h loops ($n = 149$ pairs, 62 day clusters), overall upstream congestion rises from 24.16% to 38.26% (McNemar $P = 0.0025$; clustered $+4.79$ to $+23.45$ pp), broad shadow shows no detected shift (20.13% vs 18.12%, $P = 0.74$), and narrow post-clearance shadow reverses—**6.04% (9/149) vs 14.77% (22/149)** ($-8.72$ pp, $[-15.48, -1.46]$, $P = 0.0192$). Austin 15-min Bluetooth records ($n = 50$ unoverlapped pairs) show no detected shift (18.0% vs 20.0%, $P = 1.0$).

![Fig2](figures_v15/Fig2.pdf)
**Figure 2 | Empirical phase diagram and grain-separated cross-city contrasts.** **a**, Five-month California 5-min shadow proxy rate across model reach $\\Phi$ and $s/w$. **b**, Monthly unconditional wedge excess (left) and conditional post-clearance share (right). **c**, Matched incident versus comparison cohorts displayed separately by temporal grain and indicator family: California 5-min speed drops (left), Paris 1-h occupancy indicators showing the narrow-shadow reversal ($-8.72$ pp, middle) and Austin 15-min travel-time drops ($n = 50$, right).

### Loop thresholding, retrospective replay and selection-driven sign reversal

Virtual 6-m loops on NGSIM trajectories separate two errors of a 25% occupancy rule (Fig. 3a). At 10-s bins, false-positive rates are 10.7% (Peachtree) and 18.4% (Lankershim), while matched-duration false negatives stay below 1%: 0.0% (0/76) vs 0.36% (1/274) at 10 s, 0.0% vs 0.89% at 30 s, and undefined (0/0) vs 0.0% at 300 s. Against any physical arrival, widening bins from 0.1 s to 300 s drives washout false negatives from 1.0% to 68.2% (Peachtree) and 0.6% to 46.7% (Lankershim).

In California's held-out November 2024 replay (13,969 alerts at $t_0 + 10$ min; 29 censored), exact bounds across all $2^{{29}}$ completions (Fig. 3b; Supplementary Table S2) raise gradient-boosted AUROC from 0.5954 (geometry/clock) and 0.6143 (pre-incident flow) to **0.7484** ($[0.7451, 0.7495]$; ECE 0.0071 [@guo2017]) with live 5-min loops and 0.7583 adding incident type, below hindsight duration (0.7842) and severity (0.8516). Delayed two-sided Mondrian adaptive conformal inference [@vovk2005; @angelopoulos2023; @gibbs2021] attains **89.99% marginal, 89.58% positive and 90.03% negative coverage** (Fig. 3c), vs 1.2%–12.8% unstratified positive coverage. Abstaining on 56.95% lifts singleton $\\{{1\\}}$ precision (12.38% of alerts) to **26.69%** against the **8.95%** base rate (Fig. 3d, top).

In Salt Lake City single-event replays ($n = 200$), **pool-average precision thresholds reverse the sign of estimated benefit under selective triggering** (Fig. 3d, bottom; Supplementary Table S8). Across 40 matched-policy cells (960 runs; Supplementary Table S5), break-even precision $\\mathrm{{PPV}}^*$ spans 8.95%–24.13% against incident-free false alarms (frozen symmetric soft hold never breaks even at 0% bypass: $G_{{\\mathrm{{TP}}}} = -36.57$ veh-h) and 0.0%–6.72% on 120–180 s closures for fixed hold, directional soft hold and calibrated symmetric hold, **but reaches 80.34%** ($G_{{\\mathrm{{TP}}}} = +5.74$, $C_{{\\mathrm{{FP}}}} = +23.45$ veh-h) for frozen symmetric soft hold at 20% bypass (180 s). Exact per-acted benefit $B_A = p_A G_A - (1 - p_A) C_A$ departs from pool averages by $p_A(G_A - G_{{\\mathrm{{all}}}}) - (1 - p_A)(C_A - C_{{\\mathrm{{all}}}})$ (Supplementary Note 1). On 0%-bypass fixed hold (pool $\\mathrm{{PPV}}^* = 58.8\\%$), reference singleton alerting hits $p_A = 74.4\\%$, predicting **${ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f}$ veh-h**, yet realizes **$B_A = {ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$ veh-h** (gap **{ba_fh_ref['selection_gap_per_acted_vehh']:+.2f}**). Under 0%-bypass directional soft hold, reference alerting matches pool averages (**{ba_ref['B_A_saved_per_acted_vehh']:+.2f}** vs {ba_ref['B_naive_pool_per_acted_vehh']:+.2f}), while censored alerting incurs a **{ba_cen['selection_gap_per_acted_vehh']:+.2f} veh-h** gap.

![Fig3](figures_v15/Fig3.pdf)
**Figure 3 | Loop thresholding, retrospective replay and selection-driven benefit reversal.** **a**, Physical 6-m loop occupancy-rule false-positive rate versus washout false-negative rate (top) and UDOT sub-cycle correlation (bottom). **b**, California 10-min gradient-boosted AUROC with sharp bounds across $2^{{29}}$ completions. **c**, Daily coverage and abstention under delayed Mondrian adaptive conformal inference. **d**, California singleton precision frontier (top) and Salt Lake City exact trigger-conditional benefit $B_A$ versus pool-average estimates, highlighting the 0%-bypass fixed-hold sign reversal (bottom).

### Corridor geometry, movement-level pressure and demand-protocol factorization

Across three OpenStreetMap corridors in SUMO [@sumo2018] (Fig. 4a)—Salt Lake City 700 East (402.0 m block, peak 1,396.5 veh h$^{{-1}}$), Paris Boulevard Saint-Germain (201.9 m; adjacent 86–140 m; peak 869.8 veh h$^{{-1}}$) and Barcelona Carrer de València (151.2 m; synthetic 1,350 veh h$^{{-1}}$ matching station 4047 $\\approx 1,357$, and count-scaled 1,874.9 veh h$^{{-1}}$ from two-lane stations 4073/4063 via $K = 0.070$; cross-street inflows synthetic)—signed Varaiya max-pressure [@varaiya2013] and capacity-aware Grégoire backpressure [@gregoire2015] separate corridor response sharply (Fig. 4b). On Paris, every controller increases delay ($+4.48\\%$ to $+19.11\\%$). On Barcelona at 1,350 veh h$^{{-1}}$, Grégoire adds $+9.59\\%$–$+10.21\\%$, wave-hold adds $+0.74\\%$–$+0.93\\%$, and post-hoc no-hold yields $-0.73\\%$ ($[-1.20\\%, -0.21\\%]$ at 20% bypass). On Salt Lake City (0% bypass), uninformed signed Varaiya ($-8.78\\%$) and Grégoire ($-8.84\\%$, 70% wins) cut delay, whereas disabling only the blocked phase traps queues ($+36.81\\%$ and $+35.83\\%$); directional soft hold ($-23.9\\%$, $-45.9$ veh-h, $[-117.9, +26.4]$) and fixed hold ($-28.8\\%$, $-55.3$, $[-121.7, +12.0]$) lower means with 20-seed intervals spanning zero.

In Barcelona, **the timing and exit protocol bundle shifts metering impact more strongly than raising demand alone** (800-run $2 \\times 2$ factorial, 360-s 4-lane closure; Fig. 4c; Supplementary Table S4). Under the fixed-exit bundle (68/12-s split, $t_0+30$ s; 0% bypass), raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ shifts delay change by $+{c2f0['NoHold']['pure_demand_under_P_old_vehh']:.2f}$ (No-hold, {_c2p('d1350_P_old_b0','NoHold')} to {_c2p('d1875_P_old_b0','NoHold')}), $+{c2f0['FixedHold']['pure_demand_under_P_old_vehh']:.2f}$ (Fixed hold), $+{c2f0['SA_WH']['pure_demand_under_P_old_vehh']:.2f}$ (Soft hold) and $+{c2f0['Gregoire_Exact']['pure_demand_under_P_old_vehh']:.2f}$ veh-h (Grégoire). Switching to the state-exit bundle (52/28-s split, $t_0+70$ s, recovery exit capped at $t_0+660$ s) at 1,874.9 veh h$^{{-1}}$ shifts fixed hold by **{c2f0['FixedHold']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** ({_c2p('d1875_P_new_b0','FixedHold')}) and soft hold by **{c2f0['SA_WH']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** ({_c2p('d1875_P_new_b0','SA_WH')}, 20/20 cap exits); because split, onset and exit changed together, this reflects the bundle rather than adaptive exit alone. Across 2–4-lane closures ($n = 100$; Fig. 4d; Supplementary Table S11), soft-hold savings concentrate in partial closures—**{bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (2L) and **{bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (3L) at 0% bypass ({bl2['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% / {bl2['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% at 20%)—while full 4-lane closures span zero (**{bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%**, {fci(bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_ci95'])}, 0%; **{bl2['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%**, 20%) and hard cut-offs harm all strata ($+7.29\\%$–$+12.99\\%$). On Salt Lake City ($n = 200$; Fig. 4e; Supplementary Table S9), static directional soft hold yields negative means across all movement classes ({sim_b0['n_simultaneous_strictly_neg']}/{sim_b0['n_classes']} simultaneous max-$|t|$ 95% CIs strictly negative for 0% reference alerting; {sim_b20['n_simultaneous_strictly_neg']}/{sim_b20['n_classes']} for 20% always metering).

Across 40 global $4 \\times 4$ km OpenStreetMap cores (Supplementary Fig. S1; Supplementary Table S19; 132,590 arterial segments, 78.38% one-way), legal one-way routing yields **14,204** ordered signal links across **40/40** cities (city median **162.1 m**; ${bdir[0]}/{bdir[1]}/{bdir[2]}$ in $<140$ / $140\\text{{–}}260$ / $\\ge 260$ m), situating our three blocks across short-to-long spacing as descriptive geometry only (degree-2 simplification [@boeing2025] gives 902 extra components vs 911 under a 40-m path rule; Supplementary Note 6).

![Fig4](figures_v15/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and approach delay.** **a**, Peak occupancy maps on Salt Lake City, Paris and Barcelona OpenStreetMap networks. **b**, Signed Varaiya and capacity-aware Grégoire benchmarks versus upstream metering (360-s closure, 95% bootstrap CI; asterisk, post-hoc Barcelona 1,350 no-hold). **c**, Single-factor Barcelona $2 \\times 2$ demand $\\times$ protocol-bundle factorial ($n = 800$, 0% bypass). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures stratified by blocked-lane count ($n = 100$). **e**, Salt Lake City static approach-level delay changes ($n = 200$) showing marginal (thick) and simultaneous max-$|t|$ (thin) 95% CIs.

### Queue-extension endpoints and three counterfactual feedback targets

Counting isolated slow vehicles near an upstream entry inflates spillback (Fig. 5a; Supplementary Table S7a). Requiring a **single-seed downstream-anchored critical-approach external-edge queue extension** ($y_{{\\mathrm{{chain}},25}}$, seeded from the downstream-most slow vehicle $\\le 25$ m from the stop line and chained across $\\le 15$-m gaps on $E_{{\\mathrm{{crit}}}}$ in $(t_0+60, t_0+1200]$ s) removes **79/200 (39.5%; 79/142 = 55.6% of local positives)** on Salt Lake City (31.5% prevalence; calibration AUROC **{ca_slc['cal_auroc']:.4f}**) and **7/200 (3.5%; 7/184)** on Barcelona (88.5%, AUROC **{ca_bcn['cal_auroc']:.4f}**, $n_0 = 11$). Restricting same-lane chains strictly to legal end-to-end road-network through tracks (dead-end drop lanes excluded) confirms identical 1-s hits on Salt Lake City (**{slc_ct['y_v15_strict_through_ext_25m']}/200**; 5-s {slc_ct['y_primary_ext_pool_sust5s']} pooled vs {slc_ct['y_v15_strict_through_ext_sust5s']} through; $\\rho = {c2_slc['spearman_ext_through_vs_rho'][0]:.4f}$) and Barcelona (**{bcn_ct['y_v15_strict_through_ext_25m']}/200**; $\\rho = {c2_bcn['spearman_ext_through_vs_rho'][0]:.4f}$), while {par_through_clause}. Inserting exact junction internal lengths and internal-lane slow vehicles (+49.99 m SLC, +3.00 m Barcelona, +6.32 m Paris) keeps 1-s pooled / through counts identical (**{slc_ct['y_v15_phys_int_pool_25m']}/{slc_ct['y_v15_phys_int_through_25m']}**, **{bcn_ct['y_v15_phys_int_pool_25m']}/{bcn_ct['y_v15_phys_int_through_25m']}**, **{par_ct['y_v15_phys_int_pool_25m']}/{par_ct['y_v15_phys_int_through_25m']}**) while trimming 5-s sustained hits slightly on SLC (61 to 59 through) and Paris (199 to 194). On Salt Lake City, the {slc_tm['total']} chain positives without simultaneous blocked-link slow traffic first hit as follows: {slc_clr_clause} (temporal co-occurrence rather than vehicle continuity across the junction). Paris hits **{par_ct['y_primary_ext_pool_25m']}/200 (99.5%)** and exits dynamic testing under the stopping rule. Across four sensing tiers (720 runs; Supplementary Table S7b), adding **known blocked-lane count** to 6-m loops beats loops alone on SLC sustained contact (**{slc_lpn_s5:.4f}** vs {slc_loop_s5:.4f}; full-link plus lanes **{slc_full_s5:.4f}**) and exceeds full-link plus lanes on Barcelona entry occupancy $\\ge 50\\%$ (**{bcn_lpn_r50:.4f}** vs **{bcn_full_r50:.4f}**; loops alone {bcn_loop_r50:.4f}; only 6 held-out test negatives, $74/80$ positive); Paris separates single-class test targets (`240/240`, `239/240`; `80/0` test) from entry occupancy (`4/240`, unfitted with `2/100` training positives).

In static Salt Lake City single-event replays ($n = 200$, one realized path; Supplementary Table S8), always metering differs from reference alerting by {pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f} veh-h/event ({fci(pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}) at 0% bypass and leads by **{pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f}** ({fci(pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}) at 20%. Action censoring cuts negative coverage from 92.1% to 81.4%; across 1,000 Monte Carlo draws, unweighted probing stalls at 83.3% ($q = 20\\%$), whereas Horvitz–Thompson IPW ($w = 1/q$) averages 90.0% at $q = 15\\%$ ($[82.1, 95.7]\\%$; Supplementary Table S10). On developmental 110-min shifts ($n = 6$ histories; Supplementary Table S12), $t_5$ CIs for Paris adaptive delay ($+39.4$, $[-12.6, +91.3]$), SLC 20% prior-calibrated ({d_slc2_pri['diff_mean']:+.1f}, {fci(d_slc2_pri['diff_t_ci95'])}) and BCN IPW-15% minus censored ({d_bcn_dp['diff_mean']:+.2f}, $P = 0.156$) span zero, while Paris showed **{d_par_ipw_tw['n_unmetered_disagree_yobs_vs_base']}/{d_par_ipw_tw['n_unmetered']} (26.7%)** unmetered baseline disagreement (**85.1%** unweighted realized, **46.2%** IPW realized vs **42.9%** baseline negative coverage; Fig. 5c, right).

For the pre-specified continuous-shift study (**1,680 shifts, 960 exogenous slots, $n = 20$ independent 4-shift histories/stratum**, separate seeds across SLC 0% and 20%; Supplementary Table S14), both serialized state-reload modes **passed 0/9** same-policy controls (slots 0–1; 1/9 flip each; max observation-window vehicle-count integral differences **{c0_def['max_occ_win_diff_vehh']:.2f}** and **{c0_rng['max_occ_win_diff_vehh']:.2f} veh-h**). Common-prefix replay from $t = 0$ **passed 9/9** across all recorded vehicle, traffic-light, controller, tail, detector (inactive before clearance at fork), buffer, observation-window and 5,400-s delay checks (**0.0** difference vs archived shifts; Supplementary Table S13).

Evaluating all **2,880/2,880** adaptive arm-events without missingness ({hom_rep_tot:,} explicit replays plus identical-parent reuse) separates three counterfactual worlds (Fig. 5c, left; Supplementary Table S15): external $Y_i(\\bar{{0}})$, fixed-holdout $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ (past actions kept; current and later slots unmetered), and live-continuation $Y_i(\\mathcal{{H}}_i, 0; \\pi_{{>i}})$ (later actions re-evolved adaptively [@murphy2003_dtr]). Moving from unseeded serialized hybrid evaluation to common-prefix fixed-$\\pi_0$ shifts probe-weighted negative coverage in **two order-dependent steps** (Fig. 5b; Supplementary Table S15b): SLC 0% **71.5% → 69.8% ({sd_s0['stepdown_pp_old_to_prefix_hyb_reload_effect']:+.2f} pp reload) → 67.1% ({sd_s0['stepdown_pp_prefix_hyb_to_hom_pi0_unification_effect']:+.2f} pp target unification)**; SLC 20% **76.4% → 73.7% ({sd_s2['stepdown_pp_old_to_prefix_hyb_reload_effect']:+.2f} pp) → 71.4% ({sd_s2['stepdown_pp_prefix_hyb_to_hom_pi0_unification_effect']:+.2f} pp)**. Most $\\pi_{{>i}} \\ne \\pi_0$ flips occur on **non-alerted** events ({s0_dis['non_alert_obs_vs_pi0_hidden_in_v12_hybrid'][0]}/146, {s2_dis['non_alert_obs_vs_pi0_hidden_in_v12_hybrid'][0]}/164 vs {s0_dis['probed_obs_vs_exact_pi0_rng_free'][0]}/33, {s2_dis['probed_obs_vs_exact_pi0_rng_free'][0]}/26 probed). Across all three pure worlds, SLC probe-weighted negative coverage spans **67.0%–73.0%**: 0% bypass **{_p1(h_s0_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s0_ipw['world_homogeneous_pi_cont']['neg_all'])}** ($P > 0.75$ vs censored); 20% bypass **{_p1(h_s2_ipw['world_external_all_baseline']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])} / {_p1(h_s2_ipw['world_homogeneous_pi_cont']['neg_all'])}** ({s2_sw_pi0['pooled_diff_pp']:+.2f} pp pooled, $+5.60$ $[+0.20, +11.00]$ pp trajectory mean over censored under $\\pi_0$, exact $P = 0.0469$ from 7/20 non-zero pairs; under external $\\bar{{0}}$, 5 tied pairs give exact sign-flip $P = {s2_sw_ext15['exact_sign_flip_p']:.4f}$ vs asymptotic ${s2_sw_ext15['wilcoxon_p']:.4f}$). Positive-coverage rises ($+5.2$ to $+9.5$ pp from $\\pi_0$ to $\\pi_{{>i}}$) reflect event-set shifts under later metering, not better prediction. Barcelona has 3–6 negatives/320 (100% covered). Under IPW-20% ($w = 5$), SLC ($n_0 = 59$) crosses $\\alpha_0 < 1/(n_0+1)$, so standard augmentation ($q_0 = 1.0$) trims alerts (57.8% to 54.4%; 52.8% to 48.8%) and slightly lifts fixed-$\\pi_0$ negative coverage ({_p1(h_s0_cap['world_homogeneous_pi0']['neg_all'])} $\\to$ {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])}; {_p1(h_s2_cap['world_homogeneous_pi0']['neg_all'])} $\\to$ {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])}); Barcelona has zero negative probes, leaving both rules identical (65.0%).

![Fig5](figures_v15/Fig5.pdf)
**Figure 5 | Queue-extension geometry, coverage step-down and unmixed counterfactual targets.** **a**, Top: single-seed gap rule (`[1,6]` vs `[24,29]` m cut by 18-m gap) and Paris legal through connections (`1 -> 0`, `2 -> 1`, curb drop lane excluded). Bottom: five-endpoint taxonomy ($n = 600$ baseline episodes) comparing local contact, primary external-edge pooled, strict through-lane external and junction internal-link-inclusive counts. **b**, Order-dependent negative-coverage step-down for augmented probe-weighted calibration separating reload differences from target unification with exact integer fractions. **c**, Left: three unmixed all-event counterfactual worlds ($n = 20$ independent histories; annotations show $\\pi_0 - \\bar{{0}}$ in pp). Right (dashed frame): developmental Paris 0% ($n = 6$, $\\rho \\ge 0.45$).

### Traffic cost of learning, same-ledger dynamics and approach-level incidence

In Barcelona simulations, 20% holdout probing on singleton alerts adds **${bcn_tot:+.2f}$ veh-h per 90-min shift** ({fci(tbc['total_diff']['t_ci95'], 2)}, $P = {fmt_p_inline(tbc['total_diff']['wilcoxon_p'])}$; $n = 20$ histories; Fig. 6a; Supplementary Table S16a) over censored adaptation. Across 480 pair-shifts, **{id303['n_identical_action_pairs']}/480** shared identical action vectors (`0.0` archived delay difference); the rest required {c1_14['total_distinct_5400s_runs']:,} de-duplicated 5,400-s simulator calls. Partitioning differing slots into probe overrides ($P = {tb['n_P_slots']}$) and other differences ($E = {tb['n_E_slots']}$, arising in 2/20 histories), symmetric Shapley allocation [@shapley1953_value] assigns **${bcn_sh_p:+.2f}$ veh-h** ({fci(tbc['shapley_probe']['t_ci95'], 2)}, $P = {fmt_p_inline(tbc['shapley_probe']['wilcoxon_p'])}$) to probe decisions and **${bcn_sh_e:+.2f}$** ({fci(tbc['shapley_adapt']['t_ci95'], 2)}, $P = {fmt_p_inline(tbc['shapley_adapt']['wilcoxon_p'])}$) to other decisions (forward `other | probe` = **${bcn_fwd_e:+.2f}$**; Barcelona augmented and capped arms share identical actions). Salt Lake City $t_{{19}}$ intervals span zero: 0% bypass **${ts0c['total_diff']['mean']:+.2f}$** ({fci(ts0c['total_diff']['t_ci95'], 2)}; probes **${ts0c['shapley_probe']['mean']:+.2f}$**, other **${ts0c['shapley_adapt']['mean']:+.2f}$**); 20% bypass **${ts2c['total_diff']['mean']:+.2f}$** ({fci(ts2c['total_diff']['t_ci95'], 2)}; **${ts2c['shapley_probe']['mean']:+.2f}$** vs **${ts2c['shapley_adapt']['mean']:+.2f}$**).

Evaluating the uniform per-vehicle positive-part excess-delay ledger $J(h; a)$ independently at $t_1 = t_{{\\mathrm{{issue}},p}}$, $t_2 = \\min(5399, t_{{0,p}}+1200)$ and $H = 5400$ s resolves **when** probing delay accrues (Fig. 6b; Supplementary Table S16b–c; pre-issue `0.0`, telescoping $\\le {res_up}$, class sum $\\le {cls_up}$, 4-decimal archive parity ${par_ms_clause}$ veh-h). On Barcelona, single-probe excess delay is **${bcn_in_j:+.2f}$ veh-h** ({bcn_in_pct:.1f}% of ${bcn_tot:+.2f}$; legacy count integral ${bcn_nexp_in:+.2f}$) in $(t_1, t_2]$ and **${bcn_po_j:+.2f}$ veh-h** ({bcn_po_pct:.1f}%) in $(t_2, 5400]$ (clamping difference ${bcn_clp:+.5f}$ veh-h). In an exploratory post-hoc paired readout on locked histories (unequal windows, cumulative delay not intensity), post-window exceeds in-window delay by **${pvi_bcn['post_minus_in_mean']:+.2f}$ veh-h/shift** ({fci(pvi_bcn['formula_t19_ci95'], 2)}). Post-$t_2$ departures carry **${bcn_coh_post:+.2f}$ veh-h** (**{coh_d['pct_of_single_probe_full_shift_11_37']:.1f}%** of single-probe $+11.37$; {coh_d['pct_of_single_probe_post_window_9_86']:.1f}% of post-window $+9.86$; {coh_d['pct_of_full_policy_shift_diff_13_96']:.1f}% of total $+13.96$). Multi-probe interaction $M(h)$ (**${bcn_mu_tot:+.2f}$**, $P = {fmt_p_inline(tbc['multi_jpos_total']['wilcoxon_p'])}$) splits into **${bcn_mu_in:+.2f}$** ($\\le \\max t_2$) and **${bcn_mu_po:+.2f}$** ($> \\max t_2$). Late-shift (60–90 min) 30-s differentials show higher mean halted queues on critical cross ($+3.13$, 60/60 bins positive), upstream arterial ($+1.98$, 40/60), upstream cross ($+1.41$, 55/60) and critical ($+0.58$, 20/60) links plus system-wide unentered ($+4.18$, 60/60) and running ($+13.39$, 60/60) vehicles (Fig. 6b, bottom)—residual carryover compounded across later blockages rather than one unobstructed wave.

Across full policies ($n = 20$; Fig. 6c; Table 2; Supplementary Table S14), ex-ante net benefit actuated 100% on Barcelona ($C_{{\\mathrm{{cal}}}} = -5.30$), saving **$-93.16$ veh-h/shift ($-14.52\\%$, $P = 2 \\times 10^{{-6}}$, 20/20)** and beating probing by **$-50.76$**. On Salt Lake City 0% ($p_{{\\mathrm{{thr}}}} = 0.020$, 97.8% acted), ex-ante saved **$-225.09$ ($-21.86\\%$)** vs always metering **$-233.77$ ($-22.70\\%$; diff. {s0_alw_ex['diff_mean']:+.2f}, $P = 0.938$)**. On Salt Lake City 20%—reusing the 0% model ({sh_flp}/100 flips; AUROC {sh_b0['auroc']:.4f} $\\to$ {sh_b2['auroc']:.4f}; Brier {sh_b0['brier']:.4f} $\\to$ {sh_b2['brier']:.4f}; Supplementary Table S18)—single-event $C_{{\\mathrm{{cal}}}}$ jumped 22-fold ($+1.09 \\to +23.79$ veh-h; 35-fold above $+0.67$ median) while $G_{{\\mathrm{{cal}}}}$ fell ($+53.61 \\to +35.04$). In $p_{{\\mathrm{{thr}}}} = C/(G+C)$ (stored `{p_st:.6f}`), swapping $C$ alone gives `{p_sw_c:.4f}` vs `{p_sw_g:.4f}` for $G$. Withholding 46.9%, ex-ante averaged **$+61.50$ veh-h** vs always metering **$-119.36$** (diff. **$-180.86$**, $[-313.58, -48.14]$, $P = 0.0042$).

Crucially, **corridor-total savings do not protect every approach** (Fig. 6d; Supplementary Table S17). Selective arms yield 5/5 simultaneously strictly negative classes on SLC 0% (always metering 3/5) and 0/6 on SLC 20%. On Barcelona 0%, selective arms add **strictly positive simultaneous mean delay on upstream cross-streets**: **${bcn_up_cen['diff_mean_vehh']:+.2f}$** ({fci(bcn_up_cen['simultaneous_max_t_ci95_vehh'], 2)}; Holm $P \\approx 0.0655$) censored and **${bcn_up_ipw['diff_mean_vehh']:+.2f}$** ({fci(bcn_up_ipw['simultaneous_max_t_ci95_vehh'], 2)}) probe-weighted, vs no change detected under always metering (**${bcn_up_alw['diff_mean_vehh']:+.2f}$**, {fci(bcn_up_alw['simultaneous_max_t_ci95_vehh'], 2)}). Direct paired contrasts separate both baselines: probe-weighted adds **${bcn_up_ia['diff_mean_vehh']:+.2f}$ veh-h** (sim. {fci(bcn_up_ia['simultaneous_max_t_ci95_vehh'], 2)}, marg. {fci(bcn_up_ia['marginal_t19_ci95_vehh'], 2)}) versus **always metering**, and **${bcn_up_ic['diff_mean_vehh']:+.2f}$** (sim. {fci(bcn_up_ic['simultaneous_max_t_ci95_vehh'], 2)}, marg. {fci(bcn_up_ic['marginal_t19_ci95_vehh'], 2)}) versus **censored adaptation**.

![Fig6](figures_v15/Fig6.pdf)
**Figure 6 | Probing cost allocation, same-ledger dynamics, shift outcomes and approach-level incidence.** **a**, Symmetric two-factor Shapley allocation ($\\phi_P$ probe overrides, $\\phi_E$ other action differences, $I_{{PE}}$ interaction; $H = 5,400$ s, $n = 20$ histories, $t_{{19}}$ 95% CI; baseline: censored adaptation) for Barcelona 0% (left) and Salt Lake City (right). **b**, Top: Barcelona 0% exact same-ledger cumulative excess-delay difference $\\Delta J(h)$ versus censored adaptation on a 60-s grid (shaded band: $t_{{19}}$ 95% CI on total; exploratory paired post minus in $= +8.35$ $[+2.87, +13.83]$ veh-h/shift). Bottom: 30-s mean halted-vehicle (link groups) and system-wide unentered waiting-vehicle differentials across the 90-min shift (dotted lines: 4 nominal blockage onsets $\\pm 30$ s). **c**, Full-policy shift delay changes versus fixed timing ($n = 20$ histories, $t_{{19}}$ 95% CI). **d**, Barcelona 0% approach-level delay shifts versus fixed timing (simultaneous max-$|t|$ 95% CIs; inset separates direct paired upstream cross-street contrasts versus always metering and versus censored adaptation).

**Table 2 | Policy trade-offs across evaluated scenarios and comparison regimes (direct paired contrasts shown explicitly).**

| Scenario & regime | Eval. unit ($n$) | Always meter | Selective / ex-ante arm | Direct paired contrast | Key trade-off / unfavorable outcome |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay ($\\rho \\ge 0.45$) | Events ($100$) | $+3.43\\%$ | Ref. $\\{{1\\}}$ $+1.57$ veh-h | Fixed timing lower | All metering increases delay ($+0.5$–$+3.4\\%$) |
| Paris 0% dev. shifts ($\\rho \\ge 0.45$) | Histories ($6$) | $+2.30\\%$ ($t_5$ spans 0) | IPW-15% $+3.95\\%$ ($t_5$ spans 0) | Unmet. disagr. 26.7% | Realized neg. cov. 85.1% vs base 42.9% |
| BCN 1,350 fixed 360-s | Seeds ($20$) | Soft hold $+0.74\\%$ | Post-hoc no-hold $-0.73\\%$ | Bundle-sensitive | Wave-hold unconfirmed; Grégoire $+9.6$–$+10.2\\%$ |
| BCN 1,875 static ($n=100$) | Events ($100$) | Soft hold $-6.39\\%$ | 2L $-10.2\\%$; 3L $-8.8\\%$ | 4L $-2.88\\%$ (spans 0) | Hard cut-off $+7.3$–$+13.0\\%$; cap 37–46% |
| BCN 1,875 pre-spec. shifts | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | Ex-ante $-14.52\\%$; Probe $-6.61\\%$ | Alw.−Probe $-50.76$ | Probe−Cens. $+13.96$; up. cross $+5.73$ vs Alw. |
| SLC 0% static replay | Events ($200$, 1 path) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | Alw.−Ref. $-3.25$ (spans 0) | Fixed hold $B_A$ flips ($+5.31 \\to -29.54$) |
| SLC 0% pre-spec. shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | Ex-ante $-21.86\\%$; Probe $-15.01\\%$ | Alw.−Ex. $-8.68$ ($P=0.94$) | All arms $< 0$; $\\pi_0$ neg. cov. {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} |
| SLC 20% static replay | Events ($200$, 1 path) | $-22.63\\%$ ($-39.14$) | Ref. $\\{{1\\}}$ $-8.34\\%$ ($-14.42$) | Alw.−Ref. $-24.72$ ($<0$) | Frozen sym. soft hold 180 s $\\mathrm{{PPV}}^*=80.34\\%$ |
| SLC 20% pre-spec. shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | Ex-ante $+6.85\\%$; Probe $+2.69\\%$ | Alw.−Ex. $-180.86$ ($P=0.004$) | Right-tail $C_{{\\mathrm{{cal}}}}$ ($+23.79$ vs med $+0.67$) |

## Discussion

### Operationalizing the traffic cost of learning

Acquiring a counterfactual label incurs an urban delay cost governed by corridor geometry, target policy and approach incidence. Unlike selective-label audits without queue persistence [@lakkaraju2017_selective], general performative shifts [@perdomo2020_performative; @brown2022_stateful], static counterfactual conformal inference [@lei2021_conformal_ite] or switchback designs under finite carryover order [@bojinov2023_switchback], arterial holdout probes release queues into overlapping disruptions. In Barcelona, probe overrides explain $+14.49$ veh-h/shift (vs $-0.53$ at other decisions) of the $+13.96$ penalty over censored adaptation; the uniform ledger $J(h)$ separates **${bcn_in_j:+.2f}$ veh-h** inside the 20-min window from **${bcn_po_j:+.2f}$** afterward (plus **${bcn_mu_tot:+.2f}$** multi-probe interaction), tracking persistent queues across later blockages.

### Evaluation rule before fixed city thresholds

What transfers across cities is a **four-step evaluation protocol**, not fixed numeric thresholds: (i) anchor queue endpoints on legal through-lane connections (checking internal junction links); (ii) align label clocks to decision time and separate external, fixed-holdout ($\\pi_0$) and continuation ($\\pi_{{>i}}$) targets [@murphy2003_dtr]; (iii) evaluate full-demand excess delay on one ledger, separating timing/exit bundles from demand; and (iv) audit approach-level incidence directly. On Barcelona, net delay improved while selective triggering shifted $+3.86$–$+6.89$ veh-h/shift onto upstream cross-streets ($+5.73$ above always metering; $+3.03$ above censored).

### Selection heterogeneity and skewed decision costs

Pool-average break-even precision fails under selective triggering—flipping Salt Lake City 0% fixed hold ($+5.31$ expected vs $-29.54$ veh-h realized)—while skewed isolated false-positive costs ($+23.79$ mean vs $+0.67$ median on SLC 20%) inflate thresholds without capturing carryover (expected-delay optimization still requires means, not medians). Standard augmented quantiles turn conservative once $\\alpha_0 < 1/(n_0+1)$, trimming alerts and slightly lifting SLC fixed-holdout negative coverage ($66.0\\% \\to 67.1\\%$ at 0%; $69.3\\% \\to 71.4\\%$ at 20%), yet coverage remains below 90% under carryover.

### Scope and limitations

Empirical archives verify propagation components and retrospective detection rather than an end-to-end field intervention: California supplies 5-min freeway records, while arterial archives show sub-link growth (zero strict post-green first crossings: Peachtree 0/148, Lankershim 0/246), advance-detector lags (UDOT), a Paris 1-h narrow-shadow reversal ($-8.72$ pp) and a small Austin sample ($n = 50$). Closed-loop contrasts are microscopic SUMO counterfactuals on locked histories across three corridors—not an unseen city sample or field switchback trial [@arora2026_nc]; zero teleports or signal-safety violations do not certify field safety (10 legacy single-event collision warnings; Supplementary Table S20). Barcelona's 1,874.9 veh h$^{{-1}}$ scales daily counts via $K = 0.070$; cross-street inflows and 0%/20% diversion are exogenous; SLC 20% reused the 0% model; learning-based control was excluded; and the 40-city map audit is purely geometric.

## Methods

### Two-front kinematic bounds and formal checks

Under a triangular fundamental diagram (free-flow speed $v_f$, backward release speed $w > 0$, jam density $k_b$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L$ yields tail speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$ [@taylor2017], reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. Strictly post-reopening contact persists for $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$. Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$; when $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$. All 28 finite integer- or rational-scaled algebraic identities—including average selection discrepancy, two-factor Shapley summation [@shapley1953_value], cumulative cutoff telescoping and paired window-contrast variance—were checked in Lean 4 (Supplementary Table S1).

### Empirical archives and outward-rounded gate checks

**NGSIM trajectories.** Raw 0.1-s vehicle trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min session baselines (resolving 1,659 identifier collisions), bridged across intra-intersection links and aligned with FHWA signal logs. On Peachtree's 542 ambiguous-length entities, every raw 0.1-s frame was checked in double precision ($\\varepsilon = 10^{{-9}}$ m outward margin) against the $[L-10, L+60]$ m rear-bumper admission gate before computing outward-rounded mixed-assignment enclosures under the 15-m gap rule (Supplementary Table S6). Virtual 6-m vehicle-body loops evaluated a 25% occupancy rule over 0.1–300 s bins, leaving empty-denominator false negatives undefined.

**UDOT Signal 7181.** May 2018 high-resolution logs [@smaglik2007; @samandar2023] joined to the signal configuration workbook provided 5,471 weekday evening cycles (zero active preemptions). Advance-detector crossings used a causal 5-s trailing occupancy threshold $\\ge 0.60$ with day and day-by-approach clustered permutation tests. Five conservation models ($v_f = 17.88$ m s$^{{-1}}$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, $\\Delta x_{{\\mathrm{{eff}}}} = 28.96/29.72$ m, CFL $\\le 0.618$) received identical admitted inflow (3.864% shared excess, mass error $\\le 3.7 \\times 10^{{-10}}$; Supplementary Note 4).

**Municipal archives.** California 5-min records [@gou2025_traffident] spanned five months (May and October 2023; May, October and November 2024; 72,348 eligible incidents, 67,249 matched pairs). Hourly Paris records (`comptages-routiers-permanents`, `chantiers-perturbants`) used past 45-day baselines ($n = 149$ pairs, 62 day clusters; exact two-sided McNemar test). Austin 15-min Bluetooth records excluded 187 incident-overlapped comparison windows ($n = 50$ pairs). December 2024 Barcelona weekday gauging supplied stations 4073 (27,013 veh day$^{{-1}}$), 4063 (26,556 veh day$^{{-1}}$; mean $\\times 0.070 = 1,874.9$ veh h$^{{-1}}$) and 4047 (19,388 $\\times 0.070 = 1,357.2$ veh h$^{{-1}}$).

### Conformal calibration, queue-extension endpoints and counterfactual replay

On California November 2024 ($n = 13,969$ alerts at $t_0 + 10$ min; $M = 29$ censored), pairwise rank-swap sweeping computes exact minimum and maximum fixed-model AUROC across all $2^M$ completions. Two-sided delayed Mondrian adaptive conformal inference updates $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\gamma w_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{C}}(x_i)]),\\, \\alpha_{{\\min}},\\, \\alpha_{{\\max}})$ upon label maturation ($t_{{\\mathrm{{avail}}}} \\le t_{{\\mathrm{{issue}}}}$), alerting strictly when $\\hat{{C}}_i = \\{{1\\}}$. For a sorted class-$y$ calibration pool of size $n_y$, rank $k = \\lceil (n_y + 1)(1 - \\alpha_{{t,y}}) \\rceil$ returns $1.0$ when $k > n_y$ under standard augmentation and $s_{{(n_y)}}$ under capping (Supplementary Algorithm S2). Probed alerts remain unmetered with probability $q$ and update with weight $w_i = 1/q$ [@horvitz1952].

Following a pre-specified protocol across **{tot_runs:,} primary SUMO runs** (plus 1,000 auxiliary exogenous-alert runs and separately tabulated same-seed counterfactual replays; Supplementary Table S20), the primary endpoint $y_{{\\mathrm{{chain}},25}}$ tracks vehicles moving $\\le 1.5$ m s$^{{-1}}$ on ordered external critical-approach edges $E_{{\\mathrm{{crit}}}}$ during $(t_0 + 60,\\, \\min(T_{{\\mathrm{{end}}}}-1,\\, t_0 + 1200)]$ s, **seeded exclusively from the single downstream-most slow vehicle within 25 m of the stop line** and chained upstream across $\\le 15$-m gaps to $\\le 25$ m of the upstream entry (unclamped rear bumper $d_r = d_f + \\mathrm{{len}}$; Supplementary Algorithm S1). Secondary sensitivity audits restrict same-lane evaluation strictly to legal end-to-end road-network through tracks (excluding dead-end drop lanes) and incorporate junction internal link lengths and internal-lane slow vehicles. Stage 1 ($n = 1,100$ calibration runs: 600 zero-bypass baseline episodes [100 train, 100 calibration per city], 100 Salt Lake City 20%-bypass baseline calibration episodes and 400 paired metered calibration episodes) fit L2 logistic models at $t_{{\\mathrm{{issue}}}} = t_0 + 60$ s using five deterministic index folds; standardization and fitting excluded all calibration and live-shift records. Salt Lake City 20% reused the 0%-bypass logistic model while estimating $(G_{{\\mathrm{{cal}}}}, C_{{\\mathrm{{cal}}}})$ on 20%-bypass calibration pairs (Supplementary Table S18). Ex-ante thresholds used $p_{{\\mathrm{{thr}}}} = C_{{\\mathrm{{cal}}}} / (G_{{\\mathrm{{cal}}}} + C_{{\\mathrm{{cal}}}})$. Admission required $\\ge 5$ training and $\\ge 1$ calibration events per class (SLC 41/59, Barcelona 89/11; Paris stopped at 100/0). Stage 2 executed **20 independent adaptive histories** per eligible stratum (separate random seeds across strata) $\\times$ 4 sequential 90-min (5,400-s) shifts (shifts 0–1 nominal demand factors $[0.85, 1.15]$, shifts 2–3 surge $[1.00, 1.30]$; traffic reinitialized between shifts, calibration state carried across shifts) $\\times$ 4 overlapping blockages ($\\Delta \\in [60, 480]$ s, 900-s spacing vs 1,200-s horizon; actuation at $t_{{\\mathrm{{act}}}} = t_0 + 70$ s, leaving a 10-s lag) across 7 arms (1,680 shifts; $\\gamma = 0.04$, $q = 0.20$, clip $[0.001, 0.999]$).

For **unmixed three-world evaluation**, every adaptive event ($n = 2,880$) used common-prefix replay from $t = 0$ with identical seed, demand and prefix actions $A_{{<i}}$ (reusing parent labels whenever realized future actions already matched, and verifying $\\hat{{p}}_i, \\alpha_{{0,i}}, \\alpha_{{1,i}}$ against five-decimal archived logs at $t_0 + 60$ s). For **exact same-ledger decomposition**, differing slots between realized censored ($a^C$) and probing ($a^I$) action vectors were partitioned into probe overrides $P$ and other differences $E$, evaluating $a^{{(P)}}$, $a^{{(E)}}$ and every single-probe perturbation $a^{{(p)}}$ over 5,400 s (256 distinct de-duplicated calls, omitting optional order-swap runs not needed for the symmetric Shapley and single-probe terms; archived-delay parity verified within 4-decimal storage precision $5.01 \\times 10^{{-5}}$ veh-h) under the cumulative positive-part per-vehicle excess-delay ledger at arbitrary cutoff $h \\in (0, 5400]$ s:

$$J(h; a) = \\frac{{1}}{{3600}} \\sum_{{i : t_{{\\mathrm{{dep}}, i}} < h}} \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}(a), h) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, h - t_{{\\mathrm{{dep}}, i}}\\right)\\right).$$

Independent interval increments at $t_1 = t_{{\\mathrm{{issue}},p}}$, $t_2 = \\min(5399, t_{{0,p}}+1200)$ and $H = 5400$ s recover the exact full-shift excess delay ($J(5400) = D$), time-split multi-probe interaction $M(h) = [J(h; a^{{(P)}}) - J(h; a^C)] - \\sum_{{p\\in P}}[J(h; a^{{(p)}}) - J(h; a^C)]$, signed (unclamped) excess delay $J_{{\\mathrm{{sig}}}}(h)$ and approach-class sums $\\sum_c J_c(h) = J(h)$.

### Microscopic control, statistical inference and 40-city OSM audit

All SUMO [@sumo2018] runs used decoupled paired departure schedules (`time-to-teleport = -1`). Signed Varaiya (Eq. 21) [@varaiya2013] and capacity-aware Grégoire (Eq. 5, Alg. 1; $m = 2$, work-conserving tie-break) [@gregoire2015] are specified in Supplementary Note 3. State-based recovery exit ends actuation once trailing 20-s incident-link speed $\\ge 0.50 v_{{\\mathrm{{ff}}}}$, occupancy $\\le 0.25$ and halted count $\\le 2$ persist for 15 consecutive seconds (660-s cap). Single-event CIs use 10,000 paired bootstrap resamples for the mean alongside two-sided Wilcoxon signed-rank tests (excluding zero differences; asymptotic normal approximation when discordant pairs exceed 50 or exact mid-rank sign-flip enumeration on small tied samples). Approach-level analyses report marginal and simultaneous max-$|t|$ studentized CIs plus Holm–Bonferroni Wilcoxon $P$-values. Dynamic adaptive CIs cluster strictly by independent calibration history ($n = 6$ developmental $t_5$; $n = 20$ pre-specified $t_{{19}}$). For the 40-city OpenStreetMap audit (`trunk`, `primary`, `secondary`, `tertiary`; ramps excluded; $4 \\times 4$ km local projection, Liang–Barsky clipped), directed signal chains enforce `oneway` and roundabout tags with deflection $\\le 45^\\circ$ at multi-successor branches, and degree-2 vertices were collapsed before computing cluster-induced weakly connected components [@boeing2025].

## Data availability

Public empirical archives are available at USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`), City of Austin Open Data (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`: `f24b813b-f7ca-44fa-98e8-62efb35e72c5`, `5b2c39d8-2f51-4fc5-9478-a479b77f9a48`) and OpenStreetMap via Overpass API. Un-subsampled Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig6.csv`, `Source_Data_FigS1_osm40.csv`) and `Source_Data_Dictionary.csv` accompany this article; replicating raw dynamic simulations additionally requires the archived SUMO network inputs and Eclipse SUMO 1.25.0 runtime, whereas regenerating manuscripts and figures runs directly from the compact evidence summaries.

## Code availability

Simulation workers, movement-level pressure controllers, single-seed queue-extension, strict through-lane and internal-link operators, recovery-exit modules, common-prefix counterfactual replay and same-ledger cumulative cutoff decomposition scripts, double-precision NGSIM gate checks, directed OpenStreetMap simplification scripts, Lean 4 formal proofs, contract regression suites and figure builders are archived in the project repository and will be deposited in a persistent public archive with a software license upon submission/acceptance (reviewers will receive access upon submission).

## Acknowledgements

We thank the agencies maintaining open traffic archives (USDOT FHWA, UDOT, Caltrans/TraffiDent, Ville de Paris, City of Austin, Ajuntament de Barcelona) and OpenStreetMap contributors.

## Author information and declarations

*Submission checklist items to be finalized and signed off by the submitting authors prior to journal upload:* full author list, institutional affiliations, corresponding author contact details, individual author contributions (CRediT roles), licensing terms, and explicit disclosure of any AI-assisted coding, editing or analysis tools used in accordance with *Nature Cities* editorial policy.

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
    abs_wc = vfy.word_count(paras[0])
    body_paras = [p for p in paras[1:] if not p.startswith(("![Fig", "**Fig", "| ", "**Table "))]
    prose_wc = vfy.word_count("\n\n".join(body_paras))
    tot_wc = vfy.word_count("\n\n".join(paras[1:]))
    meth_wc = vfy.word_count(final_md[m_meth.end():m_da.start()])
    intro_txt = final_md[m_abs.end():final_md.index("## Results")].strip()
    intro_wc = vfy.word_count("\n\n".join(p for p in re.split(r"\n\s*\n", intro_txt)[1:] if not p.startswith(("| ", "**Table "))))
    disc_wc = vfy.word_count(final_md[final_md.index("## Discussion"):m_meth.start()])
    t_str = m_title.group(1).strip()
    print(f"Title ({len(t_str)} ch, punct={bool(re.search(r'[,;:.!?—–()\\[\\]]', t_str))}): {t_str}")
    print(f"Abstract={abs_wc} w (<=150) | Intro={intro_wc} w | Discussion={disc_wc} w")
    print(f"MainProse={prose_wc} w (<=3500) | MainInclCapsTables={tot_wc} w | Methods={meth_wc} w (<=3000)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
