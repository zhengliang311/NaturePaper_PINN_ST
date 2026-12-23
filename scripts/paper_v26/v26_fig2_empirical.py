#!/usr/bin/env python3
"""Figure 2 builder for Nature Cities v26.4: Q1 Propagation Physics & Cross-City Field Archives.

Nature Cities editorial polish (zero data changes; exact Source_Data_Fig2.csv parity):
  - Open typography (eliminating bulky callout borders on 2b/2d), subtle value-axis gridlines,
    softer spines, italicized P values in 2e, reclaimed vertical height on 2b histogram,
    tightened xlim on 2c RMSE, and uncovered heatmap cells on 2d with inline curve labels.
"""

from __future__ import annotations

from typing import Any
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
import numpy as np


def _clean_ax(ax, grid_axis: str = "y") -> None:
    ax.set_axisbelow(True)
    if grid_axis in ("x", "y", "both"):
        ax.grid(True, axis=grid_axis, color="#E2E8F0", lw=0.45, zorder=0)
    for sp in ("left", "bottom"):
        if sp in ax.spines:
            ax.spines[sp].set_color("#475569")
            ax.spines[sp].set_linewidth(0.65)
    for sp in ("top", "right"):
        if sp in ax.spines:
            ax.spines[sp].set_visible(False)


