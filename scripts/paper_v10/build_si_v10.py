#!/usr/bin/env python3
"""Programmatically build Nature Cities v10.0 Supplementary Information Markdown
(`paper/supplementary_information_v10.md`) reading EVERY numeric table directly
from the immutable server-side evidence JSON summaries.

Strict editorial rules:
  - Contains Supplementary Notes 1–7 with 1:1 code-faithful pseudocode and full tables.
  - NO internal bibliography verification / reading-tier table inside submission SI
    (that archive lives solely in `docs/audits/v10_bibliography_verification_archive.md`).
  - ZERO internal engineering/version/cluster jargon.
  - Compact table widths designed for zero right-margin overflows in XeLaTeX A4 layout.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]
EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"
OUT_SI = ROOT / "paper/supplementary_information_v10.md"


def load_json(p: pathlib.Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def fmt_ci(ci: list[float] | None, dec: int = 2, sign: bool = True) -> str:
    if not ci or len(ci) != 2 or ci[0] is None or ci[1] is None:
        return "NA"
    s0 = f"{ci[0]:+.{dec}f}" if sign else f"{ci[0]:.{dec}f}"
    s1 = f"{ci[1]:+.{dec}f}" if sign else f"{ci[1]:.{dec}f}"
    return f"[{s0}, {s1}]"


def main() -> int:
    ng = load_json(EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    ud = load_json(EV10 / "v10_r1_udot_matched_boundary_summary.json")
    om = load_json(EV10 / "v10_r1_40city_boeing_morphology.json")
    st = load_json(EV10 / "v10_master_statistics.json")
    r2_ca = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    bcn_af = load_json(EV10 / "v10_1_barcelona_official_aforaments_2024.json")
    ipw_slc = load_json(EV10 / "v10_1_slc_holdout_probing_ipw_summary.json")
    mc = load_json(EV10 / "v10_1_multicity_same_clock_summary.json")

    lines: list[str] = []
    add = lines.append

    add("# Supplementary Information: Physical and informational limits on urban traffic disruption wave control")
    add("")
    add("This Supplementary Information provides formal derivations, machine-checked theorem correspondence, exact algorithm pseudocode, and complete empirical and microscopic simulation tables supporting the main article (Supplementary Notes 1–7).")
    add("")

    # =========================================================================
    # SUPPLEMENTARY NOTE 1: Kinematics & 19 Lean 4 Theorems
    # =========================================================================
    add("## Supplementary Note 1: Two-front kinematics, secant approximation and Lean 4 proofs")
    add("")
    add("Under a triangular fundamental diagram with free-flow speed $v_f$, backward congestion wave speed $w > 0$, jammed density $k_b$, and capacity flow $q_{\\mathrm{cap}} = w(k_b - k_c)$, consider a complete downstream lane blockage ($q_{\\mathrm{res}} = 0$) lasting $\\Delta = t_c - t_0 > 0$ from initial standing queue $x_0 \\ge 0$ strictly below an upstream intersection at distance $L > x_0$. Incoming traffic $(q_{\\mathrm{in}}, k_{\\mathrm{in}})$ propagates the queue tail upstream at $s = q_{\\mathrm{in}}/(k_b - k_{\\mathrm{in}}) < w$. Reopening at $t_c$ initiates an upstream-moving release wave at speed $w$. Equating $x_0 + s(t - t_0) = w(t - t_c)$ yields")
    add("")
    add("$$t^* = t_c + \\frac{x_0 + s\\Delta}{w - s}, \\qquad x^* = \\frac{w(x_0 + s\\Delta)}{w - s}.$$")
    add("")
    add("Defining clearance-time reach $\\Phi = (x_0 + s\\Delta)/L$ and shadow index $\\Psi = \\Phi + s/w$, arrival occurs strictly after reopening ($t_{\\mathrm{reach}} = t_0 + (L - x_0)/s > t_c$) if and only if $\\Phi < 1$, and contact persists for positive duration $\\tau_{\\mathrm{obs}} = t_{\\mathrm{clear}} - t_{\\mathrm{reach}} = \\Delta + L/w - (L - x_0)/s = (L/s)(\\Psi - 1) > 0$ if and only if $\\Psi > 1$ (equality $\\Psi = 1$ gives zero-duration grazing at $x^* = L$).")
    add("")
    add("Across an intervening traffic signal with effective green ratio $\\gamma \\in (0, 1)$, an average-service-state secant slope satisfies $\\bar{w}_{\\mathrm{sec}} = \\gamma w / [1 + (1 - \\gamma)w/v_f] < \\gamma w$. When arrival flow scales with $\\gamma$ (demand-coupled saturation), the ratio $s/\\bar{w}_{\\mathrm{sec}}$ is not necessarily monotone in capacity parameters (verified by an explicit rational counterexample in Theorem 7 below).")
    add("")
    add("### Complete 20-theorem Lean 4 correspondence table")
    add("")
    add("All 20 theorems in `formal_proofs/CascadeWaveTheorems.lean` compile cleanly in Lean 4 with no proof placeholders and no added custom axioms. Their verified scope is strictly finite-dimensional integer/rational algebraic inequalities and conservation identities—not continuum partial differential equation entropy solutions or closed-loop Lyapunov stability.")
    add("")
    add("| # | Lean 4 identifier | Exact mathematical claim proved | Scope boundary |")
    add("|---:|---|---|---|")
    lean_rows = [
        (1, "`theorem_1a_two_front_exact_meeting`", "Scaled meeting identity ($x_0 = 0$): $sw\\Delta = w(w\\Delta - \\Delta(w-s))$", "Exact algebra ($q_{\\mathrm{res}}=0$)"),
        (2, "`theorem_1b_open_contact_positive_duration`", "$s\\Delta < L$ and $L(w-s) < sw\\Delta \\implies \\tau_{\\mathrm{obs}} > 0$", "Open contact interval"),
        (3, "`theorem_1b_grazing_equality_zero_duration`", "$L(w-s) = sw\\Delta \\implies \\tau_{\\mathrm{obs}} = 0$", "Zero-measure grazing"),
        (4, "`theorem_1c_lag_ordering`", "Monotone ordering of arrival lag $(L - s\\Delta)/s$ in $L, \\Delta$", "Scaled integer inequality"),
        (5, "`theorem_2a_secant_strictly_below_linear`", "$\\bar{w}_{\\mathrm{sec}} < \\gamma w$ for $0 < \\gamma < 1$, $v_f, w > 0$", "Avg.-service secant"),
        (6, "`theorem_2b_exact_secant_corner_bounds`", "Exact rational enclosure $[1.9491, 2.4951]$ m s$^{-1}$", "Box corner bounds"),
        (7, "`theorem_2c_green_ratio_non_monotonicity_counterexample`", "Counterexample $s/\\bar{w}_{\\mathrm{sec}}: 9/17 \\to 67/1287$", "Demand-scaled $\\gamma$ only"),
        (8, "`theorem_3_horizon_inversion_monotone`", "Lead-time monotonicity: longer lag shrinks action window", "Horizon order (not washout)"),
        (9, "`theorem_4a_exact_vehicle_conservation`", "Discrete cell mass balance $N_{t+1} = N_t + q_{\\mathrm{in}} - q_{\\mathrm{out}}$", "Single-step balance"),
        (10, "`theorem_4b_upstream_storage_phase_boundary`", "Upstream storage sufficiency inequality", "Algebraic queue cap"),
        (11, "`theorem_1d_initial_queue_two_front`", "General $x_0 \\ge 0$: $x^* = w(x_0+s\\Delta)/(w-s)$, $\\tau_{\\mathrm{obs}} > 0$", "Requires $L > x_0 + s\\Delta$"),
        (12, "`theorem_4c_normalized_gregoire_pressure_bounds`", "Normalized Grégoire pressure bounded in $[0, 1]$", "Rational inequality"),
        (13, "`theorem_4c_normalized_gregoire_pressure_endpoints`", "Exact endpoints $\\tilde{\\psi}(0)=0$ and $\\tilde{\\psi}(1)=1$", "Boundary identities"),
        (14, "`theorem_4c_normalized_gregoire_pressure_monotone`", "Strict monotonicity of normalized pressure in $\\rho$", "Integer cross-product"),
        (15, "`theorem_4d_common_od_finite_horizon_conservation`", "In-horizon travel time equals integrated occupancy", "Discrete horizon $H$"),
        (16, "`theorem_5a_auroc_rank_swap_extremality`", "Pairwise rank-swap inequality for prefix/suffix extrema", "Ties allowed; not unique"),
        (17, "`theorem_5b_gregoire2015_eq5_full_capacity_saturation`", "Grégoire (2015) Eq. (5) saturation at $\\rho = 1$", "Point evaluation"),
        (18, "`theorem_5c_movement_continuous_green_bound`", "Inductive cap keeping continuous green $g \\le g_{\\max}$", "Scalar counter invariant"),
        (19, "`theorem_5d_matched_policy_breakeven_ppv`", "$p G_{\\mathrm{TP}} - (1-p)C_{\\mathrm{FP}} > 0 \\iff p > C_{\\mathrm{FP}}/(G_{\\mathrm{TP}}+C_{\\mathrm{FP}})$", "Matched $(G_{\\mathrm{TP}}, C_{\\mathrm{FP}})>0$"),
        (20, "`theorem_5e_ipw_holdout_probe_unbiased_step`", "Expected Horvitz–Thompson IPW step equals uncensored step; unweighted $w=1$ strictly attenuates", "Pre-clip single-step identity"),
    ]
    for idx, ident, claim, scope in lean_rows:
        add(f"| {idx} | {ident} | {claim} | {scope} |")
    add("")

    # =========================================================================
    # SUPPLEMENTARY NOTE 2: California Replay, Sharp AUROC & Delayed ACI
    # =========================================================================
    add("## Supplementary Note 2: California prospective replay, sharp AUROC and delayed ACI")
    add("")
    add("Across five California freeway months (May and October 2023; May, October, and November 2024; 72,348 issue-eligible alerts at $t_0 + 10$ min; 99.69% observable; 67,249 matched 1:1 pairs; 150 long-incident false negatives rescued via equal-length observation windows), stopping-time label maturation marks an alert positive ($Y = 1$) at the first verified upstream congestion crossing and negative ($Y = 0$) once post-clearance coverage reaches at least 75% valid 5-min bins without a crossing. In the chronologically held-out November 2024 evaluation month (reused across prior modeling iterations), $n = 13,969$ alerts are issued: 13,940 mature (4 positives rescued) and $M = 29$ (0.21%) remain censored.")
    add("")
    add("### Exact $O((N+M)\\log(N+M))$ sharp missing-label AUROC bounds (November 2024)")
    add("")
    add("By pairwise rank-swap extremality (`theorem_5a`), assigning $k \\in \\{0, \\dots, M\\}$ censored events to positive minimizes AUROC on the $k$ lowest-scored censored events and maximizes AUROC on the $k$ highest-scored censored events (up to score ties). These bounds measure missing-label sensitivity for each fixed feature–learner pipeline rather than a Bayes-optimal ceiling.")
    add("")
    add("| Feature tier (10-min issue time) | Point AUROC | Sharp min | $k_{\\min}$ | Sharp max | $k_{\\max}$ | ECE |")
    add("|---|---:|---:|---:|---:|---:|---:|")
    lad = r2_ca["h2_prospective"]["lead_10m"]["ladder"]
    tier_defs = [
        ("Info-0_geom_clock", "Geometry & clock"),
        ("Info-1_pre_volume", "Pre-incident volume"),
        ("Info-2_realtime_detector_only", "Live detector only"),
        ("Info-3_plus_archived_type", "Plus catalog incident type"),
        ("Info-4a_hindsight_plus_dur", "Hindsight duration (ref.)"),
        ("Info-4b_hindsight_plus_full_sev", "Hindsight severity (ref.)"),
        ("Info-4c_hindsight_plus_wave", "Hindsight + wave ratios (ref.)"),
    ]
    for tkey, label in tier_defs:
        m_nov = lad[tkey]["by_eval_month"]["2024-11"]
        pt = float(m_nov["hgb_auroc_observable"])
        sd = m_nov["hgb_auroc_sharp_detail"]
        ece = float(m_nov["hgb_ece_observable"])
        add(f"| {label} | {pt:.4f} | {sd['sharp_min']:.4f} | {int(sd['k_unknown_pos_at_min'])} | {sd['sharp_max']:.4f} | {int(sd['k_unknown_pos_at_max'])} | {ece:.4f} |")
    add("")

    add("### Algorithm S1: Delayed-feedback Mondrian adaptive conformal inference")
    add("")
    add("```text")
    add("Inputs: target alpha (0.10), step size gamma (0.01 CA / 0.02 or 0.05 SUMO),")
    add("        frozen calibration nonconformity arrays S_cal[0], S_cal[1],")
    add("        boolean action_censored (false = ref. feedback, true = skip {1})")
    add("Init: alpha_t[0] <- alpha, alpha_t[1] <- alpha, min-heap H <- empty")
    add("For each alert i in non-decreasing order of t_issue[i]:")
    add("  1. While H non-empty and H.peek().t_avail <= t_issue[i]:")
    add("       (_, y_j, err_j) <- H.pop()")
    add("       alpha_t[y_j] <- clip(alpha_t[y_j] + gamma * (alpha - err_j), 0, 1)")
    add("  2. Nonconformity scores: s0 <- p_hat[i], s1 <- 1.0 - p_hat[i]")
    add("  3. Quantiles: q_y <- Quantile(S_cal[y], 1 - alpha_t[y])")
    add("  4. Prediction set: C_i <- { y in {0, 1} : s_y <= q_y }")
    add("  5. If alert i matures with label y_i at time t_avail[i]:")
    add("       If NOT (action_censored AND C_i == {1}):")
    add("         H.push((t_avail[i], y_i, 1[y_i not in C_i]))")
    add("```")
    add("")
    add("In California November 2024 (live detector features, $\\gamma = 0.01$, $\\alpha = 0.10$), 13,924 updates are processed before the final alert timestamp, 16 resolved callbacks remain pending in the min-heap after the final alert (0 past month end), median verification lag is 20 min for positives and 60 min for negatives, and empirical coverage reaches 89.99% marginal / 89.58% positive / 90.03% negative (0.0% empty), with 56.95% `{0, 1}` abstention and 12.38% singleton `{1}` (1,730 issued, 1,727 observable; PPV 26.69%, spanning 33.16% at $\\alpha=0.05$ to 20.92% at $\\alpha=0.20$).")
    add("")
    add("### Multi-city coarse sensor summaries (Paris 1 h and Austin 15 min)")
    add("")
    add("- **Paris (`opendata.paris.fr`: `comptages-routiers-permanents`, `chantiers-perturbants`; $N = 149$ pairs, 62 day clusters):** overall propagation 38.26% vs 24.16% (1.58-fold, exact two-sided McNemar $P = 0.0025$, day-clustered diff. [+4.79, +23.45] pp); broad 1-h shadow 20.13% vs 18.12% (1.11-fold, $P = 0.74$); **narrow 1-h post-clearance shadow reversal: 9/149 (6.04%) vs 22/149 (14.77%)**, ratio 0.409, $-8.72$ pp, day-clustered 95% CI [$-15.48$, $-1.46$] pp, exact McNemar $P = 0.0192$.")
    add("- **Austin (`data.austintexas.gov`: `dx9v-zd7x`, `v7zg-5jg9`, `p53x-x73x`, `6yd9-yz29`):** 187 candidate comparison windows overlapped by raw incident records excluded (comparison windows, not independent incidents), leaving $N = 50$ clean pairs (50/50 single-direction sensor chains, 0 explicit address directions): 18.0% vs 20.0%, exact two-sided McNemar $P = 1.0$ (exact McNemar only; no day bootstrap given sparse counts).")
    add("")

    # =========================================================================
    # SUPPLEMENTARY NOTE 3: Exact Movement-Level Pressure & Matched PPV*
    # =========================================================================
    add("## Supplementary Note 3: Exact movement-level pressure baselines and matched break-even PPV")
    add("")
    add("### Algorithm S2: Exact signed movement-level Max-Pressure (Varaiya 2013, Eq. 21)")
    add("")
    add("```text")
    add("For each controlled junction and decision step (min-green & max-green <= g_max):")
    add("  For each permitted turning movement (l, m) with turning ratios r(m, p):")
    add("    w(l, m) <- x(l, m) - sum_p r(m, p) * x(m, p)   # SIGNED, no max(0, .) clip")
    add("    c_eff(l, m) <- 0 if (inc_aware AND link m blocked) else c(l, m)")
    add("  For each eligible phase S: P(S) <- sum_{(l, m) in S} c_eff(l, m) * w(l, m)")
    add("  Select argmax_S P(S); enforce per-movement continuous green g_mv <= g_max.")
    add("```")
    add("")
    add("### Algorithm S3: Turn-level Capacity-Aware Backpressure (Grégoire et al. 2015, Eq. 5 & Alg. 1)")
    add("")
    add("```text")
    add("Bounded Eq. (5) link pressure P_a(X_a; C_a, C_inf, m=2) on [0, 1] with P_a(0)=0, P_a(C_a)=1.")
    add("For each permitted turning movement (a, b):")
    add("  d_{a,b} <- 1 if x(a, b) > 0 else 0   # movement queue presence indicator")
    add("  p_a <- P_a(X_a; C_a, C_inf, m=2)")
    add("  p_b <- 1.0 if (inc_aware AND link b blocked) else P_b(X_b; C_b, C_inf, m=2)")
    add("  w(a, b) <- d_{a,b} * max(0, p_a - p_b)")
    add("For each eligible phase S: P(S) <- sum_{(a, b) in S} c(a, b) * w(a, b)")
    add("If max_S P(S) == 0: work-conserving tie-break over queued served movements.")
    add("```")
    add("")
    add("### Complete 3-city exact movement-level pressure table (640 runs; 0 teleports, 0 safety viol.)")
    add("")
    add("| City & mode | Policy | Base | Signed | $\\Delta$ % | 95% CI (%) | $\\Delta$ veh-h | Win | Max $g$ | Coll. |")
    add("|---|---|---:|---:|---:|---|---:|---:|---:|---:|")
    t2a = st["v10_r2"]["v10_2a_movement_level_pressure"]
    city_names = {"barcelona_eixample_osm": "BCN", "paris_bsg_osm": "Paris", "slc_700e_sb_osm": "SLC"}
    for ck in ("paris_bsg_osm", "barcelona_eixample_osm", "slc_700e_sb_osm"):
        for mk, mv in sorted(t2a[ck].items()):
            bm = mv["baseline_pos_excess_mean_vehh"]
            sb = mv["baseline_signed_excess_mean_vehh"]
            for pk, pv in sorted(mv["policies"].items()):
                pe = pv["pos_excess_vehh"]
                short_p = (
                    pk.replace("Gregoire_2015_CA_BP_", "Grég. ")
                    .replace("Varaiya_2013_MP_", "Var. ")
                    .replace("_Exact", "")
                    .replace("_", " ")
                )
                add(f"| {city_names[ck]} {mk} | {short_p} | {bm:.1f} | {sb:.1f} | {pe['pct_change_of_mean']:+.2f}% | {fmt_ci(pe['pct_change_pct_boot_95ci'], 1, True)} | {pe['diff_mean']:+.2f} | {100*pe['win_rate_lt_base']:.0f}% | {pv['max_cont_green_zone']:.0f}s | {pv['collisions_total']} |")
    add("")

    add("### Complete strictly matched-policy break-even $\\mathrm{PPV}^*$ table (960 Salt Lake City runs)")
    add("")
    add("Every entry matches controller, parameter state (frozen vs calibrated), bypass rate, and diversion schedule identically between $G_{\\mathrm{TP}}$ ($\\Delta = 360$ s, 20/20 spillback) and $C_{\\mathrm{FP}}$ ($\\Delta \\in \\{0, 120, 180\\}$ s).")
    add("")
    add("| Byp. | Policy (params) | $G_{\\mathrm{TP}}$ | Neg. regime | $C_{\\mathrm{FP}}$ | $\\mathrm{PPV}^*$ | 95% CI (%) | Status |")
    add("|---|---|---:|---|---:|---:|---|---|")
    ppv = st["v10_r2"]["v10_2b_matched_policy_ppv"]
    reg_short = {
        "dur0_incident_free_matched_div": "0 s (matched div.)",
        "dur0_incident_free_no_div": "0 s (no div.)",
        "dur120_real_short_incident": "120 s (real inc.)",
        "dur180_real_short_incident": "180 s (real inc.)",
    }
    for bk, bl in (("b0_0pct", "0%"), ("b1_20pct", "20%")):
        for pk, pv in ppv[bk].items():
            gtp = pv["g_tp_mean_saved_vehh"]
            plab = (
                pk.replace("Upstream_FixedHold", "FixedHold")
                .replace("__devcal", " (cal.)")
                .replace("__frozen", " (frz.)")
                .replace("_", " ")
            )
            for rk in ("dur0_incident_free_matched_div", "dur0_incident_free_no_div", "dur120_real_short_incident", "dur180_real_short_incident"):
                rv = pv["neg_regimes"][rk]
                p_str = f"{rv['ppv_star_pct']:.2f}%" if rv["ppv_star_pct"] is not None else "NA"
                ci_s = fmt_ci(rv.get("ppv_star_pct_boot_95ci"), 1, False)
                stat_s = rv["ppv_star_status"].replace("_", " ").replace("dominates both tp and neg", "dominates")
                add(f"| {bl} | {plab} | {gtp:+.2f} | {reg_short[rk]} | {rv['c_fp_mean_added_vehh']:+.2f} | {p_str} | {ci_s} | {stat_s} |")
    add("")

    add("### Official 2024 Ajuntament de Barcelona inductive-loop gauging (`aforaments`)")
    add("")
    p_desc = bcn_af["packages"]["aforaments_descriptiu"]
    p_det = bcn_af["packages"]["aforaments_detall"]
    add(f"Official annual-monthly weekday mean daily counts (`IMD`, `Codi_tipus_aforament = 1 Trànsit`, `Codi_tipus_dia = 2 laborables`, 12 months of 2024) were retrieved from `opendata-ajuntament.barcelona.cat`. Resource hashes: `{p_desc['resource_name']}` (ID `{p_desc['resource_id']}`, SHA-256 `{p_desc['sha256'][:16]}...{p_desc['sha256'][-8:]}`) and `{p_det['resource_name']}` (ID `{p_det['resource_id']}`, SHA-256 `{p_det['sha256'][:16]}...{p_det['sha256'][-8:]}`). Hourly peak flow is converted via standard urban arterial peak-hour factor $K = 0.070$ (`IMD × K`), rather than direct 1-h loop traces. Core stations `4073` and `4063` average 26,784.5 veh day$^{{-1}}$ $\\times 0.070 = 1,874.9$ veh h$^{{-1}}$, while downstream station `4047` yields $1,357.2$ veh h$^{{-1}}$ (aligning with our initial 1,350 veh h$^{{-1}}$ synthetic peak).")
    add("")
    add("| ID | Station (Eixample `Espira`) | Lanes | Mo. | Weekday IMD | $K=0.07$ | $K=0.08$ | $K=0.09$ |")
    add("|---|---|---:|---:|---:|---:|---:|---:|")
    for s in bcn_af["valencia_mainline_stations"]:
        d_s = s["desc"].replace("RAMBLA DE CATALUNYA", "Rbla. Catalunya").replace("PAU CLARIS", "Pau Claris").replace("CASANOVA", "Casanova").replace("GIRONA", "Girona")
        add(f"| `{s['id_aforament']}` | {d_s} (main) | {s['num_carrils']} | {s['n_months_laborables']} | {s['imd_laborables_mean']:,.1f} | {s['derived_peak_vph_K070']:,.1f} | {s['derived_peak_vph_K080']:,.1f} | {s['derived_peak_vph_K090']:,.1f} |")
    cross_keep = {"4059", "4050", "4081", "4046"}
    for s in sorted(bcn_af["all_nearby_eixample_stations"], key=lambda x: x["id_aforament"]):
        if s["id_aforament"] in cross_keep:
            d_s = s["desc"].split("(")[0].strip().title().replace("De ", "de ").replace("Pg.", "Pg.")
            add(f"| `{s['id_aforament']}` | {d_s} | {s['num_carrils']} | {s['n_months_laborables']} | {s['imd_laborables_mean']:,.1f} | {s['derived_peak_vph_K070']:,.1f} | {s['derived_peak_vph_K080']:,.1f} | {s['derived_peak_vph_K090']:,.1f} |")
    add("")

    add("### Barcelona core-IMD (1,874.9 veh h$^{-1}$) fixed 360-s 4-lane benchmark (320 runs)")
    add("")
    f360 = mc["bcn_fixed360_imd"]
    add(f"Full 4-lane, $\\Delta = 360$ s blockages across 20 paired seeds ($n = {f360['total_runs']}$ runs; {f360['teleports_total']} teleports, {f360['collisions_total']} collisions, {f360['safety_violations_total']} safety violations). Higher core-IMD demand reverses the post-hoc `NoHold` gain seen at 1,350 veh h$^{{-1}}$.")
    add("")
    add("| Mode | Policy | Base | $\\Delta$ % | 95% CI (%) | $\\Delta$ veh-h | Win | Wilcoxon $P$ |")
    add("|---|---|---:|---:|---|---:|---:|---:|")
    p_order_f360 = [
        ("NoHold_Causal", "NoHold"),
        ("FixedHold_Causal", "FixedHold"),
        ("SA_WH_Causal", "SA-WH"),
        ("Varaiya_Exact", "Var. Std"),
        ("Varaiya_IncAware_Exact", "Var. IncAware"),
        ("Gregoire_Exact", "Grég. Std"),
        ("Gregoire_IncAware_Exact", "Grég. IncAware"),
    ]
    for mk, ml in (("barcelona_imd_1875_b0", "0% byp."), ("barcelona_imd_1875_b20", "20% byp.")):
        mv = f360["by_city_bypass"][mk]
        bm = mv["base_mean_vehh"]
        for pk, pl in p_order_f360:
            pv = mv["policies"][pk]
            add(f"| {ml} | {pl} | {bm:.1f} | {pv['pct_mean']:+.2f}% | {fmt_ci(pv['pct_ci95'], 1, True)} | {pv['diff_mean']:+.2f} | {100*pv['win_rate_lt_base']:.0f}% | {pv['wilcoxon_p']:.2e} |")
    add("")

    # =========================================================================
    # SUPPLEMENTARY NOTE 4: NGSIM Ambiguity & UDOT Matched-Inflow Tables
    # =========================================================================
    add("## Supplementary Note 4: NGSIM length-ambiguity envelope and UDOT matched-inflow tables")
    add("")
    sp = ng["peachtree"]["ambiguous_vlen_span_m"]
    touched = ng["peachtree"]["eval_vlen_tiebreak"]["n_cycles_with_ambiguous_vlen_vehicle_in_queue"]
    add(f"**Peachtree vehicle-length ambiguity audit:** {sp['count']} distinct vehicle entities exhibit overlapping-time length discrepancies (median span {sp['median']:.3f} m, IQR [{sp['iqr'][0]:.3f}, {sp['iqr'][1]:.3f}] m, max {sp['max']:.2f} m), touching {touched} lane-cycles. Across minimum, tie-break, and maximum assignments:")
    add("")
    add("| Assignment | Cycles | $\\ge 5$ m | $\\ge 10$ m | Pre-red cross | Post-green cross | Strict first cross |")
    add("|---|---:|---:|---:|---:|---:|---:|")
    for mk, ml in (("eval_vlen_min", "Peachtree min"), ("eval_vlen_tiebreak", "Peachtree tie-break"), ("eval_vlen_max", "Peachtree max")):
        ev = ng["peachtree"][mk]
        nc = ev["n_cycles"]
        add(f"| {ml} | {nc} | {ev['n_growth_ge_5m']} ({100*ev['n_growth_ge_5m']/nc:.1f}%) | {ev['n_growth_ge_10m']} ({100*ev['n_growth_ge_10m']/nc:.1f}%) | {ev['n_pre_red_ever_crossed_L_official']} | {ev['n_post_resumption_ever_crossed_L_official']} | {ev['n_strict_post_resumption_first_crossed_L_official']} |")
    lk_ev = ng["lankershim"]["eval_vlen_tiebreak"]
    lnc = lk_ev["n_cycles"]
    add(f"| Lankershim (0 ambig.) | {lnc} | {lk_ev['n_growth_ge_5m']} ({100*lk_ev['n_growth_ge_5m']/lnc:.1f}%) | {lk_ev['n_growth_ge_10m']} ({100*lk_ev['n_growth_ge_10m']/lnc:.1f}%) | {lk_ev['n_pre_red_ever_crossed_L_official']} | {lk_ev['n_post_resumption_ever_crossed_L_official']} | {lk_ev['n_strict_post_resumption_first_crossed_L_official']} |")
    add("")
    i5 = ng["peachtree"]["eval_vlen_tiebreak"]["signal_alignment_frames_vs_distinct_vehicles"]["1245-0100_Int5_NB"]
    add(f"**Peachtree Int. 5 northbound (12:45–01:00) frames vs distinct vehicles:** {i5['moving_lane_frames_in_green_yellow']}/{i5['moving_lane_frames_total']} ({100*i5['frame_alignment_frac']:.1f}%) moving lane-frames occur in logged green/yellow; the {i5['n_red_crossing_lane_frames']} red-phase lane-frames belong to **{i5['n_red_crossing_distinct_vehicles']} distinct vehicles** (of {i5['n_all_moving_distinct_vehicles']} moving vehicles; median frame distance to nearest logged phase change {i5['frame_median_dist_to_nearest_BG_or_BR_s']:.1f} s, IQR [{i5['frame_iqr_dist_to_nearest_s'][0]:.1f}, {i5['frame_iqr_dist_to_nearest_s'][1]:.1f}] s; vehicle minimum {i5['vehicle_median_min_dist_to_nearest_BG_or_BR_s']:.1f} s; cause unresolved). Zero non-precrossed cycles in either dataset carried unresolved stopped `Lane_ID = 0` vehicles in the upstream intersection.")
    add("")
    add("### Physical 6-m inductive-loop error rates (25% occupancy threshold, strict `NA` for 0/0)")
    add("")
    add("| Bin | PT washout FNR | PT matched FNR ($k/n$) | PT platoon FPR | LK washout FNR | LK matched FNR ($k/n$) | LK platoon FPR |")
    add("|---|---:|---|---:|---:|---|---:|")
    pt_lp = ng["peachtree"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]
    lk_lp = ng["lankershim"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]
    for b in ("0.1s", "10s", "30s", "60s", "300s"):
        pw = 100 * pt_lp["brief_event_any_queue_vs_body_loop"][b]["false_negative_rate"]
        lw = 100 * lk_lp["brief_event_any_queue_vs_body_loop"][b]["false_negative_rate"]
        pm = pt_lp["matched_duration_physical_body"][b]
        lm = lk_lp["matched_duration_physical_body"][b]
        pms = "NA (0/0)" if pm["false_negative_rate"] is None else f"{100*pm['false_negative_rate']:.2f}% ({pm['fn']}/{pm['pos_denominator_tp_plus_fn']})"
        lms = "NA (0/0)" if lm["false_negative_rate"] is None else f"{100*lm['false_negative_rate']:.2f}% ({lm['fn']}/{lm['pos_denominator_tp_plus_fn']})"
        pf = 100 * pm["false_positive_rate"]
        lf = 100 * lm["false_positive_rate"]
        add(f"| {b} | {pw:.1f}% | {pms} | {pf:.1f}% | {lw:.1f}% | {lms} | {lf:.1f}% |")
    add("")

    add("### UDOT Signal 7181 five-model matched CTM-inflow conservation (May 2018, `VersionID=1923`)")
    add("")
    add("Parameters: $v_f = 17.88$ m s$^{-1}$, $w = 4.5$ m s$^{-1}$, $k_{\\mathrm{jam}} = 1/7.0$ veh m$^{-1}$, NB Phase 2 strict through 2 lanes (ch. 19–20; $L = 115.82$ m, 4 cells, $\\Delta x_{\\mathrm{eff}} = 28.96$ m, CFL $= 0.618$), SB Phase 6 strict through 3 lanes (ch. 32–34; $L = 118.87$ m, 4 cells, $\\Delta x_{\\mathrm{eff}} = 29.72$ m, CFL $= 0.602$). Every model receives the identical CTM-admitted inflow stream (shared unadmitted excess 3.864% on May 21–31; 0.0 veh extra discrepancy across models).")
    add("")
    add("| Model family (state map) | May 1–18 RMSE | May 1–18 $r$ | May 21–31 RMSE | $\\Delta$ vs 4-h | May 21–31 $r$ | Extra unadm. |")
    add("|---|---:|---:|---:|---:|---:|---:|")
    dev_m = ud["strict_through_2L_NB_3L_SB"]["DEV_May01_18"]["models_matched_ctm_inflow"]
    cnf_m = ud["strict_through_2L_NB_3L_SB"]["CONF_May21_31"]["models_matched_ctm_inflow"]
    m_labels = {
        "CycleAvg_4h_Const": "Cycle-avg 4 h (lumped)",
        "CycleAvg_108s_Rolling": "Cycle-avg 108 s (lumped)",
        "PointQueue": "Point-queue (lumped)",
        "Newell_LTM": "Newell LTM (stopped q.)",
        "Godunov_CTM": "Godunov CTM (term. cell)",
    }
    for mk, ml in m_labels.items():
        dm, cm = dev_m[mk], cnf_m[mk]
        add(f"| {ml} | {dm['rmse_10s_daymean_stopzone']:.4f} | {dm['pearson_r_stopzone']:+.3f} | {cm['rmse_10s_daymean_stopzone']:.4f} | {cm['vs_4h_const_daymean_stopzone_pct']:+.2f}% | {cm['pearson_r_stopzone']:+.3f} | {cm['extra_unadmitted_vs_ctm_stream_veh']:.1f} |")
    add("")

    # =========================================================================
    # SUPPLEMENTARY NOTE 5: Same-Target, Same-Clock Online Bridge (3,820 Runs)
    # =========================================================================
    add("## Supplementary Note 5: Same-target, same-clock online forecast-to-control loop")
    add("")
    r3 = st["v10_r3_same_clock_bridge"]
    add("Every event is a real registered physical lane blockage in Salt Lake City 700 East (1–3 lanes blocked, $\\Delta \\in [60, 540]$ s). Twenty strictly causal detector features computed at $t_{\\mathrm{issue}} = t_0 + 60$ s forecast $\\max_{t > t_{\\mathrm{issue}}} \\rho_{\\mathrm{crit}}(t) \\ge 0.65$ (prevalence: 45/180 = 25.0% train, 28/120 = 23.3% calibration, 30/100 = 30.0% nominal test, 30/100 = 30.0% $+15\\%$ surge test). The causal clearance exit (`CausalClearanceDetector`) triggers cleanly via detector recovery on 200/200 held-out incidents (0 safety-cap stalls; median lag $-5.0$ to $-6.0$ s relative to physical reopening).")
    add("")
    add("### Online classifier & delayed Mondrian ACI coverage (200 held-out test blockages)")
    add("")
    fc = r3["forecast_and_aci"]
    lr = fc["discrimination_and_calibration"]["logreg_l2"]
    gb = fc["discrimination_and_calibration"]["gbdt_stumps"]
    add(f"- **L2 Logistic Regression (`L-BFGS-B`):** overall AUROC **{lr['overall']['auroc']:.4f}** (AUPRC {lr['overall']['auprc']:.4f}, ECE {lr['overall']['ece']:.4f}, Brier {lr['overall']['brier']:.4f}); nominal {lr['test_nominal']['auroc']:.4f}; $+15\\%$ surge {lr['test_surge_15pct']['auroc']:.4f}.")
    add(f"- **Boosted Stumps (depth 1):** overall AUROC {gb['overall']['auroc']:.4f} (AUPRC {gb['overall']['auprc']:.4f}, ECE {gb['overall']['ece']:.4f}, Brier {gb['overall']['brier']:.4f}); nominal {gb['test_nominal']['auroc']:.4f}; $+15\\%$ surge {gb['test_surge_15pct']['auroc']:.4f}.")
    add("")
    add("| Calibration variant | Marg. | Pos. all | Pos. nom. | Pos. surge | Neg. | Abstain | `{1}` | PPV | Empty |")
    add("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    cv_all = fc["conformal_variants_logreg"]
    for ck, cl in (
        ("static_mondrian_g00", "Static Mondrian ($\\gamma=0$)"),
        ("delayed_aci_ref_g02", "Delayed ACI ref. ($\\gamma=0.02$)"),
        ("delayed_aci_ref_g05", "Delayed ACI ref. ($\\gamma=0.05$)"),
        ("delayed_aci_action_censored_g02", "Action-cens. ACI ($\\gamma=0.02$)"),
    ):
        ov = cv_all[ck]["overall"]
        nm = cv_all[ck]["test_nominal"]
        sg = cv_all[ck]["test_surge_15pct"]
        ab = ov.get("frac_ambig_01", ov.get("frac_abstain_01", 1.0 - ov["frac_single_1"] - ov.get("frac_single_0", 0.0) - ov["frac_empty"]))
        add(f"| {cl} | {100*ov['marginal_coverage']:.1f}% | {100*ov['pos_coverage']:.1f}% | {100*nm['pos_coverage']:.1f}% | {100*sg['pos_coverage']:.1f}% | {100*ov['neg_coverage']:.1f}% | {100*ab:.1f}% | {100*ov['frac_single_1']:.1f}% | {100*ov['ppv_single_1']:.1f}% | {100*ov['frac_empty']:.1f}% |")
    add("")

    add("### Pure $2 \\times 2$ single-incident counterfactuals (200 real blockages; causal & oracle exit)")
    add("")
    add("| Cell (exit) | Trigger | Act | PPV | $\\Delta$ (veh-h) | 95% CI | $\\Delta$ % | $Y=0$ | $Y=1$ |")
    add("|---|---|---:|---:|---:|---|---:|---:|---:|")
    f2 = r3["factorial_2x2_single_incident_200"]
    for ck in ("b0_FixedHold_Causal", "b0_SA_WH_Dir_Causal", "b20_FixedHold_Causal", "b20_SA_WH_Dir_Causal", "b0_SA_WH_Dir_OracleExit", "b20_FixedHold_OracleExit"):
        c_short = ck.replace("_Causal", " (c)").replace("_OracleExit", " (o)").replace("_", " ")
        for tk in ("Always_Meter", "NoAbstain_AllNonZero_ACI", "Static_Mondrian_1", "Delayed_ACI_Ref_g02_1", "Delayed_ACI_ActionCensored_g02_1", "EqualRate_Prob_MatchedTest", "LabelOracle_SameRule"):
            sa = f2[ck][tk]["slices"]["all_200"]
            s0 = f2[ck][tk]["slices"]["y0_real_nonprop"]["vs_baseline_pos_vehh"]["diff_mean"]
            s1 = f2[ck][tk]["slices"]["y1_real_prop"]["vs_baseline_pos_vehh"]["diff_mean"]
            vb = sa["vs_baseline_pos_vehh"]
            t_short = (
                tk.replace("Delayed_ACI_Ref_g02_1", "Delayed ACI {1}")
                .replace("Delayed_ACI_ActionCensored_g02_1", "Act.-cens. {1}")
                .replace("NoAbstain_AllNonZero_ACI", "No-abstain")
                .replace("EqualRate_Prob_MatchedTest", "Eq.-rate prob.")
                .replace("LabelOracle_SameRule", "Label oracle")
                .replace("Static_Mondrian_1", "Static {1}")
                .replace("_", " ")
            )
            ppv_s = f"{100*sa['ppv']:.1f}%" if sa["ppv"] is not None else "NA"
            add(f"| {c_short} | {t_short} | {sa['n_acted']} | {ppv_s} | {vb['diff_mean']:+.2f} | {fmt_ci(vb['diff_mean_pct_boot_95ci'], 1, True)} | {vb['pct_change_of_mean']:+.1f}% | {s0:+.2f} | {s1:+.2f} |")
    add("")

    add("### Unconfounded $2 \\times 2$ factorial contrasts (Always Meter vs Delayed ACI `{1}`)")
    add("")
    add("| Trigger | Contrast | Mean $\\Delta$ (veh-h) | 95% CI | Wilcoxon $P$ |")
    add("|---|---|---:|---|---:|")
    for tr, tl in (("Always_Meter", "Always meter"), ("Delayed_ACI_Ref_g02_1", "Delayed ACI {1}")):
        for k, v in r3["pure_2x2_factorial_contrasts"][tr].items():
            add(f"| {tl} | `{k}` | {v['diff_mean']:+.2f} | {fmt_ci(v['diff_mean_pct_boot_95ci'], 2, True)} | {v['wilcoxon_two_sided_p']:.2e} |")
    add("")

    add("### Continuous 90-min (5,400-s) live-predictor multi-event shifts (40 shifts, 720 runs, 0 collisions)")
    add("")
    add("| Cell | Trigger | Act/120 | $\\Delta$/shift | 95% CI | $\\Delta$/inc. | $>500$ | End halt | Arr. 10m |")
    add("|---|---|---:|---:|---|---:|---|---:|---:|")
    sh = r3["continuous_90min_live_shifts"]["cells_2x2"]
    for ck in ("b0_FixedHold", "b0_SA_WH_Dir", "b20_FixedHold", "b20_SA_WH_Dir"):
        for tk in ("Always_Meter", "EqualRate_Prob", "Live_Conformal_1", "Oracle_TrueLabel"):
            a = sh[ck][tk]["all_40"]
            ps = a["per_shift_vs_base_vehh"]
            pi = a["per_incident_div3_vs_base_vehh"]
            add(f"| {ck.replace('_',' ')} | {tk.replace('_',' ')} | {a['n_acted_total']}/120 | {ps['diff_mean']:+.2f} | {fmt_ci(ps['diff_mean_pct_boot_95ci'], 1, True)} | {pi['diff_mean']:+.2f} | {a['n_gt_500_vehh']}/{a['base_n_gt_500_vehh']} | {a['mean_end_halted_zone']:.1f} | {a['mean_last_10min_arrived']:.0f} |")
    add("")

    add("**Exact within-shift `Live_Conformal_1` update rule.** Within each continuous 90-min shift (3 registered blockages), because singleton actuation `{1}` holds iff $0 \\notin \\hat{C}_i$ (i.e. $\\hat{p}_i > q_{0, \\mathrm{cur}}$), `Live_Conformal_1` maintains a one-sided negative nonconformity level $\\alpha_{0, \\mathrm{live}}$ initialized at $\\alpha = 0.10$ and bounded to $[0.005, 0.50]$ ($\\gamma = 0.02$). At each new blockage alert $t_{\\mathrm{issue}}$, matured **un-metered** prior events ($t \\ge t_0 + 1,200$ s) with observed $Y = 0$ trigger $\\alpha_{0, \\mathrm{live}} \\leftarrow \\mathrm{clip}(\\alpha_{0, \\mathrm{live}} + \\gamma(\\alpha - \\mathbf{1}[\\hat{p}_j > q_{0,j}]),\\, 0.005,\\, 0.50)$ before querying $q_{0, \\mathrm{cur}} = \\mathrm{Quantile}(S_{\\mathrm{cal}}[0],\\, 1 - \\alpha_{0, \\mathrm{live}})$. This is intentionally a causal, action-censored single-class update matching real single-shift deployment without counterfactual peeking.")
    add("")

    add("### Randomized holdout probing and IPW drift repair (Salt Lake City, 1,000 Monte Carlo seeds)")
    add("")
    add("Each `{1}` alert is independently held out un-metered with probability $q \\in [0, 1]$ to observe counterfactual $Y(0)$ while charging baseline unmitigated delay on probed events ($\\gamma = 0.02$, $\\alpha = 0.10$; reference-feedback anchor: 90.5% marg., 92.1% neg., 90.0% surge pos., 21.5% `{1}`, 0.0% empty, 0% Dir $-12.38$, 20% Dir $-14.42$ veh-h).")
    add("")
    add("| Weighting | $q$ | Probes | Marg. | Neg. [5–95%] | Srg+ | `{1}` | PPV | Emp. | 0% Dir | 20% Dir |")
    add("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|")
    q_keep = {0.0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0}
    for wk, wl in (("unweighted_probe", "Unwt ($w=1$)"), ("ipw_unbiased", "IPW ($1/q$)"), ("ipw_clipped_5", "Clip ($\\le 5$)")):
        for row in ipw_slc["frontier"][wk]:
            qv = float(row["q_probe"])
            if qv not in q_keep:
                continue
            if wk != "unweighted_probe" and qv in (0.0, 1.0):
                continue
            mt = row["metrics"]
            dv = row["mean_delta_vehh"]
            neg_s = f"{100*mt['neg_coverage']['mean']:.1f}% [{100*mt['neg_coverage']['p05']:.1f}, {100*mt['neg_coverage']['p95']:.1f}]"
            ppv_s = f"{100*mt['ppv_single_1']['mean']:.1f}%"
            add(f"| {wl} | {100*qv:.0f}% | {mt['n_probed']['mean']:.1f} | {100*mt['marginal_coverage']['mean']:.1f}% | {neg_s} | {100*mt['pos_coverage_surge']['mean']:.1f}% | {100*mt['frac_single_1']['mean']:.1f}% | {ppv_s} | {100*mt['frac_empty']['mean']:.2f}% | {dv['b0_SA_WH_Dir_Causal']['mean']:+.2f} | {dv['b20_SA_WH_Dir_Causal']['mean']:+.2f} |")
    add("")

    add("### Cross-city same-clock transfer: Paris and Barcelona core-IMD (2,800 runs, 0 collisions)")
    add("")
    add("Identical 20-feature causal 60-s protocol (120 train / 80 calibration / 50 nominal test / 50 $+15\\%$ surge test real blockages; 1,400 runs per city; 0 teleports, 0 collisions, 0 safety violations, 100% demand-hash invariance, 100% dual XML reconciliation). Fixed-ladder occupancy thresholds are reported across all four levels; primary threshold is selected strictly on training/calibration splits (Paris: 0.45; Barcelona core-IMD 1,874.9 veh h$^{-1}$: train-only 70th percentile 0.9737 because 95% of events cross 0.65).")
    add("")
    add("| City (runs) | Prev. @0.40 | @0.45 | @0.55 | @0.65 | Primary th. | AUROC (nom / srg) | ECE |")
    add("|---|---:|---:|---:|---:|---|---:|---:|")
    for ck, cl in (("paris_bsg_osm", "Paris 870"), ("barcelona_imd_1875", "BCN 1,875")):
        cv = mc["cities"][ck]
        pb = cv["prevalence_by_threshold"]
        lg = cv["logreg_60s"]
        add(f"| {cl} ({cv['total_runs']:,}) | {100*pb['0.40']['test_all']:.0f}% | {100*pb['0.45']['test_all']:.0f}% | {100*pb['0.55']['test_all']:.0f}% | {100*pb['0.65']['test_all']:.0f}% | `{cv['primary_spill_threshold']}` | {lg['overall']['auroc']:.4f} ({lg['test_nominal']['auroc']:.3f}/{lg['test_surge_15pct']['auroc']:.3f}) | {lg['overall']['ece']:.4f} |")
    add("")
    add("| City | Calibration variant | Marg. | Pos. | Neg. | Abst. | `{1}` | Acted | PPV | Emp. |")
    add("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for ck, cl in (("paris_bsg_osm", "Paris"), ("barcelona_imd_1875", "BCN")):
        cf = mc["cities"][ck]["conformal"]
        for vk, vl in (
            ("static_g00", "Static ($\\gamma=0$)"),
            ("delayed_aci_ref_g02", "Ref. ACI ($\\gamma=0.02$)"),
            ("action_censored_g02", "Act.-cens. ($q=0$)"),
            ("ipw_probe20_g02_mc500", "IPW probe ($q=20\\%$)"),
        ):
            vv = cf[vk]
            add(f"| {cl} | {vl} | {100*vv['marginal_coverage']:.1f}% | {100*vv['pos_coverage_all']:.1f}% | {100*vv['neg_coverage']:.1f}% | {100*vv['frac_abstain_01']:.1f}% | {100*vv['frac_single_1']:.1f}% | {100*vv['frac_actually_acted']:.1f}% | {100*vv['ppv_single_1']:.1f}% | {100*vv['frac_empty']:.1f}% |")
    add("")
    add("| City & byp. | Policy | Alw. $\\Delta$ (veh-h) | Alw. % [95% CI] | ACI `{1}` $\\Delta$ | Oracle $\\Delta$ | $Y=0$ | Cap/100 (lag) |")
    add("|---|---|---:|---|---:|---:|---:|---|")
    for ck, cl in (("paris_bsg_osm", "Paris"), ("barcelona_imd_1875", "BCN")):
        ct = mc["cities"][ck]["counterfactuals_100_test"]
        ex = mc["cities"][ck]["causal_exit_audit"]
        for bp, bl in (("b0", "0%"), ("b20", "20%")):
            for pk, pl in (("NoHold_Causal", "NoHold"), ("FixedHold_Causal", "FixedHold"), ("SA_WH_Causal", "SA-WH")):
                key = f"{bp}_{pk}"
                alw = ct[key]["Always_Meter"]
                aci = ct[key]["Delayed_ACI_Ref_1"]
                orc = ct[key]["Label_Oracle"]
                y0d = ct[key]["y0_always_diff"]
                einfo = ex[key]
                cap_n = einfo["reasons"].get("safety_cap", 0)
                add(f"| {cl} {bl} | {pl} | {alw['diff_mean']:+.2f} | {alw['pct_mean']:+.2f}% {fmt_ci(alw['pct_ci95'], 1, True)} | {aci['diff_mean']:+.2f} | {orc['diff_mean']:+.2f} | {y0d:+.2f} | {cap_n} ({einfo['median_lag_s']:+.0f}s) |")
            for pk, pl in (("Varaiya_Exact", "Var. exact"), ("Gregoire_Exact", "Grég. exact")):
                key = f"{bp}_{pk}"
                alw = ct[key]["Always_Active"]
                add(f"| {cl} {bl} | {pl} | {alw['diff_mean']:+.2f} | {alw['pct_mean']:+.2f}% {fmt_ci(alw['pct_ci95'], 1, True)} | — | — | — | — |")
    add("")

    # =========================================================================
    # SUPPLEMENTARY NOTE 6: Complete 40-City Boeing (2025) Global OSM Table
    # =========================================================================
    add("## Supplementary Note 6: Complete 40-city Boeing-aligned OpenStreetMap morphology projection")
    add("")
    add("Every city core spans $4.0 \\times 4.0$ km around the city download center in local UTM projection. Following Boeing (2025), 25-m spatial intersection clusters are split into separate logical intersections whenever their shortest arterial graph path exceeds 40 m (preserving 911 grade-separated overpasses globally). All arterial polylines (`trunk`, `primary`, `secondary`, `tertiary` and links; `motorway` excluded) are strictly clipped via Liang–Barsky intersection (2,398 clipped segments), pruning degree-1 boundary stubs before tracing block chains. Note that this atlas is a **geometric projection** rather than a 40-city traffic microsimulation; Nairobi lacks sufficient mapped OSM traffic signals for $L_{\\mathrm{sig}}$, and Johannesburg's sparse central major-arterial ring yields an outlier $L_{\\mathrm{major}} = 1,022.2$ m.")
    add("")
    gs = om["global_summary"]
    add(f"**Global totals:** $L_{{\\mathrm{{all}}}} = {gs['all_total_blocks_pooled']:,}$ blocks (40/40 cities; equal-city / pooled medians {gs['all_city_median_of_medians_L_m']:.1f} / {gs['all_block_pooled_median_L_m']:.1f} m); $L_{{\\mathrm{{sig}}}} = {gs['signals_total_blocks_pooled']:,}$ blocks (39/40 cities; {gs['signals_city_median_of_medians_L_m']:.1f} / {gs['signals_block_pooled_median_L_m']:.1f} m); $L_{{\\mathrm{{major}}}} = {gs['major_total_blocks_pooled']:,}$ blocks (40/40 cities; {gs['major_city_median_of_medians_L_m']:.1f} / {gs['major_block_pooled_median_L_m']:.1f} m).")
    add("")
    add("| City | Region | $n_{\\mathrm{all}}$ | $L_{\\mathrm{all}}$ | $L_{\\mathrm{sig}}$ | $n_{\\mathrm{maj}}$ | $L_{\\mathrm{maj}}$ | Splits | $t_{\\mathrm{clr}}/C$ |")
    add("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for c in sorted(om["cities"], key=lambda x: (-x["major_arterial_crossings"]["median_L_m"], x["name"])):
        la = c["all_arterial_crossings"]
        ls = c["mapped_signal_spacing"]
        lm = c["major_arterial_crossings"]
        ls_str = f"{ls['median_L_m']:.1f}" if ls.get("n_blocks", 0) > 0 and ls.get("median_L_m") is not None else "insuff."
        ov_sp = la.get("n_overpass_splits_added", 0)
        tc_c = lm.get("t_clr_over_C_sens", {}).get("w40_C90")
        tc_s = f"{tc_c:.2f}" if isinstance(tc_c, (int, float)) else "—"
        star = "*" if c.get("sumo_anchor") else ""
        add(f"| {c['name']}{star} | {c['region']} | {la['n_blocks']} | {la['median_L_m']:.1f} | {ls_str} | {lm['n_blocks']} | {lm['median_L_m']:.1f} | {ov_sp} | {tc_s} |")
    add("")

    add("### Regional band shares: equal-city weight vs block-pooled")
    add("")
    add("| Region ($n$) | $L_{\\mathrm{all}}$ med. (m) | Eq. $L_{\\mathrm{all}} <140$ m | $L_{\\mathrm{maj}}$ med. (m) | Eq. $L_{\\mathrm{maj}} \\ge 260$ m | Pooled $L_{\\mathrm{maj}} \\ge 260$ m |")
    add("|---|---:|---:|---:|---:|---:|")
    for reg, rv in sorted(om["regional_summary"].items()):
        add(f"| {reg} ({rv['n_cities']}) | {rv['all_city_median_of_medians_L_m']:.1f} | {100*rv['all_city_equal_weight_shares']['lt_140m']:.1f}% | {rv['major_city_median_of_medians_L_m']:.1f} | {100*rv['major_city_equal_weight_shares']['ge_260m']:.1f}% | {100*rv['major_block_pooled_shares']['ge_260m']:.1f}% |")
    add("")

    # =========================================================================
    # SUPPLEMENTARY NOTE 7: Auxiliary 1,000-Run Exogenous-Alert Stress Test
    # =========================================================================
    add("## Supplementary Note 7: Auxiliary 1,000-run exogenous-alert stress-test audit")
    add("")
    add("An earlier 1,000-run closed-loop experiment (100 paired 90-min shifts $\\times$ 5 trigger arms $\\times$ 2 control modes; 3,000 alert slots; 0 teleports, 0 collisions, 100% demand-hash invariance) injected pre-sampled exogenous confusion strings from California's delayed Mondrian ACI matrix, with negative slots representing incident-free roads and positive slots representing 420–480 s blockages under a 30-s lag. Because it mixes cross-domain alert probabilities with a distinct blockage target and its temporary raw XML files were cleared immediately during that earlier execution, it is strictly reclassified as an **auxiliary exogenous-alert stress test** rather than the primary closed-loop bridge (Supplementary Note 5). Below we report unit-consistent per-shift and per-alert means alongside exact 10,000-resample percentile bootstrap 95% CIs:")
    add("")
    add("| Mode | Trigger | $\\Delta$/shift | Shift 95% CI | $\\Delta$/alert | Alert 95% CI | $>500$ |")
    add("|---|---|---:|---|---:|---|---|")
    aux = st["v9_closed_loop_readonly_audit"]["unit_corrected_vs_baseline"]
    for mk, mv in sorted(aux.items()):
        m_short = "20% FixedHold" if "bypass20" in mk else "0% SA-WH Dir"
        for pk, pv in sorted(mv.items()):
            shs = pv["per_shift_vehh"]
            als = pv["per_alert_slot_div3_vehh"]
            p_short = (
                pk.replace("Conformal_Abstain_Singleton1", "Conformal {1}")
                .replace("NoAbstain_ActOn_1_or_01", "No-abstain")
                .replace("Oracle_PerfectForesight", "Oracle")
                .replace("Uncalibrated_AlwaysMeter", "Always meter")
            )
            add(f"| {m_short} | {p_short} | {shs['diff_mean']:+.2f} | {fmt_ci(shs['diff_mean_pct_boot_95ci'], 1, True)} | {als['diff_mean']:+.2f} | {fmt_ci(als['diff_mean_pct_boot_95ci'], 1, True)} | {pv['n_gt_500_vehh']}/{pv['base_n_gt_500_vehh']} |")
    add("")

    OUT_SI.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT_SI} ({len(lines)} lines, {OUT_SI.stat().st_size:,} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
