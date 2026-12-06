#!/usr/bin/env python3
"""Generate Nature Cities v11.0 Publication Figures (Fig1..6, 300-DPI PNG + Vector PDF),
100% un-subsampled Source Data CSVs (`Source_Data_Fig1..6.csv`) with explicit `panel, series`
keys, `Source_Data_Dictionary.csv`, and `plotted_series_manifest.json` (1-to-1 parity check).

STRICT ARCHITECTURAL RULE:
  Reads ONLY pre-computed server-side JSON summaries (`v8_audit_20261205/`,
  `v10_closure_20261205/`, `v11_closure_20261206/`). Performs ZERO new inference locally.

v11.0 Figure Upgrades (closing R01, R04, R05, R07, R08, R10, R12, R14, R16, R17, R20, R27, R28):
  - Fig 1: Adds `theorem_2d` annotation (s/w_sec strictly decreasing in gamma at q_res=0),
           BOTH Peachtree 3 global length scenarios AND provable monotonicity mixed-assignment
           bounds (R10), UDOT arrival audit, and matched-inflow 5-model note on state-to-occupancy
           mappings (R13).
  - Fig 2: California 5-month 2D phase diagram, wedge excess, and cross-city matched contrasts
           including Paris 1-h narrow-shadow reversal (-8.72 pp, P=0.0192).
  - Fig 3: Replaces "platoon FPR" with "occupancy false-positive rate" (R16), exact Lankershim
           0.36%/0.89% and NA (0/0) for Peachtree 300 s, retrospective California 6-rung named
           information ladder, delayed Mondrian ACI daily trace, AND REMOVES the cross-domain
           SLC PPV* horizontal lines from California PPV (R07) — replacing them with a clean
           same-corridor SLC trigger-conditional net benefit panel (B_A vs naive pool average!).
  - Fig 4: Real OSM 3-city maps (exact critical block lengths: SLC 402.0 m, Paris 201.9 m
           [corridor blocks 86-140 m], Barcelona 151.2 m), exact movement-level Varaiya/Gregoire
           benchmarks, REMOVES old occupancy-aggregated controller from Panel 4c (R20), and plots
           BOTH marginal 95% CIs and simultaneous max-|t| 95% CIs + Holm-Bonferroni marks in 4d (R17).
  - Fig 5: Clean 6-panel three-clock online synthesis:
           (5a) Unified physical upstream-contact endpoint & 4 sensing tiers (point-loop vs full-link, R01/R27);
           (5b) Static counterfactual IPW probing frontier (1,000 MC runs, explicit 5-95th MC band,
                marking alert rate 22.2% vs actual actuation rate 18.8%, R05);
           (5c) NEW Live continuous two-sided full Mondrian ACI + live q=15% IPW shifts (1,152 shifts /
                5,760 overlapping blockages across SLC 0%, SLC 20%, BCN-1875 0%, Paris 0%, R04/R05);
           (5d) SLC 200-blockage 2x2 single-event factorial separating a priori calibrated threshold vs
                post-hoc equal-rate diagnostic (R26) and including Gregoire Exact in CSV (R20);
           (5e) NEW Controlled single-factor Barcelona 2x2 demand x protocol decomposition (800 runs, R08);
           (5f) Barcelona heterogeneous 2L/3L/4L blocked-lane stratification (n=18/41/41, R28; ZERO
                cross-city regression lines or regime shading, R12).
  - Fig 6: Global 40-city OSM morphology atlas (`cos(lat)`, `*_link` excluded, 2,393 unique clipped
           arterial segments; "additional disconnected components" — NO "overpasses", R14), quad-scale
           dumbbell adding directed straight-through `L_sig_thru` (11,758 blocks, 40/40 cities), and
           regional descriptive spacing shares (<140, 140-260, >=260 m).
"""

from __future__ import annotations

import csv
import json
import pathlib
import sys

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
OSM_DIR = ROOT / "artifacts/local_data/real_osm_v4"
LAND_GEOJSON = ROOT / "artifacts/local_data/global_osm_v9/ne_110m_land.geojson"

OUT_FIG = ROOT / "paper/figures_v11"
OUT_SD = ROOT / "paper/source_data_v11"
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

MANIFEST: dict[str, list[dict[str, str]]] = {}


def reg_series(csv_name: str, panel: str, series: str) -> None:
    lst = MANIFEST.setdefault(csv_name, [])
    item = {"panel": panel, "series": series}
    if item not in lst:
        lst.append(item)


def set_nature_style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 6.6,
        "axes.titlesize": 7.1,
        "axes.titleweight": "bold",
        "axes.labelsize": 6.4,
        "xtick.labelsize": 5.6,
        "ytick.labelsize": 5.6,
        "legend.fontsize": 4.7,
        "axes.linewidth": 0.65,
        "axes.edgecolor": C_SLATE,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.2,
        "ytick.major.size": 2.2,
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
    ax.text(dx, dy, letter, transform=ax.transAxes, fontsize=9.8, fontweight="bold", va="top", ha="left", color="#0F172A")


