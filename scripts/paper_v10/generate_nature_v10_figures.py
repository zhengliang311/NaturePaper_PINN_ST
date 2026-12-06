#!/usr/bin/env python3
"""Generate Nature Cities v10.0 Publication Figures (Fig1..6, 300-DPI PNG + Vector PDF),
100% Un-Subsampled Source Data CSVs (`Source_Data_Fig1..6.csv`) with Descriptive Column Names & Units,
and `Source_Data_Dictionary.csv`.

STRICT ARCHITECTURAL RULE:
  Reads ONLY pre-computed immutable server-side JSON summaries (`v8_audit_20261205/`,
  `v10_closure_20261205/v10_r1_*.json`, `v10_closure_20261205/v10_master_statistics.json`).
  Performs ZERO new statistical inference, bootstraps, or hypothesis tests locally!

Major v10.0 upgrades across ALL 6 figures:
  - Fig 1: Adds Peachtree 542-entity `v_length` `[min, max]` envelope `[16, 18]` + Lankershim
    three-endpoint crossing counts (`20` pre-red / `16` post-resumption / `0` strict first) +
    UDOT matched-CTM-inflow 5-model comparison (`dx = 29.0/29.7 m`, `extra_unadm = 0.0`).
  - Fig 2: Adds Paris hourly NARROW shadow reversal (`6.04% vs 14.77%`, `-8.72 pp`, `P = 0.019`)
    alongside positive propagation (`1.58x`, `P = 0.0025`), broad null (`P = 0.74`), & Austin (`P = 1.0`).
  - Fig 3: Replaces `0.0%` typo with exact Lankershim `0.36%` (`1/274`) & `0.89%` (`1/112`) and
    explicit `NA` (`0/0`) for Peachtree 300 s; replaces opaque `Info-0..4` codes with plain-English
    information condition names; updates Panel 3d break-even lines to STRICTLY MATCHED-POLICY `PPV*`!
  - Fig 4: Real OSM 3-city peak occupancy maps (`4a`) + TRUE movement-level Varaiya (2013 Eq. 21) &
    Gregoire (2015 Alg. 1) side-by-side with wave-hold controllers (`4b`, 95% pct-bootstrap CIs) +
    SLC directional phasing (`4c`, `<= 86 s`) + 6-class subgroup equity (`4d`, showing `bypass_diverted`
    crossing zero).
  - Fig 5: BRAND-NEW Same-Target, Same-Clock Online Bridge (`V10-3`, 100% real registered blockages!):
    `5a` live delayed Mondrian ACI coverage (`nominal` vs `+15%` surge: Static `83.3%` -> ACI `90.0%`,
    plus action-censored drift `92.1% -> 81.4%`); `5b` pure `2x2` Bypass x Controller counterfactuals
    on 200 real incidents (causal exit, vs `EqualRate_Prob`, `Varaiya_Exact`, `Gregoire_Exact`);
    `5c` continuous 90-min (5,400-s) live-predictor multi-event shifts (`720` runs, exact per-shift
    units + 95% CIs); `5d` 3-city spacing summary with 95% CIs (NEVER connecting frozen to calibrated!).
  - Fig 6: BRAND-NEW Boeing (2025)-aligned 40-city global OSM triple-scale morphology atlas
    (40/40 cities strictly `4x4 km`-clipped, `911` overpass splits, `Africa` accurately named,
    `L_all -> L_sig -> L_major` triple-scale dumbbell, equal-city vs block-pooled continental shares).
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
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v8"))
import generate_nature_v8_figures as v8fig  # reuse pure `parse_osm_polylines` & `draw_city_osm_panel`!

EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"
OSM_DIR = ROOT / "artifacts/local_data/real_osm_v4"
LAND_GEOJSON = ROOT / "artifacts/local_data/global_osm_v9/ne_110m_land.geojson"

OUT_FIG = ROOT / "paper/figures_v10"
OUT_SD = ROOT / "paper/source_data_v10"
OUT_FIG.mkdir(parents=True, exist_ok=True)
OUT_SD.mkdir(parents=True, exist_ok=True)

# Colorblind-safe Okabe-Ito / Nature Cities palette
C_NAVY = "#1B3B6F"
C_BLUE = "#2563EB"
C_TEAL = "#0F766E"
C_MINT = "#14B8A6"
C_CORAL = "#C0392B"
C_AMBER = "#D97706"
C_PURPLE = "#6D28D9"
C_SLATE = "#334155"
C_GRAY = "#64748B"
C_LGRAY = "#CBD5E1"
OCC_CMAP = LinearSegmentedColormap.from_list("occ", ["#E2E8F0", "#FDE68A", "#F59E0B", "#DC2626", "#7F1D1D"])


def set_nature_style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 6.6,
        "axes.titlesize": 7.2,
        "axes.titleweight": "bold",
        "axes.labelsize": 6.5,
        "xtick.labelsize": 5.7,
        "ytick.labelsize": 5.7,
        "legend.fontsize": 5.0,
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


def save_csv(path: pathlib.Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def load_json(p: pathlib.Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


# ======================================================================================
# FIGURE 1: Two-Front Geometry, Peachtree Full Cycle + Envelope, UDOT Timing & Matched 5-Model
# ======================================================================================
def build_fig1() -> None:
    r1a = load_json(EV8 / "v8_r1a_udot_relational_cluster_summary.json")
    r1b = load_json(EV8 / "v8_r1b_ngsim_session_lane0_loop_summary.json")
    ng10 = load_json(EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    ud10 = load_json(EV10 / "v10_r1_udot_matched_boundary_summary.json")

    fig = plt.figure(figsize=(7.25, 5.45))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 1.06], width_ratios=[1.00, 1.06], wspace=0.42, hspace=0.48)
    rows1: list[list] = []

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
    ax.scatter([t_hit, t_star_f], [L_open, x_star_f], s=[32, 26], color=[C_CORAL, C_NAVY], zorder=5, edgecolor="white", lw=0.6)
    ax.annotate("Post-reopening\ncontact ($\\tau_{\\mathrm{obs}} > 0$)", xy=(t_clr_L, L_open), xytext=(t_star_f + 1.2, L_open - 1.45), fontsize=4.8, fontweight="bold", color=C_CORAL, arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.8))
    ax.annotate("Grazing $x^*$\n($\\tau_{\\mathrm{obs}}=0$)", xy=(t_star_f, x_star_f), xytext=(t_star_f - 2.4, x_star_f + 1.55), fontsize=4.8, color=C_NAVY, arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75))
    ax.text((t0 + tc) / 2 + 0.08, 0.14, "Blocked\n($\\Delta$, $q_{\\mathrm{res}}=0$)", ha="center", va="bottom", fontsize=4.6, color="#991B1B", fontweight="bold")
    ax.text(t_star_f + 0.02, 0.14, "Shadow", ha="left", va="bottom", fontsize=4.7, color="#92400E", fontweight="bold")
    ax.set_xlim(0.8, t_star_s + 0.85)
    ax.set_ylim(0, x_star_s * 1.19)
    ax.set_xticks([t0, tc, t_hit])
    ax.set_xticklabels(["$t_0$", "$t_c$", "  $t_{\\mathrm{reach}}$"])
    ax.set_yticks([0, L_open, x_star_f])
    ax.set_yticklabels(["0", "$L$", "$x^*$"])
    ax.set_xlabel("Time relative to blockage onset (arb. units)")
    ax.set_ylabel("Upstream distance (arb. units)")
    ax.set_title("Two-front reach ($L > x_0$) and contact", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.6)
    for nm, a1, a2, a3, a4, sp in (
        ("queue_growth_front", t0, 0.0, t_star_s, x_star_s, s_b),
        ("upstream_release_wave", tc, 0.0, t_star_f, x_star_f, w_f),
        ("avg_service_secant", tc, 0.0, t_star_s, x_star_s, w_sec),
        ("open_interval_contact", t_hit, L_open, t_clr_L, t_clr_L - t_hit, ""),
    ):
        rows1.append(["1a", nm, round(a1, 4), round(a2, 4), round(a3, 4), round(a4, 4), sp, "arb_units"])

    # 1b: Peachtree 0.1-s trace + 148-cycle histogram with 542-entity ambiguity envelope!
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.10, 1.02], hspace=0.72)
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
    ax_b1.annotate(f"+{tr['post_growth_above_full_pre_max_m']:.1f} m at +{tr['peak_lag_s']:.1f} s", xy=(tr["peak_lag_s"], tr["q_post_max_m"]), xytext=(tr["peak_lag_s"] + 7.0, 48.0), fontsize=4.9, fontweight="bold", color=C_CORAL, arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.8))
    ax_b1.set_xlim(float(t_rel.min()), float(t_rel.max()))
    ax_b1.set_ylim(0, tr["L_official_m"] * 1.18)
    ax_b1.set_xlabel("Time from official green onset (s)")
    ax_b1.set_ylabel("Queue tail (m)")
    ax_b1.set_title("Peachtree 0.1-s rear-bumper trace (official logs)", pad=4)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.3, ncol=2)
    for tv, qv in zip(t_rel, q_rb):
        rows1.append(["1b_trace", "peachtree_max_trace_05s", round(float(tv), 2), round(float(qv), 2), tr["L_official_m"], tr["peak_lag_s"], "", "s_and_m"])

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
    ax_b2.text(
        0.98, 0.94,
        f"Peachtree (n={len(all_cyc)}): ≥5 m: 27 [{pe['n_growth_ge_5m_range'][0]}–{pe['n_growth_ge_5m_range'][1]}]; "
        f"≥10 m: 18 [{pe['n_growth_ge_10m_range'][0]}–{pe['n_growth_ge_10m_range'][1]}]\n"
        f"Strict first crossings: PT 0/148 | LK 0/246 (pre-red: {le['pre_red_ever_crossed_range'][0]}/246)",
        transform=ax_b2.transAxes, ha="right", va="top", fontsize=4.3, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.18", fc="white", ec=C_LGRAY, alpha=0.93),
    )
    ax_b2.set_xlim(-12, 48)
    ax_b2.set_xlabel("Post-green growth above red-phase max (m)")
    ax_b2.set_ylabel("Lane-cycles")
    for ci_i, cyc in enumerate(all_cyc):
        rows1.append(["1b_cycles", f"peachtree_cycle_{ci_i}", cyc["session"], cyc["section_id"], cyc["dir_label"], cyc["post_growth_above_full_pre_max_m"], cyc["peak_lag_s"], "m_and_s"])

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
    ax_c1.text(pct_red / 2, 0, f"Red: {pct_red:.1f}%", ha="center", va="center", color="white", fontsize=5.1, fontweight="bold")
    ax_c1.text(pct_red + pct_pg / 2, 0, f"Post-green: {pct_pg:.1f}%\n(med +19.0 s)", ha="center", va="center", color="white", fontsize=4.8, fontweight="bold")
    ax_c1.set_xlim(0, 100)
    ax_c1.set_yticks([])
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
        ax_c2.text(pv_d + 0.18, yi, f"+{pv_d:.2f} pp (P={ptxt})", va="center", fontsize=4.7, color=col, fontweight="bold")
        rows1.append(["1c", f"udot_2l_sens_{lb}", round(pv_d, 3), round(100 * d["risk_diff_cluster_ci95"][0], 3), round(100 * d["risk_diff_cluster_ci95"][1], 3), pp, "", "percentage_points"])
    rows1.append(["1c", "udot_rel_joined_arrivals", n_reach, n_red, n_postg, round(pct_pg, 2), 19.0, "count_pct_s"])
    ax_c2.set_yticks(np.arange(4))
    ax_c2.set_yticklabels([x[0] for x in c_items], fontsize=5.1)
    ax_c2.invert_yaxis()
    ax_c2.set_xlim(-0.4, 10.2)
    ax_c2.set_xlabel("2-lane sensitivity weighted diff. (pp; exact 2L/3L has 0 wedge cycles)")

    # 1d: UDOT 5-Model MATCHED-BOUNDARY-INFLOW comparison (zero admission discrepancy!)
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
    y = np.arange(len(m_keys))
    h = 0.34
    dv = [dev_m[k]["rmse_10s_daymean_stopzone"] for k, _ in m_keys]
    cv = [cnf_m[k]["rmse_10s_daymean_stopzone"] for k, _ in m_keys]
    ax.barh(y - h / 2, dv, height=h, color=C_NAVY, alpha=0.88, label="May 1–18 (matched inflow)")
    ax.barh(y + h / 2, cv, height=h, color=C_TEAL, alpha=0.90, label="May 21–31 (matched inflow)")
    for i, (k, _) in enumerate(m_keys):
        pct = cnf_m[k]["vs_4h_const_daymean_stopzone_pct"]
        tag = f"{cv[i]:.3f} ({pct:+.1f}%)" if i > 0 else f"{cv[i]:.3f} (ref)"
        ax.text(max(dv[i], cv[i]) + 0.014, i, tag, va="center", fontsize=4.8, color=C_SLATE, fontweight="bold" if i == 4 else "normal")
        rows1.append(["1d", k, dv[i], cv[i], pct, cnf_m[k]["pearson_r_stopzone"], cnf_m[k]["rmse_10s_daymean_link_avg"], "rmse_occ_0_to_1"])
    ax.set_yticks(y)
    ax.set_yticklabels([lb for _, lb in m_keys], fontsize=5.4)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.24)
    ax.set_xlabel("10-s terminal-zone RMSE (dx = 29.0/29.7 m, 3.86% shared cap)")
    ax.set_title("5-model matched-inflow conservation (0 extra unadmitted)", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.4)

    save_fig(fig, "Fig1")
    save_csv(
        OUT_SD / "Source_Data_Fig1.csv",
        ["panel", "record_id", "x_or_dev_value", "y_or_conf_value", "aux_metric_1", "aux_metric_2", "aux_metric_3", "unit"],
        rows1,
    )


# ======================================================================================
# FIGURE 2: 2D Phase Diagram, Wedge Excess & Multi-City Contrasts (incl. Paris Narrow Shadow!)
# ======================================================================================
def build_fig2() -> None:
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    r1c = load_json(EV8 / "v8_r1c_paris_mcnemar_summary.json")
    r1d = load_json(EV8 / "v8_r1d_austin_excluded_summary.json")

    fig = plt.figure(figsize=(7.25, 5.20))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 0.98], width_ratios=[1.05, 1.05], wspace=0.28, hspace=0.47)
    rows2: list[list] = []

    # 2a
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.12, dy=1.10)
    grid = r2["h1_pooled_5m_phase_grid_2d"]
    phi_edges = sorted({float(c["phi_bin"][0]) for c in grid} | {float(c["phi_bin"][1]) for c in grid})
    sow_edges = sorted({float(c["sow_bin"][0]) for c in grid} | {float(c["sow_bin"][1]) for c in grid})
    phi_idx = {v: i for i, v in enumerate(phi_edges[:-1])}
    sow_idx = {v: i for i, v in enumerate(sow_edges[:-1])}
    z = np.full((len(sow_edges) - 1, len(phi_edges) - 1), np.nan)
    for cell in grid:
        pb, sb = cell["phi_bin"], cell["sow_bin"]
        if cell["n_real"] >= 15:
            z[sow_idx[float(sb[0])], phi_idx[float(pb[0])]] = 100.0 * float(cell["real_sh_b"])
        rows2.append(["2a", f"phi_{pb[0]}_{pb[1]}__sow_{sb[0]}_{sb[1]}", round(0.5 * (pb[0] + pb[1]), 4), round(0.5 * (sb[0] + sb[1]), 4), cell["n_real"], round(100.0 * float(cell["real_sh_b"]), 3), round(float(cell["excess_ratio"]), 3), "pct_and_ratio"])

    cmap2 = LinearSegmentedColormap.from_list("ca_sh", ["#F8FAFC", "#CCFBF1", "#2DD4BF", "#0F766E", "#134E4A"])
    im = ax.pcolormesh(np.array(phi_edges), np.array(sow_edges), np.ma.masked_invalid(z), cmap=cmap2, vmin=0.0, vmax=12.0, shading="flat")
    sc = np.linspace(0.0, 0.85, 200)
    ax.plot(1.0 - sc, sc, color=C_CORAL, lw=1.7, label=r"Shadow boundary ($\Psi = 1$)")
    ax.axvline(1.0, color=C_NAVY, lw=1.4, ls="--", label=r"Clearance-time reach ($\Phi = 1$)")
    ax.text(0.45, 0.68, "Shadow\nwedge", color=C_CORAL, fontsize=5.4, fontweight="bold", ha="center")
    ax.text(1.55, 0.68, "Supercritical\n($\\Phi \\geq 1$)", color=C_NAVY, fontsize=5.2, fontweight="bold", ha="center")
    cb = fig.colorbar(im, ax=ax, fraction=0.048, pad=0.03)
    cb.set_label("Broad shadow rate (%)", fontsize=5.6)
    cb.ax.tick_params(labelsize=5.2)
    ax.set_xlim(0.0, 2.2)
    ax.set_ylim(0.0, 0.85)
    ax.set_xlabel(r"Dimensionless blockage reach $\Phi = s\Delta / L$")
    ax.set_ylabel(r"Wave-speed ratio $s / w$")
    ax.set_title("California 5-month empirical phase diagram", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.7)

    # 2b
    sub_b = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, 1], wspace=0.35)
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
        ax_b1.text(xi, max(rv, pv) + 0.16, f"{rv / max(1e-9, pv):.1f}×", ha="center", va="bottom", fontsize=4.6, fontweight="bold", color=C_CORAL)
    ax_b1.set_xticks(x)
    ax_b1.set_xticklabels(m_lbls, rotation=25, fontsize=5.1)
    ax_b1.set_ylim(0, 6.4)
    ax_b1.set_ylabel("Unconditional wedge shadow (%)")
    ax_b1.set_title("Wedge unconditional excess", fontsize=6.4, pad=5)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.5)

    ax_b2 = fig.add_subplot(sub_b[1])
    r_cnd = [100 * r2["h1_by_month"][m]["matched_real_only"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    p_cnd = [100 * r2["h1_by_month"][m]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    ax_b2.plot(x, r_cnd, "o-", color=C_NAVY, lw=1.4, ms=3.6, label="Incident")
    ax_b2.plot(x, p_cnd, "s--", color=C_GRAY, lw=1.2, ms=3.2, label="Placebo")
    ax_b2.set_xticks(x)
    ax_b2.set_xticklabels(m_lbls, rotation=25, fontsize=5.1)
    ax_b2.set_ylim(35, 103)
    ax_b2.set_ylabel("Conditional P(shadow | prop.) (%)")
    ax_b2.set_title("Conditional share (fluctuates)", fontsize=6.4, pad=5)
    ax_b2.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.5)
    for m, ru, pu, rc, pc in zip(months, r_unc, p_unc, r_cnd, p_cnd):
        rows2.append(["2b_uncond", m, round(ru, 3), round(pu, 3), "", round(ru / max(1e-9, pu), 3), "", "pct_and_ratio"])
        rows2.append(["2b_cond", m, round(rc, 2), round(pc, 2), "", round(rc - pc, 2), "", "pct_and_pp"])

    # 2c: Includes PARIS NARROW SHADOW REVERSAL (6.04% vs 14.77%, 0.41x, P=0.019)!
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
    items.append(("Paris 1-h\nnarrow shadow", 100 * pa_sn["real_rate"], 100 * pa_sn["placebo_rate"], pa_sn["rate_ratio"], f"P={pa_sn['mcnemar_exact_two_sided_p']:.3f}*", C_CORAL))
    items.append(("Austin 15-min\nprop. (clean)", 100 * au_c["real_prop_rate"], 100 * au_c["placebo_prop_rate"], au_c["real_prop_rate"] / au_c["placebo_prop_rate"], f"N=50, P={au_c['mcnemar_exact_two_sided_p']:.1f}", C_GRAY))

    xc = np.arange(len(items))
    wc = 0.37
    ax.bar(xc - wc / 2, [it[1] for it in items], width=wc, color=[it[5] for it in items], alpha=0.90, label="Incident / closure cohort")
    ax.bar(xc + wc / 2, [it[2] for it in items], width=wc, color=C_LGRAY, edgecolor=C_SLATE, lw=0.42, label="Matched incident-free comparison")
    for i, (lb, rv, pv, rr, note, col) in enumerate(items):
        ax.text(i, max(rv, pv) + 0.85, f"{rr:.2f}×\n{note}", ha="center", va="bottom", fontsize=4.3, color=col, fontweight="bold")
        rows2.append(["2c", lb.replace("\n", " "), round(rv, 3), round(pv, 3), "", round(rr, 3), note, "pct_and_ratio"])
    ax.set_xticks(xc)
    ax.set_xticklabels([it[0] for it in items], fontsize=4.9)
    ax.set_ylim(0, 49.0)
    ax.set_ylabel("Upstream congestion / shadow rate (%)")
    ax.set_title("Cross-city matched contrasts (incl. Paris 1-h narrow-shadow reversal, −8.72 pp)", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.1)

    save_fig(fig, "Fig2")
    save_csv(
        OUT_SD / "Source_Data_Fig2.csv",
        ["panel", "cohort_or_cell", "incident_rate_or_phi", "placebo_rate_or_sow", "n_incidents", "rate_ratio_or_shadow_pct", "note_or_p_value", "unit"],
        rows2,
    )


# ======================================================================================
# FIGURE 3: Sensor Aliasing (Exact NA), Named Info Conditions, Delayed ACI & Matched PPV*
# ======================================================================================
def build_fig3() -> None:
    ng10 = load_json(EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    ud10 = load_json(EV10 / "v10_r1_udot_matched_boundary_summary.json")
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    st = load_json(EV10 / "v10_master_statistics.json")

    fig = plt.figure(figsize=(7.25, 5.60))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.06, 1.06], width_ratios=[1.06, 1.03], wspace=0.31, hspace=0.48)
    rows3: list[list] = []

    # 3a: Physical-body 6-m loop with EXACT Lankershim 0.36%/0.89% and explicit NA for PT 300s!
    sub_a = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 0], height_ratios=[1.15, 0.90], hspace=0.72)
    ax_a1 = fig.add_subplot(sub_a[0])
    panel_tag(ax_a1, "a", dx=-0.13, dy=1.24)
    wins = ["0.1s", "10s", "30s", "60s", "300s"]
    xw = np.arange(len(wins))
    pt_l = ng10["peachtree"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]
    lk_l = ng10["lankershim"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]
    pt_br, lk_br = pt_l["brief_event_any_queue_vs_body_loop"], lk_l["brief_event_any_queue_vs_body_loop"]
    pt_md, lk_md = pt_l["matched_duration_physical_body"], lk_l["matched_duration_physical_body"]

    ax_a1.plot(xw, [100 * pt_br[w]["false_negative_rate"] for w in wins], "o-", color=C_CORAL, lw=1.5, ms=3.4, label="Peachtree washout FNR (vs any arrival)")
    ax_a1.plot(xw, [100 * lk_br[w]["false_negative_rate"] for w in wins], "s-", color=C_AMBER, lw=1.4, ms=3.2, label="Lankershim washout FNR (vs any arrival)")
    ax_a1.plot(xw, [100 * pt_md[w]["false_positive_rate"] for w in wins], "^--", color=C_NAVY, lw=1.15, ms=3.1, label="Peachtree platoon FPR (occ ≥ 25%)")
    ax_a1.plot(xw, [100 * lk_md[w]["false_positive_rate"] for w in wins], "v--", color=C_TEAL, lw=1.15, ms=3.1, label="Lankershim platoon FPR (occ ≥ 25%)")
    ax_a1.text(0.74, 0.41, "Matched FNR: LK 10s 0.36% (1/274),\n30s 0.89% (1/112); PT 300s NA (0/0)", transform=ax_a1.transAxes, ha="center", va="center", fontsize=3.8, color=C_SLATE, bbox=dict(boxstyle="round,pad=0.13", fc="white", ec=C_LGRAY, alpha=0.94))
    ax_a1.set_xticks(xw)
    ax_a1.set_xticklabels(wins)
    ax_a1.set_ylim(-4, 78)
    ax_a1.set_xlabel("Inductive-loop aggregation bin (25% occ. rule)")
    ax_a1.set_ylabel("Error rate (%)")
    ax_a1.set_title("Physical 6-m loop: platoon FPR vs washout FNR", pad=4)
    ax_a1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.1)

    for ws in wins:
        pm_fnr = "NA" if pt_md[ws]["false_negative_rate"] is None else round(100 * pt_md[ws]["false_negative_rate"], 4)
        lm_fnr = "NA" if lk_md[ws]["false_negative_rate"] is None else round(100 * lk_md[ws]["false_negative_rate"], 4)
        rows3.append(["3a_ngsim", f"peachtree_{ws}", round(100 * pt_br[ws]["false_negative_rate"], 3), round(100 * pt_md[ws]["false_positive_rate"], 3), pm_fnr, pt_md[ws]["pos_denominator_tp_plus_fn"], "percent"])
        rows3.append(["3a_ngsim", f"lankershim_{ws}", round(100 * lk_br[ws]["false_negative_rate"], 3), round(100 * lk_md[ws]["false_positive_rate"], 3), lm_fnr, lk_md[ws]["pos_denominator_tp_plus_fn"], "percent"])

    ax_a2 = fig.add_subplot(sub_a[1])
    cons_c = ud10["strict_through_2L_NB_3L_SB"]["CONF_May21_31"]["models_matched_ctm_inflow"]
    m_ord = [("CycleAvg_4h_Const", "CA-4h"), ("CycleAvg_108s_Rolling", "CA-108s"), ("PointQueue", "PQ"), ("Newell_LTM", "LTM"), ("Godunov_CTM", "CTM")]
    r_vals = [cons_c[k]["pearson_r_stopzone"] for k, _ in m_ord]
    xm = np.arange(len(m_ord))
    ax_a2.bar(xm, r_vals, width=0.58, color=[C_LGRAY, C_GRAY, C_BLUE, C_TEAL, C_NAVY], alpha=0.90)
    ax_a2.axhline(0, color=C_SLATE, lw=0.6)
    for i, rv in enumerate(r_vals):
        ax_a2.text(i, max(0.02, rv + 0.03), f"{rv:.2f}", ha="center", va="bottom", fontsize=4.8, fontweight="bold", color=C_SLATE)
        rows3.append(["3a_udot", m_ord[i][0], cons_c[m_ord[i][0]]["rmse_10s_daymean_stopzone"], rv, 0.0, 18, "rmse_and_pearson_r"])
    ax_a2.set_xticks(xm)
    ax_a2.set_xticklabels([lb for _, lb in m_ord], fontsize=5.3)
    ax_a2.set_ylim(-0.10, 0.78)
    ax_a2.set_ylabel("UDOT $r$")
    ax_a2.set_title("Sub-cycle correlation loss under matched inflow", fontsize=6.3, pad=3)

    # 3b: Named information conditions (ZERO opaque Info-0..4 codes!) + fixed-model missing-label sensitivity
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
        ax.errorbar(xr + off, ys, yerr=[lo, hi], fmt=mk, color=col, lw=1.4, ms=3.6, capsize=2.1, label=f"HGB ({em})")
        for k, lb in rungs:
            d = lad[k]["by_eval_month"][em]
            rows3.append(["3b", f"{lb.replace(chr(10),' ')}_{em}", d["hgb_auroc_observable"], d["hgb_auroc_sharp_bounds"][0], d["hgb_auroc_sharp_bounds"][1], d["hgb_ece_observable"], "auroc_and_ece"])

    ax.axvline(3.5, color=C_CORAL, lw=0.9, ls="--")
    ax.text(1.70, 0.562, "Available at 10-min issue time", ha="center", fontsize=4.8, color=C_TEAL, fontweight="bold")
    ax.text(4.55, 0.562, "Retrospective\nreference", ha="center", fontsize=4.8, color=C_CORAL, fontweight="bold")
    i2_11 = lad["Info-2_realtime_detector_only"]["by_eval_month"]["2024-11"]
    ax.annotate(
        f"Live det.: {i2_11['hgb_auroc_observable']:.4f}\n[{i2_11['hgb_auroc_sharp_bounds'][0]:.4f}, {i2_11['hgb_auroc_sharp_bounds'][1]:.4f}]\n(k=17 min, k=12 max)",
        xy=(2.06, i2_11["hgb_auroc_observable"]), xytext=(0.02, 0.708),
        fontsize=4.4, fontweight="bold", color=C_NAVY,
        arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75),
    )
    ax.set_xticks(xr)
    ax.set_xticklabels([lb for _, lb in rungs], fontsize=4.9)
    ax.set_ylim(0.55, 0.90)
    ax.set_ylabel("Fixed-model AUROC (missing-label bounds)")
    ax.set_title("California 10-min replay: sensitivity across 2²⁹ completions", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.7)

    # 3c: Stopping-time delayed-feedback Mondrian ACI daily trace (2024-11)
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.12, dy=1.10)
    cf = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]
    c11 = cf["Info-2_realtime_detector_only"]["2024-11"]
    dm = c11["online_aci_delayed_mondrian"]
    im_o = c11["online_aci_immediate_oracle_mondrian"]
    d_mrg = c11["online_aci_delayed_marginal"]
    st_mrg = c11["static_split_conformal"]["naive_marginal"]
    tr_d = dm["daily_trace"]
    days = [x["day"] for x in tr_d]
    cov_d = [100 * x["marginal_cov"] for x in tr_d]
    pos_d = [100 * x["pos_cov"] for x in tr_d]
    amb_d = [100 * x["ambiguous_rate_all_issued"] for x in tr_d]

    ax.axhline(90.0, color=C_SLATE, lw=0.85, ls="--", label="Target coverage (90%)")
    ax.plot(days, cov_d, "o-", color=C_TEAL, lw=1.4, ms=2.5, label=f"Delayed Mondrian marg. ({100*dm['marginal_coverage']:.2f}%)")
    ax.plot(days, pos_d, "s:", color=C_NAVY, lw=1.05, ms=2.2, alpha=0.88, label=f"Delayed Mondrian pos. ({100*dm['positive_coverage']:.2f}%)")
    ax.fill_between(days, 0, amb_d, color=C_AMBER, alpha=0.22, label=f"Abstention {{0,1}} ({100*dm['all_issued_sets']['ambiguous_two_label_rate']:.1f}%)")
    ax.text(
        0.03, 0.07,
        f"Static marginal pos. cov.: {100*st_mrg['positive_coverage']:.1f}%\n"
        f"Delayed marginal pos. cov.: {100*d_mrg['positive_coverage']:.1f}% (empty {100*d_mrg['all_issued_sets']['empty_set_rate']:.1f}%)\n"
        f"Pending at last issue: 16 (0 past month end); censored: 29",
        transform=ax.transAxes, fontsize=4.3, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.18", fc="white", ec=C_LGRAY, alpha=0.93),
    )
    ax.set_xlim(1, max(days))
    ax.set_ylim(0, 108)
    ax.set_xlabel("Day of November 2024 (live-detector features)")
    ax.set_ylabel("Empirical rate (%)")
    ax.set_title("California delayed-feedback Mondrian ACI (2024-11)", pad=5)
    ax.legend(loc="lower right", bbox_to_anchor=(0.99, 0.34), frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.4)
    for xd in tr_d:
        rows3.append(["3c", f"day_{xd['day']}", xd["n_issued"], round(100 * xd["marginal_cov"], 2), round(100 * xd["pos_cov"], 2), round(100 * xd["ambiguous_rate_all_issued"], 2), "count_and_percent"])

    # 3d: Abstention-PPV frontier vs STRICTLY MATCHED-POLICY break-even PPV* (from V10-2B!)
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.10)
    fr_i2 = cf["Info-2_realtime_detector_only"]["2024-11"]["operational_reliability_abstention_frontier"]
    fr_i3 = cf["Info-3_plus_archived_type"]["2024-11"]["operational_reliability_abstention_frontier"]
    alphas = [x["alpha"] for x in fr_i2]
    amb_i2 = [100 * x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"] for x in fr_i2]
    ppv_i2 = [100 * x["delayed_aci_mondrian"]["singleton_pos_ppv"] for x in fr_i2]
    cov_i2 = [100 * x["delayed_aci_mondrian"]["positive_coverage"] for x in fr_i2]
    amb_i3 = [100 * x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"] for x in fr_i3]
    ppv_i3 = [100 * x["delayed_aci_mondrian"]["singleton_pos_ppv"] for x in fr_i3]

    ppv_tab = st["v10_r2"]["v10_2b_matched_policy_ppv"]
    be_fh_b1 = ppv_tab["b1_20pct"]["Upstream_FixedHold__frozen"]["neg_regimes"]["dur0_incident_free_matched_div"]["ppv_star_pct"]
    be_dir_cal = ppv_tab["b0_0pct"]["SA_WH_Dir__devcal"]["neg_regimes"]["dur0_incident_free_matched_div"]["ppv_star_pct"]
    be_dir_frz = ppv_tab["b0_0pct"]["SA_WH_Dir__frozen"]["neg_regimes"]["dur0_incident_free_matched_div"]["ppv_star_pct"]

    ax.plot(amb_i2, ppv_i2, "o-", color=C_NAVY, lw=1.6, ms=4.4, label="Live detector only (CA {1} PPV)")
    ax.plot(amb_i3, ppv_i3, "D-", color=C_TEAL, lw=1.45, ms=4.0, label="Plus catalog incident type ({1} PPV)")
    ax.axhline(be_fh_b1, color=C_CORAL, lw=1.15, ls="--", label=f"Matched PPV*: FixedHold 20% ({be_fh_b1:.2f}%)")
    ax.axhline(be_dir_cal, color=C_AMBER, lw=1.15, ls="-.", label=f"Matched PPV*: Dir. cal. 0% ({be_dir_cal:.2f}%)")
    ax.axhline(be_dir_frz, color=C_PURPLE, lw=1.0, ls=":", label=f"Matched PPV*: Dir. frozen 0% ({be_dir_frz:.2f}%)")
    ax.axhspan(0, be_fh_b1, color="#FEE2E2", alpha=0.28, zorder=0)
    for av, xa, yp, yc in zip(alphas, amb_i2, ppv_i2, cov_i2):
        dy = 3.0 if av in (0.10, 0.15) else -5.2
        ax.annotate(f"α={av:.2f}", xy=(xa, yp), xytext=(xa - 1.5, yp + dy), fontsize=4.4, color=C_NAVY, fontweight="bold")
        rows3.append(["3d", f"live_detector_alpha_{av:.2f}", round(xa, 2), round(yp, 2), round(yc, 2), be_fh_b1, "percent"])
    for x3 in fr_i3:
        rows3.append(["3d", f"plus_type_alpha_{x3['alpha']:.2f}", round(100 * x3["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"], 2), round(100 * x3["delayed_aci_mondrian"]["singleton_pos_ppv"], 2), round(100 * x3["delayed_aci_mondrian"]["positive_coverage"], 2), be_dir_cal, "percent"])
    ax.set_xlabel("Abstention rate {0, 1} across all issued alerts (%)")
    ax.set_ylabel("Singleton {1} PPV (%)")
    ax.set_ylim(0, 42.5)
    ax.set_title("Abstention–PPV frontier vs matched-policy PPV*", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=4.0)

    save_fig(fig, "Fig3")
    save_csv(
        OUT_SD / "Source_Data_Fig3.csv",
        ["panel", "condition_or_day", "metric_1", "metric_2", "metric_3", "metric_4", "unit"],
        rows3,
    )


# ======================================================================================
# FIGURE 4: 3-City OSM Maps + TRUE Movement-Level Varaiya/Gregoire vs Wave-Hold + Equity
# ======================================================================================
def build_fig4() -> None:
    r3_v8 = load_json(EV8 / "v8_r3_faithful_sumo_master_summary.json")
    sp = load_json(EV8 / "v8_r3_spatial_maps.json")
    st = load_json(EV10 / "v10_master_statistics.json")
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
    gs = GridSpec(3, 2, figure=fig, height_ratios=[0.98, 1.18, 1.12], width_ratios=[1.22, 0.92], wspace=0.30, hspace=0.49)
    rows4: list[list] = []

    # 4a: 3-city real OSM maps
    sub_a = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[0, :], wspace=0.07)
    a1, a2, a3 = fig.add_subplot(sub_a[0]), fig.add_subplot(sub_a[1]), fig.add_subplot(sub_a[2])
    panel_tag(a1, "a", dx=-0.08, dy=1.14)
    v8fig.draw_city_osm_panel(a1, slc_e, slc_j, slc_sp, True, *get_bounds(slc_e, list(slc_sp), True, 180, 220), "Salt Lake City: 700 East (402 m)", 400, "1294636794", ["GS_cluster_1571999247_83630614", "GS_cluster_1571999274_83547463"], [(0.52, 0.88, "700 E (SB ->)", C_SLATE), (0.50, 0.22, "500 E bypass", C_TEAL), (0.76, 0.64, "Blockage (X)", "#991B1B")])
    v8fig.draw_city_osm_panel(a2, par_e, par_j, par_sp, False, *get_bounds(par_e, list(par_sp), False, 120, 140), "Paris: Bd Saint-Germain (86–140 m)", 200, "204056319#0", ["joinedS_25183389_367505", "cluster_2496113388_24983568_24983651_5904976363"], [(0.50, 0.88, "Bd St-Germain (EB ->)", C_SLATE), (0.58, 0.20, "Bd St-Michel", C_SLATE), (0.73, 0.66, "Blockage (X)", "#991B1B")])
    v8fig.draw_city_osm_panel(a3, bcn_e, bcn_j, bcn_sp, False, *get_bounds(bcn_e, list(bcn_sp), False, 150, 160), "Barcelona: C. de València (115–159 m)", 300, "525638418", ["cluster_301572306_301572951_71643537", "30243323"], [(0.50, 0.90, "C. de València (EB ->)", C_SLATE), (0.52, 0.74, "Rosselló bypass", C_TEAL), (0.78, 0.44, "Blockage (X)", "#991B1B")])
    sm_c = plt.cm.ScalarMappable(cmap=OCC_CMAP, norm=Normalize(0.0, 0.65))
    cax = fig.add_axes([0.922, 0.695, 0.011, 0.18])
    cb4 = fig.colorbar(sm_c, cax=cax)
    cb4.set_label("Peak occ.", fontsize=5.2)
    cb4.ax.tick_params(labelsize=4.8)
    for ctag, sbk in (("slc_700e_main", sp["suite_b_faithful_osm__slc_700e_sb_osm__main"]), ("paris_bsg_main", sp["suite_b_faithful_osm__paris_bsg_osm__main"]), ("barcelona_div20", sp["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"])):
        for eid in sorted(sbk["Baseline_Fixed"]):
            rows4.append(["4a", ctag, eid, sbk["Baseline_Fixed"][eid], "", "", "occupancy_0_to_1"])

    # 4b: TRUE Movement-Level Varaiya (2013 Eq. 21) & Gregoire (2015 Alg. 1) vs Wave-Hold (ALL 3 cities, 0% & 20% bypass!)
    ax = fig.add_subplot(gs[1, :])
    panel_tag(ax, "b", dx=-0.095, dy=1.10)
    groups = [
        ("Paris\n0% byp", "paris_bsg_osm", "main_b0", "suite_b_faithful_osm__paris_bsg_osm__main"),
        ("Paris\n20% byp", "paris_bsg_osm", "div_b1_20", "suite_b_faithful_osm__paris_bsg_osm__div_b1_20"),
        ("Barcelona\n0% byp", "barcelona_eixample_osm", "main_b0", "suite_barcelona_oos__barcelona_eixample_osm__main"),
        ("Barcelona\n20% byp", "barcelona_eixample_osm", "div_b1_20", "suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"),
        ("SLC\n0% byp", "slc_700e_sb_osm", "main_b0", "suite_b_faithful_osm__slc_700e_sb_osm__main"),
        ("SLC\n20% byp", "slc_700e_sb_osm", "div_b1_20", "suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"),
    ]
    bar_specs = [
        ("Varaiya_2013_MP_Exact", "v10", "Varaiya exact (uninf.)", "#EF4444"),
        ("Varaiya_2013_MP_IncAware_Exact", "v10", "Varaiya exact (inc-aware)", "#991B1B"),
        ("Gregoire_2015_CA_BP_Exact", "v10", "Grégoire exact (uninf.)", "#F59E0B"),
        ("Gregoire_2015_CA_BP_IncAware_Exact", "v10", "Grégoire exact (inc-aware)", "#B45309"),
        ("SA_WH", "v8", "SA-WH (frozen)", C_NAVY),
        ("Upstream_FixedHold", "v8_opt", "FixedHold / NoHold*", C_TEAL),
    ]
    xg = np.arange(len(groups))
    bw = 0.125
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for bi, (pk, src, lbl, col) in enumerate(bar_specs):
        offs = (bi - 2.5) * bw
        vals, elo, ehi = [], [], []
        for gi, (gl, scen, sm10, bk8) in enumerate(groups):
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
            vals.append(v)
            elo.append(v - ci[0] if np.isfinite(v) else np.nan)
            ehi.append(ci[1] - v if np.isfinite(v) else np.nan)
            if np.isfinite(v):
                rows4.append(["4b", gl.replace("\n", "_"), pk if src != "v8_opt" else (pol_use if "pol_use" in locals() else pk), round(v, 2), round(ci[0], 2), round(ci[1], 2), "pct_change_vs_fixed"])
        m_ok = np.isfinite(vals)
        ax.bar(xg[m_ok] + offs, np.array(vals)[m_ok], width=bw * 0.92, color=col, alpha=0.90, label=lbl, yerr=[np.array(elo)[m_ok], np.array(ehi)[m_ok]], error_kw=dict(lw=0.65, capsize=1.4, ecolor="#1E293B"))
    ax.set_xticks(xg)
    ax.set_xticklabels([g[0] for g in groups], fontsize=5.6)
    ax.set_ylim(-68, 118)
    ax.set_ylabel("Common-OD excess delay vs fixed (%)")
    ax.set_title("Exact movement-level pressure (Varaiya Eq. 21 & Grégoire Alg. 1) vs wave-hold (95% pct. boot. CI)", pad=5)
    ax.legend(loc="upper left", ncol=3, frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=4.5)

    # 4c: SLC 0%-bypass movement-safe directional phasing (maxG <= 86 s)
    ax = fig.add_subplot(gs[2, 0])
    panel_tag(ax, "c", dx=-0.12, dy=1.12)
    slc_dir_items = [
        ("Varaiya exact Dir.\n(signed Eq. 21)", t2a["slc_700e_sb_osm"]["dir_b0"]["policies"]["Varaiya_2013_MP_IncAware_Exact_Dir"]["pos_excess_vehh"], "#991B1B"),
        ("Grégoire agg. Dir.\n(prior occ. agg.)", None, C_AMBER),
        ("Grégoire exact Dir.\n(Alg. 1 turns)", t2a["slc_700e_sb_osm"]["dir_b0"]["policies"]["Gregoire_2015_CA_BP_IncAware_Exact_Dir"]["pos_excess_vehh"], "#D97706"),
        ("SA-WH Dir. frozen\n(0% byp., ≤86 s)", st["v10_r2"]["v10_2b_matched_policy_ppv"]["b0_0pct"]["SA_WH_Dir__frozen"]["tp_d360_vs_base_vehh"], C_BLUE),
        ("SA-WH Dir. calibrated\n(0% byp., ≤86 s)", st["v10_r2"]["v10_2b_matched_policy_ppv"]["b0_0pct"]["SA_WH_Dir__devcal"]["tp_d360_vs_base_vehh"], C_NAVY),
        ("FixedHold 0% byp.\n(360-s block)", st["v10_r2"]["v10_2b_matched_policy_ppv"]["b0_0pct"]["Upstream_FixedHold__frozen"]["tp_d360_vs_base_vehh"], C_TEAL),
    ]
    y4 = np.arange(len(slc_dir_items))
    ax.axvline(0, color=C_SLATE, lw=0.8, ls="--")
    for yi, (lb, px, col) in enumerate(slc_dir_items):
        if px is None:
            pv = rb["suite_b_faithful_osm__slc_700e_sb_osm__directional_safe"]["policies"]["Gregoire_2015_CA_BP_IncAware_Dir"]["common_od_vs_baseline"]
            v, ci = pv["ens_pct"], pv["ens_pct_ci95"]
        else:
            v, ci = px["pct_change_of_mean"], px["pct_change_pct_boot_95ci"]
        ax.barh([yi], [v], height=0.56, color=col, alpha=0.88, xerr=[[v - ci[0]], [ci[1] - v]], error_kw=dict(lw=0.8, capsize=2.0, ecolor="#1E293B"))
        ax.text(ci[1] + 2.5 if v >= 0 else ci[0] - 2.5, yi, f"{v:+.1f}%", va="center", ha="left" if v >= 0 else "right", fontsize=4.6, fontweight="bold", color=col)
        rows4.append(["4c", "slc_dir_0pct", lb.replace("\n", " "), round(v, 2), round(ci[0], 2), round(ci[1], 2), "pct_change_vs_fixed"])
    ax.set_yticks(y4)
    ax.set_yticklabels([x[0] for x in slc_dir_items], fontsize=4.9)
    ax.invert_yaxis()
    ax.set_xlim(-78, 128)
    ax.set_xlabel("Common-OD excess delay vs fixed (%)")
    ax.set_title("SLC 0%-bypass directional phasing (all maxG ≤ 86 s)", pad=5)

    # 4d: 6-class subgroup equity (SLC 20% byp. FixedHold 360 s + V10-3 200-inc SA-WH Dir Always/ACI!)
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
    sg_200 = st["v10_r3_same_clock_bridge"]["factorial_2x2_single_incident_200"]["b20_SA_WH_Dir_Causal"]["Always_Meter"]["subgroups_all_200_pos_vehh"]
    sg_b0 = st["v10_r3_same_clock_bridge"]["factorial_2x2_single_incident_200"]["b0_SA_WH_Dir_Causal"]["Delayed_ACI_Ref_g02_1"]["subgroups_all_200_pos_vehh"]
    ys = np.arange(len(sg_map))
    ax.axvline(0, color=C_SLATE, lw=0.8, ls="--")
    for yi, (k, lb) in enumerate(sg_map):
        if k in sg_b0:
            v0 = sg_b0[k]["pct_change_of_mean"]
            c0 = sg_b0[k]["pct_change_pct_boot_95ci"]
            ax.barh([yi - 0.17], [v0], height=0.31, color=C_NAVY, alpha=0.90, xerr=[[v0 - c0[0]], [c0[1] - v0]], error_kw=dict(lw=0.7, capsize=1.5, ecolor="#0F172A"), label="0% byp. Dir. ACI {1}" if yi == 0 else None)
            rows4.append(["4d", "b0_dir_aci_200", k, round(v0, 2), round(c0[0], 2), round(c0[1], 2), "pct_change_vs_fixed"])
        v1 = sg_200[k]["pct_change_of_mean"]
        c1 = sg_200[k]["pct_change_pct_boot_95ci"]
        ax.barh([yi + 0.17], [v1], height=0.31, color=C_TEAL, alpha=0.88, xerr=[[v1 - c1[0]], [c1[1] - v1]], error_kw=dict(lw=0.7, capsize=1.5, ecolor="#0F172A"), label="20% byp. Dir. Always" if yi == 0 else None)
        rows4.append(["4d", "b20_dir_always_200", k, round(v1, 2), round(c1[0], 2), round(c1[1], 2), "pct_change_vs_fixed"])
    ax.set_yticks(ys)
    ax.set_yticklabels([lb for _, lb in sg_map], fontsize=5.1)
    ax.invert_yaxis()
    ax.set_xlim(-58, 16)
    ax.set_xlabel("Subgroup delay change vs fixed (%, N=200)")
    ax.set_title("Movement-class equity (95% pct. boot. CI)", pad=5)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92, edgecolor=C_LGRAY, fontsize=4.3)

    save_fig(fig, "Fig4")
    save_csv(
        OUT_SD / "Source_Data_Fig4.csv",
        ["panel", "scenario_or_arm", "policy_or_edge_or_subgroup", "point_estimate", "ci95_low", "ci95_high", "unit"],
        rows4,
    )


# ======================================================================================
# FIGURE 5: DECISIVE SAME-TARGET, SAME-CLOCK ONLINE BRIDGE & PURE 2x2 FACTORIAL (V10-3!)
# ======================================================================================
def build_fig5() -> None:
    st = load_json(EV10 / "v10_master_statistics.json")
    ipw = load_json(EV10 / "v10_1_slc_holdout_probing_ipw_summary.json")
    mc = load_json(EV10 / "v10_1_multicity_same_clock_summary.json")
    r3_v8 = load_json(EV8 / "v8_r3_faithful_sumo_master_summary.json")
    r3 = st["v10_r3_same_clock_bridge"]
    fc = r3["forecast_and_aci"]["conformal_variants_logreg"]
    f200 = r3["factorial_2x2_single_incident_200"]
    sh = r3["continuous_90min_live_shifts"]

    fig = plt.figure(figsize=(7.25, 7.60))
    gs = GridSpec(3, 2, figure=fig, height_ratios=[1.02, 1.04, 1.02], width_ratios=[1.00, 1.12], wspace=0.33, hspace=0.49)
    rows5: list[list] = []

    # 5a: Online Delayed Mondrian ACI Coverage incl. IPW q=15% Holdout Probe Recovery!
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.14, dy=1.11)
    ipw15 = [r for r in ipw["frontier"]["ipw_unbiased"] if abs(r["q_probe"] - 0.15) < 1e-6][0]["metrics"]
    labels_a = ["Static\n(γ=0)", "Ref. ACI\n(γ=0.02)", "Action-cens.\n(q=0%)", "IPW probe\n(q=15%)"]
    nom_p = [
        100 * fc["static_mondrian_g00"]["test_nominal"]["pos_coverage"],
        100 * fc["delayed_aci_ref_g02"]["test_nominal"]["pos_coverage"],
        100 * fc["delayed_aci_action_censored_g02"]["test_nominal"]["pos_coverage"],
        100 * ipw15["pos_coverage_nom"]["mean"],
    ]
    srg_p = [
        100 * fc["static_mondrian_g00"]["test_surge_15pct"]["pos_coverage"],
        100 * fc["delayed_aci_ref_g02"]["test_surge_15pct"]["pos_coverage"],
        100 * fc["delayed_aci_action_censored_g02"]["test_surge_15pct"]["pos_coverage"],
        100 * ipw15["pos_coverage_surge"]["mean"],
    ]
    all_n = [
        100 * fc["static_mondrian_g00"]["overall"]["neg_coverage"],
        100 * fc["delayed_aci_ref_g02"]["overall"]["neg_coverage"],
        100 * fc["delayed_aci_action_censored_g02"]["overall"]["neg_coverage"],
        100 * ipw15["neg_coverage"]["mean"],
    ]
    keys_a = ["static_mondrian_g00", "delayed_aci_ref_g02", "delayed_aci_action_censored_g02", "ipw_unbiased_q15_mc1000"]
    xc = np.arange(len(labels_a))
    bw = 0.25
    ax.axhline(90.0, color=C_SLATE, lw=0.85, ls="--", label="Target (90%)")
    ax.bar(xc - bw, nom_p, width=bw * 0.92, color=C_BLUE, alpha=0.88, label="Pos. cov. (nominal)")
    ax.bar(xc, srg_p, width=bw * 0.92, color=C_TEAL, alpha=0.92, label="Pos. cov. (+15% surge)")
    ax.bar(xc + bw, all_n, width=bw * 0.92, color=C_AMBER, alpha=0.88, label="Neg. cov. (overall)")
    for i, ka in enumerate(keys_a):
        ax.text(i - bw, nom_p[i] + 0.9, f"{nom_p[i]:.0f}%", ha="center", va="bottom", fontsize=4.0, color=C_BLUE)
        ax.text(i, srg_p[i] + (2.1 if 87 <= srg_p[i] <= 89.2 else 0.9), f"{srg_p[i]:.0f}%", ha="center", va="bottom", fontsize=4.2, fontweight="bold", color=C_TEAL)
        ax.text(i + bw, all_n[i] + 0.9, f"{all_n[i]:.0f}%", ha="center", va="bottom", fontsize=4.1, fontweight="bold" if i >= 2 else "normal", color="#92400E")
        rows5.append(["5a", ka, round(nom_p[i], 2), round(srg_p[i], 2), round(all_n[i], 2), "", "", "percent"])
    ax.set_xticks(xc)
    ax.set_xticklabels(labels_a, fontsize=4.7)
    ax.set_ylim(64, 104)
    ax.set_ylabel("Empirical coverage (%)")
    ax.set_title("SLC 60-s live ACI (AUROC 0.906, +15% surge)", pad=5)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=3.9, ncol=2)

    # 5b: NEW! Randomized Holdout Probing & Horvitz-Thompson IPW Frontier (1,000 MC seeds)
    gs_5b = gs[0, 1].subgridspec(2, 1, height_ratios=[1.22, 0.85], hspace=0.28)
    ax_p1 = fig.add_subplot(gs_5b[0])
    ax_p2 = fig.add_subplot(gs_5b[1], sharex=ax_p1)
    panel_tag(ax_p1, "b", dx=-0.12, dy=1.18)
    qs = [100 * r["q_probe"] for r in ipw["frontier"]["ipw_unbiased"] if r["q_probe"] <= 0.501]
    unw_n = [100 * r["metrics"]["neg_coverage"]["mean"] for r in ipw["frontier"]["unweighted_probe"] if r["q_probe"] <= 0.501]
    ipw_n = [100 * r["metrics"]["neg_coverage"]["mean"] for r in ipw["frontier"]["ipw_unbiased"] if r["q_probe"] <= 0.501]
    ipw_lo = [100 * r["metrics"]["neg_coverage"]["p05"] for r in ipw["frontier"]["ipw_unbiased"] if r["q_probe"] <= 0.501]
    ipw_hi = [100 * r["metrics"]["neg_coverage"]["p95"] for r in ipw["frontier"]["ipw_unbiased"] if r["q_probe"] <= 0.501]
    clp_n = [100 * r["metrics"]["neg_coverage"]["mean"] for r in ipw["frontier"]["ipw_clipped_5"] if r["q_probe"] <= 0.501]
    ax_p1.axhline(90.0, color=C_SLATE, lw=0.75, ls="--", label="Target 90%")
    ax_p1.fill_between(qs, ipw_lo, ipw_hi, color=C_TEAL, alpha=0.14)
    ax_p1.plot(qs, ipw_n, "o-", color=C_TEAL, lw=1.45, ms=3.5, label="IPW (w = 1/q, 5–95th pct.)")
    ax_p1.plot(qs, clp_n, "s--", color=C_NAVY, lw=1.0, ms=2.8, label="Clipped IPW (w ≤ 5)")
    ax_p1.plot(qs, unw_n, "^:", color=C_CORAL, lw=1.25, ms=3.4, label="Unweighted (w = 1)")
    ax_p1.annotate("q=15%: 90.0% (6.6 probes)", xy=(15, 90.0), xytext=(28, 94.3), ha="center", fontsize=3.85, color="#115E59", fontweight="bold",
                   bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.78),
                   arrowprops=dict(arrowstyle="->", lw=0.65, color="#115E59"))
    ax_p1.set_ylim(79.5, 97.5)
    ax_p1.set_ylabel("Neg. cov. (%)", fontsize=5.1)
    ax_p1.set_title("Holdout-probe IPW drift repair (1,000 MC seeds)", pad=4)
    ax_p1.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor=C_LGRAY, fontsize=3.6, ncol=2)
    plt.setp(ax_p1.get_xticklabels(), visible=False)

    d_b0_ipw = [r["mean_delta_vehh"]["b0_SA_WH_Dir_Causal"]["mean"] for r in ipw["frontier"]["ipw_unbiased"] if r["q_probe"] <= 0.501]
    d_b20_ipw = [r["mean_delta_vehh"]["b20_SA_WH_Dir_Causal"]["mean"] for r in ipw["frontier"]["ipw_unbiased"] if r["q_probe"] <= 0.501]
    ax_p2.axhline(0, color=C_SLATE, lw=0.65, ls="--")
    ax_p2.plot(qs, d_b0_ipw, "o-", color=C_NAVY, lw=1.25, ms=3.0, label="0% byp. Dir (q=15%: −7.41)")
    ax_p2.plot(qs, d_b20_ipw, "D-", color=C_AMBER, lw=1.2, ms=2.8, label="20% byp. Dir (forgoes gain)")
    ax_p2.set_ylim(-23, 2)
    ax_p2.set_ylabel("Net Δ veh-h", fontsize=5.0)
    ax_p2.set_xlabel("Random holdout probe probability q on {1} alerts (%)")
    ax_p2.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor=C_LGRAY, fontsize=3.55)
    for r in ipw["frontier"]["ipw_unbiased"]:
        rows5.append(["5b_ipw", f"ipw_q{r['q_probe']:.2f}", r["q_probe"], round(100 * r["metrics"]["neg_coverage"]["mean"], 2), round(100 * r["metrics"]["pos_coverage_surge"]["mean"], 2), r["mean_delta_vehh"]["b0_SA_WH_Dir_Causal"]["mean"], r["mean_delta_vehh"]["b20_SA_WH_Dir_Causal"]["mean"], "pct_and_vehh"])
    for r in ipw["frontier"]["unweighted_probe"]:
        rows5.append(["5b_unw", f"unw_q{r['q_probe']:.2f}", r["q_probe"], round(100 * r["metrics"]["neg_coverage"]["mean"], 2), round(100 * r["metrics"]["pos_coverage_surge"]["mean"], 2), r["mean_delta_vehh"]["b0_SA_WH_Dir_Causal"]["mean"], r["mean_delta_vehh"]["b20_SA_WH_Dir_Causal"]["mean"], "pct_and_vehh"])

    # 5c: Pure 2x2 Bypass x Controller on 200 real registered physical SLC incidents (causal exit!)
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.14, dy=1.10)
    cells_2x2 = [
        ("b0_FixedHold_Causal", "0% byp.\nFixedHold"),
        ("b0_SA_WH_Dir_Causal", "0% byp.\nSA-WH Dir"),
        ("b20_FixedHold_Causal", "20% byp.\nFixedHold"),
        ("b20_SA_WH_Dir_Causal", "20% byp.\nSA-WH Dir"),
    ]
    trigs = [
        ("Always_Meter", "Always meter (200)", C_CORAL),
        ("NoAbstain_AllNonZero_ACI", "No-abstain (73)", C_AMBER),
        ("EqualRate_Prob_MatchedTest", "Equal-rate prob. (43)", C_GRAY),
        ("Delayed_ACI_Ref_g02_1", "Delayed ACI {1} (43)", C_NAVY),
        ("LabelOracle_SameRule", "Label oracle (60)", C_TEAL),
    ]
    x2 = np.arange(len(cells_2x2))
    w2 = 0.155
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for ti, (tk, tl, tc_col) in enumerate(trigs):
        off = (ti - 2.0) * w2
        vs, lo, hi = [], [], []
        for ck, _ in cells_2x2:
            d = f200[ck][tk]["slices"]["all_200"]["vs_baseline_pos_vehh"]
            v, ci = d["diff_mean"], d["diff_mean_pct_boot_95ci"]
            vs.append(v); lo.append(v - ci[0]); hi.append(ci[1] - v)
            rows5.append(["5c", f"{ck}__{tk}", round(v, 3), round(ci[0], 3), round(ci[1], 3), d["diff_median"], f200[ck][tk]["slices"]["all_200"]["n_acted"], "veh_h_per_incident"])
        ax.bar(x2 + off, vs, width=w2 * 0.92, color=tc_col, alpha=0.90, label=tl, yerr=[lo, hi], error_kw=dict(lw=0.62, capsize=1.2, ecolor="#1E293B"))
    ax.set_xticks(x2)
    ax.set_xticklabels([lb for _, lb in cells_2x2], fontsize=4.9)
    ax.set_ylim(-66, 36)
    ax.set_ylabel("Mean Δ delay (veh-h / inc.)")
    ax.set_title("SLC pure 2×2 factorial (200 real blockages)", pad=5)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=3.7, ncol=2)

    # 5d: Continuous 90-min (5,400-s) live-predictor multi-event shifts (40 shifts, 720 runs)
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.10)
    sh_cells = [("b0_FixedHold", "0% byp.\nFixedHold"), ("b0_SA_WH_Dir", "0% byp.\nSA-WH Dir"), ("b20_FixedHold", "20% byp.\nFixedHold"), ("b20_SA_WH_Dir", "20% byp.\nSA-WH Dir")]
    sh_trigs = [
        ("Always_Meter", "Always meter", C_CORAL),
        ("EqualRate_Prob", "Equal-rate prob.", C_GRAY),
        ("Live_Conformal_1", "Live conformal {1}", C_NAVY),
        ("Oracle_TrueLabel", "Label oracle", C_TEAL),
    ]
    xs = np.arange(len(sh_cells))
    ws = 0.185
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for ti, (tk, tl, tc_col) in enumerate(sh_trigs):
        off = (ti - 1.5) * ws
        vs, lo, hi = [], [], []
        for ck, _ in sh_cells:
            d = sh["cells_2x2"][ck][tk]["all_40"]["per_shift_vs_base_vehh"]
            v, ci = d["diff_mean"], d["diff_mean_pct_boot_95ci"]
            vs.append(v); lo.append(v - ci[0]); hi.append(ci[1] - v)
            rows5.append(["5d_agg", f"{ck}__{tk}", round(v, 2), round(ci[0], 2), round(ci[1], 2), round(d["diff_mean"] / 3.0, 2), sh["cells_2x2"][ck][tk]["all_40"]["n_acted_total"], "veh_h_per_shift"])
        ax.bar(xs + off, vs, width=ws * 0.90, color=tc_col, alpha=0.90, label=tl, yerr=[lo, hi], error_kw=dict(lw=0.62, capsize=1.3, ecolor="#1E293B"))
    ax.set_xticks(xs)
    ax.set_xticklabels([lb for _, lb in sh_cells], fontsize=4.9)
    ax.set_ylim(-630, 340)
    ax.set_ylabel("Mean Δ delay (veh-h / shift)")
    ax.set_title("SLC live online 90-min shifts (40 shifts, 720 runs)", pad=5)
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=3.85, ncol=2)

    for srow in sh["per_shift_compact"]:
        rows5.append(["5d_shift_raw", f"shift_{srow['shift_id']}_{srow['regime']}", srow["b0_base_vehh"], srow["b0_SA_WH_Dir_Always_Meter_vehh"], srow["b0_SA_WH_Dir_Live_Conformal_1_vehh"], srow["b0_SA_WH_Dir_Oracle_TrueLabel_vehh"], srow["b20_SA_WH_Dir_Live_Conformal_1_vehh"], "veh_h_per_shift_oracle_included"])

    # 5e: NEW! Three-City Same-Target, Same-Clock 60-s Online Transfer (Paris 870 + BCN IMD 1,875 + SLC 1,397 vph!)
    ax = fig.add_subplot(gs[2, 0])
    panel_tag(ax, "e", dx=-0.14, dy=1.10)
    par_cf = mc["cities"]["paris_bsg_osm"]["counterfactuals_100_test"]
    bcn_cf = mc["cities"]["barcelona_imd_1875"]["counterfactuals_100_test"]
    city_grps = [
        ("Paris 0%\n(870 vph)", par_cf["b0_SA_WH_Causal"]["Always_Meter"], par_cf["b0_SA_WH_Causal"]["Delayed_ACI_Ref_1"], par_cf["b0_NoHold_Causal"]["Always_Meter"]),
        ("Paris 20%\n(AUC 0.83)", par_cf["b20_SA_WH_Causal"]["Always_Meter"], par_cf["b20_SA_WH_Causal"]["Delayed_ACI_Ref_1"], par_cf["b20_NoHold_Causal"]["Always_Meter"]),
        ("BCN 0%\n(1,875 IMD)", bcn_cf["b0_SA_WH_Causal"]["Always_Meter"], bcn_cf["b0_SA_WH_Causal"]["Delayed_ACI_Ref_1"], bcn_cf["b0_NoHold_Causal"]["Always_Meter"]),
        ("BCN 20%\n(AUC 0.74)", bcn_cf["b20_SA_WH_Causal"]["Always_Meter"], bcn_cf["b20_SA_WH_Causal"]["Delayed_ACI_Ref_1"], bcn_cf["b20_NoHold_Causal"]["Always_Meter"]),
        ("SLC 0%\n(1,397 vph)", f200["b0_SA_WH_Dir_Causal"]["Always_Meter"]["slices"]["all_200"]["vs_baseline_pos_vehh"], f200["b0_SA_WH_Dir_Causal"]["Delayed_ACI_Ref_g02_1"]["slices"]["all_200"]["vs_baseline_pos_vehh"], f200["b0_FixedHold_Causal"]["Always_Meter"]["slices"]["all_200"]["vs_baseline_pos_vehh"]),
        ("SLC 20%\n(AUC 0.91)", f200["b20_SA_WH_Dir_Causal"]["Always_Meter"]["slices"]["all_200"]["vs_baseline_pos_vehh"], f200["b20_SA_WH_Dir_Causal"]["Delayed_ACI_Ref_g02_1"]["slices"]["all_200"]["vs_baseline_pos_vehh"], f200["b20_FixedHold_Causal"]["Always_Meter"]["slices"]["all_200"]["vs_baseline_pos_vehh"]),
    ]
    def _pct_and_ci(d: dict) -> tuple[float, float, float]:
        if "pct_mean" in d:
            return d["pct_mean"], d["pct_ci95"][0], d["pct_ci95"][1]
        return d["pct_change_of_mean"], d["pct_change_pct_boot_95ci"][0], d["pct_change_pct_boot_95ci"][1]
    xe = np.arange(len(city_grps))
    we = 0.25
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for si, (sl, scol) in enumerate((("SA-WH Always", C_TEAL), ("SA-WH ACI {1}", C_NAVY), ("NoHold / FixedHold", C_CORAL))):
        vs, lo, hi = [], [], []
        for gi, g in enumerate(city_grps):
            pm, p0, p1 = _pct_and_ci(g[si + 1])
            vs.append(pm); lo.append(max(0.0, pm - p0)); hi.append(max(0.0, p1 - pm))
            rows5.append(["5e", f"{g[0].splitlines()[0]}__{sl}", round(pm, 2), round(p0, 2), round(p1, 2), "", "", "pct_change_vs_fixed"])
        ax.bar(xe + (si - 1) * we, vs, width=we * 0.90, color=scol, alpha=0.90, label=sl, yerr=[lo, hi], error_kw=dict(lw=0.58, capsize=1.1, ecolor="#1E293B"))
    ax.set_xticks(xe)
    ax.set_xticklabels([g[0] for g in city_grps], fontsize=4.2)
    ax.set_ylim(-38, 22)
    ax.set_ylabel("Mean Δ delay vs fixed (%)")
    ax.set_title("Three-city same-clock transfer (6,620 runs)", pad=5)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92, edgecolor=C_LGRAY, fontsize=3.7, ncol=2)

    # 5f: Three-City Block Spacing Summary WITH 95% CIs (incl. BCN IMD 1,875!)
    ax = fig.add_subplot(gs[2, 1])
    panel_tag(ax, "f", dx=-0.12, dy=1.10)
    rb = r3_v8["results_by_bucket"]
    t2a = st["v10_r2"]["v10_2a_movement_level_pressure"]
    L_vals = np.array([113.0, 151.2, 402.0])
    frz_y, frz_lo, frz_hi = [], [], []
    for bk in ("suite_b_faithful_osm__paris_bsg_osm__div_b1_20", "suite_barcelona_oos__barcelona_eixample_osm__div_b1_20", "suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"):
        pv = rb[bk]["policies"]["SA_WH"]["common_od_vs_baseline"]
        frz_y.append(pv["ens_pct"]); frz_lo.append(pv["ens_pct"] - pv["ens_pct_ci95"][0]); frz_hi.append(pv["ens_pct_ci95"][1] - pv["ens_pct"])
    fh_y, fh_lo, fh_hi = [], [], []
    for bk in ("suite_b_faithful_osm__paris_bsg_osm__div_b1_20", "suite_barcelona_oos__barcelona_eixample_osm__div_b1_20", "suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"):
        pv = rb[bk]["policies"]["Upstream_FixedHold"]["common_od_vs_baseline"]
        fh_y.append(pv["ens_pct"]); fh_lo.append(pv["ens_pct"] - pv["ens_pct_ci95"][0]); fh_hi.append(pv["ens_pct_ci95"][1] - pv["ens_pct"])
    gr_y, gr_lo, gr_hi = [], [], []
    for sc in ("paris_bsg_osm", "barcelona_eixample_osm", "slc_700e_sb_osm"):
        px = t2a[sc]["div_b1_20"]["policies"]["Gregoire_2015_CA_BP_IncAware_Exact"]["pos_excess_vehh"]
        gr_y.append(px["pct_change_of_mean"]); gr_lo.append(px["pct_change_of_mean"] - px["pct_change_pct_boot_95ci"][0]); gr_hi.append(px["pct_change_pct_boot_95ci"][1] - px["pct_change_of_mean"])

    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    ax.axvspan(80, 140, color="#FEE2E2", alpha=0.35, zorder=0)
    ax.axvspan(140, 260, color="#FEF3C7", alpha=0.35, zorder=0)
    ax.axvspan(260, 440, color="#CCFBF1", alpha=0.32, zorder=0)
    ax.errorbar(L_vals - 6, gr_y, yerr=[gr_lo, gr_hi], fmt="s:", color=C_AMBER, lw=1.0, ms=4.0, capsize=1.9, label="Grégoire exact inc-aware (20% byp.)")
    ax.errorbar(L_vals, frz_y, yerr=[frz_lo, frz_hi], fmt="o-", color=C_NAVY, lw=1.2, ms=4.2, capsize=1.9, label="SA-WH frozen (360-s, 20% byp.)")
    ax.errorbar(L_vals + 6, fh_y, yerr=[fh_lo, fh_hi], fmt="D-", color=C_TEAL, lw=1.2, ms=4.2, capsize=1.9, label="FixedHold (360-s, 20% byp.)")
    pv_cal = rb["suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20_devcal"]["policies"]["SA_WH"]["common_od_vs_baseline"]
    ax.errorbar([412], [pv_cal["ens_pct"]], yerr=[[pv_cal["ens_pct"] - pv_cal["ens_pct_ci95"][0]], [pv_cal["ens_pct_ci95"][1] - pv_cal["ens_pct"]]], fmt="*", color=C_PURPLE, ms=6.8, capsize=1.9, label="SLC SA-WH calibrated (unconnected)")
    bcn_f3 = mc["bcn_fixed360_imd"]["by_city_bypass"]["barcelona_imd_1875_b20"]["policies"]["NoHold_Causal"]
    ax.errorbar([162], [bcn_f3["pct_mean"]], yerr=[[bcn_f3["pct_mean"] - bcn_f3["pct_ci95"][0]], [bcn_f3["pct_ci95"][1] - bcn_f3["pct_mean"]]], fmt="v", color="#DC2626", ms=4.6, capsize=1.9, label="BCN IMD 1,875 NoHold (+29.9%)")
    pv_nh = rb["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["policies"]["Upstream_NoHold"]["common_od_vs_baseline"]
    ax.errorbar([160], [pv_nh["ens_pct"]], yerr=[[pv_nh["ens_pct"] - pv_nh["ens_pct_ci95"][0]], [pv_nh["ens_pct_ci95"][1] - pv_nh["ens_pct"]]], fmt="^", color=C_CORAL, ms=4.6, capsize=1.9, label="BCN 1,350 NoHold (post-hoc, −0.73%)")
    ax.text(113, -57, "Paris\n(113 m)", ha="center", fontsize=4.4, color="#991B1B", fontweight="bold")
    ax.text(158, -57, "Barcelona\n(151 m)", ha="center", fontsize=4.4, color="#92400E", fontweight="bold")
    ax.text(366, -57, "SLC\n(402 m)", ha="center", fontsize=4.4, color="#115E59", fontweight="bold")
    ax.set_xlim(82, 438)
    ax.set_ylim(-64, 92)
    ax.set_xlabel("Evaluated corridor block spacing $L$ (m)")
    ax.set_ylabel("Delay change vs fixed (%, 95% CI)")
    ax.set_title("Three-city spacing & demand-regime sensitivity", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=3.6)
    for city_n, lv, fy, fl, fh_e, hy, hl, hh in zip(("Paris", "Barcelona", "SLC"), L_vals, frz_y, frz_lo, frz_hi, fh_y, fh_lo, fh_hi):
        rows5.append(["5f", f"{city_n}_SA_WH_frozen", lv, round(fy, 2), round(fy - fl, 2), round(fy + fh_e, 2), "", "m_and_pct"])
        rows5.append(["5f", f"{city_n}_FixedHold", lv, round(hy, 2), round(hy - hl, 2), round(hy + hh, 2), "", "m_and_pct"])
    rows5.append(["5f", "SLC_SA_WH_devcal_unconnected", 402.0, pv_cal["ens_pct"], pv_cal["ens_pct_ci95"][0], pv_cal["ens_pct_ci95"][1], "", "m_and_pct"])
    rows5.append(["5f", "BCN_IMD1875_NoHold_360s", 151.2, bcn_f3["pct_mean"], bcn_f3["pct_ci95"][0], bcn_f3["pct_ci95"][1], "", "m_and_pct"])
    rows5.append(["5d", "Barcelona_NoHold_posthoc", 151.2, pv_nh["ens_pct"], pv_nh["ens_pct_ci95"][0], pv_nh["ens_pct_ci95"][1], "", "m_and_pct"])

    # Also export all 200 single-incident test records into Source_Data_Fig5.csv for 100% un-subsampled reproducibility!
    for ir in r3["per_incident_200_compact"]:
        rows5.append(["5b_inc_raw", f"inc_{ir['inc_id']}_{ir['regime']}_y{ir['y_true_065']}", ir["b0_base_vehh"], ir["b0_sd_causal_vehh"], ir["b20_base_vehh"], ir["b20_sd_causal_vehh"], ir["p_lr"], "veh_h_per_incident"])

    save_fig(fig, "Fig5")
    save_csv(
        OUT_SD / "Source_Data_Fig5.csv",
        ["panel", "series_or_episode_id", "primary_value", "ci95_low_or_always_vehh", "ci95_high_or_conformal_vehh", "median_or_oracle_vehh", "count_or_prob_aux", "unit"],
        rows5,
    )


# ======================================================================================
# FIGURE 6: Boeing (2025)-Aligned 40-City Global OSM Triple-Scale Morphology Atlas
# ======================================================================================
def build_fig6() -> None:
    om = load_json(EV10 / "v10_r1_40city_boeing_morphology.json")
    land = gpd.read_file(LAND_GEOJSON)
    cities = om["cities"]
    by_id = {c["city_id"]: c for c in cities}

    fig = plt.figure(figsize=(7.25, 5.70))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.10, 1.22], width_ratios=[1.22, 0.96], wspace=0.36, hspace=0.35)
    rows6: list[list] = []

    bcol = {"Band_I_lt_140m": C_CORAL, "Band_II_140_260m": C_AMBER, "Band_III_ge_260m": C_TEAL, "Insufficient": C_GRAY}

    # 6a: World map of ALL 40/40 strictly clipped 4x4 km cores
    ax = fig.add_subplot(gs[0, :])
    panel_tag(ax, "a", dx=-0.065, dy=1.08)
    ax.set_facecolor("#F8FAFC")
    land.plot(ax=ax, color="#E2E8F0", edgecolor="#CBD5E1", linewidth=0.45, zorder=1)
    for c in cities:
        maj = c["major_arterial_crossings"]
        all_c = c["all_arterial_crossings"]
        sig_c = c["mapped_signal_spacing"]
        col = bcol[maj["dominant_band"]]
        sz = np.clip(22.0 + 0.13 * min(maj["median_L_m"], 600.0), 26.0, 102.0)
        if c["sumo_anchor"]:
            ax.scatter(c["lon"], c["lat"], s=sz + 50, facecolor="none", edgecolor=C_NAVY, linewidth=1.6, zorder=4)
            ax.scatter(c["lon"], c["lat"], s=sz, color=col, edgecolor="white", linewidth=0.7, zorder=5)
        else:
            ax.scatter(c["lon"], c["lat"], s=sz, color=col, alpha=0.90, edgecolor="white", linewidth=0.55, zorder=3)
        rows6.append([
            "6a", c["city_id"], c["name"], c["region"], c["lat"], c["lon"],
            all_c["median_L_m"], sig_c["median_L_m"] if sig_c["median_L_m"] is not None else "NA",
            maj["median_L_m"], all_c["n_blocks"], sig_c["n_blocks"], maj["n_blocks"],
            all_c["n_overpass_splits_added"], int(c["sumo_anchor"]), "meters_and_count",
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
        ax.annotate(lbl, xy=(c["lon"], c["lat"]), xytext=(dx, dy), textcoords="offset points", fontsize=4.6 if is_anc else 4.1, fontweight="bold" if is_anc else "normal", color=C_NAVY if is_anc else "#1E293B", arrowprops=dict(arrowstyle="-", color=C_NAVY if is_anc else "#94A3B8", lw=0.6 if is_anc else 0.42, shrinkA=0, shrinkB=2.4), zorder=6)

    legs = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_CORAL, markeredgecolor="white", ms=5.0, label="Band I: <140 m (2/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_AMBER, markeredgecolor="white", ms=5.0, label="Band II: 140–260 m (18/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_TEAL, markeredgecolor="white", ms=5.0, label="Band III: ≥260 m (20/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="white", markeredgecolor=C_NAVY, markeredgewidth=1.4, ms=5.6, label="SUMO anchor (*)"),
    ]
    ax.legend(handles=legs, loc="lower left", frameon=True, facecolor="white", framealpha=0.95, edgecolor=C_LGRAY, fontsize=4.2, ncol=2)
    ax.set_xlim(-136, 180); ax.set_ylim(-55, 67)
    ax.set_xticks([-120, -60, 0, 60, 120]); ax.set_xticklabels(["120°W", "60°W", "0°", "60°E", "120°E"], fontsize=5.2)
    ax.set_yticks([-30, 0, 30, 60]); ax.set_yticklabels(["30°S", "0°", "30°N", "60°N"], fontsize=5.2)
    ax.set_title("Global 40-city OSM geometric projection (4×4 km clipped, 911 overpass splits, major crossings)", pad=5)

    # 6b: TRIPLE-SCALE dumbbell (L_all circle, L_sig triangle, L_major diamond!)
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "b", dx=-0.16, dy=1.08)
    pick_ids = [
        "houston", "chicago", "london", "rome", "new_york", "paris", "barcelona",
        "sydney", "tokyo", "san_francisco", "berlin", "cairo", "mexico_city",
        "shanghai", "bangkok", "beijing", "los_angeles", "shenzhen", "salt_lake_city", "seoul",
    ]
    picked = [by_id[cid] for cid in pick_ids]
    ys = np.arange(len(picked))
    ax.axvspan(40, 140, color="#FEE2E2", alpha=0.40, zorder=0)
    ax.axvspan(140, 260, color="#FEF3C7", alpha=0.40, zorder=0)
    ax.axvspan(260, 640, color="#CCFBF1", alpha=0.35, zorder=0)
    ax.axvline(140, color=C_CORAL, lw=0.7, ls="--", alpha=0.7)
    ax.axvline(260, color=C_TEAL, lw=0.7, ls="--", alpha=0.7)
    for yi, c in enumerate(picked):
        la = c["all_arterial_crossings"]["median_L_m"]
        ls_v = c["mapped_signal_spacing"]["median_L_m"]
        lm = c["major_arterial_crossings"]["median_L_m"]
        col = bcol[c["major_arterial_crossings"]["dominant_band"]]
        ax.plot([la, lm], [yi, yi], color=col, lw=1.3 if c["sumo_anchor"] else 0.9, alpha=0.85, zorder=2)
        ax.scatter([la], [yi], s=16, facecolor="white", edgecolor=C_SLATE, linewidth=0.8, zorder=3, label="$L_{\\mathrm{all}}$" if yi == 0 else None)
        if ls_v is not None:
            ax.scatter([ls_v], [yi], s=14, marker="^", facecolor=C_BLUE, edgecolor="white", linewidth=0.35, zorder=3.5, label="$L_{\\mathrm{sig}}$ (OSM signals)" if yi == 0 else None)
        ax.scatter([lm], [yi], s=24 if c["sumo_anchor"] else 19, marker="D", color=col, edgecolor=C_NAVY if c["sumo_anchor"] else "white", linewidth=0.75 if c["sumo_anchor"] else 0.35, zorder=4, label="$L_{\\mathrm{major}}$" if yi == 0 else None)
        rows6.append(["6b", c["city_id"], c["name"], c["region"], c["lat"], c["lon"], la, ls_v if ls_v is not None else "NA", lm, c["all_arterial_crossings"]["n_blocks"], c["mapped_signal_spacing"]["n_blocks"], c["major_arterial_crossings"]["n_blocks"], c["all_arterial_crossings"]["n_overpass_splits_added"], int(c["sumo_anchor"]), "meters"])
    ax.set_yticks(ys)
    ax.set_yticklabels([f"{c['name']}*" if c["sumo_anchor"] else c["name"] for c in picked], fontsize=4.9)
    for tl, c in zip(ax.get_yticklabels(), picked):
        if c["sumo_anchor"]:
            tl.set_fontweight("bold"); tl.set_color(C_NAVY)
    ax.set_xlim(45, 635); ax.set_ylim(-0.7, len(picked) + 0.6)
    ax.set_xlabel("Median arterial block spacing $L$ (m; excl. JHB 1,022 m)")
    ax.set_title("Triple-scale shift: $L_{\\mathrm{all}}$ → $L_{\\mathrm{sig}}$ → $L_{\\mathrm{major}}$", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=4.2)

    # 6c: Continental Band Shares — BOTH City Equal-Weight (solid) & Block-Pooled (hatched)!
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "c", dx=-0.18, dy=1.08)
    reg_order = ["Europe", "Oceania", "North America", "Latin America", "Asia", "Africa"]
    rs = om["regional_summary"]
    yr = np.arange(len(reg_order))
    h_r = 0.25
    for i, reg in enumerate(reg_order):
        rv = rs[reg]
        # Top bar: L_all equal-city; middle: L_major equal-city; bottom: L_major block-pooled!
        for off, sh_d, alpha_v, hatch_v, tag_s in (
            (-h_r, rv["all_city_equal_weight_shares"], 0.48, None, "all_city_eq"),
            (0.0, rv["major_city_equal_weight_shares"], 0.92, None, "major_city_eq"),
            (h_r, rv["major_block_pooled_shares"], 0.78, "///", "major_blk_pool"),
        ):
            p1, p2, p3 = 100 * sh_d["lt_140m"], 100 * sh_d["140_to_260m"], 100 * sh_d["ge_260m"]
            ax.barh([i + off], [p1], height=h_r * 0.90, color=C_CORAL, alpha=alpha_v, hatch=hatch_v, edgecolor="white", lw=0.3)
            ax.barh([i + off], [p2], left=[p1], height=h_r * 0.90, color=C_AMBER, alpha=alpha_v, hatch=hatch_v, edgecolor="white", lw=0.3)
            ax.barh([i + off], [p3], left=[p1 + p2], height=h_r * 0.90, color=C_TEAL, alpha=alpha_v, hatch=hatch_v, edgecolor="white", lw=0.3)
            rows6.append(["6c", f"{reg}_{tag_s}", reg, reg, "", "", round(p1, 2), round(p2, 2), round(p3, 2), rv["n_cities"], "", "", "", "", "percent_share"])
    ax.set_yticks(yr)
    ax.set_yticklabels([f"{r}\n(n={rs[r]['n_cities']})" for r in reg_order], fontsize=4.9)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share in spacing bands I / II / III (%)")
    ax.set_title("Regional shares: $L_{\\mathrm{all}}$ (top), $L_{\\mathrm{maj}}$ eq. (mid), pooled (bot.)", fontsize=6.1, pad=5)
    from matplotlib.patches import Patch
    p_leg = [
        Patch(fc=C_CORAL, label="<140 m"),
        Patch(fc=C_AMBER, label="140–260 m"),
        Patch(fc=C_TEAL, label="≥260 m"),
        Patch(fc="#94A3B8", alpha=0.48, label="$L_{\\mathrm{all}}$ eq."),
        Patch(fc="#94A3B8", hatch="///", ec="white", label="$L_{\\mathrm{maj}}$ pooled"),
    ]
    ax.legend(handles=p_leg, loc="lower center", bbox_to_anchor=(0.5, -0.34), ncol=3, frameon=False, fontsize=4.1)

    save_fig(fig, "Fig6")
    save_csv(
        OUT_SD / "Source_Data_Fig6.csv",
        ["panel", "city_or_region_id", "name", "region", "lat_deg", "lon_deg", "L_all_or_bandI_pct", "L_sig_or_bandII_pct", "L_major_or_bandIII_pct", "n_blocks_all_or_cities", "n_blocks_sig", "n_blocks_major", "n_overpass_splits", "is_sumo_anchor", "unit"],
        rows6,
    )


def write_source_data_dictionary() -> None:
    dict_rows = [
        ["Source_Data_Fig1.csv", "panel", "Figure panel identifier (`1a`, `1b_trace`, `1b_cycles`, `1c`, `1d`)", "categorical"],
        ["Source_Data_Fig1.csv", "x_or_dev_value", "Time coordinate (`1a`/`1b_trace`), session (`1b_cycles`), weighted diff pp (`1c`), or May 1-18 matched-inflow RMSE (`1d`)", "see `unit` col"],
        ["Source_Data_Fig1.csv", "y_or_conf_value", "Distance (`1a`/`1b_trace`), section ID (`1b_cycles`), CI low (`1c`), or May 21-31 matched-inflow RMSE (`1d`)", "see `unit` col"],
        ["Source_Data_Fig2.csv", "incident_rate_or_phi", "Bin center Phi (`2a`) or incident/closure congestion rate (`2b`/`2c`)", "dimensionless or %"],
        ["Source_Data_Fig2.csv", "placebo_rate_or_sow", "Bin center s/w (`2a`) or matched incident-free comparison rate (`2b`/`2c`)", "dimensionless or %"],
        ["Source_Data_Fig2.csv", "rate_ratio_or_shadow_pct", "Broad shadow rate % (`2a`) or real/placebo rate ratio (`2b_uncond`/`2c`) incl. Paris narrow-shadow reversal", "% or ratio"],
        ["Source_Data_Fig3.csv", "metric_1..metric_4", "Loop washout FNR / platoon FPR / matched FNR (`NA` when 0/0) / denominator (`3a_ngsim`); UDOT RMSE & Pearson r (`3a_udot`); AUROC & sharp bounds & ECE (`3b`); daily coverage & abstention (`3c`); abstention & PPV & pos cov & matched PPV* (`3d`)", "see `unit` col"],
        ["Source_Data_Fig4.csv", "point_estimate, ci95_low, ci95_high", "Peak edge occupancy 0-1 (`4a`) or paired % change in Common-OD excess travel time vs fixed with 10,000-resample percentile bootstrap 95% CI (`4b`, `4c`, `4d`)", "see `unit` col"],
        ["Source_Data_Fig5.csv", "primary_value..count_or_prob_aux", "ACI coverage incl. IPW q=15% (`5a`); 1,000-MC holdout-probing IPW & unweighted frontier (`5b_ipw`/`5b_unw`); SLC 200-incident 2x2 factorial (`5c`/`5b_inc_raw`); SLC 40-shift 90-min shifts (`5d_agg`/`5d_shift_raw`); 3-city same-clock transfer (`5e`); 3-city spacing & BCN IMD 1,875 sensitivity (`5f`)", "see `unit` col"],
        ["Source_Data_Fig6.csv", "L_all/L_sig/L_major_or_band*", "Median arterial spacing (m) across all crossings, mapped OSM traffic signals (`NA` if insufficient), and major crossings (`6a`/`6b`), or continental band shares % for equal-city & block-pooled (`6c`)", "m or %"],
    ]
    save_csv(OUT_SD / "Source_Data_Dictionary.csv", ["file", "column_group", "description", "unit_note"], dict_rows)
    print("Generated Source_Data_Dictionary.csv", flush=True)


def main() -> int:
    set_nature_style()
    build_fig1()
    build_fig2()
    build_fig3()
    build_fig4()
    build_fig5()
    build_fig6()
    write_source_data_dictionary()
    print("ALL 6 v10.1 figures + un-subsampled Source Data + Dictionary generated cleanly!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
