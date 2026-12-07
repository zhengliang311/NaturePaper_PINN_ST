#!/usr/bin/env python3
"""Build Nature Cities v12.0 Manuscript Markdown (`paper/manuscript_v12_nature_cities.md`).

Editorial design:
  - Title (66 chars, zero punctuation, zero active verb):
    `Physical recovery and selective feedback in urban arterial control`
  - Conclusion -> Mechanism -> Exact Condition throughout.
  - Zero internal engineering jargon, zero audit-log prose, zero historical bug-fix
    triumphalism (all moved strictly to the non-submission traceability archive).
  - Table 1 maps every tier's estimand, information clock, evaluation counterfactual,
    continuity rule, and independent statistical unit.
  - Table 2 lists same-regime policy trade-offs with direct paired contrasts (no
    single `best-performing` label).
  - 5 main figures (`Fig1..5`) + Supplementary Fig. S1 (40-city OSM context).
  - All 55 references cited strictly sequentially `[1..55]`.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v12"))
import build_v12_bibliography_and_archive as bibmod  # noqa: E402
import verify_v12_scientific_integrity as vfy  # noqa: E402

EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
BIB_PATH = ROOT / "paper/v12_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v12_nature_cities.md"


def load_json(p: pathlib.Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def fci(ci: list[float], dec: int = 1) -> str:
    return f"$[{ci[0]:+.{dec}f}, {ci[1]:+.{dec}f}]$"


def main() -> int:
    b1_11 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")
    c2_11 = load_json(EV11 / "v11_c2_bcn_single_factor_demand.json")
    c1_11 = load_json(EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json")
    b1_12 = load_json(EV12 / "v12_b1_existing_live_and_paired_audit.json")
    b2_12 = load_json(EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json")
    b3_12 = load_json(EV12 / "v12_b3_40city_true_directed_and_simplified_wcc.json")
    c1a = load_json(EV12 / "v12_c1a_connected_endpoint_bundles.json")
    c1b = load_json(EV12 / "v12_c1b_decisive_causal_bifurcation.json")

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
    bcn_lpn_r50 = bcn_s["y_recv_50"]["point_loop_plus_nblk"]["test_auroc"]
    bcn_full_r50 = bcn_s["y_recv_50"]["full_link_plus_nblk"]["test_auroc"]

    ba_b0 = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b0_SA_WH_Dir_Causal"]["triggers"]}
    ba_ref = ba_b0["Delayed_ACI_Ref_1"]
    ba_cen = ba_b0["ActionCensored_ACI_1"]
    ba_pri = ba_b0["PriorCal_Prob_p_gt_q90"]
    ba_fh0 = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b0_FixedHold_Causal"]["triggers"]}
    ba_fh_ref = ba_fh0["Delayed_ACI_Ref_1"]
    ba_b20 = {t["trigger"]: t for t in b1_11["slc_trigger_conditional_BA_decomp"]["b20_SA_WH_Dir_Causal"]["triggers"]}
    ba20_alw = ba_b20["Always_Meter"]
    ba20_ref = ba_b20["Delayed_ACI_Ref_1"]

    pc_b0 = b1_12["slc_n200_direct_paired_contrasts"]["cells"]["b0_SA_WH_Dir_Causal"]
    pc_b20 = b1_12["slc_n200_direct_paired_contrasts"]["cells"]["b20_SA_WH_Dir_Causal"]

    sim_b0 = b1_11["slc_simultaneous_movement_class_stats"]["b0_SA_WH_Dir_Causal__Delayed_ACI_Ref_1"]
    sim_b20 = b1_11["slc_simultaneous_movement_class_stats"]["b20_SA_WH_Dir_Causal__Always_Meter"]

    c2f0 = c2_11["factorial_decomposition"]["b0"]
    c2c = c2_11["cells"]
    def _c2p(cell: str, arm: str) -> str:
        return f"{c2c[cell]['arms'][arm]['pct_mean']:+.2f}%"

    bl0 = b1_11["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b0_0pct"]
    bl2 = b1_11["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b20_20pct"]

    # Developmental n=6 trajectory-clustered stats (V12-B1)
    d_par = b1_12["v11_live_r2_audit"]["strata"]["paris_b0"]["arms"]
    d_par_ipw_tw = d_par["FullMondrian_IPW_Probe15"]["two_world_label_divergence"]
    d_slc2_pri = b1_12["v11_live_r2_audit"]["strata"]["slc_b20"]["arms"]["PriorCal_Prob"]["traj_n6_all"]
    d_bcn_dp = b1_12["v11_live_r2_audit"]["strata"]["bcn1875_b0"]["direct_paired_arm_contrasts_n6"]["FullMondrian_IPW_Probe15__minus__FullMondrian_Censored"]

    # Pre-registered V12-C1a connected endpoints
    ca_slc = c1a["cities"]["slc_700e_sb_osm"]
    ca_bcn = c1a["cities"]["barcelona_imd_1875"]
    ca_par = c1a["cities"]["paris_bsg_osm"]

    # Pre-registered V12-C1b causal bifurcation (n=20 independent histories!)
    s0 = c1b["strata"]["slc_b0"]
    s2 = c1b["strata"]["slc_b20"]
    sb = c1b["strata"]["bcn1875_b0"]

    tot_runs = 1600 + 3100 + 720 + 1400 + 1400 + 320 + c2_11["total_runs"] + c1_11["part1_phys_collect_summary"]["total_runs"] + 1152 + c1a["total_runs"] + c1b["total_shift_runs"]

    md_template = f"""# Physical recovery and selective feedback in urban arterial control

## Abstract

Upstream signal metering alters not only congestion during brief street disruptions but also the counterfactual evidence used to decide whether metering is warranted. Combining two-front kinematic bounds, sub-second trajectory audits, municipal archives and microscopic simulations across Salt Lake City, Paris and Barcelona ({tot_runs:,} runs), we examine when selective metering reduces full-demand delay under delayed, action-censored feedback. In single-event replays, pool-average precision thresholds reverse the sign of estimated benefit when triggers select atypical events ($+5.31$ versus $-29.54$ veh-h per actuated fixed-hold event). In a controlled Barcelona factorial, signal-exit protocol shifts delay more strongly than demand alone. In a pre-registered closed-loop trial ($n = 20$ independent adaptive histories per eligible corridor) using physically connected queue-spillback endpoints and exact pre-decision branch twins, downstream policy cascades dominate direct in-window probing costs, adaptive labels diverge from external all-baseline counterfactuals, and single-event cost calibration fails to generalize when carryover reverses false-positive risk.

Urban agencies intervene during brief disruptions—stalled vehicles, double-parked deliveries, minor collisions and work zones—before queue extent is known [@daganzo2007; @geroliminis2008; @helbing2001; @mahmassani2013]. Excess accumulation degrades throughput [@geroliminis2008; @loder2019; @ambuhl2020], while contagion [@saberi2020], bottleneck trees [@duan2023], percolation [@zhang2019] and street topology [@boeing2019; @boeing2025; @louf2014] shape spreading. Natural topographic fragmentation increases urban density while impeding transportation and growth [@wang2024_nc], local shocks cascade into economic losses [@fang2026_nc], and routing nudges lower travel times in ten-city switchback trials [@arora2026_nc].