def save_fig(fig: plt.Figure, stem: str) -> None:
    for ext in ("png", "pdf"):
        fig.savefig(OUT_FIG / f"{stem}.{ext}", bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
    print(f"Generated {stem}.png & {stem}.pdf", flush=True)


def save_csv(name: str, header: list[str], rows: list[list]) -> None:
    assert header[0] == "panel" and header[1] == "series", f"{name} must start with panel, series"
    path = OUT_SD / name
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def load_json(p: pathlib.Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


# ======================================================================================
# FIGURE 1: Two-Front Geometry, NGSIM Provable Bounds (R10), UDOT Timing & Matched 5-Model
# ======================================================================================
def build_fig1() -> None:
    fn = "Source_Data_Fig1.csv"
    r1a = load_json(EV8 / "v8_r1a_udot_relational_cluster_summary.json")
    r1b = load_json(EV8 / "v8_r1b_ngsim_session_lane0_loop_summary.json")
    ng10 = load_json(EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    ud10 = load_json(EV10 / "v10_r1_udot_matched_boundary_summary.json")
    ng11 = load_json(EV11 / "v11_c3_ngsim_conservative_bounds.json")

    fig = plt.figure(figsize=(7.25, 5.45))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 1.06], width_ratios=[1.00, 1.06], wspace=0.42, hspace=0.49)
    rows: list[list] = []

    # 1a: Exact two-front geometry + monotone ratio note (R11)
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
    ax.scatter([t_hit, t_star_f], [L_open, x_star_f], s=[32, 26], color=[C_CORAL, C_NAVY], zorder=5, edgecolor="white", lw=0.6)
    ax.annotate("Post-reopening\ncontact ($\\tau_{\\mathrm{obs}} > 0$)", xy=(t_clr_L, L_open), xytext=(t_star_f + 1.15, L_open - 1.45), fontsize=4.6, fontweight="bold", color=C_CORAL, arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.8))
    ax.annotate("Grazing $x^*$\n($\\tau_{\\mathrm{obs}}=0$)", xy=(t_star_f, x_star_f), xytext=(t_star_f - 2.35, x_star_f + 1.45), fontsize=4.6, color=C_NAVY, arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75))
    ax.text((t0 + tc) / 2 + 0.08, 0.14, "Blocked\n($\\Delta$, $q_{\\mathrm{res}}=0$)", ha="center", va="bottom", fontsize=4.4, color="#991B1B", fontweight="bold")
    ax.text(t_star_f + 0.04, 0.14, "Shadow\n($s/\\bar{w}_{\\mathrm{sec}} \\downarrow$ in $\\gamma$)", ha="left", va="bottom", fontsize=4.2, color="#92400E", fontweight="bold")
    ax.set_xlim(0.8, t_star_s + 0.90)
    ax.set_ylim(0, x_star_s * 1.21)
    ax.set_xticks([t0, tc, t_hit])
    ax.set_xticklabels(["$t_0$", "$t_c$", "  $t_{\\mathrm{reach}}$"])
    ax.set_yticks([0, L_open, x_star_f])
    ax.set_yticklabels(["0", "$L$", "$x^*$"])
    ax.set_xlabel("Time relative to blockage onset (arb. units)")
    ax.set_ylabel("Upstream distance (arb. units)")
    ax.set_title("Two-front reach ($L > x_0$) and contact", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.4)
    for nm, a1, a2, a3, a4, sp in (
        ("queue_growth_front", t0, 0.0, t_star_s, x_star_s, s_b),
        ("upstream_release_wave", tc, 0.0, t_star_f, x_star_f, w_f),
        ("avg_service_secant", tc, 0.0, t_star_s, x_star_s, w_sec),
        ("open_interval_contact", t_hit, L_open, t_clr_L, t_clr_L - t_hit, ""),
    ):
        reg_series(fn, "1a", nm)
        rows.append(["1a", nm, round(a1, 4), round(a2, 4), round(a3, 4), round(a4, 4), sp, "arb_units"])

    # 1b: Peachtree 0.1-s trace + 148-cycle histogram with global scenarios AND provable mixed bound (R10)
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.08, 1.04], hspace=0.72)
    ax_b1 = fig.add_subplot(sub_b[0])
    panel_tag(ax_b1, "b", dx=-0.16, dy=1.28)
    pt = r1b["peachtree"]
    tr = pt["selected_traces_05s"][0]
    t_rel = np.array(tr["t_rel_s_05s"], dtype=float)
    q_rb = np.array(tr["q_rear_bumper_m_05s"], dtype=float)
    ax_b1.axvspan(float(t_rel.min()), 0.0, color="#FEE2E2", alpha=0.45)
    ax_b1.axvline(0.0, color=C_NAVY, lw=1.0, ls="--", label="Official green onset")
    ax_b1.axhline(tr["L_official_m"], color=C_SLATE, lw=0.8, ls=":", label=f"Upstream int. ({tr['L_official_m']:.0f} m)")
    ax_b1.plot(t_rel, q_rb, color=C_CORAL, lw=1.6, label="Rear-bumper tail")
    ax_b1.scatter([tr["peak_lag_s"]], [tr["q_post_max_m"]], color=C_CORAL, s=22, zorder=5)
    ax_b1.annotate(f"+{tr['post_growth_above_full_pre_max_m']:.1f} m at +{tr['peak_lag_s']:.1f} s", xy=(tr["peak_lag_s"], tr["q_post_max_m"]), xytext=(tr["peak_lag_s"] + 7.0, 48.0), fontsize=4.8, fontweight="bold", color=C_CORAL, arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.8))
    ax_b1.set_xlim(float(t_rel.min()), float(t_rel.max()))
    ax_b1.set_ylim(0, tr["L_official_m"] * 1.18)
    ax_b1.set_xlabel("Time from official green onset (s)")
    ax_b1.set_ylabel("Queue tail (m)")
    ax_b1.set_title("Peachtree 0.1-s rear-bumper trace (official logs)", pad=4)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.2, ncol=2)
    reg_series(fn, "1b_trace", "peachtree_max_trace_05s")
    for tv, qv in zip(t_rel, q_rb):
        rows.append(["1b_trace", "peachtree_max_trace_05s", round(float(tv), 2), round(float(qv), 2), tr["L_official_m"], tr["peak_lag_s"], "", "s_and_m"])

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
    pe = ng10["peachtree"]["envelope_summary"]
    le = ng10["lankershim"]["envelope_summary"]
    pt_mb = ng11["peachtree"]["provable_mixed_assignment_bounds_union"]
    ax_b2.text(
        0.98, 0.94,
        f"Peachtree (n={len(all_cyc)}): global ≥5 m: {pe['n_growth_ge_5m_range'][0]}–{pe['n_growth_ge_5m_range'][1]} "
        f"(mixed bound {pt_mb['ge_5m_interval'][0]}–{pt_mb['ge_5m_interval'][1]})\n"
        f"Global ≥10 m: {pe['n_growth_ge_10m_range'][0]}–{pe['n_growth_ge_10m_range'][1]} "
        f"(mixed bound {pt_mb['ge_10m_interval'][0]}–{pt_mb['ge_10m_interval'][1]})\n"
        f"Strict first crossings: PT 0/148 | LK 0/246 (pre-red {le['pre_red_ever_crossed_range'][0]}/246)",
        transform=ax_b2.transAxes, ha="right", va="top", fontsize=3.9, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.16", fc="white", ec=C_LGRAY, alpha=0.94),
    )
    ax_b2.set_xlim(-12, 48)
    ax_b2.set_xlabel("Post-green growth above red-phase max (m)")
    ax_b2.set_ylabel("Lane-cycles")
    reg_series(fn, "1b_cycles", "peachtree_tiebreak_cycles")
    for cyc in all_cyc:
        rows.append(["1b_cycles", "peachtree_tiebreak_cycles", cyc["session"], cyc["section_id"], cyc["dir_label"], cyc["post_growth_above_full_pre_max_m"], cyc["peak_lag_s"], "m_and_s"])
    reg_series(fn, "1b_bounds", "peachtree_mixed_assignment_union")
    rows.append(["1b_bounds", "peachtree_mixed_assignment_union", pt_mb["ge_5m_interval"][0], pt_mb["ge_5m_interval"][1], pt_mb["ge_10m_interval"][0], pt_mb["ge_10m_interval"][1], ng11["peachtree"]["n_union_cycles"], "cycle_counts"])

    # 1c: UDOT Signal 7181 exact 2L/3L post-green arrival & clustering audit
    sub_c = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 0], height_ratios=[0.62, 1.38], hspace=0.62)
    ax_c1 = fig.add_subplot(sub_c[0])
    panel_tag(ax_c1, "c", dx=-0.22, dy=1.36)
    sub_r = r1a["signal_7181_cycles_relationally_joined"]["by_regime"]["subcritical_psi_lt_1"]
    n_reach, n_postg = sub_r["n_reach_adv"], sub_r["n_post_green_first_reach"]
    n_red = n_reach - n_postg
    pct_red, pct_pg = 100.0 * n_red / n_reach, 100.0 * n_postg / n_reach
    ax_c1.barh([0], [pct_red], color=C_SLATE, height=0.54)
    ax_c1.barh([0], [pct_pg], left=[pct_red], color=C_CORAL, height=0.54)
    ax_c1.text(pct_red / 2, 0, f"Red: {pct_red:.1f}%", ha="center", va="center", color="white", fontsize=5.0, fontweight="bold")
    ax_c1.text(pct_red + pct_pg / 2, 0, f"Post-green: {pct_pg:.1f}%\n(med +19.0 s)", ha="center", va="center", color="white", fontsize=4.6, fontweight="bold")
    ax_c1.set_xlim(0, 100); ax_c1.set_yticks([])
    ax_c1.set_xlabel("Share of 464 threshold crossings (3.7% of 5,471 cycles post-green)")
    ax_c1.set_title("UDOT Signal 7181: 5-s trailing occ. ≥ 0.60 arrival audit", pad=4)

    ax_c2 = fig.add_subplot(sub_c[1])
    v7_c = r1a["signal_7181_cycles_v7_2lane_sensitivity"]
    c_items = [
        ("All reach (day cluster)", v7_c["primary_day_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"], C_NAVY),
        ("All reach (day×approach)", v7_c["day_approach_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"], C_GRAY),
        ("Post-green (day cluster)", v7_c["primary_day_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"], C_CORAL),
        ("Post-green (day×approach)", v7_c["day_approach_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"], C_GRAY),
    ]
    ax_c2.axvline(0, color=C_SLATE, lw=0.75, ls="--")
    for yi, (lb, d, col) in enumerate(c_items):
        pv_d = 100.0 * d["day_cluster_weighted_diff"]
        pp = d["day_cluster_weighted_perm_p"]
        ax_c2.barh([yi], [pv_d], height=0.52, color=col, alpha=0.88)
        ptxt = f"{pp:.4f}" if pp < 0.005 else f"{pp:.3f}"
        ax_c2.text(pv_d + 0.18, yi, f"+{pv_d:.2f} pp (P={ptxt})", va="center", fontsize=4.6, color=col, fontweight="bold")
        reg_series(fn, "1c", lb)
        rows.append(["1c", lb, round(pv_d, 3), round(100 * d["risk_diff_cluster_ci95"][0], 3), round(100 * d["risk_diff_cluster_ci95"][1], 3), pp, "", "percentage_points"])
    reg_series(fn, "1c", "udot_rel_joined_arrivals")
    rows.append(["1c", "udot_rel_joined_arrivals", n_reach, n_red, n_postg, round(pct_pg, 2), 19.0, "count_pct_s"])
    ax_c2.set_yticks(np.arange(4)); ax_c2.set_yticklabels([x[0] for x in c_items], fontsize=5.0)
    ax_c2.invert_yaxis(); ax_c2.set_xlim(-0.4, 10.4)
    ax_c2.set_xlabel("2-lane sensitivity weighted diff. (pp; exact 2L/3L has 0 wedge cycles)")

    # 1d: UDOT 5-Model matched-inflow (noting distinct state-to-occupancy mappings, R13)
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
    dv = [dev_m[k]["rmse_10s_daymean_stopzone"] for k, _ in m_keys]
    cv = [cnf_m[k]["rmse_10s_daymean_stopzone"] for k, _ in m_keys]
    ax.barh(y - h / 2, dv, height=h, color=C_NAVY, alpha=0.88, label="May 1–18 (matched inflow)")
    ax.barh(y + h / 2, cv, height=h, color=C_TEAL, alpha=0.90, label="May 21–31 (matched inflow)")
    for i, (k, lb) in enumerate(m_keys):
        pct = cnf_m[k]["vs_4h_const_daymean_stopzone_pct"]
        tag = f"{cv[i]:.3f} ({pct:+.1f}%)" if i > 0 else f"{cv[i]:.3f} (ref)"
        ax.text(max(dv[i], cv[i]) + 0.014, i, tag, va="center", fontsize=4.7, color=C_SLATE, fontweight="bold" if i == 4 else "normal")
        reg_series(fn, "1d", k)
        rows.append(["1d", k, dv[i], cv[i], pct, cnf_m[k]["pearson_r_stopzone"], cnf_m[k]["rmse_10s_daymean_link_avg"], "rmse_occ_0_to_1"])
    ax.set_yticks(y); ax.set_yticklabels([lb for _, lb in m_keys], fontsize=5.3)
    ax.invert_yaxis(); ax.set_xlim(0, 1.24)
    ax.set_xlabel("10-s stop-zone RMSE (model-specific occupancy mapping)")
    ax.set_title("5-model matched-inflow comparison (3.86% shared cap)", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.3)

    save_fig(fig, "Fig1")
    save_csv(fn, ["panel", "series", "x_or_dev_value", "y_or_conf_value", "aux_metric_1", "aux_metric_2", "aux_metric_3", "unit"], rows)


