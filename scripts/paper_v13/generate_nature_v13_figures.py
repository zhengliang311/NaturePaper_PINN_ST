#!/usr/bin/env python3
"""Generate Nature Cities v13.0 Publication Figures (Fig1..5 + Supplementary FigS1_osm40,
300-DPI PNG + Vector PDF), standardized un-subsampled Source Data CSVs (`panel, series,
x, y, ci_lo, ci_hi, aux, unit`), `Source_Data_Dictionary.csv`, and pointwise-verified
`plotted_series_manifest.json` (exact x/y/ci_lo/ci_hi/row_count parity checked by
`verify_v13_scientific_integrity.py`).

Reads ONLY pre-computed server-side / frozen JSON evidence summaries. Zero local fitting.
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
from typing import Any

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v8"))
import generate_nature_v8_figures as v8fig  # pure OSM polyline/map helper

EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"
EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
OSM_DIR = ROOT / "artifacts/local_data/real_osm_v4"
LAND_GEOJSON = ROOT / "artifacts/local_data/global_osm_v9/ne_110m_land.geojson"

OUT_FIG = ROOT / "paper/figures_v13"
OUT_SD = ROOT / "paper/source_data_v13"
OUT_FIG.mkdir(parents=True, exist_ok=True)
OUT_SD.mkdir(parents=True, exist_ok=True)

# Colorblind-safe Okabe-Ito / Nature Cities palette
C_NAVY = "#1B3B6F"
C_BLUE = "#2563EB"
C_TEAL = "#0F766E"
C_CORAL = "#C0392B"
C_AMBER = "#D97706"
C_PURPLE = "#6D28D9"
C_SLATE = "#334155"
C_GRAY = "#64748B"
C_LGRAY = "#CBD5E1"
OCC_CMAP = LinearSegmentedColormap.from_list("occ", ["#E2E8F0", "#FDE68A", "#F59E0B", "#DC2626", "#7F1D1D"])

MANIFEST: dict[str, list[dict[str, Any]]] = {}
STD_HDR = ["panel", "series", "x", "y", "ci_lo", "ci_hi", "aux", "unit"]


def _clean_num(v: Any) -> Any:
    if v is None or v == "":
        return ""
    if isinstance(v, (bool, str)):
        return v
    fv = float(v)
    if not np.isfinite(fv):
        return ""
    return round(fv, 6)


def add_series_rows(
    csv_name: str,
    rows: list[list[Any]],
    panel: str,
    series: str,
    xs: list[Any],
    ys: list[Any],
    ci_los: list[Any] | None = None,
    ci_his: list[Any] | None = None,
    auxs: list[Any] | None = None,
    unit: str = "",
) -> None:
    """Append standardized rows AND record exact pointwise vectors in MANIFEST."""
    n = len(xs)
    assert len(ys) == n, f"len mismatch in {csv_name} {panel}/{series}"
    los = ci_los if ci_los is not None else [""] * n
    his = ci_his if ci_his is not None else [""] * n
    axs = auxs if auxs is not None else [""] * n
    x_rec, y_rec, lo_rec, hi_rec = [], [], [], []
    for xv, yv, lv, hv, av in zip(xs, ys, los, his, axs):
        xc = _clean_num(xv) if not isinstance(xv, str) else xv
        yc = _clean_num(yv)
        lc = _clean_num(lv)
        hc = _clean_num(hv)
        rows.append([panel, series, xc, yc, lc, hc, av, unit])
        x_rec.append(xc)
        y_rec.append(None if yc == "" else yc)
        lo_rec.append(None if lc == "" else lc)
        hi_rec.append(None if hc == "" else hc)
    MANIFEST.setdefault(csv_name, []).append({
        "panel": panel,
        "series": series,
        "row_count": n,
        "x_vals": x_rec,
        "y_vals": y_rec,
        "ci_lo_vals": lo_rec,
        "ci_hi_vals": hi_rec,
    })


def set_nature_style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 6.5,
        "axes.titlesize": 6.9,
        "axes.titleweight": "bold",
        "axes.labelsize": 6.2,
        "xtick.labelsize": 5.4,
        "ytick.labelsize": 5.4,
        "legend.fontsize": 4.4,
        "axes.linewidth": 0.65,
        "axes.edgecolor": C_SLATE,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.1,
        "ytick.major.size": 2.1,
        "xtick.color": C_SLATE,
        "ytick.color": C_SLATE,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.dpi": 300,
        "savefig.dpi": 300,
    })


def panel_tag(ax, letter: str, dx: float = -0.12, dy: float = 1.11) -> None:
    ax.text(dx, dy, letter, transform=ax.transAxes, fontsize=9.6, fontweight="bold", va="top", ha="left", color="#0F172A")


def save_fig(fig: plt.Figure, stem: str) -> None:
    for ext in ("png", "pdf"):
        fig.savefig(OUT_FIG / f"{stem}.{ext}", bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
    print(f"Generated {stem}.png & {stem}.pdf", flush=True)


def save_csv(name: str, rows: list[list[Any]]) -> None:
    path = OUT_SD / name
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(STD_HDR)
        w.writerows(rows)


def load_json(p: pathlib.Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


# ======================================================================================
# FIGURE 1: Two-Front Kinematics, Unrounded Gate-Invariant NGSIM Bounds & UDOT 5-Model
# ======================================================================================
def build_fig1() -> None:
    fn = "Source_Data_Fig1.csv"
    r1a = load_json(EV8 / "v8_r1a_udot_relational_cluster_summary.json")
    r1b = load_json(EV8 / "v8_r1b_ngsim_session_lane0_loop_summary.json")
    ng10 = load_json(EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    ud10 = load_json(EV10 / "v10_r1_udot_matched_boundary_summary.json")
    ng12 = load_json(EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json")

    fig = plt.figure(figsize=(7.25, 5.45))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 1.06], width_ratios=[1.00, 1.06], wspace=0.42, hspace=0.50)
    rows: list[list[Any]] = []

    # 1a: Exact two-front geometry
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
    ax.plot([tc, t_star_s], [0, x_star_s], color=C_TEAL, lw=1.45, ls="--", label=r"Avg.-service secant ($\bar{w}_{\mathrm{sec}} < \gamma w$)")
    ax.axhline(L_open, color=C_SLATE, lw=0.85, ls=":")
    ax.axhline(x_star_f, color=C_GRAY, lw=0.75, ls="-.")
    ax.plot([t_hit, t_clr_L], [L_open, L_open], color=C_CORAL, lw=3.0, solid_capstyle="round", zorder=4)
    ax.scatter([t_hit, t_star_f], [L_open, x_star_f], s=[30, 25], color=[C_CORAL, C_NAVY], zorder=5, edgecolor="white", lw=0.6)
    ax.annotate("Post-reopening\ncontact ($\\tau_{\\mathrm{obs}} > 0$)", xy=(t_clr_L, L_open), xytext=(t_star_f + 1.15, L_open - 1.45), fontsize=4.5, fontweight="bold", color=C_CORAL, arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.8))
    ax.annotate("Grazing $x^*$\n($\\tau_{\\mathrm{obs}}=0$)", xy=(t_star_f, x_star_f), xytext=(t_star_f - 2.35, x_star_f + 1.45), fontsize=4.5, color=C_NAVY, arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75))
    ax.text((t0 + tc) / 2 + 0.08, 0.14, "Blocked\n($\\Delta, q_{\\mathrm{res}}=0$)", ha="center", va="bottom", fontsize=4.3, color="#991B1B", fontweight="bold")
    ax.text(t_star_f + 0.04, 0.14, "Shadow\n($s/\\bar{w}_{\\mathrm{sec}} \\downarrow$ in $\\gamma$)", ha="left", va="bottom", fontsize=4.1, color="#92400E", fontweight="bold")
    ax.set_xlim(0.8, t_star_s + 0.90)
    ax.set_ylim(0, x_star_s * 1.21)
    ax.set_xticks([t0, tc, t_hit])
    ax.set_xticklabels(["$t_0$", "$t_c$", "  $t_{\\mathrm{reach}}$"])
    ax.set_yticks([0, L_open, x_star_f])
    ax.set_yticklabels(["0", "$L$", "$x^*$"])
    ax.set_xlabel("Time relative to blockage onset (arb. units)")
    ax.set_ylabel("Upstream distance (arb. units)")
    ax.set_title("Two-front reach ($L > x_0$) and post-reopening contact", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.3)
    add_series_rows(fn, rows, "1a", "queue_growth_front", [t0, t_star_s], [0.0, x_star_s], unit="arb_units")
    add_series_rows(fn, rows, "1a", "upstream_release_wave", [tc, t_star_f], [0.0, x_star_f], unit="arb_units")
    add_series_rows(fn, rows, "1a", "avg_service_secant", [tc, t_star_s], [0.0, x_star_s], unit="arb_units")
    add_series_rows(fn, rows, "1a", "open_interval_contact", [t_hit, t_clr_L], [L_open, L_open], unit="arb_units")

    # 1b: Peachtree 0.1-s trace + unrounded gate-invariant outward bounds (V12-B2!)
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.06, 1.06], hspace=0.72)
    ax_b1 = fig.add_subplot(sub_b[0])
    panel_tag(ax_b1, "b", dx=-0.16, dy=1.28)
    pt = r1b["peachtree"]
    tr = pt["selected_traces_05s"][0]
    t_rel = [float(v) for v in tr["t_rel_s_05s"]]
    q_rb = [float(v) for v in tr["q_rear_bumper_m_05s"]]
    ax_b1.axvspan(min(t_rel), 0.0, color="#FEE2E2", alpha=0.45)
    ax_b1.axvline(0.0, color=C_NAVY, lw=1.0, ls="--", label="Green onset")
    ax_b1.axhline(tr["L_official_m"], color=C_SLATE, lw=0.8, ls=":", label=f"Upstream junction ({tr['L_official_m']:.0f} m)")
    ax_b1.plot(t_rel, q_rb, color=C_CORAL, lw=1.6, label="Rear-bumper tail")
    ax_b1.scatter([tr["peak_lag_s"]], [tr["q_post_max_m"]], color=C_CORAL, s=22, zorder=5)
    ax_b1.annotate(f"+{tr['post_growth_above_full_pre_max_m']:.1f} m at +{tr['peak_lag_s']:.1f} s", xy=(tr["peak_lag_s"], tr["q_post_max_m"]), xytext=(tr["peak_lag_s"] + 7.0, 48.0), fontsize=4.6, fontweight="bold", color=C_CORAL, arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.8))
    ax_b1.set_xlim(min(t_rel), max(t_rel))
    ax_b1.set_ylim(0, tr["L_official_m"] * 1.18)
    ax_b1.set_xlabel("Time from green onset (s)")
    ax_b1.set_ylabel("Queue tail (m)")
    ax_b1.set_title("Peachtree 0.1-s rear-bumper queue trajectory", pad=4)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.1, ncol=2)
    add_series_rows(fn, rows, "1b_trace", "peachtree_max_trace_05s", t_rel, q_rb, auxs=[f"L={tr['L_official_m']}"] * len(t_rel), unit="m")

    ax_b2 = fig.add_subplot(sub_b[1])
    all_cyc = pt["all_cycles_compact"]
    growths = np.array([c["post_growth_above_full_pre_max_m"] for c in all_cyc], dtype=float)
    bins = np.arange(-12.5, 50.0, 2.5)
    counts, edges = np.histogram(growths, bins=bins)
    ctrs = 0.5 * (edges[:-1] + edges[1:])
    cols = [C_CORAL if x >= 10.0 else (C_AMBER if x >= 5.0 else C_SLATE) for x in ctrs]
    ax_b2.bar(ctrs, counts, width=2.2, color=cols, alpha=0.88, edgecolor="white", lw=0.4)
    ax_b2.axvline(5.0, color=C_AMBER, lw=0.8, ls="--")
    ax_b2.axvline(10.0, color=C_CORAL, lw=0.9, ls="--")
    le = ng10["lankershim"]["envelope_summary"]
    cm12 = ng12["common_universe"]
    un12 = ng12["union_universe"]
    ax_b2.text(
        0.98, 0.94,
        f"Peachtree bounds (n=148 union): ≥5 m [{un12['ge_5m_outward_bound'][0]},{un12['ge_5m_outward_bound'][1]}], ≥10 m [{un12['ge_10m_outward_bound'][0]},{un12['ge_10m_outward_bound'][1]}], max ≤{un12['max_growth_ub_outward_m']:.2f} m\n"
        f"Strict first crossing: PT 0/148 | LK 0/246 (pre-red {le['pre_red_ever_crossed_range'][0]}/246)",
        transform=ax_b2.transAxes, ha="right", va="top", fontsize=3.65, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec=C_LGRAY, alpha=0.95),
    )
    ax_b2.set_xlim(-12, 48)
    ax_b2.set_xlabel("Post-green growth above red-phase maximum (m)")
    ax_b2.set_ylabel("Lane-cycles")
    add_series_rows(fn, rows, "1b_hist", "peachtree_growth_hist", [float(v) for v in ctrs], [int(v) for v in counts], unit="lane_cycles")
    add_series_rows(
        fn, rows, "1b_cycles", "peachtree_all_cycles",
        [f"{c['session']}|s{c['section_id']}|{c['dir_label']}|{i}" for i, c in enumerate(all_cyc)],
        [float(c["post_growth_above_full_pre_max_m"]) for c in all_cyc],
        auxs=[f"lag_s={c['peak_lag_s']}" for c in all_cyc], unit="m",
    )
    add_series_rows(
        fn, rows, "1b_bounds", "unrounded_outward_bounds",
        ["common_ge5m", "common_ge10m", "union_ge5m", "union_ge10m", "union_max_m"],
        [cm12["ge_5m_outward_bound"][0], cm12["ge_10m_outward_bound"][0], un12["ge_5m_outward_bound"][0], un12["ge_10m_outward_bound"][0], un12["max_growth_ub_outward_m"]],
        ci_los=[cm12["ge_5m_outward_bound"][0], cm12["ge_10m_outward_bound"][0], un12["ge_5m_outward_bound"][0], un12["ge_10m_outward_bound"][0], ""],
        ci_his=[cm12["ge_5m_outward_bound"][1], cm12["ge_10m_outward_bound"][1], un12["ge_5m_outward_bound"][1], un12["ge_10m_outward_bound"][1], un12["max_growth_ub_outward_m"]],
        auxs=[f"margin={cm12['min_margin_to_5m_m']}m", f"margin={cm12['min_margin_to_10m_m']}m", "n=148", "n=148", "upper_cross=0"],
        unit="count_or_m",
    )

    # 1c: UDOT Signal 7181 post-green arrival & clustering sensitivity
    sub_c = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 0], height_ratios=[0.62, 1.38], hspace=0.62)
    ax_c1 = fig.add_subplot(sub_c[0])
    panel_tag(ax_c1, "c", dx=-0.22, dy=1.36)
    sub_r = r1a["signal_7181_cycles_relationally_joined"]["by_regime"]["subcritical_psi_lt_1"]
    n_reach, n_postg = sub_r["n_reach_adv"], sub_r["n_post_green_first_reach"]
    n_red = n_reach - n_postg
    pct_red, pct_pg = 100.0 * n_red / n_reach, 100.0 * n_postg / n_reach
    ax_c1.barh([0], [pct_red], color=C_SLATE, height=0.54)
    ax_c1.barh([0], [pct_pg], left=[pct_red], color=C_CORAL, height=0.54)
    ax_c1.text(pct_red / 2, 0, f"Red: {pct_red:.1f}%", ha="center", va="center", color="white", fontsize=4.9, fontweight="bold")
    ax_c1.text(pct_red + pct_pg / 2, 0, f"Post-green: {pct_pg:.1f}%\n(med +19.0 s)", ha="center", va="center", color="white", fontsize=4.5, fontweight="bold")
    ax_c1.set_xlim(0, 100); ax_c1.set_yticks([])
    ax_c1.set_xlabel("Share of 464 threshold crossings (3.7% of 5,471 cycles post-green)")
    ax_c1.set_title("UDOT Signal 7181: 5-s trailing occ. ≥ 0.60 arrival timing", pad=4)
    add_series_rows(fn, rows, "1c_share", "udot_arrival_timing", ["red_phase", "post_green"], [pct_red, pct_pg], auxs=[f"n={n_red}", f"n={n_postg}_med19s"], unit="percent")

    ax_c2 = fig.add_subplot(sub_c[1])
    v7_c = r1a["signal_7181_cycles_v7_2lane_sensitivity"]
    c_items = [
        ("All reach (day)", v7_c["primary_day_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"], C_NAVY),
        ("All reach (day×approach)", v7_c["day_approach_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"], C_GRAY),
        ("Post-green (day)", v7_c["primary_day_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"], C_CORAL),
        ("Post-green (day×approach)", v7_c["day_approach_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"], C_GRAY),
    ]
    ax_c2.axvline(0, color=C_SLATE, lw=0.75, ls="--")
    xs_c, ys_c, lo_c, hi_c, ax_c = [], [], [], [], []
    for yi, (lb, d, col) in enumerate(c_items):
        pv_d = 100.0 * d["day_cluster_weighted_diff"]
        pp = d["day_cluster_weighted_perm_p"]
        ax_c2.barh([yi], [pv_d], height=0.52, color=col, alpha=0.88)
        ptxt = f"{pp:.4f}" if pp < 0.005 else f"{pp:.3f}"
        ax_c2.text(pv_d + 0.18, yi, f"+{pv_d:.2f} pp (P={ptxt})", va="center", fontsize=4.5, color=col, fontweight="bold")
        xs_c.append(lb); ys_c.append(pv_d)
        lo_c.append(100.0 * d["risk_diff_cluster_ci95"][0])
        hi_c.append(100.0 * d["risk_diff_cluster_ci95"][1])
        ax_c.append(f"p={pp:.6g}")
    add_series_rows(fn, rows, "1c_cluster", "udot_2lane_sensitivity", xs_c, ys_c, lo_c, hi_c, ax_c, unit="percentage_points")
    ax_c2.set_yticks(np.arange(4)); ax_c2.set_yticklabels([x[0] for x in c_items], fontsize=4.9)
    ax_c2.invert_yaxis(); ax_c2.set_xlim(-0.4, 10.6)
    ax_c2.set_xlabel("2-lane sensitivity contrast (pp; exact 2L/3L has 0 wedge cycles)")

    # 1d: UDOT 5-model matched-inflow comparison
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.16, dy=1.10)
    dev_m = ud10["strict_through_2L_NB_3L_SB"]["DEV_May01_18"]["models_matched_ctm_inflow"]
    cnf_m = ud10["strict_through_2L_NB_3L_SB"]["CONF_May21_31"]["models_matched_ctm_inflow"]
    m_keys = [
        ("CycleAvg_4h_Const", "Cycle-avg 4 h"),
        ("CycleAvg_108s_Rolling", "Cycle-avg 108 s"),
        ("PointQueue", "Point-queue"),
        ("Newell_LTM", "Newell-LTM"),
        ("Godunov_CTM", "Godunov-CTM"),
    ]
    y = np.arange(len(m_keys)); h = 0.34
    dv = [float(dev_m[k]["rmse_10s_daymean_stopzone"]) for k, _ in m_keys]
    cv = [float(cnf_m[k]["rmse_10s_daymean_stopzone"]) for k, _ in m_keys]
    ax.barh(y - h / 2, dv, height=h, color=C_NAVY, alpha=0.88, label="May 1–18")
    ax.barh(y + h / 2, cv, height=h, color=C_TEAL, alpha=0.90, label="May 21–31")
    for i, (k, lb) in enumerate(m_keys):
        pct = cnf_m[k]["vs_4h_const_daymean_stopzone_pct"]
        tag = f"{cv[i]:.3f} ({pct:+.1f}%)" if i > 0 else f"{cv[i]:.3f} (ref)"
        ax.text(max(dv[i], cv[i]) + 0.014, i, tag, va="center", fontsize=4.6, color=C_SLATE, fontweight="bold" if i == 4 else "normal")
    add_series_rows(fn, rows, "1d", "dev_may01_18", [k for k, _ in m_keys], dv, unit="rmse_occ")
    add_series_rows(fn, rows, "1d", "conf_may21_31", [k for k, _ in m_keys], cv, auxs=[f"pct={cnf_m[k]['vs_4h_const_daymean_stopzone_pct']};r={cnf_m[k]['pearson_r_stopzone']}" for k, _ in m_keys], unit="rmse_occ")
    ax.set_yticks(y); ax.set_yticklabels([lb for _, lb in m_keys], fontsize=5.2)
    ax.invert_yaxis(); ax.set_xlim(0, 1.24)
    ax.set_xlabel("10-s stop-zone RMSE (model-specific occupancy map)")
    ax.set_title("Five-model comparison under matched inflow (3.86% cap)", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.3)

    save_fig(fig, "Fig1")
    save_csv(fn, rows)


# ======================================================================================
# FIGURE 2: California Phase Diagram, Wedge Excess & Cross-City Grain-Separated Contrasts
# ======================================================================================
def build_fig2() -> None:
    fn = "Source_Data_Fig2.csv"
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    r1c = load_json(EV8 / "v8_r1c_paris_mcnemar_summary.json")
    r1d = load_json(EV8 / "v8_r1d_austin_excluded_summary.json")

    fig = plt.figure(figsize=(7.25, 5.20))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 1.00], width_ratios=[1.05, 1.05], wspace=0.28, hspace=0.49)
    rows: list[list[Any]] = []

    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.12, dy=1.10)
    grid = r2["h1_pooled_5m_phase_grid_2d"]
    phi_edges = sorted({float(c["phi_bin"][0]) for c in grid} | {float(c["phi_bin"][1]) for c in grid})
    sow_edges = sorted({float(c["sow_bin"][0]) for c in grid} | {float(c["sow_bin"][1]) for c in grid})
    phi_idx = {v: i for i, v in enumerate(phi_edges[:-1])}
    sow_idx = {v: i for i, v in enumerate(sow_edges[:-1])}
    z = np.full((len(sow_edges) - 1, len(phi_edges) - 1), np.nan)
    gx, gy, gaux = [], [], []
    for cell in grid:
        pb, sb = cell["phi_bin"], cell["sow_bin"]
        sh_pct = 100.0 * float(cell["real_sh_b"])
        if cell["n_real"] >= 15:
            z[sow_idx[float(sb[0])], phi_idx[float(pb[0])]] = sh_pct
        gx.append(f"{pb[0]}-{pb[1]}|{sb[0]}-{sb[1]}")
        gy.append(sh_pct)
        gaux.append(f"n={cell['n_real']};rr={float(cell['excess_ratio']):.3f}")
    add_series_rows(fn, rows, "2a", "ca_5m_phase_grid", gx, gy, auxs=gaux, unit="percent")

    cmap2 = LinearSegmentedColormap.from_list("ca_sh", ["#F8FAFC", "#CCFBF1", "#2DD4BF", "#0F766E", "#134E4A"])
    im = ax.pcolormesh(np.array(phi_edges), np.array(sow_edges), np.ma.masked_invalid(z), cmap=cmap2, vmin=0.0, vmax=12.0, shading="flat")
    sc = np.linspace(0.0, 0.85, 200)
    ax.plot(1.0 - sc, sc, color=C_CORAL, lw=1.7, label=r"Shadow boundary ($\Psi = 1$)")
    ax.axvline(1.0, color=C_NAVY, lw=1.4, ls="--", label=r"Clearance reach ($\Phi = 1$)")
    ax.text(0.45, 0.68, "Shadow\nwedge", color=C_CORAL, fontsize=5.2, fontweight="bold", ha="center")
    ax.text(1.55, 0.68, "Supercritical\n($\\Phi \\geq 1$)", color=C_NAVY, fontsize=5.0, fontweight="bold", ha="center")
    cb = fig.colorbar(im, ax=ax, fraction=0.048, pad=0.03)
    cb.set_label("Broad shadow rate (%)", fontsize=5.4); cb.ax.tick_params(labelsize=5.0)
    ax.set_xlim(0.0, 2.2); ax.set_ylim(0.0, 0.85)
    ax.set_xlabel(r"Dimensionless blockage reach $\Phi = s\Delta / L$")
    ax.set_ylabel(r"Wave-speed ratio $s / w$")
    ax.set_title("California 5-min shadow proxy vs model reach", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.5)

    sub_b = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, 1], wspace=0.35)
    months = ["2023-05", "2023-10", "2024-05", "2024-10", "2024-11"]
    m_lbls = ["23-05", "23-10", "24-05", "24-10", "24-11"]
    x = np.arange(len(months)); w = 0.34
    ax_b1 = fig.add_subplot(sub_b[0])
    panel_tag(ax_b1, "b", dx=-0.22, dy=1.10)
    r_unc = [100 * r2["h1_by_month"][m]["matched_real_only"]["wedges"]["shadow_wedge"]["sh_b_all"] for m in months]
    p_unc = [100 * r2["h1_by_month"][m]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"]["sh_b_all"] for m in months]
    ax_b1.bar(x - w / 2, r_unc, width=w, color=C_CORAL, alpha=0.90, label="Incident")
    ax_b1.bar(x + w / 2, p_unc, width=w, color=C_LGRAY, edgecolor=C_SLATE, lw=0.4, label="Comparison")
    for xi, rv, pv in zip(x, r_unc, p_unc):
        ax_b1.text(xi, max(rv, pv) + 0.16, f"{rv / max(1e-9, pv):.1f}×", ha="center", va="bottom", fontsize=4.4, fontweight="bold", color=C_CORAL)
    ax_b1.set_xticks(x); ax_b1.set_xticklabels(m_lbls, rotation=25, fontsize=4.9)
    ax_b1.set_ylim(0, 6.4); ax_b1.set_ylabel("Unconditional wedge shadow (%)")
    ax_b1.set_title("Unconditional wedge excess", fontsize=6.2, pad=5)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.3)
    add_series_rows(fn, rows, "2b", "wedge_uncond_incident", months, r_unc, unit="percent")
    add_series_rows(fn, rows, "2b", "wedge_uncond_comparison", months, p_unc, unit="percent")

    ax_b2 = fig.add_subplot(sub_b[1])
    r_cnd = [100 * r2["h1_by_month"][m]["matched_real_only"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    p_cnd = [100 * r2["h1_by_month"][m]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    ax_b2.plot(x, r_cnd, "o-", color=C_NAVY, lw=1.4, ms=3.4, label="Incident")
    ax_b2.plot(x, p_cnd, "s--", color=C_GRAY, lw=1.2, ms=3.0, label="Comparison")
    ax_b2.set_xticks(x); ax_b2.set_xticklabels(m_lbls, rotation=25, fontsize=4.9)
    ax_b2.set_ylim(35, 103); ax_b2.set_ylabel("Conditional P(shadow | prop.) (%)")
    ax_b2.set_title("Conditional post-clearance share", fontsize=6.2, pad=5)
    ax_b2.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.3)
    add_series_rows(fn, rows, "2b", "wedge_cond_incident", months, r_cnd, unit="percent")
    add_series_rows(fn, rows, "2b", "wedge_cond_comparison", months, p_cnd, unit="percent")

    # 2c: Visually separated by city temporal grain & proxy family (per Astra §5.4!)
    sub_c = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[1, :], width_ratios=[6.0, 3.0, 1.35], wspace=0.22)
    pa_d = r1c["strictly_causal_past_only_baseline"]["paired_1to1_mcnemar_day_clustered"]
    pa_p, pa_sb, pa_sn = pa_d["prop_dm"], pa_d["sh_b_dm"], pa_d["sh_n_dm"]
    au_c = r1d["paired_1to1_combined"]

    ca_items = []
    for m in months:
        mr = r2["h1_by_month"][m]["matched_real_only"]
        mp = r2["h1_by_month"][m]["placebo_all_raw_excluded"]
        ca_items.append((f"Prop.\n{m[2:]}", 100 * mr["prop_rate"], 100 * mp["prop_rate"], mr["prop_rate"] / mp["prop_rate"], f"n={mr['n']:,}", C_NAVY))
    m11r, m11p = r2["h1_by_month"]["2024-11"]["matched_real_only"], r2["h1_by_month"]["2024-11"]["placebo_all_raw_excluded"]
    ca_items.append(("Shadow\n24-11", 100 * m11r["sh_b_all"], 100 * m11p["sh_b_all"], m11r["sh_b_all"] / m11p["sh_b_all"], "n=13,322", C_TEAL))

    pa_items = [
        ("Upstream\nprop.", 100 * pa_p["real_rate"], 100 * pa_p["placebo_rate"], pa_p["rate_ratio"], f"P={pa_p['mcnemar_exact_two_sided_p']:.4f}", C_AMBER),
        ("Broad\nshadow", 100 * pa_sb["real_rate"], 100 * pa_sb["placebo_rate"], pa_sb["rate_ratio"], f"P={pa_sb['mcnemar_exact_two_sided_p']:.2f}", C_GRAY),
        ("Narrow\nshadow", 100 * pa_sn["real_rate"], 100 * pa_sn["placebo_rate"], pa_sn["rate_ratio"], f"−8.72 pp\nP={pa_sn['mcnemar_exact_two_sided_p']:.4f}", C_CORAL),
    ]
    au_items = [
        ("Upstream\nprop.", 100 * au_c["real_prop_rate"], 100 * au_c["placebo_prop_rate"], au_c["real_prop_rate"] / au_c["placebo_prop_rate"], f"n=50\nP={au_c['mcnemar_exact_two_sided_p']:.1f}", C_GRAY),
    ]

    wc = 0.37
    for si, (grp_tag, grp_title, grp_ylim, grp_ylabel, gitems) in enumerate((
        ("ca_5min", "California freeways (5-min loop speed)", 24.0, "Cohort rate (%)", ca_items),
        ("paris_1h", "Paris arterials (1-h occupancy, n=149)", 49.0, "1-h indicator rate (%)", pa_items),
        ("austin_15m", "Austin (15-min, n=50)", 32.0, "15-min rate (%)", au_items),
    )):
        axc = fig.add_subplot(sub_c[si])
        if si == 0:
            panel_tag(axc, "c", dx=-0.14, dy=1.15)
        xi = np.arange(len(gitems))
        rvs = [it[1] for it in gitems]
        pvs = [it[2] for it in gitems]
        axc.bar(xi - wc / 2, rvs, width=wc, color=[it[5] for it in gitems], alpha=0.90, label="Incident / closure")
        axc.bar(xi + wc / 2, pvs, width=wc, color=C_LGRAY, edgecolor=C_SLATE, lw=0.42, label="Matched comparison")
        for k, (lb, rv, pv, rr, note, col) in enumerate(gitems):
            axc.text(k, max(rv, pv) + 0.025 * grp_ylim, f"{rr:.2f}×\n{note}", ha="center", va="bottom", fontsize=3.9, color=col, fontweight="bold")
        axc.set_xticks(xi); axc.set_xticklabels([it[0] for it in gitems], fontsize=4.6)
        axc.set_ylim(0, grp_ylim)
        axc.set_ylabel(grp_ylabel, fontsize=5.6)
        axc.set_title(grp_title, fontsize=5.8, pad=4)
        if si == 0:
            axc.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.1)
        add_series_rows(fn, rows, f"2c_{grp_tag}", "incident", [it[0].replace("\n", " ") for it in gitems], rvs, auxs=[f"rr={it[3]:.3f};{it[4].replace(chr(10),' ')}" for it in gitems], unit="percent")
        add_series_rows(fn, rows, f"2c_{grp_tag}", "comparison", [it[0].replace("\n", " ") for it in gitems], pvs, unit="percent")

    save_fig(fig, "Fig2")
    save_csv(fn, rows)


# ======================================================================================
# FIGURE 3: Sensor Aliasing, California Replay & Same-Domain Trigger Selection Reversal
# ======================================================================================
def build_fig3() -> None:
    fn = "Source_Data_Fig3.csv"
    ng10 = load_json(EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    ud10 = load_json(EV10 / "v10_r1_udot_matched_boundary_summary.json")
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    b1 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")

    fig = plt.figure(figsize=(7.25, 5.75))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.05, 1.14], width_ratios=[1.04, 1.05], wspace=0.33, hspace=0.50)
    rows: list[list[Any]] = []

    # 3a: 6-m inductive loop errors + UDOT sub-cycle correlation
    sub_a = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 0], height_ratios=[1.15, 0.90], hspace=0.72)
    ax_a1 = fig.add_subplot(sub_a[0])
    panel_tag(ax_a1, "a", dx=-0.13, dy=1.24)
    wins = ["0.1s", "10s", "30s", "60s", "300s"]
    xw = np.arange(len(wins))
    pt_l = ng10["peachtree"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]
    lk_l = ng10["lankershim"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]
    pt_br, lk_br = pt_l["brief_event_any_queue_vs_body_loop"], lk_l["brief_event_any_queue_vs_body_loop"]
    pt_md, lk_md = pt_l["matched_duration_physical_body"], lk_l["matched_duration_physical_body"]
    pt_fnr = [100 * pt_br[w]["false_negative_rate"] for w in wins]
    lk_fnr = [100 * lk_br[w]["false_negative_rate"] for w in wins]
    pt_fpr = [100 * pt_md[w]["false_positive_rate"] for w in wins]
    lk_fpr = [100 * lk_md[w]["false_positive_rate"] for w in wins]
    ax_a1.plot(xw, pt_fnr, "o-", color=C_CORAL, lw=1.5, ms=3.2, label="Peachtree washout FNR")
    ax_a1.plot(xw, lk_fnr, "s-", color=C_AMBER, lw=1.4, ms=3.0, label="Lankershim washout FNR")
    ax_a1.plot(xw, pt_fpr, "^--", color=C_NAVY, lw=1.15, ms=2.9, label="Peachtree occ. FPR (≥25%)")
    ax_a1.plot(xw, lk_fpr, "v--", color=C_TEAL, lw=1.15, ms=2.9, label="Lankershim occ. FPR (≥25%)")
    ax_a1.text(0.73, 0.41, "Matched FNR: LK 10 s 0.36% (1/274),\n30 s 0.89% (1/112); PT 300 s NA", transform=ax_a1.transAxes, ha="center", va="center", fontsize=3.7, color=C_SLATE, bbox=dict(boxstyle="round,pad=0.13", fc="white", ec=C_LGRAY, alpha=0.94))
    ax_a1.set_xticks(xw); ax_a1.set_xticklabels(wins); ax_a1.set_ylim(-4, 78)
    ax_a1.set_xlabel("Inductive-loop aggregation bin")
    ax_a1.set_ylabel("Error rate (%)")
    ax_a1.set_title("Six-meter loop: occupancy-rule FPR vs washout FNR", pad=4)
    ax_a1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.9)
    add_series_rows(fn, rows, "3a_ngsim", "peachtree_washout_fnr", wins, pt_fnr, unit="percent")
    add_series_rows(fn, rows, "3a_ngsim", "lankershim_washout_fnr", wins, lk_fnr, unit="percent")
    add_series_rows(fn, rows, "3a_ngsim", "peachtree_occ_fpr", wins, pt_fpr, unit="percent")
    add_series_rows(fn, rows, "3a_ngsim", "lankershim_occ_fpr", wins, lk_fpr, unit="percent")

    ax_a2 = fig.add_subplot(sub_a[1])
    cons_c = ud10["strict_through_2L_NB_3L_SB"]["CONF_May21_31"]["models_matched_ctm_inflow"]
    m_ord = [("CycleAvg_4h_Const", "CA-4h"), ("CycleAvg_108s_Rolling", "CA-108s"), ("PointQueue", "PQ"), ("Newell_LTM", "LTM"), ("Godunov_CTM", "CTM")]
    r_vals = [float(cons_c[k]["pearson_r_stopzone"]) for k, _ in m_ord]
    xm = np.arange(len(m_ord))
    ax_a2.bar(xm, r_vals, width=0.58, color=[C_LGRAY, C_GRAY, C_BLUE, C_TEAL, C_NAVY], alpha=0.90)
    ax_a2.axhline(0, color=C_SLATE, lw=0.6)
    for i, rv in enumerate(r_vals):
        ax_a2.text(i, max(0.02, rv + 0.03), f"{rv:.2f}", ha="center", va="bottom", fontsize=4.6, fontweight="bold", color=C_SLATE)
    ax_a2.set_xticks(xm); ax_a2.set_xticklabels([lb for _, lb in m_ord], fontsize=5.1)
    ax_a2.set_ylim(-0.10, 0.78); ax_a2.set_ylabel("UDOT $r$")
    ax_a2.set_title("Sub-cycle correlation under matched inflow", fontsize=6.1, pad=3)
    add_series_rows(fn, rows, "3a_udot", "pearson_r_stopzone", [k for k, _ in m_ord], r_vals, unit="pearson_r")

    # 3b: California 10-min replay named ladder + sharp 2^29 bounds
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.15, dy=1.12)
    lad = r2["h2_prospective"]["lead_10m"]["ladder"]
    rungs = [
        ("Info-0_geom_clock", "Geom.\n& clock"),
        ("Info-1_pre_volume", "Pre-inc.\nflow"),
        ("Info-2_realtime_detector_only", "Live\ndetector"),
        ("Info-3_plus_archived_type", "+Catalog\ntype"),
        ("Info-4a_hindsight_plus_dur", "+Hindsight\nduration"),
        ("Info-4b_hindsight_plus_full_sev", "+Hindsight\nseverity"),
    ]
    xr = np.arange(len(rungs))
    for em, col, mk, off in (("2024-05", C_BLUE, "o-", -0.06), ("2024-10", C_AMBER, "s-", 0.00), ("2024-11", C_NAVY, "D-", 0.06)):
        ys = [float(lad[k]["by_eval_month"][em]["hgb_auroc_observable"]) for k, _ in rungs]
        blo = [float(lad[k]["by_eval_month"][em]["hgb_auroc_sharp_bounds"][0]) for k, _ in rungs]
        bhi = [float(lad[k]["by_eval_month"][em]["hgb_auroc_sharp_bounds"][1]) for k, _ in rungs]
        ax.errorbar(xr + off, ys, yerr=[[y - l for y, l in zip(ys, blo)], [h - y for y, h in zip(ys, bhi)]], fmt=mk, color=col, lw=1.4, ms=3.4, capsize=2.0, label=f"HGB ({em})")
        add_series_rows(fn, rows, "3b", f"hgb_{em}", [lb.replace("\n", " ") for _, lb in rungs], ys, blo, bhi, [f"ece={lad[k]['by_eval_month'][em]['hgb_ece_observable']}" for k, _ in rungs], unit="auroc")
    ax.axvline(3.5, color=C_CORAL, lw=0.9, ls="--")
    ax.text(1.70, 0.562, "Available at 10-min issue time", ha="center", fontsize=4.5, color=C_TEAL, fontweight="bold")
    ax.text(4.55, 0.562, "Hindsight\nreference", ha="center", fontsize=4.5, color=C_CORAL, fontweight="bold")
    i2_11 = lad["Info-2_realtime_detector_only"]["by_eval_month"]["2024-11"]
    ax.annotate(
        f"Live det.: {i2_11['hgb_auroc_observable']:.4f}\n[{i2_11['hgb_auroc_sharp_bounds'][0]:.4f}, {i2_11['hgb_auroc_sharp_bounds'][1]:.4f}]",
        xy=(2.06, i2_11["hgb_auroc_observable"]), xytext=(0.04, 0.720),
        fontsize=4.2, fontweight="bold", color=C_NAVY,
        arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75),
    )
    ax.set_xticks(xr); ax.set_xticklabels([lb for _, lb in rungs], fontsize=4.7)
    ax.set_ylim(0.55, 0.90); ax.set_ylabel("Fixed-model AUROC (sharp bounds)")
    ax.set_title("California 10-min retrospective information ladder", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.4)

    # 3c: Stopping-time delayed-feedback Mondrian ACI daily trace (2024-11)
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.12, dy=1.10)
    cf = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]
    c11 = cf["Info-2_realtime_detector_only"]["2024-11"]
    dm = c11["online_aci_delayed_mondrian"]
    d_mrg = c11["online_aci_delayed_marginal"]
    st_mrg = c11["static_split_conformal"]["naive_marginal"]
    tr_d = dm["daily_trace"]
    days = [int(xd["day"]) for xd in tr_d]
    cov_d = [100 * float(xd["marginal_cov"]) for xd in tr_d]
    pos_d = [100 * float(xd["pos_cov"]) for xd in tr_d]
    amb_d = [100 * float(xd["ambiguous_rate_all_issued"]) for xd in tr_d]
    ax.axhline(90.0, color=C_SLATE, lw=0.85, ls="--", label="Target coverage (90%)")
    ax.plot(days, cov_d, "o-", color=C_TEAL, lw=1.4, ms=2.3, label=f"Mondrian marginal ({100*dm['marginal_coverage']:.2f}%)")
    ax.plot(days, pos_d, "s:", color=C_NAVY, lw=1.05, ms=2.0, alpha=0.88, label=f"Mondrian positive ({100*dm['positive_coverage']:.2f}%)")
    ax.fill_between(days, 0, amb_d, color=C_AMBER, alpha=0.22, label=f"Abstention {{0,1}} ({100*dm['all_issued_sets']['ambiguous_two_label_rate']:.1f}%)")
    ax.text(
        0.03, 0.06,
        f"Static marginal pos. cov.: {100*st_mrg['positive_coverage']:.1f}%\n"
        f"Delayed marginal pos. cov.: {100*d_mrg['positive_coverage']:.1f}%\n"
        f"Censored: 29/13,969 (0.21%)",
        transform=ax.transAxes, fontsize=4.1, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec=C_LGRAY, alpha=0.93),
    )
    ax.set_xlim(1, max(days)); ax.set_ylim(0, 108)
    ax.set_xlabel("Day of November 2024 (live-detector features)")
    ax.set_ylabel("Empirical rate (%)")
    ax.set_title("California delayed-feedback Mondrian ACI", pad=5)
    ax.legend(loc="lower right", bbox_to_anchor=(0.99, 0.34), frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.2)
    add_series_rows(fn, rows, "3c", "marginal_cov", days, cov_d, unit="percent")
    add_series_rows(fn, rows, "3c", "positive_cov", days, pos_d, unit="percent")
    add_series_rows(fn, rows, "3c", "abstention_01", days, amb_d, unit="percent")

    # 3d: Clean same-domain split (California PPV frontier + SLC trigger-conditional B_A sign flip!)
    sub_d = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 1], height_ratios=[0.90, 1.20], hspace=0.68)
    ax_d1 = fig.add_subplot(sub_d[0])
    panel_tag(ax_d1, "d", dx=-0.16, dy=1.28)
    fr_i2 = cf["Info-2_realtime_detector_only"]["2024-11"]["operational_reliability_abstention_frontier"]
    fr_i3 = cf["Info-3_plus_archived_type"]["2024-11"]["operational_reliability_abstention_frontier"]
    alphas = [x["alpha"] for x in fr_i2]
    amb_i2 = [100 * float(x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"]) for x in fr_i2]
    ppv_i2 = [100 * float(x["delayed_aci_mondrian"]["singleton_pos_ppv"]) for x in fr_i2]
    amb_i3 = [100 * float(x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"]) for x in fr_i3]
    ppv_i3 = [100 * float(x["delayed_aci_mondrian"]["singleton_pos_ppv"]) for x in fr_i3]
    ax_d1.plot(amb_i2, ppv_i2, "o-", color=C_NAVY, lw=1.4, ms=3.3, label="Live detector {1} PPV")
    ax_d1.plot(amb_i3, ppv_i3, "D-", color=C_TEAL, lw=1.25, ms=3.0, label="+ Catalog type {1} PPV")
    ax_d1.axhline(8.95, color=C_GRAY, lw=1.0, ls="--", label="Base rate (8.95%)")
    for av, xa, yp in zip(alphas, amb_i2, ppv_i2):
        ax_d1.annotate(f"{av:.2f}", xy=(xa, yp), xytext=(xa, yp + 2.8), fontsize=3.8, color=C_NAVY, ha="center")
    ax_d1.set_ylim(0, 44); ax_d1.set_xlabel("Abstention {0,1} rate (%)")
    ax_d1.set_ylabel("{1} PPV (%)")
    ax_d1.set_title("California same-domain precision frontier", fontsize=6.1, pad=3)
    ax_d1.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.7)
    add_series_rows(fn, rows, "3d_ca", "live_detector_ppv", amb_i2, ppv_i2, auxs=[f"alpha={a:.2f}" for a in alphas], unit="percent")
    add_series_rows(fn, rows, "3d_ca", "plus_type_ppv", amb_i3, ppv_i3, auxs=[f"alpha={a:.2f}" for a in alphas], unit="percent")

    ax_d2 = fig.add_subplot(sub_d[1])
    ba_dir = {t["trigger"]: t for t in b1["slc_trigger_conditional_BA_decomp"]["b0_SA_WH_Dir_Causal"]["triggers"]}
    ba_fh = {t["trigger"]: t for t in b1["slc_trigger_conditional_BA_decomp"]["b0_FixedHold_Causal"]["triggers"]}
    ba_d20 = {t["trigger"]: t for t in b1["slc_trigger_conditional_BA_decomp"]["b20_SA_WH_Dir_Causal"]["triggers"]}
    t_show = [
        ("fh0_ref", ba_fh["Delayed_ACI_Ref_1"], "Fixed 0%\nRef. {1}"),
        ("fh0_cen", ba_fh["ActionCensored_ACI_1"], "Fixed 0%\nCens. {1}"),
        ("sd0_ref", ba_dir["Delayed_ACI_Ref_1"], "Dir. soft 0%\nRef. {1}"),
        ("sd0_cen", ba_dir["ActionCensored_ACI_1"], "Dir. soft 0%\nCens. {1}"),
        ("sd20_ref", ba_d20["Delayed_ACI_Ref_1"], "Dir. soft 20%\nRef. {1}"),
    ]
    xt = np.arange(len(t_show)); wt = 0.36
    ba_vals = [float(tk["B_A_saved_per_acted_vehh"]) for _, tk, _ in t_show]
    bn_vals = [float(tk["B_naive_pool_per_acted_vehh"]) for _, tk, _ in t_show]
    ax_d2.axhline(0, color=C_SLATE, lw=0.75, ls="--")
    ax_d2.bar(xt - wt / 2, ba_vals, width=wt, color=C_TEAL, alpha=0.90, label=r"Exact $B_A = p_A G_A - (1-p_A)C_A$")
    ax_d2.bar(xt + wt / 2, bn_vals, width=wt, color=C_AMBER, alpha=0.84, label=r"Pool avg. $p_A G_{\mathrm{all}} - (1-p_A)C_{\mathrm{all}}$")
    ax_d2.annotate(
        "Sign flip:\n+5.31 → −29.54",
        xy=(0 - wt / 2, ba_vals[0]),
        xytext=(2.35, -45.5),
        fontsize=3.7,
        color=C_CORAL,
        fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec=C_LGRAY, alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.65, connectionstyle="arc3,rad=-0.22"),
    )
    ax_d2.set_xticks(xt); ax_d2.set_xticklabels([lb for _, _, lb in t_show], fontsize=4.0)
    ax_d2.set_ylim(-62, 118)
    ax_d2.set_ylabel("Saved / acted\n(veh-h)")
    ax_d2.set_title("Salt Lake City: trigger-conditional $B_A$ vs pool average", fontsize=5.8, pad=3)
    ax_d2.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.5)
    add_series_rows(fn, rows, "3d_slc_ba", "exact_B_A", [k for k, _, _ in t_show], ba_vals, auxs=[f"pA={tk['p_A_ppv']:.3f}" for _, tk, _ in t_show], unit="veh_h_per_acted")
    add_series_rows(fn, rows, "3d_slc_ba", "naive_pool_B", [k for k, _, _ in t_show], bn_vals, unit="veh_h_per_acted")

    save_fig(fig, "Fig3")
    save_csv(fn, rows)


# ======================================================================================
# FIGURE 4: Three-City OSM Corridors, Exact Pressure, BCN 2x2 Factorial & Equity
# ======================================================================================
def build_fig4() -> None:
    fn = "Source_Data_Fig4.csv"
    r3_v8 = load_json(EV8 / "v8_r3_faithful_sumo_master_summary.json")
    sp = load_json(EV8 / "v8_r3_spatial_maps.json")
    st = load_json(EV10 / "v10_master_statistics.json")
    b1 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")
    c2 = load_json(EV11 / "v11_c2_bcn_single_factor_demand.json")
    t2a = st["v10_r2"]["v10_2a_movement_level_pressure"]
    rb = r3_v8["results_by_bucket"]

    slc_e, slc_j = v8fig.parse_osm_polylines(OSM_DIR / "slc_700e_central_real.net.xml")
    par_e, par_j = v8fig.parse_osm_polylines(OSM_DIR / "paris_bsg_real.net.xml")
    bcn_e, bcn_j = v8fig.parse_osm_polylines(OSM_DIR / "barcelona_eixample_real.net.xml")
    slc_sp = sp["suite_b_faithful_osm__slc_700e_sb_osm__main"]["Baseline_Fixed"]
    par_sp = sp["suite_b_faithful_osm__paris_bsg_osm__main"]["Baseline_Fixed"]
    bcn_sp = sp["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["Baseline_Fixed"]

    def get_bounds(edges, occ_keys, rotate_sb, px=150, py=180):
        pts = [np.column_stack([-edges[e][:, 1], edges[e][:, 0]]) if rotate_sb else edges[e] for e in occ_keys if e in edges]
        arr = np.vstack(pts)
        return (float(arr[:, 0].min()) - px, float(arr[:, 0].max()) + px), (float(arr[:, 1].min()) - py, float(arr[:, 1].max()) + py)

    fig = plt.figure(figsize=(7.25, 6.85))
    gs = GridSpec(3, 1, figure=fig, height_ratios=[0.95, 1.15, 1.16], hspace=0.47)
    rows: list[list[Any]] = []

    # 4a: 3 real OSM corridors
    sub_a = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[0], wspace=0.07)
    a1, a2, a3 = fig.add_subplot(sub_a[0]), fig.add_subplot(sub_a[1]), fig.add_subplot(sub_a[2])
    panel_tag(a1, "a", dx=-0.08, dy=1.14)
    v8fig.draw_city_osm_panel(a1, slc_e, slc_j, slc_sp, True, *get_bounds(slc_e, list(slc_sp), True, 180, 220), "Salt Lake City: 700 E (402 m)", 400, "1294636794", ["GS_cluster_1571999247_83630614", "GS_cluster_1571999274_83547463"], [(0.52, 0.88, "700 E (SB ->)", C_SLATE), (0.50, 0.22, "500 E bypass", C_TEAL), (0.76, 0.64, "Blockage (X)", "#991B1B")])
    v8fig.draw_city_osm_panel(a2, par_e, par_j, par_sp, False, *get_bounds(par_e, list(par_sp), False, 120, 140), "Paris: Bd St-Germain (202 m; 86–140 m)", 200, "204056319#0", ["joinedS_25183389_367505", "cluster_2496113388_24983568_24983651_5904976363"], [(0.50, 0.88, "Bd St-Germain (EB ->)", C_SLATE), (0.58, 0.20, "Bd St-Michel", C_SLATE), (0.73, 0.66, "Blockage (X)", "#991B1B")])
    v8fig.draw_city_osm_panel(a3, bcn_e, bcn_j, bcn_sp, False, *get_bounds(bcn_e, list(bcn_sp), False, 150, 160), "Barcelona: C. de València (151 m)", 300, "525638418", ["cluster_301572306_301572951_71643537", "30243323"], [(0.50, 0.90, "C. de València (EB ->)", C_SLATE), (0.52, 0.74, "Rosselló bypass", C_TEAL), (0.78, 0.44, "Blockage (X)", "#991B1B")])
    sm_c = plt.cm.ScalarMappable(cmap=OCC_CMAP, norm=Normalize(0.0, 0.65))
    cax = fig.add_axes([0.922, 0.70, 0.011, 0.175])
    cb4 = fig.colorbar(sm_c, cax=cax)
    cb4.set_label("Peak occ.", fontsize=5.0); cb4.ax.tick_params(labelsize=4.6)
    for ctag, sbk in (("slc_700e_main", slc_sp), ("paris_bsg_main", par_sp), ("barcelona_div20", bcn_sp)):
        eids = sorted(sbk)
        add_series_rows(fn, rows, "4a", ctag, eids, [float(sbk[e]) for e in eids], unit="occupancy_0_to_1")

    # 4b: Exact movement-level Varaiya & Gregoire vs upstream metering (NO legacy broken bar!)
    ax = fig.add_subplot(gs[1])
    panel_tag(ax, "b", dx=-0.085, dy=1.10)
    groups = [
        ("Paris\n0% byp", "paris_bsg_osm", "main_b0", "suite_b_faithful_osm__paris_bsg_osm__main"),
        ("Paris\n20% byp", "paris_bsg_osm", "div_b1_20", "suite_b_faithful_osm__paris_bsg_osm__div_b1_20"),
        ("Barcelona (1,350)\n0% byp", "barcelona_eixample_osm", "main_b0", "suite_barcelona_oos__barcelona_eixample_osm__main"),
        ("Barcelona (1,350)\n20% byp", "barcelona_eixample_osm", "div_b1_20", "suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"),
        ("SLC\n0% byp", "slc_700e_sb_osm", "main_b0", "suite_b_faithful_osm__slc_700e_sb_osm__main"),
        ("SLC\n20% byp", "slc_700e_sb_osm", "div_b1_20", "suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"),
    ]
    bar_specs = [
        ("Varaiya_2013_MP_Exact", "v10", "Varaiya exact (uninf.)", "#EF4444"),
        ("Varaiya_2013_MP_IncAware_Exact", "v10", "Varaiya exact (inc.-aware)", "#991B1B"),
        ("Gregoire_2015_CA_BP_Exact", "v10", "Grégoire exact (uninf.)", "#F59E0B"),
        ("Gregoire_2015_CA_BP_IncAware_Exact", "v10", "Grégoire exact (inc.-aware)", "#B45309"),
        ("SA_WH", "v8", "Soft hold (frozen)", C_NAVY),
        ("Upstream_FixedHold", "v8_opt", "Fixed hold / No-hold*", C_TEAL),
    ]
    xg = np.arange(len(groups)); bw = 0.125
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for bi, (pk, src, lbl, col) in enumerate(bar_specs):
        offs = (bi - 2.5) * bw
        vals, elo, ehi = [], [], []
        sx, sy, slo, shi = [], [], [], []
        for gl, scen, sm10, bk8 in groups:
            pol_use = pk
            if src == "v10":
                px = t2a[scen][sm10]["policies"][pk]["pos_excess_vehh"]
                v, ci = float(px["pct_change_of_mean"]), [float(z) for z in px["pct_change_pct_boot_95ci"]]
            elif src == "v8":
                pv = rb[bk8]["policies"][pk]["common_od_vs_baseline"]
                v, ci = float(pv["ens_pct"]), [float(z) for z in pv["ens_pct_ci95"]]
            else:
                pol_use = "Upstream_NoHold" if (scen == "barcelona_eixample_osm" and sm10 == "div_b1_20") else pk
                if pol_use in rb[bk8]["policies"]:
                    pv = rb[bk8]["policies"][pol_use]["common_od_vs_baseline"]
                    v, ci = float(pv["ens_pct"]), [float(z) for z in pv["ens_pct_ci95"]]
                elif scen == "slc_700e_sb_osm" and sm10 == "main_b0":
                    px = st["v10_r2"]["v10_2b_matched_policy_ppv"]["b0_0pct"]["Upstream_FixedHold__frozen"]["tp_d360_vs_base_vehh"]
                    v, ci = float(px["pct_change_of_mean"]), [float(z) for z in px["pct_change_pct_boot_95ci"]]
                else:
                    v, ci = np.nan, [np.nan, np.nan]
            vals.append(v); elo.append(v - ci[0] if np.isfinite(v) else np.nan); ehi.append(ci[1] - v if np.isfinite(v) else np.nan)
            if np.isfinite(v):
                sx.append(f"{gl.replace(chr(10),' ')} ({pol_use})"); sy.append(v); slo.append(ci[0]); shi.append(ci[1])
        m_ok = np.isfinite(vals)
        ax.bar(xg[m_ok] + offs, np.array(vals)[m_ok], width=bw * 0.92, color=col, alpha=0.90, label=lbl, yerr=[np.array(elo)[m_ok], np.array(ehi)[m_ok]], error_kw=dict(lw=0.65, capsize=1.3, ecolor="#1E293B"))
        add_series_rows(fn, rows, "4b", pk, sx, sy, slo, shi, unit="pct_vs_fixed")
    ax.set_xticks(xg); ax.set_xticklabels([g[0] for g in groups], fontsize=5.1)
    ax.set_ylim(-68, 118); ax.set_ylabel("Full-demand delay change vs fixed (%)")
    ax.set_title("Movement-level pressure vs upstream metering (360-s full closure, 95% bootstrap CI)", pad=5)
    ax.legend(loc="upper left", ncol=3, frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=4.2)

    # Bottom row: 4c (BCN 2x2 single-factor demand x protocol), 4d (BCN 2L/3L/4L lanes), 4e (SLC movement equity)
    sub_bot = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[2], width_ratios=[1.12, 0.96, 1.05], wspace=0.35)

    # 4c: BCN 2x2 factorial with domain-specific protocol names (Astra §5.4!)
    ax = fig.add_subplot(sub_bot[0])
    panel_tag(ax, "c", dx=-0.20, dy=1.13)
    bcn_cells = [
        ("d1350_P_old_b0", "1,350\nFixed exit"),
        ("d1875_P_old_b0", "1,875\nFixed exit"),
        ("d1350_P_new_b0", "1,350\nState exit"),
        ("d1875_P_new_b0", "1,875\nState exit"),
    ]
    c2_arms = [
        ("NoHold", "No-hold", C_BLUE),
        ("FixedHold", "Fixed hold", C_AMBER),
        ("SA_WH", "Soft hold", C_TEAL),
        ("Gregoire_Exact", "Grégoire", C_CORAL),
    ]
    xe = np.arange(len(bcn_cells)); bwe = 0.19
    ax.axhline(0, color=C_SLATE, lw=0.75, ls="--")
    for ai, (ak, albl, acol) in enumerate(c2_arms):
        off = (ai - 1.5) * bwe
        vs = [float(c2["cells"][ck]["arms"][ak]["pct_mean"]) for ck, _ in bcn_cells]
        los = [float(c2["cells"][ck]["arms"][ak]["pct_ci95"][0]) for ck, _ in bcn_cells]
        his = [float(c2["cells"][ck]["arms"][ak]["pct_ci95"][1]) for ck, _ in bcn_cells]
        ax.bar(xe + off, vs, width=bwe * 0.90, color=acol, alpha=0.90, label=albl, yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]], error_kw=dict(lw=0.55, capsize=1.0, ecolor="#0F172A"))
        add_series_rows(fn, rows, "4c", ak, [ck for ck, _ in bcn_cells], vs, los, his, [f"cap={c2['cells'][ck]['arms'][ak]['safety_cap_exits']}/20" for ck, _ in bcn_cells], unit="pct_vs_fixed")
    ax.set_xticks(xe); ax.set_xticklabels([lb for _, lb in bcn_cells], fontsize=4.3)
    ax.set_ylabel("Delay change (%, 0% byp.)")
    ax.set_title("Barcelona demand × protocol (n=800)", fontsize=5.8, pad=4)
    ax.legend(loc="upper right", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.4)

    # 4d: BCN heterogeneous 2L/3L/4L lane stratification
    ax = fig.add_subplot(sub_bot[1])
    panel_tag(ax, "d", dx=-0.20, dy=1.13)
    bl = b1["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b0_0pct"]
    lanes_ord = [("2L_of_4", "2/4 lanes\n(n=18)"), ("3L_of_4", "3/4 lanes\n(n=41)"), ("4L_of_4", "4/4 lanes\n(n=41)")]
    l_arms = [
        ("NoHold_Causal", "No-hold", C_BLUE),
        ("FixedHold_Causal", "Fixed hold", C_AMBER),
        ("SA_WH_Causal", "Soft hold", C_TEAL),
        ("Gregoire_Exact", "Grégoire", C_CORAL),
    ]
    xf = np.arange(len(lanes_ord)); bwf = 0.19
    ax.axhline(0, color=C_SLATE, lw=0.75, ls="--")
    for ai, (ak, albl, acol) in enumerate(l_arms):
        off = (ai - 1.5) * bwf
        vs = [float(bl[lk]["policies"][ak]["pct_mean"]) for lk, _ in lanes_ord]
        los = [float(bl[lk]["policies"][ak]["pct_ci95"][0]) for lk, _ in lanes_ord]
        his = [float(bl[lk]["policies"][ak]["pct_ci95"][1]) for lk, _ in lanes_ord]
        ax.bar(xf + off, vs, width=bwf * 0.90, color=acol, alpha=0.90, label=albl, yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]], error_kw=dict(lw=0.55, capsize=1.0, ecolor="#0F172A"))
        add_series_rows(fn, rows, "4d", ak, [lk for lk, _ in lanes_ord], vs, los, his, unit="pct_vs_fixed")
    ax.set_xticks(xf); ax.set_xticklabels([lb for _, lb in lanes_ord], fontsize=4.4)
    ax.set_ylabel("Delay change (%, 0% byp.)")
    ax.set_title("Barcelona by blocked lanes (n=100)", fontsize=5.8, pad=4)
    ax.legend(loc="upper right", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.4)

    # 4e: SLC movement equity (marginal thick + simultaneous max-|t| thin 95% CIs)
    ax = fig.add_subplot(sub_bot[2])
    panel_tag(ax, "e", dx=-0.28, dy=1.13)
    sg_map = [
        ("main_affected", "Main aff."),
        ("main_opposing", "Main opp."),
        ("crit_cross", "Crit. cross"),
        ("upstream_cross", "Up. cross"),
        ("downstream_cross", "Down. cross"),
        ("bypass_diverted", "Bypass div."),
    ]
    sim_all = b1.get("slc_simultaneous_movement_class_stats", {})
    s_b0 = sim_all.get("b0_SA_WH_Dir_Causal__Delayed_ACI_Ref_1", {}).get("classes", {})
    s_b20 = sim_all.get("b20_SA_WH_Dir_Causal__Always_Meter", {}).get("classes", {})
    ys = np.arange(len(sg_map))
    ax.axvline(0, color=C_SLATE, lw=0.75, ls="--")
    for sk_name, sdict, dy_off, col, mk, lbl in (
        ("b0_dir_ref_aci_sim", s_b0, -0.17, C_NAVY, "o", "0% Dir. ref. {1}"),
        ("b20_dir_always_sim", s_b20, 0.17, C_TEAL, "D", "20% Dir. always"),
    ):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for yi, (k, lb) in enumerate(sg_map):
            if k not in sdict:
                continue
            cd = sdict[k]
            dm_v = float(cd["pct_mean"])
            m_lo, m_hi = [float(z) for z in cd["marginal_ci95_pct"]]
            sim_lo, sim_hi = [float(z) for z in cd["simultaneous_max_t_ci95_pct"]]
            ax.plot([sim_lo, sim_hi], [yi + dy_off, yi + dy_off], color=col, lw=0.75, alpha=0.85)
            ax.plot([m_lo, m_hi], [yi + dy_off, yi + dy_off], color=col, lw=2.2, alpha=0.92)
            ax.scatter([dm_v], [yi + dy_off], s=15, marker=mk, color=col, zorder=5, label=lbl if yi == 0 else None)
            sx.append(k); sy.append(dm_v); slo.append(sim_lo); shi.append(sim_hi)
            saux.append(f"marg=[{m_lo:.2f},{m_hi:.2f}];pHolm={cd['wilcoxon_p_holm']:.4g}")
        add_series_rows(fn, rows, "4e", sk_name, sx, sy, slo, shi, saux, unit="pct_vs_fixed")
    ax.set_yticks(ys); ax.set_yticklabels([lb for _, lb in sg_map], fontsize=4.5)
    ax.invert_yaxis(); ax.set_xlim(-64, 24)
    ax.set_xlabel("Subgroup delay change (%)")
    ax.set_title("SLC static equity (n=200; thick: marg.)", fontsize=5.8, pad=4)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.4)

    save_fig(fig, "Fig4")
    save_csv(fn, rows)


# ======================================================================================
# FIGURE 5: EXACT CAUSAL CLOSURE (V13-C1-lane + V13-C1-hom + V13-C2-tel + n=20 Shifts!)
# ======================================================================================
def build_fig5() -> None:
    fn = "Source_Data_Fig5.csv"
    c1a = load_json(EV12 / "v12_c1a_connected_endpoint_bundles.json")
    b1_12 = load_json(EV12 / "v12_b1_existing_live_and_paired_audit.json")
    c1b = load_json(EV12 / "v12_c1b_decisive_causal_bifurcation.json")
    ln13 = load_json(EV13 / "v13_c1_lane_endpoint_sensitivity.json")
    hm13 = load_json(EV13 / "v13_c1_homogeneous_all_event_targets.json")
    tl13 = load_json(EV13 / "v13_c2_exact_telescoping_hybrid_decomposition.json")

    fig = plt.figure(figsize=(7.35, 6.05))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.02, 1.15], width_ratios=[1.00, 1.16], wspace=0.29, hspace=0.50)
    rows: list[list[Any]] = []
    nice_st = {"slc_b0": "SLC 0%", "slc_b20": "SLC 20%", "bcn1875_b0": "BCN 0%"}
    elig = list(c1b["strata"].keys())

    # 5a: 4-tier endpoint taxonomy (V13-C1-lane, n=600 baseline runs!)
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.14, dy=1.11)
    ct_list = [
        ("slc_700e_sb_osm", "Salt Lake City\n(402 m)"),
        ("barcelona_imd_1875", "Barcelona\n(151 m)"),
        ("paris_bsg_osm", "Paris*\n(202 m)"),
    ]
    x5 = np.arange(len(ct_list)); w5 = 0.195
    loc_p = [100.0 * ln13["cities"][c]["counts_of_200"]["y_local_25m"] / 200.0 for c, _ in ct_list]
    chn_p = [100.0 * ln13["cities"][c]["counts_of_200"]["y_chain_25m_pooled_primary"] / 200.0 for c, _ in ct_list]
    lan_p = [100.0 * ln13["cities"][c]["counts_of_200"]["y_lane_chain_25m_same_lane"] / 200.0 for c, _ in ct_list]
    blk_p = [100.0 * ln13["cities"][c]["counts_of_200"]["y_chain_plus_blk_slow"] / 200.0 for c, _ in ct_list]

    ax.bar(x5 - 1.5 * w5, loc_p, width=w5 * 0.90, color=C_LGRAY, edgecolor=C_SLATE, lw=0.45, label="Local contact ≤25 m")
    ax.bar(x5 - 0.5 * w5, chn_p, width=w5 * 0.90, color=C_NAVY, alpha=0.92, label="Pooled queue chain ≤25 m")
    ax.bar(x5 + 0.5 * w5, lan_p, width=w5 * 0.90, color=C_TEAL, alpha=0.90, hatch="///", edgecolor="white", lw=0.35, label="Same-lane chain (0 stitched)")
    ax.bar(x5 + 1.5 * w5, blk_p, width=w5 * 0.90, color=C_AMBER, alpha=0.88, label="Chain + simult. blk. slow")
    for i, (ck, _) in enumerate(ct_list):
        lc = ln13["cities"][ck]["local_only_not_chain"]
        n_fl = lc["count"]; n_loc = ln13["cities"][ck]["counts_of_200"]["y_local_25m"]
        r_sp = ln13["cities"][ck]["spearman_same_lane_tail_vs_crit_rho"][0]
        if ck == "slc_700e_sb_osm":
            note = f"−{n_fl}/200 ({n_fl}/{n_loc} loc.)\nρ={r_sp:.2f}; 13 post-clear."
            col_t = C_SLATE
        elif ck == "barcelona_imd_1875":
            note = f"−{n_fl}/200 ({n_fl}/{n_loc})\nρ={r_sp:.2f}"
            col_t = C_SLATE
        else:
            note = "199/200 (99.5%)\nstopped pre-reg."
            col_t = C_CORAL
        ax.text(i, max(loc_p[i], chn_p[i]) + 2.2, note, ha="center", va="bottom", fontsize=3.45, color=col_t, fontweight="bold")
    ax.set_xticks(x5); ax.set_xticklabels([lb for _, lb in ct_list], fontsize=4.8)
    ax.set_ylim(0, 128); ax.set_ylabel("Share of baseline episodes (%)")
    ax.set_title("Downstream-anchored queue-chain taxonomy (n=600)", fontsize=5.75, pad=5)
    ax.legend(loc="upper left", ncol=1, frameon=True, facecolor="white", framealpha=0.93, edgecolor="none", fontsize=3.35)
    add_series_rows(fn, rows, "5a", "local_contact_25m", [c for c, _ in ct_list], loc_p, unit="percent")
    add_series_rows(fn, rows, "5a", "pooled_queue_chain_25m", [c for c, _ in ct_list], chn_p, auxs=[f"rho_pool={c1a['cities'][c]['spearman_conn_tail_vs_crit_rho'][0]:.4f}" for c, _ in ct_list], unit="percent")
    add_series_rows(fn, rows, "5a", "same_lane_chain_25m", [c for c, _ in ct_list], lan_p, auxs=[f"stitch_only={ln13['cities'][c]['cross_lane_stitched_only_pooled_not_same_lane']['count']}" for c, _ in ct_list], unit="percent")
    add_series_rows(fn, rows, "5a", "chain_plus_simult_blk_slow", [c for c, _ in ct_list], blk_p, auxs=[f"no_blk_post_clr={ln13['cities'][c]['pooled_positive_without_blk_slow']['of_which_hit_post_clearance_only']}" for c, _ in ct_list], unit="percent")

    # 5b: Visually separated 2-subpanel homogeneous 3-world negative coverage (D01 + D09!)
    sub_b = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, 1], width_ratios=[2.55, 0.92], wspace=0.12)
    ax_b1 = fig.add_subplot(sub_b[0])
    ax_b2 = fig.add_subplot(sub_b[1], sharey=ax_b1)
    panel_tag(ax_b1, "b", dx=-0.16, dy=1.11)

    hom_keys, hom_lbls, v_base, v_pi0, v_cont = [], [], [], [], []
    for st in ("slc_b0", "slc_b20"):
        for ak, atag in (("Mondrian_Aug_Censored", "Cens."), ("Mondrian_Aug_IPW20", "Aug.\nIPW"), ("Mondrian_Cap_IPW20", "Cap.\nIPW")):
            ad = hm13["strata"][st]["arms"][ak]
            wb_v = ad["world_external_all_baseline"]["neg_all"]
            wp_v = ad["world_homogeneous_pi0"]["neg_all"]
            wc_v = ad["world_homogeneous_pi_cont"]["neg_all"]
            hom_keys.append(f"{st}_{ak}")
            hom_lbls.append(f"{'0%' if st=='slc_b0' else '20%'}\n{atag}")
            v_base.append(100.0 * float(wb_v) if wb_v is not None else np.nan)
            v_pi0.append(100.0 * float(wp_v) if wp_v is not None else np.nan)
            v_cont.append(100.0 * float(wc_v) if wc_v is not None else np.nan)

    xb = np.arange(len(hom_lbls)); wb = 0.26
    ax_b1.axhline(90.0, color=C_SLATE, lw=0.80, ls="--")
    ax_b1.axvline(2.5, color=C_LGRAY, lw=0.75, ls=":")
    ax_b1.bar(xb - wb, v_base, width=wb * 0.90, color=C_AMBER, alpha=0.88, label=r"$Y_i(\bar{0})$ external")
    ax_b1.bar(xb, v_pi0, width=wb * 0.90, color=C_TEAL, alpha=0.92, label=r"$Y_i(\mathcal{H}_i,0;\pi_0)$ fixed")
    ax_b1.bar(xb + wb, v_cont, width=wb * 0.90, color=C_NAVY, alpha=0.90, label=r"$Y_i(\mathcal{H}_i,0;\pi_{>i})$ cont.")
    for i in range(len(hom_lbls)):
        if np.isfinite(v_pi0[i]) and np.isfinite(v_base[i]):
            gap = v_pi0[i] - v_base[i]
            top_y = max(v_base[i], v_pi0[i], v_cont[i])
            ax_b1.text(i, top_y + 1.8, f"{gap:+.1f}", ha="center", va="bottom", fontsize=3.15, color=C_SLATE, fontweight="bold")
    ax_b1.text(1.0, 81.5, "SLC 0% byp.", ha="center", fontsize=3.65, color=C_SLATE, fontweight="bold")
    ax_b1.text(4.0, 81.5, "SLC 20% byp.", ha="center", fontsize=3.65, color=C_SLATE, fontweight="bold")
    ax_b1.text(0.50, 0.04, "BCN 0%: 100% neg. cov. ($n_0$=3–6/320)", transform=ax_b1.transAxes, ha="center", fontsize=2.95, color=C_SLATE, bbox=dict(boxstyle="round,pad=0.14", fc="white", ec=C_LGRAY, alpha=0.94))
    ax_b1.set_xticks(xb); ax_b1.set_xticklabels(hom_lbls, fontsize=3.65)
    ax_b1.set_ylim(0, 118); ax_b1.set_ylabel("Class-0 negative coverage (%)")
    ax_b1.set_title("Unmixed all-event worlds (n=20)", fontsize=5.35, pad=5)
    ax_b1.legend(loc="upper center", bbox_to_anchor=(0.5, 0.995), ncol=3, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=2.95, handlelength=1.0, columnspacing=0.55)
    add_series_rows(fn, rows, "5b_hom", "neg_cov_external_Y0bar", hom_keys, v_base, unit="percent")
    add_series_rows(fn, rows, "5b_hom", "neg_cov_fixed_pi0", hom_keys, v_pi0, unit="percent")
    add_series_rows(fn, rows, "5b_hom", "neg_cov_continuation_pi_gt_i", hom_keys, v_cont, unit="percent")

    # Separate developmental Paris sub-panel (distinct dashed box & metric labels!)
    par_tw = b1_12["v11_live_r2_audit"]["strata"]["paris_b0"]["arms"]["FullMondrian_IPW_Probe15"]["two_world_label_divergence"]
    par_vals = [
        100.0 * float(par_tw["cov_vs_realized_yobs_unmetered_neg"]),
        100.0 * float(par_tw["cov_vs_realized_yobs_ipw_neg"]),
        100.0 * float(par_tw["cov_vs_external_base_y_all_neg"]),
    ]
    par_cols = [C_PURPLE, C_BLUE, C_AMBER]
    par_xl = ["Unmet.\nreal.", "IPW\nreal.", "Ext.\nbase"]
    xp = np.arange(3)
    ax_b2.set_facecolor("#F8FAFC")
    for spn in ax_b2.spines.values():
        spn.set_visible(True); spn.set_linestyle("--"); spn.set_color(C_GRAY); spn.set_linewidth(0.65)
    ax_b2.axhline(90.0, color=C_SLATE, lw=0.80, ls="--")
    ax_b2.bar(xp, par_vals, width=0.68, color=par_cols, alpha=0.88)
    for xi, pv in zip(xp, par_vals):
        ax_b2.text(xi, pv + 2.0 if pv < 80 else pv + 6.5, f"{pv:.1f}", ha="center", va="bottom", fontsize=3.2, color=C_SLATE, fontweight="bold")
    ax_b2.set_xticks(xp); ax_b2.set_xticklabels(par_xl, fontsize=3.45)
    plt.setp(ax_b2.get_yticklabels(), visible=False)
    ax_b2.tick_params(axis="y", length=0)
    ax_b2.set_title("Dev. Paris*\n(n=6, ρ≥0.45)", fontsize=4.65, pad=3, color=C_SLATE)
    add_series_rows(fn, rows, "5b_dev_paris", "paris_ipw15_neg_cov", ["unmetered_realized", "ipw_realized", "external_baseline"], par_vals, unit="percent")

    # 5c: Exact zero-residual 5,400-s common-OD decomposition (BCN tight scale | SLC wide scale, t_19 CIs on EVERY bar!)
    sub_c = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[1, 0], width_ratios=[1.00, 1.55], wspace=0.33)
    ax_c1 = fig.add_subplot(sub_c[0])
    ax_c2 = fig.add_subplot(sub_c[1])
    panel_tag(ax_c1, "c", dx=-0.34, dy=1.11)

    c_specs = [
        ("total_diff", "Total", C_NAVY),
        ("probe_in_window_sum", "In-win.", C_CORAL),
        ("probe_post_window_tail_sum", "Post-win. tail", C_AMBER),
        ("probe_multi_interaction", "Multi-probe", C_PURPLE),
        ("fwd_adapt_given_probe", "Endog. adapt", C_TEAL),
    ]
    # Left sub-panel: Barcelona 0% (tight y-scale)
    d_bcn = tl13["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    cm_b = d_bcn["components_vehh_per_shift"]
    xb1 = np.arange(len(c_specs))
    ax_c1.axhline(0, color=C_SLATE, lw=0.75, ls="--")
    for i, (ck, clb, col) in enumerate(c_specs):
        mv = float(cm_b[ck]["diff_mean"]); lo, hi = [float(z) for z in cm_b[ck]["diff_t_ci95"]]
        ax_c1.bar([i], [mv], width=0.72, color=col, alpha=0.90, yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.60, capsize=1.2, ecolor="#0F172A"))
    ax_c1.text(0.5, 0.93, f"P={d_bcn['n_P_slots']}, E={d_bcn['n_E_slots']}\nTail = 6.5× in-win.", transform=ax_c1.transAxes, ha="center", va="top", fontsize=3.25, color=C_SLATE, bbox=dict(boxstyle="round,pad=0.12", fc="white", ec=C_LGRAY, alpha=0.92))
    ax_c1.set_xticks(xb1); ax_c1.set_xticklabels(["Tot.", "In-w.", "Tail", "Mult.", "Adp."], fontsize=3.55, rotation=22)
    ax_c1.set_ylim(-5.5, 28.0)
    ax_c1.set_ylabel("Mean delay diff. (veh-h / shift)")
    ax_c1.set_title("BCN 0% (res.=0)", fontsize=5.2, pad=4)

    # Right sub-panel: SLC 0% & SLC 20% (honest wide t_19 CI scale)
    slc_st = ["slc_b0", "slc_b20"]
    xs2 = np.arange(len(slc_st)); bwc = 0.162
    ax_c2.axhline(0, color=C_SLATE, lw=0.75, ls="--")
    for ci_idx, (ck, clb, col) in enumerate(c_specs):
        off = (ci_idx - 2.0) * bwc
        vs, los, his = [], [], []
        for st in slc_st:
            cm_s = tl13["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]
            mv = float(cm_s[ck]["diff_mean"]); lo, hi = [float(z) for z in cm_s[ck]["diff_t_ci95"]]
            vs.append(mv); los.append(lo); his.append(hi)
        ax_c2.bar(xs2 + off, vs, width=bwc * 0.88, color=col, alpha=0.90, label=clb, yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]], error_kw=dict(lw=0.52, capsize=0.9, ecolor="#0F172A"))
    for i, st in enumerate(slc_st):
        ds = tl13["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
        aa_aug = 100.0 * float(c1b["strata"][st]["arms"]["Mondrian_Aug_IPW20"]["alert_s1_rate"])
        aa_cap = 100.0 * float(c1b["strata"][st]["arms"]["Mondrian_Cap_IPW20"]["alert_s1_rate"])
        ax_c2.text(i, 166.0 if i == 0 else 82.0, f"P={ds['n_P_slots']}, E={ds['n_E_slots']}\nAug {aa_aug:.0f}% / Cap {aa_cap:.0f}%", ha="center", va="bottom", fontsize=3.05, color=C_SLATE)
    ax_c2.set_xticks(xs2); ax_c2.set_xticklabels(["SLC 0%", "SLC 20%"], fontsize=4.5)
    ax_c2.set_ylim(-195, 208)
    ax_c2.set_title("SLC exact 5,400-s decomp. ($t_{19}$ CI)", fontsize=5.0, pad=4)
    ax_c2.legend(loc="lower left", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=2.95, handlelength=1.0, columnspacing=0.6)

    # Record ALL 3 strata x 5 components into Source Data Fig5
    for ck, _, _ in c_specs:
        sx, sy, slo, shi, saux = [], [], [], [], []
        for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
            ds = tl13["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
            cm_k = ds["components_vehh_per_shift"][ck]
            sx.append(st); sy.append(float(cm_k["diff_mean"]))
            slo.append(float(cm_k["diff_t_ci95"][0])); shi.append(float(cm_k["diff_t_ci95"][1]))
            saux.append(f"P={ds['n_P_slots']};E={ds['n_E_slots']};p={cm_k['wilcoxon_p_exact']:.4g}")
        add_series_rows(fn, rows, "5c", ck, sx, sy, slo, shi, saux, unit="veh_h_per_shift")

    # 5d: Pre-registered n=20 independent adaptive history shift delay changes (t_19 95% CIs!)
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.11)
    arms_5d = [
        ("Always_Meter", "Always meter", C_GRAY),
        ("ExAnte_NetBenefit", "Ex-ante net ben.", C_PURPLE),
        ("PriorCal_Prob", "Prior-cal. prob.", C_AMBER),
        ("Mondrian_Aug_Censored", "Aug. ACI (cens.)", C_CORAL),
        ("Mondrian_Aug_IPW20", "Aug. ACI + IPW20", C_TEAL),
        ("Mondrian_Cap_IPW20", "Cap. ACI + IPW20", C_BLUE),
    ]
    xd = np.arange(len(elig)); bwd = 0.132
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for ai, (ak, albl, acol) in enumerate(arms_5d):
        off = (ai - 2.5) * bwd
        vs, los, his = [], [], []
        for st in elig:
            ts = c1b["strata"][st]["arms"][ak]["traj_n20_all"]
            pct = float(ts["pct_mean"]); tci = ts["pct_t_ci95"]
            vs.append(pct); los.append(float(tci[0])); his.append(float(tci[1]))
        ax.bar(xd + off, vs, width=bwd * 0.90, color=acol, alpha=0.90, label=albl, yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]], error_kw=dict(lw=0.55, capsize=1.0, ecolor="#0F172A"))
        add_series_rows(fn, rows, "5d", ak, elig, vs, los, his, [f"diff_vehh={c1b['strata'][st]['arms'][ak]['traj_n20_all']['diff_mean']:.2f}" for st in elig], unit="pct_shift_t19_ci")
    # Annotate key SLC 20% Ex-ante transfer failure
    slc20_i = elig.index("slc_b20")
    ax.annotate(
        "Always − Ex-ante:\n−180.9 veh-h (P=0.0042)",
        xy=(slc20_i - 1.5 * bwd, 7.2),
        xytext=(slc20_i + 0.18, 30.8),
        ha="center", fontsize=3.30, color=C_CORAL, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec=C_LGRAY, alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.55),
    )
    ax.set_ylim(-46, 38.5)
    ax.set_xticks(xd); ax.set_xticklabels([f"{nice_st.get(s, s)}\n(n=20 hist.)" for s in elig], fontsize=4.8)
    ax.set_ylabel("Shift delay change vs fixed (%)")
    ax.set_title("Independent adaptive histories (n=20, $t_{19}$ 95% CI)", pad=5)
    ax.legend(loc="lower right", ncol=2, frameon=True, facecolor="white", framealpha=0.93, edgecolor="none", fontsize=3.45)

    save_fig(fig, "Fig5")
    save_csv(fn, rows)


# ======================================================================================
# SUPPLEMENTARY FIG. S1: 40-City OSM True Oneway-Directed Chains & Simplified Boeing WCC
# ======================================================================================
def build_figs1_osm40() -> None:
    fn = "Source_Data_FigS1_osm40.csv"
    om10 = load_json(EV10 / "v10_r1_40city_boeing_morphology.json")
    om12 = load_json(EV12 / "v12_b3_40city_true_directed_and_simplified_wcc.json")
    land = gpd.read_file(LAND_GEOJSON)
    cities = om10["cities"]
    by_id = {c["city_id"]: c for c in cities}
    by_name12 = {c["name"]: c for c in om12["cities"]}
    gt = om12["global_totals"]

    fig = plt.figure(figsize=(7.25, 5.70))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 1.24], width_ratios=[1.22, 0.96], wspace=0.36, hspace=0.38)
    rows: list[list[Any]] = []
    bcol = {"Band_I_lt_140m": C_CORAL, "Band_II_140_260m": C_AMBER, "Band_III_ge_260m": C_TEAL, "Insufficient": C_GRAY}

    # S1a: World map
    ax = fig.add_subplot(gs[0, :])
    panel_tag(ax, "a", dx=-0.065, dy=1.08)
    ax.set_facecolor("#F8FAFC")
    land.plot(ax=ax, color="#E2E8F0", edgecolor="#CBD5E1", linewidth=0.45, zorder=1)
    cnames, cmaj, caux = [], [], []
    for c in cities:
        maj = c["major_arterial_crossings"]
        c12 = by_name12[c["name"]]
        col = bcol[maj["dominant_band"]]
        sz = np.clip(22.0 + 0.13 * min(maj["median_L_m"], 600.0), 26.0, 100.0)
        if c["sumo_anchor"]:
            ax.scatter(c["lon"], c["lat"], s=sz + 48, facecolor="none", edgecolor=C_NAVY, linewidth=1.6, zorder=4)
            ax.scatter(c["lon"], c["lat"], s=sz, color=col, edgecolor="white", linewidth=0.7, zorder=5)
        else:
            ax.scatter(c["lon"], c["lat"], s=sz, color=col, alpha=0.90, edgecolor="white", linewidth=0.55, zorder=3)
        cnames.append(c["name"])
        cmaj.append(float(maj["median_L_m"]))
        caux.append(f"reg={c['region']};dir={c12['sig_dir_median_L_m']};wcc_simp={c12['n_extra_components_simplified_boeing_wcc']};wcc_raw={c12['n_extra_components_raw_vertex_wcc']};p40={c12['n_extra_components_path40']}")
    add_series_rows(fn, rows, "S1a", "global_40_major_median_m", cnames, cmaj, auxs=caux, unit="meters")

    callouts = {
        "salt_lake_city": ("Salt Lake City* 473 m", (10, 14), True),
        "new_york": ("New York", (10, 8), False),
        "chicago": ("Chicago 138 m", (18, 17), False),
        "los_angeles": ("Los Angeles", (-10, -16), False),
        "houston": ("Houston 102 m", (8, -14), False),
        "bogota": ("Bogotá", (9, 5), False),
        "sao_paulo": ("São Paulo", (9, -8), False),
        "london": ("London", (-32, 11), False),
        "paris": ("Paris* 182 m", (-54, 2), True),
        "barcelona": ("Barcelona* 186 m", (-58, -14), True),
        "cairo": ("Cairo", (9, 5), False),
        "nairobi": ("Nairobi", (9, -5), False),
        "johannesburg": ("Johannesburg", (9, -6), False),
        "beijing": ("Beijing", (-28, 12), False),
        "seoul": ("Seoul 595 m", (8, 13), False),
        "shanghai": ("Shanghai", (-34, -2), False),
        "shenzhen": ("Shenzhen", (10, -13), False),
        "bangkok": ("Bangkok", (-32, -10), False),
        "tokyo": ("Tokyo", (10, -6), False),
        "sydney": ("Sydney", (-28, -11), False),
    }
    for cid, (lbl, (dx, dy), is_anc) in callouts.items():
        c = by_id[cid]
        ax.annotate(lbl, xy=(c["lon"], c["lat"]), xytext=(dx, dy), textcoords="offset points", fontsize=4.4 if is_anc else 3.9, fontweight="bold" if is_anc else "normal", color=C_NAVY if is_anc else "#1E293B", arrowprops=dict(arrowstyle="-", color=C_NAVY if is_anc else "#94A3B8", lw=0.6 if is_anc else 0.42, shrinkA=0, shrinkB=2.4), zorder=6)

    legs = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_CORAL, markeredgecolor="white", ms=4.8, label="<140 m (2/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_AMBER, markeredgecolor="white", ms=4.8, label="140–260 m (18/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_TEAL, markeredgecolor="white", ms=4.8, label="≥260 m (20/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="white", markeredgecolor=C_NAVY, markeredgewidth=1.4, ms=5.3, label="Simulated corridor (*)"),
    ]
    ax.legend(handles=legs, loc="lower left", frameon=True, facecolor="white", framealpha=0.95, edgecolor=C_LGRAY, fontsize=4.0, ncol=2)
    ax.set_xlim(-136, 180); ax.set_ylim(-55, 67)
    ax.set_xticks([-120, -60, 0, 60, 120]); ax.set_xticklabels(["120°W", "60°W", "0°", "60°E", "120°E"], fontsize=5.0)
    ax.set_yticks([-30, 0, 30, 60]); ax.set_yticklabels(["30°S", "0°", "30°N", "60°N"], fontsize=5.0)
    ax.set_title(f"40-city OpenStreetMap arterial spacing (4×4 km, {gt['unique_clipped_arterial_segments']:,} unique clipped segments)", pad=5)

    # S1b: Quad-scale dumbbell with TRUE oneway-directed L_sig_dir (40/40, 14,204 links, 162.1 m!)
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "b", dx=-0.16, dy=1.08)
    pick_ids = [
        "houston", "chicago", "london", "rome", "new_york", "paris", "barcelona",
        "sydney", "tokyo", "san_francisco", "berlin", "cairo", "mexico_city",
        "shanghai", "bangkok", "beijing", "los_angeles", "shenzhen", "salt_lake_city", "seoul",
    ]
    picked = [by_id[cid] for cid in pick_ids]
    ys = np.arange(len(picked))
    ax.axvline(140, color=C_CORAL, lw=0.65, ls="--", alpha=0.65)
    ax.axvline(260, color=C_TEAL, lw=0.65, ls="--", alpha=0.65)
    p_names, p_all, p_dir, p_maj = [], [], [], []
    for yi, c in enumerate(picked):
        c12 = by_name12[c["name"]]
        la = float(c["all_arterial_crossings"]["median_L_m"])
        ls_u = c["mapped_signal_spacing"]["median_L_m"]
        ls_d = float(c12["sig_dir_median_L_m"])
        lm = float(c["major_arterial_crossings"]["median_L_m"])
        lo_x = min(v for v in (la, ls_u, ls_d, lm) if v is not None)
        hi_x = max(v for v in (la, ls_u, ls_d, lm) if v is not None)
        ax.plot([lo_x, hi_x], [yi, yi], color=C_SLATE, lw=1.1 if c["sumo_anchor"] else 0.75, alpha=0.65, zorder=2)
        ax.scatter([la], [yi], s=14, facecolor="white", edgecolor=C_SLATE, linewidth=0.8, zorder=3, label="$L_{\\mathrm{all}}$" if yi == 0 else None)
        if ls_u is not None:
            ax.scatter([ls_u], [yi], s=12, marker="^", facecolor="white", edgecolor=C_GRAY, linewidth=0.7, zorder=3.2, label="$L_{\\mathrm{sig}}$ (unbranched)" if yi == 0 else None)
        ax.scatter([ls_d], [yi], s=16, marker=">", facecolor=C_BLUE, edgecolor="white", linewidth=0.3, zorder=3.6, label="$L_{\\mathrm{sig,dir}}$ (oneway-directed)" if yi == 0 else None)
        ax.scatter([lm], [yi], s=20 if c["sumo_anchor"] else 15, marker="D", color=bcol[c["major_arterial_crossings"]["dominant_band"]], edgecolor=C_NAVY if c["sumo_anchor"] else "white", linewidth=0.7 if c["sumo_anchor"] else 0.3, zorder=4, label="$L_{\\mathrm{major}}$" if yi == 0 else None)
        p_names.append(c["name"]); p_all.append(la); p_dir.append(ls_d); p_maj.append(lm)
    add_series_rows(fn, rows, "S1b", "L_all_m", p_names, p_all, unit="meters")
    add_series_rows(fn, rows, "S1b", "L_sig_dir_m", p_names, p_dir, unit="meters")
    add_series_rows(fn, rows, "S1b", "L_major_m", p_names, p_maj, unit="meters")
    ax.set_yticks(ys); ax.set_yticklabels([f"{c['name']}*" if c["sumo_anchor"] else c["name"] for c in picked], fontsize=4.7)
    for tl, c in zip(ax.get_yticklabels(), picked):
        if c["sumo_anchor"]:
            tl.set_fontweight("bold"); tl.set_color(C_NAVY)
    ax.set_xlim(45, 780); ax.set_ylim(-0.7, len(picked) + 0.6)
    ax.set_xlabel("Median arterial spacing (m; excl. Johannesburg 1,022 m)")
    ax.set_title("Crossing and oneway-directed signal-chain definitions", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=3.7)

    # S1c: Graph consolidation audit (raw vertex WCC 5,941 vs simplified Boeing WCC 902 vs 40-m path 911!) + regional summary
    sub_r = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 1], height_ratios=[0.78, 1.32], hspace=0.58)
    ax_w = fig.add_subplot(sub_r[0])
    panel_tag(ax_w, "c", dx=-0.20, dy=1.22)
    w_lbls = ["Raw vertex\ninduced WCC", "40-m full-graph\npath rule", "Simplified\nBoeing WCC"]
    w_vals = [gt["extra_components_raw_vertex_induced_wcc"], gt["extra_components_path40_adapted"], gt["extra_components_simplified_boeing_wcc"]]
    ax_w.barh(np.arange(3), w_vals, height=0.58, color=[C_LGRAY, C_BLUE, C_TEAL], edgecolor=C_SLATE, lw=0.4)
    for i, wv in enumerate(w_vals):
        tag = f"{wv:,}" + (" (−84.8%)" if i == 2 else "")
        ax_w.text(wv + 120, i, tag, va="center", fontsize=4.4, fontweight="bold", color=C_SLATE)
    ax_w.set_yticks(np.arange(3)); ax_w.set_yticklabels(w_lbls, fontsize=4.3)
    ax_w.invert_yaxis(); ax_w.set_xlim(0, 7400)
    ax_w.set_xlabel("Extra components across 40 cities")
    ax_w.set_title("Effect of degree-2 simplification on WCC", fontsize=5.8, pad=4)
    add_series_rows(fn, rows, "S1c_wcc", "extra_components_40city", ["raw_vertex_wcc", "path40_adapted", "simplified_boeing_wcc"], w_vals, unit="components")

    ax = fig.add_subplot(sub_r[1])
    reg_order = ["Europe", "Oceania", "North America", "Latin America", "Asia", "Africa"]
    yr = np.arange(len(reg_order)); h_r = 0.25
    rs_all, rs_dir, rs_maj = [], [], []
    for i, reg in enumerate(reg_order):
        rc12 = [c for c in om12["cities"] if c["region"] == reg]
        def _med_sh(field: str) -> tuple[float, float, float]:
            vs = [float(c[field]) for c in rc12 if c.get(field) is not None]
            nf = max(len(vs), 1)
            return (100.0 * sum(1 for x in vs if x < 140) / nf, 100.0 * sum(1 for x in vs if 140 <= x < 260) / nf, 100.0 * sum(1 for x in vs if x >= 260) / nf)
        for off, field, av, hv, acc_lst in ((-h_r, "L_all_med_m", 0.45, None, rs_all), (0.0, "sig_dir_median_L_m", 0.78, "///", rs_dir), (h_r, "L_major_med_m", 0.94, None, rs_maj)):
            p1s, p2s, p3s = _med_sh(field)
            ax.barh([i + off], [p1s], height=h_r * 0.90, color=C_CORAL, alpha=av, hatch=hv, edgecolor="white", lw=0.3)
            ax.barh([i + off], [p2s], left=[p1s], height=h_r * 0.90, color=C_AMBER, alpha=av, hatch=hv, edgecolor="white", lw=0.3)
            ax.barh([i + off], [p3s], left=[p1s + p2s], height=h_r * 0.90, color=C_TEAL, alpha=av, hatch=hv, edgecolor="white", lw=0.3)
            acc_lst.append((reg, p1s, p2s, p3s))
    add_series_rows(fn, rows, "S1c_reg", "ge260_share_all", [t[0] for t in rs_all], [t[3] for t in rs_all], auxs=[f"lt140={t[1]:.1f};mid={t[2]:.1f}" for t in rs_all], unit="percent")
    add_series_rows(fn, rows, "S1c_reg", "ge260_share_sig_dir", [t[0] for t in rs_dir], [t[3] for t in rs_dir], auxs=[f"lt140={t[1]:.1f};mid={t[2]:.1f}" for t in rs_dir], unit="percent")
    add_series_rows(fn, rows, "S1c_reg", "ge260_share_major", [t[0] for t in rs_maj], [t[3] for t in rs_maj], auxs=[f"lt140={t[1]:.1f};mid={t[2]:.1f}" for t in rs_maj], unit="percent")
    ax.set_yticks(yr); ax.set_yticklabels([f"{r} (n={sum(1 for c in om12['cities'] if c['region']==r)})" for r in reg_order], fontsize=4.3)
    ax.invert_yaxis(); ax.set_xlim(0, 100)
    ax.set_xlabel("City share: <140 / 140–260 / ≥260 m (%)")
    ax.set_title("Regional shares ($L_{\\mathrm{all}}$ / $L_{\\mathrm{sig,dir}}$ / $L_{\\mathrm{maj}}$)", fontsize=5.6, pad=3)
    p_leg = [
        Patch(fc=C_CORAL, label="<140 m"),
        Patch(fc=C_AMBER, label="140–260 m"),
        Patch(fc=C_TEAL, label="≥260 m"),
        Patch(fc="#94A3B8", alpha=0.45, label="$L_{\\mathrm{all}}$"),
        Patch(fc="#94A3B8", hatch="///", ec="white", label="$L_{\\mathrm{sig,dir}}$"),
        Patch(fc="#94A3B8", alpha=0.94, label="$L_{\\mathrm{major}}$"),
    ]
    ax.legend(handles=p_leg, loc="lower center", bbox_to_anchor=(0.5, -0.52), ncol=3, frameon=False, fontsize=3.8)

    save_fig(fig, "FigS1_osm40")
    save_csv(fn, rows)


def write_dictionary_and_manifest() -> None:
    dict_rows = [
        ["Source_Data_Fig1.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "Two-front schematic (1a), Peachtree 0.5-s trace, histogram, all 148 cycles & unrounded gate-invariant outward bounds (1b), UDOT Signal 7181 arrival timing & 2-lane cluster contrasts (1c), 5-model matched-inflow RMSE (1d)"],
        ["Source_Data_Fig2.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "California 5-month 2D phase grid (2a), unconditional & conditional wedge shadow rates (2b), grain-separated cross-city matched contrasts incl. Paris -8.72 pp reversal & Austin n=50 null (2c)"],
        ["Source_Data_Fig3.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "Physical 6-m loop occupancy FPR & washout FNR + UDOT sub-cycle r (3a), California 10-min 6-rung sharp AUROC bounds (3b), November 2024 daily Mondrian ACI trace (3c), California same-domain PPV frontier & Salt Lake City exact B_A vs pool average sign flip (3d)"],
        ["Source_Data_Fig4.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "3-city OSM peak edge occupancy maps (4a), movement-level Varaiya/Gregoire vs upstream metering (4b), controlled Barcelona 2x2 demand x protocol factorial n=800 (4c), Barcelona blocked-lane stratification 2L/3L/4L (4d), Salt Lake City movement equity with marginal & simultaneous max-|t| 95% CIs (4e)"],
        ["Source_Data_Fig5.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "4-tier downstream-anchored queue-chain taxonomy n=600 (5a), unmixed 3-world all-event negative coverage Y(0_bar)/Y(H,0;pi_0)/Y(H,0;pi_{>i}) via exact t=0 prefix replay plus separated developmental Paris panel (5b), zero-residual 5,400-s common-OD hybrid-policy decomposition of Aug. IPW20 minus Aug. Cens. with t_19 95% CIs (5c), n=20 independent adaptive history shift delay changes with t_19 95% CIs (5d)"],
        ["Source_Data_FigS1_osm40.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "Global 40-city OSM major median spacing map (S1a), quad-scale dumbbell incl. true oneway-directed L_sig_dir (S1b), raw-vertex vs degree-2-simplified Boeing WCC vs 40-m path counts & regional descriptive shares (S1c)"],
    ]
    with (OUT_SD / "Source_Data_Dictionary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file", "columns", "description"])
        w.writerows(dict_rows)
    (OUT_SD / "plotted_series_manifest.json").write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
    n_ser = sum(len(v) for v in MANIFEST.values())
    n_pts = sum(it["row_count"] for v in MANIFEST.values() for it in v)
    print(f"Wrote Source_Data_Dictionary.csv & plotted_series_manifest.json ({n_ser} series, {n_pts:,} exact points)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-fig5", action="store_true", help="Build Fig1-4 and FigS1 while waiting for V12-C1b JSON")
    args = ap.parse_args()
    set_nature_style()
    build_fig1()
    build_fig2()
    build_fig3()
    build_fig4()
    if not args.skip_fig5:
        build_fig5()
    build_figs1_osm40()
    write_dictionary_and_manifest()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
