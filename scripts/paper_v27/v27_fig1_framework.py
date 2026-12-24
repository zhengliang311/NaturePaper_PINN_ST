#!/usr/bin/env python3
"""Nature Portfolio Cover-Grade Illustrated Figure 1 builder for Nature Cities v26.4.

Combines a bespoke, text-free 3D isometric urban arterial corridor diorama
(`paper/figures_v26/assets/fig1_corridor_editorial.png`) with crisp vector callout pins,
a visual three-misaligned-clocks ribbon, four miniature visual methodology plots
(zero bullet-text boxes), and publication-grade synthesis axes for Barcelona active
headroom and Salt Lake City sparse responses (7.35 x 8.35 in, 300 dpi, vector PDF).
"""

from __future__ import annotations

import pathlib
from typing import Any

import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
import numpy as np

ASSET_HERO = pathlib.Path(__file__).resolve().parents[2] / "paper/figures_v27/assets/fig1_corridor_editorial.png"


def _pill(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    fc: str,
    ec: str = "none",
    lw: float = 0.0,
    r: float = 0.12,
    alpha: float = 1.0,
    ls: str = "-",
    zorder: int = 2,
) -> None:
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle=f"round,pad=0.0,rounding_size={r}",
            facecolor=fc,
            edgecolor=ec,
            linewidth=lw,
            linestyle=ls,
            alpha=alpha,
            zorder=zorder,
        )
    )


