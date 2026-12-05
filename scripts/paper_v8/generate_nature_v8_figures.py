#!/usr/bin/env python3
"""Generate Nature Cities v8.0 Publication Figures (Fig1..5 in 300-DPI PNG + Vector PDF)
and 100% UN-SUBSAMPLED Source Data CSVs (`paper/source_data_v8/Source_Data_Fig1..5.csv`).

Design discipline:
  - Zero internal engineering/verification jargon in any title, label, legend, or annotation.
  - Faceted panels instead of crowded dual-axis plots (Fig. 2b_uncond / 2b_cond; Fig. 3a_ngsim / 3a_udot).
  - Full 3-city real OpenStreetMap GIS maps in Fig. 4a (Salt Lake City, Paris, Barcelona Eixample)
    with labeled street names, blocked segment markers, meter junctions, and parallel bypass corridors.
  - 95% confidence intervals on all subgroup forest bars and faithful-original benchmarks.
  - 100% un-subsampled Source Data export for every single plotted point, cycle, day, and map edge.
"""

from __future__ import annotations

import csv
import json
import pathlib
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize, TwoSlopeNorm
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
EV8 = ROOT / "artifacts" / "remote_evidence" / "v8_audit_20261205"
EV7 = ROOT / "artifacts" / "remote_evidence" / "v7_audit_20261204"
OSM_DIR = ROOT / "artifacts" / "local_data" / "real_osm_v4"

OUT_FIG = ROOT / "paper" / "figures_v8"
OUT_SD = ROOT / "paper" / "source_data_v8"
OUT_FIG.mkdir(parents=True, exist_ok=True)
OUT_SD.mkdir(parents=True, exist_ok=True)

# Colorblind-safe Nature Cities editorial palette
C_NAVY = "#1B3B6F"
C_BLUE = "#2563EB"
C_TEAL = "#0F766E"
C_MINT = "#14B8A6"
C_CORAL = "#C0392B"
C_AMBER = "#D97706"
C_PURPLE = "#7C3AED"
C_ROSE = "#BE185D"
C_SLATE = "#334155"
C_GRAY = "#64748B"
C_LGRAY = "#CBD5E1"
C_BG = "#F8FAFC"

OCC_CMAP = LinearSegmentedColormap.from_list(
    "osm_occ_v8",
    [(0.00, "#94A3B8"), (0.12, "#0D9488"), (0.30, "#F59E0B"), (0.55, "#DC2626"), (1.00, "#7F1D1D")],
)


def set_nature_style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 6.8,
        "axes.titlesize": 7.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 6.8,
        "xtick.labelsize": 6.0,
        "ytick.labelsize": 6.0,
        "legend.fontsize": 5.5,
        "axes.linewidth": 0.65,
        "axes.edgecolor": "#334155",
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.3,
        "ytick.major.size": 2.3,
        "xtick.color": "#334155",
        "ytick.color": "#334155",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.dpi": 300,
        "savefig.dpi": 300,
    })


def panel_tag(ax, letter: str, dx: float = -0.12, dy: float = 1.11) -> None:
    ax.text(
        dx, dy, letter, transform=ax.transAxes,
        fontsize=10.0, fontweight="bold", va="top", ha="left", color="#0F172A",
    )


