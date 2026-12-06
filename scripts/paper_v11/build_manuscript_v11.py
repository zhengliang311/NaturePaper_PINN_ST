#!/usr/bin/env python3
"""Build Nature Cities v11.0 Manuscript Markdown (`paper/manuscript_v11_nature_cities.md`),
reading ALL dynamic v11 statistics directly from immutable server-side JSON summaries and
auto-renumbering all 55 citations strictly sequentially [1..55]."""

from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v11"))
import build_v11_bibliography_and_archive as bibmod  # noqa: E402
import verify_v11_scientific_integrity as vfy  # noqa: E402

EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
BIB_PATH = ROOT / "paper/v11_verified_bibliography.json"
OUT_MD = ROOT / "paper/manuscript_v11_nature_cities.md"


def load_json(p: pathlib.Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    b1 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")
    c2 = load_json(EV11 / "v11_c2_bcn_single_factor_demand.json")
    c1 = load_json(EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json")
    ng11 = load_json(EV11 / "v11_c3_ngsim_conservative_bounds.json")
    om11 = load_json(EV11 / "v11_c3_40city_topology_audit.json")

    pt_mc = ng11["peachtree"]["provable_mixed_assignment_bounds_common"]
    pt_mu = ng11["peachtree"]["provable_mixed_assignment_bounds_union"]

    p1 = c1["part1_phys_collect_summary"]["cities"]
    slc_s = p1["slc_700e_sb_osm"]["sensing_tier_comparison"]
    bcn_s = p1["barcelona_imd_1875"]["sensing_tier_comparison"]
    slc_loop_25 = slc_s["y_phys_25m"]["point_loop_only_no_nblk"]["test_auroc"]
    slc_full_25 = slc_s["y_phys_25m"]["full_link_plus_nblk"]["test_auroc"]
    slc_loop_s5 = slc_s["y_phys_25m_sust5s"]["point_loop_only_no_nblk"]["test_auroc"]
    slc_lpn_s5 = slc_s["y_phys_25m_sust5s"]["point_loop_plus_nblk"]["test_auroc"]
    slc_full_s5 = slc_s["y_phys_25m_sust5s"]["full_link_plus_nblk"]["test_auroc"]
    slc_loop_r50 = slc_s["y_recv_50"]["point_loop_only_no_nblk"]["test_auroc"]
    slc_full_r50 = slc_s["y_recv_50"]["full_link_plus_nblk"]["test_auroc"]
    bcn_loop_r50 = bcn_s["y_recv_50"]["point_loop_only_no_nblk"]["test_auroc"]
    bcn_lpn_r50 = bcn_s["y_recv_50"]["point_loop_plus_nblk"]["test_auroc"]
    bcn_full_r50 = bcn_s["y_recv_50"]["full_link_plus_nblk"]["test_auroc"]

    ba_b0 = {t["trigger"]: t for t in b1["slc_trigger_conditional_BA_decomp"]["b0_SA_WH_Dir_Causal"]["triggers"]}
    ba_ref = ba_b0["Delayed_ACI_Ref_1"]
    ba_cen = ba_b0["ActionCensored_ACI_1"]
    ba_pri = ba_b0["PriorCal_Prob_p_gt_q90"]
    ba_ph = ba_b0["PostHoc_EqualRate_Prob"]
    ba_fh0 = {t["trigger"]: t for t in b1["slc_trigger_conditional_BA_decomp"]["b0_FixedHold_Causal"]["triggers"]}
    ba_fh_ref = ba_fh0["Delayed_ACI_Ref_1"]
    ba_b20 = {t["trigger"]: t for t in b1["slc_trigger_conditional_BA_decomp"]["b20_SA_WH_Dir_Causal"]["triggers"]}
    ba20_alw = ba_b20["Always_Meter"]
    ba20_ref = ba_b20["Delayed_ACI_Ref_1"]

    sim_b0 = b1["slc_simultaneous_movement_class_stats"]["b0_SA_WH_Dir_Causal__Delayed_ACI_Ref_1"]
    sim_b20 = b1["slc_simultaneous_movement_class_stats"]["b20_SA_WH_Dir_Causal__Always_Meter"]
    n_b0_marg_neg = int(sim_b0["n_marginal_strictly_neg"])
    n_b0_sim_neg = int(sim_b0["n_simultaneous_strictly_neg"])
    n_b0_tot = int(sim_b0["n_classes"])
    n_b0_holm = int(sim_b0["n_holm_p_lt_005"])
    n_b20_sim_neg = int(sim_b20["n_simultaneous_strictly_neg"])
    n_b20_tot = int(sim_b20["n_classes"])
    n_b20_holm = int(sim_b20["n_holm_p_lt_005"])
    byp_cd = sim_b20["classes"]["bypass_diverted"]
    byp_sim_s = f"{byp_cd['simultaneous_max_t_ci95_vehh'][0]:+.2f} to {byp_cd['simultaneous_max_t_ci95_vehh'][1]:+.2f}"

    c2f0 = c2["factorial_decomposition"]["b0"]
    c2c = c2["cells"]
    def _c2p(cell: str, arm: str) -> str:
        return f"{c2c[cell]['arms'][arm]['pct_mean']:+.2f}%"

    bl0 = b1["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b0_0pct"]
    bl2 = b1["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b20_20pct"]

    p2 = c1["part2_live_continuous_shifts"]
    def _ls(st_k: str, arm_k: str) -> dict:
        return p2["strata"][st_k]["arms"][arm_k]

    slc0_alw, slc0_pri, slc0_cen, slc0_ipw, slc0_ora = (
        _ls("slc_b0", k) for k in ("Always_Meter", "PriorCal_Prob", "FullMondrian_Censored", "FullMondrian_IPW_Probe15", "Oracle_TrueLabel")
    )
    slc2_alw, slc2_cen, slc2_ipw, slc2_ora = (
        _ls("slc_b20", k) for k in ("Always_Meter", "FullMondrian_Censored", "FullMondrian_IPW_Probe15", "Oracle_TrueLabel")
    )
    bcn0_alw, bcn0_cen, bcn0_ipw = (
        _ls("bcn1875_b0", k) for k in ("Always_Meter", "FullMondrian_Censored", "FullMondrian_IPW_Probe15")
    )
    par0_alw, par0_cen, par0_ipw = (
        _ls("paris_b0", k) for k in ("Always_Meter", "FullMondrian_Censored", "FullMondrian_IPW_Probe15")
    )

    def _fci(ci: list[float], dec: int = 1) -> str:
        return f"{ci[0]:+.{dec}f} to {ci[1]:+.{dec}f}"

    def _cov(arm_d: dict, key: str) -> str:
        v = arm_d["conformal_set_metrics_vs_base_y"][key]
        return "NA" if v is None else f"{100*v:.1f}%"

    gt = om11["global_totals"]
    tot_primary = 1600 + 3100 + 720 + 1400 + 1400 + 320 + c2["total_runs"] + c1["part1_phys_collect_summary"]["total_runs"] + p2["total_shift_runs"]
    tot_col = 6 + 4 + c2["collisions_total"] + c1["part1_phys_collect_summary"]["collisions"] + p2["collisions_total"]

    md_template = f"""# Three coupled clocks govern urban arterial metering under disruption

## Abstract

Upstream signal metering during short street blockages is governed by three coupled clocks: how long a release wave takes to clear a link after reopening, how long sensors wait to verify spillback, and whether acting on an alert censors the counterfactual label needed for online recalibration. Combining two-front kinematic inequalities, multi-city empirical archives, microscopic simulations across Salt Lake City, Paris and Barcelona ({tot_primary:,} verified primary runs), and a 40-city OpenStreetMap spacing audit, we show that metering reduces full-demand system delay only when its trigger-conditional net benefit $B_A = p_A G_A - (1 - p_A) C_A$ is positive. Exact signed backpressure reverses large artifacts of truncated pressure rules, a controlled Barcelona factorial isolates demand from signal-protocol effects, and randomized inverse-probability-weighted probing counteracts single-step action censoring in static replays while exposing real probe costs and carryover under-coverage in live continuous two-sided adaptive shifts.

Localized street disruptions—stalled vehicles, double-parked deliveries, minor collisions and work-zone closures—can push urban networks from free flow into multi-junction congestion [@daganzo2007; @geroliminis2008; @helbing2001; @mahmassani2013]. Macroscopic fundamental diagrams link excess accumulation to throughput collapse [@geroliminis2008; @loder2019; @ambuhl2020], while contagion [@saberi2020], bottleneck trees [@duan2023], percolation [@zhang2019] and street topology [@boeing2019; @boeing2025; @louf2014] characterize city-wide spreading. Recent studies underscore the urban stakes: natural topographic fragmentation increases urban density but impedes transportation and city growth worldwide [@wang2024_nc], localized shocks cascade into inter-regional economic losses [@fang2026_nc], and modest routing-app nudges lower travel times in ten-city switchback trials [@arora2026_nc].

At the corridor scale where agencies time signals and place detectors, operational outcomes hinge on three coupled clocks. A physical clearance clock dictates whether an upstream release wave overtakes a growing queue tail before or after it reaches an upstream junction. An observational verification clock washes out brief events in coarse loop bins and delays label maturation by minutes to an hour after an alert is issued. Finally, a closed-loop censoring clock breaks naive online recalibration: whenever an upstream controller meters traffic after a positive alert, the unmitigated counterfactual label is unobserved, biasing negative-class coverage unless alerted episodes are partially probed.

Prior literatures examine these clocks largely separately. Kinematic wave theory [@lighthill1955; @richards1956; @newell1993; @taylor2017] establishes the post-clearance meeting condition [@taylor2017]; shockwave-profile and queue-estimation models by Liu et al. [@liu2009] and Wu & Liu [@wu2011] handle queues covering detectors and multi-junction spillback, while continuum junction models by Han et al. [@han2014] and Han & Gayah [@han2015] address phase offsets, spillback and multi-phase timing. Sensing work spans aerial trajectories [@barmpounakis2020; @fonod2025], controller logs [@smaglik2007; @ngsim2017] and coarser archives [@skabardonis2003; @knoop2008; @chung2012; @gou2025_traffident; @haghani2010; @samandar2023]. Control spans fixed timing [@papageorgiou2003], max-pressure [@varaiya2013], capacity-aware backpressure [@gregoire2015], perimeter feedback [@kouvelas2017; @geroliminis2013] and data-driven schemes [@wu2025_nc]. Conformal inference [@vovk2005; @angelopoulos2023; @gibbs2021; @geifman2017; @guo2017; @bao2025_cap; @elhalabi2026_preprint] and Horvitz–Thompson inverse-probability weighting (IPW) [@horvitz1952] were recently combined by Wang & Simeone [@wang2026_preprint] for capacity-constrained delayed or missing feedback; arterial metering adds action-induced counterfactual censoring where every holdout probe leaves a real queue unmitigated.

Here we couple all three clocks inside a stratified evidence hierarchy that keeps retrospective archives distinct from microscopic counterfactuals and live closed-loop shifts (Table 1). We integrate kinematic bounds, sub-second trajectories, signal logs, municipal incident records, exact movement-level pressure benchmarks, a single-factor Barcelona demand-by-protocol factorial, unified physical endpoint prediction across point-loop and full-link sensing tiers, continuous overlapping-feedback two-sided adaptive shifts with live IPW probing, and a 40-city OpenStreetMap spacing audit.

**Table 1 | Evidence hierarchy separating observational archives, static replays and live simulations.**

| Tier | Evidence source | Design & clock | Primary unit (sample size) | Key scope boundary |
| :--- | :--- | :--- | :--- | :--- |
| Observational | NGSIM Peachtree & Lankershim [@ngsim2017] | Sub-second 0.1-s trajectories | Lane-cycles ($n = 148, 246$) | Sub-link growth; no incidents |
| Observational | UDOT Signal 7181 [@samandar2023] | High-resolution event logs | Evening cycles ($n = 5,471$) | Routine flow; no control |
| Observational | California, Paris & Austin [@gou2025_traffident] | 5-min, 1-h & 15-min pairs | Pairs ($N = 67,249; 149; 50$) | Retrospective; Paris 1-h coarse |
| Fixed-event sim. | 3-city pressure & BCN factorial | 360-s closures in SUMO [@sumo2018] | Independent runs ($n = 2,720$) | Exogenous 0% / 20% bypass |
| Static replay | 3-city counterfactuals & IPW MC | 60-s forecast + offline switch | Runs ($n = 5,900$); 1,000 MC | Fixed events; no carryover |
| Live closed loop | 2-sided Mondrian shifts | 110-min continuous, 900-s gap | Shifts ($n = 1,152$; 5,760 events) | 6 traj./stratum; carryover shift |
| Geometric audit | 40-city OpenStreetMap cores | $4 \\times 4$ km arterial graphs | Cities ($n = 40$; 11,758 links) | Static spacing only; no flow |

## Results

### Physical release-wave clocks and sub-second queue growth

For a full downstream blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta$ starting from queue $x_0 \\ge 0$ below an upstream junction at distance $L > x_0$ (Fig. 1a), inflow $(q_{{\\mathrm{{in}}}}, k_{{\\mathrm{{in}}}})$ grows the tail at $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}})$. Reopening at $t_c = t_0 + \\Delta$ launches an upstream release wave ($w > s$) overtaking the tail at [@taylor2017]

$$x^* = \\frac{{w(x_0 + s\\Delta)}}{{w - s}}.$$

With reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, arrival occurs strictly after reopening with positive contact duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$ ($\\Psi = 1$ gives zero-duration grazing). Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, the average-service secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$ reflects repeated braking. When arrival flow scales with $\\gamma$ ($q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$) under a **closed** blockage ($q_{{\\mathrm{{res}}}} = 0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = a(v_f + w - \\gamma w)/(v_f + w - a\\gamma w)$ is **strictly decreasing** in $\\gamma$; a non-zero residual supply ($q_{{\\mathrm{{res}}}} > 0$) is required for a non-monotone counterexample (Supplementary Table S1 lists all 22 machine-checked algebraic lemmas alongside what they do not prove).

Sub-second trajectories [@ngsim2017] confirm post-green extension while separating crossing endpoints (Fig. 1b). On Peachtree Street (542 overlapping-time vehicle-length ambiguities; median span 0.37 m, max 7.59 m), global length scenarios yield 26–27 lane-cycles growing $\\ge 5$ m above red peaks (tie-break 27/148, 18.2%) and 16–18 growing $\\ge 10$ m (18/148, 12.2%; median $+14.8$ m at $+5.2$ s; max $+44.7$ m vs $+43.9$ m under maximum length). Exploiting monotonicity of rear-bumper queue connectivity provably encloses **all** mixed per-vehicle assignments: **$[{pt_mc['ge_5m_interval'][0]}, {pt_mc['ge_5m_interval'][1]}]$** ($\\ge 5$ m) and **$[{pt_mc['ge_10m_interval'][0]}, {pt_mc['ge_10m_interval'][1]}]$** ($\\ge 10$ m) across 147 common cycles (max $\\le {pt_mc['max_growth_ub_m']:.2f}$ m), and **$[{pt_mu['ge_5m_interval'][0]}, {pt_mu['ge_5m_interval'][1]}]$** and **$[{pt_mu['ge_10m_interval'][0]}, {pt_mu['ge_10m_interval'][1]}]$** across the 148-cycle union (Supplementary Table S6). At Peachtree Intersection 5 northbound, 100 red-phase moving frames belong to **25 distinct vehicles** (of 84). Peachtree records 0/148 upstream crossings; Lankershim Boulevard records **20/246 already crossed pre-red** and 16/246 post-resumption, but **0/246 strict first crossings**.

At UDOT Signal 7181 (May 2018; 5,471 weekday evening cycles, zero active preemptions) [@smaglik2007; @samandar2023], relational joining identifies two strict through lanes (plus one shared) northbound and three southbound. Of 464 advance-detector crossings (5-s occupancy $\\ge 0.60$), **202 (43.5%; 3.69% of cycles)** first arrive post-green (median $+19.0$ s, IQR 11.0–30.0 s; Fig. 1c). Exact capacities produce 0/5,471 routine wedge cycles ($\\Psi \\ge 1$); an auxiliary two-lane contrast drops to $+0.75$ pp ($P = 0.409$) under day-by-approach clustering. Under identical cell-transmission-admitted inflow (3.86% shared cap, May 21–31; Fig. 1d), 10-s stop-zone RMSE drops from 0.657 (4-h average) and 0.654 (108-s rolling, $-0.50\\%$) to 0.500 (point-queue, $-23.93\\%$), 0.459 (Newell link transmission, $-30.18\\%$) and 0.448 (Godunov cell transmission, $-31.78\\%$, $r = 0.634$) [@daganzo1994; @daganzo1995; @yperman2007; @gentile2010; @godunov1959; @nie2008]; because models use distinct native state-to-occupancy mappings, these gaps reflect combined dynamics and observation operators (Supplementary Note 4).

![Fig1](figures_v11/Fig1.pdf)
**Figure 1 | Two-front geometry, trajectory bounds and matched-inflow conservation.** **a**, Space–time reach ($L > x_0$, $q_{{\\mathrm{{res}}}} = 0$) and secant slope $\\bar{{w}}_{{\\mathrm{{sec}}}} < \\gamma w$ ($s/\\bar{{w}}_{{\\mathrm{{sec}}}}$ strictly decreasing in $\\gamma$). **b**, Peak Peachtree 0.1-s trace ($+44.7$ m, top) and 148-cycle growth histogram with global scenarios, provable mixed-assignment bounds and Lankershim crossings (bottom). **c**, UDOT Signal 7181 post-green share (top) and clustered sensitivity contrasts (bottom). **d**, Five-model matched-inflow 10-s stop-zone RMSE.

### Cross-city observational resolution and narrow-shadow reversal

Across five California freeway months (72,348 eligible incidents; 99.69% observable; 67,249 matched pairs) [@gou2025_traffident], upstream congestion rises 2.39–2.77-fold over matched comparisons (Fig. 2a–c), broad post-clearance shadow rises 1.69–1.99-fold, and unconditional wedge excess rises 1.87–4.67-fold (2.92-fold in November 2024), while conditional shares fluctuate (Fig. 2b).

Coarser city feeds reveal temporal aliasing and one sign reversal (Fig. 2c). In Paris 1-h records ($N = 149$ pairs, 62 day clusters), overall propagation rises from 24.16% to 38.26% (1.58-fold, McNemar $P = 0.0025$, day-clustered $+4.79$ to $+23.45$ pp) and broad shadow is neutral (20.13% vs 18.12%, $P = 0.74$). However, **narrow post-clearance shadow reverses sign**: **6.04% (9/149) versus 14.77% (22/149)** ($-8.72$ pp, CI $-15.48$ to $-1.46$, $P = 0.0192$), unresolved without sub-hourly data. In Austin 15-min Bluetooth data, excluding 187 incident-overlapped comparison windows leaves $N = 50$ clean pairs (18.0% vs 20.0%, $P = 1.0$).

![Fig2](figures_v11/Fig2.pdf)
**Figure 2 | Empirical phase diagram and cross-city matched contrasts.** **a**, Five-month California broad shadow rate across $\\Phi$ and $s/w$. **b**, Monthly unconditional wedge excess (left) and conditional shadow share (right). **c**, Matched rates across California (5 min), Paris (1 h, showing narrow-shadow reversal at 6.04% vs 14.77%, $-8.72$ pp) and Austin (15 min, $N = 50$).

### Loop thresholding, retrospective replay and delayed calibration

Virtual 6-m vehicle-body loops on NGSIM trajectories separate two errors of a fixed 25% occupancy rule (Fig. 3a). At 10-s bins, moving vehicles yield an **occupancy false-positive rate** of 10.7% (Peachtree) and 18.4% (Lankershim), whereas matched-duration false negatives remain near zero: 0.0% (0/76) vs 0.36% (1/274) at 10 s, 0.0% (0/30) vs 0.89% (1/112) at 30 s, and undefined (`0/0`) vs 0.0% (0/12) at 300 s. Against any physical arrival, widening bins from 0.1 s to 300 s pushes temporal-washout false negatives from 1.0% to 68.2% (Peachtree) and 0.6% to 46.7% (Lankershim).

In California's held-out November 2024 **retrospective catalog replay** (13,969 alerts at $t_0 + 10$ min; reused across modeling iterations), stopping-time maturation yields 13,940 labeled and 29 censored alerts (0.21%). Exact rank-swap sweeping across all $2^{{29}}$ completions (Fig. 3b; Supplementary Table S2) gives fixed-model gradient-boosted AUROC rising from 0.5954 (geometry/clock) and 0.6143 (pre-incident flow) to **0.7484 (0.7451–0.7495; ECE 0.0071 [@guo2017])** with live 5-min detectors and 0.7583 (0.7551–0.7595) adding catalog type, versus hindsight duration (0.7842) and severity (0.8516). Two-sided delayed Mondrian adaptive conformal inference ($\\gamma = 0.01$, clipped $[0.001, 0.999]$; median lag 20/60 min) [@vovk2005; @angelopoulos2023; @gibbs2021; @geifman2017] holds **89.99% marginal, 89.58% positive and 90.03% negative coverage** (0.0% empty; Fig. 3c), versus 1.2% (static) and 12.8% (adaptive) unstratified positive coverage. Abstaining with $\\{{0, 1\\}}$ on 56.95% of alerts lifts singleton $\\{{1\\}}$ precision (12.38% of alerts) to **26.69% PPV** (33.16%–20.92% for $\\alpha = 0.05$–$0.20$), roughly triple California's **8.95% base rate** (Fig. 3d, top; evaluated strictly within California).

![Fig3](figures_v11/Fig3.pdf)
**Figure 3 | Loop thresholding, retrospective replay, delayed calibration and same-domain benefit.** **a**, Physical 6-m loop occupancy false-positive rate versus washout false-negative rate (top) and UDOT matched-inflow correlation (bottom). **b**, California 10-min fixed-model AUROC with sharp bounds across $2^{{29}}$ completions. **c**, Daily coverage and abstention under delayed Mondrian inference ($\\gamma = 0.01$). **d**, California-only PPV frontier against California's 8.95% prevalence (top) and same-corridor Salt Lake City trigger-conditional benefit $B_A$ versus naive pool average showing a sign flip under 0%-bypass fixed hold (bottom).

### Movement-level pressure, Barcelona factorial and break-even precision

Across three OpenStreetMap corridors in SUMO [@sumo2018] (Fig. 4a)—Salt Lake City 700 East (402.0 m critical block, direct loop 1,396.5 veh h$^{{-1}}$), Paris Boulevard Saint-Germain (201.9 m critical block, adjacent blocks 86–140 m, direct 1-h loop 869.8 veh h$^{{-1}}$), and Barcelona Carrer de València (151.2 m)—we also evaluate Barcelona's synthetic peak (1,350 veh h$^{{-1}}$; downstream station 4047 $\\approx 1,357$) alongside an **official-IMD-derived demand scenario** of **1,874.9 veh h$^{{-1}}$** (two-lane core stations 4073 and 4063, weekday mean 26,784.5 $\\times K = 0.070$ applied to the four-lane corridor; Supplementary Note 3). Exact signed Varaiya (2013, Eq. 21) [@varaiya2013] and Grégoire et al. (2015, Eq. 5/Alg. 1) [@gregoire2015] correct major artifacts of positive-truncated approximations (Fig. 4b–c): Paris stays net-harmful ($+4.48\\%$ to $+19.11\\%$); Barcelona at 1,350 veh h$^{{-1}}$ hurts under Grégoire ($+9.59\\%$ to $+10.21\\%$), fails to confirm pre-registered wave-hold ($+0.74\\%$ to $+0.93\\%$), and shows post-hoc no-hold $-0.73\\%$ (CI $-1.20\\%$ to $-0.21\\%$ at 20% bypass); Salt Lake City **uninformed** signed Varaiya ($-8.78\\%$) and Grégoire ($-8.84\\%$, 70% wins) reverse $+46\\%$–$+55\\%$ truncated inflation and beat local incident-aware phase disabling ($+36.81\\%$ / $+35.83\\%$). Under 0%-bypass directional phasing ($\\le 86$ s; Fig. 4c), calibrated directional soft hold ($-23.9\\%$, $-45.9$ veh-h, CI $-117.9$ to $+26.4$) and fixed hold ($-28.8\\%$, $-55.3$ veh-h, CI $-121.7$ to $+12.0$) lower point means with 20-seed CIs spanning zero.

Our **controlled single-factor Barcelona $2 \\times 2$ demand $\\times$ protocol factorial** (800 fresh paired runs, seeds 9001–9020, zero collisions; Fig. 5e; Supplementary Table S4) shows that prior cross-protocol swings (including $+29.08\\%$ / $+29.90\\%$ for no-hold launched at $t_0 + 30$ s, median exit lag $+82$ s) reflect **both** demand and controller protocol. Holding the original protocol fixed (`68/12` s minor-feeder split, 30-s lag, fixed clearance exit; 0% bypass), raising demand from 1,350 to 1,874.9 veh h$^{{-1}}$ increases delay change from {_c2p('d1350_P_old_b0','NoHold')} to {_c2p('d1875_P_old_b0','NoHold')} ($+{c2f0['NoHold']['pure_demand_under_P_old_vehh']:.2f}$ veh-h), **{_c2p('d1350_P_old_b0','FixedHold')} to {_c2p('d1875_P_old_b0','FixedHold')} ($+{c2f0['FixedHold']['pure_demand_under_P_old_vehh']:.2f}$ veh-h)**, **{_c2p('d1350_P_old_b0','SA_WH')} to {_c2p('d1875_P_old_b0','SA_WH')} ($+{c2f0['SA_WH']['pure_demand_under_P_old_vehh']:.2f}$ veh-h)**, and {_c2p('d1350_P_old_b0','Gregoire_Exact')} to {_c2p('d1875_P_old_b0','Gregoire_Exact')} ($+{c2f0['Gregoire_Exact']['pure_demand_under_P_old_vehh']:.2f}$ veh-h). Holding demand at 1,874.9 veh h$^{{-1}}$ and switching to the newer uniform-split (`52/28` s, baseline $+9.97$ veh-h), $t_0 + 70$ s state-recovery-exit protocol swings fixed hold by **{c2f0['FixedHold']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** ({_c2p('d1875_P_new_b0','FixedHold')}) and soft hold by **{c2f0['SA_WH']['pure_protocol_under_d1875_vehh']:+.2f} veh-h** ({_c2p('d1875_P_new_b0','SA_WH')}, hitting the 660-s cap on 20/20 seeds; no-hold {_c2p('d1875_P_new_b0','NoHold')}, median exit lag $+176$ s).

Four-quadrant bootstrap audits of Salt Lake City matched-policy $\\mathrm{{PPV}}^*$ across all 40 cells (960 runs; Supplementary Table S5) expose severe sensitivity to negative regimes and tuning. Against incident-free false alarms ($\\Delta = 0$ s), frozen fixed hold requires **8.95%** ($Q_{{++}} = 1.00$, conditional 95% interval 4.91–26.87%; 13.05% no diversion) at 20% bypass and **15.70%** ($Q_{{++}} = 0.94$) at 0%; directional soft hold at 0% requires **13.06%** (calibrated) or **24.13%** (frozen), whereas frozen symmetric soft hold never breaks even ($G_{{\\mathrm{{TP}}}} = -36.57$ veh-h, $Q_{{-+}} = 0.83$). Across short physically imposed blockages ($\\Delta = 120, 180$ s), $\\mathrm{{PPV}}^*$ drops to **0.0%–6.72%** for fixed hold, directional soft hold and calibrated symmetric soft hold, **but rises to 80.34%** ($G_{{\\mathrm{{TP}}}} = +5.74$, $C_{{\\mathrm{{FP}}}} = +23.45$ veh-h; $Q_{{++}} = 0.49$) for frozen symmetric soft hold at 20% bypass (180 s). Critically, pool-average $\\mathrm{{PPV}}^*$ can flip **sign** under selection heterogeneity (Theorem 22): under 0%-bypass fixed hold on Salt Lake City's 200 test blockages (pool $\\mathrm{{PPV}}^* = 58.8\\%$), reference adaptive $\\{{1\\}}$ achieves $p_A = 74.4\\%$—so pool averages predict a **naive gain of {ba_fh_ref['B_naive_pool_per_acted_vehh']:+.2f} veh-h/acted**—yet exact trigger-conditional benefit is **$B_A = {ba_fh_ref['B_A_saved_per_acted_vehh']:+.2f}$ veh-h** (gap **{ba_fh_ref['selection_gap_per_acted_vehh']:+.2f}**; $G_A = {ba_fh_ref['G_A_saved_vehh']:+.2f}$, $C_A = {ba_fh_ref['C_A_added_vehh']:+.2f}$). Under 0%-bypass directional soft hold, reference $\\{{1\\}}$ matches pool expectation ($B_A = {ba_ref['B_A_saved_per_acted_vehh']:+.2f}$ vs {ba_ref['B_naive_pool_per_acted_vehh']:+.2f}), whereas action-censored $\\{{1\\}}$ suffers a **{ba_cen['selection_gap_per_acted_vehh']:+.2f} veh-h** gap ($B_A = {ba_cen['B_A_saved_per_acted_vehh']:+.2f}$ vs {ba_cen['B_naive_pool_per_acted_vehh']:+.2f}; Fig. 3d, bottom; Supplementary Table S8).

![Fig4](figures_v11/Fig4.pdf)
**Figure 4 | Three-city corridors, exact movement-level pressure baselines and simultaneous equity.** **a**, Corridor layouts and peak occupancy (critical blocks: Salt Lake City 402.0 m, Paris 201.9 m [adjacent 86–140 m], Barcelona 151.2 m). **b**, Exact signed Varaiya (Eq. 21) and Grégoire (Alg. 1) benchmarks versus upstream metering (360-s closure, 95% CI; asterisk, post-hoc Barcelona 1,350 no-hold). **c**, Salt Lake City 0%-bypass exact benchmarks and directional phasing ($\\le 86$ s). **d**, Movement-class delay changes ($N = 200$ Salt Lake City blockages) with marginal (thick) and simultaneous max-$|t|$ studentized (thin) 95% CIs.

### Unified physical endpoints, point-loop sensing and live adaptive shifts

Because earlier per-city occupancy thresholds differ across corridors (0.65 Salt Lake City, 0.45 Paris, exploratory training 70th percentile 0.9737 Barcelona—introduced after 0.55 produced an all-positive nominal test slice), we tested an **identical physical upstream-contact endpoint** (stopped rear bumper $\\le 25$ m from the upstream junction entry edge, plus 5-s sustained contact and 25-m entry occupancy $\\ge 50\\%$) across **four 60-s sensing tiers** (720 runs, zero collisions; Fig. 5a; Supplementary Table S7). On **Salt Lake City** (402.0 m), 1-s contact occurs in 72.5% of test blockages (36.3% sustained 5-s; 16.3% entry occupancy $\\ge 50\\%$; Spearman $r = 0.686$ with peak density, $P = 9.3 \\times 10^{{-35}}$). Realistic 6-m inductive loops alone achieve **{slc_loop_25:.4f}** (1-s), **{slc_loop_s5:.4f}** (5-s sustained) and **{slc_loop_r50:.4f}** (entry $\\ge 50\\%$) AUROC versus **{slc_full_25:.4f}**, **{slc_full_s5:.4f}** and **{slc_full_r50:.4f}** for full-link sensing plus blocked-lane counts; adding lane counts lifts 6-m loops to **{slc_lpn_s5:.4f}** on sustained contact (within 0.033 of full-link). On **Barcelona** (1,874.9 veh h$^{{-1}}$), physical contact is nearly saturated (98.8% test positive; **99.58% agreement** with $\\rho_{{\\mathrm{{crit}}}} \\ge 0.65$), yielding loop-plus-lane AUROC **{bcn_lpn_r50:.4f}** vs full-link **{bcn_full_r50:.4f}** on entry $\\ge 50\\%$ (loop-only {bcn_loop_r50:.4f}). On **Paris**, routine red-phase stops place a vehicle within 25 m on **100.0% (240/240)** of runs ($r = 0.112, P = 0.083$), rendering an unadjusted 25-m threshold degenerate.

In our static counterfactual replay on **Salt Lake City** ($N = 200$ 1–3-lane blockages, 30.0% prevalence at $\\rho_{{\\mathrm{{crit}}}} \\ge 0.65$, 60-s logistic AUROC **0.9057**), reference delayed Mondrian inference ($\\gamma = 0.02$, clipped $[0, 1]$) holds **90.5% marginal / 86.7% positive / 92.1% negative coverage** (90.0% in $+15\\%$ surge vs 83.3% static; PPV 74.4%), whereas action censoring drops negative coverage to **81.4%** (action rate 33.5%). Across 1,000 Monte Carlo probe draws on this fixed 200-event stream (Fig. 5b; Supplementary Table S10), unweighted probing ($w = 1$) stalls at **83.3%** negative coverage ($q = 20\\%$), while **Horvitz–Thompson IPW ($w = 1/q$) reaches 90.0% at $q = 15\\%$** (**5th–95th Monte Carlo trajectory band 82.1%–95.7%**, not a population CI). Because probed alerts stay un-metered, a **22.2% alert rate** yields an **18.8% actual actuation rate** (~6.6 probes), improving 0%-bypass directional soft hold from $-6.32$ to $-7.41$ veh-h while 20% bypass forgoes savings ($-19.45 \\to -13.51$). At 0% bypass (Fig. 5d), reference $\\{{1\\}}$ saves **{ba_ref['per_event_delta_vehh']:+.2f} veh-h ({ba_ref['per_event_pct']:+.2f}%, CI {_fci(ba_ref['per_event_delta_ci95'], 2)})**—versus **{ba_pri['per_event_delta_vehh']:+.2f}** for an a priori calibration-frozen threshold and **{ba_ph['per_event_delta_vehh']:+.2f}** for a post-hoc equal-rate diagnostic—with all 5/5 class means negative ({n_b0_marg_neg}/{n_b0_tot} marginal, **{n_b0_sim_neg}/{n_b0_tot} simultaneous max-$|t|$ 95% CIs** strictly negative; {n_b0_holm}/{n_b0_tot} Holm $P < 0.05$; Fig. 4d; Supplementary Table S9). At 20% bypass, broad actuation saves **{ba20_alw['per_event_delta_vehh']:+.2f} veh-h ({ba20_alw['per_event_pct']:+.2f}%)** ({n_b20_sim_neg}/{n_b20_tot} simultaneous CIs strictly negative; {n_b20_holm}/{n_b20_tot} Holm $P < 0.05$; diverted CI {byp_sim_s} veh-h) vs **{ba20_ref['per_event_delta_vehh']:+.2f}** for $\\{{1\\}}$.

In static transfer replays (2,800 runs, zero collisions), **Paris** (0.8273 AUROC at $\\rho_{{\\mathrm{{crit}}}} \\ge 0.45$) shows delay increases under all metering ($+0.53\\%$ to $+3.43\\%$; Grégoire $-0.39\\%$ to $-0.42\\%$), with $\\{{1\\}}$ halving harm ($+3.49 \\to +1.57$ veh-h). **Barcelona** (0.7359 AUROC on exploratory $\\rho_{{\\mathrm{{crit}}}} \\ge 0.9737$) spans **heterogeneous 2–4-lane blockages** ($N = 100$: **18 two-lane, 41 three-lane, 41 four-lane**; Fig. 5f; Supplementary Table S11). Pooled soft-hold gains ($-6.39\\%$ at 0%, $-2.92\\%$ at 20%) concentrate in partial closures—**{bl0['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (2L) and **{bl0['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (3L) at 0% ({bl2['2L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% / {bl2['3L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}% at 20%)—whereas full **4-lane closures** drop to **{bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (CI {_fci(bl0['4L_of_4']['policies']['SA_WH_Causal']['pct_ci95'])}) and **{bl2['4L_of_4']['policies']['SA_WH_Causal']['pct_mean']:+.2f}%** (CI {_fci(bl2['4L_of_4']['policies']['SA_WH_Causal']['pct_ci95'])}), hitting the 660-s cap on 37–46% of runs while no-hold harms every stratum ($+7.29\\%$ to $+12.99\\%$).

To test **exact two-sided full Mondrian adaptive inference and live in-the-loop IPW probing** under continuous carryover (superseding our earlier one-sided 40-shift audit; Supplementary Note 7), we ran **{p2['total_shift_runs']:,} continuous 110-min shifts ({p2['total_live_blockage_decisions']:,} live blockage decisions; zero teleports, zero collisions, zero safety violations; Fig. 5c; Supplementary Table S12)**. Six un-sliced chronological trajectories per stratum linked eight shifts (four nominal + four $+15\\%$ surge; five blockages/shift spaced 900 s apart against a 1,200-s negative-maturity horizon, so un-matured negative labels remain pending across adjacent decision clocks), acting strictly iff $\\hat{{C}}_i = \\{{1\\}}$ (0.0% empty-set triggers; $\\gamma = 0.04$, clipped $[0.001, 0.999]$). Carryover sharply elevates spillback prevalence, exposing two practical limits: (1) On **Salt Lake City** (0% / 20% bypass; 1-s contact $\\le 25$ m prevalence **82.9% / 74.6%**), scarce calibration negatives ($n_0 = 17$, initial $q_0 = 0.988$) keep two-sided Mondrian conservative (actual act {100*slc0_ipw['actual_action_rate']:.1f}% / {100*slc2_ipw['actual_action_rate']:.1f}%; neg. cov. **{_cov(slc0_ipw,'neg_cov_all')}** / **{_cov(slc2_ipw,'neg_cov_all')}**), saving only **{slc0_cen['shift_all_48']['pct_mean']:+.2f}%** (censored) and **{slc0_ipw['shift_all_48']['pct_mean']:+.2f}%** (live IPW, 5 probes) at 0% and **{slc2_cen['shift_all_48']['pct_mean']:+.2f}%** / **{slc2_ipw['shift_all_48']['pct_mean']:+.2f}%** at 20%, whereas broad actuation (always-meter) slashes shift delay by **{slc0_alw['shift_all_48']['pct_mean']:+.2f}%** ({slc0_alw['shift_all_48']['diff_mean']:+.1f} veh-h/shift, 5/6 trajectories; oracle {slc0_ora['shift_all_48']['pct_mean']:+.2f}%) and **{slc2_alw['shift_all_48']['pct_mean']:+.2f}%** (6/6 trajectories; oracle {slc2_ora['shift_all_48']['pct_mean']:+.2f}%). (2) On **Barcelona** 0% bypass (**100.0%** prevalence, zero negatives), always-meter saves **{bcn0_alw['shift_all_48']['pct_mean']:+.2f}%** ({bcn0_alw['shift_all_48']['diff_mean']:+.1f} veh-h/shift, 6/6 trajectories), censored saves **{bcn0_cen['shift_all_48']['pct_mean']:+.2f}%**, and live 15% IPW forfeits 1.61 pp to **real physical probe cost** ({bcn0_ipw['n_probed_live']} unmitigated probes $\\to$ **{bcn0_ipw['shift_all_48']['pct_mean']:+.2f}%**). (3) On **Paris** 0% bypass ($\\rho_{{\\mathrm{{crit}}}} \\ge 0.45$, prevalence **82.5%**), every arm worsens delay ({par0_alw['shift_all_48']['pct_mean']:+.2f}% always, {par0_cen['shift_all_48']['pct_mean']:+.2f}% censored, {par0_ipw['shift_all_48']['pct_mean']:+.2f}% IPW with 30 probes) and carryover shift depresses finite-horizon negative coverage to **{_cov(par0_cen,'neg_cov_all')}** (censored) and **{_cov(par0_ipw,'neg_cov_all')}** (IPW).

![Fig5](figures_v11/Fig5.pdf)
**Figure 5 | Unified physical endpoints, probing frontier, live two-sided shifts and Barcelona factorial.** **a**, 60-s test AUROC across physical endpoints and four sensing tiers (720 runs). **b**, Static replay IPW ($w=1/q$) versus unweighted ($w=1$) probing frontier (1,000 Monte Carlo draws; 5th–95th MC band). **c**, Live continuous two-sided full Mondrian shifts (1,152 runs, 5,760 blockages). **d**, Salt Lake City 200-blockage replay comparing a priori calibrated and post-hoc equal-rate thresholds with exact Grégoire backpressure. **e**, Controlled single-factor Barcelona $2 \\times 2$ demand $\\times$ protocol factorial (800 runs, 0% bypass). **f**, Barcelona 1,874.9 veh h$^{{-1}}$ blockages by blocked-lane count (18 / 41 / 41).

### Evaluated corridor scenarios and 40-city arterial spacing

Table 2 organizes simulated findings strictly by **evaluated corridor scenario** without extrapolating discrete regime laws across unsimulated cities.

**Table 2 | Summary of evaluated corridor scenarios (no cross-city extrapolation).**

| Corridor scenario (critical $L$) | Demand source & rate | Best-performing control | Trigger from $B_A$ | Unfavorable / null finding |
| :--- | :--- | :--- | :--- | :--- |
| Paris Bd St-Germain (201.9 m; adj. 86–140 m) | Direct 1-h loop (870 veh h$^{{-1}}$) | Keep fixed timing | Do not meter | All metering $+0.5$–$+4.5\\%$; neg. cov. 40.5–42.9% live |
| Barcelona synthetic peak (151.2 m) | Synthetic 1,350 veh h$^{{-1}}$ (`4047` $\\approx 1,357$) | Post-hoc no-hold $-0.73\\%$ | Protocol-sensitive | Wave-hold unconfirmed ($+0.7$–$+0.9\\%$) |
| Barcelona IMD-derived (151.2 m) | `IMD` $\\times 0.070$ (1,875 veh h$^{{-1}}$) | Soft hold $-10.2\\%$ (2L), $-8.8\\%$ (3L) | Broad when $C_A \\le 0$ | 4L spans zero ($-2.9\\%$, $-0.6\\%$); cap 37–46% |
| Salt Lake City 0% byp. (402.0 m) | Direct loop (1,397 veh h$^{{-1}}$) | Dir. soft hold ($-7.8\\%$ replay; $-43.8\\%$ dense) | Selective at 30% prev.; broad at 83% | Fixed hold $B_A$ sign flip ($-29.5$ veh-h/act) |
| Salt Lake City 20% byp. (402.0 m) | Direct loop (1,397 veh h$^{{-1}}$) | Dir. soft hold ($-22.6\\%$ replay; $-31.2\\%$ dense) | Broad actuation | Sym. frozen soft hold 180 s $\\mathrm{{PPV}}^* = 80.34\\%$ |

Across $4.0 \\times 4.0$ km cores of 40 global cities on six continents (local $\\cos(\\mathrm{{lat}})$ projection, motorway and link-ramp tags excluded, 40–1,500 m truncation; Fig. 6; Supplementary Table S13), Liang–Barsky clipping executes **{gt['raw_endpoint_clip_operations']:,} endpoint clip operations** on **{gt['unique_clipped_arterial_segments']:,} unique arterial edge segments**. Splitting 25-m spatial clusters produces **{gt['extra_components_path40_adapted']:,} additional disconnected components** under our 40-m full-graph shortest-path adaptation versus **{gt['extra_components_boeing_induced_wcc']:,} additional disconnected components** under Boeing's exact cluster-induced subgraph weakly connected components rule [@boeing2025]; neither topological count confirms physical overpasses. City-level median spacing shifts markedly across definitions: all crossings ($L_{{\\mathrm{{all}}}}$, 12,826 links; median 141.9 m; 4/40 $\\ge 260$ m), unbranched signals ($L_{{\\mathrm{{sig}}}}$, 8,613 links, 39/40; 144.4 m), **directed straight-through signals** continuing across unsignalized junctions at deflection $\\le 45^\\circ$ ($L_{{\\mathrm{{sig,thru}}}}$, **{gt['sig_thru_total_blocks_pooled']:,} links, {gt['sig_thru_cities_with_blocks']}/40 cities**, city median **{gt['sig_thru_city_median_of_medians_m']:.1f} m**, pooled **{gt['sig_thru_pooled_median_m']:.1f} m**; {gt['sig_thru_city_counts_lt140_140to260_ge260'][0]} / {gt['sig_thru_city_counts_lt140_140to260_ge260'][1]} / {gt['sig_thru_city_counts_lt140_140to260_ge260'][2]} in `<140 / 140–260 / ≥260 m`), and major crossings ($L_{{\\mathrm{{major}}}}$, 5,856 links; 249.1 m; 20/40 $\\ge 260$ m; Johannesburg 1,022.2 m outlier noted). Anchors ($L_{{\\mathrm{{all}}}} / L_{{\\mathrm{{sig,thru}}}} / L_{{\\mathrm{{major}}}}$): Paris 107.2 / 114.3 / 181.9 m, Barcelona 108.2 / 129.3 / 185.6 m, Salt Lake City 219.5 / 237.1 / 473.2 m.

![Fig6](figures_v11/Fig6.pdf)
**Figure 6 | Global 40-city OpenStreetMap arterial spacing sensitivity.** **a**, Forty $4 \\times 4$ km clipped cores ({gt['unique_clipped_arterial_segments']:,} unique clipped segments) colored by descriptive $L_{{\\mathrm{{major}}}}$ bins. **b**, Quad-scale comparison ($L_{{\\mathrm{{all}}}}$, unbranched $L_{{\\mathrm{{sig}}}}$, directed $L_{{\\mathrm{{sig,thru}}}}$ and $L_{{\\mathrm{{major}}}}$) for 20 representative cities (excl. Johannesburg, 1,022.2 m). **c**, Equal-city regional shares in descriptive city-median spacing bins across six continents.

## Discussion

Coupling clearance lag, verification lag and action-induced label censoring establishes three conclusions grounded strictly in our evaluated evidence. First, **controller fidelity and protocol settings can outweigh city labels**. Exact signed max-pressure shifts uninformed Salt Lake City delay from $+46\\%$–$+55\\%$ to $-8.8\\%$, whereas locally disabling only the blocked phase traps queues ($+36\\%$–$+37\\%$). Our 800-run single-factor Barcelona factorial likewise demonstrates large interacting pure demand ($+38.9$ to $+39.3$ veh-h) and signal-protocol ($-50.8$ to $-69.6$ veh-h) effects; cross-protocol differences cannot be attributed to demand alone.

Second, **trigger-conditional net benefit $B_A = p_A G_A - (1 - p_A) C_A$ determines whether to abstain, meter broadly or leave signals fixed**. Pool-average $\\mathrm{{PPV}}^*$ misses both extreme short-incident downside (**80.34%** for frozen symmetric soft hold at 180 s) and selection heterogeneity—even inverting the predicted sign of Salt Lake City 0%-bypass fixed hold ($+5.31$ naive vs $-29.54$ veh-h actual). Where every arm increases delay (Paris), keep fixed timing. Where isolated events carry lower prevalence (30%) and non-propagating harm without bypass (Salt Lake City 0% replay), selective $\\{{1\\}}$ minimizes downside ($-7.82\\%$). Where parallel diversion, partial-lane residual capacity or dense overlapping carryover drives high prevalence and negative $C_A$ (Salt Lake City 20% replay; Barcelona 2–3-lane closures; dense overlapping 110-min Salt Lake City shifts at 75–83% prevalence), broad headroom-gated actuation decisively outperforms conservative abstention ($-22.6\\%$ to $-43.8\\%$ vs $-1.3\\%$ to $-8.2\\%$).

Third, **closing the feedback loop requires balancing probing costs, calibration sample sizes and distribution shift**. Horvitz–Thompson IPW ($w = 1/q$) restores unbiased single-step expectation under action censoring [@horvitz1952; @wang2026_preprint], recovering 90.0% mean negative coverage at $q = 15\\%$ in static Salt Lake City replays. Unlike passive missing-label problems, however, live holdout probes incur real physical congestion cost (forfeiting 1.61 pp across 27 probes on saturated Barcelona shifts), small negative calibration pools ($n_0 = 17$) freeze adaptive triggers into extreme conservatism, and severe carryover distribution shift depresses finite-horizon Paris negative coverage (40.5% censored, 42.9% IPW). Meanwhile, conventional 6-m inductive loops paired with blocked-lane counts recover most of full-link 60-s discrimination on sustained Salt Lake City spillback ({slc_lpn_s5:.4f} vs {slc_full_s5:.4f} AUROC), though unadjusted 25-m stop thresholds saturate on compact grids.

**Scope and limitations.** (1) Large-scale cross-link post-clearance arrival is evidenced on California 5-min freeways, while arterial archives document sub-link growth (NGSIM), advance-detector lags (UDOT), an unresolved Paris 1-h narrow-shadow reversal ($-8.72$ pp) and a small clean Austin sample ($N = 50$). (2) Closed-loop tests remain microscopic simulations of three corridors ({tot_primary:,} verified primary runs: zero teleports, zero safety violations, **{tot_col} collision warnings**—6 in the 1,600-run suite, 4 in the 2,600-run Salt Lake City suite, and 0 across all continuous shifts, Paris/Barcelona transfers and new runs—plus 1,000 demoted auxiliary runs), not a municipal field signal trial. (3) Barcelona's 1,874.9 veh h$^{{-1}}$ demand derives from weekday two-lane loop counts via an assumed $K = 0.070$; diversion is exogenous (0% or 20%) without dynamic route-choice equilibrium; and centralized model-predictive or reinforcement-learning controllers are not tested. (4) Single-step IPW unbiasedness does not guarantee finite-sample clipped trajectory coverage, and the 40-city OpenStreetMap audit measures static street spacing rather than congestion, emissions, transit performance or capital investment returns.

## Methods

### Two-front kinematic bounds and formal verification
Under a triangular fundamental diagram (free-flow speed $v_f$, backward wave speed $w > 0$, jam density $k_b$, capacity $q_{{\\mathrm{{cap}}}} = w(k_b - k_c)$), a complete blockage ($q_{{\\mathrm{{res}}}} = 0$) of duration $\\Delta = t_c - t_0$ from initial standing queue $x_0 \\ge 0$ strictly below $L$ gives queue-growth speed $s = q_{{\\mathrm{{in}}}}/(k_b - k_{{\\mathrm{{in}}}}) < w$, meeting point $x^* = w(x_0 + s\\Delta)/(w - s)$ [@taylor2017], reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$. Strictly post-reopening contact holds with duration $\\tau_{{\\mathrm{{obs}}}} = (L/s)(\\Psi - 1) > 0$ iff $\\Phi < 1$ and $\\Psi > 1$. Across an intervening signal with green ratio $\\gamma \\in (0, 1)$, $\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$; for $q_{{\\mathrm{{in}}}} = a \\gamma q_{{\\mathrm{{cap}}}}$ ($a \\in (0,1)$, $q_{{\\mathrm{{res}}}}=0$), $s/\\bar{{w}}_{{\\mathrm{{sec}}}}(\\gamma) = a(v_f + w - \\gamma w)/(v_f + w - a\\gamma w)$ is strictly decreasing in $\\gamma$. Twenty-two finite-dimensional algebraic and conservation lemmas compile cleanly in Lean 4 with zero proof placeholders, zero warnings and zero custom axioms (Supplementary Table S1).

### Empirical archive preparation and monotonicity bounds
**NGSIM trajectories.** Raw 0.1-s vehicle trajectories [@ngsim2017] (873,887 Peachtree rows; 1,607,319 Lankershim rows) were split by 15-min session baselines (1,659 identifier collisions resolved), with intra-intersection trajectories bridged across adjacent links and Peachtree states aligned to official FHWA signal logs. For Peachtree's 542 overlapping-time vehicle-length ambiguities, we report global minimum/tie-break/maximum scenarios plus provable mixed-assignment bounds $[q_{{\\mathrm{{post}}}}(v_{{\\min}}) - q_{{\\mathrm{{pre}}}}(v_{{\\max}}),\\; q_{{\\mathrm{{post}}}}(v_{{\\max}}) - q_{{\\mathrm{{pre}}}}(v_{{\\min}})]$ derived from monotonicity of the 15-m rear-to-front queue connectivity operator ($d_{{f,i+1}} - (d_{{f,i}} + L_i) \\le 15$ m). Virtual 6-m inductive loops evaluated physical vehicle-body occupancy at a 25% threshold across 0.1–300 s bins, leaving empty-denominator false-negative rates undefined (`NA`).

**UDOT Signal 7181.** May 2018 high-resolution logs [@smaglik2007; @samandar2023] were joined relationally to the vendor configuration workbook (northbound Phase 2: channels 19–20 strict through, 21 shared through-right; southbound Phase 6: channels 32–34 strict through; 5,471 weekday evening cycles, zero active preemptions). Advance-detector crossings used a causal 5-s trailing occupancy threshold $\\ge 0.60$ with day and day-by-approach clustered permutation tests. Five conservation models ($v_f = 17.88$ m s$^{{-1}}$, $w = 4.5$ m s$^{{-1}}$, $k_{{\\mathrm{{jam}}}} = 1/7.0$ veh m$^{{-1}}$, $\\Delta x_{{\\mathrm{{eff}}}} = 28.96/29.72$ m, CFL $\\le 0.618$) received identical cell-transmission-admitted inflow (3.864% shared excess, mass error $\\le 3.7 \\times 10^{{-10}}$), mapping native model states onto 10-s stop-zone occupancy proxies (Supplementary Note 4).

**Municipal archives.** California 5-min TraffiDent records [@gou2025_traffident] covered May/October 2023 and May/October/November 2024 (72,348 eligible incidents, 67,249 matched pairs; 150 long-incident false negatives rescued). Hourly Paris records (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`) used strictly past 45-day baselines ($N = 149$ pairs, 62 day clusters; exact two-sided McNemar test and day-clustered bootstrap). Austin 15-min records (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`) excluded 187 incident-overlapped comparison windows ($N = 50$ pairs). Official December 2024 Barcelona weekday gauging archives (`opendata-ajuntament.barcelona.cat`: resources `f24b813b` and `5b2c39d8`) supplied core stations 4073 (27,013 veh day$^{{-1}}$) and 4063 (26,556 veh day$^{{-1}}$; mean 26,784.5 $\\times K = 0.070 = 1,874.9$ veh h$^{{-1}}$) and downstream station 4047 (19,388 $\\times 0.070 = 1,357.2$ veh h$^{{-1}}$).

### Sharp missing-label bounds and adaptive conformal variants
For California's November 2024 retrospective replay ($n = 13,969$ alerts at $t_0 + 10$ min; $M = 29$ censored), pairwise rank-swap extremality computes exact minimum and maximum fixed-model AUROC over all $2^M$ completions via $M + 1$ sorted sweeps in $O((N+M)\\log(N+M))$ time (Supplementary Table S2). Two-sided delayed Mondrian adaptive conformal inference maintains class-conditional miscoverage levels $\\alpha_{{t, y}}$ ($y \\in \\{{0, 1\\}}$), dequeued chronologically once maturation satisfies $t_{{\\mathrm{{avail}}}} \\le t_{{\\mathrm{{issue}}}}$: $\\alpha_{{t+1, y}} = \\mathrm{{clip}}(\\alpha_{{t, y}} + \\gamma w_i (\\alpha - \\mathbf{{1}}[y \\notin \\hat{{C}}(x_i)]),\\, \\alpha_{{\\min}},\\, \\alpha_{{\\max}})$. Clipping ranges are $[0.001, 0.999]$ for California ($\\gamma = 0.01$) and live shifts ($\\gamma = 0.04$), $[0, 1]$ for static replays ($\\gamma = 0.02$), and $[0.005, 0.50]$ for the prior one-sided 40-shift audit (Supplementary Table S3). Conformal quantile evaluation computes rank $\\lceil (n_y + 1)(1 - \\alpha_{{t,y}}) \\rceil$, clamped to $[1, n_y]$. Actuation triggers strictly when $\\hat{{C}}_i = \\{{1\\}}$ (never on $\\emptyset$). Under randomized holdout probing ($q$), probed $\\{{1\\}}$ alerts remain un-metered to observe $Y(0)$ and update with weight $w_i = 1/q$ [@horvitz1952] versus unweighted $w_i = 1$.

### Microscopic simulation, exact pressure rules and statistical inference
All {tot_primary:,} primary SUMO [@sumo2018] simulations enforced bit-identical decoupled departure schedules across paired arms and passed full-vehicle reconciliation under strict duplicate-rejecting key checks (zero silent overwrites; Supplementary Note 8). Full-demand excess travel time per vehicle over horizon $H$ is

$$d_i^+ = \\max\\!\\left(0,\\; \\min(t_{{\\mathrm{{arr}}, i}}, H) - t_{{\\mathrm{{dep}}, i}} - \\min\\!\\left(T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}},\\, H - t_{{\\mathrm{{dep}}, i}}\\right)\\right),$$

including unentered waiting time up to $H$ against non-diverted free-flow references $T_{{\\mathrm{{free}}, i}}^{{\\mathrm{{base}}}}$. Exact Varaiya (2013, Eq. 21) [@varaiya2013] sums $c_{{\\mathrm{{eff}}}}(l, m)[x(l, m) - \\sum_p r(m, p) x(m, p)]$ without zero clipping; exact Grégoire et al. (2015, Eq. 5/Alg. 1) [@gregoire2015] sets $P_a(X_a) = \\min(1, X_a/C_\\infty + (2 - C_a/C_\\infty)(X_a/C_a)^2/(1 + X_a/C_a))$ and $w(a,b) = \\mathbf{{1}}[x(a,b)>0]\\max(0, P_a - P_b)$ with work-conserving tie-breaking (approximating usable lane counts as independent discharge channels on shared approaches; Supplementary Note 3). Online actuation terminates via a **state-based recovery exit** (trailing 20-s incident-link speed $\\ge 0.50 v_{{\\mathrm{{ff}}}}$, occupancy $\\le 0.25$, halted vehicles $\\le 2$ for 15 consecutive seconds) subject to a **660-s maximum actuation cap**.

The Barcelona $2 \\times 2$ factorial (800 runs, seeds 9001–9020) crossed demand (1,350 vs 1,874.9 veh h$^{{-1}}$), protocol (`68/12` s minor-feeder split, 30-s buffer, $t_0+30$ s, fixed clearance exit vs `52/28` s, 10-s buffer, $t_0+70$ s, state-recovery exit), bypass (0% vs 20%) and five arms on 360-s four-lane closures. The unified-endpoint benchmark (720 runs, 240/city: 100 train, 60 calibration, 40 nominal test, 40 $+15\\%$ surge test) trained 5-fold cross-validated L2 logistic regression on 16 6-m inductive-loop features and 20 full-link features (with and without blocked-lane counts). The live shift suite (1,152 runs across four strata: Salt Lake City 0%/20%, Barcelona 1,874.9 0%, Paris 0%) executed 6 independent un-sliced chronological trajectories per stratum $\\times$ 8 sequential 110-min (6,600-s) shifts $\\times$ 5 overlapping blockages ($\\Delta \\in [60, 480]$ s, 900-s spacing vs 1,200-s maturity horizon) across six frozen arms. Paired 95% CIs used 10,000 percentile bootstrap resamples; movement-class analyses report marginal and simultaneous max-$|t|$ studentized bootstrap 95% CIs plus Holm–Bonferroni two-sided Wilcoxon $P$-values.

### Global 40-city OpenStreetMap spacing audit
Arterial ways (`trunk`, `primary`, `secondary`, `tertiary`; motorway and `*_link` ramps excluded) inside $4.0 \\times 4.0$ km cores projected via local equirectangular $\\cos(\\mathrm{{lat}})$ coordinates were clipped via Liang–Barsky intersection (2,393 unique segments across 2,398 clip operations), pruned of degree-1 boundary stubs and truncated to 40–1,500 m. Spatial 25-m clusters were split under both our 40-m full-graph shortest-path adaptation (911 extra components) and Boeing's exact cluster-induced subgraph WCC rule (5,941 extra components) [@boeing2025]. Directed straight-through signal spacing ($L_{{\\mathrm{{sig,thru}}}}$) continues across unsignalized junctions along the outgoing arterial branch with smallest deflection $\\le 45^\\circ$.

## Data availability

Raw empirical archives are publicly accessible: USDOT FHWA NGSIM (https://doi.org/10.21949/1504477) [@ngsim2017], UDOT Signal 7181 ATSPM (https://doi.org/10.5281/zenodo.8229485) [@samandar2023], California TraffiDent (https://doi.org/10.52202/085713-2796) [@gou2025_traffident], City of Paris Open Data (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`), City of Austin Open Data (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`), Ajuntament de Barcelona Open Data (`opendata-ajuntament.barcelona.cat`: `f24b813b-f7ca-44fa-98e8-62efb35e72c5`, `5b2c39d8-2f51-4fc5-9478-a479b77f9a48`), and OpenStreetMap via Overpass API. Un-subsampled Source Data (`Source_Data_Fig1.csv`–`Source_Data_Fig6.csv`) and `Source_Data_Dictionary.csv` accompany this article.

## Code availability

Simulation workers, exact movement-level pressure controllers, causal feature and recovery-exit modules (`CausalClearanceDetector`), sharp missing-label AUROC code, delayed two-sided Mondrian adaptive conformal and IPW probing scripts, OpenStreetMap simplification scripts, Lean 4 proof source (`formal_proofs/CascadeWaveTheorems.lean`), unit-test suites (`tests/test_v10_scientific_contracts.py`, `tests/test_v11_scientific_contracts.py`), and figure scripts are archived in the project repository and will be deposited in a persistent public archive upon acceptance.

## Acknowledgements

We thank the agencies maintaining open traffic archives (USDOT FHWA, UDOT, Caltrans/TraffiDent, Ville de Paris, City of Austin, Ajuntament de Barcelona) and OpenStreetMap contributors.

## Author contributions

All authors contributed to conceptualization, formal analysis, empirical data curation, simulation design, visualization and manuscript preparation.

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
    print(f"Wrote {OUT_MD} ({len(ordered)}/{len(bib_entries)} sequential citations) & refreshed internal archive.")

    m_title = re.match(r"^#\s+(.+)$", final_md, flags=re.M)
    m_abs = re.search(r"^##\s+Abstract\s*$", final_md, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", final_md, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", final_md, flags=re.M)
    after_abs = final_md[m_abs.end():m_meth.start()].strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", after_abs) if p.strip()]
    abs_wc = vfy.word_count(paras[0])
    body_paras = [p for p in paras[1:] if not p.startswith(("![Fig", "**Figure ", "| ", "**Table "))]
    prose_wc = vfy.word_count("\n\n".join(body_paras))
    tot_wc = vfy.word_count("\n\n".join(paras[1:]))
    meth_wc = vfy.word_count(final_md[m_meth.end():m_da.start()])
    intro_txt = final_md[m_abs.end():final_md.index("## Results")].strip()
    intro_wc = vfy.word_count("\n\n".join(p for p in re.split(r"\n\s*\n", intro_txt)[1:] if not p.startswith(("| ", "**Table "))))
    disc_wc = vfy.word_count(final_md[final_md.index("## Discussion"):m_meth.start()])
    t_str = m_title.group(1).strip()
    print(f"Title ({len(t_str)} chars, punct={bool(re.search(r'[,;:.!?—–()\\[\\]]', t_str))}): {t_str}")
    print(f"Abstract={abs_wc} w (<=150) | Intro={intro_wc} w | Discussion={disc_wc} w")
    print(f"MainProse={prose_wc} w (<=3500) | MainInclCapsTables={tot_wc} w | Methods={meth_wc} w (<=3000)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