def _arrow(
    ax,
    p0: tuple[float, float],
    p1: tuple[float, float],
    color: str = "#334155",
    lw: float = 1.1,
    rad: float = 0.0,
    style: str = "-|>",
    ms: float = 7.5,
    zorder: int = 6,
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


def _pin(
    ax,
    anchor: tuple[float, float],
    label_pos: tuple[float, float],
    title: str,
    subtitle: str,
    color: str,
    ha: str = "center",
    va: str = "bottom",
) -> None:
    """Nature editorial leader-line callout pin with true circular display-space anchor."""
    ax_x, ax_y = anchor
    lx, ly = label_pos
    ax.plot([ax_x, lx], [ax_y, ly], color="white", lw=1.9, zorder=7, solid_capstyle="round")
    ax.plot([ax_x, lx], [ax_y, ly], color=color, lw=0.85, zorder=8, solid_capstyle="round")
    ax.scatter([ax_x], [ax_y], s=26, facecolor=color, edgecolor="white", linewidth=0.95, zorder=9)
    if va == "bottom":
        ax.text(lx, ly + 0.42, title, ha=ha, va="bottom", fontsize=5.85, fontweight="bold", color=color, zorder=10)
        ax.text(lx, ly + 0.07, subtitle, ha=ha, va="bottom", fontsize=5.15, color="#334155", zorder=10)
    else:
        ax.text(lx, ly - 0.08, title, ha=ha, va="top", fontsize=5.85, fontweight="bold", color=color, zorder=10)
        ax.text(lx, ly - 0.42, subtitle, ha=ha, va="top", fontsize=5.15, color="#334155", zorder=10)


def _u(v: float, dec: int = 2) -> str:
    return f"{v:+.{dec}f}".replace("-", "\u2212")


def _draw_mini_kinematics(ax, mod: Any) -> None:
    """Analytically exact x-t two-front wave sketch inside Panel b (Stage I):
    t0=1.4, tc=3.6, L=3.55, s=0.85, w=1.65 (meets at t*=5.94, x*=4.86 > L),
    so formation hits L at t_reach=4.40 > tc (Phi=0.73<1) and release clears L at
    t_clear=5.15 > t_reach (Psi=1.25>1, positive contact duration tau_obs=0.75).
    Signalized secant w_sec=1.18 < w extends clearing further.
    """
    ax.set_xlim(0.0, 10.0)
    ax.set_ylim(0.0, 6.2)
    ax.axis("off")
    ax.plot([1.0, 9.4], [1.0, 1.0], color="#64748B", lw=0.75)
    ax.plot([1.0, 1.0], [1.0, 5.7], color="#64748B", lw=0.75)
    t0, tc, yL = 1.40, 3.60, 3.55
    t_reach, t_clear = 4.40, 5.145
    t_star, x_star = 5.9375, 4.857
    ax.add_patch(Rectangle((t0, 1.0), tc - t0, 4.4, fc="#FEE2E2", ec="none", alpha=0.62))
    ax.add_patch(Rectangle((tc, 1.0), t_clear - tc, 4.4, fc="#FEF3C7", ec="none", alpha=0.55))
    ax.plot([1.0, 9.2], [yL, yL], color="#94A3B8", lw=0.65, ls=":")
    ax.plot([t0, t_star], [1.0, x_star], color=mod.C_CORAL, lw=1.6)
    ax.plot([tc, t_star], [1.0, x_star], color=mod.C_NAVY, lw=1.45)
    ax.plot([tc, 7.24], [1.0, 5.30], color=mod.C_TEAL, lw=1.15, ls="--")
    ax.scatter([t_star], [x_star], s=14, facecolor=mod.C_NAVY, edgecolor="white", linewidth=0.5, zorder=5)
    ax.plot([t_reach, t_clear], [yL, yL], color=mod.C_CORAL, lw=2.6, solid_capstyle="round", zorder=6)
    ax.text(0.75, yL, "$L$", ha="right", va="center", fontsize=5.2, color="#334155")
    ax.text(t0, 0.30, "$t_0$", ha="center", va="center", fontsize=4.8, color="#64748B")
    ax.text(tc, 0.30, "$t_c$", ha="center", va="center", fontsize=4.8, color="#64748B")
    ax.text(8.95, 0.30, "$t$", ha="center", va="center", fontsize=4.8, color="#64748B")
    ax.text(8.15, 2.05, "$\\Phi < 1$\n$\\Psi > 1$", ha="center", va="center", fontsize=4.85, fontweight="bold", color=mod.C_CORAL, linespacing=1.18)


def _draw_mini_archives(ax, mod: Any) -> None:
    """Miniature multi-grain observation bar icon inside Panel b (Stage II)."""
    ax.set_xlim(0.0, 10.0)
    ax.set_ylim(0.0, 6.2)
    ax.axis("off")
    ax.plot([0.8, 9.4], [1.15, 1.15], color="#64748B", lw=0.75)
    grains = [
        (1.6, 1.05, "0.1 s", mod.C_TEAL),
        (3.2, 1.70, "10 s", mod.C_BLUE),
        (4.8, 2.35, "5 m", mod.C_NAVY),
        (6.4, 3.00, "15 m", mod.C_AMBER),
        (8.0, 3.65, "1 h", mod.C_CORAL),
    ]
    for gx, gh, glb, gcol in grains:
        _pill(ax, gx - 0.50, 1.15, 1.00, gh, fc=gcol, r=0.14, alpha=0.88)
        ax.text(gx, 0.45, glb, ha="center", va="center", fontsize=4.7, color="#334155")
    ax.text(5.1, 5.55, "5 field archives (0.1 s–1 h) + 40 OSM", ha="center", va="center", fontsize=4.75, fontweight="bold", color=mod.C_TEAL)


def _draw_mini_counterfactuals(ax, mod: Any) -> None:
    """Miniature counterfactual diagram inside Panel b (Stage III):
    All-off Y(0bar) runs separately from shift start; only Fixed pi_0 and
    Live pi_{>i}^{online} share the realized policy prefix before forking.
    """
    ax.set_xlim(0.0, 10.0)
    ax.set_ylim(0.0, 6.2)
    ax.axis("off")
    # Separate shift-start all-off trajectory (does NOT share realized prefix)
    ax.plot([0.9, 5.45], [5.05, 5.05], color=mod.C_SLATE, lw=1.30, ls="--")
    ax.scatter([0.9, 5.55], [5.05, 5.05], s=14, facecolor=mod.C_SLATE, edgecolor="none", zorder=5)
    ax.text(5.95, 5.05, "All-off $Y(\\bar{0})$", ha="left", va="center", fontsize=4.85, fontweight="bold", color=mod.C_SLATE)
    # Shared realized prefix forking into Fixed pi_0 and Live pi_{>i}^{online}
    ax.plot([0.9, 3.6], [2.40, 2.40], color="#334155", lw=1.65)
    ax.scatter([3.6], [2.40], s=26, facecolor=mod.C_AMBER, edgecolor="white", linewidth=0.8, zorder=5)
    for by, bcol, blb in (
        (3.45, mod.C_NAVY, "Fixed $\\pi_0$"),
        (1.30, mod.C_TEAL, "Live $\\pi_{>i}^{\\mathrm{online}}$"),
    ):
        ax.plot([3.75, 5.45], [2.40, by], color=bcol, lw=1.35)
        ax.scatter([5.55], [by], s=18, facecolor=bcol, edgecolor="none", zorder=5)
        ax.text(5.95, by, blb, ha="left", va="center", fontsize=4.85, fontweight="bold", color=bcol)
    ax.text(2.15, 3.28, "Shared\nprefix", ha="center", va="center", fontsize=4.55, color="#475569", linespacing=1.15)


def _draw_mini_gating(ax, mod: Any) -> None:
    """Miniature paired closed-loop switchback contrast inside Panel b (Stage IV)."""
    ax.set_xlim(0.0, 10.0)
    ax.set_ylim(0.0, 6.2)
    ax.axis("off")
    y0_line = 2.95
    ax.plot([1.0, 9.2], [y0_line, y0_line], color="#64748B", lw=0.75, ls="--")
    bars = [
        (2.2, +1.85, mod.C_CORAL, "P−C"),
        (4.3, -1.45, mod.C_PURPLE, "B−P"),
        (6.4, 0.0, mod.C_BLUE, "G−B"),
        (8.4, -1.45, mod.C_TEAL, "G−P"),
    ]
    for bx, bh, bcol, blb in bars:
        if abs(bh) > 0.05:
            yb = y0_line if bh > 0 else y0_line + bh
            _pill(ax, bx - 0.55, yb, 1.10, abs(bh), fc=bcol, r=0.12, alpha=0.90)
        else:
            ax.plot([bx - 0.50, bx + 0.50], [y0_line, y0_line], color=bcol, lw=1.6, solid_capstyle="butt", zorder=4)
        ax.text(bx, 0.40, blb, ha="center", va="center", fontsize=4.7, fontweight="bold", color=bcol)
    ax.text(5.1, 5.55, "20 in-sample + 40 unseen BCN", ha="center", va="center", fontsize=4.75, fontweight="bold", color=mod.C_PURPLE)


def build_fig1(mod: Any) -> None:
    """Fig. 1: Nature-cover illustrated corridor, misaligned clocks, visual design & synthesis."""
    fn = "Source_Data_Fig1.csv"
    c1_14 = mod.load_json(mod.EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    v23_aud = mod.load_json(mod.EV23 / "v23_deterministic_audit.json")
    v24_1 = mod.load_json(mod.EV24 / "v24_1_bcn_path_ab_summary.json")
    v25_aud = mod.load_json(mod.EV25 / "v25_zero_sim_and_readonly_audit.json")
    v25_1 = mod.load_json(mod.EV25 / "v25_1_armB_and_true_cont_summary.json")
    v25_2 = mod.load_json(mod.EV25 / "v25_2_oos_transfer_and_sensor_summary.json")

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
    pre70_lat = float(pc_bcn["shift_avg_20hist_stats"]["pre70_cohort_post"]["mean"])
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

    b1_gp_d = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    b1_bp_d = b1["paired_contrasts_20hist"]["Cancel_Only_minus_Aug_IPW20"]["total"]
    b1_gp = float(b1_gp_d["mean"])
    b1_bp = float(b1_bp_d["mean"])
    b1_gb = float(b1["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]["mean"])
    b1_ga = float(b1["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]["mean"])
    b1_ga_classes = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["classes"]
    b1_ga_sim_pos = sum(c["sim_ci95_bonf_full"][0] > 0 for c in b1_ga_classes.values())
    b1_rec = float(b1["fieller_surcharge_recovery_G"]["point_pct"])
    b1_dg = b1["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    b1_sg = float(b1["shift_exec_green_delta_G_minus_P_s"]["mean"])

    o0_gp_d = o0["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    o0_np_d = o0["paired_contrasts_20hist"]["SensorNoise_minus_Aug_IPW20"]["total"]
    o20_gp_d = o20["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    o0_gp = float(o0_gp_d["mean"])
    o0_rec = float(o0["fieller_surcharge_recovery_G"]["point_pct"])
    o0_np = float(o0_np_d["mean"])
    o0_ng = float(o0["paired_contrasts_20hist"]["SensorNoise_minus_Cond_Gated"]["total"]["mean"])
    o0_nrec = float(o0["fieller_surcharge_recovery_G_noisy"]["point_pct"])
    o20_gp = float(o20_gp_d["mean"])
    o20_rec = float(o20["fieller_surcharge_recovery_G"]["point_pct"])

    slc0 = s0["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    slc20 = s2["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    s0_gp, s2_gp = float(slc0["mean"]), float(slc20["mean"])
    s0_dg = s0["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    s2_dg = s2["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    s0_cov = float(s0_dg["coverage_4worlds"]["world_true_online_pi_cont"]["neg_pooled_pct"])
    s2_cov = float(s2_dg["coverage_4worlds"]["world_true_online_pi_cont"]["neg_pooled_pct"])

    s0_v = s0["per_history_20_vectors"]["total_shift_mean_vehh"]
    s0_diffs = np.asarray(s0_v["Cond_PreAct_Gated_IPW20"], dtype=float) - np.asarray(s0_v["Mondrian_Aug_IPW20"], dtype=float)
    s2_v = s2["per_history_20_vectors"]["total_shift_mean_vehh"]
    s2_diffs = np.asarray(s2_v["Cond_PreAct_Gated_IPW20"], dtype=float) - np.asarray(s2_v["Mondrian_Aug_IPW20"], dtype=float)

    s2_pa = v23_aud["stage2_singleton_alert_pre_act_table"]["bcn1875_b0"]
    n_hit, n_probe = s2_pa["aug_ipw20_probed_pre_act"], s2_pa["aug_ipw20_probed_total"]

    fig = plt.figure(figsize=(7.35, 8.35), facecolor="white")
    gs = GridSpec(3, 1, figure=fig, height_ratios=[1.86, 0.78, 1.22], hspace=0.115)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # =========================================================================
    # PANEL A: Hero 3D Isometric Corridor Diorama + Three Misaligned Clocks
    # =========================================================================
    ax_a = fig.add_subplot(gs[0])
    mod.panel_tag(ax_a, "a", dx=-0.022, dy=1.005)
    ax_a.set_xlim(0.0, 20.0)
    ax_a.set_ylim(0.0, 12.2)
    ax_a.axis("off")

    ax_a.text(
        10.0, 11.96,
        "Urban queue-spillback dilemma: information becomes observable before control acts, yet delay lingers afterward",
        ha="center", va="center", fontsize=7.35, fontweight="bold", color="#0F172A",
    )

    hero_img = mpimg.imread(str(ASSET_HERO))
    img_x0, img_x1 = 0.75, 19.25
    img_y0, img_y1 = 5.45, 10.65
    ax_a.imshow(hero_img, extent=[img_x0, img_x1, img_y0, img_y1], aspect="auto", interpolation="lanczos", zorder=1)

    def _ix(xn: float) -> float:
        return img_x0 + xn * (img_x1 - img_x0)

    def _iy(yn: float) -> float:
        return img_y0 + yn * (img_y1 - img_y0)

    # High-contrast luminous white inflow arrow & label right on the open dark asphalt
    _arrow(ax_a, (_ix(0.255), _iy(0.55)), (_ix(0.365), _iy(0.55)), color="#F8FAFC", lw=1.45, ms=8.5, zorder=7)
    ax_a.text(_ix(0.310), _iy(0.60), "Inflow $q_{\\mathrm{in}}$", ha="center", va="bottom", fontsize=5.35, fontweight="bold", color="#F8FAFC", zorder=8)

    # Crisp leftward curved shockwave vector arrow over the coral arcs
    _arrow(ax_a, (_ix(0.745), _iy(0.65)), (_ix(0.585), _iy(0.65)), color=mod.C_CORAL, lw=1.6, ms=9.0, rad=0.14, zorder=8)

    # Five surgical Nature editorial callout pins (zero heavy boxes!)
    _pin(
        ax_a,
        anchor=(_ix(0.128), _iy(0.56)),
        label_pos=(2.85, 10.78),
        title="Upstream metering (Q3)",
        subtitle="Lagged occ. $\\rho_{\\mathrm{up}} < 0.65$ & ramp $> 2\\%$",
        color=mod.C_TEAL,
        ha="center",
        va="bottom",
    )
    _pin(
        ax_a,
        anchor=(_ix(0.500), _iy(0.58)),
        label_pos=(9.15, 10.78),
        title='Junction spillback ("de facto red")',
        subtitle="Blocks upstream green & traps cross-street",
        color="#B91C1C",
        ha="center",
        va="bottom",
    )
    _pin(
        ax_a,
        anchor=(_ix(0.675), _iy(0.62)),
        label_pos=(14.30, 10.78),
        title="Backward shockwave (Q1)",
        subtitle="Outlasts reopening if $\\Phi < 1,\\ \\Psi > 1$",
        color=mod.C_CORAL,
        ha="center",
        va="bottom",
    )
    _pin(
        ax_a,
        anchor=(_ix(0.805), _iy(0.55)),
        label_pos=(18.25, 10.78),
        title="Lane closure",
        subtitle="Supply loss $[t_0, t_c)$",
        color="#991B1B",
        ha="center",
        va="bottom",
    )
    _pin(
        ax_a,
        anchor=(_ix(0.455), _iy(0.51)),
        label_pos=(6.25, 5.28),
        title="Pre-actuation check (Q2)",
        subtitle=f"Barcelona: {s2_pa['aug_ipw20_singleton_alerts_pre_act']}/{s2_pa['aug_ipw20_singleton_alerts_total']} singleton alerts ({n_hit}/{n_probe} probes) already hit by $t_0+70$ s",
        color="#B45309",
        ha="center",
        va="top",
    )
    ax_a.text(
        19.20, 4.92,
        "Schematic arterial geometry (not to scale)\n3 intersections: upstream · critical · bottleneck",
        ha="right", va="center", fontsize=4.95, style="italic", color="#64748B", linespacing=1.28,
    )

    ax_a.plot([0.35, 19.65], [4.38, 4.38], color="#E2E8F0", lw=0.8)

    # THREE MISALIGNED CLOCKS RIBBON
    ax_a.text(
        0.40, 4.08,
        f"Three misaligned clocks (Barcelona 0%; full-shift P−C: +{bcn_tot:.2f} veh-h/shift)",
        ha="left", va="center", fontsize=5.85, fontweight="bold", color="#0F172A",
    )
    ax_a.text(
        19.60, 4.08,
        f"Single probes (+{bcn_in + bcn_po:.2f}): {n_hit} early +{pre70_m:.2f} ({pre70_sh:.1f}%) | {n_probe - n_hit} unres. +{unr_m:.2f} ({unr_rat:.2f}×/probe)",
        ha="right", va="center", fontsize=5.15, color="#475569",
    )

    t_issue, t_act, t_tout, t_cut, t_end = 4.15, 7.25, 11.45, 13.70, 19.55
    y_c1, y_c2, y_c3 = 3.22, 2.08, 0.86

    for vx, vlbl in (
        (t_issue, "$t_0+60$ s\nAlert"),
        (t_act, "$t_0+70$ s\nEnable"),
        (t_tout, "$t_0+660$ s\nTimeout"),
        (t_cut, "$t_0+1{,}200$ s\nCutoff"),
        (t_end, "5,400 s\nShift end"),
    ):
        ax_a.plot([vx, vx], [0.46, 3.66], color="#CBD5E1", lw=0.65, ls=":", zorder=1)
        ax_a.text(vx, 0.14, vlbl, ha="center", va="center", fontsize=4.85, color="#475569", linespacing=1.12)

    ax_a.text(0.42, y_c1, "1. Observation\n    label window", ha="left", va="center", fontsize=5.55, fontweight="bold", color=mod.C_NAVY, linespacing=1.18)
    _pill(ax_a, t_issue, y_c1 - 0.30, t_cut - t_issue, 0.60, fc="#DBEAFE", ec=mod.C_NAVY, lw=0.65, r=0.14, zorder=3)
    ax_a.text((t_issue + t_cut) / 2, y_c1, f"In-window single-probe delay +{bcn_in:.2f}  (crit. cross +{bcn_sp_in_cc:.2f}, art. +{bcn_sp_in_ma:.2f})", ha="center", va="center", fontsize=5.25, fontweight="bold", color=mod.C_NAVY, zorder=4)

    ax_a.text(0.42, y_c2, "2. Possible\n    metering", ha="left", va="center", fontsize=5.55, fontweight="bold", color=mod.C_TEAL, linespacing=1.18)
    _pill(ax_a, t_issue, y_c2 - 0.30, t_act - t_issue, 0.60, fc="#FEF3C7", ec=mod.C_AMBER, lw=0.80, r=0.14, zorder=3)
    ax_a.text((t_issue + t_act) / 2, y_c2, f"10-s gap: {n_hit}/{n_probe} hit", ha="center", va="center", fontsize=5.25, fontweight="bold", color="#92400E", zorder=4)
    _pill(ax_a, t_act + 0.06, y_c2 - 0.30, t_tout - t_act - 0.06, 0.60, fc="#CCFBF1", ec=mod.C_TEAL, lw=0.65, r=0.14, zorder=3)
    ax_a.text((t_act + t_tout) / 2, y_c2, "Active metering", ha="center", va="center", fontsize=5.25, fontweight="bold", color=mod.C_TEAL, zorder=4)
    hold_w = 1.28
    _pill(ax_a, t_tout + 0.06, y_c2 - 0.30, hold_w, 0.60, fc="white", ec=mod.C_TEAL, lw=0.65, ls="--", r=0.14, zorder=3)
    ax_a.text(t_tout + 0.06 + hold_w / 2.0, y_c2, "Hold 28 s", ha="center", va="center", fontsize=4.85, color=mod.C_TEAL, zorder=4)

    ax_a.text(0.42, y_c3, "3. Full-shift\n    delay accrual", ha="left", va="center", fontsize=5.55, fontweight="bold", color=mod.C_PURPLE, linespacing=1.18)
    _pill(ax_a, t_issue, y_c3 - 0.30, t_cut - t_issue, 0.60, fc="#F3E8FF", ec=mod.C_PURPLE, lw=0.65, r=0.14, zorder=3)
    ax_a.text((t_issue + t_cut) / 2, y_c3, f"Pre-cutoff single-probe: +{bcn_in:.2f} (13.3% of +{bcn_in + bcn_po:.2f})", ha="center", va="center", fontsize=5.15, fontweight="bold", color=mod.C_PURPLE, zorder=4)
    _pill(ax_a, t_cut + 0.06, y_c3 - 0.30, t_end - t_cut - 0.06, 0.60, fc="#FEE2E2", ec=mod.C_CORAL, lw=0.85, r=0.14, zorder=3)
    ax_a.text(
        (t_cut + t_end) / 2, y_c3 + 0.01,
        f"Post-cutoff +{bcn_po:.2f}  |  Later dep. +{bcn_lat:.2f} (+{pre70_lat:.2f} early)",
        ha="center", va="center", fontsize=5.05, fontweight="bold", color="#991B1B", zorder=4,
    )
    ax_a.text(
        (t_cut + t_end) / 2, y_c2 + 0.12,
        f"Unmonitored carryover:\n{n_off_1}/{n_probe} persistent signal-offset shifts\n(first & last post-cutoff cycles)",
        ha="center", va="center", fontsize=5.15, fontweight="bold", color="#991B1B", linespacing=1.28, zorder=4,
    )

    # =========================================================================
    # PANEL B: Visual 4-Stage Research Design (Miniature Vector Plots, NO Text Cards!)
    # =========================================================================
    sub_b = GridSpecFromSubplotSpec(1, 4, subplot_spec=gs[1], wspace=0.14)
    stage_meta = [
        ("Theory & clocks (Q1)", mod.C_NAVY, _draw_mini_kinematics, "Two-front reach & shadow\n30 Lean 4 checks (Fig. 2a)"),
        ("Primary arena: BCN (Q2–Q3)", mod.C_PURPLE, _draw_mini_gating, "37/44 pre-70 s, +9.86 post-win.\nG−B = 0 & 40 unseen (Figs. 2–3)"),
        ("Cross-city limits (Q2–Q3)", "#B45309", _draw_mini_counterfactuals, "SLC guard sat. & 3-world;\nParis* 199/200 (Fig. 4, ED Fig. 1)"),
        ("Field grounding (Q1–Q2)", mod.C_TEAL, _draw_mini_archives, "5 archives (0.1 s–1 h) &\n40-city OSM (Fig. 5, ED Fig. 2, S1)"),
    ]
    for si, (stitle, scol, draw_fn, scap) in enumerate(stage_meta):
        tile_gs = GridSpecFromSubplotSpec(2, 1, subplot_spec=sub_b[si], height_ratios=[1.25, 0.75], hspace=0.04)
        ax_vis = fig.add_subplot(tile_gs[0])
        if si == 0:
            mod.panel_tag(ax_vis, "b", dx=-0.12, dy=1.24)
        ax_vis.set_facecolor("#F8FAFC")
        draw_fn(ax_vis, mod)
        ax_vis.plot([0.0, 10.0], [6.15, 6.15], color=scol, lw=2.0, clip_on=False)
        ax_vis.set_title(stitle, fontsize=5.75, fontweight="bold", color=scol, pad=4)

        ax_cap = fig.add_subplot(tile_gs[1])
        ax_cap.set_xlim(0, 10); ax_cap.set_ylim(0, 10); ax_cap.axis("off")
        ax_cap.text(5.0, 6.2, scap, ha="center", va="center", fontsize=5.15, color="#334155", linespacing=1.32)

    # =========================================================================
    # PANEL C: Clean Publication Synthesis Axes (Left: Barcelona; Right: SLC + 4 Steps)
    # =========================================================================
    sub_c = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[2], width_ratios=[1.34, 1.00], wspace=0.28)

    sub_cl = GridSpecFromSubplotSpec(2, 1, subplot_spec=sub_c[0], height_ratios=[1.62, 0.52], hspace=0.40)
    ax_c1 = fig.add_subplot(sub_cl[0])
    mod.panel_tag(ax_c1, "c", dx=-0.16, dy=1.18)

    bar_items = [
        ("In-sample 0% (G−P)", b1_gp, b1_gp_d["ci95_t"], b1_rec, mod.C_NAVY),
        ("Cancel-only (B−P)", b1_bp, b1_bp_d["ci95_t"], None, mod.C_PURPLE),
        ("Unseen 0% (G−P)", o0_gp, o0_gp_d["ci95_t"], o0_rec, mod.C_BLUE),
        ("Noisy 5-s ($\\mathsf{G}_{\\mathrm{n}}$−P)", o0_np, o0_np_d["ci95_t"], o0_nrec, mod.C_TEAL),
        ("Unseen 20% div. (G−P)", o20_gp, o20_gp_d["ci95_t"], o20_rec, mod.C_AMBER),
    ]
    yc = np.arange(len(bar_items))
    ax_c1.set_axisbelow(True)
    ax_c1.xaxis.grid(True, color="#E2E8F0", lw=0.45)
    ax_c1.axvline(0.0, color="#475569", lw=0.85, ls="--")
    for idx_b, (blb, bval, bci, brec, bcol) in enumerate(bar_items):
        lo, hi = float(bci[0]), float(bci[1])
        ax_c1.barh([idx_b], [bval], height=0.56, color=bcol, alpha=0.88, edgecolor="none", zorder=3)
        ax_c1.errorbar([bval], [idx_b], xerr=[[bval - lo], [hi - bval]], fmt="none", ecolor="#0F172A", elinewidth=0.85, capsize=1.8, zorder=4)
        txt = _u(bval) if brec is None else f"{_u(bval)} [{brec:.1f}%]"
        ax_c1.text(0.42, idx_b, txt, ha="left", va="center", fontsize=5.35, fontweight="bold", color=bcol if bcol != mod.C_AMBER else "#9A3412")
    ax_c1.set_yticks(yc)
    ax_c1.set_yticklabels([it[0] for it in bar_items], fontsize=5.4, color="#0F172A")
    ax_c1.invert_yaxis()
    ax_c1.set_xlim(-18.2, 6.8)
    ax_c1.set_xticks([-15, -10, -5, 0])
    ax_c1.set_xticklabels(["\u221215", "\u221210", "\u22125", "0"], fontsize=5.3)
    ax_c1.spines["top"].set_visible(False)
    ax_c1.spines["right"].set_visible(False)
    ax_c1.spines["left"].set_color("#475569")
    ax_c1.spines["bottom"].set_color("#475569")
    ax_c1.spines["bottom"].set_bounds(-18.0, 0.0)
    ax_c1.set_xlabel("Delay change vs unconditional probing (veh-h/shift; 95% CI)", fontsize=5.3, color="#334155")
    n_cancel = b1_dg["n_cancelled_preact_probes"]
    ax_c1.set_title(
        f"Barcelona active headroom (n = 20/stratum)\n"
        f"G−B = {b1_gb:.2f} (Q0 + Q1 > 1) · {b1_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{n_cancel} green shifts ({_u(b1_sg, 1)} s)",
        fontsize=5.55, fontweight="bold", color=mod.C_TEAL, pad=5, linespacing=1.28,
    )

    ax_sb = fig.add_subplot(sub_cl[1])
    ax_sb.set_xlim(0.0, 10.0); ax_sb.set_ylim(0.0, 4.0); ax_sb.axis("off")
    exact_bcn = (b1, o0, o20)
    ga_stats = [s["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"] for s in exact_bcn]
    wins = sum(g["n_pos"] for g in ga_stats)
    histories = sum(g["n_histories"] for g in ga_stats)
    ga_values = " / ".join(_u(g["mean"]) for g in ga_stats)
    shares = [100 * (s["arm_mean_shift_delays_vehh"]["Mondrian_Aug_Censored"] - s["arm_mean_shift_delays_vehh"]["Always_Meter"]) / g["mean"] for s, g in zip(exact_bcn, ga_stats)]
    _pill(ax_sb, 0.0, 0.15, 10.0, 3.70, fc="#FEF2F2", ec="none", r=0.18)
    ax_sb.add_patch(Rectangle((0.0, 0.15), 0.18, 3.70, fc=mod.C_CORAL, ec="none"))
    ax_sb.text(0.45, 3.12, f"Strong baseline: Always metering (A) beats G in {wins}/{histories} Barcelona histories", ha="left", va="center", fontsize=5.4, fontweight="bold", color="#7F1D1D")
    ax_sb.text(0.45, 1.98, f"G−A = {ga_values} veh-h/shift (in-sample / unseen 0% / unseen 20% div.)", ha="left", va="center", fontsize=5.05, color="#7F1D1D")
    ax_sb.text(0.45, 0.86, f"Switching from A to censored alerting (C−A) accounts for {min(shares):.0f}–{max(shares):.0f}% of G−A.", ha="left", va="center", fontsize=5.05, fontweight="bold", color="#991B1B")

    # Right subpanel: Top = Visual SLC sparse-response dot-strip; Bottom = Four steps for agencies
    sub_cr = GridSpecFromSubplotSpec(2, 1, subplot_spec=sub_c[1], height_ratios=[1.16, 0.98], hspace=0.44)
    ax_c2 = fig.add_subplot(sub_cr[0])
    ax_c2.set_axisbelow(True)
    ax_c2.xaxis.grid(True, color="#E2E8F0", lw=0.45)
    ax_c2.axvline(0.0, color="#475569", lw=0.85, ls="--")
    for row_i, (diffs, col_d, dg_d, n_nz_txt, z_lbl) in enumerate((
        (s0_diffs, mod.C_NAVY, s0_dg, f"Mean {_u(s0_gp)}, $\\mathit{{P}}={slc0['wilcoxon_p']:.2f}$", "18 zeros"),
        (s2_diffs, mod.C_TEAL, s2_dg, "0.00 in sample", "20 zeros"),
    )):
        nz_mask = np.abs(diffs) > 1e-6
        z_cnt = int(np.sum(~nz_mask))
        ax_c2.scatter(np.zeros(z_cnt), np.full(z_cnt, row_i) + np.linspace(-0.15, 0.15, z_cnt), s=10, color="#94A3B8", alpha=0.58, edgecolor="none", zorder=3)
        ax_c2.text(-16, row_i, z_lbl, ha="right", va="center", fontsize=4.65, color="#64748B")
        if np.any(nz_mask):
            nz_vals = np.sort(diffs[nz_mask])
            ax_c2.scatter(nz_vals, np.full(len(nz_vals), row_i), s=30, color=col_d, edgecolor="white", lw=0.55, zorder=5)
            for zv in nz_vals:
                ax_c2.text(zv, row_i + 0.25, _u(float(zv), 0), ha="center", va="top", fontsize=4.7, fontweight="bold", color=col_d)
        n_can = dg_d["n_cancelled_preact_probes"]
        n_sat = dg_d["n_cancelled_lagged_obs_up_rho_ge_065"]
        n_grn = dg_d["n_cancelled_nonzero_exec_green_delta_vs_P"]
        ax_c2.text(-460, row_i - 0.30, f"{n_nz_txt}  ·  {n_sat}/{n_can} lag-sat., {n_grn}/{n_can} green chg.", ha="left", va="bottom", fontsize=4.8, color="#334155")
    ax_c2.set_yticks([0, 1])
    ax_c2.set_yticklabels(["SLC 0%\n(2/20 nz)", "SLC 20%\n(0/20 nz)"], fontsize=5.35, color="#0F172A")
    ax_c2.invert_yaxis()
    ax_c2.set_xlim(-475, 40)
    ax_c2.set_ylim(1.52, -0.72)
    ax_c2.set_xticks([-400, -200, 0])
    ax_c2.set_xticklabels(["\u2212400", "\u2212200", "0"], fontsize=5.2)
    ax_c2.spines["top"].set_visible(False)
    ax_c2.spines["right"].set_visible(False)
    ax_c2.spines["left"].set_color("#475569")
    ax_c2.spines["bottom"].set_color("#475569")
    ax_c2.set_xlabel("Per-history G−P delay (veh-h/shift)", fontsize=5.25, color="#334155")
    ax_c2.set_title("Salt Lake City sparse response (n = 20)\nFrequent upstream storage constraints", fontsize=5.55, fontweight="bold", color="#334155", pad=5, linespacing=1.28)

    ax_ag = fig.add_subplot(sub_cr[1])
    ax_ag.set_xlim(0.0, 10.0); ax_ag.set_ylim(0.0, 5.4); ax_ag.axis("off")
    _pill(ax_ag, 0.0, 0.05, 10.0, 5.25, fc="#F8FAFC", ec="none", r=0.20)
    ax_ag.add_patch(Rectangle((0.0, 0.05), 0.16, 5.25, fc=mod.C_NAVY, ec="none"))
    ax_ag.text(0.45, 4.78, "Four steps for agencies", ha="left", va="center", fontsize=5.75, fontweight="bold", color=mod.C_NAVY)
    steps = [
        ("1", "Record 1-s through-lane hits up to enablement."),
        ("2", "Separate unmetered, fixed and live targets."),
        ("3", "Track departures and phase offsets past cutoff."),
        ("4", "Compare every approach with always metering."),
    ]
    for idx_st, (num, stxt) in enumerate(steps):
        ys = 3.72 - idx_st * 1.04
        ax_ag.scatter([0.68], [ys], s=76, facecolor=mod.C_NAVY, edgecolor="none", zorder=4)
        ax_ag.text(0.68, ys - 0.02, num, ha="center", va="center", fontsize=4.8, fontweight="bold", color="white", zorder=5)
        ax_ag.text(1.18, ys, stxt, ha="left", va="center", fontsize=5.15, color="#1E293B", zorder=4)

    add_sr(
        fn, rows, "1a_clock_benchmarks", "bcn_0pct_clock_and_cost_milestones",
        [
            "full_shift_probe_minus_censored", "single_probe_total", "single_probe_in_window", "single_probe_post_window",
            "post_window_later_departures", "pre70_37_probes_shift_mean", "pre70_37_probes_later_departures", "unresolved_7_probes_shift_mean",
            "probes_pre70_hit_count", "probes_total_count", "offset_shift_first_last_count", "offset_shift_all_cycles_count",
        ],
        [bcn_tot, bcn_in + bcn_po, bcn_in, bcn_po, bcn_lat, pre70_m, pre70_lat, unr_m, int(s2_pa["aug_ipw20_probed_pre_act"]), int(s2_pa["aug_ipw20_probed_total"]), n_off_1, n_off_all],
        auxs=[
            "horizon=0_to_5400s", "sum_in_plus_post", "window=t1_to_t2", "window=t2_to_5400s",
            f"art={bcn_lat_ma:+.2f};crit={bcn_lat_cc:+.2f}", f"share={pre70_sh:.1f}pct",
            f"ci95=[{pc_bcn['shift_avg_20hist_stats']['pre70_cohort_post']['ci95_t'][0]:+.2f},{pc_bcn['shift_avg_20hist_stats']['pre70_cohort_post']['ci95_t'][1]:+.2f}];P_W={pc_bcn['shift_avg_20hist_stats']['pre70_cohort_post']['wilcoxon_p_unrounded']:.4f}",
            f"ratio={unr_rat:.2f}x_per_probe",
            f"all_s1={s2_pa['aug_ipw20_singleton_alerts_pre_act']}/{s2_pa['aug_ipw20_singleton_alerts_total']}", "bcn_0pct", "of_44", "of_44",
        ],
        unit="veh_h_per_shift_or_count",
    )
    b1_gb_d = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Cancel_Only"]["total"]
    b1_ga_d = b1["paired_contrasts_20hist"]["Cond_Gated_minus_Always"]["total"]
    add_sr(
        fn, rows, "1c_regime_synthesis", "gating_delay_savings_and_bounds",
        ["bcn0_insample_G_minus_P", "bcn0_insample_B_minus_P", "bcn0_insample_G_minus_B", "bcn0_oos_G_minus_P", "bcn0_oos_Gnoisy_minus_P", "bcn20_oos_G_minus_P", "bcn0_insample_G_minus_A", "slc0_G_minus_P", "slc20_G_minus_P"],
        [b1_gp, b1_bp, b1_gb, o0_gp, o0_np, o20_gp, b1_ga, s0_gp, s2_gp],
        ci_los=[
            b1_gp_d["ci95_t"][0], b1_bp_d["ci95_t"][0], b1_gb_d["ci95_t"][0],
            o0_gp_d["ci95_t"][0], o0_np_d["ci95_t"][0], o20_gp_d["ci95_t"][0],
            b1_ga_d["ci95_t"][0], slc0["ci95_t"][0], slc20["ci95_t"][0],
        ],
        ci_his=[
            b1_gp_d["ci95_t"][1], b1_bp_d["ci95_t"][1], b1_gb_d["ci95_t"][1],
            o0_gp_d["ci95_t"][1], o0_np_d["ci95_t"][1], o20_gp_d["ci95_t"][1],
            b1_ga_d["ci95_t"][1], slc0["ci95_t"][1], slc20["ci95_t"][1],
        ],
        auxs=[
            f"fieller={b1_rec:.1f}pct;lag_sat=4/36;green_chg=35/36", "cancel_only_isolation", "exact_zero_feedback_residual",
            f"fieller={o0_rec:.1f}pct;unseen_n20", f"fieller={o0_nrec:.1f}pct;lag5s_fn10_fp2;Gnoisy_minus_G={o0_ng:+.6f}", f"fieller={o20_rec:.1f}pct;rossello_20pct",
            f"strong_baseline_bound_{b1_ga_sim_pos}of{len(b1_ga_classes)}_classes_sim_pos", f"lag_sat=5/7;cov={s0_cov:.1f}pct;PW=0.5000", f"lag_sat=7/8;cov={s2_cov:.1f}pct;PW=\u2014",
        ],
        unit="veh_h_per_shift",
    )
    add_sr(
        fn, rows, "1c_slc_per_history", "slc0_G_minus_P_20hist",
        [f"h{i+1:02d}" for i in range(len(s0_diffs))], [float(v) for v in s0_diffs],
        unit="veh_h_per_shift",
    )
    add_sr(
        fn, rows, "1c_slc_per_history", "slc20_G_minus_P_20hist",
        [f"h{i+1:02d}" for i in range(len(s2_diffs))], [float(v) for v in s2_diffs],
        unit="veh_h_per_shift",
    )

    fig.subplots_adjust(left=0.055, right=0.985, top=0.975, bottom=0.025)
    mod.save_fig(fig, "Fig1")
    mod.save_csv(fn, rows)
