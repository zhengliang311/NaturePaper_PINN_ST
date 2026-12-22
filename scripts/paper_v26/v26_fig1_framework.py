#!/usr/bin/env python3
"""Nature Portfolio Figure 1 builder for Nature Cities v26.0.

Macro-narrative, visual story, research questions (Q1->Q2->Q3), multi-scale methodological
architecture, and headline mechanism synthesis (active metering headroom vs guard saturation)
in a single full-width Nature Cities overview figure (7.35 x 7.75 in, 300 dpi, vector PDF).
"""

from __future__ import annotations

from typing import Any
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle
import numpy as np


def _rbox(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    fc: str,
    ec: str,
    lw: float = 0.85,
    pad: float = 0.08,
    alpha: float = 1.0,
    zorder: int = 2,
) -> None:
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle=f"round,pad={pad},rounding_size=0.14",
            facecolor=fc,
            edgecolor=ec,
            linewidth=lw,
            alpha=alpha,
            zorder=zorder,
        )
    )


def _arrow(
    ax,
    p0: tuple[float, float],
    p1: tuple[float, float],
    color: str = "#334155",
    lw: float = 1.15,
    rad: float = 0.0,
    style: str = "-|>",
    ms: float = 8.0,
    zorder: int = 5,
    ls: str = "-",
) -> None:
    ax.add_patch(
        FancyArrowPatch(
            p0,
            p1,
            arrowstyle=style,
            mutation_scale=ms,
            color=color,
            linewidth=lw,
            linestyle=ls,
            connectionstyle=f"arc3,rad={rad}",
            zorder=zorder,
        )
    )