# ======================================================================================
# FIGURE 2: California 2D Phase Diagram, Wedge Excess & Cross-City Matched Contrasts
# ======================================================================================
def build_fig2() -> None:
    fn = "Source_Data_Fig2.csv"
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    r1c = load_json(EV8 / "v8_r1c_paris_mcnemar_summary.json")
    r1d = load_json(EV8 / "v8_r1d_austin_excluded_summary.json")

    fig = plt.figure(figsize=(7.25, 5.20))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 0.98], width_ratios=[1.05, 1.05], wspace=0.28, hspace=0.47)
    rows: list[list] = []

    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.12, dy=1.10)
    grid = r2["h1_pooled_5m_phase_grid_2d"]
    phi_edges = sorted({float(c["phi_bin"][0]) for c in grid} | {float(c["phi_bin"][1]) for c in grid})
    sow_edges = sorted({float(c["sow_bin"][0]) for c in grid} | {float(c["sow_bin"][1]) for c in grid})
    phi_idx = {v: i for i, v in enumerate(phi_edges[:-1])}
    sow_idx = {v: i for i, v in enumerate(sow_edges[:-1])}
    z = np.full((len(sow_edges) - 1, len(phi_edges) - 1), np.nan)
    reg_series(fn, "2a", "ca_5m_phase_grid")
    for cell in grid:
        pb, sb = cell["phi_bin"], cell["sow_bin"]
        if cell["n_real"] >= 15:
            z[sow_idx[float(sb[0])], phi_idx[float(pb[0])]] = 100.0 * float(cell["real_sh_b"])
        rows.append(["2a", "ca_5m_phase_grid", f"{pb[0]}-{pb[1]}|{sb[0]}-{sb[1]}", round(0.5 * (pb[0] + pb[1]), 4), round(0.5 * (sb[0] + sb[1]), 4), cell["n_real"], round(100.0 * float(cell["real_sh_b"]), 3), round(float(cell["excess_ratio"]), 3), "pct_and_ratio"])

    cmap2 = LinearSegmentedColormap.from_list("ca_sh", ["#F8FAFC", "#CCFBF1", "#2DD4BF", "#0F766E", "#134E4A"])
    im = ax.pcolormesh(np.array(phi_edges), np.array(sow_edges), np.ma.masked_invalid(z), cmap=cmap2, vmin=0.0, vmax=12.0, shading="flat")
    sc = np.linspace(0.0, 0.85, 200)
    ax.plot(1.0 - sc, sc, color=C_CORAL, lw=1.7, label=r"Shadow boundary ($\Psi = 1$)")
    ax.axvline(1.0, color=C_NAVY, lw=1.4, ls="--", label=r"Clearance-time reach ($\Phi = 1$)")
    ax.text(0.45, 0.68, "Shadow\nwedge", color=C_CORAL, fontsize=5.3, fontweight="bold", ha="center")
    ax.text(1.55, 0.68, "Supercritical\n($\\Phi \\geq 1$)", color=C_NAVY, fontsize=5.1, fontweight="bold", ha="center")
    cb = fig.colorbar(im, ax=ax, fraction=0.048, pad=0.03)
    cb.set_label("Broad shadow rate (%)", fontsize=5.5); cb.ax.tick_params(labelsize=5.1)
    ax.set_xlim(0.0, 2.2); ax.set_ylim(0.0, 0.85)
    ax.set_xlabel(r"Dimensionless blockage reach $\Phi = s\Delta / L$")
    ax.set_ylabel(r"Wave-speed ratio $s / w$")
    ax.set_title("California 5-month empirical phase diagram", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.6)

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
        ax_b1.text(xi, max(rv, pv) + 0.16, f"{rv / max(1e-9, pv):.1f}×", ha="center", va="bottom", fontsize=4.5, fontweight="bold", color=C_CORAL)
    ax_b1.set_xticks(x); ax_b1.set_xticklabels(m_lbls, rotation=25, fontsize=5.0)
    ax_b1.set_ylim(0, 6.4); ax_b1.set_ylabel("Unconditional wedge shadow (%)")
    ax_b1.set_title("Wedge unconditional excess", fontsize=6.3, pad=5)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.4)

    ax_b2 = fig.add_subplot(sub_b[1])
    r_cnd = [100 * r2["h1_by_month"][m]["matched_real_only"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    p_cnd = [100 * r2["h1_by_month"][m]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    ax_b2.plot(x, r_cnd, "o-", color=C_NAVY, lw=1.4, ms=3.5, label="Incident")
    ax_b2.plot(x, p_cnd, "s--", color=C_GRAY, lw=1.2, ms=3.1, label="Comparison")
    ax_b2.set_xticks(x); ax_b2.set_xticklabels(m_lbls, rotation=25, fontsize=5.0)
    ax_b2.set_ylim(35, 103); ax_b2.set_ylabel("Conditional P(shadow | prop.) (%)")
    ax_b2.set_title("Conditional share (fluctuates)", fontsize=6.3, pad=5)
    ax_b2.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.4)
    reg_series(fn, "2b", "wedge_unconditional")
    reg_series(fn, "2b", "wedge_conditional")
    for m, ru, pu, rc, pc in zip(months, r_unc, p_unc, r_cnd, p_cnd):
        rows.append(["2b", "wedge_unconditional", m, round(ru, 3), round(pu, 3), "", round(ru / max(1e-9, pu), 3), "", "pct_and_ratio"])
        rows.append(["2b", "wedge_conditional", m, round(rc, 2), round(pc, 2), "", round(rc - pc, 2), "", "pct_and_pp"])

    ax = fig.add_subplot(gs[1, :])
    panel_tag(ax, "c", dx=-0.075, dy=1.13)
    pa_d = r1c["strictly_causal_past_only_baseline"]["paired_1to1_mcnemar_day_clustered"]
    pa_p, pa_sb, pa_sn = pa_d["prop_dm"], pa_d["sh_b_dm"], pa_d["sh_n_dm"]
    au_c = r1d["paired_1to1_combined"]
    items = []
    for m in months:
        mr = r2["h1_by_month"][m]["matched_real_only"]
        mp = r2["h1_by_month"][m]["placebo_all_raw_excluded"]
        items.append((f"CA prop.\n({m[2:]})", 100 * mr["prop_rate"], 100 * mp["prop_rate"], mr["prop_rate"] / mp["prop_rate"], f"N={mr['n']:,}", C_NAVY))
    m11r, m11p = r2["h1_by_month"]["2024-11"]["matched_real_only"], r2["h1_by_month"]["2024-11"]["placebo_all_raw_excluded"]
    items.append(("CA broad\nshadow (24-11)", 100 * m11r["sh_b_all"], 100 * m11p["sh_b_all"], m11r["sh_b_all"] / m11p["sh_b_all"], "N=13,322", C_TEAL))
    items.append(("Paris 1-h\nprop.", 100 * pa_p["real_rate"], 100 * pa_p["placebo_rate"], pa_p["rate_ratio"], f"P={pa_p['mcnemar_exact_two_sided_p']:.4f}", C_AMBER))
    items.append(("Paris 1-h\nbroad shadow", 100 * pa_sb["real_rate"], 100 * pa_sb["placebo_rate"], pa_sb["rate_ratio"], f"P={pa_sb['mcnemar_exact_two_sided_p']:.2f}", C_GRAY))
    items.append(("Paris 1-h\nnarrow shadow", 100 * pa_sn["real_rate"], 100 * pa_sn["placebo_rate"], pa_sn["rate_ratio"], f"P={pa_sn['mcnemar_exact_two_sided_p']:.4f}*", C_CORAL))
    items.append(("Austin 15-min\nprop. (clean)", 100 * au_c["real_prop_rate"], 100 * au_c["placebo_prop_rate"], au_c["real_prop_rate"] / au_c["placebo_prop_rate"], f"N=50, P={au_c['mcnemar_exact_two_sided_p']:.1f}", C_GRAY))

    xc = np.arange(len(items)); wc = 0.37
    ax.bar(xc - wc / 2, [it[1] for it in items], width=wc, color=[it[5] for it in items], alpha=0.90, label="Incident / closure cohort")
    ax.bar(xc + wc / 2, [it[2] for it in items], width=wc, color=C_LGRAY, edgecolor=C_SLATE, lw=0.42, label="Matched incident-free comparison")
    reg_series(fn, "2c", "cross_city_matched_contrast")
    for i, (lb, rv, pv, rr, note, col) in enumerate(items):
        ax.text(i, max(rv, pv) + 0.85, f"{rr:.2f}×\n{note}", ha="center", va="bottom", fontsize=4.2, color=col, fontweight="bold")
        rows.append(["2c", "cross_city_matched_contrast", lb.replace("\n", " "), round(rv, 3), round(pv, 3), "", round(rr, 3), note, "pct_and_ratio"])
    ax.set_xticks(xc); ax.set_xticklabels([it[0] for it in items], fontsize=4.8)
    ax.set_ylim(0, 49.5); ax.set_ylabel("Upstream congestion / shadow rate (%)")
    ax.set_title("Cross-city matched contrasts (incl. Paris 1-h narrow-shadow reversal, −8.72 pp)", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.0)

    save_fig(fig, "Fig2")
    save_csv(fn, ["panel", "series", "cohort_or_cell", "incident_rate_or_phi", "placebo_rate_or_sow", "n_incidents", "rate_ratio_or_shadow_pct", "note_or_p_value", "unit"], rows)


# ======================================================================================
# FIGURE 3: Sensor Aliasing (R16), California Replay (R24), Same-Domain Panel 3d (R07!)
# ======================================================================================
def build_fig3() -> None:
    fn = "Source_Data_Fig3.csv"
    ng10 = load_json(EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    ud10 = load_json(EV10 / "v10_r1_udot_matched_boundary_summary.json")
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    b1 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")

    fig = plt.figure(figsize=(7.25, 5.75))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.05, 1.12], width_ratios=[1.04, 1.05], wspace=0.33, hspace=0.49)
    rows: list[list] = []

    # 3a: Physical 6-m loop ("occupancy false-positive rate", NOT "platoon FPR" — R16!)
    sub_a = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 0], height_ratios=[1.15, 0.90], hspace=0.72)
    ax_a1 = fig.add_subplot(sub_a[0])
    panel_tag(ax_a1, "a", dx=-0.13, dy=1.24)
    wins = ["0.1s", "10s", "30s", "60s", "300s"]
    xw = np.arange(len(wins))
    pt_l = ng10["peachtree"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]
    lk_l = ng10["lankershim"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]
    pt_br, lk_br = pt_l["brief_event_any_queue_vs_body_loop"], lk_l["brief_event_any_queue_vs_body_loop"]
    pt_md, lk_md = pt_l["matched_duration_physical_body"], lk_l["matched_duration_physical_body"]

    ax_a1.plot(xw, [100 * pt_br[w]["false_negative_rate"] for w in wins], "o-", color=C_CORAL, lw=1.5, ms=3.3, label="Peachtree washout FNR (vs any arrival)")
    ax_a1.plot(xw, [100 * lk_br[w]["false_negative_rate"] for w in wins], "s-", color=C_AMBER, lw=1.4, ms=3.1, label="Lankershim washout FNR (vs any arrival)")
    ax_a1.plot(xw, [100 * pt_md[w]["false_positive_rate"] for w in wins], "^--", color=C_NAVY, lw=1.15, ms=3.0, label="Peachtree occ. FPR (≥25%)")
    ax_a1.plot(xw, [100 * lk_md[w]["false_positive_rate"] for w in wins], "v--", color=C_TEAL, lw=1.15, ms=3.0, label="Lankershim occ. FPR (≥25%)")
    ax_a1.text(0.74, 0.41, "Matched FNR: LK 10s 0.36% (1/274),\n30s 0.89% (1/112); PT 300s NA (0/0)", transform=ax_a1.transAxes, ha="center", va="center", fontsize=3.8, color=C_SLATE, bbox=dict(boxstyle="round,pad=0.13", fc="white", ec=C_LGRAY, alpha=0.94))
    ax_a1.set_xticks(xw); ax_a1.set_xticklabels(wins); ax_a1.set_ylim(-4, 78)
    ax_a1.set_xlabel("Inductive-loop aggregation bin (25% occ. rule)")
    ax_a1.set_ylabel("Error rate (%)")
    ax_a1.set_title("Physical 6-m loop: occupancy FPR vs washout FNR", pad=4)
    ax_a1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.0)
    reg_series(fn, "3a_ngsim", "peachtree_loop"); reg_series(fn, "3a_ngsim", "lankershim_loop")
    for ws in wins:
        pm_fnr = "NA" if pt_md[ws]["false_negative_rate"] is None else round(100 * pt_md[ws]["false_negative_rate"], 4)
        lm_fnr = "NA" if lk_md[ws]["false_negative_rate"] is None else round(100 * lk_md[ws]["false_negative_rate"], 4)
        rows.append(["3a_ngsim", "peachtree_loop", ws, round(100 * pt_br[ws]["false_negative_rate"], 3), round(100 * pt_md[ws]["false_positive_rate"], 3), pm_fnr, pt_md[ws]["pos_denominator_tp_plus_fn"], "percent"])
        rows.append(["3a_ngsim", "lankershim_loop", ws, round(100 * lk_br[ws]["false_negative_rate"], 3), round(100 * lk_md[ws]["false_positive_rate"], 3), lm_fnr, lk_md[ws]["pos_denominator_tp_plus_fn"], "percent"])

    ax_a2 = fig.add_subplot(sub_a[1])
    cons_c = ud10["strict_through_2L_NB_3L_SB"]["CONF_May21_31"]["models_matched_ctm_inflow"]
    m_ord = [("CycleAvg_4h_Const", "CA-4h"), ("CycleAvg_108s_Rolling", "CA-108s"), ("PointQueue", "PQ"), ("Newell_LTM", "LTM"), ("Godunov_CTM", "CTM")]
    r_vals = [cons_c[k]["pearson_r_stopzone"] for k, _ in m_ord]
    xm = np.arange(len(m_ord))
    ax_a2.bar(xm, r_vals, width=0.58, color=[C_LGRAY, C_GRAY, C_BLUE, C_TEAL, C_NAVY], alpha=0.90)
    ax_a2.axhline(0, color=C_SLATE, lw=0.6)
    reg_series(fn, "3a_udot", "udot_matched_inflow_r")
    for i, rv in enumerate(r_vals):
        ax_a2.text(i, max(0.02, rv + 0.03), f"{rv:.2f}", ha="center", va="bottom", fontsize=4.7, fontweight="bold", color=C_SLATE)
        rows.append(["3a_udot", "udot_matched_inflow_r", m_ord[i][0], cons_c[m_ord[i][0]]["rmse_10s_daymean_stopzone"], rv, 0.0, 18, "rmse_and_pearson_r"])
    ax_a2.set_xticks(xm); ax_a2.set_xticklabels([lb for _, lb in m_ord], fontsize=5.2)
    ax_a2.set_ylim(-0.10, 0.78); ax_a2.set_ylabel("UDOT $r$")
    ax_a2.set_title("Sub-cycle correlation under matched inflow", fontsize=6.2, pad=3)

    # 3b: California retrospective 10-min replay named ladder + sharp 2^29 bounds (R24)
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.15, dy=1.12)
    lad = r2["h2_prospective"]["lead_10m"]["ladder"]
    rungs = [
        ("Info-0_geom_clock", "Geom.\n& clock"),
        ("Info-1_pre_volume", "Pre-inc.\nvolume"),
        ("Info-2_realtime_detector_only", "Live\ndetector"),
        ("Info-3_plus_archived_type", "+Catalog\ntype"),
        ("Info-4a_hindsight_plus_dur", "+Hindsight\nduration"),
        ("Info-4b_hindsight_plus_full_sev", "+Hindsight\nseverity"),
    ]
    xr = np.arange(len(rungs))
    for em, col, mk, off in (("2024-05", C_BLUE, "o-", -0.06), ("2024-10", C_AMBER, "s-", 0.00), ("2024-11", C_NAVY, "D-", 0.06)):
        ys = [lad[k]["by_eval_month"][em]["hgb_auroc_observable"] for k, _ in rungs]
        lo = [ys[i] - lad[rungs[i][0]]["by_eval_month"][em]["hgb_auroc_sharp_bounds"][0] for i in range(len(rungs))]
        hi = [lad[rungs[i][0]]["by_eval_month"][em]["hgb_auroc_sharp_bounds"][1] - ys[i] for i in range(len(rungs))]
        ax.errorbar(xr + off, ys, yerr=[lo, hi], fmt=mk, color=col, lw=1.4, ms=3.5, capsize=2.0, label=f"HGB ({em})")
        reg_series(fn, "3b", f"hgb_{em}")
        for k, lb in rungs:
            d = lad[k]["by_eval_month"][em]
            rows.append(["3b", f"hgb_{em}", lb.replace("\n", " "), d["hgb_auroc_observable"], d["hgb_auroc_sharp_bounds"][0], d["hgb_auroc_sharp_bounds"][1], d["hgb_ece_observable"], "auroc_and_ece"])
    ax.axvline(3.5, color=C_CORAL, lw=0.9, ls="--")
    ax.text(1.70, 0.562, "Available at 10-min issue time", ha="center", fontsize=4.6, color=C_TEAL, fontweight="bold")
    ax.text(4.55, 0.562, "Hindsight\nreference", ha="center", fontsize=4.6, color=C_CORAL, fontweight="bold")
    i2_11 = lad["Info-2_realtime_detector_only"]["by_eval_month"]["2024-11"]
    ax.annotate(
        f"Live det.: {i2_11['hgb_auroc_observable']:.4f}\n[{i2_11['hgb_auroc_sharp_bounds'][0]:.4f}, {i2_11['hgb_auroc_sharp_bounds'][1]:.4f}]",
        xy=(2.06, i2_11["hgb_auroc_observable"]), xytext=(0.04, 0.720),
        fontsize=4.3, fontweight="bold", color=C_NAVY,
        arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75),
    )
    ax.set_xticks(xr); ax.set_xticklabels([lb for _, lb in rungs], fontsize=4.8)
    ax.set_ylim(0.55, 0.90); ax.set_ylabel("Fixed-model AUROC (sharp missing bounds)")
    ax.set_title("California 10-min replay (retrospective catalog)", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.5)

    # 3c: Stopping-time delayed-feedback Mondrian ACI daily trace (2024-11)
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.12, dy=1.10)
    cf = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]
    c11 = cf["Info-2_realtime_detector_only"]["2024-11"]
    dm = c11["online_aci_delayed_mondrian"]
    d_mrg = c11["online_aci_delayed_marginal"]
    st_mrg = c11["static_split_conformal"]["naive_marginal"]
    tr_d = dm["daily_trace"]
    days = [x["day"] for x in tr_d]
    cov_d = [100 * x["marginal_cov"] for x in tr_d]
    pos_d = [100 * x["pos_cov"] for x in tr_d]
    amb_d = [100 * x["ambiguous_rate_all_issued"] for x in tr_d]
    ax.axhline(90.0, color=C_SLATE, lw=0.85, ls="--", label="Target coverage (90%)")
    ax.plot(days, cov_d, "o-", color=C_TEAL, lw=1.4, ms=2.4, label=f"Delayed Mondrian marg. ({100*dm['marginal_coverage']:.2f}%)")
    ax.plot(days, pos_d, "s:", color=C_NAVY, lw=1.05, ms=2.1, alpha=0.88, label=f"Delayed Mondrian pos. ({100*dm['positive_coverage']:.2f}%)")
    ax.fill_between(days, 0, amb_d, color=C_AMBER, alpha=0.22, label=f"Abstention {{0,1}} ({100*dm['all_issued_sets']['ambiguous_two_label_rate']:.1f}%)")
    ax.text(
        0.03, 0.06,
        f"Static marginal pos. cov.: {100*st_mrg['positive_coverage']:.1f}%\n"
        f"Delayed marginal pos. cov.: {100*d_mrg['positive_coverage']:.1f}%\n"
        f"Censored: 29/13,969 (0.21%); clip [0.001, 0.999]",
        transform=ax.transAxes, fontsize=4.2, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.16", fc="white", ec=C_LGRAY, alpha=0.93),
    )
    ax.set_xlim(1, max(days)); ax.set_ylim(0, 108)
    ax.set_xlabel("Day of November 2024 (live-detector features)")
    ax.set_ylabel("Empirical rate (%)")
    ax.set_title("California delayed-feedback Mondrian ACI (2024-11)", pad=5)
    ax.legend(loc="lower right", bbox_to_anchor=(0.99, 0.34), frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.3)
    reg_series(fn, "3c", "ca_2024_11_daily_trace")
    for xd in tr_d:
        rows.append(["3c", "ca_2024_11_daily_trace", f"day_{xd['day']}", xd["n_issued"], round(100 * xd["marginal_cov"], 2), round(100 * xd["pos_cov"], 2), round(100 * xd["ambiguous_rate_all_issued"], 2), "count_and_percent"])

    # 3d: ZERO cross-domain CA-vs-SLC line (R07!) — split cleanly into:
    #     top = California own abstention-PPV frontier vs CA base prevalence (8.95%)
    #     bottom = Same-corridor SLC trigger-conditional B_A vs naive pool average B_naive!
    sub_d = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 1], height_ratios=[0.95, 1.15], hspace=0.68)
    ax_d1 = fig.add_subplot(sub_d[0])
    panel_tag(ax_d1, "d", dx=-0.16, dy=1.28)
    fr_i2 = cf["Info-2_realtime_detector_only"]["2024-11"]["operational_reliability_abstention_frontier"]
    fr_i3 = cf["Info-3_plus_archived_type"]["2024-11"]["operational_reliability_abstention_frontier"]
    alphas = [x["alpha"] for x in fr_i2]
    amb_i2 = [100 * x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"] for x in fr_i2]
    ppv_i2 = [100 * x["delayed_aci_mondrian"]["singleton_pos_ppv"] for x in fr_i2]
    amb_i3 = [100 * x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"] for x in fr_i3]
    ppv_i3 = [100 * x["delayed_aci_mondrian"]["singleton_pos_ppv"] for x in fr_i3]
    ca_base_prev = 8.95
    ax_d1.plot(amb_i2, ppv_i2, "o-", color=C_NAVY, lw=1.45, ms=3.5, label="CA live detector {1} PPV")
    ax_d1.plot(amb_i3, ppv_i3, "D-", color=C_TEAL, lw=1.3, ms=3.1, label="CA + catalog type {1} PPV")
    ax_d1.axhline(ca_base_prev, color=C_GRAY, lw=1.0, ls="--", label="CA base rate (8.95%)")
    for av, xa, yp in zip(alphas, amb_i2, ppv_i2):
        ax_d1.annotate(f"{av:.2f}", xy=(xa, yp), xytext=(xa, yp + 2.8), fontsize=3.9, color=C_NAVY, ha="center")
    ax_d1.set_ylim(0, 44); ax_d1.set_xlabel("CA abstention {0,1} rate (%)")
    ax_d1.set_ylabel("CA {1} PPV (%)")
    ax_d1.set_title("California-only PPV frontier (same domain)", fontsize=6.3, pad=3)
    ax_d1.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.8)
    reg_series(fn, "3d_ca", "ca_live_detector_frontier"); reg_series(fn, "3d_ca", "ca_plus_type_frontier")
    for x2 in fr_i2:
        rows.append(["3d_ca", "ca_live_detector_frontier", f"alpha_{x2['alpha']:.2f}", round(100 * x2["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"], 2), round(100 * x2["delayed_aci_mondrian"]["singleton_pos_ppv"], 2), round(100 * x2["delayed_aci_mondrian"]["positive_coverage"], 2), ca_base_prev, "percent"])
    for x3 in fr_i3:
        rows.append(["3d_ca", "ca_plus_type_frontier", f"alpha_{x3['alpha']:.2f}", round(100 * x3["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"], 2), round(100 * x3["delayed_aci_mondrian"]["singleton_pos_ppv"], 2), round(100 * x3["delayed_aci_mondrian"]["positive_coverage"], 2), ca_base_prev, "percent"])

    ax_d2 = fig.add_subplot(sub_d[1])
    ba_dir = {t["trigger"]: t for t in b1["slc_trigger_conditional_BA_decomp"]["b0_SA_WH_Dir_Causal"]["triggers"]}
    ba_fh = {t["trigger"]: t for t in b1["slc_trigger_conditional_BA_decomp"]["b0_FixedHold_Causal"]["triggers"]}
    ba_d20 = {t["trigger"]: t for t in b1["slc_trigger_conditional_BA_decomp"]["b20_SA_WH_Dir_Causal"]["triggers"]}
    t_show = [
        ("fh0_ref", ba_fh["Delayed_ACI_Ref_1"], "FixedHold 0%\nACI {1}"),
        ("fh0_cen", ba_fh["ActionCensored_ACI_1"], "FixedHold 0%\nCens. {1}"),
        ("sd0_ref", ba_dir["Delayed_ACI_Ref_1"], "Dir. soft 0%\nACI {1}"),
        ("sd0_cen", ba_dir["ActionCensored_ACI_1"], "Dir. soft 0%\nCens. {1}"),
        ("sd20_ref", ba_d20["Delayed_ACI_Ref_1"], "Dir. soft 20%\nACI {1}"),
    ]
    xt = np.arange(len(t_show)); wt = 0.36
    ba_vals = [float(tk["B_A_saved_per_acted_vehh"]) for _, tk, _ in t_show]
    bn_vals = [float(tk["B_naive_pool_per_acted_vehh"]) for _, tk, _ in t_show]
    ax_d2.axhline(0, color=C_SLATE, lw=0.7, ls="--")
    ax_d2.bar(xt - wt / 2, ba_vals, width=wt, color=C_TEAL, alpha=0.90, label=r"Exact $B_A = p_A G_A - (1-p_A)C_A$")
    ax_d2.bar(xt + wt / 2, bn_vals, width=wt, color=C_AMBER, alpha=0.82, label=r"Pool avg. $p_A G_{\mathrm{all}} - (1-p_A)C_{\mathrm{all}}$")
    ax_d2.set_xticks(xt); ax_d2.set_xticklabels([lb for _, _, lb in t_show], fontsize=4.1)
    ax_d2.set_ylabel("Saved / acted\n(veh-h)")
    ax_d2.set_title("SLC trigger-conditional $B_A$ vs pool average (sign flip!)", fontsize=5.9, pad=3)
    ax_d2.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.5)
    reg_series(fn, "3d_slc_ba", "exact_B_A"); reg_series(fn, "3d_slc_ba", "naive_pool_B")
    for k, tk, _ in t_show:
        rows.append(["3d_slc_ba", "exact_B_A", k, tk["p_A_ppv"], tk["G_A_saved_vehh"], tk["C_A_added_vehh"], tk["B_A_saved_per_acted_vehh"], "veh_h_per_acted"])
        rows.append(["3d_slc_ba", "naive_pool_B", k, tk["p_A_ppv"], tk["G_all_pool_vehh"], tk["C_all_pool_vehh"], tk["B_naive_pool_per_acted_vehh"], "veh_h_per_acted"])

    save_fig(fig, "Fig3")
    save_csv(fn, ["panel", "series", "condition_or_day", "metric_1", "metric_2", "metric_3", "metric_4", "unit"], rows)


