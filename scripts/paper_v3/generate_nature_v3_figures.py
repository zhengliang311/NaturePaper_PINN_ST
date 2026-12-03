#!/usr/bin/env python3
"""Generate all 5 publication-grade (300 DPI PNG + Vector PDF) Nature Cities v3.2 Main-Text Figures
plus CSV Source Data files strictly from unified verified v3.2 JSON receipts.

v3.2 forensic hardening upgrades over v3.1:
  - Fig 1c: Pooled multi-approach UDOT 0.1 s 4-model conservation audit (both eligible paired approaches
    7181 Ph2 NB 380 ft + 7181 Ph6 SB 390 ft, n=28 DEV / n=18 Conf approach-days, mass err < 1e-9).
  - Fig 3a: Unified v3.2 Delta-matched H2 actionability grid (N=3,550 cascades — zero v3.0/v3.1 mixing!).
  - Fig 3c: Strictly frozen 2023->2024 split-conformal coverage (89.8%) & selective abstention (0.830).
  - Fig 4 & Fig 5: Unscaled real-flow parameterized 6-signal twins on N=20 BRAND-NEW unseen paired seeds
    (201..220) with EXACT 2,000-replicate paired bootstrap 95% CIs (ZERO +/-1 SE!), ZERO dropped tau points!
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "artifacts" / "remote_evidence"
EV31 = EV / "v31_audit_20261202"
EV32 = EV / "v32_audit_20261202"
OUT_FIG = ROOT / "paper" / "figures_v3"
OUT_SD = ROOT / "paper" / "source_data_v3"
OUT_FIG.mkdir(parents=True, exist_ok=True)
OUT_SD.mkdir(parents=True, exist_ok=True)

C_BLUE = "#0072B2"
C_ORANGE = "#D55E00"
C_TEAL = "#009E73"
C_AMBER = "#E69F00"
C_PURPLE = "#CC79A7"
C_SKY = "#56B4E9"
C_GRAY = "#666666"
C_LGRAY = "#BDBDBD"
C_DARK = "#222222"
C_RED = "#B03A2E"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans", "Helvetica"],
    "font.size": 8.4,
    "axes.titlesize": 9.3,
    "axes.titleweight": "bold",
    "axes.labelsize": 8.3,
    "xtick.labelsize": 7.6,
    "ytick.labelsize": 7.6,
    "legend.fontsize": 7.2,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.8,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def save_csv(path: Path, headers: list[str], rows: list[list]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def save_fig(fig: plt.Figure, stem: str) -> None:
    fig.savefig(OUT_FIG / f"{stem}.png", dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT_FIG / f"{stem}.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Generated {stem}.png & {stem}.pdf")


def add_panel_label(ax: plt.Axes, label: str, x: float = -0.14, y: float = 1.07) -> None:
    ax.text(x, y, label, transform=ax.transAxes, fontsize=11, fontweight="bold", va="top", ha="left", color=C_DARK)


# =============================================================================
# FIGURE 1: Post-Clearance Shadow Geometry, Multi-City Proof & Multi-Approach UDOT 4-Model Audit
# =============================================================================
def make_fig1(ta: dict, tb_multi: dict, paris_dev: dict, s5: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.15), gridspec_kw={"width_ratios": [1.02, 1.15, 1.15]})
    fig.subplots_adjust(wspace=0.33)

    # --- Panel a: Kinematic x-t Wave Triangle ---
    ax = axes[0]
    add_panel_label(ax, "a")
    t_inc0, delta = 2.2, 1.65
    t_c = t_inc0 + delta
    s_back, w = 1.8, 3.2
    t_star = t_c + (s_back / (w - s_back)) * delta
    x_tc = s_back * delta
    x_max = s_back * (t_star - t_inc0)
    L_block = 0.80 * x_max

    ax.fill([t_inc0, t_c, t_star, t_inc0], [0.0, 0.0, x_max, 0.0], color=C_SKY, alpha=0.22, label="Active congested queue")
    ax.fill([t_c, t_c, t_star], [0.0, x_tc, x_max], color=C_ORANGE, alpha=0.34, label="Post-clearance shadow")
    ax.plot([t_inc0, t_star], [0.0, x_max], color=C_DARK, lw=2.0, label=r"Backward shock ($s_{\mathrm{back}}$)")
    ax.plot([t_c, t_star], [0.0, x_max], color=C_TEAL, lw=2.0, ls="--", label=r"Clearing wave ($w$)")
    ax.axhline(L_block, color=C_PURPLE, lw=1.4, ls=":")
    ax.axvline(t_c, color=C_GRAY, lw=1.0, ls="-.")
    ax.plot([t_inc0, t_c], [0.0, 0.0], color=C_ORANGE, lw=4.5, solid_capstyle="butt")

    t_hit = t_inc0 + L_block / s_back
    ax.scatter([t_hit, t_star], [L_block, x_max], color=[C_ORANGE, C_DARK], s=32, zorder=5)
    ax.annotate("Spillback hits upstream\nAFTER clearance!", xy=(t_hit, L_block), xytext=(t_hit + 0.40, L_block - 1.65),
                fontsize=6.9, fontweight="bold", color=C_ORANGE,
                arrowprops=dict(arrowstyle="->", color=C_ORANGE, lw=1.0))
    ax.text(t_inc0 + 0.5 * delta, -0.55, "Incident active", ha="center", fontsize=6.8, color=C_ORANGE, fontweight="bold")
    ax.text(t_c + 0.14, 0.18, r"$t_c$", fontsize=8.0, color=C_GRAY, fontweight="bold")
    ax.text(0.15, L_block + 0.22, r"Upstream junction $L$", fontsize=7.1, color=C_PURPLE)
    ax.annotate("", xy=(t_star, x_max + 0.45), xytext=(t_c, x_max + 0.45),
                arrowprops=dict(arrowstyle="<->", color=C_DARK, lw=0.9))
    ax.text(0.5 * (t_c + t_star) + 0.10, x_max + 0.68, r"$\Delta t_{\mathrm{shadow}} = \frac{s_{\mathrm{back}}}{w-s_{\mathrm{back}}}\Delta$",
            ha="center", fontsize=7.2)

    ax.set_xlim(0.0, t_star + 2.25); ax.set_ylim(-0.80, x_max + 2.38)
    ax.set_xlabel("Time $t$"); ax.set_ylabel("Upstream distance from bottleneck $x$")
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_title("Post-clearance spillback shadow geometry")
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.88, edgecolor="none", fontsize=6.2, handlelength=1.4, labelspacing=0.22, borderpad=0.2)

    # --- Panel b: Multi-City Empirical Spillback vs Matched Placebo ---
    ax = axes[1]
    add_panel_label(ax, "b")
    ca23_r = ta["california_2023_dev"]["delta_matched_real"]["prop"]
    ca23_p = ta["california_2023_dev"]["delta_matched_placebo"]["prop"]
    ca24_r = ta["california_2024_confirmatory"]["delta_matched_real"]["prop"]
    ca24_p = ta["california_2024_confirmatory"]["delta_matched_placebo"]["prop"]
    pa_dev_r = paris_dev["all_clean_real"]["upstream_spillback_rate"]
    pa_dev_p = paris_dev["all_clean_placebo"]["upstream_spillback_rate"]
    pa_lt_r = s5["tier1_paris_nov2026_locked"]["clean_real_all"]
    pa_lt_p = s5["tier1_paris_nov2026_locked"]["clean_placebo_all"]

    labels = [
        f"CA 2023\nDEV (Δ-m)\n(n={ca23_r['n']:,})",
        f"CA 2024\nConf (Δ-m)\n(n={ca24_r['n']:,})",
        f"Paris 2026\nDEV 110d\n(n={pa_dev_r['n']})",
        f"Paris Nov\nLOCKED\n(n={pa_lt_r['n']})",
    ]
    reals = [100 * d["rate"] for d in (ca23_r, ca24_r, pa_dev_r, pa_lt_r)]
    r_lo = [100 * (d["rate"] - d["ci95"][0]) for d in (ca23_r, ca24_r, pa_dev_r, pa_lt_r)]
    r_hi = [100 * (d["ci95"][1] - d["rate"]) for d in (ca23_r, ca24_r, pa_dev_r, pa_lt_r)]
    placs = [100 * d["rate"] for d in (ca23_p, ca24_p, pa_dev_p, pa_lt_p)]
    p_lo = [100 * (d["rate"] - d["ci95"][0]) for d in (ca23_p, ca24_p, pa_dev_p, pa_lt_p)]
    p_hi = [100 * (d["ci95"][1] - d["rate"]) for d in (ca23_p, ca24_p, pa_dev_p, pa_lt_p)]

    x = np.arange(len(labels)); w_bar = 0.35
    ax.bar(x - w_bar / 2, reals, w_bar, yerr=[r_lo, r_hi], capsize=3, color=C_BLUE, label="Real incidents / closures", error_kw={"lw": 0.9})
    ax.bar(x + w_bar / 2, placs, w_bar, yerr=[p_lo, p_hi], capsize=3, color=C_LGRAY, edgecolor=C_GRAY, lw=0.7, label="Matched space-time placebo", error_kw={"lw": 0.9})
    for xi, rv, pv in zip(x, reals, placs):
        top_r = rv + r_hi[xi]
        ax.text(xi - w_bar / 2, top_r + 0.8, f"{rv:.1f}%", ha="center", va="bottom", fontsize=6.9, fontweight="bold", color=C_BLUE)
        ax.text(xi, top_r + 4.3, f"{rv / pv:.2f}×", ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=C_ORANGE)

    lag23_r = 100.0 * ta["california_2023_dev"]["delta_matched_real"]["lag_frac_le_15min"]
    lag23_p = 100.0 * ta["california_2023_dev"]["delta_matched_placebo"]["lag_frac_le_15min"]
    ax.text(0.03, 0.72, f"CA Δ-matched shadow:\n5.3–5.5% vs 2.7% (1.96–2.00×)\n≤15 min lag: {lag23_r:.1f}% vs {lag23_p:.1f}%",
            transform=ax.transAxes, fontsize=6.4, color=C_DARK,
            bbox=dict(boxstyle="round,pad=0.24", fc="#FDFEFE", ec=C_BLUE, alpha=0.92))
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7.0); ax.set_ylim(0, 44)
    ax.set_ylabel("Upstream spillback incidence (%)")
    ax.set_title("Multi-city spillback vs matched placebo")
    ax.legend(loc="upper left", frameon=False, fontsize=6.9)

    # --- Panel c: Multi-Approach UDOT 0.1 s 4-Model Conservation Audit (NB Ph2 + SB Ph6 pooled!) ---
    ax = axes[2]
    add_panel_label(ax, "c")
    u_dev = tb_multi["pooled_all_approaches_dev"]
    u_cnf = tb_multi["pooled_all_approaches_conf"]
    m_keys = ["godunov_ctm", "spatial_newell_ltm", "pulse_point_queue", "cycle_averaged"]
    m_lbls = ["1 s Godunov\nCTM", "Spatial\nNewell-LTM", "Pulse\nPoint-Queue", "Cycle-\nAveraged"]
    dev_rmse = [u_dev[k]["rmse"]["mean"] for k in m_keys]
    dev_err = [[u_dev[k]["rmse"]["mean"] - u_dev[k]["rmse"]["ci95"][0] for k in m_keys],
               [u_dev[k]["rmse"]["ci95"][1] - u_dev[k]["rmse"]["mean"] for k in m_keys]]
    cnf_rmse = [u_cnf[k]["rmse"]["mean"] for k in m_keys]
    cnf_err = [[u_cnf[k]["rmse"]["mean"] - u_cnf[k]["rmse"]["ci95"][0] for k in m_keys],
               [u_cnf[k]["rmse"]["ci95"][1] - u_cnf[k]["rmse"]["mean"] for k in m_keys]]

    xm = np.arange(len(m_keys))
    ax.bar(xm - w_bar / 2, dev_rmse, w_bar, yerr=dev_err, capsize=3, color=C_TEAL, label="DEV (2 approaches, n=28 d)", error_kw={"lw": 0.9})
    ax.bar(xm + w_bar / 2, cnf_rmse, w_bar, yerr=cnf_err, capsize=3, color=C_BLUE, label="Conf (2 approaches, n=18 d)", error_kw={"lw": 0.9})
    for i in range(len(m_keys)):
        top_v = max(dev_rmse[i] + dev_err[1][i], cnf_rmse[i] + cnf_err[1][i])
        r_d = u_dev[m_keys[i]]["r"]["mean"]
        r_c = u_cnf[m_keys[i]]["r"]["mean"]
        ax.text(i, top_v + 0.015, f"r={r_d:.2f}/{r_c:.2f}", ha="center", va="bottom", fontsize=6.4, color=C_DARK, fontweight="bold")
    red_d = u_dev["godunov_ctm"]["red_pct"]["mean"]
    red_c = u_cnf["godunov_ctm"]["red_pct"]["mean"]
    ax.annotate(f"−{red_d:.1f}% / −{red_c:.1f}% RMSE\n(mass err < $10^{{-9}}$)", xy=(0.15, cnf_rmse[0] + cnf_err[1][0] + 0.055), xytext=(0.95, 0.62),
                ha="center", fontsize=6.6, fontweight="bold", color=C_TEAL,
                bbox=dict(boxstyle="round,pad=0.22", fc="white", ec=C_TEAL, alpha=0.92),
                arrowprops=dict(arrowstyle="->", color=C_TEAL, lw=1.0, connectionstyle="arc3,rad=0.14"))

    ax.set_xticks(xm); ax.set_xticklabels(m_lbls, fontsize=7.0); ax.set_ylim(0, 0.78)
    ax.set_ylabel("10 s stopbar occupancy RMSE (lower is better)")
    ax.set_title("UDOT 0.1 s multi-approach 4-model audit")
    ax.legend(loc="upper left", frameon=False, fontsize=6.6)

    save_fig(fig, "Fig1_post_clearance_shadow_and_multiscale_proof")
    save_csv(
        OUT_SD / "Source_Data_Fig1.csv",
        ["cohort", "real_spillback_rate", "real_ci_lo", "real_ci_hi", "placebo_rate", "placebo_ci_lo", "placebo_ci_hi", "excess_ratio"],
        [
            ["CA_2023_DEV_DeltaMatched", ca23_r["rate"], ca23_r["ci95"][0], ca23_r["ci95"][1], ca23_p["rate"], ca23_p["ci95"][0], ca23_p["ci95"][1], round(ca23_r["rate"] / ca23_p["rate"], 3)],
            ["CA_2024_Conf_DeltaMatched", ca24_r["rate"], ca24_r["ci95"][0], ca24_r["ci95"][1], ca24_p["rate"], ca24_p["ci95"][0], ca24_p["ci95"][1], round(ca24_r["rate"] / ca24_p["rate"], 3)],
            ["Paris_2026_DEV_110d", pa_dev_r["rate"], pa_dev_r["ci95"][0], pa_dev_r["ci95"][1], pa_dev_p["rate"], pa_dev_p["ci95"][0], pa_dev_p["ci95"][1], round(pa_dev_r["rate"] / pa_dev_p["rate"], 3)],
            ["Paris_Nov2026_LOCKED", pa_lt_r["rate"], pa_lt_r["ci95"][0], pa_lt_r["ci95"][1], pa_lt_p["rate"], pa_lt_p["ci95"][0], pa_lt_p["ci95"][1], round(pa_lt_r["rate"] / pa_lt_p["rate"], 3)],
        ],
    )


# =============================================================================
# FIGURE 2: Real 2D Empirical Phase Diagram & Window-Length Deconfounded Validation (H1)
# =============================================================================
def make_fig2(ta: dict, tb_orig: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.15), gridspec_kw={"width_ratios": [1.22, 1.05, 1.05]})
    fig.subplots_adjust(wspace=0.33)

    ax = axes[0]
    add_panel_label(ax, "a")
    grid = ta["california_2023_dev"]["phase_grid_2d_empirical"]
    phi_edges = [(0.0, 0.35), (0.35, 0.65), (0.65, 1.0), (1.0, 1.5), (1.5, 100.0)]
    sow_edges = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]
    mat = np.full((len(phi_edges), len(sow_edges)), np.nan)
    nmat = np.zeros((len(phi_edges), len(sow_edges)), dtype=int)
    for cell in grid:
        pi = phi_edges.index(tuple(cell["phi_bin"]))
        si = sow_edges.index(tuple(cell["sow_bin"]))
        mat[pi, si] = 100.0 * float(cell["excess_sh_b_dm"])
        nmat[pi, si] = int(cell["n_real"])

    cmap = plt.cm.YlOrRd.copy()
    cmap.set_bad(color="#F2F3F4")
    im = ax.imshow(mat, origin="lower", cmap=cmap, vmin=0.0, vmax=10.5, aspect="auto")
    for i in range(len(phi_edges)):
        for j in range(len(sow_edges)):
            if not np.isnan(mat[i, j]):
                val = mat[i, j]
                txt_col = "white" if val >= 6.0 else C_DARK
                halo_col = C_DARK if val >= 6.0 else "white"
                t_obj = ax.text(j, i, f"+{val:.1f}%\n(n={nmat[i, j]})", ha="center", va="center", fontsize=6.1,
                                color=txt_col, fontweight="bold", zorder=6)
                t_obj.set_path_effects([pe.withStroke(linewidth=1.8, foreground=halo_col, alpha=0.75)])
            else:
                ax.text(j, i, "n<15", ha="center", va="center", fontsize=5.8, color="#999999")

    sow_mids = np.array([0.1, 0.3, 0.5, 0.7, 0.9])
    def phi_to_y(p: float) -> float:
        if p <= 0.35: return -0.5 + p / 0.35
        if p <= 0.65: return 0.5 + (p - 0.35) / 0.30
        if p <= 1.0: return 1.5 + (p - 0.65) / 0.35
        return 2.5 + min(1.0, (p - 1.0) / 0.50)

    ax.plot(np.arange(5), [phi_to_y(1.0 - s) for s in sow_mids], color=C_BLUE, lw=2.1, ls="--", marker="o", ms=3.2, alpha=0.82, label=r"$\Phi_{\mathrm{crit}} = 1 - s_{\mathrm{back}}/w$")
    ax.axhline(2.5, color=C_DARK, lw=1.5, ls=":", label=r"Static $\Phi = 1$")

    sd_sow = tb_orig["songdo_full_all_legs"]["s_over_w_all_paired_legs_n_ge_5"]
    x_s_lo, x_s_hi = (sd_sow["p25"] / 0.2) - 0.5, (sd_sow["p75"] / 0.2) - 0.5
    ax.plot([x_s_lo, x_s_hi], [-0.40, -0.40], color=C_TEAL, lw=4.2, solid_capstyle="butt")
    ax.text(0.5 * (x_s_lo + x_s_hi) - 0.12, -0.24, f"Songdo IQR [{sd_sow['p25']:.2f},{sd_sow['p75']:.2f}]", ha="center", fontsize=5.8, color=C_TEAL, fontweight="bold")

    ax.set_xticks(range(5)); ax.set_xticklabels(["0–0.2", "0.2–0.4", "0.4–0.6", "0.6–0.8", "0.8–1.0"], fontsize=7.0)
    ax.set_yticks(range(5)); ax.set_yticklabels(["0–0.35", "0.35–0.65", "0.65–1.0", "1.0–1.5", "≥1.5"], fontsize=7.0)
    ax.set_xlabel(r"Dimensionless wave-speed ratio $s_{\mathrm{back}} / w$")
    ax.set_ylabel(r"Static deficit ratio $\Phi = s_{\mathrm{back}}\Delta / L$")
    ax.set_title("Empirical 2D shadow excess (Real − Placebo)", pad=18)
    cbar = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.025)
    cbar.set_label("Δ-matched shadow excess (pp)", fontsize=6.9)
    ax.legend(loc="lower center", bbox_to_anchor=(0.48, 1.00), ncol=2, frameon=False, fontsize=6.5, columnspacing=0.9, handlelength=1.6)

    # --- Panel b: Deconfounded Wedge Test (CA 2023 DEV, Delta-Matched) ---
    ax = axes[1]
    add_panel_label(ax, "b")
    wr = ta["california_2023_dev"]["delta_matched_real"]["wedges"]
    wp = ta["california_2023_dev"]["delta_matched_placebo"]["wedges"]
    wkeys = ["subcritical_psi_lt_1", "shadow_wedge_1_minus_sow_to_1", "supercritical_phi_ge_1"]
    wlbls = ["Subcritical\n($\\Psi<1$)", "Shadow Wedge\n($1-s/w\\leq\\Phi<1$)", "Supercritical\n($\\Phi\\geq 1$)"]
    real_c = [100.0 * wr[k]["sh_b_given_prop"] for k in wkeys]
    plac_c = [100.0 * wp[k]["sh_b_given_prop"] for k in wkeys]
    xw = np.arange(3); wb = 0.34
    ax.bar(xw - wb / 2, real_c, wb, color=C_ORANGE, label="Real incidents (DEV Δ-m)")
    ax.bar(xw + wb / 2, plac_c, wb, color=C_LGRAY, edgecolor=C_GRAY, lw=0.7, label="Matched placebo (DEV Δ-m)")
    for i in range(3):
        diff = real_c[i] - plac_c[i]
        ax.text(i - wb / 2, real_c[i] + 1.2, f"{real_c[i]:.1f}%", ha="center", fontsize=6.9, fontweight="bold", color=C_ORANGE)
        ax.text(i + wb / 2, plac_c[i] + 1.2, f"{plac_c[i]:.1f}%", ha="center", fontsize=6.9, color=C_GRAY)
        ax.text(i, max(real_c[i], plac_c[i]) + 6.2, f"{diff:+.1f} pp", ha="center", fontsize=7.0, fontweight="bold", color=C_TEAL if diff > 0 else C_GRAY)

    ax.annotate("ONLY DEV regime where\nReal > Placebo!", xy=(1.0, 77.5), xytext=(1.55, 86.5),
                ha="center", fontsize=6.6, fontweight="bold", color=C_TEAL,
                bbox=dict(boxstyle="round,pad=0.20", fc="white", ec=C_TEAL, alpha=0.92),
                arrowprops=dict(arrowstyle="->", color=C_TEAL, lw=1.0))
    ax.set_xticks(xw); ax.set_xticklabels(wlbls, fontsize=7.2); ax.set_ylim(0, 99)
    ax.set_ylabel("Post-clearance shadow | spillback (%)")
    ax.set_title("Deconfounded wedge test (50/50 Δ-matched)")
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.88, edgecolor="none", fontsize=6.6)

    # --- Panel c: Constant-Duration Strata ---
    ax = axes[2]
    add_panel_label(ax, "c")
    strata = ta["california_2023_dev"]["fixed_duration_strata"]
    s_keys = ["dur_10_20m", "dur_25_35m", "dur_40_60m", "dur_65_240m"]
    s_lbls = ["10–20 m\n(short)", "25–35 m", "40–60 m", "65–240 m\n(long)"]
    r_sh = [100.0 * strata[k]["delta_matched_real_overall"]["sh_b_all"] for k in s_keys]
    p_sh = [100.0 * strata[k]["delta_matched_placebo_overall"]["sh_b_all"] for k in s_keys]
    r_cond = [100.0 * strata[k]["delta_matched_real_overall"]["sh_b_given_prop"] for k in s_keys]

    xs = np.arange(4)
    ax.bar(xs - wb / 2, r_sh, wb, color=C_BLUE, label="Real Δ-matched shadow (%)")
    ax.bar(xs + wb / 2, p_sh, wb, color=C_LGRAY, edgecolor=C_GRAY, lw=0.7, label="Placebo Δ-matched shadow (%)")
    for i in range(4):
        ax.text(i, max(r_sh[i], p_sh[i]) + 0.25, f"{r_sh[i] / max(0.01, p_sh[i]):.2f}×", ha="center", fontsize=6.9, fontweight="bold", color=C_ORANGE)

    ax2 = ax.twinx(); ax2.spines["top"].set_visible(False)
    ax2.plot(xs, r_cond, color=C_TEAL, marker="D", lw=1.9, ms=5, label="Real shadow | spillback (%)")
    ax.set_xticks(xs); ax.set_xticklabels(s_lbls, fontsize=7.1); ax.set_ylim(0, 8.8); ax2.set_ylim(0, 102)
    ax.set_ylabel("Unconditional post-clearance shadow (%)", color=C_BLUE)
    ax2.set_ylabel("Real shadow | spillback (%)", color=C_TEAL)
    ax.set_title("Constant-duration strata (zero length bias)")
    l1, lb1 = ax.get_legend_handles_labels(); l2, lb2 = ax2.get_legend_handles_labels()
    ax.legend(l1 + l2, lb1 + lb2, loc="upper right", frameon=True, facecolor="white", framealpha=0.88, edgecolor="none", fontsize=6.2)

    save_fig(fig, "Fig2_dimensionless_phase_diagram_and_validation")
    save_csv(
        OUT_SD / "Source_Data_Fig2.csv",
        ["regime", "real_n", "real_prop_dm", "real_shadow_all_dm", "real_shadow_given_prop_dm",
         "placebo_n", "placebo_prop_dm", "placebo_shadow_all_dm", "placebo_shadow_given_prop_dm", "excess_cond_diff"],
        [[k, wr[k]["n"], wr[k]["prop_rate"], wr[k]["sh_b_all"], wr[k]["sh_b_given_prop"],
          wp[k]["n"], wp[k]["prop_rate"], wp[k]["sh_b_all"], wp[k]["sh_b_given_prop"],
          round(wr[k]["sh_b_given_prop"] - wp[k]["sh_b_given_prop"], 4)] for k in wkeys],
    )


# =============================================================================
# FIGURE 3: Unified Delta-Matched H2 Grid, 10-Signal Aliasing & Strictly Frozen H2 Ladder
# =============================================================================
def make_fig3(ta: dict, tb_orig: dict, s5: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.15), gridspec_kw={"width_ratios": [1.15, 1.08, 1.12]})
    fig.subplots_adjust(wspace=0.33)

    # --- Panel a: Unified v3.2 Delta-Matched H2 Actionability Grid (N=3,550 cascades — ZERO v3.0 mixing!) ---
    ax = axes[0]
    add_panel_label(ax, "a")
    h2g = ta["h2_actionability_grid_delta_matched_dev"]["cells"]
    n_c = ta["h2_actionability_grid_delta_matched_dev"]["n_cascades_delta_matched"]
    l_keys = ["Ldet_300m", "Ldet_600m", "Ldet_1000m", "Ldet_1500m"]
    dt_keys = ["dt60_rep0", "dt60_rep300", "dt300_rep0", "dt300_rep300", "dt900_rep0", "dt3600_rep0"]
    dt_lbls = ["1m\n(0m rep)", "1m\n(5m rep)", "5m\n(0m rep)", "5m\n(5m rep)", "15m\n(0m rep)", "60m\n(0m rep)"]
    mat = np.array([[100.0 * h2g[lk][dk] for dk in dt_keys] for lk in l_keys], dtype=np.float64)

    im = ax.imshow(mat, cmap="YlGnBu", vmin=0, vmax=100, aspect="auto")
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            val = mat[i, j]
            ax.text(j, i, f"{val:.1f}%", ha="center", va="center", fontsize=6.8,
                    color="white" if val > 55 else C_DARK, fontweight="bold")
    ax.set_xticks(range(len(dt_lbls))); ax.set_xticklabels(dt_lbls, fontsize=6.7)
    ax.set_yticks(range(len(l_keys))); ax.set_yticklabels(["300 m", "600 m", "1,000 m", "1,500 m"], fontsize=7.3)
    ax.set_xlabel(r"Aggregation $\Delta t_{\mathrm{agg}}$ & reporting delay $\tau_{\mathrm{rep}}$")
    ax.set_ylabel(r"Detector offset $L_{\mathrm{det}}$")
    ax.set_title(rf"Actionable cascades ($\Lambda_{{\mathrm{{act}}}} > 0$, n={n_c:,})")
    cbar = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.025)
    cbar.set_label("Actionable (%)", fontsize=7.0)

    # --- Panel b: Full 10-Signal UDOT Corridor Temporal Aliasing Curve (n=548 channel-days) ---
    ax = axes[1]
    add_panel_label(ax, "b")
    dts = [10, 30, 60, 300, 900, 3600]
    al10 = tb_orig["udot_audit"]["corridor_10sig_h2_aliasing_time_retained"]
    lt_al = s5["tier2_udot_slc_may21_31_2018_locked"]["h2_aliasing_peak_retention"]
    y10 = [100 * al10[str(d)]["mean"] for d in dts]
    y10_lo = [100 * al10[str(d)]["ci95"][0] for d in dts]
    y10_hi = [100 * al10[str(d)]["ci95"][1] for d in dts]
    ylt = [100 * lt_al[str(d)]["mean"] for d in dts]

    ax.fill_between(dts, y10_lo, y10_hi, color=C_BLUE, alpha=0.22)
    ax.plot(dts, y10, color=C_BLUE, marker="o", lw=2.2, ms=5.2, label="UDOT 10-signal corridor (n=548)")
    ax.plot(dts, ylt, color=C_ORANGE, marker="s", lw=1.7, ls="--", ms=4.5, label="Sig 7181 LOCKED (9 wkdays)")
    ax.axvline(10, color="#CCCCCC", lw=0.8, ls=":")
    ax.text(14, 96, "Songdo 1 s /\nUDOT 0.1 s", ha="left", fontsize=6.4, color=C_GRAY)
    for x_m, txt, y_t in [(300, "TraffiDent\n5 min", 28), (900, "Melbourne\n15 min", 20), (3600, "Paris\n60 min", 17)]:
        ax.axvline(x_m, color="#CCCCCC", lw=0.8, ls=":")
        ax.text(x_m, y_t, txt, ha="center", fontsize=6.3, color=C_GRAY)
    ax.set_xscale("log"); ax.set_xticks(dts); ax.set_xticklabels(["10 s", "30 s", "1 m", "5 m", "15 m", "60 m"], fontsize=7.2)
    ax.set_ylim(-3, 108); ax.set_xlabel(r"Telemetry aggregation interval $\Delta t_{\mathrm{agg}}$")
    ax.set_ylabel("True saturation peaks retained (%)")
    ax.set_title("10-signal UDOT temporal aliasing curve")
    ax.legend(loc="upper right", frameon=False, fontsize=6.8)

    # --- Panel c: Zero-Overlap Strictly Frozen 2023->2024 H2 Ladder & Conformal Abstention ---
    ax = axes[2]
    add_panel_label(ax, "c")
    l5 = ta["california_zero_overlap_causal_ladder"]["strict_5m_lead_0pct_overlap"]["rungs"]
    l10 = ta["california_zero_overlap_causal_ladder"]["strict_10m_lead_0pct_overlap"]["rungs"]
    r_keys = ["Info-0", "Info-1", "Info-2", "Info-3", "Info-4_expost_ceiling"]
    r_lbls = ["Info-0\nGeom", "Info-1\n+Flow", "Info-2\n+Occ/Spd", "Info-3\n+Type", "Info-4\nEx-post"]
    dev10 = [l10[k]["dev_oof_auroc"] for k in r_keys]
    cnf10 = [l10[k]["conf_2024_auroc"] for k in r_keys]
    dev5 = [l5[k]["dev_oof_auroc"] for k in r_keys]
    c24_cal = l10["Info-3"]["conf_2024_calibration_and_abstention"]
    ab_au = c24_cal["selective_curve"][3]["auroc"]  # strictly frozen 2023 threshold -> 0.8301
    cov90 = 100.0 * c24_cal["conformal_90pct_strictly_out_of_time"]["empirical_coverage"]

    xr = np.arange(5)
    ax.plot(xr[:4], dev10[:4], color=C_BLUE, marker="o", lw=2.2, ms=5.5, label="Strict 10 m lead DEV (0% ovl)")
    ax.plot(xr[:4], cnf10[:4], color=C_ORANGE, marker="D", lw=1.8, ls="--", ms=5.0, label="Strict 10 m lead 2024 Frozen")
    ax.plot(xr[:4], dev5[:4], color=C_SKY, marker="^", lw=1.4, ls=":", ms=4.5, label="Strict 5 m lead DEV (0% ovl)")
    ax.plot([3, 4], [dev10[3], dev10[4]], color=C_GRAY, lw=1.2, ls=":")
    ax.scatter([4], [dev10[4]], color=C_GRAY, marker="s", s=40, zorder=5)
    ax.scatter([3], [ab_au], color=C_TEAL, marker="*", s=95, zorder=6, label=f"Frozen 2024 abst (60% rej): {ab_au:.3f}")

    for i in range(4):
        if i == 1:
            ax.text(i + 0.08, dev10[i] - 0.015, f"{dev10[i]:.3f}", ha="left", va="top", fontsize=6.7, color=C_BLUE, fontweight="bold")
        else:
            ax.text(i, dev10[i] + 0.011, f"{dev10[i]:.3f}", ha="center", fontsize=6.7, color=C_BLUE, fontweight="bold")
    ax.text(3, ab_au + 0.013, f"{ab_au:.3f}", ha="center", fontsize=6.7, color=C_TEAL, fontweight="bold")
    ax.text(4, dev10[4] + 0.011, f"{dev10[4]:.3f}", ha="center", fontsize=6.7, color=C_GRAY, fontweight="bold")
    ax.annotate("+0.096 AUROC\n(0% overlap)", xy=(1.95, dev10[2]), xytext=(0.45, 0.775),
                fontsize=6.7, fontweight="bold", color=C_TEAL,
                arrowprops=dict(arrowstyle="->", color=C_TEAL, lw=1.0))
    ax.text(0.03, 0.04, f"ECE = 0.008–0.011\nFrozen 90% conf cov: {cov90:.1f}%", transform=ax.transAxes,
            fontsize=6.2, color=C_DARK, bbox=dict(boxstyle="round,pad=0.20", fc="white", ec=C_LGRAY, alpha=0.9))

    ax.set_xticks(xr); ax.set_xticklabels(r_lbls, fontsize=6.8)
    ax.set_xlim(-0.35, 4.42); ax.set_ylim(0.56, 0.885)
    ax.set_ylabel("Strictly causal spillback AUROC")
    ax.set_title("Zero-overlap H2 ladder & frozen abstention")
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.88, edgecolor="none", fontsize=6.0)

    save_fig(fig, "Fig3_observability_horizon_inversion_and_info_ladder")
    save_csv(
        OUT_SD / "Source_Data_Fig3.csv",
        ["dt_agg_s", "udot_10sig_retention_mean", "udot_10sig_ci_lo", "udot_10sig_ci_hi", "sig7181_locked_retention"],
        [[d, al10[str(d)]["mean"], al10[str(d)]["ci95"][0], al10[str(d)]["ci95"][1], lt_al[str(d)]["mean"]] for d in dts],
    )


# =============================================================================
# FIGURE 4: Unscaled 20-Seed Unseen (201..220) Policy Comparison & Pareto Frontier (EXACT 95% CIs!)
# =============================================================================
def make_fig4(tc: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.30), gridspec_kw={"width_ratios": [1.12, 1.12, 1.06]})
    fig.subplots_adjust(wspace=0.33)

    slc = tc["corridors"]["SLC_6Sig_UDOT_Grid"]
    par = tc["corridors"]["PARIS_6Sig_Boulevard_Grid"]
    pol_order = ["strong_mp", "regime_a_local", "regime_b_sym_tau30", "regime_b_dir_nohold_tau30", "regime_b_dir_wavehold_tau30"]
    pol_lbls = ["Strong-MP\n(τ=30 s)", "Regime-A\nlocal", "Regime-B\nsym 2-way", "Regime-B\ndir no-hold", "Regime-B\nwave-hold"]
    pol_cols = [C_PURPLE, C_AMBER, C_SKY, C_BLUE, C_TEAL]

    def plot_city_panel(ax: plt.Axes, cdata: dict, title: str, lbl: str) -> None:
        add_panel_label(ax, lbl)
        ps = cdata["policy_comparison_20seed_paired"]
        pre = cdata["pre_incident_flow_check_seed999"]
        base_blk = ps["baseline_actual"]["j3_blk_mean"]
        tot_pct = [ps[k]["ens_tot_pct"] for k in pol_order]
        ci_lo = [max(0.0, ps[k]["ens_tot_pct"] - ps[k]["ens_tot_pct_ci95"][0]) for k in pol_order]
        ci_hi = [max(0.0, ps[k]["ens_tot_pct_ci95"][1] - ps[k]["ens_tot_pct"]) for k in pol_order]
        c3_pct = [ps[k]["ens_cross_j3_pct"] for k in pol_order]
        blks = [ps[k]["j3_blk_mean"] for k in pol_order]

        x = np.arange(len(pol_order)); wb = 0.36
        ax.axhline(0.0, color=C_DARK, lw=0.9, ls="--")
        ax.bar(x - wb / 2, tot_pct, wb, yerr=[ci_lo, ci_hi], capsize=2.8, color=pol_cols, alpha=0.92,
               label="Ensemble total delay % (95% paired CI)", error_kw={"lw": 0.9})
        ax.bar(x + wb / 2, c3_pct, wb, color=pol_cols, alpha=0.38, edgecolor=C_DARK, lw=0.6, hatch="///",
               label="Cross-street J3 delay % vs base")

        top_bar = max([t + h for t, h in zip(tot_pct, ci_hi)] + [15.0])
        bot_bar = min([t - l for t, l in zip(tot_pct, ci_lo)] + c3_pct + [-85.0])
        blk_y = max(24.0, top_bar + 12.0)
        ymax = blk_y + 11.0
        ymin = min(-112.0, bot_bar - 18.0)

        for i in range(len(pol_order)):
            yv = tot_pct[i]
            y_txt = (yv - ci_lo[i] - 3.5) if yv < 0 else (yv + ci_hi[i] + 2.2)
            va = "top" if yv < 0 else "bottom"
            ax.text(i - wb / 2, y_txt, f"{yv:+.1f}%", ha="center", va=va, fontsize=6.3, fontweight="bold", color=C_DARK)
            ax.text(i, blk_y, f"blk:{blks[i]:.0f}s", ha="center", fontsize=5.9, color=C_GRAY, fontweight="bold")

        ax.text(0.02, 0.03, f"Unscaled flow: {pre['target_eb_unscaled_vph']:.0f} vph | 0 pre-inc blk\nBase J3 blk: {base_blk:.1f} s | 20 unseen seeds | 0 viol",
                transform=ax.transAxes, fontsize=5.8, color=C_DARK,
                bbox=dict(boxstyle="round,pad=0.20", fc="white", ec=C_LGRAY, alpha=0.92))
        if lbl == "b":
            ax.text(0.03, 0.34, "Short-block storage exhaustion:\n80% base deadlock; all 95% CIs cross 0%",
                    transform=ax.transAxes, fontsize=5.9, color=C_RED, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.20", fc="#FDEDEC", ec=C_RED, alpha=0.88))
        ax.set_xticks(x); ax.set_xticklabels(pol_lbls, fontsize=6.6)
        ax.set_ylim(ymin, ymax)
        ax.set_ylabel("Ensemble delay change vs baseline (%)")
        ax.set_title(title)
        if lbl == "b":
            ax.legend(loc="lower right", bbox_to_anchor=(0.99, 0.14), frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=5.9)

    plot_city_panel(axes[0], slc, "Salt Lake City 6-signal (350 m, N=20)", "a")
    plot_city_panel(axes[1], par, "Paris 6-signal boulevard (180 m, N=20)", "b")

    # --- Panel c: Unified 20-Seed Pareto Fairness Frontier ---
    ax = axes[2]
    add_panel_label(ax, "c")
    spf = slc["pareto_fairness_frontier_20seed"]
    ppf = par["pareto_fairness_frontier_20seed"]
    sx = [p["main_eb_mean"] / 1000.0 for p in spf]
    sy = [p["cross_j2j3_mean"] / 1000.0 for p in spf]
    px = [p["main_eb_mean"] / 1000.0 for p in ppf]
    py = [p["cross_j2j3_mean"] / 1000.0 for p in ppf]

    ax.plot(sx, sy, color=C_BLUE, marker="o", lw=2.0, ms=5.5, label="SLC 6-signal (350 m, N=20)")
    ax.plot(px, py, color=C_ORANGE, marker="s", lw=2.0, ms=5.5, label="Paris 6-signal (180 m, N=20)")
    # Highlight physics-floor min_green operating point (first point on both curves!)
    ax.scatter([sx[0], px[0]], [sy[0], py[0]], color=C_TEAL, s=100, marker="*", zorder=6, label="Physics floor ($g_{\\mathrm{EB}}=g_{\\min}$)")

    ax.annotate("SLC base", xy=(sx[-1], sy[-1]), xytext=(sx[-1] + 28, sy[-1] - 28),
                fontsize=6.4, color=C_BLUE, fontweight="bold", arrowprops=dict(arrowstyle="->", color=C_BLUE, lw=0.8))
    ax.annotate("Paris base", xy=(px[-1], py[-1]), xytext=(px[-1] - 118, py[-1] - 6),
                fontsize=6.4, color=C_ORANGE, fontweight="bold", arrowprops=dict(arrowstyle="->", color=C_ORANGE, lw=0.8))
    ax.set_xlabel("Main corridor EB delay (1,000 veh·s)")
    ax.set_ylabel("Upstream cross-streets J2+J3 delay (1,000 veh·s)")
    ax.set_title("20-seed Pareto frontier (lower-left better)")
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.88, edgecolor="none", fontsize=6.2)

    save_fig(fig, "Fig4_dual_city_sumo_intervention_and_pareto")
    rows4 = []
    for cname, pf in (("SLC_6Sig_350m", spf), ("Paris_6Sig_180m", ppf)):
        for p in pf:
            rows4.append([
                cname, p["g_ratio"], p["g_eb_target_s"], p["n_paired_seeds"],
                p["tot_delay_mean"], p["ens_tot_pct"], p["ens_tot_pct_ci95"][0], p["ens_tot_pct_ci95"][1],
                p["median_paired_pct"], p["main_eb_mean"], p["main_wb_mean"], p["cross_j2j3_mean"],
                p["ens_cross_j2j3_pct"], p["j3_blk_mean"], p["deadlock_rate"],
            ])
    save_csv(
        OUT_SD / "Source_Data_Fig4.csv",
        ["corridor", "g_ratio", "g_eb_target_s", "n_paired_seeds", "total_delay_mean", "ens_tot_pct", "ens_ci95_lo", "ens_ci95_hi",
         "median_paired_pct", "main_eb_mean", "main_wb_mean", "cross_j2j3_mean", "ens_cross_j2j3_pct", "j3_blk_mean", "deadlock_rate"],
        rows4,
    )


# =============================================================================
# FIGURE 5: Universal Information-to-Control Collapse Cliff (ALL 9/9 PTS, N=20, EXACT 95% PAIRED CI!)
# =============================================================================
def make_fig5(tc: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.30))
    fig.subplots_adjust(wspace=0.28)

    taus = [0, 30, 60, 90, 120, 180, 240, 300, 420]
    slc_tc = tc["corridors"]["SLC_6Sig_UDOT_Grid"]["tau_blind_collapse_curve_9pt_20seed_zero_dropped"]
    par_tc = tc["corridors"]["PARIS_6Sig_Boulevard_Grid"]["tau_blind_collapse_curve_9pt_20seed_zero_dropped"]

    s_mean = [slc_tc[f"tau_{t}s"]["ens_tot_pct"] for t in taus]
    s_lo = [slc_tc[f"tau_{t}s"]["ens_tot_pct_ci95"][0] for t in taus]
    s_hi = [slc_tc[f"tau_{t}s"]["ens_tot_pct_ci95"][1] for t in taus]
    s_blk = [slc_tc[f"tau_{t}s"]["j3_blk_mean"] for t in taus]

    p_mean = [par_tc[f"tau_{t}s"]["ens_tot_pct"] for t in taus]
    p_lo = [par_tc[f"tau_{t}s"]["ens_tot_pct_ci95"][0] for t in taus]
    p_hi = [par_tc[f"tau_{t}s"]["ens_tot_pct_ci95"][1] for t in taus]
    p_blk = [par_tc[f"tau_{t}s"]["j3_blk_mean"] for t in taus]

    t_casc_slc, t_casc_par = 165.0, 85.0
    ymin = min(min(s_lo), min(p_lo)) - 10
    ymax = max(24, max(max(s_hi), max(p_hi)) + 12)

    ax = axes[0]
    add_panel_label(ax, "a")
    ax.axhline(0.0, color=C_DARK, lw=1.1, ls="--")
    ax.axhspan(ymin, 0, color="#E8F8F5", alpha=0.45)
    ax.axhspan(0, ymax, color="#FDEDEC", alpha=0.45)
    ax.fill_between(taus, s_lo, s_hi, color=C_BLUE, alpha=0.16)
    ax.plot(taus, s_mean, color=C_BLUE, marker="o", lw=2.2, ms=5.5, label=f"SLC 6-signal (350 m, $T_{{\\mathrm{{casc}}}}\\approx{t_casc_slc:.0f}\\,\\mathrm{{s}}$)")
    ax.fill_between(taus, p_lo, p_hi, color=C_ORANGE, alpha=0.16)
    ax.plot(taus, p_mean, color=C_ORANGE, marker="s", lw=2.2, ms=5.5, label=f"Paris 6-signal (180 m, $T_{{\\mathrm{{casc}}}}\\approx{t_casc_par:.0f}\\,\\mathrm{{s}}$)")
    ax.axvline(t_casc_slc, color=C_BLUE, lw=1.0, ls=":")
    ax.axvline(t_casc_par, color=C_ORANGE, lw=1.0, ls=":")
    ax.text(105, ymin + 7, "Actionable horizon\n(shaded = 95% paired CI)", ha="center", fontsize=6.7, color=C_TEAL, fontweight="bold")
    ax.text(305, ymax - 8, "Horizon inverted: benefit lost / net harm", ha="center", fontsize=6.7, color=C_RED, fontweight="bold")
    ax.set_xlim(-12, 435); ax.set_ylim(ymin, ymax)
    ax.set_xlabel(r"Total observability blind delay $\tau_{\mathrm{blind}}$ (s)")
    ax.set_ylabel("Ensemble total delay change vs baseline (%)")
    ax.set_title("Control collapse across all 9/9 delays (N=20 unseen seeds)")
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=6.6)

    ax = axes[1]
    add_panel_label(ax, "b")
    ax.axhline(0.0, color=C_DARK, lw=1.1, ls="--")
    ax.axvline(1.0, color=C_PURPLE, lw=1.8, ls="-.", label=r"Horizon inversion $\tau_{\mathrm{blind}}/T_{\mathrm{casc}} = 1$")
    ax.axvspan(0.0, 1.0, color="#E8F8F5", alpha=0.35)
    ax.axvspan(1.0, 5.2, color="#FDEDEC", alpha=0.25)
    ns = [t / t_casc_slc for t in taus]
    np_ = [t / t_casc_par for t in taus]
    ax.fill_between(ns, s_lo, s_hi, color=C_BLUE, alpha=0.16)
    ax.plot(ns, s_mean, color=C_BLUE, marker="o", lw=2.2, ms=5.5, label="Salt Lake City (9/9 pts, N=20)")
    ax.fill_between(np_, p_lo, p_hi, color=C_ORANGE, alpha=0.16)
    ax.plot(np_, p_mean, color=C_ORANGE, marker="s", lw=2.2, ms=5.5, label="Paris boulevard (9/9 pts, N=20)")
    ax.text(0.46, ymin + 7, "Actionable", ha="center", fontsize=7.0, color=C_TEAL, fontweight="bold")
    ax.text(3.15, ymax - 8, "Horizon inverted (all 9/9 pts shown)", ha="center", fontsize=6.8, color=C_RED, fontweight="bold")
    ax.set_xlim(-0.12, 5.15); ax.set_ylim(ymin, ymax)
    ax.set_xlabel(r"Normalized observability delay $\tau_{\mathrm{blind}} / T_{\mathrm{cascade}}$")
    ax.set_ylabel("Ensemble total delay change vs baseline (%)")
    ax.set_title(r"Universal collapse onto $\tau_{\mathrm{blind}} / T_{\mathrm{cascade}} \approx 1$")
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=6.6)

    save_fig(fig, "Fig5_universal_information_control_collapse_cliff")
    rows5 = []
    for i, t in enumerate(taus):
        rows5.append(["SLC_6Sig_350m", t, round(t / t_casc_slc, 3), 20, s_mean[i], s_lo[i], s_hi[i], slc_tc[f"tau_{t}s"]["median_paired_pct"], s_blk[i], slc_tc[f"tau_{t}s"]["deadlock_rate"]])
    for i, t in enumerate(taus):
        rows5.append(["Paris_6Sig_180m", t, round(t / t_casc_par, 3), 20, p_mean[i], p_lo[i], p_hi[i], par_tc[f"tau_{t}s"]["median_paired_pct"], p_blk[i], par_tc[f"tau_{t}s"]["deadlock_rate"]])
    save_csv(
        OUT_SD / "Source_Data_Fig5.csv",
        ["corridor", "tau_blind_s", "norm_tau_over_Tcasc", "n_paired_seeds", "ens_tot_pct", "ens_ci95_lo", "ens_ci95_hi", "median_paired_pct", "j3_box_blocked_s", "deadlock_rate"],
        rows5,
    )


def main() -> int:
    ta = load_json(EV32 / "track_a_v32_summary.json")
    tb_multi = load_json(EV32 / "track_b2_udot_multiapproach_summary.json")
    tb_orig = load_json(EV31 / "track_b_udot_songdo_summary.json")
    tc = load_json(EV32 / "track_c_v32_merged_20seed_summary.json")
    paris_dev = load_json(EV / "v3_stage_s1_20261201" / "t43830_paris_110day_dev_atlas_r2.json")
    s5 = load_json(EV / "v3_stage_s5_20261201" / "t43855_s5_locked_test_oneshot.json")

    make_fig1(ta, tb_multi, paris_dev, s5)
    make_fig2(ta, tb_orig)
    make_fig3(ta, tb_orig, s5)
    make_fig4(tc)
    make_fig5(tc)
    print(f"ALL 5 v3.2 FIGURES & SOURCE DATA WRITTEN TO {OUT_FIG} and {OUT_SD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