At the corridor scale, two delays complicate intervention. First, physical recovery lags blockage clearance: after reopening, a backward release wave needs finite time to overtake the growing tail, so spillback can arrive post-reopening. Second, observational verification lags action: coarse loop bins wash out brief queues, delaying label maturation. Once a controller meters traffic after an alert, selective feedback also emerges: metering censors the unmitigated outcome and alters the traffic state facing subsequent disruptions.

Prior literatures address these mechanisms in separate settings: kinematic wave theory defines the two-front meeting point [@lighthill1955; @richards1956; @newell1993; @taylor2017]; shockwave-profile and queue-estimation methods handle detector-covering queues and spillback [@liu2009; @wu2011]; continuum junction models capture offsets and spillback transients [@han2014; @han2015]. Empirical studies use aerial trajectories [@barmpounakis2020; @fonod2025], controller logs [@smaglik2007; @ngsim2017] and regional feeds [@skabardonis2003; @knoop2008; @chung2012; @gou2025_traffident; @haghani2010; @samandar2023]. Control spans fixed timing [@papageorgiou2003], signed max-pressure [@varaiya2013], capacity-aware backpressure [@gregoire2015], perimeter feedback [@kouvelas2017; @geroliminis2013] and data-driven coordination [@wu2025_nc]. Adaptive conformal inference [@vovk2005; @angelopoulos2023; @gibbs2021; @geifman2017; @guo2017], selective error control [@bao2025_cap] and delayed-feedback tracking [@elhalabi2026_preprint]—including Horvitz–Thompson inverse-probability weighting (IPW) [@horvitz1952] for passive missing labels in a recent preprint [@wang2026_preprint]—do not directly address arterial metering where holdouts incur physical congestion and state carryover.

Here we ask under what physical, observational and feedback conditions selective upstream metering lowers full-demand delay, and how control-induced carryover alters the labels and costs used to calibrate triggers. Table 1 keeps every evidence tier distinct by estimand, clock, evaluation counterfactual and independent unit.

**Table 1 | Estimand, information clock, evaluation counterfactual and independent unit across evidence tiers.**

| Tier | Source / design | Target estimand | Info. clock | Eval. counterfactual | Continuity | Independent unit ($n$) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Observational | NGSIM trajectories [@ngsim2017] | Rear-bumper growth & crossing | 0.1 s | Observed cycles | Continuous 15 min | Lane-cycles (148; 246) |
| Observational | UDOT Signal 7181 [@samandar2023] | 5-s occ. $\\ge 0.60$; 5-model RMSE | 0.1 s / 10 s | Observed cycles | Continuous evenings | Days / day×app. (5,471) |
| Observational | CA, Paris & Austin [@gou2025_traffident] | Upstream drop / shadow proxy | 5 min / 1 h / 15 min | Matched pairs | Retrospective | Pairs (67,249; 149; 50) |
| Static sim. | 3-city pressure & BCN $2\\times 2$ | Full-demand excess delay | Known / $t_0+30,70$ s | Paired fixed timing | Independent event | Seeds (20 / cell; 2,720) |
| Static replay | 3-city same-clock & IPW MC | $\\rho_{{\\mathrm{{crit}}}}$ / local contact; delay | $t_0+60$ s | Offline $Y_i(\\bar{{0}})$ | Independent event | Events (200; 100; 100) |
| Developmental | Live 110-min shifts (capped) | Local $\\le 25$ m / $\\rho \\ge 0.45$ | $t_0+60$ s | Realized & $Y_i(\\bar{{0}})$ | Traffic in shift; cal. across 8 | Adaptive histories (6) |
| Pre-registered | Causal bifurcation (twin forks) | Connected queue $\\le 25$ m | $t_0+60$ s | Twin $Y_i(\\mathcal{{H}}_i,0;\\pi_0)$ & $Y_i(\\bar{{0}})$ | Traffic in shift; cal. across 4 | Adaptive histories (20) |
| Context | 40-city OpenStreetMap cores | Static arterial spacing | Static map | Descriptive only | None | Cities (40; 14,204 links) |

## Results

### Post-reopening queue extension and matched-inflow kinematics

Under a triangular fundamental diagram with complete downstream blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ starting from queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 1a), inflow $(q_{{\\mathrm{{in}}}}, k_{{\\mathrm{{in}}}})$ grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. Reopening at $t_c = t_0 + \\Delta$ emits an upstream release wave ($w > s$) that overtakes the tail at [@taylor2017]

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