def build_fig1(mod: Any) -> None:
    """Fig. 1: Urban spillback problem, decoupled clocks, 4-stage methodology & mechanism synthesis."""
    fn = "Source_Data_Fig1.csv"
    c1_14 = mod.load_json(mod.EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    v23_aud = mod.load_json(mod.EV23 / "v23_deterministic_audit.json")
    v24_1 = mod.load_json(mod.EV24 / "v24_1_bcn_path_ab_summary.json")
    v25_aud = mod.load_json(mod.EV25 / "v25_zero_sim_and_readonly_audit.json")
    v25_1 = mod.load_json(mod.EV25 / "v25_1_armB_and_true_cont_summary.json")
    v25_2 = mod.load_json(mod.EV25 / "v25_2_oos_transfer_and_sensor_summary.json")

    # Dynamically extract verified headline metrics
    bcn_tot = float(c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]["total_diff"]["mean"])
    bcn_in = float(c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]["sp_jpos_in"]["mean"])
    bcn_po = float(c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]["sp_jpos_post"]["mean"])
    bcn_sp_in_cc = float(c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["single_probe_by_class_in"]["crit_cross"]["mean"])
    bcn_sp_in_ma = float(c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["single_probe_by_class_in"]["main_affected"]["mean"])
    bcn_lat = float(c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]["sp_cohort_post"]["mean"])
    bcn_lat_ma = float(v24_1["path_b_cross_table_post_window_4x3"]["main_affected"]["post_win"]["mean"])
    bcn_lat_cc = float(v24_1["path_b_cross_table_post_window_4x3"]["crit_cross"]["post_win"]["mean"])
    pc_bcn = v25_aud["path_c_per_probe_join"]["bcn1875_b0"]
    pre70_m = float(pc_bcn["shift_avg_20hist_stats"]["pre70_full"]["mean"])
    pre70_sh = float(pc_bcn["share_of_single_probe_full_pct"]["pre70"])
    unr_m = float(pc_bcn["shift_avg_20hist_stats"]["unresolved_full"]["mean"])
    unr_rat = float(pc_bcn["per_probe_mean_vehh"]["ratio_unr_over_pre"])
    off_p = v25_aud["bcn_v24_1_persistence_excl_counts_and_v14_recon"]["signal_offset_persistence"]
    n_off_1 = int(off_p["n_first_cycle_nonzero"])
    n_off_all = int(off_p["n_all_post_cutoff_cycles_nonzero"])

    b1 = v25_1["strata"]["bcn1875_b0"]
    s0 = v25_1["strata"]["slc_b0"]
    s2 = v25_1["strata"]["slc_b20"]
    o0 = v25_2["strata"]["bcn1875_b0_oos"]
    o20 = v25_2["strata"]["bcn1875_b20_oos"]

    b1_gp = float(b1["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]["mean"])
    b1_bp = float(b1["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]["mean"])
    b1_gb = float(b1["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]["mean"])
    b1_ga = float(b1["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]["mean"])
    b1_ga_classes = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["classes"]
    b1_ga_sim_pos = sum(c["sim_ci95_bonf_full"][0] > 0 for c in b1_ga_classes.values())
    b1_rec = float(b1["fieller_surcharge_recovery_G"]["point_pct"])
    b1_dg = b1["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    b1_sg = float(b1["shift_exec_green_delta_G_minus_P_s"]["mean"])

    o0_gp = float(o0["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]["mean"])
    o0_rec = float(o0["fieller_surcharge_recovery_G"]["point_pct"])
    o0_np = float(o0["paired_contrasts_20hist"]["SensorNoise_minus_Aug_IPW20"]["total"]["mean"])
    o0_ng = float(o0["paired_contrasts_20hist"]["SensorNoise_minus_Cond_Gated"]["total"]["mean"])
    o0_nrec = float(o0["fieller_surcharge_recovery_G_noisy"]["point_pct"])
    o20_gp = float(o20["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]["mean"])
    o20_rec = float(o20["fieller_surcharge_recovery_G"]["point_pct"])
    exact_rec = (b1_rec, o0_rec, o20_rec)

    s0_gp = float(s0["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]["mean"])
    s2_gp = float(s2["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]["mean"])
    s0_dg = s0["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    s2_dg = s2["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    s0_cov = float(s0_dg["coverage_4worlds"]["world_true_online_pi_cont"]["neg_pooled_pct"])
    s2_cov = float(s2_dg["coverage_4worlds"]["world_true_online_pi_cont"]["neg_pooled_pct"])

    s2_pa = v23_aud["stage2_singleton_alert_pre_act_table"]["bcn1875_b0"]

    fig = plt.figure(figsize=(7.35, 7.80))
    gs = GridSpec(3, 1, figure=fig, height_ratios=[1.28, 0.96, 0.98], hspace=0.14)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # =========================================================================
    # PANEL A: Urban Corridor Mechanism & Decoupled Clocks (Q1 -> Q2 -> Q3)
    # =========================================================================
    ax_a = fig.add_subplot(gs[0])
    mod.panel_tag(ax_a, "a", dx=-0.025, dy=1.01)
    ax_a.set_xlim(0.0, 20.0)
    ax_a.set_ylim(0.0, 9.6)
    ax_a.axis("off")

    ax_a.text(
        10.0, 9.35,
        "Urban queue-spillback dilemma: information observability decouples from when and where travellers pay",
        ha="center", va="center", fontsize=7.6, fontweight="bold", color="#0F172A",
    )

    # Outer soft frame for corridor schematic (top sub-band y = 4.65..8.95)
    _rbox(ax_a, 0.20, 4.68, 19.60, 4.28, fc="#F8FAFC", ec="#CBD5E1", lw=0.75, pad=0.06, zorder=1)
    ax_a.text(0.48, 8.70, "1. Signalized arterial corridor under localized supply loss", ha="left", va="center", fontsize=6.25, fontweight="bold", color=mod.C_NAVY, zorder=3)

    # Roadway geometry (horizontal arterial y = 6.08..7.14 + 3 vertical cross-streets at x=3.8, 11.4, 17.5)
    ax_a.add_patch(Rectangle((0.55, 6.08), 18.85, 1.06, fc="#E2E8F0", ec="#94A3B8", lw=0.65, zorder=2))
    ax_a.plot([0.65, 19.30], [6.61, 6.61], color="white", lw=0.9, ls="--", zorder=3)
    for cx, clbl, ccol, csub in (
        (3.8, "Upstream\ncross-street", mod.C_PURPLE, ""),
        (11.4, "Critical\ncross-street", mod.C_CORAL, "Blocked by\nspillback queue"),
        (17.5, "Downstream\nblockage", "#991B1B", "Localized supply\nloss $[t_0, t_c)$"),
    ):
        ax_a.add_patch(Rectangle((cx - 0.58, 5.40), 1.16, 2.50, fc="#E2E8F0", ec="#94A3B8", lw=0.6, zorder=2))
        ax_a.add_patch(Rectangle((cx - 0.58, 6.08), 1.16, 1.06, fc="#CBD5E1", ec="none", zorder=2.5))
        _rbox(ax_a, cx - 0.76, 4.98, 1.52, 0.84, fc="#E2E8F0", ec="#94A3B8", lw=0.6, pad=0.05, zorder=3)
        ax_a.text(cx, 5.40, clbl, ha="center", va="center", fontsize=5.85, fontweight="bold", color=ccol, linespacing=1.25, zorder=4)
        if csub:
            ax_a.text(cx, 8.32, csub, ha="center", va="center", fontsize=5.00, color="#334155", zorder=4)

    # Traffic flow direction arrow (left -> right)
    _arrow(ax_a, (0.85, 6.61), (2.75, 6.61), color=mod.C_NAVY, lw=1.4, ms=8.5, zorder=5)
    ax_a.text(1.70, 7.62, "Affected arterial\n(inflow $q_{\\mathrm{in}}$)", ha="center", va="center", fontsize=5.15, fontweight="bold", color=mod.C_NAVY, zorder=4)

    # Metering signal badge at upstream junction (x = 3.8)
    _rbox(ax_a, 2.75, 7.36, 2.10, 0.72, fc="#DBEAFE", ec=mod.C_BLUE, lw=0.8, pad=0.04, zorder=5)
    ax_a.text(3.80, 7.72, "Upstream metering\n(guard $\\rho_{\\mathrm{up}}^{\\mathrm{lag}}$)", ha="center", va="center", fontsize=4.95, fontweight="bold", color=mod.C_NAVY, linespacing=1.18, zorder=6)

    # Connected slow-vehicle queue growing UPSTREAM (right -> left from x=16.7 to x=12.1)
    q_xs = np.linspace(12.25, 16.55, 8)
    for qx in q_xs:
        ax_a.add_patch(FancyBboxPatch((qx - 0.20, 6.22), 0.38, 0.30, boxstyle="round,pad=0.02", fc=mod.C_CORAL, ec="#7F1D1D", lw=0.5, zorder=5))
        ax_a.add_patch(FancyBboxPatch((qx - 0.16, 6.68), 0.38, 0.30, boxstyle="round,pad=0.02", fc="#EA580C", ec="#7C2D12", lw=0.5, zorder=5))
    # Upstream queue wave arrow (right -> left)
    _arrow(ax_a, (16.60, 7.46), (12.15, 7.46), color=mod.C_CORAL, lw=1.55, ms=9.5, zorder=6)
    ax_a.text(14.38, 7.72, "Queue tail grows upstream ($s$; link $L$)", ha="center", va="bottom", fontsize=5.25, fontweight="bold", color=mod.C_CORAL, zorder=6)

    # Downstream blockage hazard icon at x=17.5
    ax_a.add_patch(Rectangle((17.08, 6.20), 0.84, 0.82, fc="#FEE2E2", ec="#DC2626", lw=1.1, hatch="///", zorder=6))
    ax_a.text(17.50, 6.61, "×", ha="center", va="center", fontsize=10.0, fontweight="bold", color="#991B1B", zorder=7)

    # Storage space & 3 Q badges on corridor
    _rbox(ax_a, 4.85, 4.98, 5.50, 0.84, fc="#FEF3C7", ec=mod.C_AMBER, lw=0.8, pad=0.05, zorder=5)
    ax_a.text(7.60, 5.40, "Q2: Withholding metering (probing) reveals unmetered\noutcome—yet 37/44 probes cross BEFORE enablement", ha="center", va="center", fontsize=5.05, fontweight="bold", color="#78350F", zorder=6)

    _rbox(ax_a, 12.45, 4.98, 4.00, 0.84, fc="#FEE2E2", ec=mod.C_CORAL, lw=0.8, pad=0.05, zorder=5)
    ax_a.text(14.45, 5.40, "Q1: Queue extends past reopening\nif $\\Phi < 1$ and $\\Psi = \\Phi + s/w > 1$", ha="center", va="center", fontsize=5.05, fontweight="bold", color="#7F1D1D", zorder=6)

    # Metering arrow connecting upstream signal to critical link
    _arrow(ax_a, (4.92, 7.56), (10.65, 7.56), color=mod.C_TEAL, lw=1.25, ms=8.5, ls="--", zorder=5)
    ax_a.text(7.78, 7.80, "Q3: Metering curbs inflow ($\\rho_{\\mathrm{up}}^{\\mathrm{lag}} < 0.65$)", ha="center", va="bottom", fontsize=5.10, fontweight="bold", color=mod.C_TEAL, zorder=6)

    # Bottom sub-band of Panel a: Decoupled Clocks Timeline (y = 0.15..4.42)
    _rbox(ax_a, 0.20, 0.18, 19.60, 4.22, fc="white", ec="#CBD5E1", lw=0.75, pad=0.06, zorder=1)
    ax_a.text(0.50, 4.10, "2. Decoupled event-relative information clock vs full-shift delay accrual (non-uniform scale; Barcelona 0% benchmark)", ha="left", va="center", fontsize=6.15, fontweight="bold", color=mod.C_NAVY, zorder=3)

    t_bands = [
        (0.55, 3.15, "#FEE2E2", mod.C_CORAL, "Blockage onset\n$[0, +60]$ s\n10-s features"),
        (3.15, 7.65, "#FFEDD5", mod.C_AMBER, f"Pre-actuation gap $(+60, +70]$ s\n{s2_pa['aug_ipw20_probed_pre_act']}/{s2_pa['aug_ipw20_probed_total']} probes ({s2_pa['aug_ipw20_singleton_alerts_pre_act']}/{s2_pa['aug_ipw20_singleton_alerts_total']} {{1}})\nalready hit → avoidable!"),
        (7.65, 13.15, "#DBEAFE", mod.C_BLUE, f"Active metering & obs. $(+70, +1{{,}}200]$ s\nIn-window single-probe: $+{bcn_in:.2f}$\n(crit. cross $+{bcn_sp_in_cc:.2f}$ vs art. $+{bcn_sp_in_ma:.2f}$)"),
        (13.15, 19.45, "#F3E8FF", mod.C_PURPLE, f"Post-observation carryover $(t_2, H]$: $+1{{,}}200$ s to $5{{,}}400$ s\nPost-window: $+{bcn_po:.2f}$ | later dep. $+{bcn_lat:.2f}$\n($+{bcn_lat_ma:.2f}$ art., $+{bcn_lat_cc:.2f}$ crit.; {n_off_1}/44 offset)"),
    ]
    for bx0, bx1, fc, ec, btxt in t_bands:
        ax_a.add_patch(Rectangle((bx0, 1.72), bx1 - bx0, 1.66, fc=fc, ec=ec, lw=0.90, alpha=0.90, zorder=3))
        ax_a.text(0.5 * (bx0 + bx1), 2.55, btxt, ha="center", va="center", fontsize=5.10, fontweight="bold", color="#0F172A", linespacing=1.28, zorder=4)

    # Observation window bracket
    ax_a.plot([3.15, 3.15, 13.15, 13.15], [3.43, 3.63, 3.63, 3.43], color=mod.C_NAVY, lw=0.9, zorder=4)
    ax_a.text(8.15, 3.68, "Label observation window $(t_1, t_2] = (+60, +1{,}200]$ s", ha="center", va="bottom", fontsize=5.15, fontweight="bold", color=mod.C_NAVY, zorder=4)

    # Milestones
    for mx, ml in (
        (0.55, "$t_0$ (0 s)"),
        (3.15, "$+60$ s issue"),
        (7.65, "$+70$ s enable"),
        (13.15, "$+1{,}200$ s cutoff"),
        (19.45, "$H = 5{,}400$ s"),
    ):
        ax_a.plot([mx, mx], [1.55, 3.38], color="#0F172A", lw=0.85, zorder=5)
        ax_a.scatter([mx], [1.72], s=18, color="#0F172A", zorder=6)
        ha_m = "left" if mx < 1.0 else ("right" if mx > 19.0 else "center")
        ax_a.text(mx, 1.48, ml, ha=ha_m, va="top", fontsize=5.05, fontweight="bold", color="#0F172A", zorder=5)

    # Full-shift bar
    _rbox(ax_a, 0.55, 0.34, 18.90, 0.62, fc="#E2E8F0", ec=mod.C_NAVY, lw=0.95, pad=0.04, zorder=3)
    ax_a.text(
        10.0, 0.65,
        f"Full-shift accrual ($0 \\to 5{{,}}400$ s): Unconditional probing vs censored = $+{bcn_tot:.2f}$ veh-h/shift  |  "
        f"Single-probe split: 37 pre-70 s = $+{pre70_m:.2f}$ ({pre70_sh:.1f}%) vs 7 unresolved = $+{unr_m:.2f}$ ({unr_rat:.2f}×/probe)",
        ha="center", va="center", fontsize=5.20, fontweight="bold", color=mod.C_NAVY, zorder=4,
    )

    # =========================================================================
    # PANEL B: Multi-Scale Research Architecture & Honest Evidence Boundaries
    # =========================================================================
    ax_b = fig.add_subplot(gs[1])
    mod.panel_tag(ax_b, "b", dx=-0.025, dy=1.03)
    ax_b.set_xlim(0.0, 20.0)
    ax_b.set_ylim(0.0, 7.2)
    ax_b.axis("off")

    ax_b.text(
        10.0, 6.92,
        "Multi-scale research design linking analytical bounds, five field archives and pre-registered closed-loop counterfactuals",
        ha="center", va="center", fontsize=7.3, fontweight="bold", color="#0F172A",
    )

    stages = [
        (
            0.25, "#EFF6FF", mod.C_NAVY, "Stage 1 · Kinematics (Q1)",
            "Two-front reach & shadow\n• Reach $\\Phi = (x_0+s\\Delta)/L$\n• Shadow $\\Psi = \\Phi + s/w$\n• Signal slope $\\bar{w}_{\\mathrm{sec}} < \\gamma w$\n• 30 Lean 4 algebraic checks\n  (incl. Prop. 30 cond. IPW)",
            "Output: falsifiable bounds\n(Fig. 2a; Table S1)",
        ),
        (
            5.20, "#F0FDFA", mod.C_TEAL, "Stage 2 · Field archives (Q1–Q2)",
            "Five observational records\n• NGSIM 0.1-s (148 PT; 246 LK)\n• UDOT 5,471 cycles (CTM/LTM)\n• CA 72,348 inc. & $2^{29}$ bounds\n• Paris 1-h & Austin 15-min\n• 40-city OSM context (14,204)",
            "Scope: propagation & detection\n(Figs. 2–3, S1; Tables S2–S3)",
        ),
        (
            10.15, "#FFF7ED", mod.C_AMBER, "Stage 3 · Corridors (Q2–Q3)",
            "Three mapped SUMO networks\n• SLC (402 m), BCN (151 m),\n  Paris (202 m, stopped 199/200)\n• Pressure & 2×2 demand/exit\n• 3-world prefix counterfactuals:\n  $\\bar{0}$, fixed $\\pi_0$, live $\\pi_{>i}^{\\mathrm{online}}$",
            "Output: 37/7 cost & 4×3 burden\n(Figs. 4–5, 6b; Tables S4–S8)",
        ),
        (
            15.10, "#FAF5FF", mod.C_PURPLE, "Stage 4 · Closed-loop (Q3)",
            "Pre-registered mechanism & OOS\n• Cancel-only split (60 hist.):\n  $(G-P) = (B-P) + (G-B)$\n• 40 unseen BCN histories:\n  0%, 5-s noisy sensor, 20% OSM\n• Symmetric audit vs Always ($A$)",
            "Output: gating boundary & rule\n(Fig. 6, Table 1; Tables S9–S10)",
        ),
    ]
    card_w = 4.60
    for idx_s, (sx, fc, ec, title, body, foot) in enumerate(stages):
        _rbox(ax_b, sx, 0.25, card_w, 6.18, fc=fc, ec=ec, lw=1.05, pad=0.06, zorder=2)
        # Header band
        ax_b.add_patch(FancyBboxPatch((sx + 0.04, 5.42), card_w - 0.08, 0.96, boxstyle="round,pad=0.04,rounding_size=0.10", fc=ec, ec="none", zorder=3))
        ax_b.text(sx + card_w / 2, 5.90, title, ha="center", va="center", fontsize=5.85, fontweight="bold", color="white", zorder=4)
        # Body text
        ax_b.text(sx + 0.22, 3.45, body, ha="left", va="center", fontsize=5.15, color="#1E293B", linespacing=1.34, zorder=4)
        # Footer strip
        ax_b.plot([sx + 0.16, sx + card_w - 0.16], [1.40, 1.40], color=ec, lw=0.65, alpha=0.55, zorder=3)
        ax_b.text(sx + card_w / 2, 0.80, foot, ha="center", va="center", fontsize=5.05, fontweight="bold", color=ec, linespacing=1.22, zorder=4)
        if idx_s < 3:
            _arrow(ax_b, (sx + card_w + 0.07, 3.35), (stages[idx_s + 1][0] - 0.07, 3.35), color="#475569", lw=1.45, ms=10.0, zorder=6)

    # =========================================================================
    # PANEL C: Core Mechanism Synthesis (Headroom vs Guard Saturation)
    # =========================================================================
    ax_c = fig.add_subplot(gs[2])
    mod.panel_tag(ax_c, "c", dx=-0.025, dy=1.03)
    ax_c.set_xlim(0.0, 20.0)
    ax_c.set_ylim(0.0, 7.2)
    ax_c.axis("off")

    ax_c.text(
        10.0, 6.92,
        "Core mechanism synthesis: pre-actuation gating recovers probing overhead where lagged guards leave headroom",
        ha="center", va="center", fontsize=7.3, fontweight="bold", color="#0F172A",
    )

    # Left Card: Active Headroom Regime (Barcelona in-sample + 40 unseen OOS)
    _rbox(ax_c, 0.25, 0.25, 12.85, 6.20, fc="#F0FDFA", ec=mod.C_TEAL, lw=1.1, pad=0.06, zorder=2)
    ax_c.add_patch(FancyBboxPatch((0.29, 5.45), 12.77, 0.95, boxstyle="round,pad=0.04,rounding_size=0.10", fc=mod.C_TEAL, ec="none", zorder=3))
    ax_c.text(6.675, 5.93, "Regime I · Active metering headroom (Barcelona 0% in-sample & 40 unseen OOS histories)", ha="center", va="center", fontsize=5.85, fontweight="bold", color="white", zorder=4)

    def _u(v: float, dec: int = 2) -> str:
        s = f"{v:+.{dec}f}"
        return s.replace("-", "\u2212")

    # Left half of Regime I: clean horizontal recovery bars
    o0_ga = float(v25_2["strata"]["bcn1875_b0_oos"]["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]["mean"])
    o20_ga = float(v25_2["strata"]["bcn1875_b20_oos"]["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]["mean"])
    bar_items = [
        ("In-sample 0% ($G-P$)", b1_gp, f"{_u(b1_gp)} ({b1_rec:.1f}% rec.)", mod.C_NAVY),
        ("Cancel-only ($B-P$)", b1_bp, f"{_u(b1_bp)} (in-sample 0%)", mod.C_PURPLE),
        ("Unseen 0% OOS ($G-P$)", o0_gp, f"{_u(o0_gp)} ({o0_rec:.1f}% rec.)", mod.C_BLUE),
        ("Unseen 0% noisy ($G_{\\mathrm{noisy}}-P$)", o0_np, f"{_u(o0_np)} ({o0_nrec:.1f}% rec.)", mod.C_TEAL),
        ("Unseen 20% OSM ($G-P$)", o20_gp, f"{_u(o20_gp)} ({o20_rec:.1f}% rec.)", mod.C_AMBER),
    ]
    x_zero = 7.65
    scale_x = 0.24
    ax_c.plot([x_zero, x_zero], [1.90, 5.16], color="#64748B", lw=0.85, ls="--", zorder=3)
    for bi, (blbl, bval, btxt, bcol) in enumerate(bar_items):
        by = 4.86 - bi * 0.62
        bw = abs(bval) * scale_x
        ax_c.add_patch(Rectangle((x_zero - bw, by - 0.19), bw, 0.38, fc=bcol, ec="none", alpha=0.90, zorder=4))
        ax_c.text(0.55, by, blbl, ha="left", va="center", fontsize=5.15, fontweight="bold", color="#0F172A", zorder=5)
        ax_c.text(x_zero + 0.16, by, btxt, ha="left", va="center", fontsize=5.15, fontweight="bold", color=bcol, zorder=5)
    ax_c.text(5.98, 5.10, "← Delay saved (veh-h/shift)", ha="center", va="bottom", fontsize=4.95, color="#475569", zorder=4)

    # Bottom caveat strip inside Regime I (Strong-baseline symmetry!)
    _rbox(ax_c, 0.48, 0.42, 12.39, 1.24, fc="#FEF2F2", ec=mod.C_CORAL, lw=0.8, pad=0.04, zorder=4)
    ax_c.text(
        6.675, 1.04,
        f"In-sample BCN 0%: only {b1_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{b1_dg['n_cancelled_preact_probes']} cancelled probes hit saturated guards "
        f"({b1_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{b1_dg['n_cancelled_preact_probes']} shifted green: {_u(b1_sg, 1)} s/shift).\n"
        f"With exact sensing, cancellation recovers {min(exact_rec):.1f}%–{max(exact_rec):.1f}% ($G-B={b1_gb:.2f}$). "
        f"Noisy sensing recovers {o0_nrec:.1f}% ($G_{{\\mathrm{{noisy}}}}-G={o0_ng:+.2f}$).\n"
        f"Compared with always metering ($G-A$), delay rises $+{b1_ga:.2f}$ in-sample (unseen $+{o0_ga:.2f}$ / $+{o20_ga:.2f}$ veh-h/shift).",
        ha="center", va="center", fontsize=5.30, fontweight="bold", color="#7F1D1D", linespacing=1.22, zorder=5,
    )

    # Right Card: Guard-Saturated Regime & Operational Audit Rule
    _rbox(ax_c, 13.45, 0.25, 6.30, 6.20, fc="#F8FAFC", ec=mod.C_SLATE, lw=1.1, pad=0.06, zorder=2)
    ax_c.add_patch(FancyBboxPatch((13.49, 5.45), 6.22, 0.95, boxstyle="round,pad=0.04,rounding_size=0.10", fc=mod.C_SLATE, ec="none", zorder=3))
    ax_c.text(16.60, 5.93, "Regime II · Guard-saturated (SLC) & audit rule", ha="center", va="center", fontsize=5.85, fontweight="bold", color="white", zorder=4)

    ax_c.text(
        13.72, 4.18,
        f"Lagged upstream guards saturated:\n"
        f"• SLC 0%: {s0_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{s0_dg['n_cancelled_preact_probes']} sat. → only {s0_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{s0_dg['n_cancelled_preact_probes']} green change\n"
        f"  ($G-P = {s0_gp:+.2f}$, $P_W=0.500$; cov. {s0_cov:.1f}%)\n"
        f"• SLC 20%: {s2_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{s2_dg['n_cancelled_preact_probes']} sat. → only {s2_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{s2_dg['n_cancelled_preact_probes']} green change\n"
        f"  ($G-P = {s2_gp:+.2f}$, $P_W=\\text{{—}}$; cov. {s2_cov:.1f}%)",
        ha="left", va="center", fontsize=5.10, color="#1E293B", linespacing=1.34, zorder=4,
    )

    ax_c.plot([13.65, 19.55], [2.72, 2.72], color="#CBD5E1", lw=0.8, zorder=3)
    ax_c.text(
        13.72, 1.50,
        "Four-step agency evaluation rule:\n"
        "1. Monitor through-lanes to enablement; log hits at $w=1$.\n"
        "2. Separate $\\bar{0}$, fixed $\\pi_0$ & live $\\pi_{>i}^{\\mathrm{online}}$ targets.\n"
        "3. Track departures & phase offsets past label cutoff.\n"
        "4. Audit all approaches symmetrically vs always metering.",
        ha="left", va="center", fontsize=5.05, fontweight="bold", color=mod.C_NAVY, linespacing=1.32, zorder=4,
    )

    # Export clean Source_Data_Fig1.csv matching every plotted summary quantity!
    add_sr(
        fn, rows, "1a_clock_benchmarks", "bcn_0pct_clock_and_cost_milestones",
        [
            "full_shift_probe_minus_censored", "single_probe_in_window", "single_probe_post_window",
            "post_window_later_departures", "pre70_37_probes_shift_mean", "unresolved_7_probes_shift_mean",
            "probes_pre70_hit_count", "probes_total_count", "offset_shift_first_last_count", "offset_shift_all_cycles_count",
        ],
        [bcn_tot, bcn_in, bcn_po, bcn_lat, pre70_m, unr_m, int(s2_pa["aug_ipw20_probed_pre_act"]), int(s2_pa["aug_ipw20_probed_total"]), n_off_1, n_off_all],
        auxs=[
            "horizon=0_to_5400s", "window=t1_to_t2", "window=t2_to_5400s",
            f"art={bcn_lat_ma:+.2f};crit={bcn_lat_cc:+.2f}", f"share={pre70_sh:.1f}pct", f"ratio={unr_rat:.2f}x_per_probe",
            f"all_s1={s2_pa['aug_ipw20_singleton_alerts_pre_act']}/{s2_pa['aug_ipw20_singleton_alerts_total']}", "bcn_0pct", "of_44", "of_44",
        ],
        unit="veh_h_per_shift_or_count",
    )
    add_sr(
        fn, rows, "1c_regime_synthesis", "gating_delay_savings_and_bounds",
        ["bcn0_insample_G_minus_P", "bcn0_insample_B_minus_P", "bcn0_insample_G_minus_B", "bcn0_oos_G_minus_P", "bcn0_oos_Gnoisy_minus_P", "bcn20_oos_G_minus_P", "bcn0_insample_G_minus_A", "slc0_G_minus_P", "slc20_G_minus_P"],
        [b1_gp, b1_bp, b1_gb, o0_gp, o0_np, o20_gp, b1_ga, s0_gp, s2_gp],
        auxs=[
            f"fieller={b1_rec:.1f}pct;lag_sat=4/36;green_chg=35/36", "cancel_only_isolation", "exact_zero_feedback_residual",
            f"fieller={o0_rec:.1f}pct;unseen_n20", f"fieller={o0_nrec:.1f}pct;lag5s_fn10_fp2;Gnoisy_minus_G={o0_ng:+.6f}", f"fieller={o20_rec:.1f}pct;rossello_20pct",
            f"strong_baseline_bound_{b1_ga_sim_pos}of{len(b1_ga_classes)}_classes_sim_pos", f"lag_sat=5/7;cov={s0_cov:.1f}pct;PW=0.5000", f"lag_sat=7/8;cov={s2_cov:.1f}pct;PW=—",
        ],
        unit="veh_h_per_shift",
    )

    fig.subplots_adjust(left=0.032, right=0.985, top=0.975, bottom=0.015)
    mod.save_fig(fig, "Fig1")
    mod.save_csv(fn, rows)