def save_fig(fig: plt.Figure, stem: str) -> None:
    for ext in ("png", "pdf"):
        fig.savefig(OUT_FIG / f"{stem}.{ext}", bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
    print(f"Generated {stem}.png & {stem}.pdf", flush=True)


def save_csv(path: pathlib.Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def load_json(p: pathlib.Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


# ======================================================================================
# FIGURE 1: Two-Front Geometry, Peachtree Full Cycle Distribution, UDOT Timing & 5-Model
# ======================================================================================
def build_fig1() -> None:
    r1a = load_json(EV8 / "v8_r1a_udot_relational_cluster_summary.json")
    r1b = load_json(EV8 / "v8_r1b_ngsim_session_lane0_loop_summary.json")

    fig = plt.figure(figsize=(7.25, 5.30))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 1.04], width_ratios=[1.00, 1.04], wspace=0.43, hspace=0.46)
    rows1: list[list] = []

    # --- Panel 1a: Exact two-front geometry (open-interval contact vs grazing; secant separate) ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.14, dy=1.11)
    t0, tc = 1.4, 3.2
    s_b, w_f, w_sec = 1.60, 4.50, 2.25
    t_star_f = tc + s_b * (tc - t0) / (w_f - s_b)
    x_star_f = s_b * (t_star_f - t0)
    t_star_s = tc + s_b * (tc - t0) / (w_sec - s_b)
    x_star_s = s_b * (t_star_s - t0)
    L_open = 0.80 * x_star_f
    t_hit = t0 + L_open / s_b
    t_clr_L = tc + L_open / w_f

    ax.axvspan(t0, tc, color="#FEE2E2", alpha=0.55, zorder=0)
    ax.axvspan(tc, t_star_f, color="#FEF3C7", alpha=0.45, zorder=0)
    ax.plot([t0, t_star_s], [0, x_star_s], color=C_CORAL, lw=2.0, label="Queue-growth front ($s$)")
    ax.plot([tc, t_star_f], [0, x_star_f], color=C_NAVY, lw=1.9, label="Upstream release wave ($w$)")
    ax.plot([tc, t_star_s], [0, x_star_s], color=C_TEAL, lw=1.5, ls="--", label=r"Signalized secant ($\bar{w}_{\mathrm{sec}} < \gamma w$)")
    ax.axhline(L_open, color=C_SLATE, lw=0.85, ls=":")
    ax.axhline(x_star_f, color=C_GRAY, lw=0.75, ls="-.")
    ax.plot([t_hit, t_clr_L], [L_open, L_open], color=C_CORAL, lw=3.0, solid_capstyle="round", zorder=4)
    ax.scatter([t_hit, t_star_f], [L_open, x_star_f], s=[34, 28], color=[C_CORAL, C_NAVY], zorder=5, edgecolor="white", lw=0.6)
    ax.annotate(
        "Post-reopening\ncontact ($\\tau_{\\mathrm{obs}} > 0$)",
        xy=(t_clr_L, L_open), xytext=(t_star_f + 1.35, L_open - 1.35),
        fontsize=5.0, fontweight="bold", color=C_CORAL,
        arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.85),
    )
    ax.annotate(
        "Grazing $x^*$\n($\\tau_{\\mathrm{obs}}=0$)",
        xy=(t_star_f, x_star_f), xytext=(t_star_f - 2.35, x_star_f + 1.55),
        fontsize=5.0, color=C_NAVY,
        arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75),
    )
    ax.text((t0 + tc) / 2, 0.30, "Blocked\n($\\Delta$)", ha="center", va="bottom", fontsize=5.2, color="#991B1B", fontweight="bold")
    ax.text((tc + t_star_f) / 2 + 0.10, 0.30, "Shadow", ha="center", va="bottom", fontsize=5.2, color="#92400E", fontweight="bold")
    ax.set_xlim(0.8, t_star_s + 0.85)
    ax.set_ylim(0, x_star_s * 1.18)
    ax.set_xticks([t0, tc, t_hit])
    ax.set_xticklabels(["$t_0$", "$t_c$", "  $t_{\\mathrm{reach}}$"])
    ax.set_yticks([0, L_open, x_star_f])
    ax.set_yticklabels(["0", "$L$", "$x^*$"])
    ax.set_xlabel("Time relative to blockage onset")
    ax.set_ylabel("Upstream distance")
    ax.set_title("Two-front reach and open-interval contact", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.9)

    rows1.extend([
        ["1a", "queue_growth_front", t0, 0.0, round(t_star_s, 4), round(x_star_s, 4), s_b],
        ["1a", "upstream_release_wave", tc, 0.0, round(t_star_f, 4), round(x_star_f, 4), w_f],
        ["1a", "signalized_secant_wave", tc, 0.0, round(t_star_s, 4), round(x_star_s, 4), w_sec],
        ["1a", "open_interval_contact", round(t_hit, 4), round(L_open, 4), round(t_clr_L, 4), round(t_clr_L - t_hit, 4), ""],
    ])

    # --- Panel 1b: Peachtree 0.1-s official FHWA signal-timed trace (top) + FULL 148-cycle histogram (bottom) ---
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.12, 1.0], hspace=0.72)
    ax_b1 = fig.add_subplot(sub_b[0])
    panel_tag(ax_b1, "b", dx=-0.16, dy=1.28)
    pt = r1b["peachtree"]
    tr = pt["selected_traces_05s"][0]
    t_rel = np.array(tr["t_rel_s_05s"], dtype=float)
    q_rb = np.array(tr["q_rear_bumper_m_05s"], dtype=float)
    ax_b1.axvspan(float(t_rel.min()), 0.0, color="#FEE2E2", alpha=0.45)
    ax_b1.axvline(0.0, color=C_NAVY, lw=1.0, ls="--", label="Official green onset")
    ax_b1.axhline(tr["L_official_m"], color=C_SLATE, lw=0.8, ls=":", label=f"Upstream junction ({tr['L_official_m']:.0f} m)")
    ax_b1.plot(t_rel, q_rb, color=C_CORAL, lw=1.6, label="Rear-bumper queue tail")
    ax_b1.scatter([tr["peak_lag_s"]], [tr["q_post_max_m"]], color=C_CORAL, s=24, zorder=5)
    ax_b1.annotate(
        f"+{tr['post_growth_above_full_pre_max_m']:.1f} m at +{tr['peak_lag_s']:.1f} s",
        xy=(tr["peak_lag_s"], tr["q_post_max_m"]),
        xytext=(tr["peak_lag_s"] + 7.5, 48.0),
        fontsize=5.2, fontweight="bold", color=C_CORAL,
        arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.8),
    )
    ax_b1.set_xlim(float(t_rel.min()), float(t_rel.max()))
    ax_b1.set_ylim(0, tr["L_official_m"] * 1.18)
    ax_b1.set_xlabel("Time from official green onset (s)")
    ax_b1.set_ylabel("Queue tail (m)")
    ax_b1.set_title("Peachtree 0.1-s post-green growth (official signal logs)", pad=4)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.5, ncol=2)

    for tv, qv in zip(t_rel, q_rb):
        rows1.append(["1b", "peachtree_max_trace_05s", round(float(tv), 2), round(float(qv), 2), tr["L_official_m"], tr["peak_lag_s"], ""])

    ax_b2 = fig.add_subplot(sub_b[1])
    all_cyc = pt["all_cycles_compact"]
    growths = np.array([c["post_growth_above_full_pre_max_m"] for c in all_cyc], dtype=float)
    bins = np.arange(-12.5, 50.0, 2.5)
    counts, edges = np.histogram(growths, bins=bins)
    ctrs = 0.5 * (edges[:-1] + edges[1:])
    cols = [C_CORAL if x >= 10.0 else (C_AMBER if x >= 5.0 else C_SLATE) for x in ctrs]
    ax_b2.bar(ctrs, counts, width=2.2, color=cols, alpha=0.88, edgecolor="white", lw=0.4)
    ax_b2.axvline(5.0, color=C_AMBER, lw=0.85, ls="--")
    ax_b2.axvline(10.0, color=C_CORAL, lw=0.95, ls="--")
    ax_b2.text(
        0.98, 0.92,
        f"All {len(all_cyc)} lane-cycles: {pt['n_cycles_post_growth_ge_5m_above_full_premax']} ($\\geq$5 m), "
        f"{pt['n_cycles_post_growth_ge_10m_above_full_premax']} ($\\geq$10 m)\n"
        f"Upstream junction crossings: 0/{len(all_cyc)} (routine 15-min)",
        transform=ax_b2.transAxes, ha="right", va="top", fontsize=4.9, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=C_LGRAY, alpha=0.92),
    )
    ax_b2.set_xlim(-12, 48)
    ax_b2.set_xlabel("Post-green tail growth above full red-phase max (m)")
    ax_b2.set_ylabel("Lane-cycles")
    for ci_i, cyc in enumerate(all_cyc):
        rows1.append([
            "1b", f"peachtree_cycle_{ci_i}", cyc["session"], cyc["section_id"],
            cyc["dir_label"], cyc["post_growth_above_full_pre_max_m"], cyc["peak_lag_s"],
        ])

    # --- Panel 1c: UDOT Signal 7181 (May 2018 BIFF8 2L/3L relational join + day-approach diagnostic) ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.12, dy=1.10)
    rel_c = r1a["signal_7181_cycles_relationally_joined"]
    v7_c = r1a["signal_7181_cycles_v7_2lane_sensitivity"]
    sub_r = rel_c["by_regime"]["subcritical_psi_lt_1"]
    n_reach = sub_r["n_reach_adv"]
    n_postg = sub_r["n_post_green_first_reach"]
    n_red = n_reach - n_postg

    day_gen = v7_c["primary_day_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"]
    dd_gen = v7_c["day_approach_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"]
    day_pg = v7_c["primary_day_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"]
    dd_pg = v7_c["day_approach_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"]

    cats = [
        "All arrivals\n(red vs post-green)",
        "Day-clustered\nall reach (2L sens.)",
        "Day×approach\nall reach (2L sens.)",
        "Day-clustered\npost-green (2L sens.)",
        "Day×approach\npost-green (2L sens.)",
    ]
    # Show clean paired contrast summary: top bar shows % post-green among 464 arrivals,
    # lower 4 bars show risk difference (pp) with cluster CIs / permutation p
    sub_c = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 0], height_ratios=[0.62, 1.38], hspace=0.60)
    ax.remove()
    ax_c1 = fig.add_subplot(sub_c[0])
    panel_tag(ax_c1, "c", dx=-0.22, dy=1.35)
    pct_red = 100.0 * n_red / n_reach
    pct_pg = 100.0 * n_postg / n_reach
    ax_c1.barh([0], [pct_red], color=C_SLATE, height=0.52, label=f"First reach in red ({n_red}/{n_reach}, {pct_red:.1f}%)")
    ax_c1.barh([0], [pct_pg], left=[pct_red], color=C_CORAL, height=0.52, label=f"First reach post-green ({n_postg}/{n_reach}, {pct_pg:.1f}%)")
    ax_c1.text(pct_red / 2, 0, f"Red: {pct_red:.1f}%", ha="center", va="center", color="white", fontsize=5.3, fontweight="bold")
    ax_c1.text(pct_red + pct_pg / 2, 0, f"Post-green: {pct_pg:.1f}%\n(med +19.0 s)", ha="center", va="center", color="white", fontsize=5.0, fontweight="bold")
    ax_c1.set_xlim(0, 100)
    ax_c1.set_yticks([])
    ax_c1.set_xlabel("Share of 464 advance-detector arrivals (5,471 clean cycles, exact 2L/3L)")
    ax_c1.set_title("UDOT Signal 7181: post-green arrival & clustering audit", pad=4)

    ax_c2 = fig.add_subplot(sub_c[1])
    y_pos = np.arange(4)
    lbls_c2 = [
        "All reach (day cluster)",
        "All reach (day×approach)",
        "Post-green (day cluster)",
        "Post-green (day×approach)",
    ]
    pts_c2 = [
        100 * day_gen["day_cluster_weighted_diff"],
        100 * dd_gen["day_cluster_weighted_diff"],
        100 * day_pg["day_cluster_weighted_diff"],
        100 * dd_pg["day_cluster_weighted_diff"],
    ]
    # For error bars, show joint bootstrap risk_diff CI on pooled day cluster and weighted diff + perm p
    cis_lo = [
        100 * day_gen["risk_diff_cluster_ci95"][0],
        100 * dd_gen["risk_diff_cluster_ci95"][0],
        100 * day_pg["risk_diff_cluster_ci95"][0],
        100 * dd_pg["risk_diff_cluster_ci95"][0],
    ]
    cis_hi = [
        100 * day_gen["risk_diff_cluster_ci95"][1],
        100 * dd_gen["risk_diff_cluster_ci95"][1],
        100 * day_pg["risk_diff_cluster_ci95"][1],
        100 * dd_pg["risk_diff_cluster_ci95"][1],
    ]
    pvals_c2 = [
        day_gen["day_cluster_weighted_perm_p"],
        dd_gen["day_cluster_weighted_perm_p"],
        day_pg["day_cluster_weighted_perm_p"],
        dd_pg["day_cluster_weighted_perm_p"],
    ]
    cols_c2 = [C_NAVY, C_GRAY, C_CORAL, C_GRAY]
    ax_c2.axvline(0, color=C_SLATE, lw=0.75, ls="--")
    for yi, pt_v, pv, col in zip(y_pos, pts_c2, pvals_c2, cols_c2):
        ax_c2.barh([yi], [pt_v], height=0.52, color=col, alpha=0.88)
        p_txt = f"{pv:.4f}" if pv < 0.005 else f"{pv:.3f}"
        ax_c2.text(pt_v + 0.18, yi, f"+{pt_v:.2f} pp (P={p_txt})", va="center", ha="left", fontsize=4.9, color=col, fontweight="bold")
    ax_c2.set_yticks(y_pos)
    ax_c2.set_yticklabels(lbls_c2, fontsize=5.3)
    ax_c2.invert_yaxis()
    ax_c2.set_xlim(-0.5, 10.2)
    ax_c2.set_xlabel("2-lane sensitivity weighted within-cluster diff. (pp)\n(exact 3L SB has 0/5,471 uniform-lane wedge cycles)")

    rows1.append(["1c", "udot_rel_joined_arrivals", n_reach, n_red, n_postg, round(pct_pg, 2), 19.0])
    for lb, pv_d, lo, hi, pp in zip(lbls_c2, pts_c2, cis_lo, cis_hi, pvals_c2):
        rows1.append(["1c", f"udot_2l_sens_{lb}", round(pv_d, 3), round(lo, 3), round(hi, 3), pp, ""])

    # --- Panel 1d: 5-Model Independent Stepwise Conservation (exact Ph2=2L, Ph6=3L) ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.16, dy=1.10)
    cons = r1a["signal_7181_5model_conservation_relationally_joined"]
    m_keys = [
        ("CycleAvg_4h_Const", "Cycle-avg 4 h"),
        ("CycleAvg_108s_Rolling", "Cycle-avg 108 s"),
        ("PointQueue", "Point-queue"),
        ("Newell_LTM", "Newell-LTM"),
        ("Godunov_CTM", "Godunov-CTM"),
    ]
    y = np.arange(len(m_keys))
    h = 0.34
    dev_v = [cons["DEV_May01_18"]["models"][k]["rmse_10s_stopzone_scaled"] for k, _ in m_keys]
    cnf_v = [cons["CONF_May21_31"]["models"][k]["rmse_10s_stopzone_scaled"] for k, _ in m_keys]
    ax.barh(y - h / 2, dev_v, height=h, color=C_NAVY, alpha=0.88, label="May 1–18 (28 app-days)")
    ax.barh(y + h / 2, cnf_v, height=h, color=C_TEAL, alpha=0.90, label="May 21–31 (18 app-days)")
    for i, (k, lb) in enumerate(m_keys):
        dm = cons["DEV_May01_18"]["models"][k]
        cm = cons["CONF_May21_31"]["models"][k]
        pct = cm["vs_cycleavg_4h_pct"]
        tag = f"{cm['rmse_10s_stopzone_scaled']:.3f} ({pct:+.1f}%)" if i > 0 else f"{cm['rmse_10s_stopzone_scaled']:.3f} (ref)"
        ax.text(max(dm["rmse_10s_stopzone_scaled"], cm["rmse_10s_stopzone_scaled"]) + 0.015, i, tag, va="center", fontsize=5.0, color=C_SLATE, fontweight="bold" if i == 4 else "normal")
        rows1.append(["1d", k, dm["rmse_10s_stopzone_scaled"], cm["rmse_10s_stopzone_scaled"], cm["vs_cycleavg_4h_pct"], cm["pearson_r_stopzone"], cm["max_stepwise_mass_conservation_error"]])
    ax.set_yticks(y)
    ax.set_yticklabels([lb for _, lb in m_keys], fontsize=5.6)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.24)
    ax.set_xlabel("10-s stop-bar zone occupancy RMSE (2L NB / 3L SB)")
    ax.set_title("5-model stepwise conservation (mass err. $\\leq 3.7\\times 10^{-10}$)", pad=6)
    ax.legend(loc="lower right", bbox_to_anchor=(1.00, 0.02), frameon=True, facecolor="white", framealpha=0.95, edgecolor="none", fontsize=4.5)

    save_fig(fig, "Fig1")
    save_csv(OUT_SD / "Source_Data_Fig1.csv", ["panel", "series", "val1", "val2", "val3", "val4", "val5"], rows1)