Defining reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, upstream contact begins strictly after reopening and persists for $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ if and only if $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ is zero-duration grazing). Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, the average-service secant rate is $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$. When arrival flow scales with green share ($q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$) under a complete blockage ($q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = a(v_f + w - \\gamma w)/(v_f + w - a\\gamma w)$ is strictly decreasing in $\\gamma$; a two-point check with nonzero residual supply ($q_{{\\mathrm{{res}}}} > 0$) reverses that ordering, showing that complete-blockage predictions do not extrapolate unchanged to partial-capacity closures. Key algebraic identities are formally verified in Lean 4 with explicit scope boundaries (Supplementary Table S1).

Sub-second trajectories [@ngsim2017] document post-green sub-link growth while distinguishing growth from junction crossings (Fig. 1b). On Peachtree Street, 542 entities exhibit overlapping-time vehicle-length ambiguity (median span 0.37 m, max 7.59 m). Because the preprocessing filter restricts rear-bumper positions to $[L-10, L+60]$ m, increasing a vehicle's length across the upper gate ($L+60$ m) can drop a vehicle and break general monotonicity. Checking every raw 0.1-s frame in unrounded double precision confirmed zero lower-gate and zero upper-gate crossings across all 542 ambiguous entities (Supplementary Table S6). Outward-rounded enclosures therefore hold across all admissible mixed length assignments: **$[{cm12['ge_5m_outward_bound'][0]}, {cm12['ge_5m_outward_bound'][1]}]$** cycles growing $\\ge 5$ m (minimum margin {cm12['min_margin_to_5m_m']:.3f} m) and **$[{cm12['ge_10m_outward_bound'][0]}, {cm12['ge_10m_outward_bound'][1]}]$** growing $\\ge 10$ m (minimum margin {cm12['min_margin_to_10m_m']:.3f} m) across the 147 common cycles, and **$[{un12['ge_5m_outward_bound'][0]}, {un12['ge_5m_outward_bound'][1]}]$** and **$[{un12['ge_10m_outward_bound'][0]}, {un12['ge_10m_outward_bound'][1]}]$** across the 148-cycle union (maximum growth independently bounded at $\\le {un12['max_growth_ub_outward_m']:.2f}$ m; single boundary cycle growth $\\in [19.65, 20.83]$ m). At Peachtree Intersection 5 northbound, 100 red-phase moving frames correspond to 25 distinct vehicles. Peachtree recorded 0/148 upstream crossings; Lankershim Boulevard recorded **20/246** crossed before red onset, 16/246 crossed after resumption, and **0/246** strict post-resumption first crossings.

At UDOT Signal 7181 (May 2018; 5,471 weekday evening cycles) [@smaglik2007; @samandar2023], configuration joining confirms two strict through lanes (plus one shared) northbound and three southbound. Of 464 advance-detector crossings (5-s occupancy $\\ge 0.60$), **202 (43.5%; 3.69% of cycles)** first occurred after green onset (median $+19.0$ s; Fig. 1c). Exact lane capacities yield 0/5,471 routine wedge cycles ($\\Psi \\ge 1$), and a two-lane sensitivity contrast drops to $+0.75$ pp ($P = 0.409$) under day-by-approach clustering. Under identical admitted inflow (3.86% shared cap, May 21–31; Fig. 1d), 10-s stop-zone RMSE drops from 0.657 (4-h constant) and 0.654 (108-s rolling, $-0.50\\%$) to 0.500 (point-queue, $-23.93\\%$), 0.459 (Newell link transmission, $-30.18\\%$) and 0.448 (Godunov cell transmission, $-31.78\\%$, $r = 0.634$) [@daganzo1994; @daganzo1995; @yperman2007; @gentile2010; @godunov1959; @nie2008]; because each model uses its own state-to-occupancy mapping, these gains combine dynamics and observation operators (Supplementary Note 4).

![Fig1](figures_v12/Fig1.pdf)
**Figure 1 | Two-front kinematics, unrounded trajectory bounds and matched-inflow conservation.** **a**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and average-service secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$. **b**, Peak Peachtree 0.1-s rear-bumper trace ($+44.7$ m, top) and 148-cycle growth distribution with unrounded gate-invariant outward bounds (0/542 upper-gate crossings) and Lankershim crossing counts (bottom). **c**, UDOT Signal 7181 post-green share (top) and clustered sensitivity contrasts (bottom). **d**, Five-model 10-s stop-zone RMSE under shared admitted inflow.

### Empirical phase structure and temporal-resolution reversal

Across five California freeway months (72,348 eligible incidents; 99.69% observable; 67,249 matched pairs; 5-min loops) [@gou2025_traffident], upstream congestion occurs 2.39–2.77 times as often as in matched incident-free comparisons (Fig. 2a–c). Broad post-clearance shadow rises 1.69–1.99-fold, and unconditional shadow-wedge excess rises 1.87–4.67-fold (2.92-fold in November 2024), whereas conditional post-clearance share fluctuates across months without a consistent sign (Fig. 2b).

Coarser city feeds, plotted on separate grain-specific panels (Fig. 2c), show attenuation and one sign reversal. In Paris 1-h loop records ($n = 149$ pairs, 62 day clusters), overall upstream congestion rises from 24.16% to 38.26% (1.58-fold, exact McNemar $P = 0.0025$, day-clustered $+4.79$ to $+23.45$ pp), while broad shadow is neutral (20.13% vs 18.12%, $P = 0.74$). However, narrow post-clearance shadow reverses sign—**6.04% (9/149) versus 14.77% (22/149)** ($-8.72$ pp, CI $[-15.48, -1.46]$, $P = 0.0192$)—a pattern unresolved without sub-hourly data. In Austin 15-min Bluetooth records, excluding 187 incident-overlapped comparisons leaves $n = 50$ pairs with no detectable excess (18.0% vs 20.0%, $P = 1.0$).

![Fig2](figures_v12/Fig2.pdf)
**Figure 2 | Empirical phase diagram and grain-separated cross-city contrasts.** **a**, Five-month California broad shadow rate across $\\Phi$ and $s/w$. **b**, Monthly unconditional wedge excess (left) and conditional post-clearance share (right). **c**, Matched incident versus comparison cohorts displayed separately by temporal grain and indicator family: California 5-min speed drops (left), Paris 1-h occupancy indicators showing the narrow-shadow reversal ($-8.72$ pp, middle) and Austin 15-min travel-time drops ($n = 50$, right).

### Loop thresholding, retrospective replay and selection-driven sign reversal

Virtual 6-m vehicle-body loops applied to NGSIM trajectories isolate two errors of a 25% occupancy rule (Fig. 3a). At 10-s bins, passing vehicles yield an occupancy false-positive rate of 10.7% (Peachtree) and 18.4% (Lankershim), whereas matched-duration false negatives remain under 1%: 0.0% (0/76) vs 0.36% (1/274) at 10 s, 0.0% (0/30) vs 0.89% (1/112) at 30 s, and undefined (0/0) vs 0.0% (0/12) at 300 s. Against any physical arrival, widening bins from 0.1 s to 300 s drives temporal-washout false negatives from 1.0% to 68.2% (Peachtree) and 0.6% to 46.7% (Lankershim).

In California's held-out November 2024 retrospective catalog replay (13,969 alerts at $t_0 + 10$ min; examined across modeling iterations), stopping-time maturation leaves 29 censored alerts (0.21%). Exact rank-swap bounds across all $2^{{29}}$ missing-label completions (Fig. 3b; Supplementary Table S2) show gradient-boosted AUROC rising from 0.5954 (geometry and clock) and 0.6143 (pre-incident flow) to **0.7484** ($[0.7451, 0.7495]$; calibration error 0.0071 [@guo2017]) with live 5-min detectors and 0.7583 ($[0.7551, 0.7595]$) adding catalog type, below hindsight duration (0.7842) and severity (0.8516). Delayed two-sided Mondrian adaptive conformal inference ($\\gamma = 0.01$, clipped $[0.001, 0.999]$) [@vovk2005; @angelopoulos2023; @gibbs2021; @geifman2017] achieves **89.99% marginal, 89.58% positive and 90.03% negative coverage** (0.0% empty; Fig. 3c), compared with 1.2% (static) and 12.8% (adaptive) unstratified positive coverage. Abstaining with $\\{{0, 1\\}}$ on 56.95% of alerts lifts singleton $\\{{1\\}}$ precision (12.38% of alerts) to **26.69%**, roughly triple California's **8.95%** base rate (Fig. 3d, top).

In the matched Salt Lake City single-event replay ($n = 200$), however, **using pool-average gains reverses the sign of the benefit estimated for events selected by the fixed-hold trigger** (Fig. 3d, bottom; Supplementary Table S8). Across all 40 cells of a matched-policy break-even precision audit (960 runs; Supplementary Table S5), break-even precision $\\mathrm{{PPV}}^*$ spans 8.95%–24.13% against incident-free false alarms (frozen symmetric soft hold never breaks even at 0% bypass: $G_{{\\mathrm{{TP}}}} = -36.57$ veh-h) and falls to 0.0%–6.72% on 120–180 s closures for fixed hold, directional soft hold and calibrated symmetric soft hold, **but rises to 80.34%** ($G_{{\\mathrm{{TP}}}} = +5.74$, $C_{{\\mathrm{{FP}}}} = +23.45$ veh-h) for frozen symmetric soft hold at 20% bypass (180 s). Under heterogeneous selection, exact per-actuation benefit $B_A = p_A G_A - (1 - p_A) C_A$ diverges from pool averages whenever selected events carry atypical gains or harms. On 0%-bypass fixed hold (pool $\\mathrm{{PPV}}^* = 58.8\\%$), reference adaptive $\\{{1\\}}$ attains $p_A = 74.4\\%$, so pool averages predict a gain of **{ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f} veh-h per actuated event**, yet actual conditional benefit is **$B_A = {ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$ veh-h** (selection gap **{ba_fh_ref['selection_gap_per_acted_vehh']:+.2f}**). Under 0%-bypass directional soft hold, reference $\\{{1\\}}$ matches pool averages ($B_A = {ba_ref['B_A_saved_per_acted_vehh']:+.2f}$ vs {ba_ref['B_naive_pool_per_acted_vehh']:+.2f}), whereas action-censored $\\{{1\\}}$ incurs a **{ba_cen['selection_gap_per_acted_vehh']:+.2f} veh-h** gap ($B_A = {ba_cen['B_A_saved_per_acted_vehh']:+.2f}$ vs {ba_cen['B_naive_pool_per_acted_vehh']:+.2f}).

![Fig3](figures_v12/Fig3.pdf)
**Figure 3 | Loop thresholding, retrospective replay and selection-driven benefit reversal.** **a**, Physical 6-m loop occupancy false-positive rate versus washout false-negative rate (top) and UDOT sub-cycle correlation (bottom). **b**, California 10-min gradient-boosted AUROC with sharp bounds across $2^{{29}}$ completions. **c**, Daily coverage and abstention under delayed Mondrian adaptive conformal inference. **d**, Same-domain California singleton precision frontier (top) and Salt Lake City exact trigger-conditional benefit $B_A$ versus pool-average estimates, highlighting the sign reversal under 0%-bypass fixed hold (bottom).

### Corridor geometry, movement-level pressure and demand-protocol factorization

Across three OpenStreetMap corridors in SUMO [@sumo2018] (Fig. 4a)—Salt Lake City 700 East (402.0 m block, loop demand 1,396.5 veh h$^{{-1}}$), Paris Boulevard Saint-Germain (201.9 m block; adjacent blocks 86–140 m; 869.8 veh h$^{{-1}}$) and Barcelona Carrer de València (151.2 m block; synthetic peak 1,350 veh h$^{{-1}}$ matching downstream station 4047 $\\approx 1,357$, and municipal weekday count-scaled scenario 1,874.9 veh h$^{{-1}}$ from two-lane stations 4073 and 4063 via $K = 0.070$)—signed Varaiya max-pressure [@varaiya2013] and capacity-aware Grégoire backpressure [@gregoire2015] separate corridor response cleanly (Fig. 4b). On Paris, every tested controller worsens delay ($+4.48\\%$ to $+19.11\\%$). On Barcelona at 1,350 veh h$^{{-1}}$, Grégoire raises delay ($+9.59\\%$ to $+10.21\\%$), wave-hold is neutral ($+0.74\\%$ to $+0.93\\%$), and post-hoc no-hold is $-0.73\\%$ ($[-1.20\\%, -0.21\\%]$ at 20% bypass). On Salt Lake City (0% bypass), uninformed signed Varaiya ($-8.78\\%$) and Grégoire ($-8.84\\%$, 70% wins) lower mean delay, whereas locally disabling only the blocked phase traps upstream queues ($+36.81\\%$ and $+35.83\\%$); directional soft hold ($-23.9\\%$, $-45.9$ veh-h, CI $[-117.9, +26.4]$) and fixed hold ($-28.8\\%$, $-55.3$, $[-121.7, +12.0]$) yield lower point means with 20-seed intervals spanning zero.

In Barcelona, **signal-exit protocol shifts metering impact more strongly than raising demand alone** (800-run single-factor $2 \\times 2$ factorial, 360-s four-lane closure; Fig. 4c; Supplementary Table S4). Holding the fixed-exit split (`68/12` s feeder, $t_0+30$ s onset; 0% bypass) constant, raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ shifts delay change from {_c2p('d1350_P_old_b0','NoHold')} to {_c2p('d1875_P_old_b0','NoHold')} ($+{c2f0['NoHold']['pure_demand_under_P_old_vehh']:.2f}$ veh-h), {_c2p('d1350_P_old_b0','FixedHold')} to {_c2p('d1875_P_old_b0','FixedHold')} ($+{c2f0['FixedHold']['pure_demand_under_P_old_vehh']:.2f}$), {_c2p('d1350_P_old_b0','SA_WH')} to {_c2p('d1875_P_old_b0','SA_WH')} ($+{c2f0['SA_WH']['pure_demand_under_P_old_vehh']:.2f}$) and {_c2p('d1350_P_old_b0','Gregoire_Exact')} to {_c2p('d1875_P_old_b0','Gregoire_Exact')} ($+{c2f0['Gregoire_Exact']['pure_demand_under_P_old_vehh']:.2f}$). Holding demand at 1,874.9 veh h$^{{-1}}$ and switching to the state-exit split (`52/28` s, $t_0+70$ s onset, recovery exit capped at $t_0+660$ s) shifts fixed hold by **{c2f0['FixedHold']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** ({_c2p('d1875_P_new_b0','FixedHold')}) and soft hold by **{c2f0['SA_WH']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** ({_c2p('d1875_P_new_b0','SA_WH')}, hitting the 660-s cap in 20/20 seeds). Across heterogeneous 2–4-lane closures ($n = 100$; Fig. 4d; Supplementary Table S11), soft-hold savings concentrate in partial blockages—**{bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (2L) and **{bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (3L) at 0% bypass ({bl2['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% / {bl2['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% at 20%)—whereas full 4-lane closures span zero (**{bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%**, {fci(bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_ci95'])}, 0%; **{bl2['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%**, 20%) and hard cut-offs harm all strata ($+7.29\\%$ to $+12.99\\%$). On Salt Lake City ($n = 200$; Fig. 4e; Supplementary Table S9), directional soft hold achieves negative means on all movement classes ({sim_b0['n_simultaneous_strictly_neg']}/{sim_b0['n_classes']} simultaneous max-$|t|$ 95% CIs strictly negative for 0% reference $\\{{1\\}}$; {sim_b20['n_simultaneous_strictly_neg']}/{sim_b20['n_classes']} for 20% always-meter).

To place these three block lengths in global geometric context without extrapolating control outcomes, we measured $4 \\times 4$ km OpenStreetMap cores of 40 cities (Supplementary Fig. S1; Supplementary Table S14; 132,590 arterial segments, 78.38% carrying one-way tags, 2,393 unique clipped segments). Respecting legal `oneway` directionality yields **14,204** ordered signal-to-signal links across **40/40** cities with city median **162.1 m** (pooled 137.1 m; ${bdir[0]}/{bdir[1]}/{bdir[2]}$ cities in $<140$ / $140\\text{{–}}260$ / $\\ge 260$ m), spanning between unbranched links (144.4 m) and major crossings (249.1 m). Collapsing redundant degree-2 geometry vertices before evaluating cluster-induced weakly connected components [@boeing2025] lowers extra components by **84.8%**—from **5,941** (raw vertex-induced diagnostic) to **902** (simplified Boeing components), closely matching **911** under a 40-m full-graph path rule.

![Fig4](figures_v12/Fig4.pdf)
**Figure 4 | Corridor geometry, movement-level pressure baselines, Barcelona factorization and equity.** **a**, Peak occupancy maps on Salt Lake City, Paris and Barcelona OpenStreetMap networks. **b**, Signed Varaiya and capacity-aware Grégoire benchmarks versus upstream metering (360-s closure, 95% bootstrap CI; asterisk, post-hoc Barcelona 1,350 no-hold). **c**, Single-factor Barcelona $2 \\times 2$ demand $\\times$ exit-protocol factorial ($n = 800$, 0% bypass). **d**, Barcelona 1,874.9 veh h$^{{-1}}$ closures stratified by blocked-lane count ($n = 100$). **e**, Salt Lake City movement-class delay changes ($n = 200$) showing marginal (thick) and simultaneous max-$|t|$ (thin) 95% CIs.

### Connected spillback, two-world feedback and causal-bifurcation trials

Measuring local stops near an upstream entrance without checking downstream continuity inflates apparent spillback by up to **39.5%** (Fig. 5a; Supplementary Table S7). Requiring a continuous 15-m headway chain from the downstream blockage to within 25 m of the upstream entry ($n = 1,100$ pre-registered runs) removes **{ca_slc['local_only_not_connected_count_of_200']}/200** disconnected local contacts on Salt Lake City (lifting Spearman correlation with critical-block density from 0.686 to **{ca_slc['spearman_conn_tail_vs_crit_rho'][0]:.4f}**, $P = 1.05 \\times 10^{{-101}}$; 60-s calibration AUROC **{ca_slc['cal_auroc']:.4f}**, prevalence **31.5%**) and **{ca_bcn['local_only_not_connected_count_of_200']}/200** on Barcelona ($\\rho = {ca_bcn['spearman_conn_tail_vs_crit_rho'][0]:.4f}$, AUROC **{ca_bcn['cal_auroc']:.4f}**, prevalence **88.5%**, calibration $n_0 = 11$). On Paris, connected spillback reaches **199/200 (99.5%)**, triggering the pre-registered stopping rule and excluding Paris from live adaptive trials without substituting an alternative threshold. Across 4 sensing tiers (720 local-contact runs), 6-m inductive loops plus blocked-lane counts match most of full-link discrimination on Salt Lake City sustained contact (**{slc_lpn_s5:.4f}** vs **{slc_full_s5:.4f}**; loops alone {slc_loop_s5:.4f}) and Barcelona entry occupancy (**{bcn_lpn_r50:.4f}** vs **{bcn_full_r50:.4f}**).

In static single-event replays (no carryover; $n = 200$ Salt Lake City, AUROC 0.9057 at $\\rho \\ge 0.65$), direct paired contrasts show no statistically decisive gap between always-meter and reference $\\{{1\\}}$ at 0% bypass ({pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f} veh-h/event, {fci(pc_b0['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}, versus fixed timing $-15.64$ and $-12.38$, action-censored $-6.32$; Supplementary Table S8), whereas at 20% bypass always-meter outperforms reference $\\{{1\\}}$ by **{pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_mean']:+.2f} veh-h/event** ({fci(pc_b20['Always_Meter__minus__Delayed_ACI_Ref_1']['diff_ci95'], 2)}). Action censoring drops negative coverage from 92.1% to 81.4%; over 1,000 Monte Carlo draws on those fixed 200 events, unweighted probing stalls at 83.3% ($q = 20\\%$), while Horvitz–Thompson IPW ($w = 1/q$) reaches 90.0% mean negative coverage at $q = 15\\%$ (5th–95th Monte Carlo band $[82.1, 95.7]\\%$; Supplementary Table S10). On earlier developmental live shifts (1,152 shifts, 960 exogenous slots; Supplementary Table S12), re-clustering strictly at the independent adaptive-history unit ($n = 6$, $t_5$ CIs) widens uncertainty so that Paris adaptive harms ($+39.4$, $[-12.6, +91.3]$ veh-h) and Salt Lake City 20% prior-calibrated triggering ({d_slc2_pri['diff_mean']:+.1f}, {fci(d_slc2_pri['diff_t_ci95'])}) span zero, and Barcelona's 1.61 pp total difference between live IPW-15% and censored updating yields {d_bcn_dp['diff_mean']:+.2f} veh-h ({fci(d_bcn_dp['diff_t_ci95'])}, $P = 0.156$). Crucially, Paris exposed severe label divergence: **{d_par_ipw_tw['n_unmetered_disagree_yobs_vs_base']}/{d_par_ipw_tw['n_unmetered']} (26.7%)** un-metered episodes disagreed with the external all-baseline label (2/44 in slot 0 vs 26/61 in slots $\\ge 1$), producing **85.1%** unweighted realized negative coverage on un-metered episodes, **46.2%** IPW-reweighted realized negative coverage and **42.9%** external all-baseline negative coverage (Fig. 5b).

Our pre-registered closed-loop causal-bifurcation trial (**1,680 shifts, 960 exogenous slots, $n = 20$ independent 4-shift adaptive histories per eligible stratum**; exact state-saved twin branches at every $\\{{1\\}}$ alert; zero teleports, collisions or safety violations; Fig. 5b–d; Supplementary Table S13) establishes four mechanistic findings under overlapping feedback (900-s spacing vs 1,200-s label horizon):

1. **Two-world target discrepancy and future-action interference.** Under IPW-20% probing on Salt Lake City, **15.5% (27/174, 0% bypass)** and **21.2% (33/156, 20% bypass)** of alerted $\\{{1\\}}$ events change label between the same-state twin counterfactual $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ and external all-baseline $Y_i(\\bar{{0}})$, while **9.1% (3/33)** and **3.8% (1/26)** of probed episodes further diverge between realized $Y_i(\\mathcal{{H}}_i, 0; \\pi_{{>i}})$ and twin $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ owing to subsequent actions inside the label window. Scoring against same-state twins therefore shows **3.3–4.1 pp higher negative coverage** than external all-baseline scoring (**71.5% vs 68.2%** at 0% bypass; **76.4% vs 73.0%** at 20%, lifting negative coverage $+6.6$ pp over censored 66.5% yet remaining below 90% over 16-event finite histories; Fig. 5b).
2. **Downstream policy cascades dominate direct probing costs.** Exact twin rollouts isolate the direct in-window cost of withholding metering on probed alerts from downstream trajectory divergence (Fig. 5c). On Barcelona 0%, total delay difference (augmented IPW-20% minus censored) is **$+13.96$ veh-h/shift** ($t_{{19}}$ CI $[+6.42, +21.49]$, $P = 0.00079$, 2.17 pp across 44 probes), of which only **$+2.65$ veh-h/shift (19.0%; $+4.82$ veh-h/probe)** is direct in-window probe cost and **$+11.31$ veh-h/shift (81.0%)** is downstream residual cascade. On Salt Lake City 0%, direct cost is **$+1.25$ veh-h/shift** ($+3.03$/probe) out of **$+48.52$** ($[-58.85, +155.88]$, $P = 0.130$). On Salt Lake City 20%, direct probe cost is positive (**$+3.04$ veh-h/shift**, $+9.36$/probe) while residual downstream divergence swings negative (**$-57.54$**), yielding total difference **$-54.49$** ($[-175.41, +66.42]$, $P = 0.577$).
3. **Finite-sample augmented versus capped Mondrian quantiles.** Even with $n_0 = 59$, IPW negative miscoverage steps ($w = 5$, $\\gamma w = 0.20$) push $\\alpha_0 < 1/(n_0+1)$, activating the augmented upper bound $q_0 = 1.0$: on Salt Lake City, augmented IPW-20% cuts alert rates from **57.8% to 54.4%** (0% bypass) and **52.8% to 48.8%** (20%) relative to capped max-rank updating, raising twin negative coverage ($70.1\\% \\to 71.5\\%$ and $74.5\\% \\to 76.4\\%$) with minor delay gaps ($+1.50$ and $+10.30$ veh-h/shift; both CIs span zero). On Barcelona ($n_0 = 11$), zero probed negatives occurred (100% of probed $\\{{1\\}}$ alerts were positive), so augmented and capped rules remained identical (65.0% alerts, $0.00$ diff).
4. **Ex-ante decision-time net-benefit rule succeeds where isolated costs transfer, and fails under carryover cost shift.** Calibrated purely on prior single-event pairs ($n = 100$/stratum), the ex-ante rule automatically chose 100% actuation on Barcelona ($C_{{\\mathrm{{cal}}}} = -5.30 < 0$), saving **$-93.16$ veh-h/shift ($-14.52\\%$, $[-16.63, -12.40]\\%$, $P = 2 \\times 10^{{-6}}$, 20/20 wins)** and outperforming augmented IPW-20% by **$-50.76$ veh-h** ($[-58.81, -42.72]$, Fig. 5d). On Salt Lake City 0% ($p_{{\\mathrm{{thr}}}} = 0.020$, 97.8% acted), it saved **$-225.09$ veh-h/shift ($-21.86\\%$, $P = 0.0296$)**, matching always-meter (**$-233.77$, $-22.70\\%$, $P = 0.0266$**; paired diff $-8.68$, $P = 0.938$), while augmented IPW-20% saved **$-154.56$ ($-15.01\\%$, $P = 0.0083$)**. On Salt Lake City 20%, however, isolated single-event false-positive costs ($C_{{\\mathrm{{cal}}}} = +23.79$, $p_{{\\mathrm{{thr}}}} = 0.404$) caused the ex-ante rule to withhold metering on 46.9% of shift events (**$+61.50$ veh-h**, $[-118.85, +241.84]$), allowing multi-event queue carryover to build; always-meter (**$-119.36$**, $[-315.33, +76.61]$, 14/20 wins) beat ex-ante triggering by **$-180.86$ veh-h/shift** ($[-313.58, -48.14]$, $P = 0.0042$, 15/20 wins) and prior-calibrated triggering by **$-198.02$** ($P = 0.0010$).

![Fig5](figures_v12/Fig5.pdf)
**Figure 5 | Connected spillback, two-world target divergence and pre-registered causal-bifurcation trials.** **a**, Baseline share of disconnected local contact versus physically connected queue spillback ($y_{{\\mathrm{{conn}},25}}$, $n = 600$); Paris triggers the pre-registered degeneracy stop at 99.5%. **b**, Class-0 negative coverage scored against same-state counterfactual $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ (teal) versus external all-baseline $Y_i(\\bar{{0}})$ (amber), plus developmental Paris 0% unmetered realized coverage (85.1% vs 42.9%; IPW-reweighted realized 46.2%). **c**, Exact decomposition of augmented IPW-20% minus censored shift delay into direct in-window twin probe cost and residual downstream policy cascade, annotated with augmented versus capped $\\{{1\\}}$ alert rates. **d**, Mean shift delay changes across $n = 20$ independent adaptive histories per eligible stratum ($t_{{19}}$ 95% CIs).

**Table 2 | Policy trade-offs across evaluated scenarios and comparison regimes (paired contrasts shown explicitly).**

| Scenario & regime | Eval. unit ($n$) | Always meter | Selective / ex-ante arm | Direct paired contrast | Key trade-off / unfavorable outcome |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Paris 0% static replay ($\\rho \\ge 0.45$) | Events ($100$) | $+3.43\\%$ | Ref. $\\{{1\\}}$ $+1.57$ veh-h | Fixed timing lower | All metering increases delay ($+0.5$–$+3.4\\%$) |
| Paris 0% dev. shifts ($\\rho \\ge 0.45$) | Histories ($6$) | $+2.30\\%$ ($t_5$ spans 0) | IPW-15% $+3.95\\%$ ($t_5$ spans 0) | Unmet. disagr. 26.7% | Realized neg. cov. 85.1% vs base 42.9% |
| BCN 1,350 fixed 360-s | Seeds ($20$) | Soft hold $+0.74\\%$ | Post-hoc no-hold $-0.73\\%$ | Protocol-sensitive | Wave-hold unconfirmed; Grégoire $+9.6$–$+10.2\\%$ |
| BCN 1,875 static ($n=100$) | Events ($100$) | Soft hold $-6.39\\%$ | 2L $-10.2\\%$; 3L $-8.8\\%$ | 4L $-2.88\\%$ (spans 0) | Hard cut-off $+7.3$–$+13.0\\%$; cap 37–46% |
| BCN 1,875 pre-reg. shifts | Histories ($20$) | $-14.52\\%$ ($P=2\\times 10^{{-6}}$) | Ex-ante $-14.52\\%$; IPW20 $-6.61\\%$ | Alw.−IPW20 $-50.76$ veh-h | IPW20−Cens. $+13.96$ ($+2.65$ direct, $+11.31$ cascade) |
| SLC 0% static replay | Events ($200$) | $-9.88\\%$ ($-15.64$) | Ref. $\\{{1\\}}$ $-7.82\\%$ ($-12.38$) | Alw.−Ref. $-3.25$ (spans 0) | Fixed hold $B_A$ flips ($+5.31 \\to -29.54$) |
| SLC 0% pre-reg. shifts | Histories ($20$) | $-22.70\\%$ ($-233.8$) | Ex-ante $-21.86\\%$; IPW20 $-15.01\\%$ | Alw.−Ex. $-8.68$ (spans 0) | All arms strictly negative; neg. cov. 71.5% twin |
| SLC 20% static replay | Events ($200$) | $-22.63\\%$ ($-39.14$) | Ref. $\\{{1\\}}$ $-8.34\\%$ ($-14.42$) | Alw.−Ref. $-24.72$ ($<0$) | Frozen sym. soft hold 180 s $\\mathrm{{PPV}}^*=80.34\\%$ |
| SLC 20% pre-reg. shifts | Histories ($20$) | $-13.30\\%$ ($-119.4$) | Ex-ante $+6.85\\%$; IPW20 $+2.69\\%$ | Alw.−Ex. $-180.86$ ($P=0.004$) | Isolated $C_{{\\mathrm{{cal}}}}$ under-triggers under carryover |

## Discussion

### Control alters the evidence used for calibration

Arterial metering modifies both congestion and the evidence used to judge whether control is warranted. Unlike passive delayed feedback [@wang2026_preprint; @elhalabi2026_preprint], holding out metering shifts queue evolution across overlapping windows. Pre-decision twin forks prove two consequences: up to 21.2% of alerted episodes on Salt Lake City (and 26.7% of un-metered Paris developmental episodes) flip label between realized history and an external baseline, and direct in-window probe costs ($+1.25$ to $+3.04$ veh-h/shift) are a fraction of total policy differences against censored updating, which downstream cascades dominate ($+11.31$ veh-h Barcelona, $+47.27$ Salt Lake City 0%, opposite-sign $-57.54$ Salt Lake City 20%). Evaluations should therefore state which counterfactual coverage targets, cluster uncertainty by independent calibration history, and separate direct probe costs from full-protocol contrasts.

### Signal protocol and residual capacity shape metering direction

Block length alone does not determine metering benefit. On Barcelona's 151.2 m block, switching from fixed-exit to state-exit shifts soft-hold delay by $-69.59$ veh-h—exceeding the $+39.32$ veh-h pure demand shift (1,350 to 1,874.9 veh h$^{{-1}}$). Soft-hold savings concentrate in partial closures (2–3 of 4 lanes blocked), whereas full 4-lane closures span zero and hard cut-offs worsen all strata. On Paris, every tested controller adds delay; locally disabling only the blocked phase in Salt Lake City also traps queues ($+35.8\\%$ to $+36.8\\%$), whereas uninformed signed movement pressure lowers mean delay ($-8.8\\%$). Spillback definitions matter equally: ignoring 15-m downstream connectivity misclassifies 39.5% of Salt Lake City episodes as upstream contact.

### Decision-time net benefit under single-event versus carryover regimes

Pool-average precision thresholds fail under heterogeneous selection—reversing the predicted sign of Salt Lake City 0%-bypass fixed hold ($+5.31$ vs $-29.54$ veh-h/acted)—and finite calibration pools trigger augmented-vs-capped divergence whenever IPW drives $\\alpha_0 < 1/(n_0+1)$. Our pre-registered ex-ante net-benefit rule matches broad actuation where single-event false-positive costs are near zero or negative (Salt Lake City 0%, Barcelona 0%), yet under-triggers when isolated costs overstate multi-event carryover risk (Salt Lake City 20%: $C_{{\\mathrm{{cal}}}} = +23.79$, $+61.5$ vs $-119.4$ veh-h/shift, $P = 0.0042$). Adaptive rules must therefore estimate conditional treatment effects jointly with carryover state.

### Scope and limitations

Large-scale post-clearance arrival is evidenced on 5-min California freeways, whereas arterial archives capture sub-link growth (NGSIM), advance-detector lags (UDOT), a Paris 1-h narrow-shadow reversal ($-8.72$ pp) and a small Austin sample ($n = 50$). Closed-loop trials remain microscopic SUMO simulations across three corridors ({tot_runs:,} runs, zero teleports, zero signal-safety violations, 10 legacy single-event collision warnings and no collision warnings across continuous shifts or pre-registered trials; Supplementary Table S15), not a municipal field switchback trial [@arora2026_nc]. Barcelona's 1,874.9 veh h$^{{-1}}$ demand scales two-lane weekday counts by $K = 0.070$; diversion is exogenous (0% or 20%); and centralized predictive or reinforcement-learning control was not tested. Finite-horizon clipped coverage is empirical rather than distribution-free, and the 40-city OpenStreetMap audit measures static street spacing only.

## Methods

### Two-front kinematic bounds and formal verification

Under a triangular fundamental diagram (free-flow speed $v_f$, backward release wave speed $w > 0$, jam density $k_b$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial queue $x_0 \\ge 0$ below $L$ yields tail-growth speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$ [@taylor2017], reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. Strictly post-reopening contact persists for $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$. Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f]$; when $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma)$ is strictly decreasing in $\\gamma$. Key algebraic derivations (including the augmented conformal rank boundary $\\alpha < 1/(n+1)$ and single-step two-world Horvitz–Thompson discrepancy) were verified in Lean 4 (Supplementary Table S1).

### Empirical archives and unrounded gate-crossing bounds

**NGSIM trajectories.** Raw 0.1-s vehicle trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were separated by 15-min session baselines (resolving 1,659 identifier collisions), bridged across intra-intersection links and aligned with official FHWA signal logs. On Peachtree's 542 overlapping-time length ambiguities, every raw 0.1-s frame was evaluated in unrounded double precision ($\\varepsilon = 10^{{-9}}$ m outward margin) against the $[L-10, L+60]$ m rear-bumper admission gate before computing mixed-assignment bounds $[q_{{\\mathrm{{post}}}}(v_{{\\min}}) - q_{{\\mathrm{{pre}}}}(v_{{\\max}}),\\; q_{{\\mathrm{{post}}}}(v_{{\\max}}) - q_{{\\mathrm{{pre}}}}(v_{{\\min}})]$ under the 15-m connectivity rule ($d_{{f,i+1}} - (d_{{f,i}} + L_i) \\le 15$ m). Virtual 6-m vehicle-body loops evaluated a 25% occupancy threshold over 0.1–300 s bins, leaving empty-denominator false-negative rates undefined.

**UDOT Signal 7181.** May 2018 high-resolution logs [@smaglik2007; @samandar2023] were joined relationally to the vendor configuration workbook (5,471 weekday evening cycles; zero active preemptions). Advance-detector crossings used a causal 5-s trailing occupancy threshold $\\ge 0.60$ with day and day-by-approach clustered permutation tests. Five conservation models ($v_f = 17.88$ m s$^{{-1}}$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, $\\Delta x_{{\\mathrm{{eff}}}} = 28.96/29.72$ m, CFL $\\le 0.618$) received identical admitted inflow (3.864% shared excess, mass error $\\le 3.7 \\times 10^{{-10}}$; Supplementary Note 4).

**Municipal archives.** California 5-min records [@gou2025_traffident] covered May and October 2023 plus May, October and November 2024 (72,348 eligible incidents, 67,249 matched pairs). Hourly Paris records (`comptages-routiers-permanents`, `chantiers-perturbants`) used strictly past 45-day baselines ($n = 149$ pairs, 62 day clusters; exact two-sided McNemar test). Austin 15-min Bluetooth records excluded 187 incident-overlapped comparison windows ($n = 50$ pairs). December 2024 Barcelona weekday gauging records supplied stations 4073 (27,013 veh day$^{{-1}}$), 4063 (26,556 veh day$^{{-1}}$; mean $\\times 0.070 = 1,874.9$ veh h$^{{-1}}$) and 4047 (19,388 $\\times 0.070 = 1,357.2$ veh h$^{{-1}}$).

### Conformal calibration, pre-registered connected endpoints and twin bifurcation

On California November 2024 ($n = 13,969$ alerts at $t_0 + 10$ min; $M = 29$ censored), pairwise rank-swap sweeping computes exact minimum and maximum fixed-model AUROC across all $2^M$ completions in $O((N+M)\\log(N+M))$ time. Two-sided delayed Mondrian adaptive conformal inference updates $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\gamma w_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{C}}(x_i)]),\\, \\alpha_{{\\min}},\\, \\alpha_{{\\max}})$ upon label maturation ($t_{{\\mathrm{{avail}}}} \\le t_{{\\mathrm{{issue}}}}$), alerting strictly when $\\hat{{C}}_i = \\{{1\\}}$. For a sorted class-$y$ calibration pool of size $n_y$, rank $k = \\lceil (n_y + 1)(1 - \\alpha_{{t,y}}) \\rceil$ returns $1.0$ when $k > n_y$ under the **standard augmented** rule and $s_{{(n_y)}}$ under the **capped** rule (Supplementary Algorithm S2). Probed alerts remain un-metered with probability $q$ and update with weight $w_i = 1/q$ [@horvitz1952].

The **pre-registered causal-bifurcation study** (plan committed prior to job execution) froze the connected queue-spillback endpoint $y_{{\\mathrm{{conn}},25}}$ (Supplementary Algorithm S1: 15-m headway chain among vehicles with speed $\\le 1.5$ m s$^{{-1}}$ seeded at the blockage or within 25 m of the downstream stop bar, reaching $\\le 25$ m of upstream entry within 1,200 s). Stage 1 ($n = 1,100$ runs) generated 200 baseline events per city (100 train, 100 calibration) plus 400 paired metered calibration events, fit 5-fold cross-validated L2 logistic models at $t_0+60$ s, computed ex-ante net-benefit thresholds $p_{{\\mathrm{{thr}}}} = C_{{\\mathrm{{cal}}}} / (G_{{\\mathrm{{cal}}}} + C_{{\\mathrm{{cal}}}})$ (acting always if $G_{{\\mathrm{{cal}}}} > 0, C_{{\\mathrm{{cal}}}} \\le 0$), and enforced a stopping rule requiring at least 10 calibration positives and 10 negatives on $y_{{\\mathrm{{conn}},25}}$ or sustained 5-s $y_{{\\mathrm{{conn,sust5s}}}}$. Stage 2 ran **20 independent adaptive histories** per eligible stratum $\\times$ 4 sequential 90-min (5,400-s) shifts (2 nominal, 2 $+15\\%$ demand surge) $\\times$ 4 overlapping blockages ($\\Delta \\in [60, 480]$ s, 900-s spacing vs 1,200-s horizon) across 7 arms (1,680 shift runs; $\\gamma = 0.04$, $q = 0.20$, clip $[0.001, 0.999]$). Traffic and signal states carried over across the 4 blockages inside each shift and were reinitialized across shift boundaries while calibration state persisted. On IPW arms, every $\\{{1\\}}$ alert triggered two exact simulation forks from the saved pre-decision state at $t_0 + 69$ s through $t_0 + 1,200$ s with subsequent actions fixed to zero ($\\pi_{{>i}} = 0$), yielding both the exact same-state counterfactual label $Y_i(\\mathcal{{H}}_i, 0; \\pi_0)$ and the direct in-window probe cost.

### Microscopic control, statistical inference and 40-city OSM audit

All SUMO [@sumo2018] simulations used decoupled departure schedules paired across arms (`time-to-teleport = -1`), evaluating full-demand excess travel time including unentered demand up to horizon $H$ against non-diverted free-flow times:

$$d_i^+ = \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}, H) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, H - t_{{\\mathrm{{dep}}, i}}\\right)\\right).$$

Signed Varaiya (Eq. 21) [@varaiya2013] and capacity-aware Grégoire (Eq. 5, Alg. 1; $m = 2$, work-conserving tie-break) [@gregoire2015] are specified in Supplementary Note 3. State-based recovery exit ends actuation once trailing 20-s incident-link speed $\\ge 0.50 v_{{\\mathrm{{ff}}}}$, occupancy $\\le 0.25$ and halted count $\\le 2$ persist for 15 consecutive seconds (660-s cap). Single-event CIs use 10,000 paired bootstrap resamples; movement-class analyses report marginal and simultaneous max-$|t|$ studentized CIs plus Holm–Bonferroni two-sided Wilcoxon $P$-values. All adaptive-trajectory CIs cluster strictly at the independent calibration history ($n = 6$ developmental $t_5$; $n = 20$ pre-registered $t_{{19}}$ plus exact two-sided Wilcoxon signed-rank tests). For the 40-city OpenStreetMap context audit (`trunk`, `primary`, `secondary`, `tertiary`; ramps excluded; $4 \\times 4$ km local $\\cos(\\mathrm{{lat}})$ projection, Liang–Barsky clipped), legally directed signal chains enforce `oneway` and roundabout travel tags (deflection $\\le 45^\\circ$), and redundant degree-2 non-junction vertices were collapsed prior to computing cluster-induced weakly connected components [@boeing2025].

## Data availability

Public empirical archives are available at USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`), City of Austin Open Data (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`: `f24b813b-f7ca-44fa-98e8-62efb35e72c5`, `5b2c39d8-2f51-4fc5-9478-a479b77f9a48`) and OpenStreetMap via Overpass API. Un-subsampled Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig5.csv`, `Source_Data_FigS1_osm40.csv`) and `Source_Data_Dictionary.csv` accompany this article.

## Code availability

Simulation workers, movement-level pressure controllers, causal endpoint and recovery-exit modules, pre-decision twin-branching scripts, unrounded NGSIM gate audits, directed OpenStreetMap simplification scripts, Lean 4 formal proofs (`formal_proofs/CascadeWaveTheorems.lean`), contract regression test suites and figure builders are archived in the project repository and will be deposited in a persistent public archive upon acceptance.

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