# ======================================================================================
# FIGURE 4: 3-City OSM Maps + Exact Movement-Level Pressure + Clean 4c (R20) + Sim CIs 4d (R17)
# ======================================================================================
def build_fig4() -> None:
    fn = "Source_Data_Fig4.csv"
    r3_v8 = load_json(EV8 / "v8_r3_faithful_sumo_master_summary.json")
    sp = load_json(EV8 / "v8_r3_spatial_maps.json")
    st = load_json(EV10 / "v10_master_statistics.json")
    b1 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")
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

    fig = plt.figure(figsize=(7.25, 6.75))
    gs = GridSpec(3, 2, figure=fig, height_ratios=[0.98, 1.18, 1.14], width_ratios=[1.16, 1.00], wspace=0.32, hspace=0.50)
    rows: list[list] = []

    # 4a: 3-city real OSM maps (exact critical block lengths noted!)
    sub_a = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[0, :], wspace=0.07)
    a1, a2, a3 = fig.add_subplot(sub_a[0]), fig.add_subplot(sub_a[1]), fig.add_subplot(sub_a[2])
    panel_tag(a1, "a", dx=-0.08, dy=1.14)
    v8fig.draw_city_osm_panel(a1, slc_e, slc_j, slc_sp, True, *get_bounds(slc_e, list(slc_sp), True, 180, 220), "Salt Lake City: 700 E (402 m block)", 400, "1294636794", ["GS_cluster_1571999247_83630614", "GS_cluster_1571999274_83547463"], [(0.52, 0.88, "700 E (SB ->)", C_SLATE), (0.50, 0.22, "500 E bypass", C_TEAL), (0.76, 0.64, "Blockage (X)", "#991B1B")])
    v8fig.draw_city_osm_panel(a2, par_e, par_j, par_sp, False, *get_bounds(par_e, list(par_sp), False, 120, 140), "Paris: Bd St-Germain (202 m; 86–140 m)", 200, "204056319#0", ["joinedS_25183389_367505", "cluster_2496113388_24983568_24983651_5904976363"], [(0.50, 0.88, "Bd St-Germain (EB ->)", C_SLATE), (0.58, 0.20, "Bd St-Michel", C_SLATE), (0.73, 0.66, "Blockage (X)", "#991B1B")])
    v8fig.draw_city_osm_panel(a3, bcn_e, bcn_j, bcn_sp, False, *get_bounds(bcn_e, list(bcn_sp), False, 150, 160), "Barcelona: C. de València (151 m block)", 300, "525638418", ["cluster_301572306_301572951_71643537", "30243323"], [(0.50, 0.90, "C. de València (EB ->)", C_SLATE), (0.52, 0.74, "Rosselló bypass", C_TEAL), (0.78, 0.44, "Blockage (X)", "#991B1B")])
    sm_c = plt.cm.ScalarMappable(cmap=OCC_CMAP, norm=Normalize(0.0, 0.65))
    cax = fig.add_axes([0.922, 0.695, 0.011, 0.18])
    cb4 = fig.colorbar(sm_c, cax=cax)
    cb4.set_label("Peak occ.", fontsize=5.1); cb4.ax.tick_params(labelsize=4.7)
    for ctag, sbk in (("slc_700e_main", sp["suite_b_faithful_osm__slc_700e_sb_osm__main"]), ("paris_bsg_main", sp["suite_b_faithful_osm__paris_bsg_osm__main"]), ("barcelona_div20", sp["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"])):
        reg_series(fn, "4a", ctag)
        for eid in sorted(sbk["Baseline_Fixed"]):
            rows.append(["4a", ctag, eid, sbk["Baseline_Fixed"][eid], "", "", "", "", "occupancy_0_to_1"])

    # 4b: Exact movement-level Varaiya & Gregoire vs wave-hold (synthetic 1,350 vph BCN, 0% & 20% bypass)
    ax = fig.add_subplot(gs[1, :])
    panel_tag(ax, "b", dx=-0.095, dy=1.10)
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
        reg_series(fn, "4b", pk)
        for gl, scen, sm10, bk8 in groups:
            pol_use = pk
            if src == "v10":
                px = t2a[scen][sm10]["policies"][pk]["pos_excess_vehh"]
                v, ci = px["pct_change_of_mean"], px["pct_change_pct_boot_95ci"]
            elif src == "v8":
                pv = rb[bk8]["policies"][pk]["common_od_vs_baseline"]
                v, ci = pv["ens_pct"], pv["ens_pct_ci95"]
            else:
                pol_use = "Upstream_NoHold" if (scen == "barcelona_eixample_osm" and sm10 == "div_b1_20") else pk
                if pol_use in rb[bk8]["policies"]:
                    pv = rb[bk8]["policies"][pol_use]["common_od_vs_baseline"]
                    v, ci = pv["ens_pct"], pv["ens_pct_ci95"]
                elif scen == "slc_700e_sb_osm" and sm10 == "main_b0":
                    px = st["v10_r2"]["v10_2b_matched_policy_ppv"]["b0_0pct"]["Upstream_FixedHold__frozen"]["tp_d360_vs_base_vehh"]
                    v, ci = px["pct_change_of_mean"], px["pct_change_pct_boot_95ci"]
                else:
                    v, ci = np.nan, [np.nan, np.nan]
            vals.append(v); elo.append(v - ci[0] if np.isfinite(v) else np.nan); ehi.append(ci[1] - v if np.isfinite(v) else np.nan)
            if np.isfinite(v):
                rows.append(["4b", pk, f"{gl.replace(chr(10),' ')} ({pol_use})", round(v, 2), round(ci[0], 2), round(ci[1], 2), "", "", "pct_change_vs_fixed"])
        m_ok = np.isfinite(vals)
        ax.bar(xg[m_ok] + offs, np.array(vals)[m_ok], width=bw * 0.92, color=col, alpha=0.90, label=lbl, yerr=[np.array(elo)[m_ok], np.array(ehi)[m_ok]], error_kw=dict(lw=0.65, capsize=1.4, ecolor="#1E293B"))
    ax.set_xticks(xg); ax.set_xticklabels([g[0] for g in groups], fontsize=5.3)
    ax.set_ylim(-68, 118); ax.set_ylabel("Full-demand excess delay vs fixed (%)")
    ax.set_title("Exact movement-level pressure vs upstream metering (360-s full closure, 95% boot. CI)", pad=5)
    ax.legend(loc="upper left", ncol=3, frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=4.4)

    # 4c: CLEAN SLC 0%-bypass comparison (OLD broken aggregated controller REMOVED per R20!)
    ax = fig.add_subplot(gs[2, 0])
    panel_tag(ax, "c", dx=-0.12, dy=1.12)
    slc_dir_items = [
        ("Varaiya_uninf", "Varaiya exact (uninf.)", t2a["slc_700e_sb_osm"]["main_b0"]["policies"]["Varaiya_2013_MP_Exact"]["pos_excess_vehh"], "#EF4444"),
        ("Gregoire_uninf", "Grégoire exact (uninf.)", t2a["slc_700e_sb_osm"]["main_b0"]["policies"]["Gregoire_2015_CA_BP_Exact"]["pos_excess_vehh"], "#F59E0B"),
        ("Varaiya_dir_inc", "Varaiya exact dir. (inc.)", t2a["slc_700e_sb_osm"]["dir_b0"]["policies"]["Varaiya_2013_MP_IncAware_Exact_Dir"]["pos_excess_vehh"], "#991B1B"),
        ("Gregoire_dir_inc", "Grégoire exact dir. (inc.)", t2a["slc_700e_sb_osm"]["dir_b0"]["policies"]["Gregoire_2015_CA_BP_IncAware_Exact_Dir"]["pos_excess_vehh"], "#B45309"),
        ("SAWH_dir_frozen", "Soft hold dir. (frozen)", st["v10_r2"]["v10_2b_matched_policy_ppv"]["b0_0pct"]["SA_WH_Dir__frozen"]["tp_d360_vs_base_vehh"], C_BLUE),
        ("SAWH_dir_cal", "Soft hold dir. (dev.-cal.)", st["v10_r2"]["v10_2b_matched_policy_ppv"]["b0_0pct"]["SA_WH_Dir__devcal"]["tp_d360_vs_base_vehh"], C_NAVY),
        ("FixedHold_b0", "Fixed hold (0% byp.)", st["v10_r2"]["v10_2b_matched_policy_ppv"]["b0_0pct"]["Upstream_FixedHold__frozen"]["tp_d360_vs_base_vehh"], C_TEAL),
    ]
    y4 = np.arange(len(slc_dir_items))
    ax.axvline(0, color=C_SLATE, lw=0.8, ls="--")
    for yi, (sk, lb, px, col) in enumerate(slc_dir_items):
        v, ci = px["pct_change_of_mean"], px["pct_change_pct_boot_95ci"]
        ax.barh([yi], [v], height=0.56, color=col, alpha=0.88, xerr=[[v - ci[0]], [ci[1] - v]], error_kw=dict(lw=0.75, capsize=1.8, ecolor="#1E293B"))
        ax.text(ci[1] + 2.5 if v >= 0 else ci[0] - 2.5, yi, f"{v:+.1f}%", va="center", ha="left" if v >= 0 else "right", fontsize=4.4, fontweight="bold", color=col)
        reg_series(fn, "4c", sk)
        rows.append(["4c", sk, lb, round(v, 2), round(ci[0], 2), round(ci[1], 2), "", "", "pct_change_vs_fixed"])
    ax.set_yticks(y4); ax.set_yticklabels([x[1] for x in slc_dir_items], fontsize=4.7)
    ax.invert_yaxis(); ax.set_xlim(-78, 128)
    ax.set_xlabel("Full-demand excess delay vs fixed (%)")
    ax.set_title("SLC 0%-bypass exact benchmarks & dir. phasing (≤86 s)", pad=5)

    # 4d: Movement-class equity with BOTH marginal AND simultaneous max-|t| 95% CIs (R17!)
    ax = fig.add_subplot(gs[2, 1])
    panel_tag(ax, "d", dx=-0.16, dy=1.12)
    sg_map = [
        ("main_affected", "Main affected"),
        ("main_opposing", "Main opposing"),
        ("crit_cross", "Critical cross"),
        ("upstream_cross", "Upstream cross"),
        ("downstream_cross", "Downstream cross"),
        ("bypass_diverted", "Bypass diverted"),
    ]
    sim_all = b1.get("slc_simultaneous_movement_class_stats", {})
    s_b0 = sim_all.get("b0_SA_WH_Dir_Causal__Delayed_ACI_Ref_1", {}).get("classes", {})
    s_b20 = sim_all.get("b20_SA_WH_Dir_Causal__Always_Meter", {}).get("classes", {})
    ys = np.arange(len(sg_map))
    ax.axvline(0, color=C_SLATE, lw=0.8, ls="--")
    reg_series(fn, "4d", "b0_dir_aci_200_sim"); reg_series(fn, "4d", "b20_dir_always_200_sim")
    for yi, (k, lb) in enumerate(sg_map):
        if k in s_b0:
            cd = s_b0[k]
            dm_v = float(cd["pct_mean"])
            m_lo, m_hi = [float(x) for x in cd["marginal_ci95_pct"]]
            sim_lo, sim_hi = [float(x) for x in cd["simultaneous_max_t_ci95_pct"]]
            ax.plot([sim_lo, sim_hi], [yi - 0.17, yi - 0.17], color=C_NAVY, lw=0.8, alpha=0.85)
            ax.plot([m_lo, m_hi], [yi - 0.17, yi - 0.17], color=C_NAVY, lw=2.4, alpha=0.92)
            ax.scatter([dm_v], [yi - 0.17], s=18, color=C_NAVY, zorder=5, label="0% byp. Dir. ACI {1}" if yi == 0 else None)
            rows.append(["4d", "b0_dir_aci_200_sim", k, round(dm_v, 2), round(m_lo, 2), round(m_hi, 2), round(sim_lo, 2), round(sim_hi, 2), f"pct_pHolm={cd['wilcoxon_p_holm']:.4g}"])
        if k in s_b20:
            cd = s_b20[k]
            dm_v = float(cd["pct_mean"])
            m_lo, m_hi = [float(x) for x in cd["marginal_ci95_pct"]]
            sim_lo, sim_hi = [float(x) for x in cd["simultaneous_max_t_ci95_pct"]]
            ax.plot([sim_lo, sim_hi], [yi + 0.17, yi + 0.17], color=C_TEAL, lw=0.8, alpha=0.85)
            ax.plot([m_lo, m_hi], [yi + 0.17, yi + 0.17], color=C_TEAL, lw=2.4, alpha=0.92)
            ax.scatter([dm_v], [yi + 0.17], s=18, marker="D", color=C_TEAL, zorder=5, label="20% byp. Dir. Always" if yi == 0 else None)
            rows.append(["4d", "b20_dir_always_200_sim", k, round(dm_v, 2), round(m_lo, 2), round(m_hi, 2), round(sim_lo, 2), round(sim_hi, 2), f"pct_pHolm={cd['wilcoxon_p_holm']:.4g}"])
    ax.set_yticks(ys); ax.set_yticklabels([lb for _, lb in sg_map], fontsize=4.9)
    ax.invert_yaxis(); ax.set_xlim(-62, 22)
    ax.set_xlabel("Subgroup delay change vs fixed (%, N=200)")
    ax.set_title("Movement equity (thick: marg., thin: sim. max-|t| CI)", fontsize=6.2, pad=5)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92, edgecolor=C_LGRAY, fontsize=4.1)

    save_fig(fig, "Fig4")
    save_csv(fn, ["panel", "series", "item_id", "point_estimate", "ci95_low", "ci95_high", "sim_ci95_low", "sim_ci95_high", "unit_or_p"], rows)