def build_fig2(mod: Any) -> None:
    fn = "Source_Data_Fig2.csv"
    r1a = mod.load_json(mod.EV8 / "v8_r1a_udot_relational_cluster_summary.json")
    r1b = mod.load_json(mod.EV8 / "v8_r1b_ngsim_session_lane0_loop_summary.json")
    ng10 = mod.load_json(mod.EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    ng12 = mod.load_json(mod.EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json")
    r2 = mod.load_json(mod.EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    r1c = mod.load_json(mod.EV8 / "v8_r1c_paris_mcnemar_summary.json")
    r1d = mod.load_json(mod.EV8 / "v8_r1d_austin_excluded_summary.json")
    v25_aud = mod.load_json(mod.EV25 / "v25_zero_sim_and_readonly_audit.json")

    fig = plt.figure(figsize=(7.35, 7.25), facecolor="white")
    gs = GridSpec(3, 2, figure=fig, height_ratios=[1.05, 1.08, 0.96], width_ratios=[1.00, 1.08], wspace=0.34, hspace=0.48)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # ------------------------------------------------------------------
    # 2a (top-left): Exact two-front geometry
    # ------------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 0])
    mod.panel_tag(ax, "a", dx=-0.14, dy=1.12)
    _clean_ax(ax, grid_axis="none")
    t0, tc = 1.4, 3.2
    s_b, w_f, w_sec = 1.60, 4.50, 2.25
    t_star_f = tc + s_b * (tc - t0) / (w_f - s_b)
    x_star_f = s_b * (t_star_f - t0)
    t_star_s = tc + s_b * (tc - t0) / (w_sec - s_b)
    x_star_s = s_b * (t_star_s - t0)
    L_open = 0.80 * x_star_f
    t_hit = t0 + L_open / s_b
    t_clr_L = tc + L_open / w_f

    ax.axvspan(t0, tc, color="#FEE2E2", alpha=0.50, zorder=0)
    ax.axvspan(tc, t_star_f, color="#FEF3C7", alpha=0.40, zorder=0)
    ax.plot([t0, t_star_s], [0, x_star_s], color=mod.C_CORAL, lw=2.0, label="Queue-growth front ($s$)")
    ax.plot([tc, t_star_f], [0, x_star_f], color=mod.C_NAVY, lw=1.9, label="Upstream release wave ($w$)")
    ax.plot([tc, t_star_s], [0, x_star_s], color=mod.C_TEAL, lw=1.45, ls="--", label=r"Avg.-service secant ($\bar{w}_{\mathrm{sec}} < \gamma w$)")
    ax.axhline(L_open, color=mod.C_SLATE, lw=0.80, ls=":")
    ax.axhline(x_star_f, color=mod.C_GRAY, lw=0.70, ls="-.")
    ax.plot([t_hit, t_clr_L], [L_open, L_open], color=mod.C_CORAL, lw=3.0, solid_capstyle="round", zorder=4)
    ax.scatter([t_hit, t_star_f], [L_open, x_star_f], s=[28, 24], color=[mod.C_CORAL, mod.C_NAVY], zorder=5, edgecolor="white", lw=0.6)
    ax.annotate("Post-reopening\ncontact ($\\tau_{\\mathrm{obs}} > 0$)", xy=(t_clr_L, L_open), xytext=(t_star_f + 1.15, L_open - 1.55), fontsize=5.0, linespacing=1.28, fontweight="bold", color=mod.C_CORAL, arrowprops=dict(arrowstyle="->", color=mod.C_CORAL, lw=0.8))
    ax.annotate("Grazing $x^*$\n($\\tau_{\\mathrm{obs}}=0$)", xy=(t_star_f, x_star_f), xytext=(t_star_f - 2.35, x_star_f + 1.35), fontsize=5.0, color=mod.C_NAVY, arrowprops=dict(arrowstyle="->", color=mod.C_NAVY, lw=0.75))
    ax.text((t0 + tc) / 2, 0.60, "Blocked\n($\\Delta, q_{\\mathrm{res}}=0$)", transform=ax.get_xaxis_transform(), ha="center", va="bottom", fontsize=5.0, linespacing=1.28, color="#991B1B", fontweight="bold")
    ax.text(t_star_f + 0.55, 0.25, "Shadow\n($s/\\bar{w}_{\\mathrm{sec}} \\downarrow$ in $\\gamma$)", ha="left", va="bottom", fontsize=5.0, linespacing=1.28, color="#92400E", fontweight="bold")
    ax.set_xlim(0.8, t_star_s + 0.90)
    ax.set_ylim(0, x_star_s * 1.24)
    ax.set_xticks([t0, tc, t_hit]); ax.set_xticklabels(["$t_0$", "$t_c$", "   $t_{\\mathrm{reach}}$"])
    ax.set_yticks([0, L_open, x_star_f]); ax.set_yticklabels(["0", "$L$", "$x^*$"])
    ax.set_xlabel("Time relative to blockage onset (arb. units)")
    ax.set_ylabel("Upstream distance (arb. units)")
    ax.set_title("Two-front reach ($L > x_0$) and post-reopening contact", fontsize=6.1, pad=4)
    ax.legend(loc="upper left", frameon=False, fontsize=4.95)

    add_sr(fn, rows, "2a_kinematics", "queue_growth_front", [t0, t_star_s], [0.0, x_star_s], unit="arb_units")
    add_sr(fn, rows, "2a_kinematics", "upstream_release_wave", [tc, t_star_f], [0.0, x_star_f], unit="arb_units")
    add_sr(fn, rows, "2a_kinematics", "avg_service_secant", [tc, t_star_s], [0.0, x_star_s], unit="arb_units")
    add_sr(fn, rows, "2a_kinematics", "open_interval_contact", [t_hit, t_clr_L], [L_open, L_open], unit="arb_units")

    # ------------------------------------------------------------------
    # 2b (top-right): Peachtree 0.5-s trace + complete 148/148 distribution (reclaimed height!)
    # ------------------------------------------------------------------
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.02, 1.06], hspace=0.68)
    ax_b1 = fig.add_subplot(sub_b[0])
    mod.panel_tag(ax_b1, "b", dx=-0.16, dy=1.28)
    _clean_ax(ax_b1, grid_axis="y")
    pt = r1b["peachtree"]
    tr = pt["selected_traces_05s"][0]
    t_rel = [float(v) for v in tr["t_rel_s_05s"]]
    q_rb = [float(v) for v in tr["q_rear_bumper_m_05s"]]
    ax_b1.axvspan(min(t_rel), 0.0, color="#FEE2E2", alpha=0.40, zorder=0)
    ax_b1.axvline(0.0, color=mod.C_NAVY, lw=1.0, ls="--", label="Green onset")
    ax_b1.axhline(tr["L_official_m"], color=mod.C_SLATE, lw=0.8, ls=":", label=f"Up. junction ({tr['L_official_m']:.0f} m)")
    ax_b1.plot(t_rel, q_rb, color=mod.C_CORAL, lw=1.6, label="Rear-bumper tail")
    ax_b1.scatter([tr["peak_lag_s"]], [tr["q_post_max_m"]], color=mod.C_CORAL, s=22, edgecolor="white", lw=0.5, zorder=5)
    ax_b1.annotate(f"+{tr['post_growth_above_full_pre_max_m']:.1f} m at +{tr['peak_lag_s']:.1f} s", xy=(tr["peak_lag_s"], tr["q_post_max_m"]), xytext=(tr["peak_lag_s"] + 7.2, 46.0), fontsize=5.0, fontweight="bold", color=mod.C_CORAL, arrowprops=dict(arrowstyle="->", color=mod.C_CORAL, lw=0.8))
    ax_b1.set_xlim(min(t_rel), max(t_rel))
    ax_b1.set_ylim(0, tr["L_official_m"] * 1.24)
    ax_b1.set_xlabel("Time from green onset (s)", fontsize=5.3)
    ax_b1.set_ylabel("Queue tail (m)", fontsize=5.3)
    ax_b1.set_title("Peachtree 0.5-s peak trace and 148-cycle growth", fontsize=5.95, pad=4)
    ax_b1.legend(loc="upper right", bbox_to_anchor=(0.99, 0.77), frameon=False, fontsize=4.8, labelspacing=0.18, borderaxespad=0.2)
    add_sr(fn, rows, "2b_trace", "peachtree_max_trace_05s", t_rel, q_rb, auxs=[f"L={tr['L_official_m']}"] * len(t_rel), unit="m")

    ax_b2 = fig.add_subplot(sub_b[1])
    _clean_ax(ax_b2, grid_axis="y")
    all_cyc = pt["all_cycles_compact"]
    growths = np.array([c["post_growth_above_full_pre_max_m"] for c in all_cyc], dtype=float)
    bins = np.arange(-25.0, 50.0, 2.5)
    counts, edges = np.histogram(growths, bins=bins)
    assert int(np.sum(counts)) == len(growths) == 148
    ctrs = 0.5 * (edges[:-1] + edges[1:])
    cols = [mod.C_CORAL if x >= 10.0 else (mod.C_AMBER if x >= 5.0 else mod.C_SLATE) for x in ctrs]
    ax_b2.bar(ctrs, counts, width=2.2, color=cols, alpha=0.88, edgecolor="white", lw=0.4, zorder=3)
    ax_b2.axvline(0.0, ymax=0.92, color=mod.C_GRAY, lw=0.65, ls=":", zorder=2)
    ax_b2.axvline(5.0, ymax=0.84, color=mod.C_AMBER, lw=0.8, ls="--", zorder=2)
    ax_b2.axvline(10.0, ymax=0.84, color=mod.C_CORAL, lw=0.9, ls="--", zorder=2)
    ax_b2.text(5.0, max(counts) * 1.18, "+5 m", ha="center", va="bottom", fontsize=4.55, fontweight="bold", color="#B45309")
    ax_b2.text(10.8, max(counts) * 1.18, "+10 m", ha="left", va="bottom", fontsize=4.55, fontweight="bold", color=mod.C_CORAL)
    le = ng10["lankershim"]["envelope_summary"]
    lk_ge10 = int(r1b["lankershim"]["n_cycles_post_growth_ge_10m_above_full_premax"])
    lk_pre_x = int(le["pre_red_ever_crossed_range"][0])
    lk_post_x = int(le["post_resumption_ever_crossed_range"][0])
    lk_first_post = int(le["strict_post_first_crossed_range"][0])
    lk_n = int(r1b["lankershim"]["n_candidate_lane_cycles_total"])
    n_pt_sh = int(np.sum(growths < 0.0)); n_pt_fl = int(np.sum(growths == 0.0)); n_pt_gr = int(np.sum(growths > 0.0))
    med_pt = float(np.median(growths))
    cm12 = ng12["common_universe"]; un12 = ng12["union_universe"]
    med_pt_str = f"{med_pt:+.2f}".replace("-", "\u2212")
    # Open right-aligned editorial summary in empty x > 14 m zone — ZERO giant border box!
    ax_b2.text(
        0.99, 0.96,
        f"Peachtree (n=148): {n_pt_sh} shrink,\n"
        f"{n_pt_fl} flat, {n_pt_gr} grow (med {med_pt_str} m)\n"
        f"≥5 m [{un12['ge_5m_outward_bound'][0]},{un12['ge_5m_outward_bound'][1]}], ≥10 m [{un12['ge_10m_outward_bound'][0]},{un12['ge_10m_outward_bound'][1]}], 0 cross\n"
        f"Lankershim (n={lk_n}): ≥10 m {lk_ge10}, 0 cross",
        transform=ax_b2.transAxes, ha="right", va="top", fontsize=4.75, linespacing=1.28, color="#334155", zorder=10,
    )
    ax_b2.set_xlim(-25.5, 47.5); ax_b2.set_ylim(0, max(counts) * 1.42)
    ax_b2.set_xlabel("Post-release peak minus full pre-release maximum (m)", fontsize=5.3)
    ax_b2.set_ylabel("Lane-cycles", fontsize=5.3)
    add_sr(fn, rows, "2b_hist", "peachtree_growth_hist", [float(v) for v in ctrs], [int(v) for v in counts], unit="lane_cycles")
    add_sr(fn, rows, "2b_lankershim", "lankershim_stop_to_move_counts", ["n_cycles", "ge_10m_growth", "pre_release_crossed", "post_release_crossed", "first_post_release_crossed"], [lk_n, lk_ge10, lk_pre_x, lk_post_x, lk_first_post], auxs=["clock=stop_to_move_inferred"] * 5, unit="lane_cycles")
    add_sr(fn, rows, "2b_cycles", "peachtree_all_cycles", [f"{c['session']}|s{c['section_id']}|{c['dir_label']}|{i}" for i, c in enumerate(all_cyc)], [float(c["post_growth_above_full_pre_max_m"]) for c in all_cyc], auxs=[f"lag_s={c['peak_lag_s']}" for c in all_cyc], unit="m")
    add_sr(fn, rows, "2b_bounds", "unrounded_outward_bounds", ["common_ge5m", "common_ge10m", "union_ge5m", "union_ge10m", "union_max_m"], [cm12["ge_5m_outward_bound"][0], cm12["ge_10m_outward_bound"][0], un12["ge_5m_outward_bound"][0], un12["ge_10m_outward_bound"][0], un12["max_growth_ub_outward_m"]], ci_los=[cm12["ge_5m_outward_bound"][0], cm12["ge_10m_outward_bound"][0], un12["ge_5m_outward_bound"][0], un12["ge_10m_outward_bound"][0], ""], ci_his=[cm12["ge_5m_outward_bound"][1], cm12["ge_10m_outward_bound"][1], un12["ge_5m_outward_bound"][1], un12["ge_10m_outward_bound"][1], un12["max_growth_ub_outward_m"]], auxs=[f"margin={cm12['min_margin_to_5m_m']}m", f"margin={cm12['min_margin_to_10m_m']}m", "n=148", "n=148", "upper_cross=0"], unit="count_or_m")

    # ------------------------------------------------------------------
    # 2c (mid-left): UDOT Signal 7181 post-green share + 5-model matched-inflow RMSE
    # ------------------------------------------------------------------
    sub_u = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 0], height_ratios=[0.46, 1.30], hspace=0.68)
    ax_u1 = fig.add_subplot(sub_u[0])
    mod.panel_tag(ax_u1, "c", dx=-0.16, dy=1.45)
    _clean_ax(ax_u1, grid_axis="none")
    sub_r = r1a["signal_7181_cycles_relationally_joined"]["by_regime"]["subcritical_psi_lt_1"]
    n_reach, n_postg = sub_r["n_reach_adv"], sub_r["n_post_green_first_reach"]
    n_red = n_reach - n_postg
    pct_red, pct_pg = 100.0 * n_red / n_reach, 100.0 * n_postg / n_reach
    ax_u1.barh([0], [pct_red], color=mod.C_SLATE, height=0.58)
    ax_u1.barh([0], [pct_pg], left=[pct_red], color=mod.C_CORAL, height=0.58)
    ax_u1.text(pct_red / 2, 0, f"Red / at green: {pct_red:.1f}%", ha="center", va="center", color="white", fontsize=5.0, fontweight="bold")
    ax_u1.text(pct_red + pct_pg / 2, 0, f"Strict post-green: {pct_pg:.1f}% (+19 s)", ha="center", va="center", color="white", fontsize=5.0, fontweight="bold")
    ax_u1.set_xlim(0, 100); ax_u1.set_yticks([])
    ax_u1.set_xlabel("Share of 464 crossings (3.69% of 5,471 cycles strict post-green)", fontsize=5.0)
    ax_u1.set_title("UDOT Signal 7181: arrival timing & matched-inflow RMSE", fontsize=5.95, pad=4)
    add_sr(fn, rows, "2c_udot_share", "udot_arrival_timing", ["red_or_at_green", "strict_post_green"], [pct_red, pct_pg], auxs=[f"n={n_red}", f"n={n_postg}_med19s"], unit="percent")
    v7_c = r1a["signal_7181_cycles_v7_2lane_sensitivity"]
    c_items = [
        ("all_reach_day", v7_c["primary_day_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"]),
        ("all_reach_day_approach", v7_c["day_approach_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"]),
        ("post_green_day", v7_c["primary_day_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"]),
        ("post_green_day_approach", v7_c["day_approach_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"]),
    ]
    add_sr(fn, rows, "2c_udot_2lane_sens", "within_cluster_weighted_pp", [k for k, _ in c_items], [100.0 * float(d["day_cluster_weighted_diff"]) for _, d in c_items], auxs=[f"perm_p={float(d['day_cluster_weighted_perm_p']):.6g}" for _, d in c_items], unit="percentage_points")
    add_sr(fn, rows, "2c_udot_2lane_sens", "pooled_risk_diff_pp", [k for k, _ in c_items], [100.0 * float(d["risk_diff"]) for _, d in c_items], [100.0 * float(d["risk_diff_cluster_ci95"][0]) for _, d in c_items], [100.0 * float(d["risk_diff_cluster_ci95"][1]) for _, d in c_items], unit="percentage_points")

    ax_u2 = fig.add_subplot(sub_u[1])
    _clean_ax(ax_u2, grid_axis="x")
    ud_fix = v25_aud["udot_ltm_self_contained_audit"]["may2018_before_vs_after_ltm_fix"]
    dev_f = ud_fix["strict_DEV"]["fixed"]["models_matched_ctm_inflow"]
    cnf_f = ud_fix["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]
    dev_old = ud_fix["strict_DEV"]["old"]["models_matched_ctm_inflow"]
    cnf_old = ud_fix["strict_CONF"]["old"]["models_matched_ctm_inflow"]
    m_keys = [
        ("CycleAvg_4h_Const", "Cycle-avg 4 h"),
        ("CycleAvg_108s_Rolling", "Cycle-avg 108 s"),
        ("PointQueue", "Point-queue"),
        ("Newell_LTM", "Newell-LTM"),
        ("Godunov_CTM", "Godunov-CTM"),
    ]
    yu = np.arange(len(m_keys)); hu = 0.34
    dv = [float(dev_f[k]["rmse_stopzone_daymean"]) for k, _ in m_keys]
    cv = [float(cnf_f[k]["rmse_stopzone_daymean"]) for k, _ in m_keys]
    pct_vs_ref = [float(cnf_f[k]["vs_4h_const_stopzone_pct"]) for k, _ in m_keys]
    ax_u2.barh(yu - hu / 2, dv, height=hu, color=mod.C_NAVY, alpha=0.88, label="May 1–18 (28 app.-d)", zorder=3)
    ax_u2.barh(yu + hu / 2, cv, height=hu, color=mod.C_TEAL, alpha=0.90, label="May 21–31 (18 app.-d)", zorder=3)
    for i, pct in enumerate(pct_vs_ref):
        pct_str = f"{pct:+.1f}%".replace("-", "\u2212")
        tag = f"{cv[i]:.3f} ({pct_str})" if i > 0 else f"{cv[i]:.3f} (ref)"
        ax_u2.text(max(dv[i], cv[i]) + 0.015, i, tag, va="center", fontsize=4.95, color=mod.C_SLATE, fontweight="bold" if i == 4 else "normal")
    ax_u2.set_yticks(yu); ax_u2.set_yticklabels([lb for _, lb in m_keys], fontsize=4.85)
    ax_u2.invert_yaxis(); ax_u2.set_xlim(0, 1.04)
    ax_u2.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax_u2.set_xlabel(r"10-s stop-zone RMSE ($\min(1, Q/K_{\mathrm{zone}})$ or terminal cell)", fontsize=5.1)
    ax_u2.legend(loc="lower right", frameon=False, fontsize=4.85)
    add_sr(fn, rows, "2c_udot_rmse", "dev_may01_18", [k for k, _ in m_keys], dv, auxs=[f"link_avg={dev_f[k]['rmse_link_daymean']:.4f};old_stop={dev_old[k]['rmse_stopzone_daymean']:.4f}" for k, _ in m_keys], unit="rmse_occ")
    add_sr(fn, rows, "2c_udot_rmse", "conf_may21_31", [k for k, _ in m_keys], cv, auxs=[f"pct={pct_vs_ref[i]:+.2f};r={cnf_f[k]['pearson_r_stopzone']:.4f};link_avg={cnf_f[k]['rmse_link_daymean']:.4f};old_stop={cnf_old[k]['rmse_stopzone_daymean']:.4f}" for i, (k, _) in enumerate(m_keys)], unit="rmse_occ")

    # ------------------------------------------------------------------
    # 2d (mid-right): California cropped 5-min phase diagram + monthly wedge ratios
    # ------------------------------------------------------------------
    sub_d = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[1, 1], width_ratios=[1.30, 0.90], wspace=0.45)
    ax_d1 = fig.add_subplot(sub_d[0])
    mod.panel_tag(ax_d1, "d", dx=-0.22, dy=1.12)
    _clean_ax(ax_d1, grid_axis="none")
    grid = r2["h1_pooled_5m_phase_grid_2d"]
    phi_edges = sorted({float(c["phi_bin"][0]) for c in grid} | {float(c["phi_bin"][1]) for c in grid})
    sow_edges = sorted({float(c["sow_bin"][0]) for c in grid} | {float(c["sow_bin"][1]) for c in grid})
    phi_idx = {v: i for i, v in enumerate(phi_edges[:-1])}
    sow_idx = {v: i for i, v in enumerate(sow_edges[:-1])}
    z = np.full((len(sow_edges) - 1, len(phi_edges) - 1), np.nan)
    gx, gy, gaux = [], [], []
    for cell in grid:
        pb, sb = cell["phi_bin"], cell["sow_bin"]
        real_r, ctrl_r = float(cell["real_sh_b"]), float(cell["placebo_sh_b"])
        sh_pct = 100.0 * real_r
        if cell["n_real"] >= 15 and cell["n_placebo"] >= 15:
            z[sow_idx[float(sb[0])], phi_idx[float(pb[0])]] = sh_pct
        gx.append(f"{pb[0]}-{pb[1]}|{sb[0]}-{sb[1]}"); gy.append(sh_pct)
        rr_str = f"{float(cell['excess_ratio']):.3f}" if ctrl_r > 0.0 else "NA_zero_ctrl"
        gaux.append(f"n_inc={cell['n_real']};n_ctrl={cell['n_placebo']};inc_rate={real_r:.4f};ctrl_rate={ctrl_r:.4f};rr={rr_str}")
    add_sr(fn, rows, "2d_ca_grid", "ca_5m_phase_grid", gx, gy, auxs=gaux, unit="percent")

    cmap2 = LinearSegmentedColormap.from_list("ca_sh", ["#F8FAFC", "#CCFBF1", "#2DD4BF", "#0F766E", "#134E4A"])
    im = ax_d1.pcolormesh(np.array(phi_edges), np.array(sow_edges), np.ma.masked_invalid(z), cmap=cmap2, vmin=0.0, vmax=12.0, shading="flat")
    sc = np.linspace(0.0, 0.85, 200)
    ax_d1.plot(1.0 - sc, sc, color=mod.C_CORAL, lw=1.6)
    ax_d1.axvline(1.0, color=mod.C_NAVY, lw=1.3, ls="--")
    # Inline curve labels + clean frameless region labels (uncovering data cells!)
    soft_pill = dict(boxstyle="round,pad=0.20", fc="white", ec="none", alpha=0.82)
    ax_d1.text(0.68, 0.67, "Shadow\nwedge", color=mod.C_CORAL, fontsize=4.9, fontweight="bold", ha="center", va="center", linespacing=1.22, bbox=soft_pill)
    ax_d1.text(0.24, 0.77, r"$\Psi=1$", color=mod.C_CORAL, fontsize=4.8, fontweight="bold", ha="center", va="center", bbox=soft_pill)
    ax_d1.text(1.05, 0.08, r"$\Phi=1$", color=mod.C_NAVY, fontsize=4.8, fontweight="bold", ha="left", va="bottom", bbox=soft_pill)
    ax_d1.text(1.66, 0.36, "Supercrit.\n($\\Phi \\geq 1$)", color=mod.C_NAVY, fontsize=4.9, linespacing=1.22, fontweight="bold", ha="center", bbox=soft_pill)
    ax_d1.text(0.96, 0.96, "$\\Phi\\in[3,100)$:\n35.7/34.4%", transform=ax_d1.transAxes, ha="right", va="top", fontsize=4.75, linespacing=1.22, color="#334155", bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88))
    cb = fig.colorbar(im, ax=ax_d1, fraction=0.055, pad=0.025)
    cb.set_label("Rate (%)", fontsize=5.0, labelpad=2); cb.ax.tick_params(labelsize=5.0, pad=2)
    ax_d1.set_xlim(0.0, 2.2); ax_d1.set_ylim(0.0, 0.85)
    ax_d1.set_xlabel(r"Reach $\Phi = s\Delta/L$", fontsize=5.2); ax_d1.set_ylabel(r"Ratio $s/w$", fontsize=5.2)
    ax_d1.set_title("CA 5-min phase proxy ($\\Phi \\leq 2.2$)", fontsize=5.65, pad=4)

    ax_d2 = fig.add_subplot(sub_d[1])
    _clean_ax(ax_d2, grid_axis="y")
    months = ["2023-05", "2023-10", "2024-05", "2024-10", "2024-11"]
    m_lbls = ["23-05", "23-10", "24-05", "24-10", "24-11"]
    xm = np.arange(len(months)); wm = 0.36
    r_w = [r2["h1_by_month"][m]["matched_real_only"]["wedges"]["shadow_wedge"] for m in months]
    p_w = [r2["h1_by_month"][m]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"] for m in months]
    r_unc = [100.0 * w_i["n_sh_b"] / w_i["n"] for w_i in r_w]
    p_unc = [100.0 * w_i["n_sh_b"] / w_i["n"] for w_i in p_w]
    ax_d2.bar(xm - wm / 2, r_unc, width=wm, color=mod.C_CORAL, alpha=0.90, label="Incident", zorder=3)
    ax_d2.bar(xm + wm / 2, p_unc, width=wm, color=mod.C_LGRAY, edgecolor=mod.C_SLATE, lw=0.4, label="Control", zorder=3)
    for xi, rv, pv in zip(xm, r_unc, p_unc):
        ax_d2.text(xi, max(rv, pv) + 0.16, f"{rv / max(1e-9, pv):.2f}×", ha="center", va="bottom", fontsize=4.9, fontweight="bold", color=mod.C_CORAL)
    ax_d2.set_xlim(-0.5, 4.5)
    ax_d2.set_xticks(xm); ax_d2.set_xticklabels(m_lbls, rotation=54, fontsize=5.0)
    ax_d2.set_ylim(0, 6.6); ax_d2.set_ylabel("Wedge shadow (%)", fontsize=5.1)
    ax_d2.set_title("Wedge crude ratio", fontsize=5.8, pad=4)
    ax_d2.legend(loc="upper left", frameon=False, fontsize=4.95)
    add_sr(fn, rows, "2d_wedge", "wedge_uncond_incident", months, r_unc, auxs=[f"{w_i['n_sh_b']}/{w_i['n']}" for w_i in r_w], unit="percent")
    add_sr(fn, rows, "2d_wedge", "wedge_uncond_comparison", months, p_unc, auxs=[f"{w_i['n_sh_b']}/{w_i['n']}" for w_i in p_w], unit="percent")

    # ------------------------------------------------------------------
    # 2e (bottom full-width): Grain-separated cross-city matched contrasts (italic P!)
    # ------------------------------------------------------------------
    sub_e = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[2, :], width_ratios=[6.0, 3.0, 1.35], wspace=0.22)
    pa_d = r1c["strictly_causal_past_only_baseline"]["paired_1to1_mcnemar_day_clustered"]
    pa_p, pa_sb, pa_sn = pa_d["prop_dm"], pa_d["sh_b_dm"], pa_d["sh_n_dm"]
    au_c = r1d["paired_1to1_combined"]

    ca_items = []
    for m in months:
        mr = r2["h1_by_month"][m]["matched_real_only"]
        mp = r2["h1_by_month"][m]["placebo_all_raw_excluded"]
        inc_p = sum(int(w_i["n_prop"]) for w_i in mr["wedges"].values())
        ctrl_p = sum(int(w_i["n_prop"]) for w_i in mp["wedges"].values())
        ca_items.append((f"Prop.\n{m[2:]}", 100.0 * inc_p / mr["n"], 100.0 * ctrl_p / mp["n"], inc_p / max(1, ctrl_p), f"{inc_p}/{ctrl_p}", f"{inc_p}/{ctrl_p}", mod.C_NAVY))
    m11r, m11p = r2["h1_by_month"]["2024-11"]["matched_real_only"], r2["h1_by_month"]["2024-11"]["placebo_all_raw_excluded"]
    m11_n_inc = sum(int(w_i["n_sh_b"]) for w_i in m11r["wedges"].values())
    m11_n_ctrl = sum(int(w_i["n_sh_b"]) for w_i in m11p["wedges"].values())
    ca_items.append(("Shadow\n24-11", 100.0 * m11_n_inc / m11r["n"], 100.0 * m11_n_ctrl / m11p["n"], m11_n_inc / max(1, m11_n_ctrl), f"{m11_n_inc}/{m11_n_ctrl}", f"{m11_n_inc}/{m11_n_ctrl}", mod.C_TEAL))

    pa_items = [
        ("Upstream\nprop.", 100 * pa_p["real_rate"], 100 * pa_p["placebo_rate"], pa_p["rate_ratio"], f"$\\mathit{{P}}={pa_p['mcnemar_exact_two_sided_p']:.4f}$", f"P={pa_p['mcnemar_exact_two_sided_p']:.4f}", mod.C_AMBER),
        ("Broad\nshadow", 100 * pa_sb["real_rate"], 100 * pa_sb["placebo_rate"], pa_sb["rate_ratio"], f"$\\mathit{{P}}={pa_sb['mcnemar_exact_two_sided_p']:.2f}$", f"P={pa_sb['mcnemar_exact_two_sided_p']:.2f}", mod.C_GRAY),
        ("Narrow\nshadow", 100 * pa_sn["real_rate"], 100 * pa_sn["placebo_rate"], pa_sn["rate_ratio"], f"\u22128.72 pp\n$\\mathit{{P}}={pa_sn['mcnemar_exact_two_sided_p']:.4f}$", f"\u22128.72 pp P={pa_sn['mcnemar_exact_two_sided_p']:.4f}", mod.C_CORAL),
    ]
    au_items = [
        ("Upstream\nprop.", 100 * au_c["real_prop_rate"], 100 * au_c["placebo_prop_rate"], au_c["real_prop_rate"] / au_c["placebo_prop_rate"], f"n=50\n$\\mathit{{P}}={au_c['mcnemar_exact_two_sided_p']:.1f}$", f"n=50 P={au_c['mcnemar_exact_two_sided_p']:.1f}", mod.C_GRAY),
    ]

    wc = 0.37
    for si, (grp_tag, grp_title, grp_ylim, grp_ylabel, gitems) in enumerate((
        ("ca_5min", "California freeways (5-min loop speed)", 24.0, "Cohort rate (%)", ca_items),
        ("paris_1h", "Paris arterials (1-h occupancy, n=149)", 49.0, "1-h indicator (%)", pa_items),
        ("austin_15m", "Austin (15-min, n=50)", 32.0, "15-min rate (%)", au_items),
    )):
        axc = fig.add_subplot(sub_e[si])
        _clean_ax(axc, grid_axis="y")
        if si == 0:
            mod.panel_tag(axc, "e", dx=-0.13, dy=1.16)
        xi = np.arange(len(gitems))
        for j, (lb, rv, pv, rr, note_disp, note_csv, col) in enumerate(gitems):
            axc.bar(j - wc / 2, rv, width=wc, color=col, alpha=0.92, label="Incident / closure" if (si == 0 and j == 0) else None, zorder=3)
            axc.bar(j + wc / 2, pv, width=wc, color=mod.C_LGRAY, edgecolor=mod.C_SLATE, lw=0.45, label="Matched comparison" if (si == 0 and j == 0) else None, zorder=3)
            axc.text(j, max(rv, pv) + grp_ylim * 0.035, f"{rr:.2f}×\n{note_disp}", ha="center", va="bottom", fontsize=5.0, fontweight="bold", color=col, linespacing=1.30)
        axc.set_xticks(xi); axc.set_xticklabels([it[0] for it in gitems], fontsize=5.0, linespacing=1.30)
        axc.tick_params(axis="x", pad=3.05)
        axc.set_ylim(0, grp_ylim); axc.set_ylabel(grp_ylabel, fontsize=5.3)
        axc.set_title(grp_title, fontsize=5.8, pad=4)
        if si == 0:
            axc.legend(loc="upper right", frameon=False, fontsize=4.95)
        add_sr(fn, rows, f"2e_{grp_tag}", "incident_rate", [it[0].replace("\n", " ") for it in gitems], [it[1] for it in gitems], auxs=[f"rr={it[3]:.3f};{it[5]}" for it in gitems], unit="percent")
        add_sr(fn, rows, f"2e_{grp_tag}", "comparison_rate", [it[0].replace("\n", " ") for it in gitems], [it[2] for it in gitems], unit="percent")

    fig.subplots_adjust(left=0.075, right=0.985, top=0.955, bottom=0.065)
    mod.save_fig(fig, "Fig2")
    mod.save_csv(fn, rows)