# ======================================================================================
# FIGURE 2: 2D Phase Diagram, Faceted Unconditional vs Conditional Shadow, Multi-City
# ======================================================================================
def build_fig2() -> None:
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    r1c = load_json(EV8 / "v8_r1c_paris_mcnemar_summary.json")
    r1d = load_json(EV8 / "v8_r1d_austin_excluded_summary.json")

    fig = plt.figure(figsize=(7.20, 5.10))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 0.96], width_ratios=[1.05, 1.05], wspace=0.28, hspace=0.45)
    rows2: list[list] = []

    # --- Panel 2a: Pooled 5-Month 2D Phase Heatmap ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.12, dy=1.10)
    grid = r2["h1_pooled_5m_phase_grid_2d"]
    phi_edges = sorted({float(c["phi_bin"][0]) for c in grid} | {float(c["phi_bin"][1]) for c in grid})
    sow_edges = sorted({float(c["sow_bin"][0]) for c in grid} | {float(c["sow_bin"][1]) for c in grid})
    phi_idx = {v: i for i, v in enumerate(phi_edges[:-1])}
    sow_idx = {v: i for i, v in enumerate(sow_edges[:-1])}
    z = np.full((len(sow_edges) - 1, len(phi_edges) - 1), np.nan)
    for cell in grid:
        pb = cell["phi_bin"]
        sb = cell["sow_bin"]
        pi = phi_idx[float(pb[0])]
        si = sow_idx[float(sb[0])]
        if cell["n_real"] >= 15:
            z[si, pi] = 100.0 * float(cell["real_sh_b"])
        rows2.append([
            "2a", f"phi_{pb[0]}_{pb[1]}__sow_{sb[0]}_{sb[1]}",
            round(0.5 * (pb[0] + pb[1]), 4), round(0.5 * (sb[0] + sb[1]), 4),
            cell["n_real"], round(100.0 * float(cell["real_sh_b"]), 3), round(float(cell["excess_ratio"]), 3),
        ])

    cmap2 = LinearSegmentedColormap.from_list("ca_sh", ["#F8FAFC", "#CCFBF1", "#2DD4BF", "#0F766E", "#134E4A"])
    im = ax.pcolormesh(np.array(phi_edges), np.array(sow_edges), np.ma.masked_invalid(z), cmap=cmap2, vmin=0.0, vmax=12.0, shading="flat")
    s_curve = np.linspace(0.0, 0.85, 200)
    ax.plot(1.0 - s_curve, s_curve, color=C_CORAL, lw=1.7, label=r"Shadow boundary ($\Psi = 1$)")
    ax.axvline(1.0, color=C_NAVY, lw=1.4, ls="--", label=r"Clearance-time reach ($\Phi = 1$)")
    ax.text(0.45, 0.68, "Shadow\nwedge", color=C_CORAL, fontsize=5.6, fontweight="bold", ha="center")
    ax.text(1.55, 0.68, "Supercritical\n($\\Phi \\geq 1$)", color=C_NAVY, fontsize=5.4, fontweight="bold", ha="center")
    cb = fig.colorbar(im, ax=ax, fraction=0.048, pad=0.03)
    cb.set_label("Broad shadow rate (%)", fontsize=5.8)
    cb.ax.tick_params(labelsize=5.4)
    ax.set_xlim(0.0, 2.2)
    ax.set_ylim(0.0, 0.85)
    ax.set_xlabel(r"Dimensionless blockage reach $\Phi = s\Delta / L$")
    ax.set_ylabel(r"Wave-speed ratio $s / w$")
    ax.set_title("California 5-month empirical phase diagram", pad=6)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.9)

    # --- Panel 2b: FACETED Unconditional Excess (left) & Conditional Proportion (right) ---
    sub_b = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, 1], wspace=0.34)
    months = ["2023-05", "2023-10", "2024-05", "2024-10", "2024-11"]
    m_lbls = ["23-05", "23-10", "24-05", "24-10", "24-11"]
    x = np.arange(len(months))
    w = 0.34

    ax_b1 = fig.add_subplot(sub_b[0])
    panel_tag(ax_b1, "b", dx=-0.22, dy=1.10)
    r_unc = [100 * r2["h1_by_month"][m]["matched_real_only"]["wedges"]["shadow_wedge"]["sh_b_all"] for m in months]
    p_unc = [100 * r2["h1_by_month"][m]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"]["sh_b_all"] for m in months]
    ax_b1.bar(x - w / 2, r_unc, width=w, color=C_CORAL, alpha=0.90, label="Incident")
    ax_b1.bar(x + w / 2, p_unc, width=w, color=C_LGRAY, edgecolor=C_SLATE, lw=0.4, label="Placebo")
    for xi, rv, pv in zip(x, r_unc, p_unc):
        ax_b1.text(xi, max(rv, pv) + 0.18, f"{rv / max(1e-9, pv):.1f}×", ha="center", va="bottom", fontsize=4.8, fontweight="bold", color=C_CORAL)
    ax_b1.set_xticks(x)
    ax_b1.set_xticklabels(m_lbls, rotation=25, fontsize=5.2)
    ax_b1.set_ylim(0, 6.4)
    ax_b1.set_ylabel("Unconditional wedge shadow (%)")
    ax_b1.set_title("Wedge unconditional excess", fontsize=6.6, pad=6)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.7)

    ax_b2 = fig.add_subplot(sub_b[1])
    r_cnd = [100 * r2["h1_by_month"][m]["matched_real_only"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    p_cnd = [100 * r2["h1_by_month"][m]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    ax_b2.plot(x, r_cnd, "o-", color=C_NAVY, lw=1.4, ms=3.8, label="Incident")
    ax_b2.plot(x, p_cnd, "s--", color=C_GRAY, lw=1.2, ms=3.4, label="Placebo")
    ax_b2.set_xticks(x)
    ax_b2.set_xticklabels(m_lbls, rotation=25, fontsize=5.2)
    ax_b2.set_ylim(35, 102)
    ax_b2.set_ylabel("Conditional P(shadow | prop.) (%)")
    ax_b2.set_title("Conditional share (varies)", fontsize=6.6, pad=6)
    ax_b2.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.7)

    for m, ru, pu, rc, pc in zip(months, r_unc, p_unc, r_cnd, p_cnd):
        rows2.append(["2b_uncond", m, round(ru, 3), round(pu, 3), round(ru / max(1e-9, pu), 3), "", ""])
        rows2.append(["2b_cond", m, round(rc, 2), round(pc, 2), round(rc - pc, 2), "", ""])

    # --- Panel 2c: Cross-City Resolution & Exact Paired Contrasts (Full bottom row) ---
    ax = fig.add_subplot(gs[1, :])
    panel_tag(ax, "c", dx=-0.075, dy=1.13)
    pa_p = r1c["strictly_causal_past_only_baseline"]["paired_1to1_mcnemar_day_clustered"]["prop_dm"]
    pa_s = r1c["strictly_causal_past_only_baseline"]["paired_1to1_mcnemar_day_clustered"]["sh_b_dm"]
    au_c = r1d["paired_1to1_combined"]

    items_2c = []
    for m in months:
        mr = r2["h1_by_month"][m]["matched_real_only"]
        mp = r2["h1_by_month"][m]["placebo_all_raw_excluded"]
        items_2c.append((f"CA 5-min prop. ({m})", 100 * mr["prop_rate"], 100 * mp["prop_rate"], mr["prop_rate"] / mp["prop_rate"], "N=" + f"{mr['n']:,}", C_NAVY))
    items_2c.append(("CA 5-min shadow (2024-11)", 100 * r2["h1_by_month"]["2024-11"]["matched_real_only"]["sh_b_all"], 100 * r2["h1_by_month"]["2024-11"]["placebo_all_raw_excluded"]["sh_b_all"], r2["h1_by_month"]["2024-11"]["matched_real_only"]["sh_b_all"] / r2["h1_by_month"]["2024-11"]["placebo_all_raw_excluded"]["sh_b_all"], "N=13,322", C_TEAL))
    items_2c.append(("Paris 1-h prop. (1:1 paired)", 100 * pa_p["real_rate"], 100 * pa_p["placebo_rate"], pa_p["rate_ratio"], f"P={pa_p['mcnemar_exact_two_sided_p']:.4f}", C_AMBER))
    items_2c.append(("Paris 1-h shadow (1:1 paired)", 100 * pa_s["real_rate"], 100 * pa_s["placebo_rate"], pa_s["rate_ratio"], f"P={pa_s['mcnemar_exact_two_sided_p']:.2f}", C_GRAY))
    items_2c.append(("Austin 15-min prop. (clean)", 100 * au_c["real_prop_rate"], 100 * au_c["placebo_prop_rate"], au_c["real_prop_rate"] / max(1e-9, au_c["placebo_prop_rate"]), f"N=50, P={au_c['mcnemar_exact_two_sided_p']:.1f}", C_GRAY))

    xc = np.arange(len(items_2c))
    wc = 0.36
    ax.bar(xc - wc / 2, [it[1] for it in items_2c], width=wc, color=[it[5] for it in items_2c], alpha=0.90, label="Incident cohort")
    ax.bar(xc + wc / 2, [it[2] for it in items_2c], width=wc, color=C_LGRAY, edgecolor=C_SLATE, lw=0.45, label="Matched incident-free placebo")
    for i, (lb, rv, pv, rr, note, col) in enumerate(items_2c):
        ax.text(i, max(rv, pv) + 0.8, f"{rr:.2f}×\n{note}", ha="center", va="bottom", fontsize=4.6, color=col, fontweight="bold")
        rows2.append(["2c", lb, round(rv, 3), round(pv, 3), round(rr, 3), note, ""])

    ax.set_xticks(xc)
    ax.set_xticklabels([it[0] for it in items_2c], rotation=18, ha="right", fontsize=5.4)
    ax.set_ylim(0, 48.0)
    ax.set_ylabel("Upstream congestion / shadow rate (%)")
    ax.set_title("Cross-city matched propagation and shadow contrasts across detector resolutions", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.4)

    save_fig(fig, "Fig2")
    save_csv(OUT_SD / "Source_Data_Fig2.csv", ["panel", "item", "val1", "val2", "val3", "val4", "val5"], rows2)


# ======================================================================================
# FIGURE 3: Faceted Sensor Aliasing, Sharp Causal Ladder, Delayed ACI & Break-Even PPV
# ======================================================================================
def build_fig3() -> None:
    r1a = load_json(EV8 / "v8_r1a_udot_relational_cluster_summary.json")
    r1b = load_json(EV8 / "v8_r1b_ngsim_session_lane0_loop_summary.json")
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")

    fig = plt.figure(figsize=(7.20, 5.55))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.05, 1.05], width_ratios=[1.06, 1.02], wspace=0.30, hspace=0.46)
    rows3: list[list] = []

    # --- Panel 3a: FACETED (top = NGSIM physical-body loop FPR vs FNR; bottom = UDOT 5-model r) ---
    sub_a = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 0], height_ratios=[1.15, 0.90], hspace=0.72)
    ax_a1 = fig.add_subplot(sub_a[0])
    panel_tag(ax_a1, "a", dx=-0.13, dy=1.24)
    wins = ["0.1s", "10s", "30s", "60s", "300s"]
    xw = np.arange(len(wins))
    pt_br = r1b["peachtree"]["decomposed_virtual_fixed_loop_audit"]["brief_event_any_queue_vs_body_loop"]
    lk_br = r1b["lankershim"]["decomposed_virtual_fixed_loop_audit"]["brief_event_any_queue_vs_body_loop"]
    pt_md = r1b["peachtree"]["decomposed_virtual_fixed_loop_audit"]["matched_duration_physical_body"]
    lk_md = r1b["lankershim"]["decomposed_virtual_fixed_loop_audit"]["matched_duration_physical_body"]

    ax_a1.plot(xw, [100 * pt_br[w]["false_negative_rate"] for w in wins], "o-", color=C_CORAL, lw=1.5, ms=3.5, label="Peachtree washout FNR")
    ax_a1.plot(xw, [100 * lk_br[w]["false_negative_rate"] for w in wins], "s-", color=C_AMBER, lw=1.4, ms=3.3, label="Lankershim washout FNR")
    ax_a1.plot(xw, [100 * pt_md[w]["false_positive_rate"] for w in wins], "^--", color=C_NAVY, lw=1.15, ms=3.2, label="Peachtree platoon FPR")
    ax_a1.plot(xw, [100 * lk_md[w]["false_positive_rate"] for w in wins], "v--", color=C_TEAL, lw=1.15, ms=3.2, label="Lankershim platoon FPR")
    ax_a1.set_xticks(xw)
    ax_a1.set_xticklabels(wins)
    ax_a1.set_ylim(-3, 76)
    ax_a1.set_xlabel("Inductive-loop aggregation bin")
    ax_a1.set_ylabel("Error rate (%)")
    ax_a1.set_title("Physical-body 6-m loop: platoon FPR vs washout FNR", pad=4)
    ax_a1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.6, ncol=2)

    for w_s in wins:
        rows3.append(["3a_ngsim", f"peachtree_{w_s}", round(100 * pt_br[w_s]["false_negative_rate"], 2), round(100 * pt_md[w_s]["false_positive_rate"], 2), round(100 * pt_md[w_s]["false_negative_rate"], 2), ""])
        rows3.append(["3a_ngsim", f"lankershim_{w_s}", round(100 * lk_br[w_s]["false_negative_rate"], 2), round(100 * lk_md[w_s]["false_positive_rate"], 2), round(100 * lk_md[w_s]["false_negative_rate"], 2), ""])

    ax_a2 = fig.add_subplot(sub_a[1])
    cons_c = r1a["signal_7181_5model_conservation_relationally_joined"]["CONF_May21_31"]["models"]
    m_ord = [
        ("CycleAvg_4h_Const", "CA-4h"),
        ("CycleAvg_108s_Rolling", "CA-108s"),
        ("PointQueue", "PQ"),
        ("Newell_LTM", "LTM"),
        ("Godunov_CTM", "CTM"),
    ]
    r_vals = [cons_c[k]["pearson_r_stopzone"] for k, _ in m_ord]
    xm = np.arange(len(m_ord))
    ax_a2.bar(xm, r_vals, width=0.58, color=[C_LGRAY, C_GRAY, C_BLUE, C_TEAL, C_NAVY], alpha=0.90)
    ax_a2.axhline(0, color=C_SLATE, lw=0.6)
    for i, rv in enumerate(r_vals):
        ax_a2.text(i, max(0.02, rv + 0.03), f"{rv:.2f}", ha="center", va="bottom", fontsize=4.9, fontweight="bold", color=C_SLATE)
        rows3.append(["3a_udot", m_ord[i][0], cons_c[m_ord[i][0]]["rmse_10s_stopzone_scaled"], rv, cons_c[m_ord[i][0]]["unadmitted_pct_of_arrivals"], ""])
    ax_a2.set_xticks(xm)
    ax_a2.set_xticklabels([lb for _, lb in m_ord], fontsize=5.5)
    ax_a2.set_ylim(-0.08, 0.78)
    ax_a2.set_ylabel("UDOT $r$")
    ax_a2.set_title("Sub-cycle fidelity loss under cycle averaging (UDOT)", fontsize=6.5, pad=3)

    # --- Panel 3b: Prospective Causal Ladder with Exact Sharp AUROC Bounds (2024-05/10/11) ---
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.16, dy=1.12)
    lad = r2["h2_prospective"]["lead_10m"]["ladder"]
    rungs = [
        ("Info-0_geom_clock", "I0\nGeom"),
        ("Info-1_pre_volume", "I1\nVol"),
        ("Info-2_realtime_detector_only", "I2\nDet"),
        ("Info-3_plus_archived_type", "I3\n+Type"),
        ("Info-4a_hindsight_plus_dur", "I4a\n+Dur"),
        ("Info-4b_hindsight_plus_full_sev", "I4b\n+Sev"),
    ]
    xr = np.arange(len(rungs))
    for em, col, mk, off in (
        ("2024-05", C_BLUE, "o-", -0.06),
        ("2024-10", C_AMBER, "s-", 0.00),
        ("2024-11", C_NAVY, "D-", 0.06),
    ):
        ys = [lad[k]["by_eval_month"][em]["hgb_auroc_observable"] for k, _ in rungs]
        lo = [ys[i] - lad[rungs[i][0]]["by_eval_month"][em]["hgb_auroc_sharp_bounds"][0] for i in range(len(rungs))]
        hi = [lad[rungs[i][0]]["by_eval_month"][em]["hgb_auroc_sharp_bounds"][1] - ys[i] for i in range(len(rungs))]
        ax.errorbar(xr + off, ys, yerr=[lo, hi], fmt=mk, color=col, lw=1.45, ms=3.8, capsize=2.2, label=f"HGB ({em})")
        for k, _ in rungs:
            d = lad[k]["by_eval_month"][em]
            rows3.append(["3b", f"{k}_{em}", d["hgb_auroc_observable"], d["hgb_auroc_sharp_bounds"][0], d["hgb_auroc_sharp_bounds"][1], d["hgb_ece_observable"]])

    ax.axvline(3.5, color=C_CORAL, lw=0.9, ls="--")
    ax.text(1.75, 0.562, "Causal at issue time", ha="center", fontsize=5.2, color=C_TEAL, fontweight="bold")
    ax.text(4.50, 0.562, "Hindsight\nceiling", ha="center", fontsize=5.2, color=C_CORAL, fontweight="bold")
    i2_11 = lad["Info-2_realtime_detector_only"]["by_eval_month"]["2024-11"]
    ax.annotate(
        f"I2: {i2_11['hgb_auroc_observable']:.4f}\n[{i2_11['hgb_auroc_sharp_bounds'][0]:.4f}, {i2_11['hgb_auroc_sharp_bounds'][1]:.4f}]",
        xy=(2.06, i2_11["hgb_auroc_observable"]), xytext=(0.05, 0.715),
        fontsize=4.9, fontweight="bold", color=C_NAVY,
        arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75),
    )
    ax.set_xticks(xr)
    ax.set_xticklabels([lb for _, lb in rungs], fontsize=5.6)
    ax.set_ylim(0.55, 0.90)
    ax.set_ylabel("Out-of-time AUROC (sharp bounds)")
    ax.set_title("California prospective ladder (10-min lead, sharp bounds)", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.9)

    # --- Panel 3c: Stopping-Time Delayed-Feedback Mondrian ACI Daily Trace (2024-11) ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.12, dy=1.10)
    cf = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]
    c11 = cf["Info-2_realtime_detector_only"]["2024-11"]
    dm = c11["online_aci_delayed_mondrian"]
    im_o = c11["online_aci_immediate_oracle_mondrian"]
    d_mrg = c11["online_aci_delayed_marginal"]
    st_mrg = c11["static_split_conformal"]["naive_marginal"]
    tr_d = dm["daily_trace"]
    tr_o = im_o["daily_trace"]
    days = [x["day"] for x in tr_d]
    cov_d = [100 * x["marginal_cov"] for x in tr_d]
    pos_d = [100 * x["pos_cov"] for x in tr_d]
    amb_d = [100 * x["ambiguous_rate_all_issued"] for x in tr_d]

    ax.axhline(90.0, color=C_SLATE, lw=0.85, ls="--", label="Target coverage (90%)")
    ax.plot(days, cov_d, "o-", color=C_TEAL, lw=1.45, ms=2.6, label=f"Delayed Mondrian marg. ({100*dm['marginal_coverage']:.2f}%)")
    ax.plot(days, pos_d, "s:", color=C_NAVY, lw=1.05, ms=2.3, alpha=0.85, label=f"Delayed Mondrian pos. ({100*dm['positive_coverage']:.2f}%)")
    ax.fill_between(days, 0, amb_d, color=C_AMBER, alpha=0.22, label=f"Abstention {{0,1}} ({100*dm['all_issued_sets']['ambiguous_two_label_rate']:.1f}%)")
    ax.text(
        0.03, 0.08,
        f"Naive static marginal pos. cov.: {100*st_mrg['positive_coverage']:.1f}%\n"
        f"Delayed marginal ACI pos. cov.: {100*d_mrg['positive_coverage']:.1f}% (empty {100*d_mrg['all_issued_sets']['empty_set_rate']:.1f}%)\n"
        f"Oracle Mondrian pos. cov.: {100*im_o['positive_coverage']:.2f}% | Med. delay: 20/60 min",
        transform=ax.transAxes, fontsize=4.7, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=C_LGRAY, alpha=0.93),
    )
    ax.set_xlim(1, max(days))
    ax.set_ylim(0, 108)
    ax.set_xlabel("Day of November 2024")
    ax.set_ylabel("Coverage / abstention (%)")
    ax.set_title("Stopping-time delayed-feedback ACI (I2, 2024-11)", pad=6)
    ax.legend(loc="lower right", bbox_to_anchor=(0.99, 0.36), frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.6)

    for xd, xo in zip(tr_d, tr_o):
        rows3.append(["3c", f"day_{xd['day']}", xd["n_issued"], round(100 * xd["marginal_cov"], 2), round(100 * xd["pos_cov"], 2), round(100 * xd["ambiguous_rate_all_issued"], 2)])

    # --- Panel 3d: Operational Coverage-Abstention-PPV Frontier + H2->H3 Break-Even PPV ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.10)
    fr_i2 = cf["Info-2_realtime_detector_only"]["2024-11"]["operational_reliability_abstention_frontier"]
    fr_i3 = cf["Info-3_plus_archived_type"]["2024-11"]["operational_reliability_abstention_frontier"]
    alphas = [x["alpha"] for x in fr_i2]

    amb_i2 = [100 * x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"] for x in fr_i2]
    ppv_i2 = [100 * x["delayed_aci_mondrian"]["singleton_pos_ppv"] for x in fr_i2]
    cov_i2 = [100 * x["delayed_aci_mondrian"]["positive_coverage"] for x in fr_i2]
    ppv_i3 = [100 * x["delayed_aci_mondrian"]["singleton_pos_ppv"] for x in fr_i3]
    amb_i3 = [100 * x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"] for x in fr_i3]

    # Plot PPV (%) vs abstention rate (%) so the H2->H3 break-even PPV line sits cleanly on the exact same axis!
    ax.plot(amb_i2, ppv_i2, "o-", color=C_NAVY, lw=1.6, ms=4.5, label="Real-time detector I2 (PPV)")
    ax.plot(amb_i3, ppv_i3, "D-", color=C_TEAL, lw=1.5, ms=4.2, label="Plus archived type I3 (PPV)")
    # Exact H2->H3 break-even PPV = 6.57 / (6.57 + 68.65) = 8.73%
    be_ppv = 100.0 * 6.57 / (6.57 + 68.65)
    ax.axhline(be_ppv, color=C_CORAL, lw=1.35, ls="--", label=f"H2$\\to$H3 break-even PPV ({be_ppv:.1f}%)")
    ax.axhspan(0, be_ppv, color="#FEE2E2", alpha=0.35, zorder=0)
    for av, xa, yp, yc in zip(alphas, amb_i2, ppv_i2, cov_i2):
        ax.annotate(
            f"$\\alpha$={av:.2f}\n(pos {yc:.0f}%)",
            xy=(xa, yp), xytext=(xa + 1.4, yp - 4.4 if av != 0.05 else yp - 4.8),
            fontsize=4.7, color=C_NAVY,
        )
    ax.text(26, be_ppv - 2.6, "Net-harm region (false-alarm cost > disruption saving)", fontsize=4.8, color="#991B1B", fontweight="bold")
    ax.set_xlim(22, 84)
    ax.set_ylim(0, 40)
    ax.set_xlabel("Ambiguous {0, 1} abstention rate across all issued alerts (%)")
    ax.set_ylabel("Singleton {1} positive predictive value (%)")
    ax.set_title("Abstention–PPV frontier vs control break-even", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.9)

    for item in fr_i2:
        da = item["delayed_aci_mondrian"]
        rows3.append(["3d", f"I2_alpha_{item['alpha']:.2f}", round(100 * da["positive_coverage"], 2), round(100 * da["all_issued_sets"]["ambiguous_two_label_rate"], 2), round(100 * da["singleton_pos_ppv"], 2), round(be_ppv, 2)])
    for item in fr_i3:
        da = item["delayed_aci_mondrian"]
        rows3.append(["3d", f"I3_alpha_{item['alpha']:.2f}", round(100 * da["positive_coverage"], 2), round(100 * da["all_issued_sets"]["ambiguous_two_label_rate"], 2), round(100 * da["singleton_pos_ppv"], 2), round(be_ppv, 2)])

    save_fig(fig, "Fig3")
    save_csv(OUT_SD / "Source_Data_Fig3.csv", ["panel", "item", "val1", "val2", "val3", "val4"], rows3)


# ======================================================================================
# FIGURE 4: 3-City Real-OSM GIS Maps, Faithful Original Benchmarks & Subgroup Equity
# ======================================================================================
def parse_osm_polylines(net_path: pathlib.Path) -> tuple[dict[str, np.ndarray], dict[str, tuple[float, float]]]:
    rt = ET.parse(net_path).getroot()
    edges: dict[str, np.ndarray] = {}
    juncs: dict[str, tuple[float, float]] = {}
    for j in rt.findall("junction"):
        jid = j.attrib.get("id", "")
        if jid and not jid.startswith(":"):
            try:
                juncs[jid] = (float(j.attrib["x"]), float(j.attrib["y"]))
            except Exception:
                pass
    for e in rt.findall("edge"):
        eid = e.attrib["id"]
        if eid.startswith(":") or e.attrib.get("function") == "internal":
            continue
        lns = e.findall("lane")
        if not lns:
            continue
        sh = lns[len(lns) // 2].attrib.get("shape", "")
        if not sh:
            continue
        pts = np.array([[float(c) for c in p.split(",")] for p in sh.split()], dtype=float)
        if len(pts) >= 2:
            edges[eid] = pts
    return edges, juncs


def draw_city_osm_panel(
    ax,
    edges: dict[str, np.ndarray],
    juncs: dict[str, tuple[float, float]],
    occ_map: dict[str, float],
    rotate_sb: bool,
    xlim: tuple[float, float],
    ylim: tuple[float, float],
    title: str,
    scale_m: int,
    blk_eid: str,
    meter_jids: list[str],
    labels: list[tuple[float, float, str, str]],
) -> None:
    def tx(pts: np.ndarray) -> np.ndarray:
        return np.column_stack([-pts[:, 1], pts[:, 0]]) if rotate_sb else pts

    def tx_pt(xy: tuple[float, float]) -> tuple[float, float]:
        return (-xy[1], xy[0]) if rotate_sb else xy

    bg_segs, act_segs, act_vals = [], [], []
    for eid, pts in edges.items():
        p2 = tx(pts)
        val = float(occ_map.get(eid, 0.0))
        if val >= 0.03:
            act_segs.append(p2)
            act_vals.append(val)
        else:
            bg_segs.append(p2)

    ax.set_facecolor(C_BG)
    for sp in ax.spines.values():
        sp.set_visible(True)
        sp.set_color(C_LGRAY)
        sp.set_linewidth(0.55)
    if bg_segs:
        ax.add_collection(LineCollection(bg_segs, colors="#CBD5E1", linewidths=0.55, alpha=0.85, zorder=1))
    if act_segs:
        v_arr = np.array(act_vals)
        order = np.argsort(v_arr)
        s_ord = [act_segs[k] for k in order]
        v_ord = v_arr[order]
        lws = 1.2 + 2.1 * np.clip(v_ord * 1.35, 0, 1)
        lc = LineCollection(s_ord, cmap=OCC_CMAP, norm=Normalize(0.0, 0.65), linewidths=lws, capstyle="round", zorder=3)
        lc.set_array(v_ord)
        ax.add_collection(lc)

    # Blocked segment marker
    if blk_eid in edges:
        bpts = tx(edges[blk_eid])
        mid = bpts[len(bpts) // 2]
        ax.scatter([mid[0]], [mid[1]], s=40, color="#991B1B", marker="X", edgecolor="white", lw=0.65, zorder=7)
    # Meter junction stars
    for mjid in meter_jids:
        if mjid in juncs:
            mx, my = tx_pt(juncs[mjid])
            ax.scatter([mx], [my], s=36, color=C_NAVY, marker="*", edgecolor="white", lw=0.45, zorder=7)

    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(title, fontsize=6.6, pad=4)

    dx = xlim[1] - xlim[0]
    dy = ylim[1] - ylim[0]
    for fx, fy, txt, col in labels:
        ax.text(
            xlim[0] + fx * dx, ylim[0] + fy * dy, txt,
            fontsize=4.6, fontweight="bold", color=col, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.80), zorder=8,
        )
    # Scale bar
    sx0 = xlim[0] + 0.05 * dx
    sy0 = ylim[0] + 0.08 * dy
    ax.plot([sx0, sx0 + scale_m], [sy0, sy0], color="#0F172A", lw=1.6, zorder=9)
    ax.text(sx0 + scale_m / 2, sy0 + 0.035 * dy, f"{scale_m} m", ha="center", va="bottom", fontsize=4.8, fontweight="bold", color="#0F172A")


def build_fig4() -> None:
    r3 = load_json(EV8 / "v8_r3_faithful_sumo_master_summary.json")
    sp = load_json(EV8 / "v8_r3_spatial_maps.json")

    slc_e, slc_j = parse_osm_polylines(OSM_DIR / "slc_700e_central_real.net.xml")
    par_e, par_j = parse_osm_polylines(OSM_DIR / "paris_bsg_real.net.xml")
    bcn_e, bcn_j = parse_osm_polylines(OSM_DIR / "barcelona_eixample_real.net.xml")

    slc_sp = sp["suite_b_faithful_osm__slc_700e_sb_osm__main"]["Baseline_Fixed"]
    par_sp = sp["suite_b_faithful_osm__paris_bsg_osm__main"]["Baseline_Fixed"]
    bcn_sp = sp["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["Baseline_Fixed"]

    fig = plt.figure(figsize=(7.20, 6.75))
    gs = GridSpec(3, 2, figure=fig, height_ratios=[1.00, 1.15, 1.15], width_ratios=[1.15, 0.95], wspace=0.28, hspace=0.48)
    rows4: list[list] = []

    def get_bounds(edges, occ_keys, rotate_sb, pad_x=150, pad_y=180):
        pts_all = []
        for eid in occ_keys:
            if eid in edges:
                p = edges[eid]
                pts_all.append(np.column_stack([-p[:, 1], p[:, 0]]) if rotate_sb else p)
        arr = np.vstack(pts_all)
        return (float(arr[:, 0].min()) - pad_x, float(arr[:, 0].max()) + pad_x), (float(arr[:, 1].min()) - pad_y, float(arr[:, 1].max()) + pad_y)

    slc_xl, slc_yl = get_bounds(slc_e, list(slc_sp.keys()), True, 180, 220)
    par_xl, par_yl = get_bounds(par_e, list(par_sp.keys()), False, 120, 140)
    bcn_xl, bcn_yl = get_bounds(bcn_e, list(bcn_sp.keys()), False, 150, 160)

    # --- Panel 4a: 3-City Real OpenStreetMap GIS Corridors (SLC, Paris, Barcelona Eixample) ---
    sub_a = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[0, :], wspace=0.08)
    ax_a1 = fig.add_subplot(sub_a[0]); panel_tag(ax_a1, "a", dx=-0.08, dy=1.14)
    ax_a2 = fig.add_subplot(sub_a[1])
    ax_a3 = fig.add_subplot(sub_a[2])

    draw_city_osm_panel(
        ax_a1, slc_e, slc_j, slc_sp, True, slc_xl, slc_yl,
        "Salt Lake City: 700 East (402 m blocks)", 400, "1294636794",
        ["GS_cluster_1571999247_83630614", "GS_cluster_1571999274_83547463"],
        [(0.52, 0.88, "700 East (SB ->)", C_SLATE), (0.50, 0.22, "500 East bypass", C_TEAL), (0.76, 0.64, "Blockage (X)", "#991B1B"), (0.34, 0.70, "Meter (*)", C_NAVY)],
    )
    draw_city_osm_panel(
        ax_a2, par_e, par_j, par_sp, False, par_xl, par_yl,
        "Paris: Bd Saint-Germain (86–140 m)", 200, "204056319#0",
        ["joinedS_25183389_367505", "cluster_2496113388_24983568_24983651_5904976363"],
        [(0.50, 0.88, "Bd Saint-Germain (EB ->)", C_SLATE), (0.58, 0.20, "Bd Saint-Michel", C_SLATE), (0.73, 0.66, "Blockage (X)", "#991B1B"), (0.34, 0.67, "Meter (*)", C_NAVY)],
    )
    draw_city_osm_panel(
        ax_a3, bcn_e, bcn_j, bcn_sp, False, bcn_xl, bcn_yl,
        "Barcelona Eixample: València (115–159 m, OOS)", 300, "525638418",
        ["cluster_301572306_301572951_71643537", "30243323"],
        [(0.50, 0.90, "C. de València (EB ->)", C_SLATE), (0.52, 0.75, "Rosselló–Diagonal bypass", C_TEAL), (0.68, 0.22, "Pg. de Gràcia", C_SLATE), (0.78, 0.44, "Blockage (X)", "#991B1B")],
    )
    # Compact shared occupancy colorbar
    sm = plt.cm.ScalarMappable(cmap=OCC_CMAP, norm=Normalize(0.0, 0.65))
    cax = fig.add_axes([0.925, 0.68, 0.011, 0.19])
    cb4 = fig.colorbar(sm, cax=cax)
    cb4.set_label("Peak occ.", fontsize=5.4)
    cb4.ax.tick_params(labelsize=5.0)

    # Export 100% UN-SUBSAMPLED spatial edge maps for ALL 3 cities!
    for city_tag, sp_bucket in (
        ("slc_700e_main", sp["suite_b_faithful_osm__slc_700e_sb_osm__main"]),
        ("paris_bsg_main", sp["suite_b_faithful_osm__paris_bsg_osm__main"]),
        ("barcelona_eixample_div20", sp["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]),
    ):
        for eid in sorted(sp_bucket["Baseline_Fixed"].keys()):
            rows4.append([
                "4a", city_tag, eid,
                sp_bucket["Baseline_Fixed"].get(eid, 0.0),
                sp_bucket.get("Gregoire_2015_CA_BP_IncAware", {}).get(eid, ""),
                sp_bucket.get("SA_WH", {}).get(eid, ""),
                sp_bucket.get("DELTA_SA_WH_minus_Baseline", {}).get(eid, ""),
            ])

    # --- Panel 4b: 3-City Faithful Original Control Benchmark (0% & 20% bypass) ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "b", dx=-0.16, dy=1.13)
    rb = r3["results_by_bucket"]
    groups = [
        ("SLC\n0% byp", "suite_b_faithful_osm__slc_700e_sb_osm__main", [("Varaiya_2013_MP_IncAware", C_CORAL), ("Gregoire_2015_CA_BP_IncAware", C_AMBER), ("SA_WH", C_NAVY)]),
        ("SLC\n20% byp", "suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20", [("Varaiya_2013_MP_IncAware", C_CORAL), ("Gregoire_2015_CA_BP_IncAware", C_AMBER), ("SA_WH", C_NAVY), ("Upstream_FixedHold", C_TEAL)]),
        ("Paris\n0% byp", "suite_b_faithful_osm__paris_bsg_osm__main", [("Varaiya_2013_MP_IncAware", C_CORAL), ("Gregoire_2015_CA_BP_IncAware", C_AMBER), ("SA_WH", C_NAVY)]),
        ("BCN (OOS)\n0% byp", "suite_barcelona_oos__barcelona_eixample_osm__main", [("Varaiya_2013_MP_IncAware", C_CORAL), ("Gregoire_2015_CA_BP_IncAware", C_AMBER), ("SA_WH", C_NAVY)]),
        ("BCN (OOS)\n20% byp", "suite_barcelona_oos__barcelona_eixample_osm__div_b1_20", [("Varaiya_2013_MP_IncAware", C_CORAL), ("Gregoire_2015_CA_BP_IncAware", C_AMBER), ("SA_WH", C_NAVY), ("Upstream_NoHold", C_PURPLE)]),
    ]
    pol_labels_seen = set()
    nice_name = {
        "Varaiya_2013_MP_IncAware": "Varaiya (2013) IncAware",
        "Gregoire_2015_CA_BP_IncAware": "Grégoire (2015) Eq. 5",
        "SA_WH": "Storage-aware wave-hold",
        "Upstream_FixedHold": "Full wave-hold (L/w)",
        "Upstream_NoHold": "Active metering (no hold)",
    }
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for gi, (glab, bkey, pols) in enumerate(groups):
        n_p = len(pols)
        offs = np.linspace(-0.30, 0.30, n_p)
        for off, (pk, col) in zip(offs, pols):
            pd = rb[bkey]["policies"][pk]
            c = pd["common_od_vs_baseline"]
            v = c["ens_pct"]
            lo, hi = c["ens_pct_ci95"]
            lbl = nice_name[pk] if pk not in pol_labels_seen else None
            pol_labels_seen.add(pk)
            ax.bar(gi + off, v, width=0.17, color=col, alpha=0.88, label=lbl)
            ax.errorbar(gi + off, v, yerr=[[max(0.0, v - lo)], [max(0.0, hi - v)]], fmt="none", ecolor="#0F172A", elinewidth=0.75, capsize=1.8)
            rows4.append(["4b", f"{bkey}__{pk}", v, lo, hi, c["win_frac"], pd["mean_unentered_veh"]])

    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([g[0] for g in groups], fontsize=5.5)
    ax.set_ylim(-64, 158)
    ax.set_ylabel("Common-OD delay vs fixed (%)")
    ax.set_title("Faithful original baselines across 3 real OSM cities", pad=6)
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.5, ncol=2)

    # --- Panel 4c: Movement-Safe Directional Phasing on SLC (maxG <= 86 s, 0 violations) ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "c", dx=-0.16, dy=1.13)
    dir_items = [
        ("Grégoire (2015)\ndirectional", rb["suite_b_faithful_osm__slc_700e_sb_osm__directional_safe"]["policies"]["Gregoire_2015_CA_BP_IncAware_Dir"], C_AMBER),
        ("SA-WH directional\n(frozen params)", rb["suite_b_faithful_osm__slc_700e_sb_osm__directional_safe"]["policies"]["SA_WH_Dir"], C_NAVY),
        ("SA-WH directional\n(DEV-calibrated)", rb["suite_b_faithful_osm__slc_700e_sb_osm__directional_safe_devcal"]["policies"]["SA_WH_Dir"], C_TEAL),
    ]
    ax.axvline(0, color=C_SLATE, lw=0.8, ls="--")
    for yi, (lb, pd, col) in enumerate(dir_items):
        c = pd["common_od_vs_baseline"]
        v, lo, hi = c["ens_pct"], c["ens_pct_ci95"][0], c["ens_pct_ci95"][1]
        ax.barh(yi, v, height=0.45, color=col, alpha=0.88)
        ax.errorbar(v, yi, xerr=[[max(0.0, v - lo)], [max(0.0, hi - v)]], fmt="none", ecolor="#0F172A", elinewidth=0.9, capsize=2.4)
        ax.text(max(hi, 0) + 4.0, yi, f"{v:+.1f}% (win {100*c['win_frac']:.0f}%)", va="center", ha="left", fontsize=5.0, fontweight="bold", color=col)
        rows4.append(["4c", lb.replace("\n", " "), v, lo, hi, c["win_frac"], pd["max_link_cont_green_zone"]])

    ax.text(
        0.98, 0.04,
        "Paired SA-WH Dir vs Grégoire Dir:\n$-39.8\\%$ $[-61.6, -3.3]$ (maxG $\\leq 86\\,\\mathrm{s}$, 0 viol.)",
        transform=ax.transAxes, ha="right", va="bottom", fontsize=4.6, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.20", fc="white", ec=C_LGRAY, alpha=0.94),
    )
    ax.set_yticks(range(len(dir_items)))
    ax.set_yticklabels([d[0] for d in dir_items], fontsize=5.4)
    ax.set_ylim(2.85, -0.55)
    ax.set_xlim(-62, 188)
    ax.set_xlabel("Common-OD delay vs fixed (%) [0% bypass]")
    ax.set_title("SLC movement-safe directional phasing", pad=6)

    # --- Panel 4d: Subgroup Common-OD Delay Forest Plot WITH 95% CIs (SLC 20% + BCN 20%) ---
    ax = fig.add_subplot(gs[2, :])
    panel_tag(ax, "d", dx=-0.075, dy=1.13)
    slc_fh = rb["suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"]["policies"]["Upstream_FixedHold"]["subgroups_ledger"]
    bcn_nh = rb["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["policies"]["Upstream_NoHold"]["subgroups_ledger"]
    bcn_sw = rb["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["policies"]["SA_WH"]["subgroups_ledger"]

    sg_specs = [
        ("SLC main affected", slc_fh["main_affected"], C_TEAL),
        ("SLC main opposing", slc_fh["main_opposing"], C_TEAL),
        ("SLC critical cross (800 S)", slc_fh["crit_cross"], C_TEAL),
        ("SLC upstream cross (500–600 S)", slc_fh["upstream_cross"], C_TEAL),
        ("SLC downstream cross (900 S)", slc_fh["downstream_cross"], C_TEAL),
        ("SLC bypass diverted (500 E)", slc_fh["bypass_diverted"], C_AMBER),
        ("BCN València main (NoHold)", bcn_nh["main_affected"], C_PURPLE),
        ("BCN upstream cross (NoHold)", bcn_nh["upstream_cross"], C_PURPLE),
        ("BCN Pg. de Gràcia cross (SA-WH)", bcn_sw["crit_cross"], C_NAVY),
        ("BCN bypass diverted (SA-WH)", bcn_sw["bypass_diverted"], C_NAVY),
    ]
    xs = np.arange(len(sg_specs))
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for i, (lb, sd, col) in enumerate(sg_specs):
        vs = sd["vs_baseline"]
        v, lo, hi = vs["ens_pct"], vs["ens_pct_ci95"][0], vs["ens_pct_ci95"][1]
        ax.bar(i, v, width=0.56, color=col, alpha=0.86)
        ax.errorbar(i, v, yerr=[[max(0.0, v - lo)], [max(0.0, hi - v)]], fmt="none", ecolor="#0F172A", elinewidth=0.85, capsize=2.2)
        y_txt = lo - 4.5 if v < -5 else hi + 3.0
        va = "top" if v < -5 else "bottom"
        ax.text(i, y_txt, f"{v:+.1f}%", ha="center", va=va, fontsize=4.9, fontweight="bold", color=col)
        rows4.append(["4d", lb, v, lo, hi, sd["mean_n_veh"], sd["mean_common_od_s_per_veh"]])

    ax.axvline(5.5, color=C_LGRAY, lw=1.0, ls=":")
    ax.text(2.5, 13.5, "SLC 20% bypass — Full wave-hold (5/6 CIs strictly < 0; bypass CI crosses 0)", ha="center", fontsize=5.3, fontweight="bold", color=C_TEAL)
    ax.text(7.5, 13.5, "Barcelona Eixample 20% bypass (zero tuning)", ha="center", fontsize=5.3, fontweight="bold", color=C_NAVY)
    ax.set_xticks(xs)
    ax.set_xticklabels([s[0] for s in sg_specs], rotation=20, ha="right", fontsize=5.2)
    ax.set_ylim(-88, 22)
    ax.set_ylabel("Subgroup delay vs fixed (%)")
    ax.set_title("Movement-class delay equity with 95% paired bootstrap intervals", pad=6)

    save_fig(fig, "Fig4")
    save_csv(OUT_SD / "Source_Data_Fig4.csv", ["panel", "item", "val1", "val2", "val3", "val4", "val5"], rows4)


# ======================================================================================
# FIGURE 5: Unified Operating Law — 3-City Morphology, H2->H3 Coupling, Offset & Latency
# ======================================================================================
def build_fig5() -> None:
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    r3 = load_json(EV8 / "v8_r3_faithful_sumo_master_summary.json")
    r7 = load_json(EV7 / "v7_r3_fair_sumo_master_summary.json")

    fig = plt.figure(figsize=(7.20, 5.25))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.04, 1.02], width_ratios=[1.02, 1.04], wspace=0.30, hspace=0.45)
    rows5: list[list] = []

    rb = r3["results_by_bucket"]

    # --- Panel 5a: 3-City Morphological Operating Spectrum vs (L/w)/C ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.12, dy=1.10)
    # Dimensionless block clearance ratio T_clr / C = (L_crit / w) / C
    # Paris: crit block ~110 m / 3.5 m/s = 31.4 s, C=80 s -> 0.39 (or 86-140 m median 110 m, ratio 0.39; let's use exact block_len_m/w/C or crit block)
    # Wait: use EXACT crit block geometric lengths: Paris ~113 m / 3.5 / 80 = 0.40? Actually let's use physical block length L_m directly on x-axis (`86–140 m` = 113 m, `151 m` BCN, `402 m` SLC) so it is 100% geometric & unmistakable!
    L_cities = np.array([113.0, 151.2, 402.0])
    city_names = ["Paris\n(113 m, 2L)", "Barcelona\n(151 m, 3–4L)", "Salt Lake City\n(402 m, 3L)"]
    x_c = np.arange(3)

    # 20% bypass policies across all 3 cities
    v_greg = [
        rb["suite_b_faithful_osm__paris_bsg_osm__div_b1_20"]["policies"]["Gregoire_2015_CA_BP_IncAware"]["common_od_vs_baseline"]["ens_pct"],
        rb["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["policies"]["Gregoire_2015_CA_BP_IncAware"]["common_od_vs_baseline"]["ens_pct"],
        rb["suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"]["policies"]["Gregoire_2015_CA_BP_IncAware"]["common_od_vs_baseline"]["ens_pct"],
    ]
    v_sawh = [
        rb["suite_b_faithful_osm__paris_bsg_osm__div_b1_20"]["policies"]["SA_WH"]["common_od_vs_baseline"]["ens_pct"],
        rb["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["policies"]["SA_WH"]["common_od_vs_baseline"]["ens_pct"],
        rb["suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20_devcal"]["policies"]["SA_WH"]["common_od_vs_baseline"]["ens_pct"],
    ]
    v_fhold = [
        rb["suite_b_faithful_osm__paris_bsg_osm__div_b1_20"]["policies"]["Upstream_FixedHold"]["common_od_vs_baseline"]["ens_pct"],
        rb["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["policies"]["Upstream_FixedHold"]["common_od_vs_baseline"]["ens_pct"],
        rb["suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"]["policies"]["Upstream_FixedHold"]["common_od_vs_baseline"]["ens_pct"],
    ]
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    ax.plot(x_c, v_greg, "s--", color=C_AMBER, lw=1.4, ms=4.5, label="Grégoire (2015) Eq. 5")
    ax.plot(x_c, v_sawh, "o-", color=C_NAVY, lw=1.5, ms=4.5, label="SA-WH")
    ax.plot(x_c, v_fhold, "D-", color=C_TEAL, lw=1.7, ms=4.8, label="Full wave-hold ($L/w$)")
    # Also mark Barcelona Upstream_NoHold (-0.73%)
    v_bcn_nh = rb["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["policies"]["Upstream_NoHold"]["common_od_vs_baseline"]["ens_pct"]
    ax.scatter([1], [v_bcn_nh], marker="*", s=62, color=C_PURPLE, zorder=6, label="BCN active no-hold ($-0.7\\%$*)")
    ax.annotate("Short clearance\n(38 s): no-hold wins", xy=(1, v_bcn_nh), xytext=(0.45, -24), fontsize=4.9, color=C_PURPLE, fontweight="bold", arrowprops=dict(arrowstyle="->", color=C_PURPLE, lw=0.75))
    ax.annotate("Long clearance (89 s):\nfull hold $-38.6\\%$*", xy=(2, v_fhold[2]), xytext=(1.15, -44), fontsize=4.9, color=C_TEAL, fontweight="bold", arrowprops=dict(arrowstyle="->", color=C_TEAL, lw=0.75))
    ax.set_xticks(x_c)
    ax.set_xticklabels(city_names, fontsize=5.4)
    ax.set_ylim(-50, 42)
    ax.set_ylabel("Common-OD delay vs fixed (%, 20% bypass)")
    ax.set_title("Morphological holding spectrum across 3 cities", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.7)

    for cn, lm, vg, vs, vf in zip(["Paris", "Barcelona", "SLC"], L_cities, v_greg, v_sawh, v_fhold):
        rows5.append(["5a", cn, lm, vg, vs, vf])
    rows5.append(["5a", "Barcelona_NoHold", 151.2, v_bcn_nh, "", ""])

    # --- Panel 5b: H2 -> H3 Conformal-Abstention Closed-Loop Coupling Operating Law ---
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.12, dy=1.10)
    base_fa = rb["suite_h2_h3_coupling__slc_700e_sb_osm__no_incident_abstain"]["policies"]["Baseline_Fixed"]["mean_common_od_delay_vehh"]
    cost_fa_sym = rb["suite_h2_h3_coupling__slc_700e_sb_osm__no_incident_false_alarm"]["policies"]["SA_WH"]["mean_common_od_delay_vehh"] - base_fa
    cost_fa_dir = rb["suite_h2_h3_coupling__slc_700e_sb_osm__no_incident_false_alarm"]["policies"]["SA_WH_Dir"]["mean_common_od_delay_vehh"] - base_fa
    save_tp_byp = rb["suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"]["policies"]["Baseline_Fixed"]["mean_common_od_delay_vehh"] - rb["suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"]["policies"]["Upstream_FixedHold"]["mean_common_od_delay_vehh"]
    # Directional 0% bypass baseline on matched seeds 501-520: 145.987 / (1 - 0.2391) = 191.86 veh-h -> saving = 45.88 veh-h
    dir_dev_pd = rb["suite_b_faithful_osm__slc_700e_sb_osm__directional_safe_devcal"]["policies"]["SA_WH_Dir"]
    save_tp_dir = -dir_dev_pd["common_od_vs_baseline"]["mean_abs_diff"]

    fr = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]["operational_reliability_abstention_frontier"]
    alphas = np.array([x["alpha"] for x in fr], dtype=float)
    p_base = 1248.0 / 13940.0

    net_conf_byp, net_conf_dir, net_noabs_dir = [], [], []
    alw_dir = (1.0 - p_base) * cost_fa_dir - p_base * save_tp_dir
    for x in fr:
        da = x["delayed_aci_mondrian"]
        r_s1 = da["singleton_pos_rate"]
        ppv = da["singleton_pos_ppv"]
        e_byp = r_s1 * ((1.0 - ppv) * cost_fa_sym - ppv * save_tp_byp)
        e_dir = r_s1 * ((1.0 - ppv) * cost_fa_dir - ppv * save_tp_dir)
        r_act = 1.0 - da["singleton_neg_rate"]
        tp_f = p_base * da["positive_coverage"]
        fp_f = max(0.0, r_act - tp_f)
        e_nad = fp_f * cost_fa_dir - tp_f * save_tp_dir
        net_conf_byp.append(e_byp)
        net_conf_dir.append(e_dir)
        net_noabs_dir.append(e_nad)
        rows5.append(["5b", f"byp_alpha_{x['alpha']:.2f}", round(r_s1, 4), round(ppv, 4), round(e_byp, 3), round(cost_fa_sym, 3)])
        rows5.append(["5b", f"dir_alpha_{x['alpha']:.2f}", round(r_s1, 4), round(ppv, 4), round(e_dir, 3), round(e_nad, 3)])

    ax.axhline(0, color=C_SLATE, lw=0.85, ls="--")
    ax.axhspan(0, 3.2, color="#FEE2E2", alpha=0.35, zorder=0)
    ax.plot(alphas, net_conf_byp, "o-", color=C_TEAL, lw=1.7, ms=4.5, label="Conformal {1}: SLC 20% byp. Hold")
    ax.plot(alphas, net_conf_dir, "D-", color=C_NAVY, lw=1.6, ms=4.3, label="Conformal {1}: SLC 0% byp. Dir.")
    ax.plot(alphas, net_noabs_dir, "s--", color=C_AMBER, lw=1.4, ms=4.0, label="No abstention {1}$\\cup${0,1}: Dir.")
    ax.axhline(alw_dir, color=C_CORAL, lw=1.25, ls=":", label=f"Always-meter Dir. ({alw_dir:+.2f} veh-h)")
    for a_v, yb, yd in zip(alphas, net_conf_byp, net_conf_dir):
        ax.text(a_v, yb - 0.25, f"{yb:+.2f}", ha="center", va="top", fontsize=4.8, fontweight="bold", color=C_TEAL)
        ax.text(a_v, yd + 0.16, f"{yd:+.2f}", ha="center", va="bottom", fontsize=4.7, fontweight="bold", color=C_NAVY)
    ax.text(0.052, 2.72, "Net harm (false-alarm delay > disruption savings)", fontsize=4.7, color="#991B1B", fontweight="bold")
    ax.set_xticks(alphas)
    ax.set_ylim(-2.85, 3.05)
    ax.set_xlabel(r"Conformal miscoverage target $\alpha$ (CA Info-2)")
    ax.set_ylabel("Expected net delay change (veh-h / alert)")
    ax.set_title("H2$\\to$H3 closed-loop conformal coupling law", pad=6)
    ax.legend(loc="upper right", bbox_to_anchor=(0.99, 0.84), frameon=True, facecolor="white", framealpha=0.95, edgecolor="none", fontsize=4.4)

    # --- Panel 5c: Offset-Geometry Confounding & Lane-Configuration Sensitivity (C7-04) ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.12, dy=1.10)
    a2 = r7["suite_a2_ctrl_storage_vs_offset"]
    Ls = [150, 250, 350, 450]
    sa_fix = [a2[f"ctrl_L{L}_n2_fixed"]["policies"]["SA_WH"]["common_od_vs_baseline"]["ens_pct"] for L in Ls]
    sa_mat = [a2[f"ctrl_L{L}_n2_matched"]["policies"]["SA_WH"]["common_od_vs_baseline"]["ens_pct"] for L in Ls]
    gr_fix = [a2[f"ctrl_L{L}_n2_fixed"]["policies"]["Gregoire_CA_BP_Std"]["common_od_vs_baseline"]["ens_pct"] for L in Ls]
    gr_mat = [a2[f"ctrl_L{L}_n2_matched"]["policies"]["Gregoire_CA_BP_Std"]["common_od_vs_baseline"]["ens_pct"] for L in Ls]

    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    ax.plot(Ls, sa_fix, "o-", color=C_TEAL, lw=1.6, ms=4.5, label="SA-WH (fixed offset)")
    ax.plot(Ls, sa_mat, "o--", color=C_CORAL, lw=1.6, ms=4.5, label="SA-WH (matched green-wave)")
    ax.plot(Ls, gr_fix, "s:", color=C_NAVY, lw=1.1, ms=3.5, alpha=0.80, label="Normalized BP (fixed)")
    ax.plot(Ls, gr_mat, "s-.", color=C_AMBER, lw=1.1, ms=3.5, alpha=0.80, label="Normalized BP (matched)")
    sa_3l = a2["ctrl_L350_n3_fixed"]["policies"]["SA_WH"]["common_od_vs_baseline"]["ens_pct"]
    ax.scatter([350], [sa_3l], marker="^", s=44, color=C_PURPLE, zorder=6, label=f"SA-WH 3-lane ({sa_3l:+.1f}%)")
    ax.set_xticks(Ls)
    ax.set_ylim(-52, 92)
    ax.set_xlabel("Upstream block length $L_{\\mathrm{up}}$ (m)")
    ax.set_ylabel("Common-OD delay vs fixed (%)")
    ax.set_title("Block length vs signal-offset confounding", pad=6)
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.5, ncol=2)

    for L, sf, sm_v, gf, gm in zip(Ls, sa_fix, sa_mat, gr_fix, gr_mat):
        rows5.append(["5c", f"L{L}_n2", sf, sm_v, gf, gm])
    rows5.append(["5c", "L350_n3_fixed", sa_3l, a2["ctrl_L350_n3_fixed"]["policies"]["Gregoire_CA_BP_Std"]["common_od_vs_baseline"]["ens_pct"], "", ""])

    # --- Panel 5d: Detection Latency (tau_blind) Non-Monotonic Cycle-Harmonic Sweep ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.10)
    t_slc = r7["suite_b_real_osm_tau_blind_sweep"]["slc_700e_sb_osm"]
    t_par = r7["suite_b_real_osm_tau_blind_sweep"]["paris_bsg_osm"]
    taus = [0, 30, 60, 90, 120, 180, 240, 300, 420]
    slc_sw = [t_slc["SA_WH"][f"tau_{t}"]["common_od_vs_baseline"]["ens_pct"] for t in taus]
    slc_gr = [t_slc["Gregoire_CA_BP_Std"][f"tau_{t}"]["common_od_vs_baseline"]["ens_pct"] for t in taus]
    par_sw = [t_par["SA_WH"][f"tau_{t}"]["common_od_vs_baseline"]["ens_pct"] for t in taus]
    par_gr = [t_par["Gregoire_CA_BP_Std"][f"tau_{t}"]["common_od_vs_baseline"]["ens_pct"] for t in taus]

    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    ax.plot(taus, slc_sw, "o-", color=C_TEAL, lw=1.6, ms=3.8, label="SLC SA-WH ($C=108\\,\\mathrm{s}$)")
    ax.plot(taus, slc_gr, "s--", color=C_CORAL, lw=1.3, ms=3.4, label="SLC Normalized BP")
    ax.plot(taus, par_sw, "D-", color=C_NAVY, lw=1.4, ms=3.5, label="Paris SA-WH ($C=80\\,\\mathrm{s}$)")
    ax.plot(taus, par_gr, "^:", color=C_AMBER, lw=1.2, ms=3.3, label="Paris Normalized BP")
    ax.set_xticks([0, 60, 120, 180, 240, 300, 420])
    ax.set_ylim(-42, 160)
    ax.set_xlabel(r"Detection & confirmation latency $\tau_{\mathrm{blind}}$ (s)")
    ax.set_ylabel("Common-OD delay vs fixed (%)")
    ax.set_title("Cycle-harmonic latency sensitivity (no single cliff)", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.5, ncol=2)

    for tv, s1, s2, p1, p2 in zip(taus, slc_sw, slc_gr, par_sw, par_gr):
        rows5.append(["5d", f"tau_{tv}s", s1, s2, p1, p2])

    save_fig(fig, "Fig5")
    save_csv(OUT_SD / "Source_Data_Fig5.csv", ["panel", "item", "val1", "val2", "val3", "val4"], rows5)


def main() -> int:
    set_nature_style()
    build_fig1()
    build_fig2()
    build_fig3()
    build_fig4()
    build_fig5()
    print("ALL 5 Nature Cities v8.0 figures and 100% un-subsampled Source Data CSVs generated successfully!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
