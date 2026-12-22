#!/usr/bin/env python3
"""Nature Portfolio Figure 1 builder for Nature Cities v26.2.

Macro-narrative, visual story, research questions (Q1->Q2->Q3), multi-scale methodological
architecture, and synthesis of metering headroom and sparse responses
in a single full-width Nature Cities overview figure (7.35 x 7.80 in, 300 dpi, vector PDF).
"""

from __future__ import annotations

from typing import Any
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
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

    slc0 = s0["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    slc20 = s2["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    s0_gp, s2_gp = float(slc0["mean"]), float(slc20["mean"])
    s0_dg = s0["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    s2_dg = s2["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    s0_cov = float(s0_dg["coverage_4worlds"]["world_true_online_pi_cont"]["neg_pooled_pct"])
    s2_cov = float(s2_dg["coverage_4worlds"]["world_true_online_pi_cont"]["neg_pooled_pct"])

    s2_pa = v23_aud["stage2_singleton_alert_pre_act_table"]["bcn1875_b0"]

    fig = plt.figure(figsize=(7.35, 7.80))
    gs = GridSpec(3, 1, figure=fig, height_ratios=[1.33, 0.84, 1.05], hspace=0.105)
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
            ax_a.text(cx, 8.36, csub, ha="center", va="center", fontsize=5.4, color="#334155", zorder=4)

    # Traffic flow direction arrow (left -> right)
    _arrow(ax_a, (0.85, 6.61), (2.75, 6.61), color=mod.C_NAVY, lw=1.4, ms=8.5, zorder=5)
    ax_a.text(1.58, 7.67, "Affected arterial\n(inflow $q_{\\mathrm{in}}$)", ha="center", va="center", fontsize=5.4, fontweight="bold", color=mod.C_NAVY, zorder=4)

    # Metering signal badge at upstream junction (x = 3.8)
    _rbox(ax_a, 2.66, 7.34, 2.28, 0.82, fc="#DBEAFE", ec=mod.C_BLUE, lw=0.8, pad=0.04, zorder=5)
    ax_a.text(3.80, 7.75, "Upstream metering\n(lagged guard)", ha="center", va="center", fontsize=5.4, fontweight="bold", color=mod.C_NAVY, linespacing=1.18, zorder=6)

    # Connected slow-vehicle queue growing UPSTREAM (right -> left from x=16.7 to x=12.1)
    q_xs = np.linspace(12.25, 16.55, 8)
    for qx in q_xs:
        ax_a.add_patch(FancyBboxPatch((qx - 0.20, 6.22), 0.38, 0.30, boxstyle="round,pad=0.02", fc=mod.C_CORAL, ec="#7F1D1D", lw=0.5, zorder=5))
        ax_a.add_patch(FancyBboxPatch((qx - 0.16, 6.68), 0.38, 0.30, boxstyle="round,pad=0.02", fc="#EA580C", ec="#7C2D12", lw=0.5, zorder=5))
    # Upstream queue wave arrow (right -> left)
    _arrow(ax_a, (16.60, 7.46), (12.15, 7.46), color=mod.C_CORAL, lw=1.55, ms=9.5, zorder=6)
    ax_a.text(14.38, 7.72, "Queue tail grows upstream ($s$; link $L$)", ha="center", va="bottom", fontsize=5.4, fontweight="bold", color=mod.C_CORAL, zorder=6)

    # Downstream blockage hazard icon at x=17.5
    ax_a.add_patch(Rectangle((17.08, 6.20), 0.84, 0.82, fc="#FEE2E2", ec="#DC2626", lw=1.1, hatch="///", zorder=6))
    ax_a.text(17.50, 6.61, "×", ha="center", va="center", fontsize=10.0, fontweight="bold", color="#991B1B", zorder=7)

    # Storage space & 3 Q badges on corridor
    _rbox(ax_a, 4.85, 4.98, 5.50, 0.84, fc="#FEF3C7", ec=mod.C_AMBER, lw=0.8, pad=0.05, zorder=5)
    ax_a.text(7.60, 5.40, "Q2: Was spillback visible before metering?\n"
              f"Barcelona: {s2_pa['aug_ipw20_singleton_alerts_pre_act']}/{s2_pa['aug_ipw20_singleton_alerts_total']} singleton alerts already hit",
              ha="center", va="center", fontsize=5.4, fontweight="bold", color="#78350F", zorder=6)

    _rbox(ax_a, 12.45, 4.98, 4.00, 0.84, fc="#FEE2E2", ec=mod.C_CORAL, lw=0.8, pad=0.05, zorder=5)
    ax_a.text(14.45, 5.40, "Q1: Queue extends past reopening\nif $\\Phi < 1$ and $\\Psi = \\Phi + s/w > 1$", ha="center", va="center", fontsize=5.4, fontweight="bold", color="#7F1D1D", zorder=6)

    # Metering arrow connecting upstream signal to critical link
    _arrow(ax_a, (5.00, 7.56), (10.65, 7.56), color=mod.C_TEAL, lw=1.25, ms=8.5, ls="--", zorder=5)
    ax_a.text(7.78, 7.80, "Q3: Metering curbs inflow (lagged $\\rho_{\\mathrm{up}} < 0.65$)", ha="center", va="bottom", fontsize=5.4, fontweight="bold", color=mod.C_TEAL, zorder=6)

    # The event windows share an origin. The shift clock starts independently.
    _rbox(ax_a, 0.20, 0.18, 19.60, 4.22, fc="white", ec="#CBD5E1", lw=0.75, pad=0.06, zorder=1)
    n_hit, n_probe = s2_pa["aug_ipw20_probed_pre_act"], s2_pa["aug_ipw20_probed_total"]
    ax_a.text(0.50, 4.06, "2. Barcelona 0%   ·   Time from onset $t_0$ (schematic)   ·   Delay in veh-h/shift",
              ha="left", va="center", fontsize=6.25, fontweight="bold", color=mod.C_NAVY)
    ax_a.text(19.48, 4.06, f"Single probes: {n_hit} early hits +{pre70_m:.2f} ({pre70_sh:.1f}%)   |   "
              f"{n_probe - n_hit} unresolved +{unr_m:.2f} ({unr_rat:.2f}×/probe)",
              ha="right", va="center", fontsize=5.7, color=mod.C_SLATE)

    issue, enable, timeout, cutoff = 4.20, 8.12, 15.35, 19.45
    obs_y, act_y = 3.27, 2.24
    for y, label, colour in (
        (obs_y, "Observation / label window", mod.C_NAVY),
        (act_y, "Possible actuation window", mod.C_TEAL),
    ):
        ax_a.text(0.54, y, label, ha="left", va="center", fontsize=6.0, fontweight="bold", color=colour)

    # The 10-s gap belongs to observation only. The hold follows recovery or timeout.
    for y, start, stop, fill, colour, left, right in (
        (obs_y, issue, cutoff, "#EFF6FF", mod.C_NAVY, "$t_0 + 60$ s   Alert issued", "$t_0 + 1{,}200$ s   Label cutoff"),
        (act_y, enable, timeout, "#F0FDFA", mod.C_TEAL, "$t_0 + 70$ s\nEarliest metering", "$t_0 + 660$ s\nRecovery timeout"),
    ):
        ax_a.add_patch(Rectangle((start, y - 0.41), stop - start, 0.82, fc=fill, ec=colour, lw=0.75, zorder=2))
        for x, label, align in ((start + 0.20, left, "left"), (stop - 0.20, right, "right")):
            ax_a.text(x, y, label, ha=align, va="center", fontsize=5.75, fontweight="bold", color=colour)
    ax_a.text((issue + cutoff) / 2, obs_y, f"In-window single-probe delay  +{bcn_in:.2f}"
              f"   (critical cross-street +{bcn_sp_in_cc:.2f}, arterial +{bcn_sp_in_ma:.2f})",
              ha="center", va="center", fontsize=5.65, color=mod.C_NAVY)
    _arrow(ax_a, (enable + 2.50, act_y), (timeout - 2.50, act_y), color=mod.C_TEAL, lw=1.0)
    ax_a.add_patch(Rectangle((issue, act_y - 0.41), enable - issue, 0.82, fc="#FEF3C7", ec=mod.C_AMBER, lw=0.75))
    ax_a.text((issue + enable) / 2, act_y, f"10-s pre-actuation gap\n{n_hit}/{n_probe} probes already hit",
              ha="center", va="center", fontsize=5.6, fontweight="bold", color="#78350F")
    ax_a.add_patch(Rectangle((timeout, act_y - 0.41), 3.14, 0.82, fc="white", ec=mod.C_TEAL, lw=0.75, ls="--"))
    ax_a.text(timeout + 1.57, act_y, "Post-recovery hold", ha="center", va="center",
              fontsize=5.6, color=mod.C_TEAL)

    _rbox(ax_a, 0.55, 0.43, 18.90, 1.04, fc="#FAF5FF", ec=mod.C_PURPLE, lw=0.85, pad=0.04)
    for x in (5.05, 9.15, 14.62):
        ax_a.plot([x, x], [0.57, 1.33], color="#C4B5FD", lw=0.7, zorder=3)
    for x, title, detail in (
        (2.80, "Absolute shift horizon", "0 → $H = 5{,}400$ s (90 min)"),
        (7.10, "Full-shift delay", f"Probing vs censored  +{bcn_tot:.2f}"),
        (11.88, f"Post-window delay  +{bcn_po:.2f}", f"Later departures account for +{bcn_lat:.2f}"),
        (17.03, f"{n_off_1}/{n_probe} persistent offset shifts", "First and last cycles after cutoff"),
    ):
        ax_a.text(x, 1.15, title, ha="center", va="center", fontsize=5.85, fontweight="bold", color=mod.C_PURPLE)
        ax_a.text(x, 0.75, detail, ha="center", va="center", fontsize=5.6, color=mod.C_SLATE)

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
        "Research design linking analytical bounds, observational archives and closed-loop simulations",
        ha="center", va="center", fontsize=7.3, fontweight="bold", color="#0F172A",
    )

    stages = [
        (
            0.25, "#EFF6FF", mod.C_NAVY, "I   Kinematics (Q1)",
            "Two-front reach and shadow\n• Reach $\\Phi = (x_0+s\\Delta)/L$\n• Shadow $\\Psi = \\Phi + s/w$\n• Signal slope $\\bar{w}_{\\mathrm{sec}} < \\gamma w$\n• 30 Lean 4 algebraic checks\n  (incl. Prop. 30 cond. IPW)",
            "Analytical bounds\n(Fig. 2a, Table S1)",
        ),
        (
            5.20, "#F0FDFA", mod.C_TEAL, "II   Field archives (Q1–Q2)",
            "Five observational records\n• NGSIM 0.1-s (148 PT, 246 LK)\n• UDOT 5,471 cycles (CTM/LTM)\n• CA 72,348 incidents, $2^{29}$ bounds\n• Paris 1-h and Austin 15-min\n• 40-city OSM context (14,204)",
            "Propagation and detection\n(Figs. 2–3, S1, Tables S2–S3)",
        ),
        (
            10.15, "#FFF7ED", "#A45105", "III   Simulations (Q2–Q3)",
            "Three mapped SUMO networks\n• SLC (402 m), BCN (151 m),\n  Paris (202 m, stopped 199/200)\n• Pressure and 2×2 demand/exit\n• Three counterfactuals per prefix\n  $\\bar{0}$, fixed $\\pi_0$, live $\\pi_{>i}^{\\mathrm{online}}$",
            "37/7 cost split and 4×3 burden\n(Figs. 4–5, 6b, Tables S4–S8)",
        ),
        (
            15.10, "#FAF5FF", mod.C_PURPLE, "IV   Within-corridor OOS (40 hist.)",
            "Closed-loop comparisons (Q3)\n• Cancel-only arm (60 histories)\n  $(G-P) = (B-P) + (G-B)$\n• 40 unseen Barcelona histories\n  0% or 20% diversion, 5-s sensor\n  lag tested at 0% diversion",
            "Gating vs always metering\n(Fig. 6, Table 1, Tables S9–S10)",
        ),
    ]
    card_w = 4.60
    for idx_s, (sx, fc, ec, title, body, foot) in enumerate(stages):
        _rbox(ax_b, sx, 0.25, card_w, 6.18, fc=fc, ec=ec, lw=1.05, pad=0.06, zorder=2)
        ax_b.add_patch(FancyBboxPatch((sx + 0.04, 5.42), card_w - 0.08, 0.96, boxstyle="round,pad=0.04,rounding_size=0.10", fc=ec, ec="none", zorder=3))
        ax_b.text(sx + card_w / 2, 5.90, title, ha="center", va="center", fontsize=6.0, fontweight="bold", color="white", zorder=4)
        ax_b.text(sx + 0.22, 3.40, body, ha="left", va="center", fontsize=5.75, color="#1E293B", linespacing=1.55, zorder=4)
        ax_b.plot([sx + 0.16, sx + card_w - 0.16], [1.40, 1.40], color=ec, lw=0.65, alpha=0.55, zorder=3)
        ax_b.text(sx + card_w / 2, 0.80, foot, ha="center", va="center", fontsize=5.55, fontweight="bold", color=ec, linespacing=1.30, zorder=4)
        if idx_s < 3:
            _arrow(ax_b, (sx + card_w, 3.35), (stages[idx_s + 1][0], 3.35), color="#475569", lw=1.0, ms=6.0, zorder=6)

    # =========================================================================
    # PANEL C: Headroom and sparse responses
    # =========================================================================
    ax_c = fig.add_subplot(gs[2])
    mod.panel_tag(ax_c, "c", dx=-0.025, dy=1.03)
    ax_c.set_xlim(0.0, 20.0)
    ax_c.set_ylim(0.0, 7.2)
    ax_c.axis("off")
    ax_c.text(10.0, 6.92, "Headroom vs sparse-response synthesis",
              ha="center", va="center", fontsize=7.3, fontweight="bold", color="#0F172A")

    for x, width, fill, colour, title in (
        (0.25, 11.85, "#F0FDFA", mod.C_TEAL, "Active headroom (Barcelona, n=20/stratum)"),
        (12.45, 7.30, "#F8FAFC", mod.C_SLATE, "Sparse response (Salt Lake City, n=20)"),
    ):
        _rbox(ax_c, x, 0.25, width, 6.20, fc=fill, ec=colour, lw=1.1, pad=0.06)
        _rbox(ax_c, x + 0.04, 5.67, width - 0.08, 0.73, fc=colour, ec="none", pad=0.04, zorder=3)
        ax_c.text(x + width / 2, 6.03, title, ha="center", va="center", fontsize=6.3,
                  fontweight="bold", color="white", zorder=4)

    def _u(v: float, dec: int = 2) -> str:
        return f"{v:+.{dec}f}".replace("-", "−")

    # Keep the cancel-only contrast visible alongside the four gating contrasts.
    bar_items = [
        ("In-sample 0% (G−P)", b1_gp, b1_rec, mod.C_NAVY),
        ("Cancel-only (B−P)", b1_bp, None, mod.C_PURPLE),
        ("Unseen 0% (G−P)", o0_gp, o0_rec, mod.C_BLUE),
        (r"Noisy 5-s ($\mathbf{G}_{\mathbf{n}}$−P)", o0_np, o0_nrec, mod.C_TEAL),
        ("Unseen 20% div. (G−P)", o20_gp, o20_rec, mod.C_AMBER),
    ]
    x_zero = 5.92
    ax_c.text(0.55, 5.28, "Paired contrast", va="center", fontsize=5.65, color=mod.C_SLATE)
    ax_c.text(6.00, 5.28, "Δ delay (veh-h/shift)   [recovery]", ha="center", va="center", fontsize=5.65, color=mod.C_SLATE)
    ax_c.plot([x_zero, x_zero], [2.32, 5.00], color="#64748B", lw=0.85, ls="--", zorder=3)
    for i, (label, value, recovery, colour) in enumerate(bar_items):
        y = 4.73 - i * 0.54
        width = abs(value) * 0.19
        ax_c.add_patch(Rectangle((x_zero - width, y - 0.155), width, 0.31, fc=colour, ec="none", alpha=0.90, zorder=4))
        text = _u(value) if recovery is None else f"{_u(value)}  [{recovery:.1f}%]"
        ax_c.text(0.55, y, label, va="center", fontsize=5.75, fontweight="bold", color="#0F172A")
        ax_c.text(x_zero + 0.17, y, text, va="center", fontsize=5.75, fontweight="bold",
                  color=colour if colour != mod.C_AMBER else "#994600")

    ax_c.plot([8.38, 8.38], [2.34, 5.40], color="#99CFC5", lw=0.8)
    ax_c.text(10.22, 5.24, "Exact sensing", ha="center", va="center", fontsize=5.95, fontweight="bold", color=mod.C_TEAL)
    ax_c.text(10.22, 4.38, f"G−B = {b1_gb:.2f}\n$Q_1$ redundant for alerts\nbecause $Q_0 + Q_1 > 1$",
              ha="center", va="center", fontsize=5.65, linespacing=1.38, color=mod.C_NAVY)
    n_cancel = b1_dg["n_cancelled_preact_probes"]
    ax_c.text(10.22, 2.95, f"In-sample: {b1_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{n_cancel} lag-sat.\n"
              f"{b1_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{n_cancel} green changes\n({_u(b1_sg, 1)} s/shift)",
              ha="center", va="center", fontsize=5.45, linespacing=1.34, color=mod.C_SLATE)

    # The noisy sensor reuses the unseen 0% histories. Count each history once.
    exact_bcn = (b1, o0, o20)
    ga_stats = [s["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"] for s in exact_bcn]
    wins = sum(g["n_pos"] for g in ga_stats)
    histories = sum(g["n_histories"] for g in ga_stats)
    ga_values = " / ".join(_u(g["mean"]) for g in ga_stats)
    shares = []
    for stratum, contrast in zip(exact_bcn, ga_stats):
        means = stratum["arm_mean_shift_delays_vehh"]
        shares.append(100 * (means["Mondrian_Aug_Censored"] - means["Always_Meter"]) / contrast["mean"])
    _rbox(ax_c, 0.50, 0.48, 11.35, 1.57, fc="#FEF2F2", ec=mod.C_CORAL, lw=0.85, pad=0.04)
    ax_c.text(6.175, 1.72, f"Strong baseline: Always meter (A) beats G in {wins}/{histories} BCN histories",
              ha="center", va="center", fontsize=6.15, fontweight="bold", color="#7F1D1D")
    ax_c.text(6.175, 1.25, f"G−A = {ga_values} veh-h/shift  (in-sample / unseen 0% / unseen 20%)",
              ha="center", va="center", fontsize=5.65, color="#7F1D1D")
    ax_c.text(6.175, 0.80, f"Abstention (C−A) accounts for {min(shares):.0f}–{max(shares):.0f}% of G−A.",
              ha="center", va="center", fontsize=5.75, fontweight="bold", color="#7F1D1D")

    # Separate the number of nonzero history contrasts from the probe diagnostics.
    lo, hi = slc0["ci95_t"]
    for y, label, stats, diag, result in (
        (5.22, "SLC 0%", slc0, s0_dg, f"{_u(s0_gp)} [{_u(lo, 1)}, {_u(hi, 1)}], P={slc0['wilcoxon_p']:.2f}"),
        (4.24, "SLC 20%", slc20, s2_dg, f"{s2_gp:.2f} in sample"),
    ):
        ax_c.text(12.74, y, f"{label}: {stats['wilcoxon_n_nonzero']}/{stats['n_histories']} nonzero  (G−P = {result})",
                  va="center", fontsize=5.55, fontweight="bold", color=mod.C_NAVY)
        n = diag["n_cancelled_preact_probes"]
        ax_c.text(12.74, y - 0.39, f"{diag['n_cancelled_lagged_obs_up_rho_ge_065']}/{n} lagged guards saturated, "
                  f"{diag['n_cancelled_nonzero_exec_green_delta_vs_P']}/{n} green times changed",
                  va="center", fontsize=5.65, color=mod.C_SLATE)

    ax_c.text(12.74, 3.19, "Sparse responses are consistent with frequent storage\nconstraints. The mean effect remains uncertain.",
              va="center", fontsize=5.7, linespacing=1.35, color=mod.C_SLATE)
    ax_c.plot([12.70, 19.50], [2.69, 2.69], color="#CBD5E1", lw=0.8)
    ax_c.text(12.74, 2.37, "Four steps for agencies", va="center", fontsize=5.95, fontweight="bold", color=mod.C_NAVY)
    ax_c.text(
        12.74, 1.36,
        "1. Record 1-s through-lane hits up to enablement.\n"
        "2. Separate unmetered, fixed and live policy targets.\n"
        "3. Track departures and phase offsets past the cutoff.\n"
        "4. Compare all approaches with always metering.",
        va="center", fontsize=5.65, color=mod.C_NAVY, linespacing=1.54,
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
