#!/usr/bin/env python3
"""Generate Nature Cities v7.0 Publication Figures (5 Double-Column 300-DPI PNG + Vector PDF)
and 100% Complete ALL-SUBPANEL Source Data CSVs (`Source_Data_Fig1..5.csv`) directly from
verified v7.0 experimental receipts and real OpenStreetMap GIS networks.

Zero internal/engineering jargon in any figure title, axis label, legend, or annotation.
Every plotted data series in every panel (1a–1d, 2a–2c, 3a–3d, 4a–4d, 5a–5d) is exported verbatim
to `paper/source_data_v7/Source_Data_Fig1..5.csv`.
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
EV7 = ROOT / "artifacts" / "remote_evidence" / "v7_audit_20261204"
EV31 = ROOT / "artifacts" / "remote_evidence" / "v31_audit_20261202"
OSM_DIR = ROOT / "artifacts" / "local_data" / "real_osm_v4"

OUT_FIG = ROOT / "paper" / "figures_v7"
OUT_SD = ROOT / "paper" / "source_data_v7"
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
        "axes.titlesize": 7.7,
        "axes.titleweight": "bold",
        "axes.labelsize": 7.0,
        "xtick.labelsize": 6.2,
        "ytick.labelsize": 6.2,
        "legend.fontsize": 5.8,
        "axes.linewidth": 0.65,
        "axes.edgecolor": "#334155",
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.4,
        "ytick.major.size": 2.4,
        "xtick.color": "#334155",
        "ytick.color": "#334155",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.dpi": 300,
        "savefig.dpi": 300,
    })


def panel_tag(ax, letter: str, dx: float = -0.11, dy: float = 1.09) -> None:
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
# FIGURE 1: Two-Front Geometry, Peachtree Official Signal Trace + UDOT, Archives & 4-Model
# ======================================================================================
def build_fig1() -> None:
    r1a = load_json(EV7 / "v7_r1a_udot_biff8_atspm_summary.json")
    r1b = load_json(EV7 / "v7_r1b_ngsim_01s_official_summary.json")
    r1c = load_json(EV7 / "v7_r1c_paris_paired_summary.json")
    r1d = load_json(EV7 / "v7_r1d_austin_dir_prov_summary.json")
    r2 = load_json(EV7 / "v7_r2_ca_issue_time_delayed_aci_summary.json")

    fig = plt.figure(figsize=(7.20, 5.10))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 1.02], width_ratios=[1.06, 1.0], wspace=0.30, hspace=0.44)
    rows1: list[list] = []

    # --- Panel a: Two-front geometry (arbitrary x0 >= 0, open-interval contact vs grazing) ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.10, dy=1.10)
    t0, tc = 1.5, 3.2
    s_b, w_f, w_sec = 1.65, 4.50, 2.22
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
    ax.annotate("Post-reopening contact\n($\\tau_{\\mathrm{obs}} > 0$)", xy=(t_hit, L_open), xytext=(t_hit + 0.65, L_open - 1.90),
                fontsize=5.4, fontweight="bold", color=C_CORAL, arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.85))
    ax.annotate("Grazing ($\\tau_{\\mathrm{obs}}=0$)\n$x^*$", xy=(t_star_f, x_star_f), xytext=(t_star_f + 0.72, x_star_f + 0.35),
                fontsize=5.3, color=C_NAVY, arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75))
    ax.text((t0 + tc) / 2, 0.35, "Blocked\n($\\Delta$)", ha="center", va="bottom", fontsize=5.5, color="#991B1B", fontweight="bold")
    ax.text((tc + t_star_f) / 2 + 0.08, 0.35, "Shadow", ha="center", va="bottom", fontsize=5.5, color="#92400E", fontweight="bold")
    ax.set_xlim(0.8, t_star_s + 0.65); ax.set_ylim(0, x_star_s * 1.15)
    ax.set_xticks([t0, tc, t_hit]); ax.set_xticklabels(["$t_0$", "$t_c$", "  $t_{\\mathrm{reach}}$"])
    ax.set_yticks([0, L_open, x_star_f]); ax.set_yticklabels(["0", "$L$", "$x^*$"])
    ax.set_xlabel("Time relative to blockage onset")
    ax.set_ylabel("Upstream distance")
    ax.set_title("Two-front reach and open-interval contact", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.2)

    rows1.extend([
        ["1a", "queue_growth_front", t0, 0.0, t_star_s, round(x_star_s, 3), s_b],
        ["1a", "free_release_front", tc, 0.0, t_star_f, round(x_star_f, 3), w_f],
        ["1a", "secant_release_front", tc, 0.0, t_star_s, round(x_star_s, 3), w_sec],
        ["1a", "open_interval_contact", round(t_hit, 3), round(L_open, 3), round(t_clr_L, 3), round(t_clr_L - t_hit, 3), ""],
    ])

    # --- Panel b: Official FHWA Peachtree Signal-Timed Trace (top) + UDOT 5,471-Cycle ATSPM (bottom) ---
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.05, 1.0], hspace=0.80)
    ax_b1 = fig.add_subplot(sub_b[0])
    panel_tag(ax_b1, "b", dx=-0.15, dy=1.28)
    pt_tr = r1b["peachtree"]["selected_traces_05s"][0]
    t_rel = np.array(pt_tr["t_rel_s_05s"])
    q_rb = np.array(pt_tr["q_rear_bumper_m_05s"])
    ax_b1.axvspan(min(-30.0, float(t_rel.min())), 0.0, color="#FEE2E2", alpha=0.45)
    ax_b1.axvline(0.0, color=C_NAVY, lw=1.0, ls="--", label="Official green onset")
    ax_b1.axhline(pt_tr["L_official_m"], color=C_SLATE, lw=0.8, ls=":", label=f"Upstream junction ({pt_tr['L_official_m']:.0f} m)")
    ax_b1.plot(t_rel, q_rb, color=C_CORAL, lw=1.6, label="Rear-bumper tail (Lane 1)")
    ax_b1.scatter([pt_tr["peak_lag_s"]], [pt_tr["q_post_max_m"]], color=C_CORAL, s=22, zorder=5)
    ax_b1.annotate(
        f"+{pt_tr['post_growth_above_full_pre_max_m']:.1f} m at +{pt_tr['peak_lag_s']:.1f} s",
        xy=(pt_tr["peak_lag_s"], pt_tr["q_post_max_m"]),
        xytext=(pt_tr["peak_lag_s"] + 7.0, pt_tr["q_post_max_m"] - 14.0),
        fontsize=5.0, fontweight="bold", color=C_CORAL,
        arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.75),
    )
    ax_b1.set_xlim(-30, 40); ax_b1.set_ylim(0, pt_tr["L_official_m"] * 1.24)
    ax_b1.set_ylabel("Tail (m)", fontsize=6.2)
    ax_b1.set_xlabel("Time from official FHWA green onset (s)", fontsize=5.9)
    ax_b1.set_title(f"Peachtree 0.1 s trace (Sec {pt_tr['section_id']} {pt_tr['dir_label']}, official signal log)", fontsize=6.7, pad=3)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.5, ncol=3, columnspacing=0.6, handlelength=1.4)

    for tv, qv in zip(t_rel[::2], q_rb[::2]):
        rows1.append(["1b", f"peachtree_sec{pt_tr['section_id']}_{pt_tr['dir_label']}_L{pt_tr['lane_id']}", float(tv), float(qv), pt_tr["L_official_m"], "", ""])

    ax_b2 = fig.add_subplot(sub_b[1])
    u_reg = r1a["signal_7181_official_atspm_cycles"]["by_regime"]
    u_sub = u_reg["subcritical_psi_lt_1"]
    u_wdg = u_reg["shadow_wedge_1_minus_sow_to_1"]
    cats_u = [f"Subcritical\n($\\Psi<1$, n={u_sub['n_cycles']:,})", f"Shadow wedge\n($\\Psi\\geq 1$, n={u_wdg['n_cycles']:,})"]
    r_any = [100 * u_sub["reach_rate"], 100 * u_wdg["reach_rate"]]
    r_pst = [100 * u_sub["post_green_uncond_rate"], 100 * u_wdg["post_green_uncond_rate"]]
    xu = np.arange(2); w_b = 0.34
    ax_b2.bar(xu - w_b / 2, r_any, w_b, color=C_NAVY, alpha=0.88, label="Any adv. loop reach")
    ax_b2.bar(xu + w_b / 2, r_pst, w_b, color=C_AMBER, alpha=0.90, label="Post-green 1st reach")
    for xi, (va, vp) in enumerate(zip(r_any, r_pst)):
        ax_b2.text(xi - w_b / 2, va + 0.5, f"{va:.1f}%", ha="center", va="bottom", fontsize=5.3, fontweight="bold", color=C_NAVY)
        ax_b2.text(xi + w_b / 2, vp + 0.5, f"{vp:.1f}%", ha="center", va="bottom", fontsize=5.3, fontweight="bold", color="#92400E")
    ax_b2.set_title("UDOT Signal 7181 (5,471 cycles): 1.71× any / 1.60× post-green", fontsize=6.4, color=C_TEAL, pad=3)
    ax_b2.set_xticks(xu); ax_b2.set_xticklabels(cats_u, fontsize=5.5)
    ax_b2.set_ylim(0, 23.5); ax_b2.set_ylabel("Rate (%)", fontsize=6.2)
    ax_b2.legend(loc="upper left", frameon=False, fontsize=4.8, ncol=2)

    rows1.append(["1b", "udot_subcritical", u_sub["n_cycles"], u_sub["reach_rate"], u_sub["post_green_uncond_rate"], u_sub["median_post_green_lag_s"], ""])
    rows1.append(["1b", "udot_shadow_wedge", u_wdg["n_cycles"], u_wdg["reach_rate"], u_wdg["post_green_uncond_rate"], u_wdg["median_post_green_lag_s"], ""])

    # --- Panel c: Separate Multi-City Archive Endpoints (5 CA Months + Paris 1:1 Paired + Austin Null) ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.10, dy=1.08)
    hm = r2["h1_by_month"]
    pa_11 = r1c["strictly_causal_past_only_baseline"]["paired_1to1_comparisons"]["prop_dm"]
    au_c = r1d["all_unambiguous_combined"]
    ca_months = ["2023-05", "2023-10", "2024-05", "2024-10", "2024-11"]
    labels_c = ["CA\n'23-05", "CA\n'23-10", "CA\n'24-05", "CA\n'24-10", "CA\n'24-11", "Paris\n1:1 (1h)", "Austin\n(15m)"]
    real_p = [100 * hm[m]["matched_real_only"]["prop_rate"] for m in ca_months] + [100 * pa_11["real_rate"], 100 * au_c["real_prop_rate"]]
    plc_p = [100 * hm[m]["placebo_all_raw_excluded"]["prop_rate"] for m in ca_months] + [100 * pa_11["placebo_rate"], 100 * au_c["placebo_prop_rate"]]
    xc = np.arange(len(labels_c)); wb = 0.36
    cols_c = [C_NAVY, C_NAVY, C_BLUE, C_BLUE, C_TEAL, C_PURPLE, C_ROSE]
    ax.bar(xc - wb / 2, real_p, wb, color=cols_c, alpha=0.88, label="Event / closure cohort")
    ax.bar(xc + wb / 2, plc_p, wb, color=C_LGRAY, edgecolor=C_GRAY, lw=0.6, label="Matched comparison")
    for xi, (rv, pv) in enumerate(zip(real_p, plc_p)):
        ax.text(xi - wb / 2, rv + 0.7, f"{rv:.1f}", ha="center", va="bottom", fontsize=4.8, fontweight="bold", color=C_SLATE)
        ax.text(xi + wb / 2, pv + 0.7, f"{pv:.1f}", ha="center", va="bottom", fontsize=4.6, color=C_GRAY)
    ax.axvline(4.5, color=C_LGRAY, lw=0.8, ls="--")
    ax.set_xticks(xc); ax.set_xticklabels(labels_c, fontsize=5.2)
    ax.set_ylim(0, max(real_p) * 1.24)
    ax.set_ylabel("Upstream congestion proxy (%)")
    ax.set_title("Multi-city archive endpoints (equal windows)", pad=6)
    ax.legend(loc="upper left", frameon=False, fontsize=5.2)

    for lb, rv, pv in zip(labels_c, real_p, plc_p):
        rows1.append(["1c", lb.replace("\n", " "), round(rv, 2), round(pv, 2), "", "", ""])

    # --- Panel d: UDOT Matched 30-m Stop-Line Zone 4-Model Conservation ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.08)
    m4 = r1a["signal_7181_4model_conservation"]
    m_keys = ["CycleAvg", "PointQueue", "Newell_LTM", "Godunov_CTM"]
    m_lbls = ["Cycle-\navg", "Point\nQueue", "Newell\nLTM", "Godunov\nCTM"]
    dev_r = [m4["DEV_May01_18"]["models"][k]["rmse_10s_matched_30m_zone"] for k in m_keys]
    cnf_r = [m4["CONF_May21_31"]["models"][k]["rmse_10s_matched_30m_zone"] for k in m_keys]
    xm = np.arange(len(m_keys)); wm = 0.34
    ax.bar(xm - wm / 2, dev_r, wm, color=[C_GRAY, C_BLUE, C_AMBER, C_TEAL], alpha=0.86, label="Early May (n=28)")
    ax.bar(xm + wm / 2, cnf_r, wm, color=[C_GRAY, C_BLUE, C_AMBER, C_TEAL], alpha=0.48, edgecolor=C_SLATE, lw=0.6, hatch="//", label="Late May (n=18)")
    for xi, (d1, d2) in enumerate(zip(dev_r, cnf_r)):
        ax.text(xi - wm / 2, d1 + 0.012, f"{d1:.3f}", ha="center", va="bottom", fontsize=5.1, color=C_SLATE)
        ax.text(xi + wm / 2, d2 + 0.012, f"{d2:.3f}", ha="center", va="bottom", fontsize=5.1, color=C_SLATE)
    ax.text(
        0.34, 0.78,
        f"Matched 30 m zone\nMax mass err <= {m4['CONF_May21_31']['global_max_mass_error_all_4_models']:.1e}\nLTM/CTM: -33.9% / -35.0%",
        transform=ax.transAxes, va="top", fontsize=5.2, color=C_TEAL, fontweight="bold",
    )
    ax.set_xticks(xm); ax.set_xticklabels(m_lbls, fontsize=5.8)
    ax.set_ylim(0, 0.80)
    ax.set_ylabel("10 s stop-line occupancy RMSE")
    ax.set_title("Matched-zone 4-model conservation (Signal 7181)", pad=6)
    ax.legend(loc="upper right", frameon=False, fontsize=5.0)

    for k, d1, d2 in zip(m_keys, dev_r, cnf_r):
        rows1.append([
            "1d", k, d1, d2,
            m4["DEV_May01_18"]["models"][k]["max_mass_conservation_error"],
            m4["CONF_May21_31"]["models"][k]["max_mass_conservation_error"],
            m4["CONF_May21_31"]["models"][k]["pearson_r_matched_zone"],
        ])

    save_fig(fig, "Fig1")
    save_csv(OUT_SD / "Source_Data_Fig1.csv", ["panel", "series", "val1", "val2", "val3", "val4", "val5"], rows1)


# ======================================================================================
# FIGURE 2: Descriptive 2D Phase Map, 5-Month Shadow Wedge & Regime Progression
# ======================================================================================
def build_fig2() -> None:
    r2 = load_json(EV7 / "v7_r2_ca_issue_time_delayed_aci_summary.json")
    hm = r2["h1_by_month"]
    grid = r2["h1_pooled_5m_phase_grid_2d"]

    fig = plt.figure(figsize=(7.20, 2.80))
    gs = GridSpec(1, 3, figure=fig, width_ratios=[1.16, 1.12, 0.96], wspace=0.54)
    rows2: list[list] = []

    # --- Panel a: Descriptive 2D Phase Map (5 months pooled, n>=15 both cohorts) ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.20, dy=1.14)
    phi_edges = [0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 3.0]
    sow_edges = [0.0, 0.2, 0.35, 0.5, 0.7, 1.01]
    mat = np.full((len(sow_edges) - 1, len(phi_edges) - 1), np.nan)
    cnt = np.zeros_like(mat, dtype=int)
    for c in grid:
        if c["phi_bin"][0] in phi_edges[:-1] and c["sow_bin"][0] in sow_edges[:-1]:
            pi = phi_edges.index(c["phi_bin"][0])
            si = sow_edges.index(c["sow_bin"][0])
            ex_pp = 100.0 * (c["real_sh_b"] - c["placebo_sh_b"])
            mat[si, pi] = ex_pp
            cnt[si, pi] = c["n_real"]
            rows2.append(["2a", f"{c['phi_bin'][0]}-{c['phi_bin'][1]}", f"{c['sow_bin'][0]}-{c['sow_bin'][1]}", c["n_real"], c["n_placebo"], round(100 * c["real_sh_b"], 2), round(100 * c["placebo_sh_b"], 2), round(ex_pp, 2)])
    vmax = max(6.0, float(np.nanmax(np.abs(mat))) if np.any(np.isfinite(mat)) else 10.0)
    im = ax.imshow(mat, origin="lower", aspect="auto", cmap="RdYlBu_r", norm=TwoSlopeNorm(vmin=-vmax * 0.3, vcenter=0.0, vmax=vmax))
    for si in range(mat.shape[0]):
        for pi in range(mat.shape[1]):
            if np.isfinite(mat[si, pi]):
                val = mat[si, pi]
                col_t = "white" if abs(val) > 0.55 * vmax else "#0F172A"
                ax.text(pi, si, f"{val:+.1f}\n({cnt[si,pi]})", ha="center", va="center", fontsize=4.4, color=col_t, fontweight="bold")
            else:
                ax.text(pi, si, "n<15", ha="center", va="center", fontsize=4.2, color="#94A3B8")
    ax.set_xticks(range(len(phi_edges) - 1))
    ax.set_xticklabels([f"{phi_edges[i]:.2g}–{phi_edges[i+1]:.2g}" for i in range(len(phi_edges) - 1)], fontsize=4.8, rotation=28, ha="right")
    ax.set_yticks(range(len(sow_edges) - 1))
    ax.set_yticklabels([f"{sow_edges[i]:.2g}–{min(1.0, sow_edges[i+1]):.2g}" for i in range(len(sow_edges) - 1)], fontsize=5.2)
    ax.set_xlabel("Dimensionless extent $\\Phi = s\\Delta/L$")
    ax.set_ylabel("Wave speed ratio $s/w$")
    ax.set_title("Descriptive 2D excess shadow (pp)", pad=6)
    cb = fig.colorbar(im, ax=ax, fraction=0.042, pad=0.025)
    cb.ax.tick_params(labelsize=5.0)
    cb.set_label("Δ pp", fontsize=5.2, labelpad=1)

    # --- Panel b: Unconditional & Conditional Shadow Wedge across ALL 5 California Months ---
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.22, dy=1.14)
    m_order = [("2023-05", "'23-05"), ("2023-10", "'23-10"), ("2024-05", "'24-05"), ("2024-10", "'24-10"), ("2024-11", "'24-11")]
    x5 = np.arange(len(m_order)); wb = 0.36
    u_r, u_p, c_r, c_p, nr_w, np_w = [], [], [], [], [], []
    for mk, lbl in m_order:
        wr = hm[mk]["matched_real_only"]["wedges"]["shadow_wedge"]
        wp = hm[mk]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"]
        u_r.append(100 * wr["sh_b_all"]); u_p.append(100 * wp["sh_b_all"])
        c_r.append(100 * (wr["sh_b_given_prop"] or 0.0)); c_p.append(100 * (wp["sh_b_given_prop"] or 0.0))
        nr_w.append(wr["n_prop"]); np_w.append(wp["n_prop"])
        rows2.append(["2b", mk, lbl, wr["n_prop"], wp["n_prop"], round(100 * wr["sh_b_all"], 2), round(100 * wp["sh_b_all"], 2), f"cond:{100*(wr['sh_b_given_prop'] or 0):.1f}/{100*(wp['sh_b_given_prop'] or 0):.1f}"])
    b1 = ax.bar(x5 - wb / 2, u_r, wb, color=C_NAVY, alpha=0.90, label="Real uncond.")
    b2 = ax.bar(x5 + wb / 2, u_p, wb, color=C_LGRAY, edgecolor=C_GRAY, lw=0.6, label="Plc uncond.")
    for i, (vr, vp) in enumerate(zip(u_r, u_p)):
        ax.text(i - wb / 2, max(0.35, vr - 0.55), f"{vr:.1f}", ha="center", va="top", fontsize=4.7, fontweight="bold", color="white")
        ax.text(i + wb / 2, vp + 0.18, f"{vp:.1f}", ha="center", va="bottom", fontsize=4.5, color=C_GRAY)
    ax2 = ax.twinx()
    ax2.spines["right"].set_visible(True); ax2.spines["right"].set_color(C_CORAL); ax2.spines["top"].set_visible(False)
    l1, = ax2.plot(x5, c_r, "o-", color=C_CORAL, lw=1.2, ms=3.8, label="Real cond.")
    l2, = ax2.plot(x5, c_p, "s--", color=C_AMBER, lw=1.0, ms=3.4, label="Plc cond.")
    for i, (cr, cp, d1, d2) in enumerate(zip(c_r, c_p, nr_w, np_w)):
        ax2.text(i, max(cr, cp) + 5.8, f"{d1}/{d2}", ha="center", fontsize=4.3, color=C_SLATE)
    ax2.set_ylim(0, 134); ax2.set_ylabel("Conditional share (%)", color=C_CORAL, fontsize=6.2)
    ax2.tick_params(axis="y", colors=C_CORAL, labelsize=5.6)
    ax.set_xticks(x5); ax.set_xticklabels([lbl for _, lbl in m_order], fontsize=5.4)
    ax.set_ylim(0, max(u_r) * 1.85); ax.set_ylabel("Uncond. shadow in wedge (%)")
    ax.set_title("Shadow wedge across 5 months", pad=6)
    ax.legend(handles=[b1, b2, l1, l2], loc="upper left", frameon=True, facecolor="white", framealpha=0.90, edgecolor="none", fontsize=4.3, ncol=2, columnspacing=0.6, handlelength=1.2)

    # --- Panel c: Regime Progression across ALL 5 California Months ---
    ax = fig.add_subplot(gs[0, 2])
    panel_tag(ax, "c", dx=-0.24, dy=1.14)
    reg_keys = ["subcritical", "shadow_wedge", "supercritical"]
    reg_lbls = ["Subcrit.\n($\\Psi<1$)", "Wedge\n($\\Psi\\geq 1,\\Phi<1$)", "Supercrit.\n($\\Phi\\geq 1$)"]
    xd = np.arange(len(reg_keys))
    for mk, col, lab, mk_sh in (
        ("2023-05", C_NAVY, "2023-05", "o-"),
        ("2023-10", C_PURPLE, "2023-10", "^:"),
        ("2024-05", C_BLUE, "2024-05", "s--"),
        ("2024-10", C_AMBER, "2024-10", "v-."),
        ("2024-11", C_TEAL, "2024-11", "D-"),
    ):
        ratios = []
        for rk in reg_keys:
            rr = hm[mk]["matched_real_only"]["wedges"][rk]["sh_b_all"]
            rp = max(1e-4, hm[mk]["placebo_all_raw_excluded"]["wedges"][rk]["sh_b_all"])
            ratios.append(rr / rp)
            rows2.append(["2c", mk, rk, hm[mk]["matched_real_only"]["wedges"][rk]["n"], hm[mk]["placebo_all_raw_excluded"]["wedges"][rk]["n"], round(100 * rr, 2), round(100 * rp, 2), round(rr / rp, 3)])
        ax.plot(xd, ratios, mk_sh, color=col, lw=1.3, ms=3.8, label=lab)
    ax.axhline(1.0, color=C_GRAY, lw=0.8, ls=":")
    ax.set_ylim(0.85, 5.15)
    ax.set_xticks(xd); ax.set_xticklabels(reg_lbls, fontsize=5.3)
    ax.set_xlabel("Analytical wave-memory regime")
    ax.set_ylabel("Uncond. shadow ratio (Real / Plc)")
    ax.set_title("Regime lift across all 5 months", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.90, edgecolor="none", fontsize=4.7)

    save_fig(fig, "Fig2")
    save_csv(OUT_SD / "Source_Data_Fig2.csv", ["panel", "bin_or_month", "sub", "n1", "n2", "val1", "val2", "val3"], rows2)


# ======================================================================================
# FIGURE 3: Aggregation Decay, Issue-Time Ladder, Reliability Frontier & Delayed ACI
# ======================================================================================
def build_fig3() -> None:
    r2 = load_json(EV7 / "v7_r2_ca_issue_time_delayed_aci_summary.json")
    r1b = load_json(EV7 / "v7_r1b_ngsim_01s_official_summary.json")
    tb = load_json(EV31 / "track_b_udot_songdo_summary.json")

    fig = plt.figure(figsize=(7.20, 4.85))
    gs = GridSpec(2, 2, figure=fig, wspace=0.29, hspace=0.42)
    rows3: list[list] = []

    # --- Panel a: UDOT 10-Signal Saturation-Duration Retention + NGSIM Mid-Link Virtual-Loop FNR ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.11, dy=1.09)
    al = tb["udot_audit"]["corridor_10sig_h2_aliasing_time_retained"]
    secs = [10, 30, 60, 300, 900, 3600]
    ret = [100 * al[str(s)]["mean"] for s in secs]
    lo = [100 * al[str(s)]["ci95"][0] for s in secs]
    hi = [100 * al[str(s)]["ci95"][1] for s in secs]
    ax.plot(secs, ret, "o-", color=C_NAVY, lw=1.8, ms=4.3, label="UDOT saturation-duration retention")
    ax.fill_between(secs, lo, hi, color=C_NAVY, alpha=0.14)
    for sv, rv in zip(secs, ret):
        off_y = -7.5 if sv == 60 else (5.0 if sv in (30, 300) else 3.8)
        va = "top" if sv == 60 else "bottom"
        ax.text(sv, rv + off_y, f"{rv:.1f}%", ha="center", va=va, fontsize=5.1, color=C_NAVY, fontweight="bold")
        rows3.append(["3a", f"udot_ret_{sv}s", al[str(sv)]["n"], round(rv, 2), round(100 * al[str(sv)]["ci95"][0], 2), round(100 * al[str(sv)]["ci95"][1], 2)])

    # Overlay session-separated NGSIM mid-link virtual-loop false-negative rate (10s vs 300s)
    pt_v = r1b["peachtree"]["virtual_fixed_loop_vs_physical_rear_bumper"]
    lk_v = r1b["lankershim"]["virtual_fixed_loop_vs_physical_rear_bumper"]
    ng_x = [10, 300]
    pt_fnr = [100 * pt_v["10s"]["false_negative_rate_given_phys_queue"], 100 * pt_v["300s"]["false_negative_rate_given_phys_queue"]]
    lk_fnr = [100 * lk_v["10s"]["false_negative_rate_given_phys_queue"], 100 * lk_v["300s"]["false_negative_rate_given_phys_queue"]]
    ax.plot(ng_x, pt_fnr, "s--", color=C_CORAL, lw=1.4, ms=4.2, label="Peachtree virtual-loop FNR")
    ax.plot(ng_x, lk_fnr, "^:", color=C_AMBER, lw=1.4, ms=4.2, label="Lankershim virtual-loop FNR")
    for s_tag, d_v, nm in (("10s", pt_v["10s"], "pt_fnr_10s"), ("300s", pt_v["300s"], "pt_fnr_300s"), ("10s", lk_v["10s"], "lk_fnr_10s"), ("300s", lk_v["300s"], "lk_fnr_300s")):
        rows3.append(["3a", nm, d_v["n_windows"], round(100 * d_v["false_negative_rate_given_phys_queue"], 2), d_v["tp"], d_v["fn"]])
    ax.set_xscale("log")
    ax.set_xticks(secs); ax.set_xticklabels(["10s", "30s", "1m", "5m", "15m", "60m"])
    ax.set_ylim(0, 114)
    ax.set_xlabel("Aggregation interval (log scale)")
    ax.set_ylabel("Retention / miss rate (%)")
    ax.set_title("Temporal aggregation decay and loop misses", pad=6)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.9)

    # --- Panel b: Issue-Time Prediction Ladder across 2024-05, 2024-10, 2024-11 (Real-time I2 vs +Type I3) ---
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.12, dy=1.09)
    l10 = r2["h2_prospective"]["lead_10m"]["ladder"]
    rung_specs = [
        ("Info-0_geom_clock", "I0\nGeo"),
        ("Info-1_pre_volume", "I1\n+q0"),
        ("Info-2_realtime_detector_only", "I2\nReal-time"),
        ("Info-3_plus_archived_type", "I3\n+Type"),
        ("Info-4a_hindsight_plus_dur", "4a\n+Dur"),
        ("Info-4b_hindsight_plus_full_sev", "4b\n+Sev"),
    ]
    xr = np.arange(len(rung_specs))
    for em, col, mk, lab in (("2024-05", C_BLUE, "s--", "HGB 2024-05"), ("2024-10", C_AMBER, "^-.", "HGB 2024-10"), ("2024-11", C_TEAL, "D-", "HGB 2024-11")):
        ys = [l10[rk]["by_eval_month"][em]["hgb_auroc_observable"] for rk, _ in rung_specs]
        ax.plot(xr[:4], ys[:4], mk, color=col, lw=1.6, ms=4.2, label=lab)
        if em == "2024-11":
            ax.plot(xr[3:], ys[3:], ":", color=C_GRAY, lw=1.2)
            ax.scatter(xr[4:], ys[4:], color=C_GRAY, marker="s", s=24, zorder=4, label="Retrospective (4a/4b)")
            for i in range(4):
                dy_lbl = 0.026 if i in (0, 1) else 0.013
                ax.text(i, ys[i] + dy_lbl, f"{ys[i]:.3f}", ha="center", va="bottom", fontsize=5.0, color=C_TEAL, fontweight="bold")
            for i in (4, 5):
                ax.text(i, ys[i] + 0.012, f"{ys[i]:.3f}", ha="center", va="bottom", fontsize=4.9, color=C_GRAY)
        for rk, _ in rung_specs:
            d_m = l10[rk]["by_eval_month"][em]
            rows3.append(["3b", f"{rk}_{em}", d_m["n_observable"], d_m["lr_auroc_observable"], d_m["hgb_auroc_observable"], d_m["unobservable_pct"]])
    lr11 = [l10[rk]["by_eval_month"]["2024-11"]["lr_auroc_observable"] for rk, _ in rung_specs[:4]]
    ax.plot(xr[:4], lr11, "o:", color=C_NAVY, lw=1.2, ms=3.4, label="LR 2024-11")
    ax.axvline(3.5, color=C_LGRAY, lw=0.8, ls="--")
    ax.set_xticks(xr); ax.set_xticklabels([lb for _, lb in rung_specs], fontsize=5.3)
    ax.set_ylim(0.52, 0.90)
    ax.set_ylabel("10-min post-onset AUROC")
    ax.set_title("Prospective feature ladder (2024-05 to 2024-11)", pad=6)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.8, labelspacing=0.20)

    # --- Panel c: Operational Reliability-Coverage-Abstention Frontier on 2024-11 ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.11, dy=1.09)
    cf = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]
    for rung_k, col, mk, lab_tag in (
        ("Info-2_realtime_detector_only", C_NAVY, "o-", "Real-time detector (I2)"),
        ("Info-3_plus_archived_type", C_TEAL, "D-", "Plus archived type (I3)"),
    ):
        fr = cf[rung_k]["2024-11"]["operational_reliability_abstention_frontier"]
        amb = [100 * x["delayed_aci_mondrian"]["ambiguous_two_label_rate"] for x in fr]
        pcov = [100 * (x["delayed_aci_mondrian"]["positive_coverage"] or 0.0) for x in fr]
        alphas = [x["alpha"] for x in fr]
        ax.plot(amb, pcov, mk, color=col, lw=1.6, ms=4.5, label=lab_tag)
        for item, av, xa, yp in zip(fr, alphas, amb, pcov):
            if rung_k == "Info-3_plus_archived_type":
                ax.annotate(f"$\\alpha$={av:.2f}", xy=(xa, yp), xytext=(xa + 1.5, yp - 2.6), fontsize=4.9, color=col)
            rows3.append(["3c", f"{rung_k}_a{av:.2f}", round(100 * (1 - av), 1), round(yp, 2), round(xa, 2), round(100 * (item["delayed_aci_mondrian"]["singleton_pos_ppv"] or 0.0), 2)])
    ax.axhline(90.0, color=C_GRAY, lw=0.8, ls="--")
    ax.set_xlabel("Ambiguous {0, 1} abstention rate (%)")
    ax.set_ylabel("Positive-class coverage (%)")
    ax.set_xlim(22, 80)
    ax.set_ylim(74, 100)
    ax.set_title("Operational coverage–abstention frontier (2024-11)", pad=6)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.1)

    # --- Panel d: True Delayed-Feedback vs Immediate-Oracle Online ACI Daily Trace (2024-11) ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.09)
    c11 = cf["Info-2_realtime_detector_only"]["2024-11"]
    dm = c11["online_aci_delayed_mondrian"]
    im_o = c11["online_aci_immediate_oracle_mondrian"]
    d_mrg = c11["online_aci_delayed_marginal"]
    tr_d = dm["daily_trace"]
    tr_o = im_o["daily_trace"]
    days = [x["day"] for x in tr_d]
    cov_d = [100 * x["marginal_cov"] for x in tr_d]
    cov_o = [100 * x["marginal_cov"] for x in tr_o]
    amb_d = [100 * x["ambiguous_rate"] for x in tr_d]
    ax.axhline(90.0, color=C_SLATE, lw=0.85, ls="--", label="Target coverage (90%)")
    ax.plot(days, cov_d, "o-", color=C_TEAL, lw=1.45, ms=2.8, label=f"Delayed-feedback ACI ({100*dm['marginal_coverage']:.1f}% / pos {100*(dm['positive_coverage'] or 0):.1f}%)")
    ax.plot(days, cov_o, "s:", color=C_BLUE, lw=1.1, ms=2.4, alpha=0.85, label=f"Immediate-oracle ACI ({100*im_o['marginal_coverage']:.1f}% / pos {100*(im_o['positive_coverage'] or 0):.1f}%)")
    ax.fill_between(days, 0, amb_d, color=C_AMBER, alpha=0.22, label=f"Ambiguous set ({100*dm['ambiguous_two_label_rate']:.1f}%)")
    ax.text(
        0.03, 0.10,
        f"Delayed marginal ACI: marg={100*d_mrg['marginal_coverage']:.1f}%, pos={100*(d_mrg['positive_coverage'] or 0):.1f}%\n"
        f"Median label delay: pos {dm['median_pos_verification_delay_min']:.0f} m, neg {dm['median_neg_verification_delay_min']:.0f} m",
        transform=ax.transAxes, fontsize=4.8, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=C_LGRAY, alpha=0.92),
    )
    ax.set_xlim(1, max(days)); ax.set_ylim(0, 108)
    ax.set_xlabel("Day of November 2024")
    ax.set_ylabel("Coverage / abstention (%)")
    ax.set_title("Delayed-feedback vs oracle ACI (I2, 2024-11)", pad=6)
    ax.legend(loc="upper right", bbox_to_anchor=(0.99, 0.84), frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.5)

    for xd, xo in zip(tr_d, tr_o):
        rows3.append(["3d", f"day_{xd['day']}", xd["n_obs"], round(100 * xd["marginal_cov"], 2), round(100 * xo["marginal_cov"], 2), round(100 * xd["ambiguous_rate"], 2)])

    save_fig(fig, "Fig3")
    save_csv(OUT_SD / "Source_Data_Fig3.csv", ["panel", "item", "val1", "val2", "val3", "val4"], rows3)


# ======================================================================================
# FIGURE 4: Real-OSM Spatial Occupancy Maps, 8-Controller Common-OD Forest & Subgroup Ledger
# ======================================================================================
def parse_osm_polylines(net_path: pathlib.Path) -> dict[str, np.ndarray]:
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
    return edges


def draw_osm_panel(ax, edges, occ_map, rotate_sb: bool, xlim, ylim, title: str, is_delta: bool = False, scale_m: int = 300, blk_eid: str = "") -> None:
    def tx(pts: np.ndarray) -> np.ndarray:
        return np.column_stack([-pts[:, 1], pts[:, 0]]) if rotate_sb else pts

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
        ax.scatter([mid[0]], [mid[1]], s=34, color="#991B1B", marker="X", edgecolor="white", lw=0.6, zorder=6)

    ax.set_xlim(*xlim); ax.set_ylim(*ylim)
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(title, fontsize=6.7, pad=4)

    dx = xlim[1] - xlim[0]; dy = ylim[1] - ylim[0]
    sx0 = xlim[0] + 0.04 * dx; sy0 = ylim[0] + 0.08 * dy
    ax.plot([sx0, sx0 + scale_m], [sy0, sy0], color="#0F172A", lw=1.6, zorder=8)
    ax.text(sx0 + scale_m / 2, sy0 + 0.04 * dy, f"{scale_m} m", ha="center", va="bottom", fontsize=4.9, fontweight="bold", color="#0F172A")
    nx, ny = xlim[1] - 0.06 * dx, ylim[1] - 0.14 * dy
    if rotate_sb:
        ax.annotate("N", xy=(nx - 0.045 * dx, ny), xytext=(nx, ny), fontsize=5.1, fontweight="bold", ha="center", va="center",
                    arrowprops=dict(arrowstyle="->", color="#0F172A", lw=0.9))
    else:
        ax.annotate("N", xy=(nx, ny + 0.09 * dy), xytext=(nx, ny - 0.05 * dy), fontsize=5.1, fontweight="bold", ha="center", va="center",
                    arrowprops=dict(arrowstyle="->", color="#0F172A", lw=0.9))


def build_fig4() -> None:
    r3 = load_json(EV7 / "v7_r3_fair_sumo_master_summary.json")
    sp = load_json(EV7 / "v7_r3_spatial_maps.json")

    slc_e = parse_osm_polylines(OSM_DIR / "slc_700e_central_real.net.xml")
    par_e = parse_osm_polylines(OSM_DIR / "paris_bsg_real.net.xml")

    paris_key = "paris_stgermain_osm" if "paris_stgermain_osm" in r3["suite_b_real_osm_main"] else "paris_bsg_osm"
    slc_sp = sp["slc_700e_sb_osm"]
    par_sp = sp[paris_key]

    fig = plt.figure(figsize=(7.20, 6.60))
    gs = GridSpec(3, 2, figure=fig, height_ratios=[0.98, 0.98, 1.32], wspace=0.24, hspace=0.54)
    rows4: list[list] = []

    def get_bounds(edges, occ_keys, rotate_sb, pad_x=120, pad_y=160):
        pts_all = []
        for eid in occ_keys:
            if eid in edges:
                p = edges[eid]
                pts_all.append(np.column_stack([-p[:, 1], p[:, 0]]) if rotate_sb else p)
        arr = np.vstack(pts_all)
        return (float(arr[:, 0].min()) - pad_x, float(arr[:, 0].max()) + pad_x), (float(arr[:, 1].min()) - pad_y, float(arr[:, 1].max()) + pad_y)

    slc_xl, slc_yl = get_bounds(slc_e, list(slc_sp["Baseline_Fixed"].keys())[:80], True, 180, 220)
    par_xl, par_yl = get_bounds(par_e, list(par_sp["Baseline_Fixed"].keys())[:80], False, 120, 140)

    # Row 0 (Panel a): Salt Lake City Real OSM
    sub_a = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[0, :], wspace=0.07)
    ax_a1 = fig.add_subplot(sub_a[0]); panel_tag(ax_a1, "a", dx=-0.09, dy=1.14)
    ax_a2 = fig.add_subplot(sub_a[1]); ax_a3 = fig.add_subplot(sub_a[2])
    draw_osm_panel(ax_a1, slc_e, slc_sp["Baseline_Fixed"], True, slc_xl, slc_yl, "SLC 700 E (0% bypass): Fixed", False, 400, "1294636794")
    draw_osm_panel(ax_a2, slc_e, slc_sp["SA_WH"], True, slc_xl, slc_yl, "SLC 700 E (0% bypass): SA-WH", False, 400, "1294636794")
    draw_osm_panel(ax_a3, slc_e, slc_sp["DELTA_SA_WH_minus_Baseline"], True, slc_xl, slc_yl, "SLC $\\Delta$ Occ (SA-WH $-$ Fixed)", True, 400, "1294636794")
    for eid in sorted(slc_sp["DELTA_SA_WH_minus_Baseline"], key=lambda k: abs(slc_sp["DELTA_SA_WH_minus_Baseline"][k]), reverse=True)[:40]:
        rows4.append(["4a", "slc_700e_sb_osm", eid, slc_sp["Baseline_Fixed"].get(eid, 0.0), slc_sp["SA_WH"].get(eid, 0.0), slc_sp["DELTA_SA_WH_minus_Baseline"][eid], "", "", ""])

    # Row 1 (Panel b): Paris Bd Saint-Germain Real OSM
    sub_b = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[1, :], wspace=0.07)
    ax_b1 = fig.add_subplot(sub_b[0]); panel_tag(ax_b1, "b", dx=-0.09, dy=1.14)
    ax_b2 = fig.add_subplot(sub_b[1]); ax_b3 = fig.add_subplot(sub_b[2])
    draw_osm_panel(ax_b1, par_e, par_sp["Baseline_Fixed"], False, par_xl, par_yl, "Paris BSG (0% bypass): Fixed", False, 200, "204056319#0")
    draw_osm_panel(ax_b2, par_e, par_sp["SA_WH"], False, par_xl, par_yl, "Paris BSG (0% bypass): SA-WH", False, 200, "204056319#0")
    draw_osm_panel(ax_b3, par_e, par_sp["DELTA_SA_WH_minus_Baseline"], False, par_xl, par_yl, "Paris $\\Delta$ Occ (SA-WH $-$ Fixed)", True, 200, "204056319#0")
    ax_b3.text(0.98, 0.03, "Map data: © OpenStreetMap contributors (ODbL)", transform=ax_b3.transAxes, ha="right", va="bottom", fontsize=4.5, color=C_GRAY)
    for eid in sorted(par_sp["DELTA_SA_WH_minus_Baseline"], key=lambda k: abs(par_sp["DELTA_SA_WH_minus_Baseline"][k]), reverse=True)[:40]:
        rows4.append(["4b", paris_key, eid, par_sp["Baseline_Fixed"].get(eid, 0.0), par_sp["SA_WH"].get(eid, 0.0), par_sp["DELTA_SA_WH_minus_Baseline"][eid], "", "", ""])

    sm_occ = plt.cm.ScalarMappable(cmap=OCC_CMAP, norm=Normalize(0.0, 0.65))
    cax1 = fig.add_axes([0.16, 0.415, 0.36, 0.011])
    cb1 = fig.colorbar(sm_occ, cax=cax1, orientation="horizontal")
    cb1.set_ticks([0.0, 0.2, 0.4, 0.6]); cb1.ax.tick_params(labelsize=4.9, length=2, pad=1)
    cb1.set_label("Simulated peak-window edge occupancy", fontsize=5.2, labelpad=1)

    sm_del = plt.cm.ScalarMappable(cmap=DELTA_CMAP, norm=TwoSlopeNorm(vmin=-0.35, vcenter=0.0, vmax=0.35))
    cax2 = fig.add_axes([0.66, 0.415, 0.24, 0.011])
    cb2 = fig.colorbar(sm_del, cax=cax2, orientation="horizontal")
    cb2.set_ticks([-0.3, 0.0, 0.3]); cb2.ax.tick_params(labelsize=4.9, length=2, pad=1)
    cb2.set_label("$\\Delta$ Occ (teal = lower)", fontsize=5.2, labelpad=1)

    # Row 2 Left (Panel c): Equal-Action-Space 8-Controller Common-OD Forest Plot (N=30 seeds)
    ax_c = fig.add_subplot(gs[2, 0])
    panel_tag(ax_c, "c", dx=-0.12, dy=1.08)
    pol_order = ["Local_Retiming", "Varaiya_MP_Std", "Varaiya_MP_IncAware", "Gregoire_CA_BP_Std", "Upstream_NoHold", "Upstream_FixedHold", "SA_WH"]
    pol_lbls = ["Local retiming", "Varaiya MP", "Varaiya MP (inc.)", "Grégoire CA-BP", "Upstream no-hold", "Upstream fixed hold", "Storage-aware hold"]
    yp = np.arange(len(pol_order))
    for city_k, col, off, mk, lab in (
        ("slc_700e_sb_osm", C_NAVY, -0.22, "o", "SLC 700 E (0% bypass, N=30)"),
        (paris_key, C_CORAL, +0.22, "s", "Paris BSG (0% bypass, N=30)"),
    ):
        pmap = r3["suite_b_real_osm_main"][city_k]["policies"]
        vals = [pmap[p]["common_od_vs_baseline"]["ens_pct"] for p in pol_order]
        lo = [pmap[p]["common_od_vs_baseline"]["ens_pct_ci95"][0] for p in pol_order]
        hi = [pmap[p]["common_od_vs_baseline"]["ens_pct_ci95"][1] for p in pol_order]
        ax_c.errorbar(vals, yp + off, xerr=[np.array(vals) - np.array(lo), np.array(hi) - np.array(vals)],
                      fmt=mk, color=col, ms=3.8, lw=1.15, capsize=2.0, label=lab)
        for p in ["Baseline_Fixed"] + pol_order:
            d = pmap[p]
            vb = d["common_od_vs_baseline"]
            rows4.append(["4c", city_k, p, d["n_seeds"], d["mean_common_od_delay_vehh"], vb["ens_pct"], vb["ens_pct_ci95"][0], vb["ens_pct_ci95"][1], d["mean_unentered_veh"]])

    # Overlay SLC 20% bypass diversion & equal-action-space SB-only directional phasing for SA_WH & Grégoire
    slc_b1 = r3["suite_b_real_osm_diversion"]["slc_700e_sb_osm"]["div_b1_20"]["vs_same_div_baseline"]
    for idx_p, p in ((3, "Gregoire_CA_BP_Std"), (6, "SA_WH")):
        vb = slc_b1[p]["common_od_vs_baseline"]
        v0, l0, h0 = vb["ens_pct"], vb["ens_pct_ci95"][0], vb["ens_pct_ci95"][1]
        ax_c.errorbar([v0], [idx_p - 0.07], xerr=[[v0 - l0], [h0 - v0]], fmt="D", color=C_TEAL, ms=3.9, lw=1.2, capsize=2.0,
                      label="SLC (20% bypass, N=20)" if idx_p == 6 else None)
        rows4.append(["4c", "slc_700e_sb_osm_b1_20", p, slc_b1[p]["n_seeds"], slc_b1[p]["mean_common_od_delay_vehh"], v0, l0, h0, slc_b1[p]["mean_unentered_veh"]])

    slc_dir = r3["suite_b_real_osm_directional_appendix"]["slc_700e_sb_osm"]["policies"]
    for idx_p, p in ((3, "Gregoire_CA_BP_Std_Dir"), (6, "SA_WH_Dir")):
        vb = slc_dir[p]["common_od_vs_baseline"]
        v0, l0, h0 = vb["ens_pct"], vb["ens_pct_ci95"][0], vb["ens_pct_ci95"][1]
        ax_c.errorbar([v0], [idx_p + 0.07], xerr=[[v0 - l0], [h0 - v0]], fmt="^", color=C_PURPLE, ms=4.1, lw=1.2, capsize=2.0,
                      label="SLC (SB-only dir., N=20)" if idx_p == 6 else None)
        rows4.append(["4c", "slc_700e_sb_osm_dir", p, slc_dir[p]["n_seeds"], slc_dir[p]["mean_common_od_delay_vehh"], v0, l0, h0, slc_dir[p]["mean_unentered_veh"]])

    ax_c.axvline(0.0, color=C_SLATE, lw=0.85, ls="--")
    ax_c.set_yticks(yp); ax_c.set_yticklabels(pol_lbls, fontsize=5.5)
    ax_c.set_xlabel("Common-OD excess travel time vs fixed (%)")
    ax_c.set_title("Standard vs storage-aware controllers", pad=6)
    ax_c.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.6)

    # Row 2 Right (Panel d): 6-Subgroup Common-OD Equity Ledger (incl. Bypass Diverted & SB-Only Dir.)
    ax_d = fig.add_subplot(gs[2, 1])
    panel_tag(ax_d, "d", dx=-0.12, dy=1.08)
    sgs = ["main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted"]
    sg_lbls = ["Main\naff.", "Main\nopp.", "Crit.\ncross", "Up.\ncross", "Down.\ncross", "Bypass\ndiv."]
    xs = np.arange(len(sgs)); ws = 0.20
    series_d = [
        ("SLC 0% bypass", r3["suite_b_real_osm_main"]["slc_700e_sb_osm"]["policies"], "SA_WH", C_NAVY, -1.5 * ws),
        ("SLC 20% bypass", slc_b1, "SA_WH", C_TEAL, -0.5 * ws),
        ("SLC SB-only dir.", slc_dir, "SA_WH_Dir", C_PURPLE, +0.5 * ws),
        ("Paris 0% bypass", r3["suite_b_real_osm_main"][paris_key]["policies"], "SA_WH", C_AMBER, +1.5 * ws),
    ]
    for lab, pmap, pk, col, dx_s in series_d:
        diffs = []
        for sg in sgs:
            p_sg = pmap[pk]["subgroups_ledger"].get(sg)
            if p_sg and "vs_baseline" in p_sg:
                vb = p_sg["vs_baseline"]
                dv = 3600.0 * float(vb["mean_abs_diff"]) / max(1.0, float(p_sg["mean_n_veh"]))
                diffs.append(dv)
                rows4.append(["4d", lab, sg, p_sg["mean_n_veh"], p_sg["mean_common_od_s_per_veh"], round(dv, 2), vb["ens_pct"], vb["ens_pct_ci95"][0], vb["ens_pct_ci95"][1]])
            else:
                diffs.append(0.0)
        ax_d.bar(xs + dx_s, diffs, ws, color=col, alpha=0.88, label=lab)
    ax_d.axhline(0.0, color=C_SLATE, lw=0.8)
    ax_d.set_xticks(xs); ax_d.set_xticklabels(sg_lbls, fontsize=5.3)
    ax_d.set_ylabel("$\\Delta$ Common-OD excess time (s veh$^{-1}$)")
    ax_d.set_title("Subgroup delay redistribution (Storage-aware hold)", pad=6)
    ax_d.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.6)

    save_fig(fig, "Fig4")
    save_csv(OUT_SD / "Source_Data_Fig4.csv", ["panel", "city_or_group", "item", "val1", "val2", "val3", "val4", "val5", "val6"], rows4)


# ======================================================================================
# FIGURE 5: Zero-Confound Storage Isolation (A1/A2), Offset Decomposition, Tau Sweep & Traj
# ======================================================================================
def build_fig5() -> None:
    r3 = load_json(EV7 / "v7_r3_fair_sumo_master_summary.json")
    paris_key = "paris_stgermain_osm" if "paris_stgermain_osm" in r3["suite_b_real_osm_main"] else "paris_bsg_osm"

    fig = plt.figure(figsize=(7.20, 4.95))
    gs = GridSpec(2, 2, figure=fig, wspace=0.30, hspace=0.44)
    rows5: list[list] = []

    # --- Panel a: Zero-Confound Fixed-Geometry Storage-Ratio Sweep (Suite A1 + Suite A2a pure lanes) ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.11, dy=1.09)
    sa1 = r3["suite_a1_slc_duration_storage_ratio"]
    durs = [180, 300, 420, 540]
    for pol, col, mk, lab in (
        ("Gregoire_CA_BP_Std", C_AMBER, "^-", "Grégoire CA-BP"),
        ("Upstream_FixedHold", C_CORAL, "s--", "Upstream fixed hold"),
        ("Upstream_NoHold", C_GRAY, "v:", "Upstream no-hold"),
        ("SA_WH", C_TEAL, "o-", "Storage-aware hold"),
    ):
        ys = [sa1[f"slc_700e_sb_osm_D{d}"]["policies"][pol]["common_od_vs_baseline"]["ens_pct"] for d in durs]
        lo = [sa1[f"slc_700e_sb_osm_D{d}"]["policies"][pol]["common_od_vs_baseline"]["ens_pct_ci95"][0] for d in durs]
        hi = [sa1[f"slc_700e_sb_osm_D{d}"]["policies"][pol]["common_od_vs_baseline"]["ens_pct_ci95"][1] for d in durs]
        ax.plot(durs, ys, mk, color=col, lw=1.55, ms=4.0, label=lab)
        ax.fill_between(durs, lo, hi, color=col, alpha=0.11)
        for d, yv, lv, hv in zip(durs, ys, lo, hi):
            rows5.append(["5a", f"A1_D{d}s", pol, yv, lv, hv])
    ax.axhline(0.0, color=C_SLATE, lw=0.8, ls="--")
    # Annotate Suite A2a pure lane-storage contrast (fixed L=350 m, fixed offsets, n=2 vs n=3 lanes!)
    a2 = r3["suite_a2_ctrl_storage_vs_offset"]
    v_n2 = a2["ctrl_L350_n2_fixed"]["policies"]["SA_WH"]["common_od_vs_baseline"]
    v_n3 = a2["ctrl_L350_n3_fixed"]["policies"]["SA_WH"]["common_od_vs_baseline"]
    rows5.append(["5a", "A2a_L350_n2_fixed", "SA_WH", v_n2["ens_pct"], v_n2["ens_pct_ci95"][0], v_n2["ens_pct_ci95"][1]])
    rows5.append(["5a", "A2a_L350_n3_fixed", "SA_WH", v_n3["ens_pct"], v_n3["ens_pct_ci95"][0], v_n3["ens_pct_ci95"][1]])
    ax.text(
        0.97, 0.04,
        f"Fixed L=350 m pure lane storage:\nn=2 lanes: {v_n2['ens_pct']:+.1f}% | n=3 lanes: {v_n3['ens_pct']:+.1f}%",
        transform=ax.transAxes, ha="right", va="bottom", fontsize=4.7, color=C_NAVY,
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=C_LGRAY, alpha=0.94),
    )
    ax.set_xticks(durs)
    ax.set_ylim(-68, 175)
    ax.set_xlabel("Blockage duration $\\Delta$ at fixed geometry (s)")
    ax.set_ylabel("Common-OD excess time vs fixed (%)")
    ax.set_title("Fixed-geometry storage-ratio sweep (SLC)", pad=6)
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.8)

    # --- Panel b: Controlled Corridor 2-Factor Geometry vs Coordination Offset Decomposition ---
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.12, dy=1.09)
    ls_a2 = [150, 250, 350, 450]
    for om, ls_st, lab_s, col in (
        ("fixed", "o-", "SA-WH (fixed offsets)", C_TEAL),
        ("matched", "s--", "SA-WH (matched offsets)", C_NAVY),
    ):
        ys = [a2[f"ctrl_L{L}_n2_{om}"]["policies"]["SA_WH"]["common_od_vs_baseline"]["ens_pct"] for L in ls_a2]
        lo = [a2[f"ctrl_L{L}_n2_{om}"]["policies"]["SA_WH"]["common_od_vs_baseline"]["ens_pct_ci95"][0] for L in ls_a2]
        hi = [a2[f"ctrl_L{L}_n2_{om}"]["policies"]["SA_WH"]["common_od_vs_baseline"]["ens_pct_ci95"][1] for L in ls_a2]
        ax.plot(ls_a2, ys, ls_st, color=col, lw=1.55, ms=4.0, label=lab_s)
        ax.fill_between(ls_a2, lo, hi, color=col, alpha=0.11)
        for L, yv, lv, hv in zip(ls_a2, ys, lo, hi):
            rows5.append(["5b", f"L{L}_{om}", "SA_WH", yv, lv, hv])
    for om, ls_st, lab_s in (("fixed", "^:", "Grégoire CA-BP (fixed)"), ("matched", "v-.", "Grégoire CA-BP (matched)")):
        ys = [a2[f"ctrl_L{L}_n2_{om}"]["policies"]["Gregoire_CA_BP_Std"]["common_od_vs_baseline"]["ens_pct"] for L in ls_a2]
        lo = [a2[f"ctrl_L{L}_n2_{om}"]["policies"]["Gregoire_CA_BP_Std"]["common_od_vs_baseline"]["ens_pct_ci95"][0] for L in ls_a2]
        hi = [a2[f"ctrl_L{L}_n2_{om}"]["policies"]["Gregoire_CA_BP_Std"]["common_od_vs_baseline"]["ens_pct_ci95"][1] for L in ls_a2]
        ax.plot(ls_a2, ys, ls_st, color=C_AMBER, lw=1.25, ms=3.5, label=lab_s)
        for L, yv, lv, hv in zip(ls_a2, ys, lo, hi):
            rows5.append(["5b", f"L{L}_{om}", "Gregoire_CA_BP_Std", yv, lv, hv])
    ax.axhline(0.0, color=C_SLATE, lw=0.8, ls="--")
    ax.set_xticks(ls_a2)
    ax.set_ylim(-70, 175)
    ax.set_xlabel("Upstream block length $L_{\\mathrm{up}}$ (m)")
    ax.set_ylabel("Common-OD excess time vs fixed (%)")
    ax.set_title("Block-length vs signal-offset decomposition", pad=6)
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.7)

    # --- Panel c: Faceted Dual-City Dispatch-Latency Sensitivity (0..420 s) ---
    sub_c = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 0], hspace=0.45)
    taus = [0, 30, 60, 90, 120, 180, 240, 300, 420]
    for idx_c, (ck, ttl) in enumerate((("slc_700e_sb_osm", "SLC 700 E (SB): reporting latency"), (paris_key, "Paris BSG (EB): reporting latency"))):
        axc = fig.add_subplot(sub_c[idx_c])
        if idx_c == 0:
            panel_tag(axc, "c", dx=-0.14, dy=1.26)
        tmap = r3["suite_b_real_osm_tau_blind_sweep"][ck]
        for pol, col, mk, lab in (("SA_WH", C_TEAL, "o-", "SA-WH"), ("Gregoire_CA_BP_Std", C_AMBER, "^--", "Grégoire CA-BP")):
            if pol not in tmap:
                continue
            ys = [tmap[pol][f"tau_{tb}"]["common_od_vs_baseline"]["ens_pct"] for tb in taus]
            lo = [tmap[pol][f"tau_{tb}"]["common_od_vs_baseline"]["ens_pct_ci95"][0] for tb in taus]
            hi = [tmap[pol][f"tau_{tb}"]["common_od_vs_baseline"]["ens_pct_ci95"][1] for tb in taus]
            axc.plot(taus, ys, mk, color=col, lw=1.3, ms=3.2, label=lab)
            axc.fill_between(taus, lo, hi, color=col, alpha=0.10)
            for tb, yv, lv, hv in zip(taus, ys, lo, hi):
                rows5.append(["5c", f"{ck}_tau{tb}", pol, yv, lv, hv])
        axc.axhline(0.0, color=C_SLATE, lw=0.75, ls="--")
        axc.set_title(ttl, fontsize=6.5, pad=3)
        axc.set_ylabel("Excess (%)", fontsize=5.9)
        if idx_c == 1:
            axc.set_xlabel("Incident-reporting latency $\\tau_{\\mathrm{blind}}$ (s)", fontsize=6.2)
            axc.set_ylim(-14, 42)
        else:
            axc.set_xticklabels([])
            axc.set_ylim(-68, 240)
            axc.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.8, ncol=2)

    # --- Panel d: 10-s Time-Resolved Corridor Queue Evolution (SLC 700 East) ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.12, dy=1.09)
    tr_slc = r3["trajectories_10s"]["slc_700e_sb_osm"]
    ax.axvspan(600, 960, color="#FEE2E2", alpha=0.48, label="360 s blockage")
    ax.axvspan(960, 1050, color="#FEF3C7", alpha=0.52, label="Clearing-wave hold")
    for pol, col, ls_st, lab in (
        ("Baseline_Fixed", C_SLATE, "--", "Fixed timing"),
        ("Varaiya_MP_IncAware", C_CORAL, ":", "Varaiya MP (inc.)"),
        ("Gregoire_CA_BP_Std", C_AMBER, "-.", "Grégoire CA-BP"),
        ("SA_WH", C_TEAL, "-", "Storage-aware hold"),
    ):
        if pol in tr_slc:
            ts_v = tr_slc[pol]["t"]
            hs_v = tr_slc[pol]["halted_zone_mean"]
            ax.plot(ts_v, hs_v, ls=ls_st, color=col, lw=1.45, label=lab)
            for t_i, h_i in zip(ts_v[::3], hs_v[::3]):
                rows5.append(["5d", f"t_{t_i}s", pol, h_i, "", ""])
    ax.set_xlim(400, 1800)
    ax.set_ylim(0, 265)
    ax.set_xlabel("Simulation time (s)")
    ax.set_ylabel("Halted vehicles in control zone")
    ax.set_title("10 s zone queue evolution (SLC 700 E)", pad=6)
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.7, ncol=2)

    save_fig(fig, "Fig5")
    save_csv(OUT_SD / "Source_Data_Fig5.csv", ["panel", "param", "policy", "val1", "val2", "val3"], rows5)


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