# ======================================================================================
# FIGURE 5: Unified Physical Endpoint, IPW Frontier, Live Two-Sided Mondrian & BCN 2x2!
# ======================================================================================
def build_fig5() -> None:
    fn = "Source_Data_Fig5.csv"
    st = load_json(EV10 / "v10_master_statistics.json")
    ipw = load_json(EV10 / "v10_1_slc_holdout_probing_ipw_summary.json")
    b1 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")
    c2 = load_json(EV11 / "v11_c2_bcn_single_factor_demand.json")
    c1 = load_json(EV11 / "v11_c1_unified_endpoint_and_live_mondrian.json")
    p1 = c1["part1_phys_collect_summary"]["cities"]
    p2 = c1["part2_live_continuous_shifts"]["strata"]

    fig = plt.figure(figsize=(7.25, 7.65))
    gs = GridSpec(3, 2, figure=fig, height_ratios=[1.02, 1.05, 1.04], width_ratios=[1.02, 1.08], wspace=0.33, hspace=0.52)
    rows: list[list] = []

    # 5a: Unified physical endpoint & 4 sensing tiers AUROC (SLC & BCN; Paris 100% degenerate noted! R01/R27)
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.14, dy=1.11)
    tiers = [
        ("point_loop_only_no_nblk", "6-m loops\nonly"),
        ("point_loop_plus_nblk", "6-m loops\n+ lanes"),
        ("full_link_no_nblk", "Full-link\nonly"),
        ("full_link_plus_nblk", "Full-link\n+ lanes"),
    ]
    xt = np.arange(len(tiers))
    series_5a = [
        ("slc_y_phys_25m", "slc_700e_sb_osm", "y_phys_25m", "SLC contact ≤25 m (72.5%)", C_BLUE, "o-"),
        ("slc_y_phys_sust5s", "slc_700e_sb_osm", "y_phys_25m_sust5s", "SLC sustained 5-s (36.3%)", C_NAVY, "s-"),
        ("slc_y_recv_50", "slc_700e_sb_osm", "y_recv_50", "SLC entry occ ≥50% (16.3%)", C_TEAL, "D-"),
        ("bcn_y_recv_50", "barcelona_imd_1875", "y_recv_50", "BCN entry occ ≥50% (92.5%)", C_AMBER, "^--"),
    ]
    for sk, ck, ek, lbl, col, fmt in series_5a:
        vals = [p1[ck]["sensing_tier_comparison"][ek][t]["test_auroc"] for t, _ in tiers]
        ax.plot(xt, vals, fmt, color=col, lw=1.45, ms=3.8, label=lbl)
        reg_series(fn, "5a", sk)
        for (tk, _), v in zip(tiers, vals):
            ece = p1[ck]["sensing_tier_comparison"][ek][tk].get("test_ece", "")
            rows.append(["5a", sk, tk, v, ece, p1[ck]["prevalence_physical_endpoints"][ek]["test_all"], "", "auroc"])
    ax.text(0.03, 0.04, "Paris ≤25 m: 100% pos. (240/240)\nBCN ≤25 m: 98.8% pos. (99.6% = ρ≥0.65)", transform=ax.transAxes, fontsize=3.8, color=C_SLATE, bbox=dict(boxstyle="round,pad=0.13", fc="white", ec=C_LGRAY, alpha=0.92))
    ax.set_xticks(xt); ax.set_xticklabels([lb for _, lb in tiers], fontsize=4.9)
    ax.set_ylim(0.43, 0.90); ax.set_ylabel("60-s causal test AUROC")
    ax.set_title("Physical endpoint & sensing-tier comparison (n=720)", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=3.7)

    # 5b: Static counterfactual replay IPW probing frontier (explicit 5-95th MC band! R05)
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.12, dy=1.11)
    ipw_f = ipw["frontier"]["ipw_unbiased"]
    unw_f = ipw["frontier"]["unweighted_probe"]
    qs = [100 * r["q_probe"] for r in ipw_f]
    i_m = [100 * r["metrics"]["neg_coverage"]["mean"] for r in ipw_f]
    i_lo = [100 * r["metrics"]["neg_coverage"]["p05"] for r in ipw_f]
    i_hi = [100 * r["metrics"]["neg_coverage"]["p95"] for r in ipw_f]
    u_m = [100 * r["metrics"]["neg_coverage"]["mean"] for r in unw_f]
    ax.axhline(90.0, color=C_SLATE, lw=0.85, ls="--", label="Target negative cov. (90%)")
    ax.fill_between(qs, i_lo, i_hi, color=C_TEAL, alpha=0.20, label="IPW 5–95th MC band (1,000 runs)")
    ax.plot(qs, i_m, "o-", color=C_TEAL, lw=1.6, ms=3.6, label="Horvitz–Thompson IPW (w=1/q)")
    ax.plot(qs, u_m, "s--", color=C_CORAL, lw=1.35, ms=3.2, label="Unweighted probing (w=1)")
    ax.axvline(15.0, color=C_NAVY, lw=0.85, ls=":")
    ax.annotate("q=15%: alert 22.2%\nactual act 18.8%\nneg cov 90.0%", xy=(15.0, 90.0), xytext=(28.0, 86.2), fontsize=3.9, fontweight="bold", color=C_NAVY, bbox=dict(boxstyle="round,pad=0.14", fc="white", ec=C_LGRAY, alpha=0.93), arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.7))
    ax.set_xlim(-1, max(qs) + 1); ax.set_ylim(77, 98.5)
    ax.set_xlabel("Holdout probe probability q on {1} alerts (%)")
    ax.set_ylabel("Empirical negative coverage (%)")
    ax.set_title("Static replay probing frontier (fixed SLC 200 events)", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.0)
    reg_series(fn, "5b", "ipw_unbiased_mc1000"); reg_series(fn, "5b", "unweighted_probe_mc1000")
    for ri, ru in zip(ipw_f, unw_f):
        mi, mu_d = ri["metrics"], ru["metrics"]
        rows.append(["5b", "ipw_unbiased_mc1000", f"q={int(round(100*ri['q_probe']))}pct", round(100 * mi["neg_coverage"]["mean"], 2), round(100 * mi["neg_coverage"]["p05"], 2), round(100 * mi["neg_coverage"]["p95"], 2), round(100 * mi["frac_single_1"]["mean"], 2), "pct_neg_cov_mc_band"])
        rows.append(["5b", "unweighted_probe_mc1000", f"q={int(round(100*ru['q_probe']))}pct", round(100 * mu_d["neg_coverage"]["mean"], 2), round(100 * mu_d["neg_coverage"]["p05"], 2), round(100 * mu_d["neg_coverage"]["p95"], 2), round(100 * mu_d["frac_single_1"]["mean"], 2), "pct_neg_cov_mc_band"])

    # 5c: NEW Live Continuous Two-Sided Full Mondrian ACI Shifts (1,152 shifts / 5,760 overlapping blockages! R04)
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.14, dy=1.11)
    st_order = [
        ("slc_b0", "SLC\n0% byp"),
        ("slc_b20", "SLC\n20% byp"),
        ("bcn1875_b0", "BCN-1875\n0% byp"),
        ("paris_b0", "Paris\n0% byp"),
    ]
    arm_show = [
        ("Always_Meter", "Always meter", C_GRAY),
        ("PriorCal_Prob", "Prior-cal. prob.", C_AMBER),
        ("FullMondrian_Censored", "2-sided ACI (cens.)", C_CORAL),
        ("FullMondrian_IPW_Probe15", "2-sided ACI + IPW 15%", C_TEAL),
        ("Oracle_TrueLabel", "Label oracle", C_NAVY),
    ]
    xs = np.arange(len(st_order)); bw = 0.15
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for ai, (ak, albl, acol) in enumerate(arm_show):
        off = (ai - 2.0) * bw
        vs, elo, ehi = [], [], []
        reg_series(fn, "5c", ak)
        for sk, slbl in st_order:
            sd = p2[sk]["arms"][ak]["shift_all_48"]
            v, ci = sd["pct_mean"], sd["pct_ci95"]
            vs.append(v); elo.append(v - ci[0]); ehi.append(ci[1] - v)
            nc = p2[sk]["arms"][ak]["conformal_set_metrics_vs_base_y"]["neg_cov_all"]
            rows.append(["5c", ak, sk, v, ci[0], ci[1], p2[sk]["arms"][ak]["actual_action_rate"], f"pct_shift_negCov={nc}"])
        ax.bar(xs + off, vs, width=bw * 0.90, color=acol, alpha=0.90, label=albl, yerr=[elo, ehi], error_kw=dict(lw=0.6, capsize=1.2, ecolor="#0F172A"))
    ax.set_xticks(xs); ax.set_xticklabels([lb for _, lb in st_order], fontsize=5.1)
    ax.set_ylabel("Shift delay change vs fixed (%)")
    ax.set_title("Live 2-sided Mondrian shifts (1,152 runs, overlapping)", pad=5)
    ax.legend(loc="lower left", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.7)

    # 5d: SLC 200-incident 2x2 factorial (incl. Gregoire Exact + separate PriorCal vs PostHoc! R20/R26)
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.11)
    f200 = st["v10_r3_same_clock_bridge"]["factorial_2x2_single_incident_200"]
    ba_slc = b1["slc_trigger_conditional_BA_decomp"]
    cells_d = [
        ("b0_SA_WH_Dir_Causal", "SLC 0%\nDir. soft"),
        ("b0_FixedHold_Causal", "SLC 0%\nFixed hold"),
        ("b20_SA_WH_Dir_Causal", "SLC 20%\nDir. soft"),
        ("b20_FixedHold_Causal", "SLC 20%\nFixed hold"),
    ]
    t_bars = [
        ("Always_Meter", "Always meter", C_GRAY, "ba"),
        ("PriorCal_Prob_p_gt_q90", "Prior-cal. prob.", C_AMBER, "ba"),
        ("Delayed_ACI_Ref_1", "Ref. ACI {1}", C_TEAL, "ba"),
        ("PostHoc_EqualRate_Prob", "Equal-rate (post-hoc)", C_PURPLE, "ba"),
        ("Gregoire_Exact", "Grégoire exact", C_CORAL, "f200"),
    ]
    xd = np.arange(len(cells_d)); bwd = 0.15
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for ti, (tk, tlbl, tcol, src) in enumerate(t_bars):
        off = (ti - 2.0) * bwd
        vs, elo, ehi = [], [], []
        reg_series(fn, "5d", tk)
        for ck, clbl in cells_d:
            if src == "ba":
                tr_m = {x["trigger"]: x for x in ba_slc[ck]["triggers"]}[tk]
                v, ci = tr_m["per_event_pct"], tr_m["per_event_pct_ci95"]
            else:
                # Reference exact movement-level Gregoire on the same 200 incidents (matched bypass)
                mp200 = st["v10_r3_same_clock_bridge"]["movement_mp_200"]
                gk = "b0_Gregoire_Exact" if ck.startswith("b0_") else "b20_Gregoire_Exact"
                gd = mp200[gk]["all_200_vs_base"]
                v, ci = float(gd["pct_change_of_mean"]), [float(x) for x in gd["pct_change_pct_boot_95ci"]]
            vs.append(v); elo.append(v - ci[0]); ehi.append(ci[1] - v)
            rows.append(["5d", tk, ck, v, ci[0], ci[1], "", "pct_change_vs_fixed"])
        ax.bar(xd + off, vs, width=bwd * 0.90, color=tcol, alpha=0.90, label=tlbl, yerr=[elo, ehi], error_kw=dict(lw=0.6, capsize=1.2, ecolor="#0F172A"))
    ax.set_xticks(xd); ax.set_xticklabels([lb for _, lb in cells_d], fontsize=5.0)
    ax.set_ylabel("Per-event delay change vs fixed (%)")
    ax.set_title("SLC 200-blockage counterfactual replay (prior vs post-hoc)", pad=5)
    ax.legend(loc="lower left", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.7)

    # 5e: NEW Controlled Single-Factor Barcelona 2x2 Demand x Protocol Decomposition (800 runs! R08)
    ax = fig.add_subplot(gs[2, 0])
    panel_tag(ax, "e", dx=-0.14, dy=1.11)
    bcn_cells = [
        ("d1350_P_old_b0", "1,350\nOld proto."),
        ("d1875_P_old_b0", "1,875\nOld proto."),
        ("d1350_P_new_b0", "1,350\nNew proto."),
        ("d1875_P_new_b0", "1,875\nNew proto."),
    ]
    c2_arms = [
        ("NoHold", "No-hold", C_BLUE),
        ("FixedHold", "Fixed hold", C_AMBER),
        ("SA_WH", "Soft hold", C_TEAL),
        ("Gregoire_Exact", "Grégoire exact", C_CORAL),
    ]
    xe = np.arange(len(bcn_cells)); bwe = 0.18
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for ai, (ak, albl, acol) in enumerate(c2_arms):
        off = (ai - 1.5) * bwe
        vs, elo, ehi = [], [], []
        reg_series(fn, "5e", ak)
        for ck, clbl in bcn_cells:
            ad = c2["cells"][ck]["arms"][ak]
            v, ci = ad["pct_mean"], ad["pct_ci95"]
            vs.append(v); elo.append(v - ci[0]); ehi.append(ci[1] - v)
            rows.append(["5e", ak, ck, v, ci[0], ci[1], ad["safety_cap_exits"], "pct_change_0pct_byp"])
        ax.bar(xe + off, vs, width=bwe * 0.90, color=acol, alpha=0.90, label=albl, yerr=[elo, ehi], error_kw=dict(lw=0.6, capsize=1.3, ecolor="#0F172A"))
    ax.set_xticks(xe); ax.set_xticklabels([lb for _, lb in bcn_cells], fontsize=4.9)
    ax.set_ylabel("Delay change vs fixed (%, 0% byp.)")
    ax.set_title("Barcelona single-factor demand × protocol (n=800)", pad=5)
    ax.legend(loc="upper right", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.9)

    # 5f: Barcelona heterogeneous 2L / 3L / 4L blocked-lane stratification (NO cross-city line! R12/R28)
    ax = fig.add_subplot(gs[2, 1])
    panel_tag(ax, "f", dx=-0.12, dy=1.11)
    bl = b1["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b0_0pct"]
    lanes_ord = [("2L_of_4", "2 of 4 lanes\n(n=18)"), ("3L_of_4", "3 of 4 lanes\n(n=41)"), ("4L_of_4", "4 of 4 lanes\n(n=41)")]
    l_arms = [
        ("NoHold_Causal", "No-hold", C_BLUE),
        ("FixedHold_Causal", "Fixed hold", C_AMBER),
        ("SA_WH_Causal", "Soft hold", C_TEAL),
        ("Varaiya_Exact", "Varaiya exact", "#EF4444"),
        ("Gregoire_Exact", "Grégoire exact", C_NAVY),
    ]
    xf = np.arange(len(lanes_ord)); bwf = 0.15
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for ai, (ak, albl, acol) in enumerate(l_arms):
        off = (ai - 2.0) * bwf
        vs, elo, ehi = [], [], []
        reg_series(fn, "5f", ak)
        for lk, llbl in lanes_ord:
            ad = bl[lk]["policies"][ak]
            v, ci = ad["pct_mean"], ad["pct_ci95"]
            vs.append(v); elo.append(v - ci[0]); ehi.append(ci[1] - v)
            rows.append(["5f", ak, f"b0_{lk}", v, ci[0], ci[1], ad["win_rate_lt_base"], "pct_change_vs_fixed"])
        ax.bar(xf + off, vs, width=bwf * 0.90, color=acol, alpha=0.90, label=albl, yerr=[elo, ehi], error_kw=dict(lw=0.6, capsize=1.2, ecolor="#0F172A"))
    ax.set_xticks(xf); ax.set_xticklabels([lb for _, lb in lanes_ord], fontsize=5.1)
    ax.set_ylabel("Delay change vs fixed (%, 0% byp.)")
    ax.set_title("Barcelona core-IMD by blocked-lane count (N=100)", pad=5)
    ax.legend(loc="upper right", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.8)

    # Also export ALL 200 raw SLC single-incident records for 100% un-subsampled reproducibility
    reg_series(fn, "5d_raw200", "slc_single_incident_200")
    for ir in st["v10_r3_same_clock_bridge"]["per_incident_200_compact"]:
        rows.append(["5d_raw200", "slc_single_incident_200", f"inc_{ir['inc_id']}_{ir['regime']}_y{ir['y_true_065']}", ir["b0_base_vehh"], ir["b0_sd_causal_vehh"], ir["b20_base_vehh"], ir["b20_sd_causal_vehh"], f"p_lr={ir['p_lr']}"])

    save_fig(fig, "Fig5")
    save_csv(fn, ["panel", "series", "item_id", "primary_value", "aux_1", "aux_2", "aux_3", "unit_or_note"], rows)


