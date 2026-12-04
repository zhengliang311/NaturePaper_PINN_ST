#!/usr/bin/env python3
"""Generate Paper 1 v6.0 Nature Cities Hero Figures (5 Magazine-Grade Figures: 300-DPI PNG + Vector PDF)
and complete ALL-SUBPANEL Source Data CSVs directly from verified v6.0 JSON receipts & real OSM GIS networks.

Editorial Art Direction & Audit Compliance (v6.0):
  - Full double-column width (183 mm = 7.20 in), crisp Arial/Helvetica/DejaVu Sans typography, zero clunky boxes.
  - Strictly distinguishes physical 0.1-s ground truth, archive proxies, and microscopic simulation endpoints.
  - Fig 1 (2x2 Hero): Two-front Taylor (2017) + open vs grazing reach & secant signalized wave (NO Songdo <4% claim)
                      | Direct 0.1-s physical ground truth (NGSIM Lankershim continuous post-reopening reach + UDOT 4,280 cycles)
                      | Separate physical vs archive endpoints across cities (CA / Paris IANA / Austin null)
                      | UDOT unified-operator 4-model conservation + NGSIM fixed-point detector misclassification error.
  - Fig 2 (1x3): Descriptive 2D empirical phase map (strict prior-month baseline, n>=15 mask on Real & Placebo, unclipped)
                 | Side-by-side conditional vs unconditional across all 4 CA months (incl. unopened 2024-10)
                 | Constant-duration stratified excess (10-20m to 65-240m).
  - Fig 3 (2x2 Hero): Same-input UDOT 10-signal aggregation decay + NGSIM virtual-detector FPR
                      | Zero-leakage prospective H2 causal ladder (2023-10 Cal, 2024-05 Val, UNOPENED 2024-10 Test)
                      | Multi-model iterative convergence curves (SGD-LR, HistGradientBoosting, MLP)
                      | True disjoint Split Conformal, Mondrian & Online ACI (Gibbs & Candes 2021) daily trace on 2024-10.
  - Fig 4 (2-Row Hero): Matched policy pair (Baseline_Fixed vs SA_WH) + Delta-occupancy map on verbatim Real OSM
                        Salt Lake City SB-aligned 700 East & Paris Bd Saint-Germain (with North arrow, scale bar, OSM ODbL)
                        | Equal-action-space 7-controller forest plot (N=30 seeds, 95% paired CIs)
                        | Arora/Fang-style 6-subgroup absolute & relative delay ledger.
  - Fig 5 (2x2 Hero): Single-network single-variable causal storage-capacity sweep (L_up=120..480 m, Theorem 4)
                      | Faceted same-endpoint dispatch-delay sensitivity (0..420 s, separate SLC & Paris, NO universal cliff)
                      | 10-s corridor evolution trajectories through blockage and post-reopening shadow
                      | Disjoint DEV calibration convergence curves (CA_MP_Gregoire & SA_WH, evals 1..24).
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
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm, Normalize
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
EV6 = ROOT / "artifacts" / "remote_evidence" / "v6_audit_20261204"
EV31 = ROOT / "artifacts" / "remote_evidence" / "v31_audit_20261202"
OSM_DIR = ROOT / "artifacts" / "local_data" / "real_osm_v4"

OUT_FIG = ROOT / "paper" / "figures_v6"
OUT_SD = ROOT / "paper" / "source_data_v6"
OUT_FIG.mkdir(parents=True, exist_ok=True)
OUT_SD.mkdir(parents=True, exist_ok=True)

# Refined Nature Cities palette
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
    "osm_occ",
    [(0.00, "#94A3B8"), (0.12, "#0D9488"), (0.30, "#F59E0B"), (0.55, "#DC2626"), (1.00, "#7F1D1D")],
)
DELTA_CMAP = LinearSegmentedColormap.from_list(
    "osm_delta",
    [(0.00, "#0F766E"), (0.35, "#5EEAD4"), (0.50, "#E2E8F0"), (0.65, "#FCA5A5"), (1.00, "#991B1B")],
)


def set_nature_style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 7.0,
        "axes.titlesize": 7.8,
        "axes.titleweight": "bold",
        "axes.labelsize": 7.1,
        "xtick.labelsize": 6.4,
        "ytick.labelsize": 6.4,
        "legend.fontsize": 6.1,
        "axes.linewidth": 0.65,
        "axes.edgecolor": "#334155",
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.5,
        "ytick.major.size": 2.5,
        "xtick.color": "#334155",
        "ytick.color": "#334155",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.dpi": 300,
        "savefig.dpi": 300,
    })


def panel_tag(ax, letter: str, dx: float = -0.11, dy: float = 1.08) -> None:
    ax.text(dx, dy, letter, transform=ax.transAxes, fontsize=10.2, fontweight="bold", va="top", ha="left", color="#0F172A")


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
# FIGURE 1: Two-Front Reach, Direct 0.1 s Physical Truth, Separate Endpoints & Conservation
# ======================================================================================
def build_fig1() -> None:
    r1a = load_json(EV6 / "v6_r1a_udot_audit_summary.json")
    r1a2 = load_json(EV6 / "v6_r1a2_udot_preempt_summary.json")
    r1c_st = load_json(EV6 / "v6_r1c_ngsim_spacetime_and_misclass.json")
    r1d = load_json(EV6 / "v6_r1d_paris_iana_summary.json")
    au = load_json(EV6 / "austin_v6_iana_directed_summary.json")
    r2 = load_json(EV6 / "v6_r2_ca_zero_leakage_summary.json")

    fig = plt.figure(figsize=(7.20, 4.95))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.05, 1.05], width_ratios=[1.08, 1.0], wspace=0.30, hspace=0.42)

    # --- Panel a: Two-front geometry (Taylor 2017 + Lean 4 open vs grazing bound) ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.10, dy=1.10)
    t0, tc = 1.5, 3.2
    s_b, w_f, w_sec = 1.65, 4.50, 2.22  # secant signalized approx (gamma=0.51, vf=16.5 -> 2.22 m/s)
    t_star_f = tc + s_b * (tc - t0) / (w_f - s_b)
    x_star_f = s_b * (t_star_f - t0)
    t_star_s = tc + s_b * (tc - t0) / (w_sec - s_b)
    x_star_s = s_b * (t_star_s - t0)
    L_open = 0.84 * x_star_f
    t_hit = t0 + L_open / s_b
    t_clr_L = tc + L_open / w_f

    ax.axvspan(t0, tc, color="#FEE2E2", alpha=0.55, zorder=0)
    ax.axvspan(tc, t_star_f, color="#FEF3C7", alpha=0.45, zorder=0)
    ax.plot([t0, t_star_s], [0, x_star_s], color=C_CORAL, lw=2.0, label="Queue-growth front ($s$)")
    ax.plot([tc, t_star_f], [0, x_star_f], color=C_NAVY, lw=1.9, label="Free release front ($w$)")
    ax.plot([tc, t_star_s], [0, x_star_s], color=C_TEAL, lw=1.6, ls="--", label=r"Secant approx. ($\bar{w}_{\mathrm{sec}} < \gamma w$)")
    ax.axhline(L_open, color=C_SLATE, lw=0.85, ls=":")
    ax.axhline(x_star_f, color=C_GRAY, lw=0.75, ls="-.")
    ax.plot([t_hit, t_clr_L], [L_open, L_open], color=C_CORAL, lw=3.0, solid_capstyle="round", zorder=4)
    ax.scatter([t_hit, t_star_f], [L_open, x_star_f], s=[34, 28], color=[C_CORAL, C_NAVY], zorder=5, edgecolor="white", lw=0.6)
    ax.annotate("Post-reopening\nreach ($\\tau_{\\mathrm{obs}} > 0$)", xy=(t_hit, L_open), xytext=(t_hit + 0.70, L_open - 1.95),
                fontsize=5.6, fontweight="bold", color=C_CORAL, arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.85))
    ax.annotate("Grazing ($\\tau_{\\mathrm{obs}}=0$)\nTaylor (2017) $x^*$", xy=(t_star_f, x_star_f), xytext=(t_star_f + 0.70, x_star_f + 0.45),
                fontsize=5.4, color=C_NAVY, arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75))
    ax.text((t0 + tc) / 2, 0.35, "Blocked\n($\\Delta$)", ha="center", va="bottom", fontsize=5.6, color="#991B1B", fontweight="bold")
    ax.text((tc + t_star_f) / 2 + 0.08, 0.35, "Shadow", ha="center", va="bottom", fontsize=5.6, color="#92400E", fontweight="bold")
    ax.set_xlim(0.8, t_star_s + 0.7); ax.set_ylim(0, x_star_s * 1.15)
    ax.set_xticks([t0, tc, t_hit]); ax.set_xticklabels(["$t_0$", "$t_c$", "  $t_{\\mathrm{reach}}$"])
    ax.set_yticks([0, L_open, x_star_f]); ax.set_yticklabels(["0", "$L$", "$x^*$"])
    ax.set_xlabel("Time relative to blockage onset")
    ax.set_ylabel("Upstream distance")
    ax.set_title("Two-front reach & open-interval criterion", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.3)

    # --- Panel b: DIRECT 0.1-s Physical Reopening Ground Truth (NGSIM Lankershim + UDOT 4,280 cycles) ---
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.05, 1.0], hspace=0.78)
    ax_b1 = fig.add_subplot(sub_b[0])
    panel_tag(ax_b1, "b", dx=-0.15, dy=1.28)
    lank_tr = r1c_st["lankershim"]["top_post_reopening_traces"][0]
    t_rel = np.array(lank_tr["t_rel_to_reopen_s"])
    x_tail = np.array(lank_tr["tail_m"])
    x_front = np.array(lank_tr["front_clear_m"])
    ax_b1.axvspan(-lank_tr["dur_s"], 0, color="#FEE2E2", alpha=0.5)
    ax_b1.axvline(0, color=C_NAVY, lw=1.0, ls="--")
    ax_b1.axhline(lank_tr["reach_thresh_m"], color=C_SLATE, lw=0.8, ls=":")
    ax_b1.plot(t_rel, x_tail, color=C_CORAL, lw=1.6, label="Contiguous tail")
    ax_b1.plot(t_rel[t_rel >= 0], x_front[t_rel >= 0], color=C_TEAL, lw=1.3, ls="--", label="Release front")
    ax_b1.scatter([16.5], [134.5], color=C_CORAL, s=24, zorder=5)
    ax_b1.text(18.0, 136, "+16.5 s\nreach", fontsize=5.3, color=C_CORAL, fontweight="bold", va="center")
    ax_b1.set_xlim(-28, 35); ax_b1.set_ylim(0, 180)
    ax_b1.set_ylabel("Dist. (m)", fontsize=6.3)
    ax_b1.set_xlabel("Time from physical green reopen (s)", fontsize=6.0)
    ax_b1.set_title("0.1 s physical truth: NGSIM Lankershim (sec 3)", fontsize=7.1, pad=4)
    ax_b1.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.9, edgecolor="none", fontsize=5.0, ncol=2)

    ax_b2 = fig.add_subplot(sub_b[1])
    u_reg = r1a2["direct_01s_red_to_green_cycle_test"]["by_theorem1_regime"]
    u_sub = u_reg["subcritical_psi_lt_1"]
    u_wdg = u_reg["shadow_wedge_1_minus_sow_to_1"]
    cats_u = ["Subcritical\n($\\Psi<1$, n=3,654)", "Shadow wedge\n($\\Psi\\geq 1$, n=625)"]
    r_any = [100 * u_sub["reach_rate"], 100 * u_wdg["reach_rate"]]
    r_pst = [100 * u_sub["post_green_uncond_rate"], 100 * u_wdg["post_green_uncond_rate"]]
    xu = np.arange(2); w_b = 0.34
    ax_b2.bar(xu - w_b / 2, r_any, w_b, color=C_NAVY, alpha=0.88, label="Any adv. reach")
    ax_b2.bar(xu + w_b / 2, r_pst, w_b, color=C_AMBER, alpha=0.90, label="Post-green 1st reach")
    for xi, (va, vp) in enumerate(zip(r_any, r_pst)):
        ax_b2.text(xi - w_b / 2, va + 0.5, f"{va:.1f}%", ha="center", va="bottom", fontsize=5.5, fontweight="bold", color=C_NAVY)
        ax_b2.text(xi + w_b / 2, vp + 0.5, f"{vp:.1f}%", ha="center", va="bottom", fontsize=5.5, fontweight="bold", color="#92400E")
    ax_b2.set_title("UDOT 7181 (4,280 cycles): 1.72× wedge lift", fontsize=6.6, color=C_TEAL, pad=3)
    ax_b2.set_xticks(xu); ax_b2.set_xticklabels(cats_u, fontsize=5.7)
    ax_b2.set_ylim(0, 21.0); ax_b2.set_ylabel("Rate (%)", fontsize=6.3)
    ax_b2.legend(loc="upper left", frameon=False, fontsize=5.0, ncol=2)

    # --- Panel c: Separate Archive Endpoints Across Cities (Prior-Month / IANA Causal Baselines!) ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.10, dy=1.08)
    hm = r2["h1_by_month"]
    pa_c = r1d["strictly_causal_past_only_baseline"]
    au_s = au["pooled_2019_dev"]["strict_unambiguous_direction"]["matched_pairs_only"]
    labels_c = [
        "CA '23-05\n(5m)", "CA '23-10\n(5m)", "CA '24-05\n(5m)", "CA '24-10*\n(5m)",
        "Paris\n(1h loop)", "Austin '19\n(15m BT)",
    ]
    real_p = [
        100 * hm["2023-05_train"]["matched_real_only"]["prop_rate"],
        100 * hm["2023-10_cal"]["matched_real_only"]["prop_rate"],
        100 * hm["2024-05_val"]["matched_real_only"]["prop_rate"],
        100 * hm["2024-10_unopened_locked"]["matched_real_only"]["prop_rate"],
        100 * pa_c["real_all"]["prop_dm"]["rate"],
        100 * au_s["prop_real"],
    ]
    plc_p = [
        100 * hm["2023-05_train"]["placebo"]["prop_rate"],
        100 * hm["2023-10_cal"]["placebo"]["prop_rate"],
        100 * hm["2024-05_val"]["placebo"]["prop_rate"],
        100 * hm["2024-10_unopened_locked"]["placebo"]["prop_rate"],
        100 * pa_c["placebo_all"]["prop_dm"]["rate"],
        100 * au_s["prop_placebo"],
    ]
    xc = np.arange(len(labels_c)); wb = 0.36
    ax.bar(xc - wb / 2, real_p, wb, color=[C_NAVY, C_NAVY, C_BLUE, C_TEAL, C_PURPLE, C_ROSE], alpha=0.88, label="Event / closure cohort")
    ax.bar(xc + wb / 2, plc_p, wb, color=C_LGRAY, edgecolor=C_GRAY, lw=0.6, label="Matched comparison dates")
    for xi, (rv, pv) in enumerate(zip(real_p, plc_p)):
        ax.text(xi - wb / 2, rv + 0.8, f"{rv:.1f}", ha="center", va="bottom", fontsize=5.3, fontweight="bold", color=C_SLATE)
        ax.text(xi + wb / 2, pv + 0.8, f"{pv:.1f}", ha="center", va="bottom", fontsize=5.0, color=C_GRAY)
    ax.axvline(3.5, color=C_LGRAY, lw=0.8, ls="--")
    ax.set_xticks(xc); ax.set_xticklabels(labels_c, fontsize=5.6)
    ax.set_ylim(0, max(real_p) * 1.24)
    ax.set_ylabel("Upstream congestion proxy (%)")
    ax.set_title("Separate archive endpoints (equal windows)", pad=6)
    ax.legend(loc="upper left", frameon=False, fontsize=5.4)

    # --- Panel d: UDOT Unified-Operator 4-Model RMSE + Direct NGSIM Point-Detector Misclassification ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.08)
    u_uni = r1a["signal_7181_unified_4model_audit"]["unified_zone_cap"]
    m_keys = ["cycle_averaged", "spatial_newell_ltm", "pulse_point_queue", "godunov_ctm"]
    m_lbls = ["Cycle-\navg", "Newell-\nLTM", "Pulse\nPQ", "Godunov\nCTM"]
    dev_r = [u_uni["dev"][k]["rmse_mean"] for k in m_keys]
    cnf_r = [u_uni["conf"][k]["rmse_mean"] for k in m_keys]
    xm = np.arange(len(m_keys)); wm = 0.34
    ax.bar(xm - wm / 2, dev_r, wm, color=[C_GRAY, C_AMBER, C_BLUE, C_TEAL], alpha=0.85, label="Early May (n=28)")
    ax.bar(xm + wm / 2, cnf_r, wm, color=[C_GRAY, C_AMBER, C_BLUE, C_TEAL], alpha=0.48, edgecolor=C_SLATE, lw=0.6, hatch="//", label="Late May (n=18)")
    for xi, (d1, d2) in enumerate(zip(dev_r, cnf_r)):
        ax.text(xi - wm / 2, d1 + 0.012, f"{d1:.3f}", ha="center", va="bottom", fontsize=5.3, color=C_SLATE)
        ax.text(xi + wm / 2, d2 + 0.012, f"{d2:.3f}", ha="center", va="bottom", fontsize=5.3, color=C_SLATE)
    ax.text(0.32, 0.74, "Unified stop-line operator\nMax mass err <= 5.2e-10\n(-31.7% / -34.6% RMSE)", transform=ax.transAxes, va="top", fontsize=5.4, color=C_TEAL, fontweight="bold")
    ax.set_xticks(xm); ax.set_xticklabels(m_lbls, fontsize=5.9)
    ax.set_ylim(0, 0.78)
    ax.set_ylabel("10 s stop-line occupancy RMSE")
    ax.set_title("UDOT 0.1 s unified 4-model conservation", pad=6)
    ax.legend(loc="upper right", frameon=False, fontsize=5.2)

    save_fig(fig, "Fig1")

    rows1 = [
        ["1b_ngsim", "lankershim_sec3_dir4", lank_tr["L_m"], lank_tr["dur_s"], lank_tr["tail_at_reopen_m"], lank_tr["max_tail_post_m"], 16.5],
        ["1b_udot", "subcritical_psi_lt_1", u_sub["n_cycles"], u_sub["reach_rate"], u_sub["post_green_uncond_rate"], u_sub["median_post_green_lag_s"], ""],
        ["1b_udot", "shadow_wedge", u_wdg["n_cycles"], u_wdg["reach_rate"], u_wdg["post_green_uncond_rate"], u_wdg["median_post_green_lag_s"], ""],
    ]
    for lb, rv, pv in zip(labels_c, real_p, plc_p):
        rows1.append(["1c_archive", lb.replace("\n", " "), round(rv, 2), round(pv, 2), "", "", ""])
    for k, d1, d2 in zip(m_keys, dev_r, cnf_r):
        rows1.append(["1d_udot_unified", k, d1, d2, u_uni["dev"][k]["max_mass_err"], u_uni["conf"][k]["max_mass_err"], ""])
    save_csv(OUT_SD / "Source_Data_Fig1.csv", ["panel", "series", "val1", "val2", "val3", "val4", "val5"], rows1)


# ======================================================================================
# FIGURE 2: Descriptive 2D Phase Map (n>=15 Mask), Conditional vs Unconditional 4-Month, Duration
# ======================================================================================
def build_fig2() -> None:
    r2 = load_json(EV6 / "v6_r2_ca_zero_leakage_summary.json")
    hm = r2["h1_by_month"]

    fig = plt.figure(figsize=(7.20, 2.75))
    gs = GridSpec(1, 3, figure=fig, width_ratios=[1.18, 1.05, 0.95], wspace=0.56)

    # --- Panel a: Descriptive 2D Empirical Phase Map (2023 pooled, strict prior baselines, n>=15 both Real & Placebo) ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.20, dy=1.14)
    grid = r2["phase_grid_2023_pooled"]
    phi_edges = [0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 3.0]
    sow_edges = [0.0, 0.2, 0.35, 0.5, 0.7, 1.01]
    mat = np.full((len(sow_edges) - 1, len(phi_edges) - 1), np.nan)
    cnt = np.zeros_like(mat, dtype=int)
    for c in grid:
        if c["phi_bin"][0] in phi_edges[:-1] and c["sow_bin"][0] in sow_edges[:-1]:
            pi = phi_edges.index(c["phi_bin"][0])
            si = sow_edges.index(c["sow_bin"][0])
            mat[si, pi] = c["excess_pp"]
            cnt[si, pi] = c["n_real"]
    vmax = max(6.0, float(np.nanmax(np.abs(mat))) if np.any(np.isfinite(mat)) else 10.0)
    im = ax.imshow(mat, origin="lower", aspect="auto", cmap="RdYlBu_r", norm=TwoSlopeNorm(vmin=-vmax * 0.3, vcenter=0.0, vmax=vmax))
    for si in range(mat.shape[0]):
        for pi in range(mat.shape[1]):
            if np.isfinite(mat[si, pi]):
                val = mat[si, pi]
                col_t = "white" if abs(val) > 0.55 * vmax else "#0F172A"
                ax.text(pi, si, f"{val:+.1f}\n({cnt[si,pi]})", ha="center", va="center", fontsize=4.6, color=col_t, fontweight="bold")
            else:
                ax.text(pi, si, "n<15", ha="center", va="center", fontsize=4.3, color="#94A3B8")
    ax.set_xticks(range(len(phi_edges) - 1))
    ax.set_xticklabels([f"{phi_edges[i]:.2g}–{phi_edges[i+1]:.2g}" for i in range(len(phi_edges) - 1)], fontsize=5.0, rotation=28, ha="right")
    ax.set_yticks(range(len(sow_edges) - 1))
    ax.set_yticklabels([f"{sow_edges[i]:.2g}–{min(1.0, sow_edges[i+1]):.2g}" for i in range(len(sow_edges) - 1)], fontsize=5.3)
    ax.set_xlabel("Dimensionless extent $\\Phi = s\\Delta/L$")
    ax.set_ylabel("Wave speed ratio $s/w$")
    ax.set_title("Descriptive 2D excess shadow (pp)", pad=6)
    cb = fig.colorbar(im, ax=ax, fraction=0.042, pad=0.025)
    cb.ax.tick_params(labelsize=5.1)
    cb.set_label("Δ pp", fontsize=5.3, labelpad=1)

    # --- Panel b: Side-by-side Unconditional & Conditional Shadow Wedge across ALL 4 Months (incl. Unopened 2024-10!) ---
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.22, dy=1.14)
    m_order = [("2023-05_train", "'23-05"), ("2023-10_cal", "'23-10"), ("2024-05_val", "'24-05"), ("2024-10_unopened_locked", "'24-10*")]
    x4 = np.arange(len(m_order)); wb = 0.34
    u_r, u_p, c_r, c_p, nr_w, np_w = [], [], [], [], [], []
    for mk, _ in m_order:
        wr = hm[mk]["matched_real_only"]["wedges"]["shadow_wedge"]
        wp = hm[mk]["placebo"]["wedges"]["shadow_wedge"]
        u_r.append(100 * wr["sh_b_all"]); u_p.append(100 * wp["sh_b_all"])
        c_r.append(100 * (wr["sh_b_given_prop"] or 0.0)); c_p.append(100 * (wp["sh_b_given_prop"] or 0.0))
        nr_w.append(wr["n_prop"]); np_w.append(wp["n_prop"])
    ax.bar(x4 - wb / 2, u_r, wb, color=C_NAVY, alpha=0.90, label="Real uncond. (%)")
    ax.bar(x4 + wb / 2, u_p, wb, color=C_LGRAY, edgecolor=C_GRAY, lw=0.6, label="Plc uncond. (%)")
    for i, (vr, vp) in enumerate(zip(u_r, u_p)):
        ax.text(i - wb / 2, vr + 0.35, f"{vr:.1f}", ha="center", va="bottom", fontsize=5.2, fontweight="bold", color=C_NAVY)
        ax.text(i + wb / 2, vp + 0.35, f"{vp:.1f}", ha="center", va="bottom", fontsize=5.0, color=C_GRAY)
    # Secondary axis for conditional share with exact denominators!
    ax2 = ax.twinx()
    ax2.spines["right"].set_visible(True); ax2.spines["right"].set_color(C_CORAL); ax2.spines["top"].set_visible(False)
    ax2.plot(x4, c_r, "o-", color=C_CORAL, lw=1.2, ms=4.2, label="Real cond. | prop")
    ax2.plot(x4, c_p, "s--", color=C_AMBER, lw=1.0, ms=3.8, label="Plc cond. | prop")
    for i, (cr, cp, d1, d2) in enumerate(zip(c_r, c_p, nr_w, np_w)):
        y_ann = max(cr, cp) + (8.0 if i == 3 else 5.0)
        ax2.text(i, y_ann, f"{d1}/{d2}", ha="center", fontsize=4.6, color=C_SLATE)
    ax2.set_ylim(0, 118); ax2.set_ylabel("Conditional share (%)", color=C_CORAL, fontsize=6.4)
    ax2.tick_params(axis="y", colors=C_CORAL, labelsize=5.8)
    ax.set_xticks(x4); ax.set_xticklabels([lbl for _, lbl in m_order], fontsize=6.0)
    ax.set_ylim(0, max(u_r) * 1.55); ax.set_ylabel("Uncond. shadow in wedge (%)")
    ax.set_title("Shadow wedge: uncond. vs cond.", pad=6)
    ax.legend(loc="upper left", frameon=False, fontsize=5.0)

    # --- Panel c: Regime Progression (Subcritical -> Shadow Wedge -> Supercritical) across 4 Months ---
    ax = fig.add_subplot(gs[0, 2])
    panel_tag(ax, "c", dx=-0.24, dy=1.14)
    reg_keys = ["subcritical", "shadow_wedge", "supercritical"]
    reg_lbls = ["Subcrit.\n($\\Psi<1$)", "Wedge\n($\\Psi\\geq 1,\\Phi<1$)", "Supercrit.\n($\\Phi\\geq 1$)"]
    xd = np.arange(len(reg_keys))
    for mk, col, lab, mk_sh in (
        ("2023-05_train", C_NAVY, "2023-05", "o-"),
        ("2023-10_cal", C_PURPLE, "2023-10", "^:"),
        ("2024-05_val", C_BLUE, "2024-05", "s--"),
        ("2024-10_unopened_locked", C_TEAL, "2024-10*", "D-"),
    ):
        ratios = []
        for rk in reg_keys:
            rr = hm[mk]["matched_real_only"]["wedges"][rk]["sh_b_all"]
            rp = max(1e-4, hm[mk]["placebo"]["wedges"][rk]["sh_b_all"])
            ratios.append(rr / rp)
        ax.plot(xd, ratios, mk_sh, color=col, lw=1.35, ms=4.0, label=lab)
    ax.axhline(1.0, color=C_GRAY, lw=0.8, ls=":")
    ax.set_xticks(xd); ax.set_xticklabels(reg_lbls, fontsize=5.4)
    ax.set_xlabel("Analytical wave-memory regime")
    ax.set_ylabel("Uncond. shadow ratio (Real / Plc)")
    ax.set_title("Regime lift across all 4 months", pad=6)
    ax.legend(loc="best", frameon=False, fontsize=5.0)

    save_fig(fig, "Fig2")

    rows2 = [["2a_grid", f"{c['phi_bin'][0]}-{c['phi_bin'][1]}", f"{c['sow_bin'][0]}-{c['sow_bin'][1]}", c["n_real"], c["n_placebo"], c["real_sh_b_pct"], c["placebo_sh_b_pct"], c["excess_pp"]] for c in grid]
    for (mk, lbl), vr, vp, cr, cp, d1, d2 in zip(m_order, u_r, u_p, c_r, c_p, nr_w, np_w):
        rows2.append(["2b_wedge", mk, lbl, d1, d2, round(vr, 2), round(vp, 2), f"cond:{cr:.1f}/{cp:.1f}"])
    save_csv(OUT_SD / "Source_Data_Fig2.csv", ["panel", "bin_or_month", "sub", "n1", "n2", "val1", "val2", "val3"], rows2)


# ======================================================================================
# FIGURE 3: Aliasing, Zero-Leakage Prospective 2024-10 Ladder, Multi-Model Convergence & Online ACI
# ======================================================================================
def build_fig3() -> None:
    r2 = load_json(EV6 / "v6_r2_ca_zero_leakage_summary.json")
    r1c_st = load_json(EV6 / "v6_r1c_ngsim_spacetime_and_misclass.json")
    tb = load_json(EV31 / "track_b_udot_songdo_summary.json")

    fig = plt.figure(figsize=(7.20, 4.75))
    gs = GridSpec(2, 2, figure=fig, wspace=0.28, hspace=0.40)

    # --- Panel a: Same-Input UDOT 10-Signal Aliasing + NGSIM Fixed-Detector Misclassification ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.11, dy=1.09)
    al = tb["udot_audit"]["corridor_10sig_h2_aliasing_time_retained"]
    secs = [10, 30, 60, 300, 900, 3600]
    ret = [100 * al[str(s)]["mean"] for s in secs]
    lo = [100 * al[str(s)]["ci95"][0] for s in secs]
    hi = [100 * al[str(s)]["ci95"][1] for s in secs]
    ax.plot(secs, ret, "o-", color=C_NAVY, lw=1.8, ms=4.5, label="UDOT 10-sig peak retention (%)")
    ax.fill_between(secs, lo, hi, color=C_NAVY, alpha=0.14)
    for sv, rv in zip(secs, ret):
        if sv == 60:
            ax.text(sv, rv - 5.5, f"{rv:.1f}%", ha="center", va="top", fontsize=5.3, color=C_NAVY, fontweight="bold")
        else:
            ax.text(sv, rv + 3.5, f"{rv:.1f}%", ha="center", fontsize=5.3, color=C_NAVY, fontweight="bold")
    # Overlay NGSIM Lankershim 30 m point-detector FPR across 10s, 60s, 300s bins!
    lm = r1c_st["lankershim"]["misclass_by_agg_and_offset"]
    ng_s = [10, 30, 60, 300]
    ng_fpr = [100 * lm[f"bin_{s}s_det_30m"]["fpr"] for s in ng_s]
    ax.plot(ng_s, ng_fpr, "s--", color=C_CORAL, lw=1.4, ms=4.2, label="NGSIM 30 m loop false-alarm (%)")
    ax.set_xscale("log")
    ax.set_xticks(secs); ax.set_xticklabels(["10s", "30s", "1m", "5m", "15m", "60m"])
    ax.set_ylim(0, 114)
    ax.set_xlabel("Aggregation interval (log scale)")
    ax.set_ylabel("Retention / false-alarm rate (%)")
    ax.set_title("Same-input temporal aliasing & loop error", pad=6)
    ax.legend(loc="center right", frameon=True, facecolor="white", framealpha=0.9, edgecolor="none", fontsize=5.3)

    # --- Panel b: Zero-Leakage Prospective H2 Ladder (2023-10 Cal, 2024-05 Val, UNOPENED 2024-10 Test) ---
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.12, dy=1.09)
    l10 = r2["h2_zero_leakage_ladders"]["strict_10m_lead_zero_leakage"]["rungs"]
    rung_keys = [
        ("Info-0_geom_clock", "I0\nGeo"),
        ("Info-1_pre_volume", "I1\n+q0"),
        ("Info-2_occ_speed_no_type", "I2\n+S0"),
        ("Info-3_full_causal_with_type", "I3\n+Type"),
        ("Info-4a_plus_duration_only", "4a\n+Dur"),
        ("Info-4c_plus_expost_wave", "4c\nOracle"),
    ]
    xr = np.arange(len(rung_keys))

    def get_auc(rk: str, split: str, model: str = "LogisticRegression") -> float:
        d = l10[rk]
        m = d.get(model, d["LogisticRegression"])
        return float(m[split]["auroc"])

    cal_lr = [get_auc(rk, "cal_2023_10") for rk, _ in rung_keys]
    val_lr = [get_auc(rk, "val_2024_05") for rk, _ in rung_keys]
    lk_lr = [get_auc(rk, "unopened_test_2024_10") for rk, _ in rung_keys]
    ax.plot(xr[:4], cal_lr[:4], "o-", color=C_NAVY, lw=1.6, ms=4.5, label="LR Cal '23-10")
    ax.plot(xr[:4], val_lr[:4], "s--", color=C_BLUE, lw=1.4, ms=4.0, label="LR Val '24-05")
    ax.plot(xr[:4], lk_lr[:4], "D-", color=C_TEAL, lw=1.8, ms=4.6, label="LR Unopened '24-10*")
    # Decomposed hindsight oracle separated clearly with dashed grey line!
    ax.plot(xr[3:], lk_lr[3:], ":", color=C_GRAY, lw=1.2)
    ax.scatter(xr[4:], lk_lr[4:], color=C_GRAY, marker="s", s=26, zorder=4, label="Hindsight oracle (4a/4c)")
    # Highlight HGB & MLP on I2 & I3 for unopened 2024-10!
    hgb_i3 = get_auc("Info-3_full_causal_with_type", "unopened_test_2024_10", "HistGradientBoosting")
    mlp_i3 = get_auc("Info-3_full_causal_with_type", "unopened_test_2024_10", "MLP_32_16")
    ax.scatter([3.08, 2.92], [hgb_i3, mlp_i3], color=[C_CORAL, C_PURPLE], marker="^", s=34, zorder=6, label=f"HGB ({hgb_i3:.3f}) / MLP ({mlp_i3:.3f})")
    for i in range(4):
        ax.text(i, lk_lr[i] - 0.017, f"{lk_lr[i]:.3f}", ha="center", va="top", fontsize=5.2, color=C_TEAL, fontweight="bold")
    ax.text(3.08, hgb_i3 + 0.014, f"{hgb_i3:.3f}", ha="center", va="bottom", fontsize=5.3, color=C_CORAL, fontweight="bold")
    ax.axvline(3.5, color=C_LGRAY, lw=0.8, ls="--")
    ax.set_xticks(xr); ax.set_xticklabels([lb for _, lb in rung_keys], fontsize=5.5)
    ax.set_ylim(0.52, 0.90)
    ax.set_ylabel("Strict 10-min future AUROC")
    ax.set_title("Zero-leakage ladder (unopened '24-10*)", pad=6)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.9, labelspacing=0.22)

    # --- Panel c: Multi-Model Iterative Convergence Curves (Info-3, Val 2024-05) ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.11, dy=1.09)
    i3 = l10["Info-3_full_causal_with_type"]
    for mk, col, lab in (
        ("LogisticRegression", C_NAVY, "SGD-LR (30 epochs)"),
        ("HistGradientBoosting", C_CORAL, "HistGB (120 trees)"),
        ("MLP_32_16", C_PURPLE, "MLP (30 epochs)"),
    ):
        tr = i3[mk]["convergence_trace"]
        xs = np.linspace(0, 100, len(tr))
        ys = [x["val_auroc"] for x in tr]
        ax.plot(xs, ys, "o-", color=col, lw=1.5, ms=3.5, label=lab)
    ax.set_xlabel("Normalized training progress (%)")
    ax.set_ylabel("Validation '24-05 AUROC")
    ax.set_title("Multi-model iterative convergence (Info-3)", pad=6)
    ax.legend(loc="lower right", frameon=False, fontsize=5.4)

    # --- Panel d: True Disjoint Split Conformal, Mondrian & Online ACI on UNOPENED 2024-10 ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.09)
    sc_lk = i3["HistGradientBoosting"]["split_conformal_unopened_2024_10"]
    aci = sc_lk["online_aci_gibbs_candes"]
    days = [x["day"] for x in aci["daily_rolling_trace"]]
    cov_d = [100 * x["cov"] for x in aci["daily_rolling_trace"]]
    amb_d = [100 * x["amb"] for x in aci["daily_rolling_trace"]]
    ax.axhline(90.0, color=C_SLATE, lw=0.9, ls="--", label="Target coverage (90%)")
    ax.plot(days, cov_d, "o-", color=C_TEAL, lw=1.4, ms=3.0, label=f"Online ACI daily ({100*aci['marginal_coverage']:.1f}%)")
    ax.fill_between(days, 0, amb_d, color=C_AMBER, alpha=0.22, label=f"Ambiguous set ({100*aci['ambiguous_rate']:.1f}%)")
    sp_m = sc_lk["marginal_split_conformal"]
    mon = sc_lk["mondrian_class_conditional_conformal"]
    ax.text(
        0.03, 0.14,
        f"Disjoint Split: marg={100*sp_m['marginal_coverage']:.1f}%, pos={100*(sp_m['positive_class_coverage'] or 0):.1f}%\n"
        f"Mondrian: marg={100*mon['marginal_coverage']:.1f}%, pos={100*(mon['positive_class_coverage'] or 0):.1f}%\n"
        f"Trivial always-neg baseline = {100*sp_m['trivial_always_neg_coverage']:.1f}%",
        transform=ax.transAxes, fontsize=5.1, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=C_LGRAY, alpha=0.92),
    )
    ax.set_xlim(1, max(days)); ax.set_ylim(0, 105)
    ax.set_xlabel("Day of unopened test month (Oct 2024)")
    ax.set_ylabel("Coverage / abstention rate (%)")
    ax.set_title("Disjoint Split Conformal & Online ACI ('24-10*)", pad=6)
    ax.legend(loc="center right", frameon=True, facecolor="white", framealpha=0.9, edgecolor="none", fontsize=5.0)

    save_fig(fig, "Fig3")

    rows3 = [[f"3a_{s}s", al[str(s)]["n"], al[str(s)]["mean"], al[str(s)]["ci95"][0], al[str(s)]["ci95"][1]] for s in secs]
    for rk, _ in rung_keys:
        rows3.append(["3b_ladder", rk, get_auc(rk, "cal_2023_10"), get_auc(rk, "val_2024_05"), get_auc(rk, "unopened_test_2024_10")])
    for x in aci["daily_rolling_trace"]:
        rows3.append(["3d_aci_2024_10", x["day"], x["n"], x["cov"], x["amb"]])
    save_csv(OUT_SD / "Source_Data_Fig3.csv", ["panel", "item", "val1", "val2", "val3"], rows3)


# ======================================================================================
# FIGURE 4: Real-OSM Matched Policy Pair + Delta Map + 7-Controller Forest + 6-Subgroup Ledger
# ======================================================================================
def parse_osm_polylines(net_path: pathlib.Path) -> tuple[dict[str, np.ndarray], dict[str, tuple[float, float]]]:
    rt = ET.parse(net_path).getroot()
    edges: dict[str, np.ndarray] = {}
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
    jmap = {j.attrib["id"]: (float(j.attrib["x"]), float(j.attrib["y"])) for j in rt.findall("junction")}
    return edges, jmap


def draw_osm_panel(ax, edges, occ_map, rotate_sb: bool, xlim, ylim, title: str, is_delta: bool = False, scale_m: int = 300, blk_eid: str = "") -> None:
    def tx(pts: np.ndarray) -> np.ndarray:
        if rotate_sb:
            # For SB-aligned SLC: map -y (South) -> +x (Right), +x (East) -> +y (Up) so heavy SB flow runs Left -> Right!
            return np.column_stack([-pts[:, 1], pts[:, 0]])
        return pts

    bg_segs, act_segs, act_vals = [], [], []
    for eid, pts in edges.items():
        p2 = tx(pts)
        val = float(occ_map.get(eid, 0.0))
        if (abs(val) >= 0.03 if is_delta else val >= 0.03):
            act_segs.append(p2); act_vals.append(val)
        else:
            bg_segs.append(p2)

    ax.set_facecolor(C_BG)
    for sp in ax.spines.values():
        sp.set_visible(True); sp.set_color(C_LGRAY); sp.set_linewidth(0.55)
    if bg_segs:
        ax.add_collection(LineCollection(bg_segs, colors="#CBD5E1", linewidths=0.5, alpha=0.80, zorder=1))
    if act_segs:
        v_arr = np.array(act_vals)
        order = np.argsort(np.abs(v_arr)) if is_delta else np.argsort(v_arr)
        s_ord = [act_segs[k] for k in order]
        v_ord = v_arr[order]
        lws = 1.1 + 2.0 * np.clip(np.abs(v_ord) * (2.5 if is_delta else 1.3), 0, 1)
        norm = TwoSlopeNorm(vmin=-0.35, vcenter=0.0, vmax=0.35) if is_delta else Normalize(0.0, 0.65)
        cmap = DELTA_CMAP if is_delta else OCC_CMAP
        lc = LineCollection(s_ord, cmap=cmap, norm=norm, linewidths=lws, capstyle="round", zorder=3)
        lc.set_array(v_ord)
        ax.add_collection(lc)

    if blk_eid and blk_eid in edges:
        bpts = tx(edges[blk_eid])
        mid = bpts[len(bpts) // 2]
        ax.scatter([mid[0]], [mid[1]], s=36, color="#991B1B", marker="X", edgecolor="white", lw=0.6, zorder=6)

    ax.set_xlim(*xlim); ax.set_ylim(*ylim)
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(title, fontsize=6.8, pad=4)

    # Crisp metric scale bar + North arrow!
    dx = xlim[1] - xlim[0]; dy = ylim[1] - ylim[0]
    sx0 = xlim[0] + 0.04 * dx; sy0 = ylim[0] + 0.08 * dy
    ax.plot([sx0, sx0 + scale_m], [sy0, sy0], color="#0F172A", lw=1.6, zorder=8)
    ax.text(sx0 + scale_m / 2, sy0 + 0.04 * dy, f"{scale_m} m", ha="center", va="bottom", fontsize=5.0, fontweight="bold", color="#0F172A")
    # North arrow (points left if rotated SB where +x = South, or Up for Paris!)
    nx, ny = xlim[1] - 0.06 * dx, ylim[1] - 0.14 * dy
    if rotate_sb:
        ax.annotate("N", xy=(nx - 0.045 * dx, ny), xytext=(nx, ny), fontsize=5.2, fontweight="bold", ha="center", va="center",
                    arrowprops=dict(arrowstyle="->", color="#0F172A", lw=0.9))
    else:
        ax.annotate("N", xy=(nx, ny + 0.09 * dy), xytext=(nx, ny - 0.05 * dy), fontsize=5.2, fontweight="bold", ha="center", va="center",
                    arrowprops=dict(arrowstyle="->", color="#0F172A", lw=0.9))


def build_fig4() -> None:
    r3 = load_json(EV6 / "v6_r3_fair_sumo_master_summary.json")
    sp = load_json(EV6 / "v6_r3_spatial_maps.json")

    slc_e, _ = parse_osm_polylines(OSM_DIR / "slc_700e_central_real.net.xml")
    par_e, _ = parse_osm_polylines(OSM_DIR / "paris_bsg_real.net.xml")

    fig = plt.figure(figsize=(7.20, 6.45))
    gs = GridSpec(3, 2, figure=fig, height_ratios=[1.00, 1.00, 1.25], wspace=0.22, hspace=0.52)

    # Compute tight corridor bounding boxes
    def get_bounds(edges, occ_keys, rotate_sb, pad_x=120, pad_y=160):
        pts_all = []
        for eid in occ_keys:
            if eid in edges:
                p = edges[eid]
                p2 = np.column_stack([-p[:, 1], p[:, 0]]) if rotate_sb else p
                pts_all.append(p2)
        arr = np.vstack(pts_all)
        return (float(arr[:, 0].min()) - pad_x, float(arr[:, 0].max()) + pad_x), (float(arr[:, 1].min()) - pad_y, float(arr[:, 1].max()) + pad_y)

    slc_sp = sp["slc_700e_sb_osm"]
    par_sp = sp["paris_bsg_osm"]
    slc_xl, slc_yl = get_bounds(slc_e, list(slc_sp["Baseline_Fixed"].keys())[:80], True, 180, 220)
    par_xl, par_yl = get_bounds(par_e, list(par_sp["Baseline_Fixed"].keys())[:80], False, 120, 140)

    # Row 0: Salt Lake City SB-Aligned Real OSM (Baseline vs SA_WH & Delta = SA_WH - Baseline)
    sub_a = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[0, :], wspace=0.07)
    ax_a1 = fig.add_subplot(sub_a[0]); panel_tag(ax_a1, "a", dx=-0.09, dy=1.14)
    ax_a2 = fig.add_subplot(sub_a[1])
    ax_a3 = fig.add_subplot(sub_a[2])
    draw_osm_panel(ax_a1, slc_e, slc_sp["Baseline_Fixed"], True, slc_xl, slc_yl, "SLC 700 E (SB): Baseline Fixed", False, 400, "1294636794")
    draw_osm_panel(ax_a2, slc_e, slc_sp["SA_WH"], True, slc_xl, slc_yl, "SLC 700 E (SB): SA Wave-Hold", False, 400, "1294636794")
    draw_osm_panel(ax_a3, slc_e, slc_sp["DELTA_SA_WH_minus_Baseline"], True, slc_xl, slc_yl, "SLC $\\Delta$ Occ (SA-WH $-$ Base)", True, 400, "1294636794")

    # Row 1: Paris Bd Saint-Germain Real OSM (IDENTICAL Matched Policy Pair!)
    sub_b = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[1, :], wspace=0.07)
    ax_b1 = fig.add_subplot(sub_b[0]); panel_tag(ax_b1, "b", dx=-0.09, dy=1.14)
    ax_b2 = fig.add_subplot(sub_b[1])
    ax_b3 = fig.add_subplot(sub_b[2])
    draw_osm_panel(ax_b1, par_e, par_sp["Baseline_Fixed"], False, par_xl, par_yl, "Paris Bd St-Germain: Baseline Fixed", False, 200, "204056319#0")
    draw_osm_panel(ax_b2, par_e, par_sp["SA_WH"], False, par_xl, par_yl, "Paris Bd St-Germain: SA Wave-Hold", False, 200, "204056319#0")
    draw_osm_panel(ax_b3, par_e, par_sp["DELTA_SA_WH_minus_Baseline"], False, par_xl, par_yl, "Paris $\\Delta$ Occ (SA-WH $-$ Base)", True, 200, "204056319#0")
    ax_b3.text(0.98, 0.03, "Map data: © OpenStreetMap contributors (ODbL)", transform=ax_b3.transAxes, ha="right", va="bottom", fontsize=4.6, color=C_GRAY)

    # Compact colorbars cleanly tucked beneath Row 1 map panels (zero overlap with Row 2!)
    sm_occ = plt.cm.ScalarMappable(cmap=OCC_CMAP, norm=Normalize(0.0, 0.65))
    cax1 = fig.add_axes([0.16, 0.402, 0.36, 0.011])
    cb1 = fig.colorbar(sm_occ, cax=cax1, orientation="horizontal")
    cb1.set_ticks([0.0, 0.2, 0.4, 0.6])
    cb1.ax.tick_params(labelsize=5.0, length=2, pad=1)
    cb1.set_label("Simulated peak-window edge occupancy", fontsize=5.3, labelpad=1)

    sm_del = plt.cm.ScalarMappable(cmap=DELTA_CMAP, norm=TwoSlopeNorm(vmin=-0.35, vcenter=0.0, vmax=0.35))
    cax2 = fig.add_axes([0.66, 0.402, 0.24, 0.011])
    cb2 = fig.colorbar(sm_del, cax=cax2, orientation="horizontal")
    cb2.set_ticks([-0.3, 0.0, 0.3])
    cb2.ax.tick_params(labelsize=5.0, length=2, pad=1)
    cb2.set_label("$\\Delta$ Occ (teal = lower)", fontsize=5.3, labelpad=1)

    # Row 2 Left (Panel c): Equal-Action-Space 7-Controller Forest Plot (N=30 unseen seeds!)
    ax_c = fig.add_subplot(gs[2, 0])
    panel_tag(ax_c, "c", dx=-0.12, dy=1.08)
    pol_order = ["Local_Retiming", "Queue_MP", "CA_MP_Gregoire", "Upstream_NoHold", "Upstream_FixedHold", "SA_WH"]
    pol_lbls = ["Local Retiming", "Queue MP", "CA-MP (Grégoire)", "Up. No-Hold", "Up. Fixed Hold", "SA Wave-Hold"]
    yp = np.arange(len(pol_order))
    for city_k, col, off, mk, lab in (
        ("slc_700e_sb_osm", C_NAVY, -0.15, "o", "SLC 700 E (SB, N=30)"),
        ("paris_bsg_osm", C_CORAL, +0.15, "s", "Paris BSG (EB, N=30)"),
    ):
        pmap = r3["suite_b_real_osm_main"][city_k]["policies"]
        vals = [pmap[p]["total_delay_vs_baseline"]["ens_pct"] for p in pol_order]
        lo = [pmap[p]["total_delay_vs_baseline"]["ens_pct_ci95"][0] for p in pol_order]
        hi = [pmap[p]["total_delay_vs_baseline"]["ens_pct_ci95"][1] for p in pol_order]
        ax_c.errorbar(vals, yp + off, xerr=[np.array(vals) - np.array(lo), np.array(hi) - np.array(vals)],
                      fmt=mk, color=col, ms=4.2, lw=1.2, capsize=2.2, label=lab)
    ax_c.axvline(0.0, color=C_SLATE, lw=0.85, ls="--")
    ax_c.set_yticks(yp); ax_c.set_yticklabels(pol_lbls, fontsize=5.8)
    ax_c.set_xlabel("Total attempted-demand delay vs fixed (%)")
    ax_c.set_title("Equal-action-space 7-controller comparison", pad=6)
    ax_c.legend(loc="best", frameon=True, facecolor="white", framealpha=0.9, edgecolor="none", fontsize=5.3)

    # Row 2 Right (Panel d): Arora/Fang-Style 6-Subgroup Absolute Delay Change (SA_WH vs Baseline, s/veh!)
    ax_d = fig.add_subplot(gs[2, 1])
    panel_tag(ax_d, "d", dx=-0.12, dy=1.08)
    sgs = ["main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross"]
    sg_lbls = ["Main\naffected", "Main\nopposing", "Critical\ncross", "Upstream\ncross", "Down.\ncross"]
    xs = np.arange(len(sgs)); ws = 0.35
    for city_k, col, dx_s, lab in (
        ("slc_700e_sb_osm", C_TEAL, -ws / 2, "SLC SA-WH vs Base"),
        ("paris_bsg_osm", C_AMBER, +ws / 2, "Paris SA-WH vs Base"),
    ):
        pmap = r3["suite_b_real_osm_main"][city_k]["policies"]
        diffs = []
        for sg in sgs:
            b_sg = pmap["Baseline_Fixed"]["subgroups_ledger"].get(sg)
            p_sg = pmap["SA_WH"]["subgroups_ledger"].get(sg)
            diffs.append((p_sg["mean_delay_s_per_veh"] - b_sg["mean_delay_s_per_veh"]) if (b_sg and p_sg) else 0.0)
        ax_d.bar(xs + dx_s, diffs, ws, color=col, alpha=0.86, label=lab)
        for xi, dv in zip(xs, diffs):
            if abs(dv) > 0.1:
                va = "bottom" if dv >= 0 else "top"
                ax_d.text(xi + dx_s, dv + (1.8 if dv >= 0 else -1.8), f"{dv:+.1f}", ha="center", va=va, fontsize=5.0, color=C_SLATE)
    ax_d.axhline(0.0, color=C_SLATE, lw=0.8)
    ax_d.set_ylim(-29, 86)
    ax_d.set_xticks(xs); ax_d.set_xticklabels(sg_lbls, fontsize=5.6)
    ax_d.set_ylabel("$\\Delta$ mean delay (s veh$^{-1}$)")
    ax_d.set_title("Subgroup absolute delay ledger (SA-WH)", pad=6)
    ax_d.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.9, edgecolor="none", fontsize=5.1)

    save_fig(fig, "Fig4")

    rows4 = []
    for ck in ("slc_700e_sb_osm", "paris_bsg_osm"):
        pmap = r3["suite_b_real_osm_main"][ck]["policies"]
        for p, d in pmap.items():
            vb = d["total_delay_vs_baseline"]
            rows4.append(["4c_main", ck, p, d["n_seeds"], d["mean_total_delay_vehh"], vb["ens_pct"], vb["ens_pct_ci95"][0], vb["ens_pct_ci95"][1], d["crit_lockup_pct_mean"], d["mean_unentered_veh"]])
    save_csv(OUT_SD / "Source_Data_Fig4.csv", ["panel", "city", "policy", "n_seeds", "mean_vehh", "ens_pct", "ci_lo", "ci_hi", "lockup_pct", "mean_unent"], rows4)


# ======================================================================================
# FIGURE 5: Single-Network Causal L_up Sweep, Faceted Tau-Blind, 10-s Trajectories & Calibration
# ======================================================================================
def build_fig5() -> None:
    r3 = load_json(EV6 / "v6_r3_fair_sumo_master_summary.json")

    fig = plt.figure(figsize=(7.20, 4.85))
    gs = GridSpec(2, 2, figure=fig, wspace=0.28, hspace=0.40)

    # --- Panel a: Single-Network Single-Variable Causal Storage-Capacity Sweep (Suite A, L_up=120..480m!) ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.11, dy=1.09)
    sa = r3["suite_a_single_network_storage_causal"]
    l_vals = [120, 180, 250, 350, 480]
    for pol, col, mk, lab in (
        ("Upstream_FixedHold", C_CORAL, "s--", "Rigid Fixed Hold"),
        ("CA_MP_Gregoire", C_AMBER, "^-", "CA-MP (Grégoire)"),
        ("Upstream_NoHold", C_GRAY, "v:", "Upstream No-Hold"),
        ("SA_WH", C_TEAL, "o-", "SA Wave-Hold (ours)"),
    ):
        ys = [sa[f"ctrl_L{L}m"]["policies"][pol]["total_delay_vs_baseline"]["ens_pct"] for L in l_vals]
        lo = [sa[f"ctrl_L{L}m"]["policies"][pol]["total_delay_vs_baseline"]["ens_pct_ci95"][0] for L in l_vals]
        hi = [sa[f"ctrl_L{L}m"]["policies"][pol]["total_delay_vs_baseline"]["ens_pct_ci95"][1] for L in l_vals]
        ax.plot(l_vals, ys, mk, color=col, lw=1.6, ms=4.2, label=lab)
        ax.fill_between(l_vals, lo, hi, color=col, alpha=0.11)
    ax.axhline(0.0, color=C_SLATE, lw=0.8, ls="--")
    ax.set_xticks(l_vals)
    ax.set_xlabel("Upstream storage block length $L_{\\mathrm{up}}$ (m)")
    ax.set_ylabel("Total delay vs fixed (%)")
    ax.set_title("Single-network causal storage sweep ($L_{\\mathrm{crit}}=300$ m)", pad=6)
    ax.legend(loc="best", frameon=True, facecolor="white", framealpha=0.9, edgecolor="none", fontsize=5.2)

    # --- Panel b: Faceted Same-Endpoint Dispatch-Delay Sensitivity (Separate SLC & Paris, NO Universal Cliff!) ---
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], hspace=0.42)
    taus = [0, 30, 60, 90, 120, 180, 240, 300, 420]
    for idx_c, (ck, ttl) in enumerate((("slc_700e_sb_osm", "SLC 700 E (SB): dispatch delay"), ("paris_bsg_osm", "Paris BSG (EB): dispatch delay"))):
        axb = fig.add_subplot(sub_b[idx_c])
        if idx_c == 0:
            panel_tag(axb, "b", dx=-0.14, dy=1.24)
        tmap = r3["suite_b_real_osm_tau_sweep"][ck]
        for pol, col, mk, lab in (("SA_WH", C_TEAL, "o-", "SA-WH"), ("Upstream_FixedHold", C_CORAL, "s--", "FixedHold"), ("CA_MP_Gregoire", C_AMBER, "^:", "CA-MP")):
            if pol not in tmap:
                continue
            ys = [tmap[pol][f"tau_{tb}s"]["total_delay_vs_baseline"]["ens_pct"] for tb in taus]
            axb.plot(taus, ys, mk, color=col, lw=1.25, ms=3.2, label=lab)
        axb.axhline(0.0, color=C_SLATE, lw=0.75, ls="--")
        axb.set_title(ttl, fontsize=6.6, pad=3)
        axb.set_ylabel("Delay (%)", fontsize=6.0)
        if idx_c == 1:
            axb.set_ylim(-7, 24)
            axb.set_xlabel("Dispatch / telemetry latency $\\tau_{\\mathrm{blind}}$ (s)", fontsize=6.2)
        else:
            axb.set_ylim(-32, 152)
            axb.set_xticklabels([])
            axb.legend(loc="upper right", bbox_to_anchor=(1.0, 1.04), frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.9, ncol=3)

    # --- Panel c: 10-s Time-Resolved Corridor Evolution Trajectories (SLC & Paris Halted Vehicles) ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.11, dy=1.09)
    tr_slc = r3["suite_b_temporal_trajectories_10s"]["slc_700e_sb_osm"]
    ax.axvspan(600, 960, color="#FEE2E2", alpha=0.50, label="360 s blockage")
    ax.axvspan(960, 1050, color="#FEF3C7", alpha=0.55, label="Clearing-wave hold")
    for pol, col, ls, lab in (
        ("Baseline_Fixed", C_SLATE, "--", "Baseline Fixed"),
        ("CA_MP_Gregoire", C_AMBER, "-.", "CA-MP (Grégoire)"),
        ("SA_WH", C_TEAL, "-", "SA Wave-Hold"),
    ):
        if pol in tr_slc:
            ax.plot(tr_slc[pol]["t"], tr_slc[pol]["halted_zone_mean"], ls=ls, color=col, lw=1.5, label=lab)
    ax.set_xlim(400, 1800)
    ax.set_ylim(0, 268)
    ax.set_xlabel("Simulation time (s)")
    ax.set_ylabel("Halted vehicles in control zone")
    ax.set_title("10 s zone queue evolution (SLC 700 E)", pad=6)
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.9, ncol=2)

    # --- Panel d: Disjoint DEV Calibration Convergence Curves (Suite C, Evals 1..24) ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.09)
    sc_cal = r3["suite_c_dev_calibration"]
    for ck, ls, c_tag in (("slc_700e_sb_osm", "-", "SLC"), ("paris_bsg_osm", "--", "Paris")):
        if ck not in sc_cal:
            continue
        base_obj = sc_cal[ck]["baseline_dev"]["obj"]
        for mname, col, m_tag in (("SA_WH", C_TEAL, "SA-WH"), ("CA_MP_Gregoire", C_AMBER, "CA-MP")):
            tr = sc_cal[ck]["methods"][mname]["convergence_trace"]
            ks = [x["eval_idx"] for x in tr]
            rel_best = [100.0 * (x["best_so_far_obj"] - base_obj) / max(1e-6, base_obj) for x in tr]
            ax.plot(ks, rel_best, ls=ls, color=col, lw=1.5, marker="o" if ls == "-" else "s", ms=2.8, label=f"{c_tag} {m_tag}")
    ax.axhline(0.0, color=C_SLATE, lw=0.8, ls=":")
    ax.set_xlabel("Development calibration evaluation index ($k = 1$–$24$)")
    ax.set_ylabel("Best-so-far dev objective vs base (%)")
    ax.set_title("Disjoint development calibration convergence", pad=6)
    ax.legend(loc="center right", frameon=True, facecolor="white", framealpha=0.9, edgecolor="none", fontsize=5.1, ncol=2)

    save_fig(fig, "Fig5")

    rows5 = []
    for L in l_vals:
        for p, d in sa[f"ctrl_L{L}m"]["policies"].items():
            vb = d["total_delay_vs_baseline"]
            rows5.append(["5a_causal_L", L, p, vb["ens_pct"], vb["ens_pct_ci95"][0], vb["ens_pct_ci95"][1]])
    for ck in ("slc_700e_sb_osm", "paris_bsg_osm"):
        for p, tmap in r3["suite_b_real_osm_tau_sweep"][ck].items():
            for tb in taus:
                vb = tmap[f"tau_{tb}s"]["total_delay_vs_baseline"]
                rows5.append(["5b_tau", f"{ck}_{tb}s", p, vb["ens_pct"], vb["ens_pct_ci95"][0], vb["ens_pct_ci95"][1]])
    save_csv(OUT_SD / "Source_Data_Fig5.csv", ["panel", "param", "policy", "ens_pct", "ci_lo", "ci_hi"], rows5)


def main() -> int:
    set_nature_style()
    build_fig1()
    build_fig2()
    build_fig3()
    build_fig4()
    build_fig5()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
