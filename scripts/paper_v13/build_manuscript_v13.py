#!/usr/bin/env python3
"""Build Nature Cities v13.0 Manuscript Markdown (`paper/manuscript_v13_nature_cities.md`).

Editorial design:
  - Title (66 chars, zero punctuation, zero active verb):
    `Physical recovery and selective feedback in urban arterial control`
  - Unifying thesis: physical recovery couples congestion, observation, and selective
    feedback; carryover changes both which counterfactual world feedback describes and
    which disruptions make metering worthwhile.
  - Conclusion -> Mechanism -> Exact Condition throughout.
  - Zero internal engineering jargon, zero audit-log prose, zero repetitive defensiveness.
  - Table 1 maps every tier's estimand, clock, evaluation counterfactual, continuity rule,
    and independent statistical unit (separating CA, Paris & Austin archives; signal-cycle
    and non-i.i.d. lane-cycle units explicit).
  - Table 2 summarizes policy trade-offs with direct paired contrasts and unfavorable outcomes.
  - 5 main figures (`Fig1..5`) + Supplementary Fig. S1 (40-city OSM context).
  - All 58 references cited strictly sequentially `[1..58]`.
"""

from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v13"))
import build_v13_bibliography_and_archive as bibmod  # noqa: E402
import verify_v13_scientific_integrity as vfy  # noqa: E402

EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
BIB_PATH = ROOT / "paper/v13_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v13_nature_cities.md"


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
    c0_13 = load_json(EV13 / "v13_c0_restoration_fidelity_gate.json")
    ln13 = load_json(EV13 / "v13_c1_lane_endpoint_sensitivity.json")
    hm13 = load_json(EV13 / "v13_c1_homogeneous_all_event_targets.json")
    tl13 = load_json(EV13 / "v13_c2_exact_telescoping_hybrid_decomposition.json")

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
    bcn_lpn_r50 = bcn_s["y_recv_50"]["point_loop_plus_nblk"]["test_auroc"]
    bcn_full_r50 = bcn_s["y_recv_50"]["full_link_plus_nblk"]["test_auroc"]

    ba_b0 = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b0_SA_WH_Dir_Causal"]["triggers"]}
    ba_ref = ba_b0["Delayed_ACI_Ref_1"]
    ba_cen = ba_b0["ActionCensored_ACI_1"]
    ba_fh0 = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b0_FixedHold_Causal"]["triggers"]}
    ba_fh_ref = ba_fh0["Delayed_ACI_Ref_1"]

    pc_b0 = b13["slc_n200_unrounded_paired_contrasts"]["cells"]["b0_SA_WH_Dir_Causal"]
    pc_b20 = b13["slc_n200_unrounded_paired_contrasts"]["cells"]["b20_SA_WH_Dir_Causal"]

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
    ln_slc = ln13["cities"]["slc_700e_sb_osm"]
    ln_bcn = ln13["cities"]["barcelona_imd_1875"]

    # Restoration gate (V13-C0)
    c0_def = c0_13["summary"]["saveState_v12_default"]
    c0_rng = c0_13["summary"]["saveState_rng_prec8"]

    # Homogeneous 3-world all-event coverage (V13-C1-hom)
    h_s0_ipw = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Aug_IPW20"]
    h_s0_cen = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Aug_Censored"]
    h_s0_cap = hm13["strata"]["slc_b0"]["arms"]["Mondrian_Cap_IPW20"]
    h_s2_ipw = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Aug_IPW20"]
    h_s2_cen = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Aug_Censored"]
    h_s2_cap = hm13["strata"]["slc_b20"]["arms"]["Mondrian_Cap_IPW20"]

    s0_dis = h_s0_ipw["label_disagreements_exact_rng_free"]
    s2_dis = h_s2_ipw["label_disagreements_exact_rng_free"]
    s0_sw_pi0 = hm13["strata"]["slc_b0"]["same_world_neg_cov_contrasts"]["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    s2_sw_pi0 = hm13["strata"]["slc_b20"]["same_world_neg_cov_contrasts"]["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    s0_sw_cnt = hm13["strata"]["slc_b0"]["same_world_neg_cov_contrasts"]["homogeneous_pi_cont"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    s2_sw_cnt = hm13["strata"]["slc_b20"]["same_world_neg_cov_contrasts"]["homogeneous_pi_cont"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]

    # Exact zero-residual 5,400-s telescoping (V13-C2-tel)
    tb = tl13["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    tbc = tb["components_vehh_per_shift"]
    ts0 = tl13["strata"]["slc_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    ts0c = ts0["components_vehh_per_shift"]
    ts2 = tl13["strata"]["slc_b20"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    ts2c = ts2["components_vehh_per_shift"]
    tail_ratio_bcn = tbc["probe_post_window_tail_sum"]["diff_mean"] / tbc["probe_in_window_sum"]["diff_mean"]
    bcn_tot = tbc["total_diff"]["diff_mean"]
    bcn_in_pct = 100.0 * tbc["probe_in_window_sum"]["diff_mean"] / bcn_tot
    bcn_tl_pct = 100.0 * tbc["probe_post_window_tail_sum"]["diff_mean"] / bcn_tot
    bcn_mu_pct = 100.0 * tbc["probe_multi_interaction"]["diff_mean"] / bcn_tot

    # Dynamic shift stats & movement equity (n=20)
    s0_alw_ex = c1b["strata"]["slc_b0"]["direct_paired_arm_contrasts_n20"]["Always_Meter__minus__ExAnte_NetBenefit"]
    eq_bcn = b13["v12_c1b_inventory_and_movement_equity_n20"]["strata"]["bcn1875_b0"]["simultaneous_movement_equity_vs_base_n20"]
    bcn_up_alw = eq_bcn["Always_Meter"]["classes"]["upstream_cross"]
    bcn_up_cen = eq_bcn["Mondrian_Aug_Censored"]["classes"]["upstream_cross"]
    bcn_up_ipw = eq_bcn["Mondrian_Aug_IPW20"]["classes"]["upstream_cross"]

    # SLC 20% shared model shift
    shf = b13["slc_b20_shared_model_shift"]
    sh_b0 = shf["slc_b0_cal100"]
    sh_b2 = shf["slc_b20_cal100"]
    sh_flp = shf["label_flip_0pct_to_20pct_of_100"]["total_flipped"]

    tot_runs = 1600 + 3100 + 720 + 1400 + 1400 + 320 + c2_11["total_runs"] + c1_11["part1_phys_collect_summary"]["total_runs"] + 1152 + c1a["total_runs"] + c1b["total_shift_runs"]
    hom_rep_tot = int(hm13["explicit_replays_pi0"]) + int(hm13["explicit_replays_pi_cont"])

    def _p1(v: float) -> str:
        return f"{100.0 * v:.1f}%"

    md_template = f"""# Physical recovery and selective feedback in urban arterial control

## Abstract

Upstream signal metering alters both congestion during brief street disruptions and the counterfactual evidence used to calibrate future actions. Combining two-front kinematic bounds, sub-second trajectory records, municipal archives and microscopic simulations across Salt Lake City, Paris and Barcelona ({tot_runs:,} primary runs plus same-seed counterfactual replays), we evaluate when selective metering lowers full-demand delay under delayed, action-censored feedback. Pool-average precision thresholds reverse the sign of estimated fixed-hold benefit under heterogeneous selection ($+5.31$ versus $-29.54$ veh-h per actuated event), while signal-exit protocol shifts Barcelona delay more strongly than demand alone ($-69.59$ versus $+39.32$ veh-h). In a pre-registered multi-event trial ($n = 20$ independent adaptive histories per corridor) verified by bit-exact common-prefix replay, all-event coverage diverges across three pure counterfactual targets, post-window physical recovery tails—not endogenous threshold adaptation—dominate probing cost ($+9.86$ versus $+1.51$ veh-h per shift in Barcelona), and skewed single-event costs cause severe under-triggering under carryover.

Brief street disruptions—stalled vehicles, double-parked deliveries, minor collisions and work zones—force urban signal agencies to decide whether to hold back upstream traffic before queue extent is observable [@daganzo2007; @geroliminis2008; @helbing2001; @mahmassani2013]. Excess vehicle accumulation degrades network throughput [@loder2019; @ambuhl2020], with spatial propagation shaped by congestion contagion [@saberi2020], bottleneck trees [@duan2023], percolation [@zhang2019] and street-network topology [@boeing2019; @boeing2025; @louf2014]. Recent city-scale studies show that natural topographic fragmentation increases urban density while impeding transportation and growth [@wang2024_nc], localized infrastructure shocks cascade into regional economic losses [@fang2026_nc], and routing nudges lower travel times in ten-city switchback trials [@arora2026_nc].

At the corridor scale, three physical and informational clocks interact during a disruption. First, physical recovery outlives clearance: once a blockage reopens, a backward release wave requires finite time to overtake the growing queue tail, allowing spillback to reach an upstream junction after reopening [@lighthill1955; @richards1956; @newell1993; @taylor2017]. Second, observational verification lags intervention: coarse inductive-loop bins wash out brief arrivals and delay label maturation beyond the decision instant. Third, selective metering couples action back into both state and evidence: holding traffic after an alert censors the unmitigated outcome and leaves altered residual queues facing subsequent disruptions.

Prior studies treat these mechanisms separately. Traffic engineering characterizes shockwave profiles [@liu2009; @wu2011] and continuum junction transients [@han2014; @han2015], drawing on aerial trajectories [@barmpounakis2020; @fonod2025], controller logs [@smaglik2007; @ngsim2017] and regional feeds [@skabardonis2003; @knoop2008; @chung2012; @gou2025_traffident; @haghani2010; @samandar2023] to design fixed timing [@papageorgiou2003], signed max-pressure [@varaiya2013], capacity-aware backpressure [@gregoire2015], perimeter feedback [@kouvelas2017; @geroliminis2013] and coordinated control [@wu2025_nc]. Conversely, selective-label evaluations by Lakkaraju et al. [@lakkaraju2017_selective] address censored binary decisions without physical state persistence, performative prediction frameworks by Perdomo et al. [@perdomo2020_performative] and stateful extensions by Brown et al. [@brown2022_stateful] model action-induced distribution shift outside finite-sample delayed-feedback queues, and adaptive conformal inference [@vovk2005; @angelopoulos2023; @gibbs2021; @geifman2017; @guo2017], selective error control [@bao2025_cap] and delayed or Horvitz–Thompson inverse-probability-weighted (IPW) tracking [@elhalabi2026_preprint; @wang2026_preprint; @horvitz1952] assume holdout probes incur no lasting physical carryover across overlapping episodes.

Here we identify the physical, observational and feedback conditions under which selective upstream metering lowers full-demand delay. By linking analytical two-front kinematics, multi-city empirical archives and pre-registered microscopic counterfactual experiments, we show that physical carryover changes both which counterfactual outcome feedback describes and which disruptions make metering worthwhile. Table 1 distinguishes every evidence tier by estimand, clock, evaluation counterfactual and independent unit.

**Table 1 | Estimand, information clock, evaluation counterfactual and independent unit across evidence tiers.**

| Tier | Source / design | Target estimand | Info. clock | Eval. counterfactual | Continuity | Statistical unit ($n$) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Observational | NGSIM trajectories [@ngsim2017] | Rear-bumper growth & crossing | 0.1 s | Observed cycles | Continuous 15 min | Sampled lane-cycles (148; 246; non-i.i.d.) |
| Observational | UDOT Signal 7181 [@samandar2023] | 5-s occ. $\\ge 0.60$; 5-model RMSE | 0.1 s / 10 s | Observed cycles | Continuous evenings | Signal cycles (5,471; day / day×app.) |
| Observational | California archive [@gou2025_traffident] | Upstream drop / shadow proxy | 5 min | Matched pairs | Retrospective | Matched pairs (67,249) |
| Observational | Paris Open Data | Upstream occ. / shadow proxy | 1 h | Matched pairs | Retrospective | Pairs (149; 62 day clusters) |
| Observational | Austin Open Data | Travel-time drop proxy | 15 min | Matched pairs | Retrospective | Matched pairs (50) |
| Static sim. | 3-city pressure & BCN $2\\times 2$ | Full-demand excess delay | Known / $t_0+30,70$ s | Paired fixed timing | Independent event | Seeds (20 / cell; 2,720 runs) |
| Static replay | 3-city same-clock & IPW MC | $\\rho_{{\\mathrm{{crit}}}}$ / local contact; delay | $t_0+60$ s | Offline $Y_i(\\bar{{0}})$ | Independent event | Events (200; 100; 100) |
| Developmental | Live 110-min shifts (capped) | Local $\\le 25$ m / $\\rho \\ge 0.45$ | $t_0+60$ s | Realized & $Y_i(\\bar{{0}})$ | Traffic in shift; cal. across 8 | Adaptive histories (6) |
| Pre-registered | Continuous 90-min shifts | Queue chain $\\le 25$ m | $t_0+60$ s | Unmixed $Y_i(\\bar{{0}}), \\pi_0, \\pi_{{>i}}$ | Traffic in shift; cal. across 4 | Adaptive histories (20) |
| Context | 40-city OpenStreetMap cores | Static arterial spacing | Static map | Descriptive only | None | Cities (40; 14,204 links) |

## Results

### Post-reopening queue extension and matched-inflow kinematics

Under a triangular fundamental diagram with complete downstream blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ starting from initial queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 1a), inflow $(q_{{\\mathrm{{in}}}}, k_{{\\mathrm{{in}}}})$ grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. Reopening at $t_c = t_0 + \\Delta$ emits an upstream release wave ($w > s$) that overtakes the tail at [@taylor2017]

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

With reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, upstream contact begins strictly after reopening and persists for $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ if and only if $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ is zero-duration grazing). Across an intervening signal with effective green ratio $\\gamma \\in (0, 1)$, the average-service secant slope is $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$. When demand scales with green share ($q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$) under a complete blockage, $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = a(v_f + w - \\gamma w)/(v_f + w - a\\gamma w)$ decreases strictly in $\\gamma$; a two-point check with nonzero residual discharge ($q_{{\\mathrm{{res}}}} > 0$) reverses that ordering, confirming that complete-blockage kinematics do not extrapolate unchanged to partial-capacity closures. All 26 algebraic identities used across the paper were checked in Lean 4 with explicit scope boundaries (Supplementary Table S1).

Sub-second trajectories [@ngsim2017] confirm post-green sub-link queue growth while separating growth from full upstream junction crossings (Fig. 1b). Accounting for overlapping-time vehicle-length ambiguity on Peachtree Street via exact double-precision admission checks (zero lower- or upper-gate crossings across 542 entities; Supplementary Table S6) yields strictly outward-rounded enclosures across all admissible mixed length assignments: **$[{cm12['ge_5m_outward_bound'][0]}, {cm12['ge_5m_outward_bound'][1]}]$** cycles growing $\\ge 5$ m (minimum margin {cm12['min_margin_to_5m_m']:.3f} m) and **$[{cm12['ge_10m_outward_bound'][0]}, {cm12['ge_10m_outward_bound'][1]}]$** growing $\\ge 10$ m ({cm12['min_margin_to_10m_m']:.3f} m) over 147 common cycles, and **$[{un12['ge_5m_outward_bound'][0]}, {un12['ge_5m_outward_bound'][1]}]$** and **$[{un12['ge_10m_outward_bound'][0]}, {un12['ge_10m_outward_bound'][1]}]$** over the 148-cycle union (maximum growth $\\le {un12['max_growth_ub_outward_m']:.2f}$ m; single boundary cycle $\\in [{g_lo2:.2f}, {g_hi2:.2f}]$ m; 25 distinct moving vehicles across 100 red-phase frames at Intersection 5 northbound). Peachtree recorded 0/148 upstream crossings; Lankershim Boulevard recorded **20/246** crossed before red onset, 16/246 remaining crossed after resumption, and **0/246** strict post-resumption first crossings.

At UDOT Signal 7181 (May 2018; 5,471 weekday evening signal cycles; two strict through lanes plus one shared northbound, three southbound) [@smaglik2007; @samandar2023], **202 of 464 (43.5%; 3.69% of cycles)** advance-detector crossings (5-s occupancy $\\ge 0.60$) first occurred after green onset (median $+19.0$ s; Fig. 1c). Exact lane capacities give 0/5,471 routine wedge cycles ($\\Psi \\ge 1$), and a two-lane sensitivity contrast drops to $+0.75$ pp ($P = 0.409$) under day-by-approach clustering. Fed the identical admitted inflow (3.86% shared cap, May 21–31; Fig. 1d), 10-s stop-zone RMSE drops from 0.657 (4-h constant) and 0.654 (108-s rolling, $-0.50\\%$) to 0.500 (point-queue, $-23.93\\%$), 0.459 (Newell link transmission, $-30.18\\%$) and 0.448 (Godunov cell transmission, $-31.78\\%$, $r = 0.634$) [@daganzo1994; @daganzo1995; @yperman2007; @gentile2010; @godunov1959; @nie2008], combining wave propagation with each model's native state-to-occupancy mapping (Supplementary Note 4).

![Fig1](figures_v13/Fig1.pdf)
**Figure 1 | Two-front kinematics, unrounded trajectory bounds and matched-inflow conservation.** **a**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and average-service secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$. **b**, Peak Peachtree 0.1-s rear-bumper trace ($+44.7$ m, top) and 148-cycle growth distribution with outward-rounded mixed-assignment bounds and Lankershim crossing counts (bottom). **c**, UDOT Signal 7181 post-green arrival share (top) and clustered sensitivity contrasts (bottom). **d**, Five-model 10-s stop-zone RMSE under identical admitted inflow.

### Empirical phase structure and temporal-resolution reversal

Across five California freeway months (72,348 eligible incidents; 99.69% observable; 67,249 matched pairs; 5-min loops) [@gou2025_traffident], upstream congestion occurs 2.39–2.77 times as often as in matched incident-free comparisons (Fig. 2a–c). Broad post-clearance shadow rises 1.69–1.99-fold, and unconditional shadow-wedge excess rises 1.87–4.67-fold (2.92-fold in November 2024), whereas conditional post-clearance share fluctuates across months without a consistent sign (Fig. 2b).

Coarser city feeds show attenuation and one sign reversal when plotted on separate grain-specific panels (Fig. 2c). In Paris 1-h loop records ($n = 149$ pairs, 62 day clusters), overall upstream congestion rises from 24.16% to 38.26% (1.58-fold, exact McNemar $P = 0.0025$, day-clustered $+4.79$ to $+23.45$ pp), while broad shadow is neutral (20.13% vs 18.12%, $P = 0.74$). Narrow post-clearance shadow reverses sign—**6.04% (9/149) versus 14.77% (22/149)** ($-8.72$ pp, CI $[-15.48, -1.46]$, $P = 0.0192$)—an effect unresolved without sub-hourly sampling. In Austin 15-min Bluetooth records, excluding 187 incident-overlapped comparison windows leaves $n = 50$ pairs with no detectable excess (18.0% vs 20.0%, $P = 1.0$).

![Fig2](figures_v13/Fig2.pdf)
**Figure 2 | Empirical phase diagram and grain-separated cross-city contrasts.** **a**, Five-month California 5-min shadow proxy rate across model reach $\\Phi$ and $s/w$. **b**, Monthly unconditional wedge excess (left) and conditional post-clearance share (right). **c**, Matched incident versus comparison cohorts displayed separately by temporal grain and indicator family: California 5-min speed drops (left), Paris 1-h occupancy indicators showing the narrow-shadow reversal ($-8.72$ pp, middle) and Austin 15-min travel-time drops ($n = 50$, right).

### Loop thresholding, retrospective replay and selection-driven sign reversal

Virtual 6-m vehicle-body loops applied to NGSIM trajectories isolate two opposing errors of a 25% occupancy rule (Fig. 3a). At 10-s bins, the occupancy rule registers false-positive rates of 10.7% (Peachtree) and 18.4% (Lankershim), whereas matched-duration false negatives remain below 1%: 0.0% (0/76) vs 0.36% (1/274) at 10 s, 0.0% (0/30) vs 0.89% (1/112) at 30 s, and undefined (0/0) vs 0.0% (0/12) at 300 s. Against any physical arrival, widening bins from 0.1 s to 300 s raises temporal-washout false negatives from 1.0% to 68.2% (Peachtree) and 0.6% to 46.7% (Lankershim).

In California's held-out November 2024 retrospective replay (13,969 alerts at $t_0 + 10$ min; 29 stopping-time censored, 0.21%), exact rank-swap bounds across all $2^{{29}}$ missing-label completions (Fig. 3b; Supplementary Table S2) show gradient-boosted AUROC climbing from 0.5954 (geometry and clock) and 0.6143 (pre-incident flow) to **0.7484** ($[0.7451, 0.7495]$; calibration error 0.0071 [@guo2017]) with live 5-min detectors and 0.7583 ($[0.7551, 0.7595]$) adding catalog type, remaining below hindsight duration (0.7842) and severity (0.8516). Delayed two-sided Mondrian adaptive conformal inference ($\\gamma = 0.01$, clipped $[0.001, 0.999]$) [@vovk2005; @angelopoulos2023; @gibbs2021; @geifman2017] achieves **89.99% marginal, 89.58% positive and 90.03% negative coverage** (0.0% empty; Fig. 3c), versus 1.2% (static) and 12.8% (adaptive) unstratified positive coverage. Abstaining with $\\{{0, 1\\}}$ on 56.95% of alerts lifts singleton $\\{{1\\}}$ precision (12.38% of alerts) to **26.69%**, roughly triple California's **8.95%** base rate (Fig. 3d, top).

In matched Salt Lake City single-event replays ($n = 200$), however, **pool-average precision thresholds reverse the sign of estimated benefit when triggers select atypical events** (Fig. 3d, bottom; Supplementary Table S8). Across all 40 cells of a matched-policy break-even audit (960 runs; Supplementary Table S5), break-even precision $\\mathrm{{PPV}}^*$ spans 8.95%–24.13% against incident-free false alarms (frozen symmetric soft hold never breaks even at 0% bypass: $G_{{\\mathrm{{TP}}}} = -36.57$ veh-h) and drops to 0.0%–6.72% on 120–180 s closures for fixed hold, directional soft hold and calibrated symmetric soft hold, **but reaches 80.34%** ($G_{{\\mathrm{{TP}}}} = +5.74$, $C_{{\\mathrm{{FP}}}} = +23.45$ veh-h) for frozen symmetric soft hold at 20% bypass (180 s). Per actuated event, exact conditional benefit $B_A = p_A G_A - (1 - p_A) C_A$ deviates from pool averages by $p_A(G_A - G_{{\\mathrm{{all}}}}) - (1 - p_A)(C_A - C_{{\\mathrm{{all}}}})$ (Supplementary Note 1). On 0%-bypass fixed hold (pool $\\mathrm{{PPV}}^* = 58.8\\%$), reference adaptive $\\{{1\\}}$ attains $p_A = 74.4\\%$, so pool averages predict **${ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f}$ veh-h saved per actuated event**, yet realized conditional benefit is **$B_A = {ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$ veh-h** (selection gap **{ba_fh_ref['selection_gap_per_acted_vehh']:+.2f}**). Under 0%-bypass directional soft hold, reference $\\{{1\\}}$ tracks pool averages ($B_A = {ba_ref['B_A_saved_per_acted_vehh']:+.2f}$ vs {ba_ref['B_naive_pool_per_acted_vehh']:+.2f}), whereas action-censored $\\{{1\\}}$ suffers a **{ba_cen['selection_gap_per_acted_vehh']:+.2f} veh-h** gap ($B_A = {ba_cen['B_A_saved_per_acted_vehh']:+.2f}$ vs {ba_cen['B_naive_pool_per_acted_vehh']:+.2f}).

![Fig3](figures_v13/Fig3.pdf)
**Figure 3 | Loop thresholding, retrospective replay and selection-driven benefit reversal.** **a**, Physical 6-m loop occupancy-rule false-positive rate versus washout false-negative rate (top) and UDOT sub-cycle correlation (bottom). **b**, California 10-min gradient-boosted AUROC with sharp bounds across $2^{{29}}$ completions. **c**, Daily coverage and abstention under delayed Mondrian adaptive conformal inference. **d**, California singleton precision frontier (top) and Salt Lake City exact trigger-conditional benefit $B_A$ versus pool-average estimates, highlighting the 0%-bypass fixed-hold sign reversal (bottom).

### Corridor geometry, movement-level pressure and demand-protocol factorization

Across three OpenStreetMap corridors in SUMO [@sumo2018] (Fig. 4a)—Salt Lake City 700 East (402.0 m block, 1,396.5 veh h$^{{-1}}$), Paris Boulevard Saint-Germain (201.9 m block; adjacent blocks 86–140 m; 869.8 veh h$^{{-1}}$) and Barcelona Carrer de València (151.2 m block; synthetic peak 1,350 veh h$^{{-1}}$ matching downstream station 4047 $\\approx 1,357$, and municipal weekday count-scaled scenario 1,874.9 veh h$^{{-1}}$ from two-lane stations 4073 and 4063 via $K = 0.070$)—signed Varaiya max-pressure [@varaiya2013] and capacity-aware Grégoire backpressure [@gregoire2015] separate corridor response sharply (Fig. 4b). On Paris, every tested controller adds delay ($+4.48\\%$ to $+19.11\\%$). On Barcelona at 1,350 veh h$^{{-1}}$, Grégoire worsens delay ($+9.59\\%$ to $+10.21\\%$), wave-hold is neutral ($+0.74\\%$ to $+0.93\\%$), and post-hoc no-hold is $-0.73\\%$ ($[-1.20\\%, -0.21\\%]$ at 20% bypass). On Salt Lake City (0% bypass), uninformed signed Varaiya ($-8.78\\%$) and Grégoire ($-8.84\\%$, 70% wins) reduce mean delay, whereas locally disabling only the blocked phase traps upstream queues ($+36.81\\%$ and $+35.83\\%$); directional soft hold ($-23.9\\%$, $-45.9$ veh-h, CI $[-117.9, +26.4]$) and fixed hold ($-28.8\\%$, $-55.3$, $[-121.7, +12.0]$) yield lower means with 20-seed intervals spanning zero.

In Barcelona, **signal-exit protocol shifts metering impact more strongly than raising demand alone** (800-run $2 \\times 2$ factorial, 360-s four-lane closure; Fig. 4c; Supplementary Table S4). Holding the fixed-exit split (`68/12` s feeder, $t_0+30$ s onset; 0% bypass) constant, raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ shifts delay change from {_c2p('d1350_P_old_b0','NoHold')} to {_c2p('d1875_P_old_b0','NoHold')} ($+{c2f0['NoHold']['pure_demand_under_P_old_vehh']:.2f}$ veh-h), {_c2p('d1350_P_old_b0','FixedHold')} to {_c2p('d1875_P_old_b0','FixedHold')} ($+{c2f0['FixedHold']['pure_demand_under_P_old_vehh']:.2f}$), {_c2p('d1350_P_old_b0','SA_WH')} to {_c2p('d1875_P_old_b0','SA_WH')} ($+{c2f0['SA_WH']['pure_demand_under_P_old_vehh']:.2f}$) and {_c2p('d1350_P_old_b0','Gregoire_Exact')} to {_c2p('d1875_P_old_b0','Gregoire_Exact')} ($+{c2f0['Gregoire_Exact']['pure_demand_under_P_old_vehh']:.2f}$). Holding demand at 1,874.9 veh h$^{{-1}}$ and switching to the state-exit split (`52/28` s, $t_0+70$ s onset, recovery exit capped at $t_0+660$ s) shifts fixed hold by **{c2f0['FixedHold']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** ({_c2p('d1875_P_new_b0','FixedHold')}) and soft hold by **{c2f0['SA_WH']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** ({_c2p('d1875_P_new_b0','SA_WH')}, hitting the 660-s cap in 20/20 seeds). Across heterogeneous 2–4-lane closures ($n = 100$; Fig. 4d; Supplementary Table S11), soft-hold savings concentrate in partial closures—**{bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (2L) and **{bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (3L) at 0% bypass ({bl2['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% / {bl2['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% at 20%)—whereas full 4-lane closures span zero (**{bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%**, {fci(bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_ci95'])}, 0%; **{bl2['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%**, 20%) and hard cut-offs harm all strata ($+7.29\\%$ to $+12.99\\%$). On Salt Lake City ($n = 200$; Fig. 4e; Supplementary Table S9), static directional soft hold records negative means across all movement classes ({sim_b0['n_simultaneous_strictly_neg']}/{sim_b0['n_classes']} simultaneous max-$|t|$ 95% CIs strictly negative for 0% reference $\\{{1\\}}$; {sim_b20['n_simultaneous_strictly_neg']}/{sim_b20['n_classes']} for 20% always-meter).

As static geometric context across 40 global $4 \\times 4$ km OpenStreetMap cores (Supplementary Fig. S1; Supplementary Table S19; 132,590 arterial segments, 78.38% one-way tagged), respecting legal one-way travel tags yields **14,204** ordered signal-to-signal links across **40/40** cities with city median **162.1 m** (${bdir[0]}/{bdir[1]}/{bdir[2]}$ cities in $<140$ / $140\\text{{–}}260$ / $\\ge 260$ m), placing our three simulated blocks across short-to-long arterial spacing (degree-2-simplified weakly connected consolidation [@boeing2025] yields 902 extra components, closely matching 911 under a 40-m full-graph path rule; Supplementary Note 6).

![Fig4](figures_v13/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and equity.** **a**, Peak occupancy maps on Salt Lake City, Paris and Barcelona OpenStreetMap networks. **b**, Signed Varaiya and capacity-aware Grégoire benchmarks versus upstream metering (360-s closure, 95% bootstrap CI; asterisk, post-hoc Barcelona 1,350 no-hold). **c**, Single-factor Barcelona $2 \\times 2$ demand $\\times$ exit-protocol factorial ($n = 800$, 0% bypass). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures stratified by blocked-lane count ($n = 100$). **e**, Salt Lake City static movement-class delay changes ($n = 200$) showing marginal (thick) and simultaneous max-$|t|$ (thin) 95% CIs.

### Queue-chain spillback, three-world feedback and exact probing decomposition

Counting isolated upstream stops without downstream continuity inflates apparent spillback (Fig. 5a; Supplementary Table S7). Requiring a **downstream-anchored critical-link queue chain** ($y_{{\\mathrm{{chain}},25}}$, 15-m gap chain of vehicles $\\le 1.5$ m s$^{{-1}}$ across $E_{{\\mathrm{{crit}}}}$ within $(t_0+60, t_0+1200]$ s) drops **79/200 (39.5%; 79/142 = 55.6% of local positives)** on Salt Lake City (prevalence 31.5%, AUROC **{ca_slc['cal_auroc']:.4f}**) and **7/200 (3.5%; 7/184 = 3.8%)** on Barcelona (88.5%, AUROC **{ca_bcn['cal_auroc']:.4f}**, calibration $n_0 = 11$). Strict directed single-lane chaining matches identically (**0/600 cross-lane stitched**; Spearman $\\rho = {ln_slc['spearman_same_lane_tail_vs_crit_rho'][0]:.4f}$ SLC, {ln_bcn['spearman_same_lane_tail_vs_crit_rho'][0]:.4f} Barcelona), and all **13/13** Salt Lake City positives lacking a simultaneous slow vehicle on the blocked link reached upstream entry strictly post-clearance ($t \\ge t_0 + \\Delta$). Paris hits **199/200 (99.5%)** and exits under the pre-registered stop rule. Across four sensing tiers (720 runs), 6-m loops plus blocked-lane counts match most full-link AUROC on Salt Lake City sustained contact (**{slc_lpn_s5:.4f}** vs **{slc_full_s5:.4f}**; loops alone {slc_loop_s5:.4f}) and Barcelona entry occupancy (**{bcn_lpn_r50:.4f}** vs **{bcn_full_r50:.4f}**).

In static Salt Lake City replays ($n = 200$, AUROC 0.9057 at $\\rho \\ge 0.65$; Supplementary Table S8), always-meter differs from reference $\\{{1\\}}$ by {pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f} veh-h/event ({fci(pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}) at 0% bypass and leads by **{pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f}** ({fci(pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}) at 20%. Action censoring cuts negative coverage from 92.1% to 81.4%; across 1,000 Monte Carlo draws, unweighted probing stalls at 83.3% ($q = 20\\%$), while Horvitz–Thompson IPW ($w = 1/q$) averages 90.0% at $q = 15\\%$ (5th–95th percentile $[82.1, 95.7]\\%$; Supplementary Table S10). On developmental 110-min live shifts ($n = 6$ histories; Supplementary Table S12), $t_5$ CIs for Paris adaptive harms ($+39.4$, $[-12.6, +91.3]$), Salt Lake City 20% prior-calibrated triggering ({d_slc2_pri['diff_mean']:+.1f}, {fci(d_slc2_pri['diff_t_ci95'])}) and Barcelona IPW-15% minus censored ({d_bcn_dp['diff_mean']:+.2f}, $P = 0.156$) span zero, yet Paris revealed **{d_par_ipw_tw['n_unmetered_disagree_yobs_vs_base']}/{d_par_ipw_tw['n_unmetered']} (26.7%)** un-metered label disagreement with the external baseline (**85.1%** unweighted realized, **46.2%** IPW realized vs **42.9%** baseline negative coverage; Fig. 5b, right).

On our pre-registered continuous-shift trial (**1,680 primary shifts, 960 exogenous slots, $n = 20$ independent 4-shift histories/stratum**; zero teleports, collisions or safety violations; Supplementary Table S14), a nine-fork fidelity gate showed serialized state reload failed exact same-policy equivalence **0/9** times under both default (`1/9` flip, max {c0_def['max_occ_win_diff_vehh']:.1f} veh-h drift) and 8-digit RNG-exported modes (`1/9` flip, max {c0_rng['max_occ_win_diff_vehh']:.1f} veh-h drift). Independent **common-prefix replay from $t = 0$** passed **9/9** with **0.0** drift (Supplementary Table S13) and powered all exact counterfactual replays ({hom_rep_tot:,} world branches, {tl13['total_distinct_5400s_runs']:,} full shifts; zero collisions):

1. **Homogeneous three-world coverage.** Evaluating all **2,880/2,880** adaptive arm-events without missingness or alert/non-alert mixing separates external $Y_i(\\bar{{0}})$, fixed-holdout $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ and live-continuation $Y_i(\\mathcal{{H}}_i, 0; \\pi_{{>i}})$ worlds (Fig. 5b, left; Supplementary Table S15). Carryover and future metering flip **15.9%–19.7% (51–63/320, SLC 0%)** and **12.2%–17.2% (39–55/320, SLC 20%)** of labels between $\\pi_{{>i}}$ and $\\bar{{0}}$. Under augmented IPW-20%, {s0_dis['all_320_pi0_vs_base'][0]}/320 (SLC 0%) and {s2_dis['all_320_pi0_vs_base'][0]}/320 (SLC 20%) flip between $\\pi_0$ and $\\bar{{0}}$, while {s0_dis['all_320_picont_vs_pi0_true_future_action_interference'][0]}/320 and {s2_dis['all_320_picont_vs_pi0_true_future_action_interference'][0]}/320 flip between $\\pi_{{>i}}$ and $\\pi_0$—mostly **non-alerted** events suppressed by later metering ({s0_dis['non_alert_obs_vs_pi0_hidden_in_v12_hybrid'][0]}/146, {s2_dis['non_alert_obs_vs_pi0_hidden_in_v12_hybrid'][0]}/164; censored 19/131, 23/141), versus just **{s0_dis['probed_obs_vs_exact_pi0_rng_free'][0]}/33** and **{s2_dis['probed_obs_vs_exact_pi0_rng_free'][0]}/26** probed alerts once unseeded reload drift (14/174, 10/156) is removed. Alert-only hybrid mixing spuriously inflated negative coverage by **+4.4 to +5.0 pp** (71.5% vs **67.1%**, SLC 0%; 76.4% vs **71.4%**, SLC 20%). In pure worlds, SLC 0% IPW-20% gives **{_p1(h_s0_ipw['world_external_all_baseline']['neg_all'])}** ($\\bar{{0}}$), **{_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])}** ($\\pi_0$) and **{_p1(h_s0_ipw['world_homogeneous_pi_cont']['neg_all'])}** ($\\pi_{{>i}}$; $P > 0.75$ vs censored); SLC 20% gives **{_p1(h_s2_ipw['world_external_all_baseline']['neg_all'])}**, **{_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])}** and **{_p1(h_s2_ipw['world_homogeneous_pi_cont']['neg_all'])}**, gaining **{s2_sw_pi0['pooled_diff_pp']:+.2f} pp** over censored under $\\pi_0$ (trajectory $+5.60$ $[+0.20, +11.00]$ pp, $P = 0.0469$; $+4.07$ pp under $\\pi_{{>i}}$, $P = 0.232$) yet remaining below 90%. Meanwhile, later metering lifts **positive** coverage from $\\pi_0$ to $\\pi_{{>i}}$ by **+5.2 to +9.5 pp** (e.g., 88.0% $\\to$ 95.7% SLC 0% censored). Barcelona has 3–6 negatives/320 across worlds, all covered (100.0%).
2. **Post-window recovery tails dominate probing cost.** On the identical **5,400-s full-demand delay ledger** (480/480 pair-shifts, max residual **0.0 veh-h**; Fig. 5c; Supplementary Table S16), Barcelona augmented IPW-20% minus censored totals **$+13.96$ veh-h/shift** ($[+6.42, +21.49]$, $P = {fmt_p_inline(tbc['total_diff']['wilcoxon_p_exact'])}$; $P = 44, E = 3$): Shapley assigns **${tbc['shapley_probe_full']['diff_mean']:+.2f}$** ({fci(tbc['shapley_probe_full']['diff_t_ci95'], 2)}, $P = {fmt_p_inline(tbc['shapley_probe_full']['wilcoxon_p_exact'])}$) to forced probes and **${tbc['shapley_adapt_full']['diff_mean']:+.2f}$** ({fci(tbc['shapley_adapt_full']['diff_t_ci95'], 2)}, $P = 0.50$) to endogenous adaptation. Forward telescoping shows in-window cost is only **${tbc['probe_in_window_sum']['diff_mean']:+.2f}$** ({bcn_in_pct:.1f}%; $+{tb['per_probe_mean_in_win_vehh']:.2f}$/probe), whereas the **post-window physical recovery tail** contributes **${tbc['probe_post_window_tail_sum']['diff_mean']:+.2f}$** (**{bcn_tl_pct:.1f}%, {tail_ratio_bcn:.1f}$\\times$ in-window**; $+{tb['per_probe_mean_post_win_tail_vehh']:.2f}$/probe) and **multi-probe interaction** adds **${tbc['probe_multi_interaction']['diff_mean']:+.2f}$** ({bcn_mu_pct:.1f}%, $P = 0.0425$). On Salt Lake City, all $t_{{19}}$ CIs span zero: 0% bypass total **${ts0c['total_diff']['diff_mean']:+.2f}$** ($[-58.85, +155.88]$) splits into probe **${ts0c['shapley_probe_full']['diff_mean']:+.2f}$** ($+2.70$ in-window, $+29.68$ tail, $+14.93$ multi) and adapt **${ts0c['shapley_adapt_full']['diff_mean']:+.2f}$**; 20% bypass total **${ts2c['total_diff']['diff_mean']:+.2f}$** ($[-175.41, +66.42]$, $E = 23$) splits evenly between probe **${ts2c['shapley_probe_full']['diff_mean']:+.2f}$** and adapt **${ts2c['shapley_adapt_full']['diff_mean']:+.2f}$**.
3. **Augmented versus capped quantiles.** Under IPW-20% ($w = 5$, $\\gamma w = 0.20$), Salt Lake City ($n_0 = 59$) crosses $\\alpha_0 < 1/(n_0+1)$, so standard augmentation ($q_0 = 1.0$) lowers alerts from **57.8% to 54.4%** (0%) and **52.8% to 48.8%** (20%), nudging $\\pi_0$ negative coverage up ({_p1(h_s0_cap['world_homogeneous_pi0']['neg_all'])} $\\to$ {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])}; {_p1(h_s2_cap['world_homogeneous_pi0']['neg_all'])} $\\to$ {_p1(h_s2_ipw['world_homogeneous_pi0']['neg_all'])}; delay diffs span zero). Barcelona had zero negative probes, keeping both rules identical (65.0%).
4. **Ex-ante failure and dynamic equity.** On isolated single-event pairs ($n = 100$), the ex-ante rule chose 100% actuation on Barcelona ($C_{{\\mathrm{{cal}}}} = -5.30$), saving **$-93.16$ veh-h/shift ($-14.52\\%$, $P = 2 \\times 10^{{-6}}$, 20/20)** and beating IPW-20% by **$-50.76$** (Fig. 5d). On Salt Lake City 0% ($p_{{\\mathrm{{thr}}}} = 0.020$, 97.8% acted), it saved **$-225.09$ ($-21.86\\%$, $P = 0.0296$)** versus always-meter **$-233.77$ ($-22.70\\%$, $P = 0.0266$)**: no paired difference was detected ({s0_alw_ex['diff_mean']:+.2f}, {fci(s0_alw_ex['diff_t_ci95'], 2)}, $P = 0.938$). On Salt Lake City 20%—reusing the locked 0%-bypass logistic model (Supplementary Table S18; **{sh_flp}/100** label flips; AUROC **{sh_b0['auroc']:.4f} $\\to$ {sh_b2['auroc']:.4f}**; Brier **{sh_b0['brier']:.4f} $\\to$ {sh_b2['brier']:.4f}**)—right-tail outliers inflated mean $C_{{\\mathrm{{cal}}}}$ 22-fold (**$+23.79$ mean vs $+0.67$ median, 35$\\times$ ratio**), withholding 46.9% of events (**$+61.50$**) and trailing always-meter (**$-119.36$**) by **$-180.86$ veh-h/shift** ($[-313.58, -48.14]$, $P = 0.0042$). Across movement classes ($n = 20$; Supplementary Table S17), selective arms achieve **5/5** simultaneously strictly negative classes on SLC 0% (always-meter 3/5) and **0/6** on SLC 20%, **but inflict strictly positive upstream cross-street harm on Barcelona 0%** (**${bcn_up_cen['diff_mean_vehh']:+.2f}$** {fci(bcn_up_cen['simultaneous_max_t_ci95_vehh'], 2)} censored; **${bcn_up_ipw['diff_mean_vehh']:+.2f}$** {fci(bcn_up_ipw['simultaneous_max_t_ci95_vehh'], 2)} IPW-20% vs neutral **${bcn_up_alw['diff_mean_vehh']:+.2f}$** always-meter).

![Fig5](figures_v13/Fig5.pdf)
**Figure 5 | Queue-chain taxonomy, homogeneous three-world coverage and exact 5,400-s probing decomposition.** **a**, Four-tier endpoint taxonomy ($n = 600$ baseline episodes): local entry contact, pooled queue chain, strict directed same-lane chain (0/600 cross-lane stitched) and chain with simultaneous blocked-link slow traffic; Paris stops at 99.5%. **b**, Left: strictly homogeneous all-event negative coverage across external $Y_i(\\bar{{0}})$, fixed-holdout $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ and continuation $Y_i(\\mathcal{{H}}_i, 0; \\pi_{{>i}})$ worlds via exact $t = 0$ prefix replay ($n = 20$ histories; labels show $\\pi_0 - \\bar{{0}}$ in pp). Right (separated dashed frame): developmental Paris 0% ($n = 6$, $\\rho \\ge 0.45$) unmetered realized, IPW-reweighted realized and external baseline negative coverage. **c**, Zero-residual 5,400-s common-demand forward decomposition of augmented IPW-20% minus censored shift delay with $t_{{19}}$ 95% CIs on every bar (left, Barcelona 0% tight scale; right, Salt Lake City 0% and 20%). **d**, Full-policy shift delay changes ($n = 20$ histories, $t_{{19}}$ 95% CIs), annotating the Salt Lake City 20% always-meter versus ex-ante gap ($-180.9$ veh-h, $P = 0.0042$).

**Table 2 | Policy trade-offs across evaluated scenarios and comparison regimes (direct paired contrasts shown explicitly).**

| Scenario & regime | Eval. unit ($n$) | Always meter | Selective / ex-ante arm | Direct paired contrast | Key trade-off / unfavorable outcome |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay ($\\rho \\ge 0.45$) | Events ($100$) | $+3.43\\%$ | Ref. $\\{{1\\}}$ $+1.57$ veh-h | Fixed timing lower | All metering increases delay ($+0.5$–$+3.4\\%$) |
| Paris 0% dev. shifts ($\\rho \\ge 0.45$) | Histories ($6$) | $+2.30\\%$ ($t_5$ spans 0) | IPW-15% $+3.95\\%$ ($t_5$ spans 0) | Unmet. disagr. 26.7% | Realized neg. cov. 85.1% vs base 42.9% |
| BCN 1,350 fixed 360-s | Seeds ($20$) | Soft hold $+0.74\\%$ | Post-hoc no-hold $-0.73\\%$ | Protocol-sensitive | Wave-hold unconfirmed; Grégoire $+9.6$–$+10.2\\%$ |
| BCN 1,875 static ($n=100$) | Events ($100$) | Soft hold $-6.39\\%$ | 2L $-10.2\\%$; 3L $-8.8\\%$ | 4L $-2.88\\%$ (spans 0) | Hard cut-off $+7.3$–$+13.0\\%$; cap 37–46% |
| BCN 1,875 pre-reg. shifts | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | Ex-ante $-14.52\\%$; IPW20 $-6.61\\%$ | Alw.−IPW20 $-50.76$ | Tail $+9.86$ vs in-win. $+1.51$; up. cross $+6.89$ |
| SLC 0% static replay | Events ($200$) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | Alw.−Ref. $-3.25$ (spans 0) | Fixed hold $B_A$ flips ($+5.31 \\to -29.54$) |
| SLC 0% pre-reg. shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | Ex-ante $-21.86\\%$; IPW20 $-15.01\\%$ | Alw.−Ex. $-8.68$ ($P=0.94$) | All arms $< 0$; $\\pi_0$ neg. cov. {_p1(h_s0_ipw['world_homogeneous_pi0']['neg_all'])} |
| SLC 20% static replay | Events ($200$) | $-22.63\\%$ ($-39.14$) | Ref. $\\{{1\\}}$ $-8.34\\%$ ($-14.42$) | Alw.−Ref. $-24.72$ ($<0$) | Frozen sym. soft hold 180 s $\\mathrm{{PPV}}^*=80.34\\%$ |
| SLC 20% pre-reg. shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | Ex-ante $+6.85\\%$; IPW20 $+2.69\\%$ | Alw.−Ex. $-180.86$ ($P=0.004$) | Right-tail $C_{{\\mathrm{{cal}}}}$ ($+23.79$ vs med $+0.67$) |

## Discussion

### Physical recovery couples congestion, probing cost and feedback targets

One physical mechanism—queue recovery outliving blockage clearance—links our kinematic, observational and closed-loop findings. Unlike selective-label audits [@lakkaraju2017_selective], performative prediction [@perdomo2020_performative; @brown2022_stateful] and passive delayed conformal tracking [@elhalabi2026_preprint; @wang2026_preprint], arterial holdout probes release unmitigated queues that persist well past the label horizon. In Barcelona, **92.7%** of total probing excess ($+9.86$ post-window tail plus $+3.08$ multi-probe interaction out of $+13.96$ veh-h/shift) arises from the probe's own physical recovery tail rather than endogenous threshold adaptation ($-0.53$, $P = 0.50$). On Salt Lake City 20% ($E = 23$), point estimates split evenly between probe ($-27.13$) and adaptation ($-27.37$), though wide intervals preclude claiming a net benefit. Uniform all-event replay also eliminates alert-only hybrid bias ($+4.4$ to $+5.0$ pp) and unseeded simulator reload noise, demonstrating that state restoration must pass exact pathwise equivalence checks before counterfactual inference.

### Signal protocol, lane blockage and equity govern metering viability

Block spacing alone does not determine metering impact. On Barcelona's 151.2-m block, switching from fixed-exit to state-exit shifts soft-hold delay by $-69.59$ veh-h—exceeding the $+39.32$ veh-h demand shift—with savings concentrated in partial 2–3-lane closures while full 4-lane closures span zero and hard cut-offs worsen all strata. Moreover, selective triggering on Barcelona leaves upstream cross-streets worse off ($+3.86$ to $+6.89$ veh-h/shift) while full actuation stays neutral ($+1.16$). Downstream-anchored chaining removes 55.6% (79/142) of isolated local-contact positives on Salt Lake City with zero cross-lane stitching (0/600).

### Tail-robust conditional calibration under carryover

Pool-average precision thresholds fail under heterogeneous selection—reversing Salt Lake City 0%-bypass fixed hold ($+5.31$ vs $-29.54$ veh-h/acted)—and IPW steps trigger standard augmented conservatism once $\\alpha_0 < 1/(n_0+1)$. On Salt Lake City 20%, the shared 0%-bypass logistic score barely changed (AUROC $0.9144 \\to 0.9053$), yet right-tail outliers pushed mean $C_{{\\mathrm{{cal}}}}$ to $+23.79$ veh-h (median $+0.67$), suppressing 46.9% of actuations and trailing always-meter by $180.86$ veh-h/shift ($P = 0.0042$). Operational triggers must therefore estimate carryover-conditioned treatment effects directly rather than relying on isolated mean costs.

### Scope and limitations

Large-scale post-clearance arrivals are observed on 5-min California freeways, whereas arterial records capture sub-link growth (NGSIM), advance-detector lags (UDOT), a Paris 1-h narrow-shadow reversal ($-8.72$ pp) and a small Austin sample ($n = 50$). Closed-loop control results come from SUMO simulations across three corridors ({tot_runs:,} primary runs; zero teleports or signal-safety violations; 10 legacy single-event collision warnings; zero collisions across continuous shifts and replays; Supplementary Table S20), not a field switchback trial [@arora2026_nc]. Barcelona's 1,874.9 veh h$^{{-1}}$ demand scales two-lane weekday counts by $K = 0.070$; diversion is exogenous (0% or 20%); Salt Lake City 20% reused the 0%-bypass logistic model; predictive or reinforcement-learning control was excluded; finite-horizon coverage is empirical; and the 40-city OpenStreetMap audit measures static spacing only.

## Methods

### Two-front kinematic bounds and formal verification

Under a triangular fundamental diagram (free-flow speed $v_f$, backward release speed $w > 0$, jam density $k_b$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L$ yields tail speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$ [@taylor2017], reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. Strictly post-reopening contact persists for $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$. Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$; when $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ decreases strictly in $\\gamma$. All 26 integer- or rational-scaled algebraic identities—including average selection discrepancy and exact two-factor Shapley summation—were verified in Lean 4 (Supplementary Table S1).

### Empirical archives and outward-rounded gate checks

**NGSIM trajectories.** Raw 0.1-s vehicle trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min session baselines (resolving 1,659 identifier collisions), bridged across intra-intersection links and aligned with FHWA signal logs. On Peachtree's 542 ambiguous-length entities, every raw 0.1-s frame was checked in double precision ($\\varepsilon = 10^{{-9}}$ m outward margin) against the $[L-10, L+60]$ m rear-bumper admission gate before computing outward-rounded mixed-assignment enclosures $[q_{{\\mathrm{{post}}}}(v_{{\\min}}) - q_{{\\mathrm{{pre}}}}(v_{{\\max}}),\\; q_{{\\mathrm{{post}}}}(v_{{\\max}}) - q_{{\\mathrm{{pre}}}}(v_{{\\min}})]$ under the 15-m gap rule ($d_{{f,i+1}} - (d_{{f,i}} + L_i) \\le 15$ m; Supplementary Table S6). Virtual 6-m vehicle-body loops evaluated a 25% occupancy rule over 0.1–300 s bins, leaving empty-denominator false negatives undefined.

**UDOT Signal 7181.** May 2018 high-resolution logs [@smaglik2007; @samandar2023] joined relationally to the vendor configuration workbook provided 5,471 weekday evening signal cycles (zero active preemptions). Advance-detector crossings used a causal 5-s trailing occupancy threshold $\\ge 0.60$ with day and day-by-approach clustered permutation tests. Five conservation models ($v_f = 17.88$ m s$^{{-1}}$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, $\\Delta x_{{\\mathrm{{eff}}}} = 28.96/29.72$ m, CFL $\\le 0.618$) received identical admitted inflow (3.864% shared excess, mass error $\\le 3.7 \\times 10^{{-10}}$; Supplementary Note 4).

**Municipal archives.** California 5-min records [@gou2025_traffident] spanned May and October 2023 plus May, October and November 2024 (72,348 eligible incidents, 67,249 matched pairs). Hourly Paris records (`comptages-routiers-permanents`, `chantiers-perturbants`) used past 45-day baselines ($n = 149$ pairs, 62 day clusters; exact two-sided McNemar test). Austin 15-min Bluetooth records excluded 187 incident-overlapped comparison windows ($n = 50$ pairs). December 2024 Barcelona weekday gauging supplied stations 4073 (27,013 veh day$^{{-1}}$), 4063 (26,556 veh day$^{{-1}}$; mean $\\times 0.070 = 1,874.9$ veh h$^{{-1}}$) and 4047 (19,388 $\\times 0.070 = 1,357.2$ veh h$^{{-1}}$).

### Conformal calibration, queue-chain endpoints and exact counterfactual replay

On California November 2024 ($n = 13,969$ alerts at $t_0 + 10$ min; $M = 29$ censored), pairwise rank-swap sweeping computes exact minimum and maximum fixed-model AUROC across all $2^M$ completions in $O((N+M)\\log(N+M))$ time. Two-sided delayed Mondrian adaptive conformal inference updates $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\gamma w_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{C}}(x_i)]),\\, \\alpha_{{\\min}},\\, \\alpha_{{\\max}})$ upon label maturation ($t_{{\\mathrm{{avail}}}} \\le t_{{\\mathrm{{issue}}}}$), alerting strictly when $\\hat{{C}}_i = \\{{1\\}}$. For a sorted class-$y$ calibration pool of size $n_y$, rank $k = \\lceil (n_y + 1)(1 - \\alpha_{{t,y}}) \\rceil$ returns $1.0$ when $k > n_y$ under the **standard augmented** rule and $s_{{(n_y)}}$ under the **capped** rule (Supplementary Algorithm S2). Probed alerts remain un-metered with probability $q$ and update with weight $w_i = 1/q$ [@horvitz1952].

In the **pre-registered continuous-shift study** (plan locked in version control prior to job launch), the primary endpoint $y_{{\\mathrm{{chain}},25}}$ tracks vehicles moving $\\le 1.5$ m s$^{{-1}}$ on the ordered critical-approach edges $E_{{\\mathrm{{crit}}}}$ during $(t_0 + 60,\\, \\min(T_{{\\mathrm{{end}}}}-1,\\, t_0 + 1200)]$ s, seeded within 25 m of the downstream stop line and chained upstream across $\\le 15$-m gaps to $\\le 25$ m of the upstream entry (Supplementary Algorithm S1; secondary checks enforce strict directed single-lane links and track simultaneous blocked-link traffic separately). Stage 1 ($n = 1,100$ runs: 600 zero-bypass baseline episodes [200/city: 100 train, 100 calibration], 100 Salt Lake City 20%-bypass baseline calibration episodes, and 400 paired metered calibration episodes) fit L2 logistic models at $t_{{\\mathrm{{issue}}}} = t_0 + 60$ s using deterministic index-modulo 5-fold cross-validation (`index % 5`, standardization fit once on the 100-event training split; zero calibration or live leakage). Salt Lake City 20% reused the 0%-bypass logistic model and score pool while estimating paired $(G_{{\\mathrm{{cal}}}}, C_{{\\mathrm{{cal}}}})$ on 20%-bypass calibration episodes (Supplementary Table S18). Ex-ante thresholds used $p_{{\\mathrm{{thr}}}} = C_{{\\mathrm{{cal}}}} / (G_{{\\mathrm{{cal}}}} + C_{{\\mathrm{{cal}}}})$ (always acting if $G_{{\\mathrm{{cal}}}} > 0, C_{{\\mathrm{{cal}}}} \\le 0$). The implemented admission rule required $\\ge 5$ training events per class and $\\ge 1$ calibration event per class (both admitted corridors—SLC 41/59, Barcelona 89/11—also exceed 10 per calibration class; Paris failed with 100/0). Stage 2 ran **20 independent adaptive histories** per eligible stratum $\\times$ 4 sequential 90-min (5,400-s) shifts (2 nominal, 2 $+15\\%$ demand surge) $\\times$ 4 overlapping blockages ($\\Delta \\in [60, 480]$ s, 900-s spacing vs 1,200-s horizon; actuation at $t_{{\\mathrm{{act}}}} = t_0 + 70$ s, leaving a 10-s pre-action lag) across 7 arms (1,680 shifts; $\\gamma = 0.04$, $q = 0.20$, clip $[0.001, 0.999]$).

For **homogeneous three-world evaluation**, every adaptive event ($n = 2,880$) was replayed from $t = 0$ with identical random seed, demand and prefix actions $A_{{<i}}$ (verifying exact parity of $\\hat{{p}}_i, \\alpha_{{0,i}}, \\alpha_{{1,i}}$ at $t_0 + 60$ s), intervening $A_i = 0$ with subsequent actions either zeroed ($\\pi_0$) or governed by the live policy ($\\pi_{{>i}}$). For **exact hybrid-policy decomposition**, differing slots between censored $a^C$ and probing $a^I$ vectors were partitioned into forced probes $P$ and endogenous flips $E$, simulating $a^{{(P)}}$, $a^{{(E)}}$ and every single-probe perturbation $a^{{(p)}}$ over the full 5,400-s horizon to obtain zero-residual two-factor Shapley terms $(\\phi_P, \\phi_E)$ and four-term forward telescoping (Supplementary Note 1; Table S16).

### Microscopic control, statistical inference and 40-city OSM audit

All SUMO [@sumo2018] simulations used decoupled departure schedules paired across arms (`time-to-teleport = -1`), evaluating full-demand excess travel time including unentered demand up to horizon $H$ against non-diverted free-flow times:

$$d_i^+ = \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}, H) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, H - t_{{\\mathrm{{dep}}, i}}\\right)\\right).$$

Signed Varaiya (Eq. 21) [@varaiya2013] and capacity-aware Grégoire (Eq. 5, Alg. 1; $m = 2$, work-conserving tie-break) [@gregoire2015] are detailed in Supplementary Note 3. State-based recovery exit ends actuation once trailing 20-s incident-link speed $\\ge 0.50 v_{{\\mathrm{{ff}}}}$, occupancy $\\le 0.25$ and halted count $\\le 2$ persist for 15 consecutive seconds (660-s cap). Single-event CIs use 10,000 paired bootstrap resamples for the mean alongside exact unrounded two-sided Wilcoxon signed-rank tests (which evaluate rank symmetry across discordant pairs); movement-class analyses report marginal and simultaneous max-$|t|$ studentized CIs plus Holm–Bonferroni Wilcoxon $P$-values. Adaptive-trajectory CIs cluster strictly at the independent calibration history ($n = 6$ developmental $t_5$; $n = 20$ pre-registered $t_{{19}}$ plus exact Wilcoxon tests). For the 40-city OpenStreetMap audit (`trunk`, `primary`, `secondary`, `tertiary`; ramps excluded; $4 \\times 4$ km local $\\cos(\\mathrm{{lat}})$ projection, Liang–Barsky clipped), directed signal chains enforce `oneway` and roundabout tags with deflection $\\le 45^\\circ$ applied at multi-successor branching nodes (single-successor bends follow the unique outgoing segment), and redundant degree-2 vertices were collapsed before computing cluster-induced weakly connected components [@boeing2025].

## Data availability

Public empirical archives are available at USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`), City of Austin Open Data (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`: `f24b813b-f7ca-44fa-98e8-62efb35e72c5`, `5b2c39d8-2f51-4fc5-9478-a479b77f9a48`) and OpenStreetMap via Overpass API. Un-subsampled Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig5.csv`, `Source_Data_FigS1_osm40.csv`) and `Source_Data_Dictionary.csv` accompany this article.

## Code availability

Simulation workers, movement-level pressure controllers, queue-chain endpoint and recovery-exit modules, exact common-prefix counterfactual replay and hybrid-policy telescoping scripts, unrounded NGSIM gate checks, directed OpenStreetMap simplification scripts, Lean 4 formal proofs (`formal_proofs/CascadeWaveTheorems.lean`), contract regression test suites and figure builders are archived in the project repository and will be deposited in a persistent public archive upon acceptance.

## Acknowledgements

We thank the agencies maintaining open traffic archives (USDOT FHWA, UDOT, Caltrans/TraffiDent, Ville de Paris, City of Austin, Ajuntament de Barcelona) and OpenStreetMap contributors.

## Author contributions

All authors contributed to conceptualization, formal analysis, data curation, simulation design, visualization and manuscript preparation.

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