# ======================================================================================
# FIGURE 6: 40-City Global OSM Spacing (Directed L_sig_thru + Exact Boeing WCC vs Path40, R14)
# ======================================================================================
def build_fig6() -> None:
    fn = "Source_Data_Fig6.csv"
    om10 = load_json(EV10 / "v10_r1_40city_boeing_morphology.json")
    om11 = load_json(EV11 / "v11_c3_40city_topology_audit.json")
    land = gpd.read_file(LAND_GEOJSON)
    cities = om10["cities"]
    by_id = {c["city_id"]: c for c in cities}
    by_name11 = {c["name"]: c for c in om11["cities"]}

    fig = plt.figure(figsize=(7.25, 5.75))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.10, 1.24], width_ratios=[1.22, 0.96], wspace=0.36, hspace=0.36)
    rows: list[list] = []
    bcol = {"Band_I_lt_140m": C_CORAL, "Band_II_140_260m": C_AMBER, "Band_III_ge_260m": C_TEAL, "Insufficient": C_GRAY}

    # 6a: World map (descriptive spacing bins, NO "overpasses" label! R14)
    ax = fig.add_subplot(gs[0, :])
    panel_tag(ax, "a", dx=-0.065, dy=1.08)
    ax.set_facecolor("#F8FAFC")
    land.plot(ax=ax, color="#E2E8F0", edgecolor="#CBD5E1", linewidth=0.45, zorder=1)
    reg_series(fn, "6a", "global_40_cities")
    for c in cities:
        maj = c["major_arterial_crossings"]
        all_c = c["all_arterial_crossings"]
        sig_c = c["mapped_signal_spacing"]
        c11 = by_name11[c["name"]]
        col = bcol[maj["dominant_band"]]
        sz = np.clip(22.0 + 0.13 * min(maj["median_L_m"], 600.0), 26.0, 102.0)
        if c["sumo_anchor"]:
            ax.scatter(c["lon"], c["lat"], s=sz + 50, facecolor="none", edgecolor=C_NAVY, linewidth=1.6, zorder=4)
            ax.scatter(c["lon"], c["lat"], s=sz, color=col, edgecolor="white", linewidth=0.7, zorder=5)
        else:
            ax.scatter(c["lon"], c["lat"], s=sz, color=col, alpha=0.90, edgecolor="white", linewidth=0.55, zorder=3)
        rows.append([
            "6a", "global_40_cities", c["name"], c["region"], c["lat"], c["lon"],
            all_c["median_L_m"], sig_c["median_L_m"] if sig_c["median_L_m"] is not None else "NA",
            c11["sig_thru_median_L_m"], maj["median_L_m"],
            c11["n_extra_components_path40"], c11["n_extra_components_induced_wcc"],
            c11["unique_clipped_segments"], "meters_and_count",
        ])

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
        ax.annotate(lbl, xy=(c["lon"], c["lat"]), xytext=(dx, dy), textcoords="offset points", fontsize=4.5 if is_anc else 4.0, fontweight="bold" if is_anc else "normal", color=C_NAVY if is_anc else "#1E293B", arrowprops=dict(arrowstyle="-", color=C_NAVY if is_anc else "#94A3B8", lw=0.6 if is_anc else 0.42, shrinkA=0, shrinkB=2.4), zorder=6)

    legs = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_CORAL, markeredgecolor="white", ms=4.8, label="<140 m (2/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_AMBER, markeredgecolor="white", ms=4.8, label="140–260 m (18/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_TEAL, markeredgecolor="white", ms=4.8, label="≥260 m (20/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="white", markeredgecolor=C_NAVY, markeredgewidth=1.4, ms=5.4, label="Simulated anchor (*)"),
    ]
    ax.legend(handles=legs, loc="lower left", frameon=True, facecolor="white", framealpha=0.95, edgecolor=C_LGRAY, fontsize=4.1, ncol=2)
    gt = om11["global_totals"]
    ax.set_xlim(-136, 180); ax.set_ylim(-55, 67)
    ax.set_xticks([-120, -60, 0, 60, 120]); ax.set_xticklabels(["120°W", "60°W", "0°", "60°E", "120°E"], fontsize=5.1)
    ax.set_yticks([-30, 0, 30, 60]); ax.set_yticklabels(["30°S", "0°", "30°N", "60°N"], fontsize=5.1)
    ax.set_title(f"40-city OSM arterial spacing (4×4 km clipped, {gt['unique_clipped_arterial_segments']:,} unique clipped segments)", pad=5)

    # 6b: Quad-scale dumbbell adding directed straight-through L_sig_thru (11,758 blocks, 40/40 cities!)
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
    reg_series(fn, "6b", "quad_scale_dumbbell")
    for yi, c in enumerate(picked):
        c11 = by_name11[c["name"]]
        la = c["all_arterial_crossings"]["median_L_m"]
        ls_u = c["mapped_signal_spacing"]["median_L_m"]
        ls_t = c11["sig_thru_median_L_m"]
        lm = c["major_arterial_crossings"]["median_L_m"]
        lo_x = min(v for v in (la, ls_u, ls_t, lm) if v is not None)
        hi_x = max(v for v in (la, ls_u, ls_t, lm) if v is not None)
        ax.plot([lo_x, hi_x], [yi, yi], color=C_SLATE, lw=1.1 if c["sumo_anchor"] else 0.75, alpha=0.65, zorder=2)
        ax.scatter([la], [yi], s=14, facecolor="white", edgecolor=C_SLATE, linewidth=0.8, zorder=3, label="$L_{\\mathrm{all}}$" if yi == 0 else None)
        if ls_u is not None:
            ax.scatter([ls_u], [yi], s=13, marker="^", facecolor="white", edgecolor=C_BLUE, linewidth=0.7, zorder=3.3, label="$L_{\\mathrm{sig}}$ (unbranched)" if yi == 0 else None)
        if ls_t is not None:
            ax.scatter([ls_t], [yi], s=16, marker="^", facecolor=C_BLUE, edgecolor="white", linewidth=0.3, zorder=3.6, label="$L_{\\mathrm{sig,thru}}$ (directed)" if yi == 0 else None)
        ax.scatter([lm], [yi], s=21 if c["sumo_anchor"] else 16, marker="D", color=bcol[c["major_arterial_crossings"]["dominant_band"]], edgecolor=C_NAVY if c["sumo_anchor"] else "white", linewidth=0.7 if c["sumo_anchor"] else 0.3, zorder=4, label="$L_{\\mathrm{major}}$" if yi == 0 else None)
        rows.append(["6b", "quad_scale_dumbbell", c["name"], c["region"], c["lat"], c["lon"], la, ls_u if ls_u is not None else "NA", ls_t, lm, c11["sig_thru_n_blocks"], c["all_arterial_crossings"]["n_blocks"], c["major_arterial_crossings"]["n_blocks"], "meters"])
    ax.set_yticks(ys); ax.set_yticklabels([f"{c['name']}*" if c["sumo_anchor"] else c["name"] for c in picked], fontsize=4.8)
    for tl, c in zip(ax.get_yticklabels(), picked):
        if c["sumo_anchor"]:
            tl.set_fontweight("bold"); tl.set_color(C_NAVY)
    ax.set_xlim(45, 780); ax.set_ylim(-0.7, len(picked) + 0.6)
    ax.set_xlabel("Median arterial spacing (m; excl. JHB 1,022 m)")
    ax.set_title("Sensitivity to crossing & signal-chain definitions", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=3.9)

    # 6c: Regional descriptive spacing shares + consolidation component note (911 path-40 vs 5,941 induced WCC)
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "c", dx=-0.18, dy=1.08)
    reg_order = ["Europe", "Oceania", "North America", "Latin America", "Asia", "Africa"]
    rs = om10["regional_summary"]
    yr = np.arange(len(reg_order)); h_r = 0.25
    reg_series(fn, "6c", "regional_all_eq"); reg_series(fn, "6c", "regional_sig_thru_eq"); reg_series(fn, "6c", "regional_major_eq")
    for i, reg in enumerate(reg_order):
        rv = rs[reg]
        rc11 = [c for c in om11["cities"] if c["region"] == reg]
        nr = max(len(rc11), 1)
        def _med_sh(field: str) -> dict[str, float]:
            vals_f = [c[field] for c in rc11 if c.get(field) is not None]
            nf = max(len(vals_f), 1)
            return {
                "lt_140m": sum(1 for x in vals_f if x < 140.0) / nf,
                "140_to_260m": sum(1 for x in vals_f if 140.0 <= x < 260.0) / nf,
                "ge_260m": sum(1 for x in vals_f if x >= 260.0) / nf,
            }
        for off, sh_d, alpha_v, hatch_v, sk in (
            (-h_r, _med_sh("L_all_med_m"), 0.46, None, "regional_all_eq"),
            (0.0, _med_sh("sig_thru_median_L_m"), 0.78, "///", "regional_sig_thru_eq"),
            (h_r, _med_sh("L_major_med_m"), 0.94, None, "regional_major_eq"),
        ):
            p1s, p2s, p3s = 100 * sh_d["lt_140m"], 100 * sh_d["140_to_260m"], 100 * sh_d["ge_260m"]
            ax.barh([i + off], [p1s], height=h_r * 0.90, color=C_CORAL, alpha=alpha_v, hatch=hatch_v, edgecolor="white", lw=0.3)
            ax.barh([i + off], [p2s], left=[p1s], height=h_r * 0.90, color=C_AMBER, alpha=alpha_v, hatch=hatch_v, edgecolor="white", lw=0.3)
            ax.barh([i + off], [p3s], left=[p1s + p2s], height=h_r * 0.90, color=C_TEAL, alpha=alpha_v, hatch=hatch_v, edgecolor="white", lw=0.3)
            rows.append(["6c", sk, reg, reg, "", "", round(p1s, 2), round(p2s, 2), round(p3s, 2), rv["n_cities"], "", "", "", "percent_city_share"])
    ax.set_yticks(yr); ax.set_yticklabels([f"{r}\n(n={rs[r]['n_cities']})" for r in reg_order], fontsize=4.8)
    ax.invert_yaxis(); ax.set_xlim(0, 100)
    ax.set_xlabel("City share in descriptive spacing bins (%)")
    ax.set_title("Regional shares: $L_{\\mathrm{all}}$ (top), $L_{\\mathrm{sig,thru}}$ (mid), $L_{\\mathrm{maj}}$ (bot.)", fontsize=5.8, pad=5)
    p_leg = [
        Patch(fc=C_CORAL, label="<140 m"),
        Patch(fc=C_AMBER, label="140–260 m"),
        Patch(fc=C_TEAL, label="≥260 m"),
        Patch(fc="#94A3B8", alpha=0.46, label="$L_{\\mathrm{all}}$"),
        Patch(fc="#94A3B8", hatch="///", ec="white", label="$L_{\\mathrm{sig,thru}}$"),
        Patch(fc="#94A3B8", alpha=0.94, label="$L_{\\mathrm{major}}$"),
    ]
    ax.legend(handles=p_leg, loc="lower center", bbox_to_anchor=(0.5, -0.34), ncol=3, frameon=False, fontsize=4.0)
    ax.text(0.5, -0.42, f"Extra split components: {gt['extra_components_path40_adapted']:,} (40-m path) vs {gt['extra_components_boeing_induced_wcc']:,} (induced WCC)", transform=ax.transAxes, ha="center", fontsize=3.8, color=C_GRAY)

    save_fig(fig, "Fig6")
    save_csv(fn, ["panel", "series", "name", "region", "lat_deg", "lon_deg", "L_all_or_lt140", "L_sig_unbr_or_140_260", "L_sig_thru_or_ge260", "L_major_or_ncities", "splits_path40_or_nsig", "splits_induced_wcc", "unique_clipped_segs", "unit"], rows)


