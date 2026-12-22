#!/usr/bin/env python3
"""Generate Nature Cities v25.0 Publication Figures (Fig1..6 + Supplementary FigS1_osm40,
300-DPI PNG + Vector PDF), standardized un-subsampled Source Data CSVs (`panel, series,
x, y, ci_lo, ci_hi, aux, unit`), `Source_Data_Dictionary.csv`, and pointwise-verified
`plotted_series_manifest.json` (checked by `verify_v24_scientific_integrity.py`).

v25.0 scientific correctness & visual clarity upgrades (Astra v23 §§11, 12, 17, 19–21):
  - Fig. 1a: Redesigned explicit two-row non-uniform clock timeline separating single-event
    relative time (`t_0` -> `+60 s` issue -> `(+60,+70] s` pre-actuation gap [37/44 already hit,
    +7.37 = 64.8%; 7/44 unresolved, +4.00] -> `(+60,+1200] s` observation window [+1.51] ->
    `(+1200, H-t_0] s` post-window [+9.86; later dep. +7.00 = +4.08 art./+1.60 crit./+1.33 up.;
    43/44 offset drift]) from the full-shift policy bracket (`0 -> 5,400 s`: `+13.96 [+6.42, +21.49]`).
  - Fig. 1e & Fig. 3a (bottom): Uses fixed 1-step-aligned Newell LTM (`CONF 0.4853` stop-zone,
    `0.5665` whole-link, `r = 0.6018` vs Godunov CTM `0.4484`, `0.5662`, `r = 0.6341`), preserving
    pre-fix reference values in Source Data `aux` and SI Note 4.
  - Fig. 3c: Side-by-side 2x2 conformal coverage vs singleton `{1}` alarm recall WITH sharp
    2^29 missing-outcome deterministic recall bounds (`39.47%–40.46%` static vs `36.19%–37.09%`
    delayed, strictly disjoint by +2.38 pp); `n=100, alpha=0.10` labeled illustrative.
  - Fig. 4a–b: Explicit simulated real-map/assumed-demand titles and per-arm seed counts
    (pressure n=20 seeds; Paris & SLC 0% frozen soft hold n=30 seeds).
  - Fig. 5 & Fig. 6 (`v24_fig56_panels`): Separates probe vs alert denominators on Fig. 5b with
    Path C pre-70s vs unresolved cost split (+7.37 vs +4.00, 2.87x/probe), and upgrades Fig. 6
    with Path B exact 4x3 approach x cohort breakdown, Path A 43/44 offset-drift audit, and
    V24-2 Pre-Actuation-Gated Conditional Probing closed-loop 3-stratum benchmark!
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
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v8"))
import generate_nature_v8_figures as v8fig  # pure OSM XML geometry parser

EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"
EV11 = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
EV12 = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
EV15 = ROOT / "artifacts/remote_evidence/v15_closure_20261210"
EV20 = ROOT / "artifacts/remote_evidence/v20_closure_20261214"
EV21 = ROOT / "artifacts/remote_evidence/v21_closure_20261215"
EV22 = ROOT / "artifacts/remote_evidence/v22_closure_20261216"
EV23 = ROOT / "artifacts/remote_evidence/v23_closure_20261217"
EV24 = ROOT / "artifacts/remote_evidence/v24_closure_20261219"
EV25 = ROOT / "artifacts/remote_evidence/v25_closure_20261219"
OSM_DIR = ROOT / "artifacts/local_data/real_osm_v4"
LAND_GEOJSON = ROOT / "artifacts/local_data/global_osm_v9/ne_110m_land.geojson"

OUT_FIG = ROOT / "paper/figures_v25"
OUT_SD = ROOT / "paper/source_data_v25"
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
OCC_CMAP = LinearSegmentedColormap.from_list("occ_v24", ["#BAE6FD", "#FDE68A", "#F59E0B", "#DC2626", "#7F1D1D"])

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
# FIGURE 1: Two-Row Clock Timeline, Two-Front Kinematics, NGSIM Bounds & Fixed-LTM UDOT
# ======================================================================================
def build_fig1() -> None:
    fn = "Source_Data_Fig1.csv"
    r1a = load_json(EV8 / "v8_r1a_udot_relational_cluster_summary.json")
    r1b = load_json(EV8 / "v8_r1b_ngsim_session_lane0_loop_summary.json")
    ng10 = load_json(EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    ud10 = load_json(EV10 / "v10_r1_udot_matched_boundary_summary.json")
    ng12 = load_json(EV12 / "v12_b2_ngsim_exact_unrounded_gate_audit.json")
    v25_aud = load_json(EV25 / "v25_zero_sim_and_readonly_audit.json")

    fig = plt.figure(figsize=(7.25, 6.65))
    gs = GridSpec(3, 2, figure=fig, height_ratios=[0.66, 1.04, 1.04], width_ratios=[1.00, 1.06], wspace=0.42, hspace=0.52)
    rows: list[list[Any]] = []

    # 1a: Two-row non-uniform clock timeline (Astra v23 §17)
    ax_tl = fig.add_subplot(gs[0, :])
    panel_tag(ax_tl, "a", dx=-0.055, dy=1.09)
    ax_tl.set_xlim(0.0, 10.0)
    ax_tl.set_ylim(0.0, 4.25)
    ax_tl.axis("off")

    ax_tl.text(
        5.0, 4.02,
        "Event-relative information clock vs full-shift policy accrual (non-uniform scale; Barcelona 0% benchmark)",
        ha="center", va="center", fontsize=6.15, fontweight="bold", color="#0F172A",
    )

    # Row 1: Single-event relative clock [0, H - t_0]
    bands = [
        (0.20, 1.55, "#FEE2E2", C_CORAL, "Blockage\n$[0, +60]$ s"),
        (1.55, 3.65, "#FFEDD5", C_AMBER, "Pre-actuation $(+60, +70]$ s\n37/44 probes & 176/208 {1}\nresolved before $+70$ s"),
        (3.65, 6.55, "#DBEAFE", C_BLUE, "Metering active $(+70, +1,200]$ s\nEnable at $+70$ s | Single-probe in-win: $+1.51$\nCritical cross $+1.30$ vs arterial $+0.01$"),
        (6.55, 9.80, "#F3E8FF", C_PURPLE, "Post-observation $(+1,200, H-t_0]$ s\nSingle-probe post: $+9.86$ (later dep. $+7.00$:\n$+4.08$ art. / $+1.60$ crit. / $+1.33$ up.; 43/44 offset)"),
    ]
    for x0, x1, fc, ec, txt in bands:
        ax_tl.add_patch(plt.Rectangle((x0, 1.55), x1 - x0, 1.52, facecolor=fc, edgecolor=ec, lw=0.85, alpha=0.86))
        ax_tl.text(0.5 * (x0 + x1), 2.31, txt, ha="center", va="center", fontsize=4.20, color="#0F172A", fontweight="bold", linespacing=1.32)

    # Explicit bracket showing observation window starts at +60 s (includes +60..+70 gap)
    ax_tl.plot([1.55, 1.55, 6.55, 6.55], [3.12, 3.30, 3.30, 3.12], color=C_NAVY, lw=0.80)
    ax_tl.text(4.05, 3.37, "Label observation window $(t_1, t_2] = (+60, +1,200]$ s  (non-uniform axis: 10 s vs 19 min)",
               ha="center", va="bottom", fontsize=4.25, color=C_NAVY, fontweight="bold")

    milestones = [
        (0.20, "$t_0$ ($0$ s)\nonset"),
        (1.55, "$+60$ s ($t_1$)\nissue / draw"),
        (3.65, "$+70$ s\nenable"),
        (6.55, "$+1,200$ s ($t_2$)\nobs. cutoff"),
        (9.80, "$H - t_0$\n(shift end $5,400$ s)"),
    ]
    for xm, ml in milestones:
        ax_tl.plot([xm, xm], [1.46, 3.07], color="#0F172A", lw=0.85)
        ax_tl.scatter([xm], [1.55], s=14, color="#0F172A", zorder=5)
        ha_m = "right" if xm > 9.5 else ("left" if xm < 0.4 else "center")
        ax_tl.text(xm, 1.40, ml, ha=ha_m, va="top", fontsize=4.20, color="#0F172A", fontweight="bold", linespacing=1.35)

    # Row 2: Full-shift policy bar spanning ENTIRE shift [0, 5,400 s]
    ax_tl.add_patch(plt.Rectangle((0.20, 0.08), 9.60, 0.56, facecolor="#E2E8F0", edgecolor=C_NAVY, lw=0.95, alpha=0.92))
    ax_tl.text(
        5.00, 0.36,
        "Full-shift accrual ($0\\!\\rightarrow\\!5,400$ s): Probe $-$ Censored $= +13.96$ $[+6.42, +21.49]$ veh-h/shift  |  "
        "Single-probe $+11.37$: 37 pre-70 s ($+7.37$, 64.8%) vs 7 unres. ($+4.00$, 2.87×/prb.)",
        ha="center", va="center", fontsize=4.05, color="#0F172A", fontweight="bold",
    )

    add_series_rows(
        fn, rows, "1a_timeline", "protocol_clocks_s",
        ["t0_onset", "t1_issue_assign", "t_act_enable", "t2_obs_close", "shift_end_H"],
        [0, 60, 70, 1200, 5400],
        auxs=[
            "event_relative_clock_start",
            "forecast_issued_probe_coin_flipped_obs_window_starts",
            "37_of_44_bcn_probes_already_hit_plus7.37_vehh_64.8pct_vs_7_unresolved_plus4.00",
            "single_probe_in_window_plus1.51_crit_cross_plus1.30_vs_arterial_plus0.01",
            "single_probe_post_plus9.86_later_dep_plus7.00_art4.08_crit1.60_up1.33_43of44_offset_drift_full_policy_plus13.96",
        ],
        unit="seconds_relative_or_shift_H",
    )

    # 1b: Exact two-front geometry
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "b", dx=-0.14, dy=1.11)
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
    ax.annotate("Post-reopening\ncontact ($\\tau_{\\mathrm{obs}} > 0$)", xy=(t_clr_L, L_open), xytext=(t_star_f + 1.15, L_open - 1.45), fontsize=4.75, fontweight="bold", color=C_CORAL, arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.8))
    ax.annotate("Grazing $x^*$\n($\\tau_{\\mathrm{obs}}=0$)", xy=(t_star_f, x_star_f), xytext=(t_star_f - 2.35, x_star_f + 1.45), fontsize=4.75, color=C_NAVY, arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75))
    ax.text((t0 + tc) / 2 + 0.08, 0.14, "Blocked\n($\\Delta, q_{\\mathrm{res}}=0$)", ha="center", va="bottom", fontsize=4.55, color="#991B1B", fontweight="bold")
    ax.text(t_star_f + 0.04, 0.14, "Shadow\n($s/\\bar{w}_{\\mathrm{sec}} \\downarrow$ in $\\gamma$)", ha="left", va="bottom", fontsize=4.55, color="#92400E", fontweight="bold")
    ax.set_xlim(0.8, t_star_s + 0.90)
    ax.set_ylim(0, x_star_s * 1.21)
    ax.set_xticks([t0, tc, t_hit])
    ax.set_xticklabels(["$t_0$", "$t_c$", "  $t_{\\mathrm{reach}}$"])
    ax.set_yticks([0, L_open, x_star_f])
    ax.set_yticklabels(["0", "$L$", "$x^*$"])
    ax.set_xlabel("Time relative to blockage onset (arb. units)")
    ax.set_ylabel("Upstream distance (arb. units)")
    ax.set_title("Two-front reach ($L > x_0$) and post-reopening contact", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.55)
    add_series_rows(fn, rows, "1b", "queue_growth_front", [t0, t_star_s], [0.0, x_star_s], unit="arb_units")
    add_series_rows(fn, rows, "1b", "upstream_release_wave", [tc, t_star_f], [0.0, x_star_f], unit="arb_units")
    add_series_rows(fn, rows, "1b", "avg_service_secant", [tc, t_star_s], [0.0, x_star_s], unit="arb_units")
    add_series_rows(fn, rows, "1b", "open_interval_contact", [t_hit, t_clr_L], [L_open, L_open], unit="arb_units")

    # 1c: Peachtree 0.1-s trace + complete 148/148 distribution & unrounded bounds
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 1], height_ratios=[1.06, 1.06], hspace=0.72)
    ax_b1 = fig.add_subplot(sub_b[0])
    panel_tag(ax_b1, "c", dx=-0.16, dy=1.28)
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
    ax_b1.set_title("Peachtree 0.1-s rear-bumper queue trajectory (peak cycle)", pad=4)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.55, ncol=2)
    add_series_rows(fn, rows, "1c_trace", "peachtree_max_trace_05s", t_rel, q_rb, auxs=[f"L={tr['L_official_m']}"] * len(t_rel), unit="m")

    ax_b2 = fig.add_subplot(sub_b[1])
    all_cyc = pt["all_cycles_compact"]
    growths = np.array([c["post_growth_above_full_pre_max_m"] for c in all_cyc], dtype=float)
    bins = np.arange(-25.0, 50.0, 2.5)
    counts, edges = np.histogram(growths, bins=bins)
    assert int(np.sum(counts)) == len(growths) == 148
    ctrs = 0.5 * (edges[:-1] + edges[1:])
    cols = [C_CORAL if x >= 10.0 else (C_AMBER if x >= 5.0 else C_SLATE) for x in ctrs]
    ax_b2.bar(ctrs, counts, width=2.2, color=cols, alpha=0.88, edgecolor="white", lw=0.4)
    ax_b2.axvline(0.0, color=C_GRAY, lw=0.65, ls=":")
    ax_b2.axvline(5.0, color=C_AMBER, lw=0.8, ls="--")
    ax_b2.axvline(10.0, color=C_CORAL, lw=0.9, ls="--")
    le = ng10["lankershim"]["envelope_summary"]
    lk_ge10 = int(r1b["lankershim"]["n_cycles_post_growth_ge_10m_above_full_premax"])
    lk_pre_x = int(le["pre_red_ever_crossed_range"][0])
    lk_post_x = int(le["post_resumption_ever_crossed_range"][0])
    lk_first_post = int(le["strict_post_first_crossed_range"][0])
    lk_n = int(r1b["lankershim"]["n_candidate_lane_cycles_total"])
    n_pt_sh = int(np.sum(growths < 0.0))
    n_pt_fl = int(np.sum(growths == 0.0))
    n_pt_gr = int(np.sum(growths > 0.0))
    med_pt = float(np.median(growths))
    cm12 = ng12["common_universe"]
    un12 = ng12["union_universe"]
    ax_b2.text(
        0.98, 0.95,
        f"Peachtree (FHWA logs, n=148/148): {n_pt_sh} shrink, {n_pt_fl} flat, {n_pt_gr} grow (med {med_pt:+.2f} m);\n"
        f"  ≥5 m [{un12['ge_5m_outward_bound'][0]},{un12['ge_5m_outward_bound'][1]}], ≥10 m [{un12['ge_10m_outward_bound'][0]},{un12['ge_10m_outward_bound'][1]}], max ≤{un12['max_growth_ub_outward_m']:.2f} m; 0/148 first cross up. link\n"
        f"Lankershim (stop-to-move, n={lk_n}): ≥10 m {lk_ge10}/{lk_n}; {lk_pre_x} pre, {lk_post_x} post, {lk_first_post} first post",
        transform=ax_b2.transAxes, ha="right", va="top", fontsize=3.70, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.14", fc="white", ec=C_LGRAY, alpha=0.95),
    )
    ax_b2.set_xlim(-25.5, 47.5)
    ax_b2.set_ylim(0, max(counts) * 1.62)
    ax_b2.set_xlabel("Post-release peak minus full pre-release maximum (m)")
    ax_b2.set_ylabel("Lane-cycles")
    add_series_rows(fn, rows, "1c_hist", "peachtree_growth_hist", [float(v) for v in ctrs], [int(v) for v in counts], unit="lane_cycles")
    add_series_rows(
        fn, rows, "1c_lankershim_summary", "lankershim_stop_to_move_counts",
        ["n_cycles", "ge_10m_growth", "pre_release_crossed", "post_release_crossed", "first_post_release_crossed"],
        [lk_n, lk_ge10, lk_pre_x, lk_post_x, lk_first_post],
        auxs=["clock=stop_to_move_inferred"] * 5,
        unit="lane_cycles",
    )
    add_series_rows(
        fn, rows, "1c_cycles", "peachtree_all_cycles",
        [f"{c['session']}|s{c['section_id']}|{c['dir_label']}|{i}" for i, c in enumerate(all_cyc)],
        [float(c["post_growth_above_full_pre_max_m"]) for c in all_cyc],
        auxs=[f"lag_s={c['peak_lag_s']}" for c in all_cyc], unit="m",
    )
    add_series_rows(
        fn, rows, "1c_bounds", "unrounded_outward_bounds",
        ["common_ge5m", "common_ge10m", "union_ge5m", "union_ge10m", "union_max_m"],
        [cm12["ge_5m_outward_bound"][0], cm12["ge_10m_outward_bound"][0], un12["ge_5m_outward_bound"][0], un12["ge_10m_outward_bound"][0], un12["max_growth_ub_outward_m"]],
        ci_los=[cm12["ge_5m_outward_bound"][0], cm12["ge_10m_outward_bound"][0], un12["ge_5m_outward_bound"][0], un12["ge_10m_outward_bound"][0], ""],
        ci_his=[cm12["ge_5m_outward_bound"][1], cm12["ge_10m_outward_bound"][1], un12["ge_5m_outward_bound"][1], un12["ge_10m_outward_bound"][1], un12["max_growth_ub_outward_m"]],
        auxs=[f"margin={cm12['min_margin_to_5m_m']}m", f"margin={cm12['min_margin_to_10m_m']}m", "n=148", "n=148", "upper_cross=0"],
        unit="count_or_m",
    )

    # 1d: UDOT Signal 7181 post-green arrival & strictly separated clustering estimators
    sub_c = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[2, 0], height_ratios=[0.62, 1.38], hspace=0.62)
    ax_c1 = fig.add_subplot(sub_c[0])
    panel_tag(ax_c1, "d", dx=-0.22, dy=1.36)
    sub_r = r1a["signal_7181_cycles_relationally_joined"]["by_regime"]["subcritical_psi_lt_1"]
    n_reach, n_postg = sub_r["n_reach_adv"], sub_r["n_post_green_first_reach"]
    n_red = n_reach - n_postg
    pct_red, pct_pg = 100.0 * n_red / n_reach, 100.0 * n_postg / n_reach
    ax_c1.barh([0], [pct_red], color=C_SLATE, height=0.54)
    ax_c1.barh([0], [pct_pg], left=[pct_red], color=C_CORAL, height=0.54)
    ax_c1.text(pct_red / 2, 0, f"Red or at green: {pct_red:.1f}%", ha="center", va="center", color="white", fontsize=4.65, fontweight="bold")
    ax_c1.text(pct_red + pct_pg / 2, 0, f"Strict post-green: {pct_pg:.1f}%\n(med +19.0 s)", ha="center", va="center", color="white", fontsize=4.55, fontweight="bold")
    ax_c1.set_xlim(0, 100); ax_c1.set_yticks([])
    ax_c1.set_xlabel("Share of 464 threshold crossings (3.69% of 5,471 cycles strict post-green)")
    ax_c1.set_title("UDOT Signal 7181: 5-s trailing occ. ≥ 0.60 arrival timing", pad=4)
    add_series_rows(fn, rows, "1d_share", "udot_arrival_timing", ["red_or_at_green", "strict_post_green"], [pct_red, pct_pg], auxs=[f"n={n_red}", f"n={n_postg}_med19s"], unit="percent")

    ax_c2 = fig.add_subplot(sub_c[1])
    v7_c = r1a["signal_7181_cycles_v7_2lane_sensitivity"]
    c_items = [
        ("All reach (day)", v7_c["primary_day_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"], C_NAVY),
        ("All reach (day×approach)", v7_c["day_approach_clustered_contrasts"]["general_adv_reach_wedge_vs_subcritical"], C_GRAY),
        ("Post-green (day)", v7_c["primary_day_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"], C_CORAL),
        ("Post-green (day×approach)", v7_c["day_approach_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"], C_GRAY),
    ]
    ax_c2.axvline(0, color=C_SLATE, lw=0.75, ls="--")
    xs_w, ys_w, ax_w = [], [], []
    xs_p, ys_p, lo_p, hi_p, ax_p = [], [], [], [], []
    for yi, (lb, d, col) in enumerate(c_items):
        w_diff = 100.0 * float(d["day_cluster_weighted_diff"])
        pp = float(d["day_cluster_weighted_perm_p"])
        p_diff = 100.0 * float(d["risk_diff"])
        p_lo = 100.0 * float(d["risk_diff_cluster_ci95"][0])
        p_hi = 100.0 * float(d["risk_diff_cluster_ci95"][1])
        ax_c2.barh([yi - 0.14], [w_diff], height=0.28, color=col, alpha=0.88,
                   label="Within-cluster weighted (perm. P)" if yi == 0 else None)
        ax_c2.errorbar([p_diff], [yi + 0.18], xerr=[[p_diff - p_lo], [p_hi - p_diff]],
                       fmt="D", ms=3.0, color=C_TEAL, ecolor=C_TEAL, lw=1.0, capsize=1.6,
                       label="Pooled risk diff. (95% cluster CI)" if yi == 0 else None)
        ptxt = f"{pp:.4f}" if pp < 0.005 else f"{pp:.3f}"
        ax_c2.text(max(w_diff, p_hi) + 0.22, yi, f"w:{w_diff:+.2f} (P={ptxt}) | p:{p_diff:+.2f}",
                   va="center", fontsize=4.20, color=col, fontweight="bold")
        xs_w.append(lb); ys_w.append(w_diff); ax_w.append(f"estimator=within_cluster_weighted;perm_p={pp:.6g}")
        xs_p.append(lb); ys_p.append(p_diff); lo_p.append(p_lo); hi_p.append(p_hi)
        ax_p.append(f"estimator=pooled_risk_diff;cluster_boot_95ci;treat={100*d['treat_rate']:.2f}%;ctrl={100*d['ctrl_rate']:.2f}%")
    add_series_rows(fn, rows, "1d_cluster", "udot_2lane_within_cluster_weighted", xs_w, ys_w, auxs=ax_w, unit="percentage_points")
    add_series_rows(fn, rows, "1d_cluster", "udot_2lane_pooled_risk_diff", xs_p, ys_p, lo_p, hi_p, ax_p, unit="percentage_points")
    ax_c2.set_yticks(np.arange(4)); ax_c2.set_yticklabels([x[0] for x in c_items], fontsize=4.75)
    ax_c2.set_ylim(4.15, -0.55); ax_c2.set_xlim(-0.4, 16.5)
    ax_c2.set_xlabel("2-lane sensitivity contrast (pp; nominal 2L/3L has 0 wedge cycles)")
    ax_c2.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.95, edgecolor=C_LGRAY, fontsize=3.95, ncol=2, columnspacing=0.6)

    # 1e: UDOT 5-model matched-inflow comparison (FIXED 1-STEP LTM TIMING!)
    ax = fig.add_subplot(gs[2, 1])
    panel_tag(ax, "e", dx=-0.16, dy=1.10)
    ud_fix = v25_aud["udot_ltm_self_contained_audit"]["may2018_before_vs_after_ltm_fix"]
    dev_f = ud_fix["strict_DEV"]["fixed"]["models_matched_ctm_inflow"]
    cnf_f = ud_fix["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]
    dev_old = ud_fix["strict_DEV"]["old"]["models_matched_ctm_inflow"]
    cnf_old = ud_fix["strict_CONF"]["old"]["models_matched_ctm_inflow"]
    m_keys = [
        ("CycleAvg_4h_Const", "Cycle-avg 4 h"),
        ("CycleAvg_108s_Rolling", "Cycle-avg 108 s"),
        ("PointQueue", "Point-queue"),
        ("Newell_LTM", "Newell-LTM (fixed)"),
        ("Godunov_CTM", "Godunov-CTM"),
    ]
    y = np.arange(len(m_keys)); h = 0.34
    dv = [float(dev_f[k]["rmse_stopzone_daymean"]) for k, _ in m_keys]
    cv = [float(cnf_f[k]["rmse_stopzone_daymean"]) for k, _ in m_keys]
    c_ref = cv[0]
    ax.barh(y - h / 2, dv, height=h, color=C_NAVY, alpha=0.88, label="May 1–18 (28 app.-days)")
    ax.barh(y + h / 2, cv, height=h, color=C_TEAL, alpha=0.90, label="May 21–31 (18 app.-days)")
    for i, (k, lb) in enumerate(m_keys):
        pct = 100.0 * (cv[i] - c_ref) / c_ref
        tag = f"{cv[i]:.3f} ({pct:+.1f}%)" if i > 0 else f"{cv[i]:.3f} (ref)"
        ax.text(max(dv[i], cv[i]) + 0.014, i, tag, va="center", fontsize=4.6, color=C_SLATE, fontweight="bold" if i == 4 else "normal")
    add_series_rows(
        fn, rows, "1e", "dev_may01_18", [k for k, _ in m_keys], dv,
        auxs=[
            f"link_avg={dev_f[k]['rmse_link_daymean']:.4f};old_stop={dev_old[k]['rmse_stopzone_daymean']:.4f};old_link={dev_old[k]['rmse_link_daymean']:.4f}"
            for k, _ in m_keys
        ],
        unit="rmse_occ",
    )
    add_series_rows(
        fn, rows, "1e", "conf_may21_31", [k for k, _ in m_keys], cv,
        auxs=[
            f"pct={100.0*(cv[i]-c_ref)/c_ref:+.2f};r={cnf_f[k]['pearson_r_stopzone']:.4f};link_avg={cnf_f[k]['rmse_link_daymean']:.4f};old_stop={cnf_old[k]['rmse_stopzone_daymean']:.4f};old_link={cnf_old[k]['rmse_link_daymean']:.4f}"
            for i, (k, _) in enumerate(m_keys)
        ],
        unit="rmse_occ",
    )
    ax.set_yticks(y); ax.set_yticklabels([lb for _, lb in m_keys], fontsize=5.0)
    ax.invert_yaxis(); ax.set_xlim(0, 1.24)
    ax.set_xlabel(r"10-s stop-zone RMSE ($\min(1, Q/K_{\mathrm{zone}})$ or terminal cell)")
    ax.set_title("Five-model stop-zone RMSE (matched CTM inflow; fixed LTM)", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.35)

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
        real_r = float(cell["real_sh_b"])
        ctrl_r = float(cell["placebo_sh_b"])
        sh_pct = 100.0 * real_r
        if cell["n_real"] >= 15 and cell["n_placebo"] >= 15:
            z[sow_idx[float(sb[0])], phi_idx[float(pb[0])]] = sh_pct
        gx.append(f"{pb[0]}-{pb[1]}|{sb[0]}-{sb[1]}")
        gy.append(sh_pct)
        rr_str = f"{float(cell['excess_ratio']):.3f}" if ctrl_r > 0.0 else "NA_zero_ctrl"
        gaux.append(f"n_inc={cell['n_real']};n_ctrl={cell['n_placebo']};inc_rate={real_r:.4f};ctrl_rate={ctrl_r:.4f};rr={rr_str}")
    add_series_rows(fn, rows, "2a", "ca_5m_phase_grid", gx, gy, auxs=gaux, unit="percent")

    cmap2 = LinearSegmentedColormap.from_list("ca_sh", ["#F8FAFC", "#CCFBF1", "#2DD4BF", "#0F766E", "#134E4A"])
    im = ax.pcolormesh(np.array(phi_edges), np.array(sow_edges), np.ma.masked_invalid(z), cmap=cmap2, vmin=0.0, vmax=12.0, shading="flat")
    sc = np.linspace(0.0, 0.85, 200)
    ax.plot(1.0 - sc, sc, color=C_CORAL, lw=1.7, label=r"Shadow boundary ($\Psi = 1$)")
    ax.axvline(1.0, color=C_NAVY, lw=1.4, ls="--", label=r"Clearance reach ($\Phi = 1$)")
    ax.text(0.62, 0.52, "Shadow\nwedge", color=C_CORAL, fontsize=5.1, fontweight="bold", ha="center")
    ax.text(1.62, 0.38, "Supercritical\n($\\Phi \\geq 1$)", color=C_NAVY, fontsize=5.0, fontweight="bold", ha="center")
    ax.text(0.97, 0.96, "Cropped view ($\\Phi \\leq 2.2$, $s/w \\leq 0.85$; bins may cross edge,\n$n \\geq 15$/group; $\\Phi \\in [3, 100)$: 35.65% inc., 34.37% ctrl)", transform=ax.transAxes,
            ha="right", va="top", fontsize=3.70, color=C_SLATE,
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec=C_LGRAY, alpha=0.94))
    cb = fig.colorbar(im, ax=ax, fraction=0.048, pad=0.03)
    cb.set_label("Broad shadow rate (%)", fontsize=5.4); cb.ax.tick_params(labelsize=5.0)
    ax.set_xlim(0.0, 2.2); ax.set_ylim(0.0, 0.85)
    ax.set_xlabel(r"Dimensionless blockage reach $\Phi = s\Delta / L$")
    ax.set_ylabel(r"Wave-speed ratio $s / w$")
    ax.set_title("California 5-min shadow proxy (cropped display)", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.55)

    sub_b = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, 1], wspace=0.35)
    months = ["2023-05", "2023-10", "2024-05", "2024-10", "2024-11"]
    m_lbls = ["23-05", "23-10", "24-05", "24-10", "24-11"]
    x = np.arange(len(months)); w = 0.34
    ax_b1 = fig.add_subplot(sub_b[0])
    panel_tag(ax_b1, "b", dx=-0.29, dy=1.10)
    r_w = [r2["h1_by_month"][m]["matched_real_only"]["wedges"]["shadow_wedge"] for m in months]
    p_w = [r2["h1_by_month"][m]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"] for m in months]
    r_unc = [100.0 * w_i["n_sh_b"] / w_i["n"] for w_i in r_w]
    p_unc = [100.0 * w_i["n_sh_b"] / w_i["n"] for w_i in p_w]
    ax_b1.bar(x - w / 2, r_unc, width=w, color=C_CORAL, alpha=0.90, label="Incident")
    ax_b1.bar(x + w / 2, p_unc, width=w, color=C_LGRAY, edgecolor=C_SLATE, lw=0.4, label="Comparison")
    for xi, rv, pv in zip(x, r_unc, p_unc):
        ax_b1.text(xi, max(rv, pv) + 0.16, f"{rv / max(1e-9, pv):.2f}×", ha="center", va="bottom", fontsize=4.35, fontweight="bold", color=C_CORAL)
    ax_b1.set_xticks(x); ax_b1.set_xticklabels(m_lbls, rotation=25, fontsize=4.9)
    ax_b1.set_ylim(0, 6.4); ax_b1.set_ylabel("Unconditional wedge shadow (%)")
    ax_b1.set_title("Unconditional wedge (crude ratio)", fontsize=5.9, pad=5)
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.55)
    add_series_rows(fn, rows, "2b", "wedge_uncond_incident", months, r_unc, auxs=[f"{w_i['n_sh_b']}/{w_i['n']}" for w_i in r_w], unit="percent")
    add_series_rows(fn, rows, "2b", "wedge_uncond_comparison", months, p_unc, auxs=[f"{w_i['n_sh_b']}/{w_i['n']}" for w_i in p_w], unit="percent")

    ax_b2 = fig.add_subplot(sub_b[1])
    r_cnd = [100 * r2["h1_by_month"][m]["matched_real_only"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    p_cnd = [100 * r2["h1_by_month"][m]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"]["sh_b_given_prop"] for m in months]
    ax_b2.plot(x, r_cnd, "o-", color=C_NAVY, lw=1.4, ms=3.4, label="Incident")
    ax_b2.plot(x, p_cnd, "s--", color=C_GRAY, lw=1.2, ms=3.0, label="Comparison")
    ax_b2.set_xticks(x); ax_b2.set_xticklabels(m_lbls, rotation=25, fontsize=4.9)
    ax_b2.set_ylim(35, 103); ax_b2.set_ylabel("Conditional P(shadow | prop.) (%)")
    ax_b2.set_title("Conditional post-end share", fontsize=6.2, pad=5)
    ax_b2.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.55)
    add_series_rows(fn, rows, "2b", "wedge_cond_incident", months, r_cnd, unit="percent")
    add_series_rows(fn, rows, "2b", "wedge_cond_comparison", months, p_cnd, unit="percent")

    # 2c: Visually separated by city temporal grain & proxy family
    sub_c = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[1, :], width_ratios=[6.0, 3.0, 1.35], wspace=0.22)
    pa_d = r1c["strictly_causal_past_only_baseline"]["paired_1to1_mcnemar_day_clustered"]
    pa_p, pa_sb, pa_sn = pa_d["prop_dm"], pa_d["sh_b_dm"], pa_d["sh_n_dm"]
    au_c = r1d["paired_1to1_combined"]

    ca_items = []
    for m in months:
        mr = r2["h1_by_month"][m]["matched_real_only"]
        mp = r2["h1_by_month"][m]["placebo_all_raw_excluded"]
        inc_p = sum(int(w_i["n_prop"]) for w_i in mr["wedges"].values())
        ctrl_p = sum(int(w_i["n_prop"]) for w_i in mp["wedges"].values())
        ca_items.append((f"Prop.\n{m[2:]}", 100.0 * inc_p / mr["n"], 100.0 * ctrl_p / mp["n"], inc_p / max(1, ctrl_p), f"{inc_p}/{ctrl_p}", C_NAVY))
    m11r, m11p = r2["h1_by_month"]["2024-11"]["matched_real_only"], r2["h1_by_month"]["2024-11"]["placebo_all_raw_excluded"]
    m11_n_inc = sum(int(w_i["n_sh_b"]) for w_i in m11r["wedges"].values())
    m11_n_ctrl = sum(int(w_i["n_sh_b"]) for w_i in m11p["wedges"].values())
    m11_rr_exact = m11_n_inc / max(1, m11_n_ctrl)
    ca_items.append(("Shadow\n24-11", 100.0 * m11_n_inc / m11r["n"], 100.0 * m11_n_ctrl / m11p["n"], m11_rr_exact, f"{m11_n_inc}/{m11_n_ctrl}", C_TEAL))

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
        ("austin_15m", "Austin (15-min speed, n=50)", 32.0, "15-min rate (%)", au_items),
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
            axc.text(k, max(rv, pv) + 0.025 * grp_ylim, f"{rr:.2f}×\n{note}", ha="center", va="bottom", fontsize=4.35, color=col, fontweight="bold")
        axc.set_xticks(xi); axc.set_xticklabels([it[0] for it in gitems], fontsize=4.6)
        axc.set_ylim(0, grp_ylim)
        axc.set_ylabel(grp_ylabel, fontsize=5.6)
        axc.set_title(grp_title, fontsize=5.8, pad=4)
        if si == 0:
            axc.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.55)
        add_series_rows(fn, rows, f"2c_{grp_tag}", "incident", [it[0].replace("\n", " ") for it in gitems], rvs, auxs=[f"rr={it[3]:.3f};{it[4].replace(chr(10),' ')}" for it in gitems], unit="percent")
        add_series_rows(fn, rows, f"2c_{grp_tag}", "comparison", [it[0].replace("\n", " ") for it in gitems], pvs, unit="percent")

    save_fig(fig, "Fig2")
    save_csv(fn, rows)


# ======================================================================================
# FIGURE 3: Sensor Aliasing, California Replay (Sharp 29-Missing Recall) & Trigger Flip
# ======================================================================================
def build_fig3() -> None:
    fn = "Source_Data_Fig3.csv"
    ng10 = load_json(EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    b1 = load_json(EV11 / "v11_b1_identity_and_stats_closure.json")
    v23_aud = load_json(EV23 / "v23_deterministic_audit.json")
    v25_aud = load_json(EV25 / "v25_zero_sim_and_readonly_audit.json")

    fig = plt.figure(figsize=(7.25, 5.75))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.05, 1.14], width_ratios=[1.04, 1.05], wspace=0.33, hspace=0.50)
    rows: list[list[Any]] = []

    # 3a: 6-m inductive loop errors + UDOT fixed-LTM sub-cycle correlation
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
    pt10_tp, pt10_fp = int(pt_md["10s"]["tp"]), int(pt_md["10s"]["fp"])
    lk10_tp, lk10_fp = int(lk_md["10s"]["tp"]), int(lk_md["10s"]["fp"])
    pt10_ppv = 100.0 * pt10_tp / (pt10_tp + pt10_fp)
    lk10_ppv = 100.0 * lk10_tp / (lk10_tp + lk10_fp)
    ax_a1.plot(xw, pt_fnr, "o-", color=C_CORAL, lw=1.5, ms=3.2, label="Peachtree washout FNR")
    ax_a1.plot(xw, lk_fnr, "s-", color=C_AMBER, lw=1.4, ms=3.0, label="Lankershim washout FNR")
    ax_a1.plot(xw, pt_fpr, "^--", color=C_NAVY, lw=1.15, ms=2.9, label="Peachtree occ. FPR (≥25%)")
    ax_a1.plot(xw, lk_fpr, "v--", color=C_TEAL, lw=1.15, ms=2.9, label="Lankershim occ. FPR (≥25%)")
    ax_a1.text(0.675, 0.72, f"10-s alarm PPV: PT {pt10_ppv:.1f}% ({pt10_tp}/{pt10_tp+pt10_fp}),\nLK {lk10_ppv:.1f}% ({lk10_tp}/{lk10_tp+lk10_fp:,}); FNR <0.4%\n(PT 0/76, LK 1/274; PT 300 s NA)", transform=ax_a1.transAxes, ha="center", va="center", fontsize=3.85, color=C_SLATE, bbox=dict(boxstyle="round,pad=0.12", fc="white", ec=C_LGRAY, alpha=0.95))
    ax_a1.set_xticks(xw); ax_a1.set_xticklabels(wins); ax_a1.set_ylim(-4, 78)
    ax_a1.set_xlabel("Inductive-loop aggregation bin")
    ax_a1.set_ylabel("Error rate (%)")
    ax_a1.set_title("Six-meter loop: occupancy-rule FPR vs washout FNR", pad=4)
    ax_a1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.35)
    add_series_rows(fn, rows, "3a_ngsim", "peachtree_washout_fnr", wins, pt_fnr, unit="percent")
    add_series_rows(fn, rows, "3a_ngsim", "lankershim_washout_fnr", wins, lk_fnr, unit="percent")
    add_series_rows(fn, rows, "3a_ngsim", "peachtree_occ_fpr", wins, pt_fpr,
                    auxs=[f"ppv_10s={pt10_ppv:.2f}% ({pt10_tp}/{pt10_tp+pt10_fp})" if w == "10s" else "" for w in wins], unit="percent")
    add_series_rows(fn, rows, "3a_ngsim", "lankershim_occ_fpr", wins, lk_fpr,
                    auxs=[f"ppv_10s={lk10_ppv:.2f}% ({lk10_tp}/{lk10_tp+lk10_fp})" if w == "10s" else "" for w in wins], unit="percent")
    add_series_rows(fn, rows, "3a_ngsim_10s_ppv", "alarm_ppv_10s", ["peachtree", "lankershim"], [pt10_ppv, lk10_ppv],
                    auxs=[f"tp={pt10_tp};fp={pt10_fp};alarms={pt10_tp+pt10_fp}", f"tp={lk10_tp};fp={lk10_fp};alarms={lk10_tp+lk10_fp}"], unit="percent")

    ax_a2 = fig.add_subplot(sub_a[1])
    cons_f = v25_aud["udot_ltm_self_contained_audit"]["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]
    cons_o = v25_aud["udot_ltm_self_contained_audit"]["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["old"]["models_matched_ctm_inflow"]
    m_ord = [("CycleAvg_4h_Const", "CA-4h"), ("CycleAvg_108s_Rolling", "CA-108s"), ("PointQueue", "PQ"), ("Newell_LTM", "LTM*"), ("Godunov_CTM", "CTM")]
    r_vals = [float(cons_f[k]["pearson_r_stopzone"]) for k, _ in m_ord]
    xm = np.arange(len(m_ord))
    ax_a2.bar(xm, r_vals, width=0.58, color=[C_LGRAY, C_GRAY, C_BLUE, C_TEAL, C_NAVY], alpha=0.90)
    ax_a2.axhline(0, color=C_SLATE, lw=0.6)
    for i, rv in enumerate(r_vals):
        ax_a2.text(i, max(0.02, rv + 0.03), f"{rv:.2f}", ha="center", va="bottom", fontsize=4.6, fontweight="bold", color=C_SLATE)
    ax_a2.set_xticks(xm); ax_a2.set_xticklabels([lb for _, lb in m_ord], fontsize=5.1)
    ax_a2.set_ylim(-0.10, 0.78); ax_a2.set_ylabel("UDOT $r$")
    ax_a2.set_title("Sub-cycle correlation under matched inflow (*fixed LTM)", fontsize=5.8, pad=3)
    add_series_rows(
        fn, rows, "3a_udot", "pearson_r_stopzone", [k for k, _ in m_ord], r_vals,
        auxs=[f"old_r={cons_o[k]['pearson_r_stopzone']:.4f}" for k, _ in m_ord], unit="pearson_r",
    )

    # 3b: California 10-min replay named ladder + sharp 2^M bounds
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
        m_cens = int(lad["Info-2_realtime_detector_only"]["by_eval_month"][em]["n_censored"])
        ax.errorbar(xr + off, ys, yerr=[[y - l for y, l in zip(ys, blo)], [h - y for y, h in zip(ys, bhi)]], fmt=mk, color=col, lw=1.4, ms=3.4, capsize=2.0, label=f"HGB ({em}, M={m_cens})")
        add_series_rows(fn, rows, "3b", f"hgb_{em}", [lb.replace("\n", " ") for _, lb in rungs], ys, blo, bhi, [f"ece={lad[k]['by_eval_month'][em]['hgb_ece_observable']};M_cens={m_cens}" for k, _ in rungs], unit="auroc")
    ax.axvline(2.5, color=C_GRAY, lw=0.75, ls=":")
    ax.axvline(3.5, color=C_CORAL, lw=0.9, ls="--")
    ax.text(1.05, 0.562, "Issue-time inputs", ha="center", fontsize=4.6, color=C_TEAL, fontweight="bold")
    ax.text(3.00, 0.562, "Catalog", ha="center", fontsize=4.35, color=C_SLATE, fontweight="bold")
    ax.text(4.55, 0.562, "Hindsight\nreference", ha="center", fontsize=4.6, color=C_CORAL, fontweight="bold")
    i2_11 = lad["Info-2_realtime_detector_only"]["by_eval_month"]["2024-11"]
    ax.annotate(
        f"Live det.: {i2_11['hgb_auroc_observable']:.4f}\n[{i2_11['hgb_auroc_sharp_bounds'][0]:.4f}, {i2_11['hgb_auroc_sharp_bounds'][1]:.4f}]",
        xy=(2.06, i2_11["hgb_auroc_observable"]), xytext=(0.04, 0.720),
        fontsize=4.45, fontweight="bold", color=C_NAVY,
        arrowprops=dict(arrowstyle="->", color=C_NAVY, lw=0.75),
    )
    ax.set_xticks(xr); ax.set_xticklabels([lb for _, lb in rungs], fontsize=4.7)
    ax.set_ylim(0.55, 0.90); ax.set_ylabel("Fixed-model AUROC (sharp bounds)")
    ax.set_title("California 10-min retrospective information ladder", pad=5)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.65)

    # 3c: Same-information 2x2 conformal comparison + SHARP 29-missing deterministic recall bounds
    sub_c = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 0], height_ratios=[1.05, 1.05], hspace=0.68)
    ax_c1 = fig.add_subplot(sub_c[0])
    ax_c2 = fig.add_subplot(sub_c[1])
    panel_tag(ax_c1, "c", dx=-0.12, dy=1.24)
    cf = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]
    c11 = cf["Info-2_realtime_detector_only"]["2024-11"]
    dm = c11["online_aci_delayed_mondrian"]
    d_mrg = c11["online_aci_delayed_marginal"]
    st_mrg = c11["static_split_conformal"]["naive_marginal"]
    st_mon = c11["static_split_conformal"]["mondrian_class_conditional"]
    ca_aud23 = v23_aud["california_nov2024_2x2_conformal_recall_audit"]["arms"]
    ca_bnd24 = v25_aud["california_29_missing_joint_and_marginal_bounds"]["variants"]

    arms_2x2 = [
        ("static_unstrat", "Static\nunstrat.", st_mrg),
        ("delayed_unstrat", "Delayed\nunstrat.", d_mrg),
        ("static_mondrian", "Static\nMondrian", st_mon),
        ("delayed_mondrian", "Delayed\nMondrian", dm),
    ]
    x4 = np.arange(len(arms_2x2))
    w4 = 0.25
    m_cov = [100.0 * float(a["marginal_coverage"]) for _, _, a in arms_2x2]
    p_cov = [100.0 * float(a["positive_coverage"]) for _, _, a in arms_2x2]
    n_cov = [100.0 * float(a["negative_coverage"]) for _, _, a in arms_2x2]
    s1_rec = [float(ca_aud23[k]["reconstructed_singleton_alarm_recall_pct"]) for k, _, _ in arms_2x2]
    pos_01 = [int(ca_aud23[k]["reconstructed_pos_in_ambiguous_01_int"]) for k, _, _ in arms_2x2]
    rec_lo = [ca_bnd24[k]["sharp_lower_recall_pct"] if k in ca_bnd24 else None for k, _, _ in arms_2x2]
    rec_hi = [ca_bnd24[k]["sharp_upper_recall_pct"] if k in ca_bnd24 else None for k, _, _ in arms_2x2]

    ax_c1.axhline(90.0, color=C_SLATE, lw=0.75, ls="--")
    ax_c1.bar(x4 - w4, m_cov, width=w4 * 0.90, color=C_TEAL, alpha=0.88, label="Marginal cov.")
    ax_c1.bar(x4, p_cov, width=w4 * 0.90, color=C_CORAL, alpha=0.92, label="Pos. set cov.")
    ax_c1.bar(x4 + w4, s1_rec, width=w4 * 0.90, color=C_NAVY, alpha=0.92, label="{1} alarm recall")
    for xi, (pv, rv, rlo, rhi) in enumerate(zip(p_cov, s1_rec, rec_lo, rec_hi)):
        if rlo is not None and rhi is not None:
            ax_c1.errorbar([xi + w4], [rv], yerr=[[rv - rlo], [rhi - rv]], fmt="none", ecolor="#0F172A", lw=0.9, capsize=1.8, zorder=5)
        ax_c1.text(xi, pv + (3.2 if pv > 50.0 else 2.5), f"{pv:.1f}%", ha="center", va="bottom", fontsize=4.1, fontweight="bold", color=C_CORAL)
        ax_c1.text(xi + w4 + 0.04, (rhi if rhi is not None else rv) + 2.5, f"{rv:.1f}%", ha="center", va="bottom", fontsize=4.0, fontweight="bold", color=C_NAVY)
    ca_jnt25 = v25_aud["california_29_missing_joint_and_marginal_bounds"]["joint_same_completion_diff_pp"]
    ax_c1.text(
        0.50, 0.99,
        f"29-missing sharp recall bounds: static 39.5–40.5% vs delayed 36.2–37.1% (+2.38 pp marg.; joint +{ca_jnt25['min_pp']:.2f} to +{ca_jnt25['max_pp']:.2f} pp)",
        transform=ax_c1.transAxes, ha="center", va="top", fontsize=3.20, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.10", fc="white", ec=C_LGRAY, alpha=0.94),
    )
    ax_c1.set_xticks(x4); ax_c1.set_xticklabels([lb for _, lb, _ in arms_2x2], fontsize=4.55)
    ax_c1.set_ylim(0, 174); ax_c1.set_yticks([0, 25, 50, 75, 100]); ax_c1.set_ylabel("Rate (%)")
    ax_c1.set_title("California 2024-11: set coverage vs singleton {1} recall", fontsize=5.80, pad=3)
    ax_c1.legend(loc="upper center", bbox_to_anchor=(0.50, 0.875), ncol=3, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=3.95, handlelength=0.85, columnspacing=0.50)

    add_series_rows(fn, rows, "3c_conformal_2x2", "marginal_cov_2x2", [k for k, _, _ in arms_2x2], m_cov,
                    auxs=[f"n_obs={a['n_observable']};empty_obs={100*a['empty_set_rate']:.2f}%;empty_all={100*a['all_issued_sets']['empty_set_rate']:.2f}%" for _, _, a in arms_2x2], unit="percent")
    add_series_rows(fn, rows, "3c_conformal_2x2", "positive_cov_2x2", [k for k, _, _ in arms_2x2], p_cov,
                    auxs=[f"ppv_s1={100*a['singleton_pos_ppv']:.2f}%" if a.get("singleton_pos_ppv") is not None else "ppv_s1=NA" for _, _, a in arms_2x2], unit="percent")
    add_series_rows(fn, rows, "3c_conformal_2x2", "negative_cov_2x2", [k for k, _, _ in arms_2x2], n_cov,
                    auxs=[f"s1_cnt={a['singleton_pos_count']};abstain_obs={100*a['ambiguous_two_label_rate']:.2f}%" for _, _, a in arms_2x2], unit="percent")
    add_series_rows(
        fn, rows, "3c_conformal_2x2", "singleton_recall_2x2",
        [k for k, _, _ in arms_2x2], s1_rec,
        ci_los=["" if v is None else v for v in rec_lo],
        ci_his=["" if v is None else v for v in rec_hi],
        auxs=[
            (f"tp={ca_aud23[k]['reconstructed_singleton_tp_int']}/{ca_aud23[k]['singleton_pos_obs_count']};"
             + (f"sharp29=[{ca_bnd24[k]['sharp_lower_fraction']},{ca_bnd24[k]['sharp_upper_fraction']}];h_miss={ca_bnd24[k]['h_missing_in_single1']}" if k in ca_bnd24 else "unstrat"))
            for k, _, _ in arms_2x2
        ],
        unit="percent",
    )
    add_series_rows(fn, rows, "3c_conformal_2x2", "pos_in_ambiguous_01_2x2", [k for k, _, _ in arms_2x2], pos_01,
                    auxs=[f"of_1248_pos;covered={ca_aud23[k]['reconstructed_pos_covered_int']}" for k, _, _ in arms_2x2], unit="positives")
    add_series_rows(
        fn, rows, "3c_joint_recall_diff_29missing", "static_minus_delayed_same_completion_pp",
        ["min_joint_diff", "max_joint_diff"],
        [float(ca_jnt25["min_pp"]), float(ca_jnt25["max_pp"])],
        auxs=[
            f"frac={ca_jnt25['min_fraction']};strictly_pos_all_2p29={ca_jnt25['strictly_positive_for_all_joint_completions']}",
            f"frac={ca_jnt25['max_fraction']};marg_disjoint_pp={v25_aud['california_29_missing_joint_and_marginal_bounds']['marginal_disjoint_gap_pp']:.2f}",
        ],
        unit="percentage_points",
    )

    tr_d = dm["daily_trace"]
    days = [int(xd["day"]) for xd in tr_d]
    cov_d = [100 * float(xd["marginal_cov"]) for xd in tr_d]
    pos_d = [100 * float(xd["pos_cov"]) for xd in tr_d]
    amb_d = [100 * float(xd["ambiguous_rate_all_issued"]) for xd in tr_d]
    ax_c2.axhline(90.0, color=C_SLATE, lw=0.75, ls="--", label="Target (90%)")
    ax_c2.plot(days, cov_d, "o-", color=C_TEAL, lw=1.25, ms=2.0, label=f"Delayed Mond. marg. ({100*dm['marginal_coverage']:.2f}%)")
    ax_c2.plot(days, pos_d, "s:", color=C_NAVY, lw=0.95, ms=1.8, alpha=0.88, label=f"Delayed Mond. pos. ({100*dm['positive_coverage']:.2f}%)")
    ax_c2.fill_between(days, 0, amb_d, color=C_AMBER, alpha=0.20, label=f"Abstention {{0,1}} ({100*dm['all_issued_sets']['ambiguous_two_label_rate']:.1f}%)")
    ax_c2.set_xlim(1, max(days)); ax_c2.set_ylim(0, 108)
    ax_c2.set_xlabel("Day of November 2024 (13,969 forecasts; 29 censored)")
    ax_c2.set_ylabel("Daily rate (%)")
    ax_c2.legend(loc="lower right", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=3.95, handlelength=0.9, columnspacing=0.45)
    add_series_rows(fn, rows, "3c", "marginal_cov", days, cov_d, unit="percent")
    add_series_rows(fn, rows, "3c", "positive_cov", days, pos_d, unit="percent")
    add_series_rows(fn, rows, "3c", "abstention_01", days, amb_d, unit="percent")

    # 3d: Clean same-domain split (California PPV frontier + SLC trigger-conditional B_A sign flip)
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
        ax_d1.annotate(f"{av:.2f}", xy=(xa, yp), xytext=(xa, yp + 2.8), fontsize=4.25, color=C_NAVY, ha="center")
    ax_d1.set_ylim(0, 44); ax_d1.set_xlabel("Abstention {0,1} rate (%)")
    ax_d1.set_ylabel("{1} PPV (%)")
    ax_d1.set_title("California 2024-11 {1} precision frontier", fontsize=6.1, pad=3)
    ax_d1.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.15)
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
        fontsize=4.15,
        color=C_CORAL,
        fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec=C_LGRAY, alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=C_CORAL, lw=0.65, connectionstyle="arc3,rad=-0.22"),
    )
    ax_d2.set_xticks(xt); ax_d2.set_xticklabels([lb for _, _, lb in t_show], fontsize=4.45)
    ax_d2.set_ylim(-62, 118)
    ax_d2.set_ylabel("Saved / acted\n(veh-h)")
    ax_d2.set_title("SLC simulation: trigger-conditional $B_A$ vs pool avg.", fontsize=5.7, pad=3)
    ax_d2.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.25)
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

    def draw_city_osm_panel(
        ax_m: Any,
        edges: dict[str, np.ndarray],
        juncs: dict[str, tuple[float, float]],
        storage_map: dict[str, float],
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

        bg_segs, mon_segs, mon_vals = [], [], []
        for eid, pts in edges.items():
            p2 = tx(pts)
            if eid in storage_map:
                mon_segs.append(p2)
                mon_vals.append(float(storage_map[eid]))
            else:
                bg_segs.append(p2)

        ax_m.set_facecolor("#F8FAFC")
        for sp_ax in ax_m.spines.values():
            sp_ax.set_visible(True); sp_ax.set_color(C_LGRAY); sp_ax.set_linewidth(0.55)
        if bg_segs:
            ax_m.add_collection(LineCollection(bg_segs, colors="#CBD5E1", linewidths=0.45, alpha=0.80, zorder=1))
        if mon_segs:
            v_arr = np.array(mon_vals, dtype=float)
            order = np.argsort(v_arr)
            s_ord = [mon_segs[k] for k in order]
            v_ord = v_arr[order]
            lws = 1.05 + 2.25 * np.clip(v_ord * 1.45, 0.0, 1.0)
            lc = LineCollection(s_ord, cmap=OCC_CMAP, norm=Normalize(0.0, 0.65), linewidths=lws, capstyle="round", zorder=3)
            lc.set_array(v_ord)
            ax_m.add_collection(lc)
        if blk_eid in edges:
            bpts = tx(edges[blk_eid])
            mid = bpts[len(bpts) // 2]
            ax_m.scatter([mid[0]], [mid[1]], s=38, color="#991B1B", marker="X", edgecolor="white", lw=0.65, zorder=7)
        for mjid in meter_jids:
            if mjid in juncs:
                mx, my = tx_pt(juncs[mjid])
                ax_m.scatter([mx], [my], s=34, color=C_NAVY, marker="*", edgecolor="white", lw=0.45, zorder=7)
        ax_m.set_xlim(*xlim); ax_m.set_ylim(*ylim)
        ax_m.set_xticks([]); ax_m.set_yticks([])
        ax_m.set_title(title, fontsize=5.85, pad=4)
        dx, dy = xlim[1] - xlim[0], ylim[1] - ylim[0]
        for fx, fy, txt, col in labels:
            ax_m.text(xlim[0] + fx * dx, ylim[0] + fy * dy, txt, fontsize=4.5, fontweight="bold", color=col,
                      ha="center", va="center", bbox=dict(boxstyle="round,pad=0.13", fc="white", ec="none", alpha=0.82), zorder=8)
        sx0, sy0 = xlim[0] + 0.05 * dx, ylim[0] + 0.08 * dy
        ax_m.plot([sx0, sx0 + scale_m], [sy0, sy0], color="#0F172A", lw=1.6, zorder=9)
        ax_m.text(sx0 + scale_m / 2, sy0 + 0.035 * dy, f"{scale_m} m", ha="center", va="bottom", fontsize=4.7, fontweight="bold", color="#0F172A")

    # 4a: 3 real OSM corridors (explicitly labeled simulated / assumed demand per Astra §17)
    sub_a = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[0], wspace=0.07)
    a1, a2, a3 = fig.add_subplot(sub_a[0]), fig.add_subplot(sub_a[1]), fig.add_subplot(sub_a[2])
    panel_tag(a1, "a", dx=-0.08, dy=1.14)
    fig.text(0.50, 0.968, "Simulated corridors on real OpenStreetMap geometry (assumed peak demand)", ha="center", va="top", fontsize=6.2, fontweight="bold", color="#334155")
    draw_city_osm_panel(a1, slc_e, slc_j, slc_sp, True, *get_bounds(slc_e, list(slc_sp), True, 180, 220), "SLC: 700 E (402 m, 0%; sim., assumed demand)", 400, "1294636794", ["GS_cluster_1571999247_83630614", "GS_cluster_1571999274_83547463"], [(0.52, 0.88, "700 E (SB ->)", C_SLATE), (0.50, 0.22, "500 E bypass", C_TEAL), (0.76, 0.64, "Blockage (X)", "#991B1B")])
    draw_city_osm_panel(a2, par_e, par_j, par_sp, False, *get_bounds(par_e, list(par_sp), False, 120, 140), "Paris: St-Germain (202 m, 0%; sim.)", 200, "204056319#0", ["joinedS_25183389_367505", "cluster_2496113388_24983568_24983651_5904976363"], [(0.50, 0.88, "Bd St-Germain (EB ->)", C_SLATE), (0.58, 0.20, "Bd St-Michel", C_SLATE), (0.73, 0.66, "Blockage (X)", "#991B1B")])
    draw_city_osm_panel(a3, bcn_e, bcn_j, bcn_sp, False, *get_bounds(bcn_e, list(bcn_sp), False, 150, 160), "BCN: València (151 m, 20%; sim.)", 300, "525638418", ["cluster_301572306_301572951_71643537", "30243323"], [(0.50, 0.90, "C. de València (EB ->)", C_SLATE), (0.52, 0.74, "Rosselló bypass", C_TEAL), (0.78, 0.44, "Blockage (X)", "#991B1B")])
    sm_c = plt.cm.ScalarMappable(cmap=OCC_CMAP, norm=Normalize(0.0, 0.65))
    cax = fig.add_axes([0.922, 0.70, 0.011, 0.175])
    cb4 = fig.colorbar(sm_c, cax=cax, extend="max")
    cb4.set_label("Sim. mean storage (≥0.65 sat.)", fontsize=4.35); cb4.ax.tick_params(labelsize=4.45)
    a3.text(0.98, 0.03, "Grey: zero-mean / unmonitored\nBlue: monitored low storage", transform=a3.transAxes, ha="right", va="bottom", fontsize=3.75, color=C_SLATE, bbox=dict(boxstyle="round,pad=0.10", fc="white", ec=C_LGRAY, alpha=0.92))
    for ctag, sbk in (("slc_700e_main", slc_sp), ("paris_bsg_main", par_sp), ("barcelona_div20", bcn_sp)):
        eids = sorted(sbk)
        add_series_rows(fn, rows, "4a", ctag, eids, [float(sbk[e]) for e in eids], auxs=["mean_5seed_96step_t0p180_to_tcp300_real_map_assumed_demand"] * len(eids), unit="mean_storage_fraction_0_to_1")

    # 4b: Exact movement-level Varaiya & Gregoire vs upstream metering (explicit seed counts)
    p20_path = EV20 / "v20_paris_danton_fix_summary.json"
    p20_data = load_json(p20_path) if p20_path.exists() else None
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
        ("Varaiya_2013_MP_Exact", "v10", "Varaiya (uninf., n=20)", "#EF4444"),
        ("Varaiya_2013_MP_IncAware_Exact", "v10", "Varaiya (inc.-aware, n=20)", "#991B1B"),
        ("Gregoire_2015_CA_BP_Exact", "v10", "Grégoire (uninf., n=20)", "#F59E0B"),
        ("Gregoire_2015_CA_BP_IncAware_Exact", "v10", "Grégoire (inc.-aware, n=20)", "#B45309"),
        ("SA_WH", "v8", "Soft hold (n=20; 0% Par/SLC n=30)", C_NAVY),
        ("Upstream_FixedHold", "v8_fh", "Fixed hold (n=20)", C_TEAL),
        ("Upstream_NoHold", "v8_nh", "No-hold (post-hoc, n=20)", C_PURPLE),
    ]
    xg = np.arange(len(groups)); bw = 0.108
    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    for bi, (pk, src, lbl, col) in enumerate(bar_specs):
        offs = (bi - 3.0) * bw
        vals, elo, ehi = [], [], []
        sx, sy, slo, shi, saux = [], [], [], [], []
        for gl, scen, sm10, bk8 in groups:
            arm_aux = ""
            if src == "v10":
                if scen == "paris_bsg_osm" and p20_data is not None:
                    px = p20_data["p10_fixed360_20seed"][sm10]["policies"][pk]
                    v, ci = float(px["pct_mean"]), [float(z) for z in px["pct_ci95"]]
                    arm_aux = "danton_turn_included=True;n_seeds=20;boot=10000"
                else:
                    px = t2a[scen][sm10]["policies"][pk]["pos_excess_vehh"]
                    v, ci = float(px["pct_change_of_mean"]), [float(z) for z in px["pct_change_pct_boot_95ci"]]
                    arm_aux = "n_seeds=20;boot=10000"
            elif src == "v8":
                pv = rb[bk8]["policies"][pk]["common_od_vs_baseline"]
                v, ci = float(pv["ens_pct"]), [float(z) for z in pv["ens_pct_ci95"]]
                ns = int(rb[bk8]["policies"][pk].get("n_seeds", rb[bk8]["policies"][pk].get("n", 30 if sm10 == "main_b0" and scen != "barcelona_eixample_osm" else 20)))
                arm_aux = f"mode=frozen_symmetric;n_seeds={ns};boot=4000"
            elif src == "v8_fh":
                if "Upstream_FixedHold" in rb[bk8]["policies"]:
                    pv = rb[bk8]["policies"]["Upstream_FixedHold"]["common_od_vs_baseline"]
                    v, ci = float(pv["ens_pct"]), [float(z) for z in pv["ens_pct_ci95"]]
                    ns = int(rb[bk8]["policies"]["Upstream_FixedHold"].get("n_seeds", rb[bk8]["policies"]["Upstream_FixedHold"].get("n", 20)))
                    arm_aux = f"mode=fixed_hold;n_seeds={ns};boot=4000"
                elif scen == "slc_700e_sb_osm" and sm10 == "main_b0":
                    px = st["v10_r2"]["v10_2b_matched_policy_ppv"]["b0_0pct"]["Upstream_FixedHold__frozen"]["tp_d360_vs_base_vehh"]
                    v, ci = float(px["pct_change_of_mean"]), [float(z) for z in px["pct_change_pct_boot_95ci"]]
                    arm_aux = "mode=fixed_hold;n_seeds=20;boot=10000"
                else:
                    v, ci = np.nan, [np.nan, np.nan]
            else:
                if "Upstream_NoHold" in rb[bk8]["policies"]:
                    pv = rb[bk8]["policies"]["Upstream_NoHold"]["common_od_vs_baseline"]
                    v, ci = float(pv["ens_pct"]), [float(z) for z in pv["ens_pct_ci95"]]
                    ns = int(rb[bk8]["policies"]["Upstream_NoHold"].get("n_seeds", rb[bk8]["policies"]["Upstream_NoHold"].get("n", 20)))
                    arm_aux = f"mode=posthoc_no_hold;n_seeds={ns};boot=4000"
                else:
                    v, ci = np.nan, [np.nan, np.nan]
            vals.append(v); elo.append(v - ci[0] if np.isfinite(v) else np.nan); ehi.append(ci[1] - v if np.isfinite(v) else np.nan)
            if np.isfinite(v):
                sx.append(f"{gl.replace(chr(10),' ')} ({pk})"); sy.append(v); slo.append(ci[0]); shi.append(ci[1]); saux.append(arm_aux)
        m_ok = np.isfinite(vals)
        ax.bar(xg[m_ok] + offs, np.array(vals)[m_ok], width=bw * 0.90, color=col, alpha=0.90, label=lbl, yerr=[np.array(elo)[m_ok], np.array(ehi)[m_ok]], error_kw=dict(lw=0.60, capsize=1.1, ecolor="#1E293B"))
        add_series_rows(fn, rows, "4b", pk, sx, sy, slo, shi, saux, unit="pct_vs_fixed")
    ax.set_xticks(xg); ax.set_xticklabels([g[0] for g in groups], fontsize=5.1)
    ax.set_ylim(-68, 125); ax.set_ylabel("Full-demand delay change vs fixed (%)")
    ax.set_title("Movement-level pressure (n=20) vs upstream metering (360-s closure; blanks = not run)", pad=5)
    ax.legend(loc="upper left", ncol=4, frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=3.90, columnspacing=0.50, handlelength=1.0)

    # Bottom row: 4c (BCN 2x2 factorial), 4d (BCN 2L/3L/4L lanes), 4e (SLC movement equity)
    sub_bot = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[2], width_ratios=[1.12, 0.96, 1.05], wspace=0.35)

    ax = fig.add_subplot(sub_bot[0])
    panel_tag(ax, "c", dx=-0.20, dy=1.13)
    bcn_cells = [
        ("d1350_P_old_b0", "1,350\nFixed exit", "d1350_FixedExit_b0"),
        ("d1875_P_old_b0", "1,875\nFixed exit", "d1875_FixedExit_b0"),
        ("d1350_P_new_b0", "1,350\nState exit", "d1350_StateExit_b0"),
        ("d1875_P_new_b0", "1,875\nState exit", "d1875_StateExit_b0"),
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
        vs = [float(c2["cells"][ck]["arms"][ak]["pct_mean"]) for ck, _, _ in bcn_cells]
        los = [float(c2["cells"][ck]["arms"][ak]["pct_ci95"][0]) for ck, _, _ in bcn_cells]
        his = [float(c2["cells"][ck]["arms"][ak]["pct_ci95"][1]) for ck, _, _ in bcn_cells]
        ax.bar(xe + off, vs, width=bwe * 0.90, color=acol, alpha=0.90, label=albl, yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]], error_kw=dict(lw=0.55, capsize=1.0, ecolor="#0F172A"))
        add_series_rows(fn, rows, "4c", ak, [csv_lb for _, _, csv_lb in bcn_cells], vs, los, his, [f"cap={c2['cells'][ck]['arms'][ak]['safety_cap_exits']}/20" for ck, _, _ in bcn_cells], unit="pct_vs_fixed")
    ax.set_xticks(xe); ax.set_xticklabels([lb for _, lb, _ in bcn_cells], fontsize=4.55)
    ax.set_ylim(-14, 34.5)
    ax.set_ylabel("Delay change (%, 0% byp.)")
    ax.set_title("Barcelona demand × bundle (n=800)", fontsize=5.8, pad=4)
    ax.legend(loc="upper right", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.25)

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
    ax.set_xticks(xf); ax.set_xticklabels([lb for _, lb in lanes_ord], fontsize=4.65)
    ax.set_ylabel("Delay change (%, 0% byp.)")
    ax.set_title("Barcelona by blocked lanes (n=100)", fontsize=5.8, pad=4)
    ax.legend(loc="upper right", ncol=2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.25)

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
    s_b0_ref = sim_all.get("b0_SA_WH_Dir_Causal__Delayed_ACI_Ref_1", {}).get("classes", {})
    s_b0_alw = sim_all.get("b0_SA_WH_Dir_Causal__Always_Meter", {}).get("classes", {})
    s_b20_ref = sim_all.get("b20_SA_WH_Dir_Causal__Delayed_ACI_Ref_1", {}).get("classes", {})
    s_b20_alw = sim_all.get("b20_SA_WH_Dir_Causal__Always_Meter", {}).get("classes", {})
    ys = np.arange(len(sg_map))
    ax.axvline(0, color=C_SLATE, lw=0.75, ls="--")
    for sk_name, sdict, dy_off, col, mk, lbl in (
        ("b0_dir_ref_aci_sim", s_b0_ref, -0.27, C_NAVY, "o", "0% Ref {1} (2/5)"),
        ("b0_dir_always_sim", s_b0_alw, -0.09, C_BLUE, "s", "0% Always (1/5)"),
        ("b20_dir_ref_aci_sim", s_b20_ref, +0.09, C_AMBER, "^", "20% Ref {1} (3/6)"),
        ("b20_dir_always_sim", s_b20_alw, +0.27, C_TEAL, "D", "20% Always (5/6)"),
    ):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for yi, (k, lb) in enumerate(sg_map):
            if k not in sdict:
                continue
            cd = sdict[k]
            dm_v = float(cd["pct_mean"])
            m_lo, m_hi = [float(z) for z in cd["marginal_ci95_pct"]]
            sim_lo, sim_hi = [float(z) for z in cd["simultaneous_max_t_ci95_pct"]]
            ax.plot([sim_lo, sim_hi], [yi + dy_off, yi + dy_off], color=col, lw=0.65, alpha=0.85)
            ax.plot([m_lo, m_hi], [yi + dy_off, yi + dy_off], color=col, lw=1.8, alpha=0.92)
            ax.scatter([dm_v], [yi + dy_off], s=12, marker=mk, color=col, zorder=5, label=lbl if yi == 0 else None)
            sx.append(k); sy.append(dm_v); slo.append(sim_lo); shi.append(sim_hi)
            saux.append(f"marg=[{m_lo:.2f},{m_hi:.2f}];pHolm={cd['wilcoxon_p_holm']:.4g}")
        add_series_rows(fn, rows, "4e", sk_name, sx, sy, slo, shi, saux, unit="pct_vs_fixed")
    ax.set_yticks(ys); ax.set_yticklabels([lb for _, lb in sg_map], fontsize=4.75)
    ax.set_ylim(7.15, -0.55); ax.set_xlim(-64, 28)
    ax.set_xlabel("Subgroup delay change (%)")
    ax.set_title("SLC dir. soft hold 2×2 (n=200; thick: marg.)", fontsize=5.55, pad=4)
    ax.legend(loc="lower center", ncol=2, frameon=True, facecolor="white", framealpha=0.95, edgecolor=C_LGRAY, fontsize=3.80, handlelength=0.9, columnspacing=0.45, labelspacing=0.18)

    save_fig(fig, "Fig4")
    save_csv(fn, rows)


# ======================================================================================
# FIGURE 5 & 6: v25.0 Pre-Actuation Cost Split, Path A/B & Closed-Loop Conditional Probing
# ======================================================================================
def build_fig5() -> None:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import v25_fig56_panels as p56
    p56.build_fig5(sys.modules[__name__])


def build_fig6() -> None:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import v25_fig56_panels as p56
    p56.build_fig6(sys.modules[__name__])


# ======================================================================================
# SUPPLEMENTARY FIG. S1: 40-City OSM Geometry Context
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

    ax = fig.add_subplot(gs[0, :])
    panel_tag(ax, "a", dx=-0.065, dy=1.08)
    ax.set_facecolor("#F8FAFC")
    land.plot(ax=ax, color="#E2E8F0", edgecolor="#CBD5E1", linewidth=0.45, zorder=1)
    cnames, cmaj, caux = [], [], []
    call_40, csig_u, csig_d = [], [], []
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
        la_40 = float(c["all_arterial_crossings"]["median_L_m"])
        ls_u_40 = c["mapped_signal_spacing"]["median_L_m"]
        ls_d_40 = float(c12["sig_dir_median_L_m"])
        ls_u_str = "NA" if ls_u_40 is None else f"{float(ls_u_40):.1f}"
        cnames.append(c["name"])
        call_40.append(la_40)
        cmaj.append(float(maj["median_L_m"]))
        csig_u.append(None if ls_u_40 is None else float(ls_u_40))
        csig_d.append(ls_d_40)
        caux.append(f"reg={c['region']};all={la_40:.1f};sig_unbr={ls_u_str};dir={ls_d_40:.1f};wcc_simp={c12['n_extra_components_simplified_boeing_wcc']};wcc_raw={c12['n_extra_components_raw_vertex_wcc']};p40={c12['n_extra_components_path40']}")
    add_series_rows(fn, rows, "S1a", "global_40_L_all_m", cnames, call_40, unit="meters")
    add_series_rows(fn, rows, "S1a", "global_40_L_sig_unbranched_m", cnames, csig_u, unit="meters")
    add_series_rows(fn, rows, "S1a", "global_40_L_sig_dir_m", cnames, csig_d, unit="meters")
    add_series_rows(fn, rows, "S1a", "global_40_major_median_m", cnames, cmaj, auxs=caux, unit="meters")

    callouts = {
        "salt_lake_city": ("Salt Lake City* 473 m", (-24, 19), True),
        "new_york": ("New York", (-20, -12), False),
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
        ax.annotate(lbl, xy=(c["lon"], c["lat"]), xytext=(dx, dy), textcoords="offset points", fontsize=4.65 if is_anc else 3.9, fontweight="bold" if is_anc else "normal", color=C_NAVY if is_anc else "#1E293B", arrowprops=dict(arrowstyle="-", color=C_NAVY if is_anc else "#94A3B8", lw=0.6 if is_anc else 0.42, shrinkA=0, shrinkB=2.4), zorder=6)

    legs = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_CORAL, markeredgecolor="white", ms=4.8, label="<140 m (2/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_AMBER, markeredgecolor="white", ms=4.8, label="140–260 m (18/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_TEAL, markeredgecolor="white", ms=4.8, label="≥260 m (20/40 major)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="white", markeredgecolor=C_NAVY, markeredgewidth=1.4, ms=5.3, label="Simulated corridor (*)"),
    ]
    ax.legend(handles=legs, loc="lower left", frameon=True, facecolor="white", framealpha=0.95, edgecolor=C_LGRAY, fontsize=4.45, ncol=2)
    ax.set_xlim(-136, 180); ax.set_ylim(-55, 67)
    ax.set_xticks([-120, -60, 0, 60, 120]); ax.set_xticklabels(["120°W", "60°W", "0°", "60°E", "120°E"], fontsize=5.0)
    ax.set_yticks([-30, 0, 30, 60]); ax.set_yticklabels(["30°S", "0°", "30°N", "60°N"], fontsize=5.0)
    ax.set_title(f"40-city OpenStreetMap geometric context only (4×4 km, {gt['unique_clipped_arterial_segments']:,} unique clipped segments)", pad=5)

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
    p_names, p_all, p_sigu, p_dir, p_maj = [], [], [], [], []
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
        p_names.append(c["name"]); p_all.append(la); p_sigu.append(None if ls_u is None else float(ls_u)); p_dir.append(ls_d); p_maj.append(lm)
    add_series_rows(fn, rows, "S1b", "L_all_m", p_names, p_all, unit="meters")
    add_series_rows(fn, rows, "S1b", "L_sig_unbranched_m", p_names, p_sigu, unit="meters")
    add_series_rows(fn, rows, "S1b", "L_sig_dir_m", p_names, p_dir, unit="meters")
    add_series_rows(fn, rows, "S1b", "L_major_m", p_names, p_maj, unit="meters")
    ax.set_yticks(ys); ax.set_yticklabels([f"{c['name']}*" if c["sumo_anchor"] else c["name"] for c in picked], fontsize=4.7)
    for tl, c in zip(ax.get_yticklabels(), picked):
        if c["sumo_anchor"]:
            tl.set_fontweight("bold"); tl.set_color(C_NAVY)
    ax.set_xlim(45, 780); ax.set_ylim(-0.7, len(picked) + 0.6)
    ax.set_xlabel("Median arterial spacing (m; excl. Johannesburg 1,022 m)")
    ax.set_title("Crossing and oneway-directed signal-chain definitions", pad=5)
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.93, edgecolor=C_LGRAY, fontsize=4.15)

    sub_r = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 1], height_ratios=[0.78, 1.32], hspace=0.58)
    ax_w = fig.add_subplot(sub_r[0])
    panel_tag(ax_w, "c", dx=-0.20, dy=1.22)
    w_lbls = ["Raw vertex\ninduced WCC", "40-m full-graph\npath rule", "Simplified\nBoeing WCC"]
    w_vals = [gt["extra_components_raw_vertex_induced_wcc"], gt["extra_components_path40_adapted"], gt["extra_components_simplified_boeing_wcc"]]
    ax_w.barh(np.arange(3), w_vals, height=0.58, color=[C_LGRAY, C_BLUE, C_TEAL], edgecolor=C_SLATE, lw=0.4)
    for i, wv in enumerate(w_vals):
        tag = f"{wv:,}" + (" (−84.8%)" if i == 2 else "")
        ax_w.text(wv + 120, i, tag, va="center", fontsize=4.65, fontweight="bold", color=C_SLATE)
    ax_w.set_yticks(np.arange(3)); ax_w.set_yticklabels(w_lbls, fontsize=4.55)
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
    ax.set_yticks(yr); ax.set_yticklabels([f"{r} (n={sum(1 for c in om12['cities'] if c['region']==r)})" for r in reg_order], fontsize=4.55)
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
    ax.legend(handles=p_leg, loc="lower center", bbox_to_anchor=(0.5, -0.64), ncol=3, frameon=False, fontsize=4.25)

    save_fig(fig, "FigS1_osm40")
    save_csv(fn, rows)


def write_dictionary_and_manifest() -> None:
    dict_rows = [
        ["Source_Data_Fig1.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "Two-row non-uniform event-relative (0/60/70/1200/H-t0 s) vs full-shift (0-5400 s) clock timeline separating pre-70 s resolution from full-shift cost accrual (1a_timeline), two-front schematic (1b), Peachtree peak trace & complete 148/148 cycle distribution with outward bounds plus Lankershim summary (1c), UDOT Signal 7181 arrival timing & separated within-cluster vs pooled contrasts (1d), self-contained 5-model matched-inflow RMSE using 1-step-fixed Newell LTM (0.4853 stop-zone, 0.5665 link-avg proxy vs CTM 0.4484, 0.5662; uncorrected 1-step-lagged values preserved in aux) (1e)"],
        ["Source_Data_Fig2.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "Complete 31-cell California 5-month 2D phase grid (cropped display Phi<=2.2, s/w<=0.85; NA_zero_ctrl on 5 zero-control bins; exact 35.65% & 34.37% Phi in [3,100) shares; exact 5-month propagation ratios) (2a), unconditional & conditional post-end wedge shadow rates (2b), grain-separated cross-city matched contrasts (2c)"],
        ["Source_Data_Fig3.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "Virtual 6-m loop FPR/FNR & 10-s alarm PPVs + UDOT fixed-LTM sub-cycle r (0.6018 vs CTM 0.6341) (3a), California fixed-clock 6-rung sharp 2^M AUROC bounds (3b), Nov 2024 2x2 conformal coverage vs singleton {1} alarm recall WITH sharp 29-missing deterministic marginal recall bounds (39.47%-40.46% static vs 36.19%-37.09% delayed, disjoint by +2.38 pp) AND joint same-completion recall difference (+2.99 to +3.67 pp) & daily delayed Mondrian trace (3c), California {1} PPV frontier & Salt Lake City exact B_A sign flip (3d)"],
        ["Source_Data_Fig4.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "3-city real OSM maps with assumed demand & 5-seed simulated fixed-timing mean storage fraction (4a), movement-level pressure (n=20 seeds; Paris Rue Danton turn included) vs upstream metering (n=20; Paris & SLC 0% soft hold n=30) (4b), Barcelona 2x2 demand x protocol-bundle factorial (4c), Barcelona blocked-lane stratification (4d), complete SLC 2x2 directional soft-hold approach matrix (4e)"],
        ["Source_Data_Fig5.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "Legal end-to-end through-lane connected queue-extension taxonomy n=600 (1-s primary vs 5-s sensitivity & Stage-1 pre-70s hits) (5a), Stage-2 pre-actuation observability separating probe vs singleton-alert denominators (side-by-side bars) + exact per-probe cost split (BCN 37 pre-70s +7.37 [64.8%] vs 7 unresolved +4.00 [2.87x/probe]; SLC 20% pre-70 s = 0.000 veh-h under saturated guards; SLC 0% pre-70 s = +8.03 [-8.92, +24.98] veh-h) (5b), order-dependent step-down (5c), single-target 3-world all-event coverage + developmental Paris inset (5d)"],
        ["Source_Data_Fig6.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "Closed-loop probing decomposition (G-P = [B-P] + [G-B]) & strong-baseline G-A alongside pre-registered unseen out-of-sample histories (BCN 0% OOS + lagged/noisy sensor confusion counts + BCN 20% OOS), Fieller recovery CIs and SLC 0%/20% plus complete 20-history paired vectors for all arms (6a), BCN 0% single-probe time x approach x cohort breakdown (+4.08 arterial / +1.60 crit. cross / +1.33 up. cross = +7.00 later departures) + cycle-by-cycle signal-offset persistence (43/44 first & last cycles, 39/44 all cycles, med 19 s first / 10 s cross-cycle) & shift-clock delta J(h) (6b), full-policy shift delay changes vs fixed timing with exact t19 95% CIs (6c), BCN 0% direct paired approach contrasts around zero including Gated - Always (+39.92) & Gated - Probe-wt. (-10.84) with unified 4-class Bonferroni simultaneous 95% CIs (6d)"],
        ["Source_Data_FigS1_osm40.csv", "panel, series, x, y, ci_lo, ci_hi, aux, unit", "Complete 40-city quad-scale OSM geometric context (no traffic outcomes) matching Table S19 (S1a), 20-city display dumbbell (S1b), raw-vertex vs degree-2-simplified Boeing WCC vs 40-m path counts & regional descriptive shares (S1c)"],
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
    ap.add_argument("--skip-fig56", action="store_true", help="Build Fig1-4 and FigS1 while waiting for V25-1/2 JSON")
    args = ap.parse_args()
    set_nature_style()
    build_fig1()
    build_fig2()
    build_fig3()
    build_fig4()
    if not args.skip_fig56:
        build_fig5()
        build_fig6()
    build_figs1_osm40()
    write_dictionary_and_manifest()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
