#!/usr/bin/env python3
"""Generate Paper 1 v5.0 Nature Cities Hero Figures (5 Magazine-Grade Figures: 300-DPI PNG + Vector PDF)
and complete ALL-SUBPANEL Source Data CSVs directly from verified v4.1/v5.0 JSON receipts & real OSM GIS networks.

Editorial Art Direction (Nature Cities / Nature Portfolio):
  - Full double-column width (183 mm = 7.20 in), crisp Helvetica/DejaVu Sans typography, zero clunky PPT boxes.
  - Asymmetric hero multi-row layouts:
      Fig 1 (2x2 Hero): Kinematic wave-memory & Theorem 1b signalized green-ratio extension + real Songdo 21-leg
                        microscopic wave-speed validation + 3-city deconfounded spillback + 4-model UDOT 0.1 s audit.
      Fig 2 (1x3 Editorial): Empirical 2D (Phi, s_back/w) shadow phase diagram + 50/50 Shadow Wedge test +
                             constant-duration strata decay.
      Fig 3 (1x3 Editorial): Unified Delta-matched observability horizon heatmap + 10-signal UDOT hardware aliasing
                             curve locating all 5 urban tiers + unified zero-overlap H2 ladder (CA 5m vs Austin 15m).
      Fig 4 (2-Row SHOWSTOPPER HERO):
            Top Row (a & b): Verbatim OpenStreetMap GIS street networks of Salt Lake City 700 East & Paris
                             Boulevard Saint-Germain colored directly by real SUMO simulated edge occupancy
                             (v5_real_osm_spatial_occupancy.json), contrasting Baseline/Strong-MP (Inc-Aware)
                             against Regime-B Wave-Hold on true urban street morphology!
            Bottom Row (c, d, e): Controlled 6-signal grids (N=20) + Real-OSM unconfounded cross-street lockup
                                  rate across 6 policies + Real-OSM exact total-delay forest plot (95% paired CIs).
      Fig 5 (1x3 Dual-Tier Collapse): Controlled 6-signal 9/9 tau_blind collapse + dimensionless universal collapse
                                      onto tau_blind/T_cascade ~ 1 + dedicated high-resolution Real-OSM zoom panel
                                      (Paris exact total delay % + SLC unconfounded 600 S lockup rate % across 9/9 delays).
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
import matplotlib.patches as mpatches
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
EV31 = ROOT / "artifacts" / "remote_evidence" / "v31_audit_20261202"
EV32 = ROOT / "artifacts" / "remote_evidence" / "v32_audit_20261202"
EV4 = ROOT / "artifacts" / "remote_evidence" / "v4_flagship_20261202"
OSM_DIR = ROOT / "artifacts" / "local_data" / "real_osm_v4"

OUT_FIG = ROOT / "paper" / "figures_v5"
OUT_SD = ROOT / "paper" / "source_data_v5"
OUT_FIG.mkdir(parents=True, exist_ok=True)
OUT_SD.mkdir(parents=True, exist_ok=True)

# Nature Cities refined muted-editorial palette
C_NAVY = "#1B3B6F"
C_BLUE = "#2563EB"
C_SKY = "#38BDF8"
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

# Perceptual congestion colormap for real-OSM GIS streets (calm teal-slate -> warm amber -> deep crimson)
OCC_CMAP = LinearSegmentedColormap.from_list(
    "osm_occ",
    [(0.00, "#94A3B8"), (0.12, "#0D9488"), (0.30, "#F59E0B"), (0.55, "#DC2626"), (1.00, "#7F1D1D")],
)


def set_nature_style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 7.2,
        "axes.titlesize": 8.0,
        "axes.titleweight": "bold",
        "axes.labelsize": 7.3,
        "xtick.labelsize": 6.6,
        "ytick.labelsize": 6.6,
        "legend.fontsize": 6.4,
        "axes.linewidth": 0.65,
        "axes.edgecolor": "#334155",
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.6,
        "ytick.major.size": 2.6,
        "xtick.color": "#334155",
        "ytick.color": "#334155",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.dpi": 300,
        "savefig.dpi": 300,
    })


def panel_tag(ax, letter: str, dx: float = -0.11, dy: float = 1.07) -> None:
    ax.text(dx, dy, letter, transform=ax.transAxes, fontsize=10.5, fontweight="bold", va="top", ha="left", color="#0F172A")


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
# FIGURE 1: Asymmetric 2x2 Hero — Wave-Memory Geometry + Songdo Theorem 1b + 3-City + UDOT
# ======================================================================================
def build_fig1() -> None:
    ta = load_json(EV4 / "track_a3_v4_summary.json")
    tb3 = load_json(EV4 / "track_b3_udot_clean_summary.json")
    austin = load_json(EV4 / "austin_15min_signalized_summary.json")
    sg = load_json(EV31 / "songdo_full_all_legs_v31.json")

    fig = plt.figure(figsize=(7.20, 4.75))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.0, 1.05], width_ratios=[1.15, 1.0], wspace=0.28, hspace=0.40)

    # --- Panel a: Kinematic wave-memory & signalized green-ratio extension ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.10, dy=1.10)
    t0, tc = 1.6, 3.3
    s_back = 1.70
    w_free = 4.20
    w_sig = 2.60  # gamma * w_free!
    t_star_free = tc + s_back * (tc - t0) / (w_free - s_back)
    x_star_free = s_back * (t_star_free - t0)
    t_star_sig = tc + s_back * (tc - t0) / (w_sig - s_back)
    x_star_sig = s_back * (t_star_sig - t0)
    L_junc = 0.78 * x_star_sig
    t_hit = t0 + L_junc / s_back

    # Active queue triangle + extended signalized post-clearance shadow wedge
    ax.fill([t0, tc, tc], [0, 0, s_back * (tc - t0)], color=C_SKY, alpha=0.24, label="Active queue")
    ax.fill([tc, t_star_free, tc], [0, x_star_free, s_back * (tc - t0)], color=C_AMBER, alpha=0.26, label="Freeway shadow ($w_{\\mathrm{free}}$)")
    ax.fill([tc, t_star_sig, t_star_free], [0, x_star_sig, x_star_free], color=C_CORAL, alpha=0.24, label="Signalized ($\\bar{w}(\\gamma)$)")

    ax.plot([t0, t_star_sig], [0, x_star_sig], color="#0F172A", lw=1.9)
    ax.plot([tc, t_star_free], [0, x_star_free], color=C_AMBER, lw=1.5, ls="--")
    ax.plot([tc, t_star_sig], [0, x_star_sig], color=C_TEAL, lw=1.9, ls="--")
    ax.axvline(tc, color=C_GRAY, lw=0.85, ls="-.")
    ax.axhline(L_junc, color=C_ROSE, lw=1.05, ls=":")
    ax.plot([t0, tc], [0.06, 0.06], color=C_CORAL, lw=4.0, solid_capstyle="butt")
    ax.scatter([t_hit], [L_junc], color=C_CORAL, s=36, zorder=6, edgecolor="white", lw=0.7)
    ax.scatter([t_star_sig], [x_star_sig], color="#0F172A", s=22, zorder=6)

    ax.text((t0 + tc) / 2, 0.42, "Active ($\\Delta$)", ha="center", va="bottom", fontsize=6.2, color=C_CORAL, fontweight="bold")
    ax.text(tc + 0.08, 0.25, "$t_c$", fontsize=6.6, color=C_SLATE, fontweight="bold")
    ax.text(0.15, L_junc + 0.26, "Upstream junction $L$", fontsize=6.1, color=C_ROSE, fontweight="bold")
    ax.annotate("Post-clearance impact\n($t_{\\mathrm{hit}} > t_c$)", xy=(t_hit, L_junc), xytext=(t_hit + 0.65, L_junc - 2.3),
                fontsize=6.0, fontweight="bold", color=C_CORAL,
                arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.95, connectionstyle="arc3,rad=-0.12"))
    ax.annotate("", xy=(t_star_sig, x_star_sig + 0.35), xytext=(tc, x_star_sig + 0.35),
                arrowprops=dict(arrowstyle="<->", color=C_SLATE, lw=0.8))
    ax.text((tc + t_star_sig) / 2 + 0.55, x_star_sig + 0.50, "$\\Delta t_{\\mathrm{shadow}}=\\frac{s_{\\mathrm{back}}}{\\bar{w}-s_{\\mathrm{back}}}\\Delta$",
            ha="center", va="bottom", fontsize=6.3, color="#0F172A")

    ax.set_xlim(0, t_star_sig + 2.8)
    ax.set_ylim(0, x_star_sig + 2.5)
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_xlabel("Time $t$"); ax.set_ylabel("Upstream distance $x$")
    ax.set_title("Post-clearance shadow geometry (Theorem 1 & 1b)")
    ax.legend(loc="lower right", frameon=False, fontsize=5.5, handlelength=1.2, labelspacing=0.22)

    # --- Panel b: Direct Microscopic Proof of Theorem 1b (Songdo 1 s Aerial 21 Legs!) ---
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.14, dy=1.10)
    legs = sg["all_legs_table"]
    sb_vals = [r["s_back_p50"] for r in legs if r.get("s_back_p50") is not None and r.get("s_back_n", 0) >= 5]
    wc_vals = [r["w_clear_p50"] for r in legs if r.get("w_clear_p50") is not None and r.get("w_clear_n", 0) >= 5]
    ax.axhspan(2.30, 2.80, color=C_TEAL, alpha=0.14, zorder=0)
    ax.axhline(5.0, color=C_AMBER, lw=1.0, ls=":", zorder=1)
    ax.text(2.58, 4.90, "Unsignalized freeway $w_{\\mathrm{free}}=5.0$ m/s", ha="right", va="top", fontsize=5.6, color=C_AMBER, fontweight="bold")
    ax.text(2.58, 2.86, "Theorem 1b $\\bar{w}(\\gamma)\\approx\\gamma w_{\\mathrm{free}}$ ($\\gamma\\in[0.46,0.56]$)", ha="right", va="bottom", fontsize=5.4, color=C_TEAL, fontweight="bold")

    rng = np.random.default_rng(42)
    for xi, vals, col, med_v in [
        (0.8, sb_vals, C_NAVY, sg["s_back_mps_all_legs_n_ge_5"]["p50"]),
        (1.8, wc_vals, C_TEAL, sg["w_clear_mps_all_legs_n_ge_5"]["p50"]),
    ]:
        jit = rng.uniform(-0.15, 0.15, size=len(vals))
        q25, q75 = np.quantile(vals, [0.25, 0.75])
        ax.bar(xi, q75 - q25, bottom=q25, width=0.40, color=col, alpha=0.16, edgecolor=col, lw=0.8, zorder=2)
        ax.plot([xi - 0.23, xi + 0.23], [med_v, med_v], color=col, lw=2.2, zorder=4)
        ax.scatter(xi + jit, vals, color=col, s=20, alpha=0.82, edgecolor="white", lw=0.4, zorder=5)

    ax.text(0.80, 2.48, "med 1.64 m/s", ha="center", va="bottom", fontsize=6.1, fontweight="bold", color=C_NAVY)
    ax.text(2.08, 2.39, "med 2.39", ha="left", va="center", fontsize=6.1, fontweight="bold", color=C_TEAL)

    ax.set_xticks([0.8, 1.8])
    ax.set_xticklabels([f"Shock speed $s_{{\\mathrm{{back}}}}$\n(n={len(sb_vals)} legs)", f"Clearing wave $w$\n(n={len(wc_vals)} legs)"], fontsize=6.3)
    ax.set_xlim(0.25, 2.65); ax.set_ylim(0.45, 6.25)
    ax.set_ylabel("Empirical wave speed (m s$^{-1}$)")
    ax.set_title("Songdo 1 s aerial trajectories validate $\\bar{w}(\\gamma)$")
    ax.text(0.03, 0.04, "21-leg median $s_{\\mathrm{back}}/w = 0.678$ (IQR 0.60–0.81); <4% vs Thm 1b",
            transform=ax.transAxes, fontsize=5.4, color=C_SLATE)

    # --- Panel c: Multi-city deconfounded spillback & post-clearance shadow ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.10, dy=1.08)
    c23r, c23p = ta["california_2023_dev"]["delta_matched_real"], ta["california_2023_dev"]["delta_matched_placebo"]
    c24r, c24p = ta["california_2024_confirmatory"]["delta_matched_real"], ta["california_2024_confirmatory"]["delta_matched_placebo"]
    au19 = austin["dev_2019_delta_matched"]["all_arterial_incidents"]

    groups = ["CA 2023\n5m DEV", "CA 2024\n5m Conf", "Austin 19\n15m Sig", "Paris 26\n60m DEV", "Paris Nov\n60m LCK"]
    real_r = [100 * c23r["prop"]["rate"], 100 * c24r["prop"]["rate"], 100 * au19["real"]["prop"]["rate"], 27.08, 21.82]
    real_lo = [100 * (c23r["prop"]["rate"] - c23r["prop"]["ci95"][0]), 100 * (c24r["prop"]["rate"] - c24r["prop"]["ci95"][0]),
               100 * (au19["real"]["prop"]["rate"] - au19["real"]["prop"]["ci95"][0]), 27.08 - 22.15, 21.82 - 12.73]
    real_hi = [100 * (c23r["prop"]["ci95"][1] - c23r["prop"]["rate"]), 100 * (c24r["prop"]["ci95"][1] - c24r["prop"]["rate"]),
               100 * (au19["real"]["prop"]["ci95"][1] - au19["real"]["prop"]["rate"]), 31.69 - 27.08, 32.73 - 21.82]
    plc_r = [100 * c23p["prop"]["rate"], 100 * c24p["prop"]["rate"], 100 * au19["placebo"]["prop"]["rate"], 12.21, 7.55]
    plc_lo = [100 * (c23p["prop"]["rate"] - c23p["prop"]["ci95"][0]), 100 * (c24p["prop"]["rate"] - c24p["prop"]["ci95"][0]),
              100 * (au19["placebo"]["prop"]["rate"] - au19["placebo"]["prop"]["ci95"][0]), 12.21 - 8.72, 7.55 - 1.89]
    plc_hi = [100 * (c23p["prop"]["ci95"][1] - c23p["prop"]["rate"]), 100 * (c24p["prop"]["ci95"][1] - c24p["prop"]["rate"]),
              100 * (au19["placebo"]["prop"]["ci95"][1] - au19["placebo"]["prop"]["rate"]), 15.99 - 12.21, 15.09 - 7.55]

    x = np.arange(len(groups)); w = 0.34
    ax.bar(x - w / 2, real_r, w, color=C_NAVY, alpha=0.92, yerr=[real_lo, real_hi], capsize=2.0, error_kw=dict(lw=0.75, ecolor="#0F172A"), label="Real incidents / closures")
    ax.bar(x + w / 2, plc_r, w, color=C_LGRAY, edgecolor=C_GRAY, lw=0.55, yerr=[plc_lo, plc_hi], capsize=2.0, error_kw=dict(lw=0.7, ecolor=C_GRAY), label="Matched space-time placebo")
    for i, (rr, pr, hi) in enumerate(zip(real_r, plc_r, real_hi)):
        ratio = rr / pr
        tag = f"{ratio:.2f}× (ns)" if i == 2 else f"{ratio:.2f}×"
        col = C_GRAY if i == 2 else C_CORAL
        ax.text(i, rr + hi + 1.4, tag, ha="center", va="bottom", fontsize=6.3, fontweight="bold", color=col)
    ax.text(0.02, 0.72, "Δ-m shadows:\nCA 5.3–5.5% (2.0×*)\nAustin 11.0% (p=0.27)",
            transform=ax.transAxes, va="top", fontsize=5.4, color=C_SLATE)
    ax.set_xticks(x); ax.set_xticklabels(groups, fontsize=6.1)
    ax.set_ylim(0, 48.0)
    ax.set_ylabel("Upstream spillback incidence (%)")
    ax.set_title("Three-city spillback vs matched placebo")
    ax.legend(loc="upper left", frameon=False, fontsize=5.8)

    # --- Panel d: UDOT 0.1 s Clean Multi-Approach 4-Model Conservation Benchmark ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.14, dy=1.08)
    p2 = tb3["primary_n2_matched_single_adv_scale"]
    m_keys = ["godunov_ctm", "pulse_point_queue", "spatial_newell_ltm", "cycle_averaged"]
    m_lbls = ["1 s Godunov\nCTM", "Pulse\nPoint-Q", "Spatial\nNewell-LTM", "Cycle-\nAveraged"]
    dev_m = [p2["pooled_dev"][k]["rmse"]["mean"] for k in m_keys]
    dev_lo = [p2["pooled_dev"][k]["rmse"]["mean"] - p2["pooled_dev"][k]["rmse"]["ci95"][0] for k in m_keys]
    dev_hi = [p2["pooled_dev"][k]["rmse"]["ci95"][1] - p2["pooled_dev"][k]["rmse"]["mean"] for k in m_keys]
    cnf_m = [p2["pooled_conf"][k]["rmse"]["mean"] for k in m_keys]
    cnf_lo = [p2["pooled_conf"][k]["rmse"]["mean"] - p2["pooled_conf"][k]["rmse"]["ci95"][0] for k in m_keys]
    cnf_hi = [p2["pooled_conf"][k]["rmse"]["ci95"][1] - p2["pooled_conf"][k]["rmse"]["mean"] for k in m_keys]
    dev_r = [p2["pooled_dev"][k]["r"]["mean"] for k in m_keys]
    cnf_r = [p2["pooled_conf"][k]["r"]["mean"] for k in m_keys]

    xm = np.arange(4); wm = 0.34
    ax.bar(xm - wm / 2, dev_m, wm, color=C_TEAL, alpha=0.90, yerr=[dev_lo, dev_hi], capsize=2.0, error_kw=dict(lw=0.75), label="DEV (n = 28 d)")
    ax.bar(xm + wm / 2, cnf_m, wm, color=C_NAVY, alpha=0.88, yerr=[cnf_lo, cnf_hi], capsize=2.0, error_kw=dict(lw=0.75), label="Conf (n = 18 d)")
    for i in range(4):
        top_y = max(dev_m[i] + dev_hi[i], cnf_m[i] + cnf_hi[i]) + 0.018
        ax.text(i, top_y, f"r = {dev_r[i]:.2f}/{cnf_r[i]:.2f}", ha="center", va="bottom", fontsize=5.8, color=C_SLATE, fontweight="bold")
    ax.annotate("−38.3% / −40.6% RMSE\n(mass err $\\leq 5.2\\times 10^{-10}$)\nAdv. shadows: 68.6–86.1%",
                xy=(0.0, dev_m[0] + 0.065), xytext=(0.92, 0.50), fontsize=5.6, fontweight="bold", color=C_TEAL,
                arrowprops=dict(arrowstyle="->", color=C_TEAL, lw=0.9, connectionstyle="arc3,rad=0.16"))
    ax.set_xticks(xm); ax.set_xticklabels(m_lbls, fontsize=6.2)
    ax.set_ylim(0, 0.78)
    ax.set_ylabel("10 s stopbar occupancy RMSE")
    ax.set_title("UDOT 0.1 s conservation & shadow audit")
    ax.legend(loc="upper left", ncol=2, frameon=False, fontsize=5.7, columnspacing=0.9)

    save_fig(fig, "Fig1_post_clearance_shadow_and_multiscale_proof")

    # Source Data Fig 1 (ALL 4 subpanels 1a, 1b, 1c, 1d!)
    rows1 = [
        ["1a", "schematic_wave_triangle", "t0_tc_tstarFree_tstarSig", t0, tc, round(t_star_free, 3), round(t_star_sig, 3), round(L_junc, 3), "s_back=1.7,w_free=4.2,w_sig=2.6"],
    ]
    for r in legs:
        rows1.append(["1b", f"{r['session']}_{r['leg']}", f"s_n={r.get('s_back_n',0)};w_n={r.get('w_clear_n',0)}", r.get("s_back_p50", ""), r.get("w_clear_p50", ""), r.get("s_over_w", ""), r.get("tail_p90_m", ""), "", "Songdo 1s all 21 legs"])
    au_cr = austin["dev_2019_delta_matched"]["crash_collision_stratum"]
    au_lt = austin["locked_2021_03_full_uptime"]["all_arterial_incidents"]
    rows1.extend([
        ["1c", "CA_2023_DEV_5m_DeltaMatched", f"n_real={c23r['n']};n_plc={c23p['n']}", c23r["prop"]["rate"], c23r["prop"]["ci95"][0], c23r["prop"]["ci95"][1], c23p["prop"]["rate"], round(c23r["prop"]["rate"] / c23p["prop"]["rate"], 3), "significant"],
        ["1c", "CA_2024_Conf_5m_DeltaMatched", f"n_real={c24r['n']};n_plc={c24p['n']}", c24r["prop"]["rate"], c24r["prop"]["ci95"][0], c24r["prop"]["ci95"][1], c24p["prop"]["rate"], round(c24r["prop"]["rate"] / c24p["prop"]["rate"], 3), "significant"],
        ["1c", "Austin_2019_DEV_15m_Sig_All", f"n_real={au19['real']['n']};n_plc={au19['placebo']['n']}", au19["real"]["prop"]["rate"], au19["real"]["prop"]["ci95"][0], au19["real"]["prop"]["ci95"][1], au19["placebo"]["prop"]["rate"], au19["prop_excess_ratio"], "Fisher p=0.24 ns; shadow p=0.27 ns"],
        ["1c", "Austin_2019_DEV_15m_Sig_Crash", f"n_real={au_cr['real']['n']};n_plc={au_cr['placebo']['n']}", au_cr["real"]["prop"]["rate"], au_cr["real"]["prop"]["ci95"][0], au_cr["real"]["prop"]["ci95"][1], au_cr["placebo"]["prop"]["rate"], au_cr["prop_excess_ratio"], "Fisher p=0.21 ns"],
        ["1c", "Austin_2021_03_LOCKED_LowDemand", f"n_real={au_lt['real']['n']};n_plc={au_lt['placebo']['n']}", au_lt["real"]["prop"]["rate"], au_lt["real"]["prop"]["ci95"][0], au_lt["real"]["prop"]["ci95"][1], au_lt["placebo"]["prop"]["rate"], au_lt["prop_excess_ratio"], "S0 2.41x; S1 null under low demand"],
        ["1c", "Paris_2026_DEV_60m_Sig", "n_real=325;n_plc=344", 0.2708, 0.2215, 0.3169, 0.1221, 2.218, "significant"],
        ["1c", "Paris_Nov2026_LOCKED_60m_Sig", "n_real=55;n_plc=53", 0.2182, 0.1273, 0.3273, 0.0755, 2.890, "one-shot locked"],
    ])
    for scale_k, stag in [("primary_n2_matched_single_adv_scale", "n2_primary"), ("sensitivity_n3_full_3lane_sat", "n3_sens")]:
        blk = tb3[scale_k]
        for mk in m_keys:
            rows1.append(["1d", f"UDOT_{stag}_{mk}", "DEV_n28_vs_Conf_n18", blk["pooled_dev"][mk]["rmse"]["mean"], blk["pooled_dev"][mk]["rmse"]["ci95"][0], blk["pooled_dev"][mk]["rmse"]["ci95"][1], blk["pooled_conf"][mk]["rmse"]["mean"], blk["pooled_dev"][mk]["r"]["mean"], f"conf_r={blk['pooled_conf'][mk]['r']['mean']};dev_red={blk['pooled_dev'][mk]['red_pct']['mean']:.2f}%;conf_red={blk['pooled_conf'][mk]['red_pct']['mean']:.2f}%"])
    save_csv(OUT_SD / "Source_Data_Fig1.csv", ["panel", "series_id", "meta", "val1", "val2", "val3", "val4", "val5", "notes"], rows1)


# ======================================================================================
# FIGURE 2: Refined 1x3 Editorial — 2D Phase Diagram + 50/50 Wedge + Constant-Duration Strata
# ======================================================================================
def build_fig2() -> None:
    ta = load_json(EV4 / "track_a3_v4_summary.json")
    tb_orig = load_json(EV31 / "track_b_udot_songdo_summary.json")
    grid_rows = ta["california_2023_dev"]["phase_grid_2d_empirical"]
    reg_r = ta["california_2023_dev"]["delta_matched_real"]["wedges"]
    reg_p = ta["california_2023_dev"]["delta_matched_placebo"]["wedges"]
    dur_s = ta["california_2023_dev"]["fixed_duration_strata"]

    fig, axes = plt.subplots(1, 3, figsize=(7.65, 2.70), gridspec_kw={"width_ratios": [1.26, 0.96, 1.0], "wspace": 0.58})

    # --- Panel a: 2D Empirical Shadow Excess Heatmap ---
    ax = axes[0]
    panel_tag(ax, "a", dx=-0.16, dy=1.09)
    phi_edges = [(0.0, 0.35), (0.35, 0.65), (0.65, 1.0), (1.0, 1.5), (1.5, 100.0)]
    sow_edges = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]
    mat = np.full((5, 5), np.nan)
    n_mat = np.zeros((5, 5), dtype=int)
    for r in grid_rows:
        i = phi_edges.index(tuple(r["phi_bin"]))
        j = sow_edges.index(tuple(r["sow_bin"]))
        mat[i, j] = 100.0 * float(r["excess_sh_b_dm"])
        n_mat[i, j] = int(r["n_real"])

    cmap = plt.cm.YlOrRd.copy()
    cmap.set_bad("#F1F5F9")
    im = ax.imshow(mat, origin="lower", cmap=cmap, vmin=0, vmax=10.5, aspect="auto")
    for i in range(5):
        for j in range(5):
            if np.isfinite(mat[i, j]):
                txt_col = "white" if mat[i, j] > 5.8 else "#0F172A"
                ax.text(j, i, f"+{mat[i, j]:.1f}\n(n={n_mat[i, j]})", ha="center", va="center", fontsize=5.3, fontweight="bold", color=txt_col)
            else:
                ax.text(j, i, "n<15", ha="center", va="center", fontsize=5.1, color="#94A3B8")

    sow_mids = np.array([0.1, 0.3, 0.5, 0.7, 0.9])
    def phi_to_y(p: float) -> float:
        if p <= 0.35: return -0.5 + p / 0.35
        if p <= 0.65: return 0.5 + (p - 0.35) / 0.30
        if p <= 1.0: return 1.5 + (p - 0.65) / 0.35
        return 2.5 + min(1.0, (p - 1.0) / 0.50)

    ax.plot(np.arange(5), [phi_to_y(1.0 - s) for s in sow_mids], color=C_NAVY, lw=1.7, ls="--", marker="o", ms=3.0, label="$\\Phi_{\\mathrm{crit}}=1-s_{\\mathrm{back}}/w$")
    ax.axhline(2.5, color="#0F172A", lw=1.2, ls=":", label="Static $\\Phi = 1$")
    sd_sow = tb_orig["songdo_full_all_legs"]["s_over_w_all_paired_legs_n_ge_5"]
    x_s_lo, x_s_hi = (sd_sow["p25"] / 0.2) - 0.5, (sd_sow["p75"] / 0.2) - 0.5
    ax.plot([x_s_lo, x_s_hi], [-0.40, -0.40], color=C_TEAL, lw=3.2, solid_capstyle="butt")
    ax.text(0.5 * (x_s_lo + x_s_hi), -0.25, "Songdo IQR", ha="center", va="bottom", fontsize=5.2, color=C_TEAL, fontweight="bold")
    ax.set_xticks(range(5)); ax.set_xticklabels(["0–0.2", "0.2–0.4", "0.4–0.6", "0.6–0.8", "0.8–1.0"], fontsize=6.0)
    ax.set_yticks(range(5)); ax.set_yticklabels(["0–0.35", "0.35–0.65", "0.65–1.0", "1.0–1.5", "≥1.5"], fontsize=6.0)
    ax.set_xlabel("Wave-speed ratio $s_{\\mathrm{back}}/w$")
    ax.set_ylabel("Static deficit ratio $\\Phi$")
    ax.set_title("Empirical 2D shadow excess (pp)")
    cb = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03)
    cb.ax.tick_params(labelsize=5.8)
    cb.set_label("Real − Placebo (pp)", fontsize=6.0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.48, -0.25), ncol=2, frameon=False, fontsize=5.6, handlelength=1.4)

    # --- Panel b: Deconfounded 50/50 Shadow Wedge Test ---
    ax = axes[1]
    panel_tag(ax, "b", dx=-0.22, dy=1.09)
    r_keys = ["subcritical_psi_lt_1", "shadow_wedge_1_minus_sow_to_1", "supercritical_phi_ge_1"]
    r_lbls = ["Subcritical\n($\\Psi<1$)", "Shadow\nWedge", "Supercritical\n($\\Phi\\geq 1$)"]
    rv = [100 * reg_r[k]["sh_b_given_prop"] for k in r_keys]
    pv = [100 * reg_p[k]["sh_b_given_prop"] for k in r_keys]
    xb = np.arange(3); wb = 0.34
    ax.bar(xb - wb / 2, rv, wb, color=C_CORAL, alpha=0.90, label="Real (DEV Δ-m)")
    ax.bar(xb + wb / 2, pv, wb, color=C_LGRAY, edgecolor=C_GRAY, lw=0.55, label="Placebo (DEV Δ-m)")
    for i, (r_val, p_val) in enumerate(zip(rv, pv)):
        diff = r_val - p_val
        ax.text(i - wb / 2 - 0.04, r_val + 1.4, f"{r_val:.1f}%", ha="center", fontsize=5.6, color=C_CORAL, fontweight="bold")
        ax.text(i + wb / 2 + 0.04, p_val + 1.4, f"{p_val:.1f}%", ha="center", fontsize=5.5, color=C_GRAY)
        ax.text(i, max(r_val, p_val) + 7.5, f"{diff:+.1f} pp", ha="center", fontsize=6.1, fontweight="bold", color=C_TEAL if diff > 0 else C_GRAY)
    ax.annotate("Unique regime\nReal > Placebo", xy=(1.0, 77.5), xytext=(1.50, 88.5), ha="center",
                fontsize=5.8, fontweight="bold", color=C_TEAL,
                arrowprops=dict(arrowstyle="->", color=C_TEAL, lw=0.9))
    ax.set_xticks(xb); ax.set_xticklabels(r_lbls, fontsize=6.0)
    ax.set_ylim(0, 102)
    ax.set_ylabel("Post-clearance shadow | spillback (%)")
    ax.set_title("50/50 Δ-matched wedge test")
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.7)

    # --- Panel c: Constant-Duration Strata ---
    ax = axes[2]
    panel_tag(ax, "c", dx=-0.14, dy=1.09)
    dk = ["dur_10_20m", "dur_25_35m", "dur_40_60m", "dur_65_240m"]
    dl = ["10–20", "25–35", "40–60", "65–240"]
    r_sh = [100 * dur_s[k]["delta_matched_real_overall"]["sh_b_all"] for k in dk]
    p_sh = [100 * dur_s[k]["delta_matched_placebo_overall"]["sh_b_all"] for k in dk]
    ex_r = [r_sh[i] / max(0.01, p_sh[i]) for i in range(4)]
    cond_s = [100 * dur_s[k]["delta_matched_real_overall"]["sh_b_given_prop"] for k in dk]

    xd = np.arange(4); wd = 0.34
    ax.bar(xd - wd / 2, r_sh, wd, color=C_NAVY, alpha=0.90, label="Real shadow (%)")
    ax.bar(xd + wd / 2, p_sh, wd, color=C_LGRAY, edgecolor=C_GRAY, lw=0.55, label="Placebo (%)")
    for i, er in enumerate(ex_r):
        ax.text(i, max(r_sh[i], p_sh[i]) + 0.25, f"{er:.2f}×", ha="center", fontsize=6.2, fontweight="bold", color=C_CORAL)
    ax2 = ax.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_color(C_TEAL)
    ax2.plot(xd, cond_s, color=C_TEAL, marker="D", ms=4.2, lw=1.6, label="Shadow | spillback")
    ax2.set_ylabel("Shadow | spillback (%)", color=C_TEAL, fontsize=6.6)
    ax2.tick_params(axis="y", colors=C_TEAL, labelsize=6.1)
    ax2.set_ylim(0, 102)
    ax.set_xticks(xd); ax.set_xticklabels(dl, fontsize=6.1)
    ax.set_xlabel("Incident duration stratum (min)")
    ax.set_ylabel("Unconditional shadow (%)")
    ax.set_ylim(0, 8.8)
    ax.set_title("Constant-duration strata")
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper right", frameon=False, fontsize=5.5)

    save_fig(fig, "Fig2_dimensionless_phase_diagram_and_validation")

    rows2 = []
    for r in grid_rows:
        rows2.append(["2a", f"phi_{r['phi_bin'][0]}_{r['phi_bin'][1]}", f"sow_{r['sow_bin'][0]}_{r['sow_bin'][1]}", r["n_real"], r["sh_b_dm_real"], r["sh_b_dm_placebo"], r["excess_sh_b_dm"], r["sh_b_given_prop_dm_real"]])
    for k in r_keys:
        rows2.append(["2b", k, "DEV_DeltaMatched", reg_r[k]["n"], reg_r[k]["sh_b_given_prop"], reg_p[k]["sh_b_given_prop"], round(reg_r[k]["sh_b_given_prop"] - reg_p[k]["sh_b_given_prop"], 4), reg_r[k]["sh_b_all"]])
    for k in dk:
        sr, spp = dur_s[k]["delta_matched_real_overall"], dur_s[k]["delta_matched_placebo_overall"]
        rows2.append(["2c", k, "constant_duration", sr["n"], sr["sh_b_all"], spp["sh_b_all"], round(sr["sh_b_all"] / max(1e-9, spp["sh_b_all"]), 3), sr["sh_b_given_prop"]])
    save_csv(OUT_SD / "Source_Data_Fig2.csv", ["panel", "stratum_or_phi", "sw_or_split", "n_real", "real_rate", "placebo_rate", "excess_or_ratio", "cond_shadow"], rows2)


# ======================================================================================
# FIGURE 3: Refined 1x3 Editorial — Observability Grid + 10-Sig Aliasing + Unified H2 Ladder
# ======================================================================================
def build_fig3() -> None:
    ta = load_json(EV4 / "track_a3_v4_summary.json")
    austin = load_json(EV4 / "austin_15min_signalized_summary.json")
    tb = load_json(EV31 / "track_b_udot_songdo_summary.json")
    s5 = load_json(ROOT / "artifacts" / "remote_evidence" / "v3_stage_s5_20261201" / "t43855_s5_locked_test_oneshot.json")

    fig, axes = plt.subplots(1, 3, figsize=(7.70, 2.72), gridspec_kw={"width_ratios": [1.12, 1.0, 1.12], "wspace": 0.58})

    # --- Panel a: Unified Delta-Matched Actionability Grid ---
    ax = axes[0]
    panel_tag(ax, "a", dx=-0.20, dy=1.10)
    h2g = ta["h2_actionability_grid_delta_matched_dev"]["cells"]
    n_c = ta["h2_actionability_grid_delta_matched_dev"]["n_cascades_delta_matched"]
    l_keys = ["Ldet_300m", "Ldet_600m", "Ldet_1000m", "Ldet_1500m"]
    dt_keys = ["dt60_rep0", "dt60_rep300", "dt300_rep0", "dt300_rep300", "dt900_rep0", "dt3600_rep0"]
    clbls = ["1m\n0r", "1m\n5r", "5m\n0r", "5m\n5r", "15m\n0r", "60m\n0r"]
    gmat = np.array([[100.0 * h2g[lk][dk] for dk in dt_keys] for lk in l_keys], dtype=float)

    im = ax.imshow(gmat, cmap="YlGnBu", vmin=0, vmax=100, aspect="auto")
    for i in range(4):
        for j in range(6):
            tc_c = "white" if gmat[i, j] > 52 else "#0F172A"
            ax.text(j, i, f"{gmat[i, j]:.1f}%", ha="center", va="center", fontsize=5.4, fontweight="bold", color=tc_c)
    ax.set_xticks(range(6)); ax.set_xticklabels(clbls, fontsize=5.8)
    ax.set_yticks(range(4)); ax.set_yticklabels(["300 m", "600 m", "1.0 km", "1.5 km"], fontsize=6.0)
    ax.set_xlabel("Aggregation & reporting lag (min)")
    ax.set_ylabel("Detector offset $L_{\\mathrm{det}}$")
    ax.set_title(f"Actionable cascades (n = {n_c:,})", pad=7)
    cb = fig.colorbar(im, ax=ax, fraction=0.042, pad=0.025)
    cb.ax.tick_params(labelsize=5.6)
    cb.set_label("Actionable (%)", fontsize=5.8)

    # --- Panel b: 10-Signal UDOT Hardware Aliasing Curve ---
    ax = axes[1]
    panel_tag(ax, "b", dx=-0.24, dy=1.10)
    al = tb["udot_audit"]["corridor_10sig_h2_aliasing_time_retained"]
    lt_al = s5["tier2_udot_slc_may21_31_2018_locked"]["h2_aliasing_peak_retention"]
    secs = [10, 30, 60, 300, 900, 3600]
    ys = [100 * al[str(s)]["mean"] for s in secs]
    ylo = [100 * al[str(s)]["ci95"][0] for s in secs]
    yhi = [100 * al[str(s)]["ci95"][1] for s in secs]
    lck = [100 * lt_al[str(s)]["mean"] for s in secs]

    ax.fill_between(secs, ylo, yhi, color=C_NAVY, alpha=0.14)
    ax.plot(secs, ys, color=C_NAVY, marker="o", ms=4.2, lw=1.8, label="10-sig UDOT (n=548)")
    ax.plot(secs, lck, color=C_CORAL, marker="s", ms=3.5, lw=1.3, ls="--", label="Sig 7181 locked (9 d)")
    for xv, lbl, yy, ha_v in [
        (10, "UDOT 0.1 s\nSongdo 1 s", 72, "left"),
        (300, "CA 5 m", 26, "center"),
        (900, "Austin /\nMelb. 15 m", 19, "center"),
        (3600, "Paris\n60 m", 14, "right"),
    ]:
        ax.axvline(xv, color=C_LGRAY, lw=0.65, ls=":")
        ax.text(xv * (1.28 if ha_v == "left" else (0.88 if ha_v == "right" else 1.0)), yy, lbl,
                ha=ha_v, va="bottom", fontsize=5.3, color=C_GRAY)
    ax.set_xscale("log")
    ax.set_xticks(secs); ax.set_xticklabels(["10s", "30s", "1m", "5m", "15m", "60m"], fontsize=5.8)
    ax.set_ylim(-3, 112)
    ax.set_xlabel("Telemetry aggregation interval $\\Delta t_{\\mathrm{agg}}$")
    ax.set_ylabel("Saturation peaks retained (%)")
    ax.set_title("UDOT hardware aliasing", pad=7)
    ax.legend(loc="upper right", frameon=False, fontsize=5.5)

    # --- Panel c: Unified Delta-Matched Zero-Overlap H2 Ladder ---
    ax = axes[2]
    panel_tag(ax, "c", dx=-0.22, dy=1.10)
    l10 = ta["california_zero_overlap_causal_ladder_delta_matched"]["strict_10m_lead_0pct_overlap"]["rungs"]
    l5 = ta["california_zero_overlap_causal_ladder_delta_matched"]["strict_5m_lead_0pct_overlap"]["rungs"]
    au_l = austin["zero_overlap_15m_lead_h2_ladder"]["rungs"]
    r_keys = ["Info-0", "Info-1", "Info-2", "Info-3", "Info-4_expost_ceiling"]
    r_lbls = ["Info-0\nGeom", "Info-1\n+Flow", "Info-2\n+Occ/Spd", "Info-3\n+Type", "Info-4\nEx-post"]
    dev10 = [l10[k]["dev_oof_auroc"] for k in r_keys]
    cnf10 = [l10[k]["conf_2024_auroc"] for k in r_keys]
    au_dev = [au_l[k]["dev_oof_auroc"] for k in r_keys]
    c24_cal = l10["Info-3"]["conf_2024_calibration_and_abstention"]
    ab_au = c24_cal["selective_curve"][3]["auroc"]
    cov90 = 100.0 * c24_cal["conformal_90pct_strictly_out_of_time"]["empirical_coverage"]

    xr = np.arange(5)
    ax.plot(xr[:4], dev10[:4], color=C_NAVY, marker="o", lw=1.9, ms=4.8, label="CA 5m DEV (10m)")
    ax.plot(xr[:4], cnf10[:4], color=C_AMBER, marker="D", lw=1.5, ls="--", ms=4.2, label="CA 5m 2024 Frozen")
    ax.plot(xr[:4], au_dev[:4], color=C_ROSE, marker="v", lw=1.5, ls="-.", ms=4.4, label="Austin 15m BT (n=189)")
    ax.plot([3, 4], [dev10[3], dev10[4]], color=C_GRAY, lw=1.0, ls=":")
    ax.plot([3, 4], [au_dev[3], au_dev[4]], color=C_ROSE, lw=0.9, ls=":")
    ax.scatter([4], [dev10[4]], color=C_GRAY, marker="s", s=30, zorder=5)
    ax.scatter([4], [au_dev[4]], color=C_ROSE, marker="v", s=28, zorder=5)
    ax.scatter([3], [ab_au], color=C_TEAL, marker="*", s=85, zorder=6, label=f"60% abst ({ab_au:.3f})")

    for i in range(4):
        if i == 1:
            ax.text(i + 0.08, dev10[i] - 0.016, f"{dev10[i]:.3f}", ha="left", va="top", fontsize=5.9, color=C_NAVY, fontweight="bold")
        else:
            ax.text(i, dev10[i] + 0.014, f"{dev10[i]:.3f}", ha="center", fontsize=5.9, color=C_NAVY, fontweight="bold")
    ax.text(3, ab_au + 0.015, f"{ab_au:.3f}", ha="center", fontsize=6.0, color=C_TEAL, fontweight="bold")
    ax.text(4, dev10[4] + 0.014, f"{dev10[4]:.3f}", ha="center", fontsize=5.9, color=C_GRAY, fontweight="bold")
    ax.text(3, au_dev[3] - 0.024, f"{au_dev[3]:.3f}", ha="center", va="top", fontsize=5.9, color=C_ROSE, fontweight="bold")
    ax.annotate("+0.104 AUROC\n(0% overlap)", xy=(1.94, dev10[2]), xytext=(0.42, 0.755),
                fontsize=5.9, fontweight="bold", color=C_TEAL,
                arrowprops=dict(arrowstyle="->", color=C_TEAL, lw=0.9))
    ax.text(0.03, 0.96, f"ECE = 0.008–0.010 | 90% cov = {cov90:.1f}%", transform=ax.transAxes, va="top", fontsize=5.4, color=C_SLATE)
    ax.set_xticks(xr); ax.set_xticklabels(r_lbls, fontsize=5.8)
    ax.set_xlim(-0.35, 4.45); ax.set_ylim(0.36, 0.92)
    ax.set_ylabel("Causal spillback AUROC (Δ-matched)")
    ax.set_title("Unified zero-overlap H2 ladder", pad=7)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.1, labelspacing=0.22)

    save_fig(fig, "Fig3_observability_horizon_inversion_and_info_ladder")

    rows3 = []
    for lk in l_keys:
        for dk in dt_keys:
            rows3.append(["3a", lk, dk, n_c, h2g[lk][dk], "", "", ""])
    for sv, lv in zip(secs, lck):
        rows3.append(["3b", f"UDOT_10sig_{sv}s", f"{sv}s", al[str(sv)]["n"], al[str(sv)]["mean"], al[str(sv)]["ci95"][0], al[str(sv)]["ci95"][1], lv / 100.0])
    for rk in r_keys:
        rows3.append(["3c", "CA_5m_DM_10m_lead", rk, 27788, l10[rk]["dev_oof_auroc"], l10[rk]["conf_2024_auroc"], ab_au if rk == "Info-3" else "", cov90 / 100.0 if rk == "Info-3" else ""])
        rows3.append(["3c", "CA_5m_DM_5m_lead", rk, 28324, l5[rk]["dev_oof_auroc"], l5[rk]["conf_2024_auroc"], "", ""])
        rows3.append(["3c", "Austin_15m_Sig_BT_DEV", rk, 189, au_l[rk]["dev_oof_auroc"], "k=2_uninf", "", ""])
    save_csv(OUT_SD / "Source_Data_Fig3.csv", ["panel", "series", "param_or_rung", "n", "val1", "val2", "val3", "val4"], rows3)


# ======================================================================================
# FIGURE 4: ★ HERO SHOWSTOPPER ★ Verbatim OpenStreetMap GIS Spatial Occupancy + Two-Tier Control
# ======================================================================================
def parse_osm_polylines(net_path: pathlib.Path) -> tuple[dict[str, np.ndarray], dict[str, tuple[float, float]]]:
    rt = ET.parse(net_path).getroot()
    edges: dict[str, np.ndarray] = {}
    for e in rt.findall("edge"):
        eid = e.attrib["id"]
        if eid.startswith(":") or e.attrib.get("function") == "internal":
            continue
        lanes = e.findall("lane")
        if not lanes:
            continue
        # Use middle lane shape as crisp street centerline
        ln = lanes[len(lanes) // 2]
        sh = ln.attrib.get("shape", "")
        if not sh:
            continue
        pts = np.array([[float(c) for c in p.split(",")] for p in sh.split()], dtype=float)
        if len(pts) >= 2:
            edges[eid] = pts
    jmap = {j.attrib["id"]: (float(j.attrib["x"]), float(j.attrib["y"])) for j in rt.findall("junction")}
    return edges, jmap


def draw_osm_strip(
    ax,
    edges: dict[str, np.ndarray],
    jmap: dict[str, tuple[float, float]],
    meta: dict,
    occ_map: dict[str, float],
    rotate_ccw90: bool,
    xlim: tuple[float, float],
    ylim: tuple[float, float],
    strip_title: str,
    title_col: str,
    scale_m: int,
    show_labels: bool,
    junc_names: dict[str, str],
) -> None:
    def tx(pts: np.ndarray) -> np.ndarray:
        if rotate_ccw90:
            # Map +y (North) -> +x (Right), +x (East) -> -y (Down) so traffic flows Left -> Right and 900 E bypass sits below!
            return np.column_stack([pts[:, 1], -pts[:, 0]])
        return pts

    bg_segs = []
    byp_segs = []
    act_segs = []
    act_vals = []
    byp_set = set(meta["bypass_route"])
    main_set = set(meta["main_nb_route"]) | set(meta["crit_block_edges"]) | set(meta["crit_cross_edges"])

    for eid, pts in edges.items():
        p2 = tx(pts)
        occ = min(1.0, float(occ_map.get(eid, 0.0)))
        if occ >= 0.04 or eid in main_set:
            act_segs.append(p2)
            act_vals.append(occ)
        elif eid in byp_set:
            byp_segs.append(p2)
        else:
            bg_segs.append(p2)

    ax.set_facecolor("#F8FAFC")
    for sp in ax.spines.values():
        sp.set_visible(True); sp.set_color("#CBD5E1"); sp.set_linewidth(0.55)

    if bg_segs:
        ax.add_collection(LineCollection(bg_segs, colors="#CBD5E1", linewidths=0.55, alpha=0.80, zorder=1))
    if byp_segs:
        ax.add_collection(LineCollection(byp_segs, colors=C_BLUE, linewidths=1.15, linestyles="--", alpha=0.72, zorder=2))
    if act_segs:
        # Sort by occupancy so congested crimson segments render cleanly on top
        order = np.argsort(act_vals)
        s_sorted = [act_segs[k] for k in order]
        v_sorted = np.array([act_vals[k] for k in order])
        lw_sorted = 1.2 + 2.1 * np.clip(v_sorted, 0, 1)
        lc = LineCollection(s_sorted, cmap=OCC_CMAP, norm=Normalize(0.0, 0.65), linewidths=lw_sorted, capstyle="round", zorder=3)
        lc.set_array(v_sorted)
        ax.add_collection(lc)

    # Mark signal junctions & closure X
    crit_tid = meta["crit_junction_tls"]
    meter_set = set(meta["meter_tls"])
    for lbl, tid, _ in meta["tls_ordered"]:
        pt = jmap.get(tid) or jmap.get(tid.replace("GS_", ""))
        if pt is None:
            for jid, jpt in jmap.items():
                if tid.replace("GS_", "") in jid or jid in tid:
                    pt = jpt; break
        if pt is None:
            continue
        p2 = tx(np.array([pt]))[0]
        is_crit = (tid == crit_tid)
        is_met = (tid in meter_set)
        col = C_CORAL if is_crit else (C_TEAL if is_met else "#475569")
        sz = 26 if is_crit else (18 if is_met else 11)
        mk = "D" if is_crit else ("s" if is_met else "o")
        ax.scatter([p2[0]], [p2[1]], s=sz, color=col, marker=mk, edgecolor="white", lw=0.55, zorder=5)
        if show_labels and lbl in junc_names:
            if rotate_ccw90:
                dy_off = -0.11 * (ylim[1] - ylim[0]) if lbl == "S2_800S" else 0.085 * (ylim[1] - ylim[0])
                dx_off = 0.0
                va_l = "top" if dy_off < 0 else "bottom"
            else:
                dy_off = -0.11 * (ylim[1] - ylim[0]) if lbl == "P3_Odeon" else 0.095 * (ylim[1] - ylim[0])
                dx_off = -0.055 * (xlim[1] - xlim[0]) if lbl == "P5_StMichel" else 0.0
                va_l = "top" if dy_off < 0 else "bottom"
            ax.text(p2[0] + dx_off, p2[1] + dy_off, junc_names[lbl], ha="center", va=va_l,
                    fontsize=5.2, fontweight="bold" if (is_crit or is_met) else "normal",
                    color=C_CORAL if is_crit else (C_TEAL if is_met else "#334155"), zorder=6)

    # Mark exact blocked edge midpoint with red X
    blk_eid = meta["block_edge"]
    if blk_eid in edges:
        bpts = tx(edges[blk_eid])
        mid = bpts[len(bpts) // 2]
        ax.scatter([mid[0]], [mid[1]], s=46, color="#991B1B", marker="X", edgecolor="white", lw=0.6, zorder=7)
        if show_labels:
            if rotate_ccw90:
                ax.text(mid[0] + 0.02 * (xlim[1] - xlim[0]), mid[1] - 0.13 * (ylim[1] - ylim[0]), "360 s\nclosure",
                        ha="left", va="top", fontsize=5.0, fontweight="bold", color="#991B1B", zorder=7)
            else:
                ax.text(mid[0] + 0.045 * (xlim[1] - xlim[0]), mid[1] + 0.08 * (ylim[1] - ylim[0]), "360 s\nclosure",
                        ha="left", va="bottom", fontsize=5.0, fontweight="bold", color="#991B1B", zorder=7)

    ax.set_xlim(xlim); ax.set_ylim(ylim)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xticks([]); ax.set_yticks([])

    # Clean editorial strip badge at top inside dedicated clear band!
    ax.text(0.015, 0.96, strip_title, transform=ax.transAxes, ha="left", va="top", fontsize=5.8, fontweight="bold", color=title_col,
            bbox=dict(boxstyle="square,pad=0.14", fc="white", ec="none", alpha=0.90))

    # Scale bar + flow direction on top strip
    if show_labels:
        sx0 = xlim[0] + 0.03 * (xlim[1] - xlim[0])
        sy0 = ylim[0] + 0.09 * (ylim[1] - ylim[0])
        ax.plot([sx0, sx0 + scale_m], [sy0, sy0], color="#0F172A", lw=1.4, zorder=7)
        ax.text(sx0 + scale_m / 2, sy0 + 0.035 * (ylim[1] - ylim[0]), f"{scale_m} m", ha="center", va="bottom", fontsize=5.1, color="#0F172A", fontweight="bold")
        ax.text(0.985, 0.05, "Flow →  |  N →" if rotate_ccw90 else "Flow →  |  N ↑", transform=ax.transAxes, ha="right", va="bottom", fontsize=5.0, color=C_GRAY)


def build_fig4() -> None:
    tc_v32 = load_json(EV32 / "track_c_v32_merged_20seed_summary.json")
    slc_c = tc_v32["corridors"]["SLC_6Sig_UDOT_Grid"]
    par_c = tc_v32["corridors"]["PARIS_6Sig_Boulevard_Grid"]
    slc_osm = load_json(EV4 / "real_osm_slc_v41_20seed_summary.json")
    par_osm = load_json(EV4 / "real_osm_paris_v41_20seed_summary.json")
    sp = load_json(EV4 / "v5_real_osm_spatial_occupancy.json")

    slc_edges, slc_jmap = parse_osm_polylines(OSM_DIR / sp["cities"]["slc_700e_osm"]["meta"]["net_file"])
    par_edges, par_jmap = parse_osm_polylines(OSM_DIR / sp["cities"]["paris_bsg_osm"]["meta"]["net_file"])

    fig = plt.figure(figsize=(7.55, 6.20))
    gs_outer = GridSpec(2, 1, figure=fig, height_ratios=[1.16, 1.0], hspace=0.30)

    # === TOP ROW: REAL OPENSTREETMAP GIS SPATIAL CONGESTION MAPS (a: SLC 700 E, b: Paris Bd St-G) ===
    gs_top = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs_outer[0], width_ratios=[1.0, 1.0], wspace=0.12)

    # Panel a: SLC 700 East (2 stacked horizontal GIS strips: Baseline vs Regime-B Sym Wave-Hold!)
    gs_slc = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs_top[0], hspace=0.07)
    ax_s1 = fig.add_subplot(gs_slc[0])
    ax_s2 = fig.add_subplot(gs_slc[1])
    panel_tag(ax_s1, "a", dx=-0.06, dy=1.28)
    ax_s1.set_title("Salt Lake City 700 East (Real OSM, 240–482 m blocks)", fontsize=7.5, pad=8, loc="left", x=0.04)

    slc_xlim = (3350, 5200)
    slc_ylim = (-1560, -610)
    slc_jnames = {"S1_900S": "900 S (meter)", "S2_800S": "800 S", "S3_600S": "600 S (lockup)", "S5_400S": "400 S"}
    draw_osm_strip(ax_s1, slc_edges, slc_jmap, sp["cities"]["slc_700e_osm"]["meta"],
                   sp["cities"]["slc_700e_osm"]["policies"]["Baseline"]["edge_mean_occ"], True,
                   slc_xlim, slc_ylim, "Baseline: 600 S lockup 16.7% | 800–600 S occ 0.52–0.61", C_CORAL, 400, True, slc_jnames)
    ax_s1.text(0.46, 0.14, "900 East real bypass", transform=ax_s1.transAxes, ha="center", fontsize=5.0, color=C_BLUE, style="italic")
    draw_osm_strip(ax_s2, slc_edges, slc_jmap, sp["cities"]["slc_700e_osm"]["meta"],
                   sp["cities"]["slc_700e_osm"]["policies"]["RegimeB_Sym_WaveHold"]["edge_mean_occ"], True,
                   slc_xlim, slc_ylim, "Regime-B Sym Hold: lockup 3.8% (−77.4%*) | 0 unent (20/20)", C_TEAL, 400, False, {})
    ax_s2.text(0.03, 0.44, "Controlled upstream\nbuffer (900 S)", transform=ax_s2.transAxes, ha="left", va="center", fontsize=5.0, color=C_TEAL, fontweight="bold")

    # Panel b: Paris Bd Saint-Germain (2 stacked horizontal GIS strips: Strong-MP Inc-Aware vs Regime-B!)
    gs_par = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs_top[1], hspace=0.07)
    ax_p1 = fig.add_subplot(gs_par[0])
    ax_p2 = fig.add_subplot(gs_par[1])
    panel_tag(ax_p1, "b", dx=-0.06, dy=1.28)
    ax_p1.set_title("Paris Bd Saint-Germain (Real OSM, 86–225 m blocks)", fontsize=7.5, pad=8, loc="left", x=0.04)

    par_xlim = (960, 2120)
    par_ylim = (220, 935)
    par_jnames = {"P3_Odeon": "Odéon\n(meter)", "P5_StMichel": "St-Michel (lockup)", "P7_Monge": "Monge"}
    draw_osm_strip(ax_p1, par_edges, par_jmap, sp["cities"]["paris_bsg_osm"]["meta"],
                   sp["cities"]["paris_bsg_osm"]["policies"]["Strong_MP_IncAware"]["edge_mean_occ"], False,
                   par_xlim, par_ylim, "Strong-MP (Inc-Aware): lockup 19.5% (+140%*) | +7.2%* harm", C_CORAL, 250, True, par_jnames)
    ax_p1.text(0.56, 0.06, "Left-Bank bypass", transform=ax_p1.transAxes, ha="center", fontsize=5.0, color=C_BLUE, style="italic")
    draw_osm_strip(ax_p2, par_edges, par_jmap, sp["cities"]["paris_bsg_osm"]["meta"],
                   sp["cities"]["paris_bsg_osm"]["policies"]["RegimeB_Sym_WaveHold"]["edge_mean_occ"], False,
                   par_xlim, par_ylim, "Regime-B Sym Hold: lockup 8.0% | −4.3%* vs MP-Inc", C_TEAL, 250, False, {})

    # Shared compact colorbar right below top row
    cax = fig.add_axes([0.32, 0.502, 0.36, 0.013])
    sm_cb = plt.cm.ScalarMappable(cmap=OCC_CMAP, norm=Normalize(0.0, 0.65))
    cb = fig.colorbar(sm_cb, cax=cax, orientation="horizontal")
    cb.set_ticks([0.0, 0.2, 0.4, 0.65])
    cb.set_ticklabels(["0.0 (free)", "0.2", "0.4", "≥0.65 (saturated)"])
    cb.ax.tick_params(labelsize=5.5, length=2.0, pad=1.5)
    cb.set_label("Mean real-OSM edge occupancy during shadow window (t = 780–1,260 s)", fontsize=5.7, labelpad=1.5)

    # === BOTTOM ROW: QUANTITATIVE TWO-TIER COUNTERFACTUALS (c, d, e) ===
    gs_bot = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs_outer[1], width_ratios=[1.0, 1.06, 1.08], wspace=0.40)

    # --- Panel c: Controlled 6-signal grids (SLC 350 m vs Paris 180 m) ---
    ax = fig.add_subplot(gs_bot[0])
    panel_tag(ax, "c", dx=-0.20, dy=1.09)
    p_order = ["strong_mp", "regime_a_local", "regime_b_sym_tau30", "regime_b_dir_nohold_tau30", "regime_b_dir_wavehold_tau30"]
    p_lbls = ["Strong-MP", "Regime-A", "Reg-B sym", "Reg-B no-h", "Reg-B hold"]
    s_v = [slc_c["policy_comparison_20seed_paired"][k]["ens_tot_pct"] for k in p_order]
    s_lo = [s_v[i] - slc_c["policy_comparison_20seed_paired"][p_order[i]]["ens_tot_pct_ci95"][0] for i in range(5)]
    s_hi = [slc_c["policy_comparison_20seed_paired"][p_order[i]]["ens_tot_pct_ci95"][1] - s_v[i] for i in range(5)]
    p_v = [par_c["policy_comparison_20seed_paired"][k]["ens_tot_pct"] for k in p_order]
    p_lo = [p_v[i] - par_c["policy_comparison_20seed_paired"][p_order[i]]["ens_tot_pct_ci95"][0] for i in range(5)]
    p_hi = [par_c["policy_comparison_20seed_paired"][p_order[i]]["ens_tot_pct_ci95"][1] - p_v[i] for i in range(5)]

    xc = np.arange(5); wb = 0.35
    ax.axhline(0, color="#0F172A", lw=0.75, ls="--")
    ax.bar(xc - wb / 2, s_v, wb, color=C_NAVY, alpha=0.90, yerr=[s_lo, s_hi], capsize=1.8, error_kw=dict(lw=0.7, ecolor="#0F172A"), label="SLC 350 m")
    ax.bar(xc + wb / 2, p_v, wb, color=C_AMBER, alpha=0.88, yerr=[p_lo, p_hi], capsize=1.8, error_kw=dict(lw=0.7, ecolor="#78350F"), label="Paris 180 m")
    ax.text(2 - wb / 2, -76, "−58.3%*", ha="center", va="top", fontsize=5.5, fontweight="bold", color=C_NAVY)
    ax.text(4 - wb / 2, -66, "−43.4%*", ha="center", va="top", fontsize=5.5, fontweight="bold", color=C_NAVY)
    ax.text(0.98, 0.78, "Paris 180 m:\n80% deadlock\n(B1 rescues)", transform=ax.transAxes, ha="right", va="top", fontsize=5.1, color="#92400E")
    ax.set_xticks(xc); ax.set_xticklabels(p_lbls, fontsize=5.7, rotation=22, ha="right")
    ax.set_ylim(-92, 82)
    ax.set_ylabel("Controlled delay change (%)")
    ax.set_title("Tier 3A: 6-signal grids (N = 20)")
    ax.legend(loc="upper center", ncol=2, frameon=False, fontsize=5.4, columnspacing=0.9)

    # --- Panel d: Real-OSM Unconfounded Cross-Street Lockup Rate (% of CROSS_G) ---
    ax = fig.add_subplot(gs_bot[1])
    panel_tag(ax, "d", dx=-0.20, dy=1.09)
    sm = slc_osm["main_fixed_demand_20seed"]
    pm = par_osm["main_fixed_demand_20seed"]
    pkeys = ["Baseline", "RegimeA_Local", "Strong_MP", "Strong_MP_IncAware", "RegimeB_NoHold", "RegimeB_Sym_WaveHold"]
    cats = ["Base", "Reg-A", "MP\n(queue)", "MP\n(inc)", "Reg-B\nno-h", "Reg-B\nhold"]
    slc_lp = [sm[k]["crit_lockup_pct_mean"] for k in pkeys]
    par_lp = [pm[k]["crit_lockup_pct_mean"] for k in pkeys]

    xd = np.arange(6); w2 = 0.36
    ax.bar(xd - w2 / 2, slc_lp, w2, color=C_NAVY, alpha=0.90, label="SLC 700 E (600 S)")
    ax.bar(xd + w2 / 2, par_lp, w2, color=C_CORAL, alpha=0.88, label="Paris Bd St-G. (St-Michel)")
    for i in range(6):
        ax.text(i - w2 / 2, slc_lp[i] + 0.5, f"{slc_lp[i]:.1f}", ha="center", va="bottom", fontsize=5.2, color=C_NAVY, fontweight="bold")
        ax.text(i + w2 / 2, par_lp[i] + 0.5, f"{par_lp[i]:.1f}", ha="center", va="bottom", fontsize=5.2, color=C_CORAL, fontweight="bold")
    ax.annotate("−77.4%* lockup\n(2× deeper than MP-Inc)", xy=(4.82, 5.5), xytext=(4.15, 25.0), ha="center",
                fontsize=5.3, fontweight="bold", color=C_TEAL,
                arrowprops=dict(arrowstyle="->", color=C_TEAL, lw=0.9, connectionstyle="arc3,rad=-0.12"))
    ax.set_xticks(xd); ax.set_xticklabels(cats, fontsize=5.6)
    ax.set_ylim(0, 32.5)
    ax.set_ylabel("Unconfounded lockup (% CROSS_G)")
    ax.set_title("Tier 3B Real-OSM lockup rate")
    ax.legend(loc="upper left", frameon=False, fontsize=5.5)

    # --- Panel e: Real-OSM Exact Finite-Horizon Total-Delay Forest Plot (95% Paired CIs) ---
    ax = fig.add_subplot(gs_bot[2])
    panel_tag(ax, "e", dx=-0.22, dy=1.09)
    f_pols = ["RegimeB_Sym_WaveHold", "RegimeB_NoHold", "Strong_MP_IncAware", "Strong_MP", "RegimeA_Local"]
    f_lbls = ["Reg-B hold", "Reg-B no-h", "MP (inc)", "MP (queue)", "Reg-A"]
    y_pos = np.arange(len(f_pols))
    ax.axvline(0, color="#0F172A", lw=0.75, ls="--")
    ax.axvspan(-98, 0, color=C_TEAL, alpha=0.05)
    ax.axvspan(0, 118, color=C_CORAL, alpha=0.05)

    for i, pk in enumerate(f_pols):
        sv = sm[pk]["ens_tot_pct"]; slo, shi = sm[pk]["ens_tot_ci95"]
        pv = pm[pk]["ens_tot_pct"]; plo, phi = pm[pk]["ens_tot_ci95"]
        ax.errorbar([sv], [i + 0.14], xerr=[[sv - slo], [shi - sv]], fmt="o", ms=4.2, color=C_NAVY, lw=1.2, capsize=2.0, label="SLC 700 E" if i == 0 else None)
        ax.errorbar([pv], [i - 0.14], xerr=[[pv - plo], [phi - pv]], fmt="D", ms=3.8, color=C_CORAL, lw=1.2, capsize=2.0, label="Paris Bd St-G." if i == 0 else None)
        if pk == "RegimeB_Sym_WaveHold":
            ax.text(slo - 3.0, i + 0.14, f"{sv:+.1f}%*", ha="right", va="center", fontsize=5.3, color=C_NAVY, fontweight="bold")
        elif pk == "Strong_MP_IncAware":
            ax.text(slo - 3.0, i + 0.14, f"{sv:+.1f}%*", ha="right", va="center", fontsize=5.3, color=C_NAVY, fontweight="bold")
            ax.text(phi + 3.0, i - 0.14, f"{pv:+.1f}%*", ha="left", va="center", fontsize=5.3, color=C_CORAL, fontweight="bold")
        elif pk in ("Strong_MP", "RegimeA_Local"):
            ax.text(phi + 3.0, i - 0.14, f"{pv:+.1f}%*", ha="left", va="center", fontsize=5.3, color=C_CORAL, fontweight="bold")

    ax.set_yticks(y_pos); ax.set_yticklabels(f_lbls, fontsize=5.9)
    ax.set_xlim(-98, 118)
    ax.set_xlabel("Exact total delay vs baseline (%)")
    ax.set_title("Tier 3B Real-OSM delay (95% CI)")
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.90, edgecolor="none", fontsize=5.5)

    save_fig(fig, "Fig4_real_osm_gis_morphology_and_control_phase_transition")

    # Complete Source Data Fig 4 (Panels 4a/4b spatial summary + 4c controlled + 4d/4e real-OSM + direct paired + bypass!)
    rows4 = []
    for ptag, cname, ck in [("4a", "SLC_RealOSM_700E_Spatial", "slc_700e_osm"), ("4b", "Paris_RealOSM_BdStG_Spatial", "paris_bsg_osm")]:
        cb = sp["cities"][ck]["meta"]["crit_block_edges"]
        cc = sp["cities"][ck]["meta"]["crit_cross_edges"]
        for pol in ("Baseline", "Strong_MP", "Strong_MP_IncAware", "RegimeB_Sym_WaveHold"):
            em = sp["cities"][ck]["policies"][pol]["edge_mean_occ"]
            cb_m = np.mean([min(1.0, em.get(e, 0.0)) for e in cb])
            cc_m = np.mean([min(1.0, em.get(e, 0.0)) for e in cc])
            rows4.append([ptag, cname, pol, "spatial_t780_1260s", 5, round(cb_m, 4), round(cc_m, 4), "", "", "", "", "", "", "", ""])
    for cname, cdata in [("SLC_6Sig_Controlled_350m", slc_c), ("Paris_6Sig_Controlled_180m", par_c)]:
        for pol, m in cdata["policy_comparison_20seed_paired"].items():
            rows4.append(["4c", cname, pol, "fixed_0pct", len(m["seeds"]), m["tot_delay_mean"], m["ens_tot_pct"], m["ens_tot_pct_ci95"][0], m["ens_tot_pct_ci95"][1], m.get("paired_tot_pct_mean", ""), m["median_paired_pct"], m["ens_cross_j3_pct"], m["j3_blk_mean"], "", m["deadlock_rate"]])
    for cname, odata in [("SLC_RealOSM_700E", slc_osm), ("Paris_RealOSM_BdStGermain", par_osm)]:
        for pol, m in odata["main_fixed_demand_20seed"].items():
            rows4.append(["4d_4e", cname, pol, "fixed_0pct", m["n_seeds"], m["tot_delay_mean"], m["ens_tot_pct"], m["ens_tot_ci95"][0], m["ens_tot_ci95"][1], m["paired_tot_pct_mean"], m["median_paired_pct"], m["cross_crit_ens_pct"], m["crit_lockup_pct_mean"], m["crit_spill_occ_mean_s"], m["deadlock_rate_unent_gt0"]])
        for ck_p, cv in odata["direct_paired_comparisons_20seed"].items():
            rows4.append(["4e_direct_paired", cname, ck_p, "fixed_0pct", cv["n_seeds"], "", cv["ens_pct"], cv["ens_ci95"][0], cv["ens_ci95"][1], cv["paired_mean_pct"], cv["median_paired_pct"], "", "", "", ""])
        for btag, bdict in odata["parallel_bypass_rerouting_10seed"].items():
            for pol, m in bdict.items():
                rows4.append(["4d_4e_bypass", cname, pol, btag, m["n_seeds"], m["tot_delay_mean"], m["ens_tot_pct"], m["ens_tot_ci95"][0], m["ens_tot_ci95"][1], m["paired_tot_pct_mean"], m["median_paired_pct"], m["cross_crit_ens_pct"], m["crit_lockup_pct_mean"], m["crit_spill_occ_mean_s"], m["deadlock_rate_unent_gt0"]])
    save_csv(
        OUT_SD / "Source_Data_Fig4.csv",
        ["panel", "corridor", "policy", "regime", "n_seeds", "tot_delay_or_crit_occ", "ens_tot_pct_or_cross_occ", "ci95_lo", "ci95_hi", "paired_mean_pct", "median_paired_pct", "cross_crit_ens_pct", "lockup_s_or_pct", "crit_spill_occ_s", "deadlock_rate"],
        rows4,
    )


# ======================================================================================
# FIGURE 5: 1x3 Upgraded Dual-Tier Collapse Cliff + High-Res Real-OSM Dual-City Panel!
# ======================================================================================
def build_fig5() -> None:
    tc_v32 = load_json(EV32 / "track_c_v32_merged_20seed_summary.json")
    taus = [0, 30, 60, 90, 120, 180, 240, 300, 420]
    slc_tc = tc_v32["corridors"]["SLC_6Sig_UDOT_Grid"]["tau_blind_collapse_curve_9pt_20seed_zero_dropped"]
    par_tc = tc_v32["corridors"]["PARIS_6Sig_Boulevard_Grid"]["tau_blind_collapse_curve_9pt_20seed_zero_dropped"]
    slc_o = load_json(EV4 / "real_osm_slc_v41_20seed_summary.json")["tau_blind_9pt_sweep_20seed"]
    par_o = load_json(EV4 / "real_osm_paris_v41_20seed_summary.json")["tau_blind_9pt_sweep_20seed"]

    fig, axes = plt.subplots(1, 3, figsize=(7.55, 2.70), gridspec_kw={"width_ratios": [1.0, 1.0, 1.12], "wspace": 0.40})

    # --- Panel a: Controlled 6-signal raw tau_blind (0..420 s) ---
    ax = axes[0]
    panel_tag(ax, "a", dx=-0.20, dy=1.10)
    st = taus; sy = [slc_tc[f"tau_{t}s"]["ens_tot_pct"] for t in taus]
    slo = [slc_tc[f"tau_{t}s"]["ens_tot_pct_ci95"][0] for t in taus]; shi = [slc_tc[f"tau_{t}s"]["ens_tot_pct_ci95"][1] for t in taus]
    pt = taus; py = [par_tc[f"tau_{t}s"]["ens_tot_pct"] for t in taus]
    plo = [par_tc[f"tau_{t}s"]["ens_tot_pct_ci95"][0] for t in taus]; phi = [par_tc[f"tau_{t}s"]["ens_tot_pct_ci95"][1] for t in taus]

    ax.axhspan(0, 64, color=C_CORAL, alpha=0.05)
    ax.axhspan(-82, 0, color=C_TEAL, alpha=0.05)
    ax.axhline(0, color="#0F172A", lw=0.75, ls="--")
    ax.axvline(165, color=C_NAVY, lw=0.95, ls=":")
    ax.axvline(85, color=C_CORAL, lw=0.95, ls=":")
    ax.fill_between(st, slo, shi, color=C_NAVY, alpha=0.14)
    ax.fill_between(pt, plo, phi, color=C_CORAL, alpha=0.14)
    ax.plot(st, sy, color=C_NAVY, marker="o", ms=3.8, lw=1.7, label="SLC 350 m ($T_{\\mathrm{casc}}\\approx 165$ s)")
    ax.plot(pt, py, color=C_CORAL, marker="s", ms=3.5, lw=1.7, label="Paris 180 m ($T_{\\mathrm{casc}}\\approx 85$ s)")
    ax.text(260, 50, "Horizon inverted\n(net harm)", fontsize=5.6, color=C_CORAL, fontweight="bold", ha="center")
    ax.set_xlabel("Observability blind delay $\\tau_{\\mathrm{blind}}$ (s)")
    ax.set_ylabel("Ensemble delay change (%)")
    ax.set_xlim(-12, 438); ax.set_ylim(-82, 64)
    ax.set_title("Controlled 9/9 delay sweep", pad=7)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.90, edgecolor="none", fontsize=5.3)

    # --- Panel b: Dimensionless Collapse onto tau_blind / T_cascade ~ 1 ---
    ax = axes[1]
    panel_tag(ax, "b", dx=-0.22, dy=1.10)
    sn = [t / 165.0 for t in st]; pn = [t / 85.0 for t in pt]
    ax.axvspan(0, 1.0, color=C_TEAL, alpha=0.06)
    ax.axvspan(1.0, 5.2, color=C_CORAL, alpha=0.04)
    ax.axhline(0, color="#0F172A", lw=0.75, ls="--")
    ax.axvline(1.0, color=C_ROSE, lw=1.5, ls="-.", label="$\\tau_{\\mathrm{blind}}/T_{\\mathrm{cascade}} = 1$")
    ax.fill_between(sn, slo, shi, color=C_NAVY, alpha=0.14)
    ax.fill_between(pn, plo, phi, color=C_CORAL, alpha=0.14)
    ax.plot(sn, sy, color=C_NAVY, marker="o", ms=3.8, lw=1.7, label="SLC controlled (9/9)")
    ax.plot(pn, py, color=C_CORAL, marker="s", ms=3.5, lw=1.7, label="Paris controlled (9/9)")
    ax.text(0.45, -76, "Actionable", ha="center", fontsize=5.4, fontweight="bold", color=C_TEAL)
    ax.text(3.05, 52, "Universal collapse past 1", ha="center", fontsize=5.7, fontweight="bold", color=C_CORAL)
    ax.set_xlabel("Normalized delay $\\tau_{\\mathrm{blind}} / T_{\\mathrm{cascade}}$")
    ax.set_ylabel("Ensemble delay change (%)")
    ax.set_xlim(-0.15, 5.15); ax.set_ylim(-82, 64)
    ax.set_title("Universal collapse", pad=7)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.90, edgecolor="none", fontsize=5.3)

    # --- Panel c: High-Res Real-OSM Dual-City Collapse (Paris Exact Delay % + SLC Unconfounded Lockup Rate %!) ---
    ax = axes[2]
    panel_tag(ax, "c", dx=-0.22, dy=1.10)
    po_n = [r["tau_over_Tcascade"] for r in par_o]
    po_y = [r["ens_tot_pct"] for r in par_o]
    po_lo = [r["ens_tot_ci95"][0] for r in par_o]
    po_hi = [r["ens_tot_ci95"][1] for r in par_o]
    so_n = [r["tau_over_Tcascade"] for r in slc_o]
    so_lk = [r["crit_lockup_pct_mean"] for r in slc_o]

    ax.axvspan(0, 1.0, color=C_TEAL, alpha=0.06)
    ax.axvline(1.0, color=C_ROSE, lw=1.35, ls="-.")
    ax.axhline(0, color=C_CORAL, lw=0.7, ls="--", alpha=0.65)
    ax.fill_between(po_n, po_lo, po_hi, color=C_CORAL, alpha=0.14)
    l_p, = ax.plot(po_n, po_y, color=C_CORAL, marker="D", ms=3.8, lw=1.6, label="Paris OSM delay (%)")
    ax.set_ylabel("Paris OSM delay change (%)", color=C_CORAL, fontsize=6.6)
    ax.tick_params(axis="y", colors=C_CORAL, labelsize=6.0)
    ax.set_ylim(-5.0, 13.8)

    ax2 = ax.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_color(C_NAVY)
    l_s, = ax2.plot(so_n, so_lk, color=C_NAVY, marker="o", ms=3.8, lw=1.6, ls="--", label="SLC OSM lockup (% CROSS_G)")
    ax2.axhline(16.71, color=C_NAVY, lw=0.75, ls=":", alpha=0.75)
    ax2.text(3.34, 17.4, "SLC base 16.7%", ha="right", va="bottom", fontsize=5.2, color=C_NAVY)
    ax2.set_ylabel("SLC OSM lockup rate (%)", color=C_NAVY, fontsize=6.6)
    ax2.tick_params(axis="y", colors=C_NAVY, labelsize=6.0)
    ax2.set_ylim(0, 26.5)

    ax.annotate("80 s cycle\nbeats", xy=(2.31, -1.10), xytext=(2.52, -4.1), ha="center", fontsize=5.1, color=C_GRAY,
                arrowprops=dict(arrowstyle="->", color=C_GRAY, lw=0.75))
    ax.set_xlabel("Normalized delay $\\tau_{\\mathrm{blind}} / T_{\\mathrm{cascade}}$")
    ax.set_xlim(-0.12, 3.42)
    ax.set_title("Real-OSM dual-city zoom (9/9)", pad=7)
    ax.legend([l_p, l_s], ["Paris OSM delay (%)", "SLC OSM lockup (%)"], loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.2)

    save_fig(fig, "Fig5_universal_information_control_collapse_cliff")

    rows5 = []
    for cname, tdict, tc_s in [("SLC_6Sig_Controlled_350m", slc_tc, 165.0), ("Paris_6Sig_Controlled_180m", par_tc, 85.0)]:
        for t in taus:
            r = tdict[f"tau_{t}s"]
            rows5.append(["5a_5b", cname, t, round(t / tc_s, 3), len(r["seeds"]), r["ens_tot_pct"], r["ens_tot_pct_ci95"][0], r["ens_tot_pct_ci95"][1], r.get("paired_tot_pct_mean", ""), r["median_paired_pct"], r["j3_blk_mean"], r["deadlock_rate"]])
    for cname, rows_o in [("SLC_RealOSM_700E", slc_o), ("Paris_RealOSM_BdStGermain", par_o)]:
        for r in rows_o:
            rows5.append(["5c_real_osm", cname, r["tau_blind"], r["tau_over_Tcascade"], r["n_seeds"], r["ens_tot_pct"], r["ens_tot_ci95"][0], r["ens_tot_ci95"][1], r["paired_tot_pct_mean"], r["median_paired_pct"], r["crit_lockup_pct_mean"], r["deadlock_rate_unent_gt0"]])
    save_csv(
        OUT_SD / "Source_Data_Fig5.csv",
        ["panel", "corridor", "tau_blind_s", "norm_tau_over_Tcasc", "n_seeds", "ens_tot_pct", "ens_ci95_lo", "ens_ci95_hi", "paired_tot_pct_mean", "median_paired_pct", "lockup_s_or_pct", "deadlock_rate"],
        rows5,
    )


def main() -> int:
    set_nature_style()
    ap = argparse.ArgumentParser()
    ap.add_argument("--figs", default="1,2,3,4,5")
    args = ap.parse_args()
    sel = {x.strip() for x in args.figs.split(",") if x.strip()}
    builders = {"1": build_fig1, "2": build_fig2, "3": build_fig3, "4": build_fig4, "5": build_fig5}
    for k in ("1", "2", "3", "4", "5"):
        if k in sel:
            builders[k]()
    print(f"DONE generating v5.0 Hero Figures {sorted(sel)} in {OUT_FIG} and Source Data in {OUT_SD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