def write_dictionary_and_manifest() -> None:
    dict_rows = [
        ["Source_Data_Fig1.csv", "panel, series", "Panel (`1a`, `1b_trace`, `1b_cycles`, `1b_bounds`, `1c`, `1d`) & plotted series key matching `plotted_series_manifest.json`", "categorical"],
        ["Source_Data_Fig1.csv", "x_or_dev_value..aux_metric_3", "Two-front lines (`1a`), Peachtree 0.5-s trace & all 148 lane-cycles + provable mixed-assignment union bounds (`1b`), UDOT arrivals & clustered 2L contrasts (`1c`), 5-model matched-inflow RMSE & Pearson r (`1d`)", "see `unit`"],
        ["Source_Data_Fig2.csv", "panel, series", "Panel (`2a`, `2b`, `2c`) & plotted series key", "categorical"],
        ["Source_Data_Fig2.csv", "incident_rate_or_phi..note_or_p_value", "California 5-month 2D phase grid (`2a`), monthly wedge excess (`2b`), cross-city matched contrasts incl. Paris narrow-shadow reversal -8.72 pp (`2c`)", "% or ratio"],
        ["Source_Data_Fig3.csv", "panel, series", "Panel (`3a_ngsim`, `3a_udot`, `3b`, `3c`, `3d_ca`, `3d_slc_ba`) & plotted series key", "categorical"],
        ["Source_Data_Fig3.csv", "metric_1..metric_4", "6-m loop washout FNR & occupancy FPR (`3a_ngsim`), UDOT matched-inflow r (`3a_udot`), CA 6-rung sharp AUROC bounds (`3b`), CA 2024-11 daily trace (`3c`), CA-only PPV frontier (`3d_ca`), same-corridor SLC exact B_A vs naive pool average (`3d_slc_ba`)", "see `unit`"],
        ["Source_Data_Fig4.csv", "panel, series", "Panel (`4a`, `4b`, `4c`, `4d`) & plotted series key", "categorical"],
        ["Source_Data_Fig4.csv", "point_estimate..sim_ci95_high", "OSM peak edge occupancy (`4a`), 3-city exact movement-level pressure vs wave-hold (`4b`), clean SLC 0%-bypass exact benchmarks & dir. phasing (`4c`), SLC 6-class marginal + simultaneous max-|t| 95% CIs + Holm P (`4d`)", "see `unit_or_p`"],
        ["Source_Data_Fig5.csv", "panel, series", "Panel (`5a`, `5b`, `5c`, `5d`, `5e`, `5f`, `5d_raw200`) & plotted series key", "categorical"],
        ["Source_Data_Fig5.csv", "primary_value..aux_3", "Unified physical endpoint & 4 sensing tiers AUROC (`5a`), 1,000-MC static IPW vs unweighted probing frontier with 5-95th MC band (`5b`), 1,152 live continuous two-sided Mondrian shifts (`5c`), SLC 200-blockage replay incl. Gregoire (`5d` + `5d_raw200`), 800-run Barcelona single-factor demand x protocol factorial (`5e`), Barcelona 2L/3L/4L lane stratification (`5f`)", "see `unit_or_note`"],
        ["Source_Data_Fig6.csv", "panel, series", "Panel (`6a`, `6b`, `6c`) & plotted series key", "categorical"],
        ["Source_Data_Fig6.csv", "L_all_or_lt140..unique_clipped_segs", "All 40 cities L_all, L_sig (unbranched), L_sig_thru (directed straight-through), L_major, path-40 vs Boeing induced-WCC extra disconnected components, and unique clipped segments (`6a`/`6b`), plus regional descriptive city shares (`6c`)", "m, count, or %"],
    ]
    with (OUT_SD / "Source_Data_Dictionary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file", "column_group", "description", "unit_note"])
        w.writerows(dict_rows)
    (OUT_SD / "plotted_series_manifest.json").write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
    print(f"Generated Source_Data_Dictionary.csv & plotted_series_manifest.json ({sum(len(v) for v in MANIFEST.values())} series registered)")


def main() -> int:
    set_nature_style()
    build_fig1()
    build_fig2()
    build_fig3()
    build_fig4()
    build_fig5()
    build_fig6()
    write_dictionary_and_manifest()
    print("ALL 6 v11.0 figures + un-subsampled Source Data + Dictionary + Manifest generated cleanly!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
