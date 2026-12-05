#!/usr/bin/env python3
"""Generate Nature Cities v9.0 Publication Figures (Fig1..6 in 300-DPI PNG + Vector PDF)
and 100% UN-SUBSAMPLED Source Data CSVs (`paper/source_data_v9/Source_Data_Fig1..6.csv`).

- Fig1..4 & Source_Data_Fig1..4.csv: copied verbatim from pixel-verified v8.0 deliverables.
- Fig5 & Source_Data_Fig5.csv: upgraded with 1,000-run dynamic multi-event 5,400-s closed-loop
  real-OSM SUMO validation (panel 5b) alongside 3-city holding spectrum (5a), offset confounding (5c),
  and 9-point cycle-harmonic latency sweep (5d).
- Fig6 & Source_Data_Fig6.csv: BRAND-NEW Global 40-City Real-OSM Dual-Scale Arterial Morphology Atlas
  (6a: Natural Earth world map of 40 global cities across 6 continents with 3 SUMO anchor highlights;
   6b: dual-scale signalization shift dumbbell L_all -> L_major; 6c: 6-continent stacked regime shares).
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib
import shutil

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
from matplotlib.lines import Line2D
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
EV8 = ROOT / "artifacts" / "remote_evidence" / "v8_audit_20261205"
EV7 = ROOT / "artifacts" / "remote_evidence" / "v7_audit_20261204"
EV9 = ROOT / "artifacts" / "remote_evidence" / "v9_elevation_20261205"
LAND_GEOJSON = ROOT / "artifacts" / "local_data" / "global_osm_v9" / "ne_110m_land.geojson"

V8_FIG = ROOT / "paper" / "figures_v8"
V8_SD = ROOT / "paper" / "source_data_v8"
OUT_FIG = ROOT / "paper" / "figures_v9"
OUT_SD = ROOT / "paper" / "source_data_v9"
OUT_FIG.mkdir(parents=True, exist_ok=True)
OUT_SD.mkdir(parents=True, exist_ok=True)

# Colorblind-safe Nature Cities palette
C_NAVY = "#1B3B6F"
C_BLUE = "#2563EB"
C_TEAL = "#0F766E"
C_MINT = "#14B8A6"
C_CORAL = "#C0392B"
C_AMBER = "#D97706"
C_PURPLE = "#7C3AED"
C_GOLD = "#EAB308"
C_SLATE = "#334155"
C_GRAY = "#64748B"
C_LGRAY = "#CBD5E1"
C_BG = "#F8FAFC"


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
        "legend.fontsize": 5.4,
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


def panel_tag(ax, letter: str, dx: float = -0.11, dy: float = 1.11) -> None:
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


def copy_figs_1_to_4() -> None:
    for k in range(1, 5):
        for ext in ("png", "pdf"):
            shutil.copy2(V8_FIG / f"Fig{k}.{ext}", OUT_FIG / f"Fig{k}.{ext}")
        shutil.copy2(V8_SD / f"Source_Data_Fig{k}.csv", OUT_SD / f"Source_Data_Fig{k}.csv")
    print("Copied Fig1..4 & Source_Data_Fig1..4.csv verbatim from v8.", flush=True)


# ======================================================================================
# FIGURE 5: 3-City Holding Spectrum, End-to-End Dynamic Closed-Loop SUMO, Offset & Latency
# ======================================================================================
def build_fig5() -> None:
    r2 = load_json(EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    r3 = load_json(EV8 / "v8_r3_faithful_sumo_master_summary.json")
    r7 = load_json(EV7 / "v7_r3_fair_sumo_master_summary.json")
    cl = load_json(EV9 / "v9_dynamic_closed_loop_master_summary.json")

    fig = plt.figure(figsize=(7.25, 5.55))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.12, 1.00], width_ratios=[0.96, 1.12], wspace=0.32, hspace=0.45)
    rows5: list[list] = []
    rb = r3["results_by_bucket"]

    # --- Panel 5a: 3-City Morphological Holding Spectrum ---
    ax = fig.add_subplot(gs[0, 0])
    panel_tag(ax, "a", dx=-0.13, dy=1.10)
    L_cities = np.array([113.0, 151.2, 402.0])
    city_names = ["Paris\n(113 m, 2L)", "Barcelona\n(151 m, 3–4L)", "Salt Lake City\n(402 m, 3L)"]
    x_c = np.arange(3)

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
    v_bcn_nh = rb["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["policies"]["Upstream_NoHold"]["common_od_vs_baseline"]["ens_pct"]

    ax.axhline(0, color=C_SLATE, lw=0.8, ls="--")
    ax.plot(x_c, v_greg, "s--", color=C_AMBER, lw=1.4, ms=4.5, label="Grégoire (2015) Eq. 5")
    ax.plot(x_c, v_sawh, "o-", color=C_NAVY, lw=1.5, ms=4.5, label="SA-WH")
    ax.plot(x_c, v_fhold, "D-", color=C_TEAL, lw=1.7, ms=4.8, label="Full wave-hold ($L/w$)")
    ax.scatter([1], [v_bcn_nh], marker="*", s=64, color=C_PURPLE, zorder=6, label="BCN active no-hold ($-0.7\\%$*)")
    ax.annotate("Short clearance\n(38 s): no-hold wins", xy=(1, v_bcn_nh), xytext=(0.42, -25), fontsize=4.8, color=C_PURPLE, fontweight="bold", arrowprops=dict(arrowstyle="->", color=C_PURPLE, lw=0.75))
    ax.annotate("Long clearance (89 s):\nfull hold $-38.6\\%$*", xy=(2, v_fhold[2]), xytext=(1.08, -45), fontsize=4.8, color=C_TEAL, fontweight="bold", arrowprops=dict(arrowstyle="->", color=C_TEAL, lw=0.75))
    ax.set_xticks(x_c)
    ax.set_xticklabels(city_names, fontsize=5.3)
    ax.set_ylim(-50, 42)
    ax.set_ylabel("Common-OD delay vs fixed (%, 20% bypass)")
    ax.set_title("Morphological holding spectrum across 3 cities", pad=6)
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.6)

    for cn, lm, vg, vs, vf in zip(["Paris", "Barcelona", "SLC"], L_cities, v_greg, v_sawh, v_fhold):
        rows5.append(["5a", cn, lm, vg, vs, vf])
    rows5.append(["5a", "Barcelona_NoHold", 151.2, v_bcn_nh, "", ""])

    # --- Panel 5b: End-to-End Dynamic Multi-Event 5,400-s Closed-Loop SUMO Validation (1,000 runs) ---
    ax = fig.add_subplot(gs[0, 1])
    panel_tag(ax, "b", dx=-0.13, dy=1.10)

    rng_b = np.random.default_rng(20261205)
    pol_order = [
        ("Uncalibrated_AlwaysMeter", "always_vehh", "Always\nmeter"),
        ("NoAbstain_ActOn_1_or_01", "no_abstain_vehh", "No abstain\n{1}U{0,1}"),
        ("Conformal_Abstain_Singleton1", "conformal_vehh", "Conformal\n{1} only"),
        ("Oracle_PerfectForesight", "oracle_vehh", "Oracle\nforesight"),
    ]
    xs = np.arange(len(pol_order))
    w_bar = 0.34

    def mode_med_mean(mode_key: str):
        sh = cl["by_control_mode"][mode_key]["all_shifts_compact"]
        base = np.array([s["baseline_vehh"] for s in sh], dtype=float)
        meds, m_lo, m_hi, means, tips = [], [], [], [], []
        for _, col_k, _ in pol_order:
            arr = np.array([s[col_k] for s in sh], dtype=float)
            diff = arr - base
            idx = rng_b.integers(0, len(diff), size=(10000, len(diff)))
            ci = np.quantile(np.median(diff[idx], axis=1), [0.025, 0.975])
            meds.append(float(np.median(diff)))
            m_lo.append(float(ci[0]))
            m_hi.append(float(ci[1]))
            means.append(float(np.mean(diff)))
            tips.append(int(np.sum(arr > 500.0)))
        return meds, m_lo, m_hi, means, tips

    b_med, b_lo, b_hi, b_mean, b_tip = mode_med_mean("bypass20_fixedhold")
    d_med, d_lo, d_hi, d_mean, d_tip = mode_med_mean("nobypass_dir_sawh")

    ax.axhline(0.0, color=C_SLATE, lw=0.85, ls="--")
    ax.axhspan(0.0, 96.0, color="#FEE2E2", alpha=0.22, zorder=0)

    # Bars = Median shift delay change (robust typical shift); Diamonds = Mean shift delay change (captures rare >500 veh-h tipping)
    ax.bar(xs - w_bar / 2, b_med, width=w_bar, color=C_TEAL, alpha=0.82, label="20% byp. Hold: median (bar)")
    ax.errorbar(
        xs - w_bar / 2, b_med,
        yerr=[[max(0.0, v - lo) for v, lo in zip(b_med, b_lo)], [max(0.0, hi - v) for v, hi in zip(b_med, b_hi)]],
        fmt="none", ecolor="#0F172A", elinewidth=0.8, capsize=2.0, zorder=4,
    )
    ax.bar(xs + w_bar / 2, d_med, width=w_bar, color=C_NAVY, alpha=0.82, label="0% byp. Dir.: median (bar)")
    ax.errorbar(
        xs + w_bar / 2, d_med,
        yerr=[[max(0.0, v - lo) for v, lo in zip(d_med, d_lo)], [max(0.0, hi - v) for v, hi in zip(d_med, d_hi)]],
        fmt="none", ecolor="#0F172A", elinewidth=0.8, capsize=2.0, zorder=4,
    )
    ax.scatter(xs - w_bar / 2, b_mean, marker="D", s=24, color=C_MINT, edgecolor="#0F172A", lw=0.6, zorder=5, label="20% byp. mean (incl. tipping)")
    ax.scatter(xs + w_bar / 2, d_mean, marker="D", s=24, color=C_AMBER, edgecolor="#0F172A", lw=0.6, zorder=5, label="0% byp. mean (incl. tipping)")

    for xi, bm, dm in zip(xs, b_mean, d_mean):
        ax.text(xi - w_bar / 2, bm + (3.2 if bm >= 0 else -4.2), f"{bm:+.0f}", ha="center", va="bottom" if bm >= 0 else "top", fontsize=4.5, fontweight="bold", color=C_TEAL)
        ax.text(xi + w_bar / 2, dm + (3.2 if dm >= 0 else -4.2), f"{dm:+.0f}", ha="center", va="bottom" if dm >= 0 else "top", fontsize=4.5, fontweight="bold", color=C_NAVY)

    ax.text(
        0.02, 0.04,
        "Conformal vs Always-meter (100 shifts):\n"
        "20% byp: 94% win, med $-43.4$ ($P=1.9\\times 10^{-12}$)\n"
        "0% byp: 90% win, med $-27.5$ ($P=2.2\\times 10^{-9}$)\n"
        "Tipping >500 veh-h: 20% 8$\\to$5; 0% 5$\\to$7",
        transform=ax.transAxes, ha="left", va="bottom", fontsize=4.1, color=C_SLATE,
        bbox=dict(boxstyle="round,pad=0.20", fc="white", ec=C_LGRAY, alpha=0.95),
    )
    ax.set_xticks(xs)
    ax.set_xticklabels([lbl for _, _, lbl in pol_order], fontsize=5.2)
    ax.set_ylim(-38, 114)
    ax.set_ylabel("Shift delay vs fixed (veh-h / 90-min shift)")
    ax.set_title("Dynamic multi-event closed-loop SUMO (1,000 runs)", pad=6)
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.2, ncol=1)

    # Export ALL 100 shifts x 2 modes + summary stats (100% un-subsampled!)
    for m_key, m_obj in cl["by_control_mode"].items():
        for pkey, _, _ in pol_order:
            pv = m_obj["policies"][pkey]["vs_baseline_fixed"]
            rows5.append([
                "5b", f"summary_{m_key}_{pkey}",
                pv["mean_diff_vehh_per_shift"], pv["diff_ci95_vehh_per_shift"][0],
                pv["diff_ci95_vehh_per_shift"][1], pv["paired_perm_p"],
            ])
        for sh in m_obj["all_shifts_compact"]:
            rows5.append([
                "5b", f"shift_{m_key}_{sh['shift_seed']}",
                sh["baseline_vehh"], sh["always_vehh"], sh["no_abstain_vehh"], sh["conformal_vehh"],
            ])

    # --- Panel 5c: Block-Length vs Green-Wave Offset & Lane-Count Sensitivity ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "c", dx=-0.13, dy=1.10)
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
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.4, ncol=2)

    for L, sf, sm_v, gf, gm in zip(Ls, sa_fix, sa_mat, gr_fix, gr_mat):
        rows5.append(["5c", f"L{L}_n2", sf, sm_v, gf, gm])
    rows5.append(["5c", "L350_n3_fixed", sa_3l, a2["ctrl_L350_n3_fixed"]["policies"]["Gregoire_CA_BP_Std"]["common_od_vs_baseline"]["ens_pct"], "", ""])

    # --- Panel 5d: Detection Latency (tau_blind) Non-Monotonic Cycle-Harmonic Sweep ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "d", dx=-0.13, dy=1.10)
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
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.4, ncol=2)

    for tv, s1, s2, p1, p2 in zip(taus, slc_sw, slc_gr, par_sw, par_gr):
        rows5.append(["5d", f"tau_{tv}s", s1, s2, p1, p2])

    save_fig(fig, "Fig5")
    save_csv(OUT_SD / "Source_Data_Fig5.csv", ["panel", "item", "val1", "val2", "val3", "val4"], rows5)


# ======================================================================================
# FIGURE 6: Global 40-City Real-OSM Dual-Scale Arterial Morphology Atlas
# ======================================================================================
def build_fig6() -> None:
    om = load_json(EV9 / "v9_global_40city_osm_morphology.json")
    land = gpd.read_file(LAND_GEOJSON)
    cities = om["cities"]

    fig = plt.figure(figsize=(7.25, 5.55))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.12, 1.18], width_ratios=[1.22, 0.92], wspace=0.34, hspace=0.34)
    rows6: list[list] = []

    reg_color = {
        "Regime_I_ShortBlock": C_CORAL,
        "Regime_II_Intermediate": C_AMBER,
        "Regime_III_WideBlock": C_TEAL,
    }

    # --- Panel 6a: Global Map of 40 Real-OSM Districts (6 Continents) ---
    ax = fig.add_subplot(gs[0, :])
    panel_tag(ax, "a", dx=-0.065, dy=1.08)
    ax.set_facecolor("#F8FAFC")
    land.plot(ax=ax, color="#E2E8F0", edgecolor="#CBD5E1", linewidth=0.45, zorder=1)

    for c in cities:
        maj = c["major_arterial_crossings"]
        all_c = c["all_arterial_crossings"]
        col = reg_color[maj["dominant_regime"]]
        sz = np.clip(22.0 + 0.14 * min(maj["median_L_m"], 600.0), 26.0, 105.0)
        if c["sumo_anchor"]:
            ax.scatter(c["lon"], c["lat"], s=sz + 52, facecolor="none", edgecolor=C_NAVY, linewidth=1.6, zorder=4)
            ax.scatter(c["lon"], c["lat"], s=sz, color=col, edgecolor="white", linewidth=0.7, zorder=5)
        else:
            ax.scatter(c["lon"], c["lat"], s=sz, color=col, alpha=0.90, edgecolor="white", linewidth=0.55, zorder=3)

        rows6.append([
            "6a", c["city_id"], c["name"], c["region"],
            c["lat"], c["lon"],
            all_c["median_L_m"], maj["median_L_m"],
            all_c["n_blocks"], maj["n_blocks"],
            all_c["dominant_regime"], maj["dominant_regime"],
            int(c["sumo_anchor"]),
        ])

    # Carefully placed non-overlapping city callouts for 3 SUMO anchors + flagship global cities
    callouts = {
        "salt_lake_city": ("Salt Lake City* 473 m", (10, 14), True),
        "new_york": ("New York", (10, 8), False),
        "los_angeles": ("Los Angeles", (-10, -16), False),
        "mexico_city": ("Mexico City", (-34, -14), False),
        "bogota": ("Bogotá", (9, 5), False),
        "sao_paulo": ("São Paulo", (9, -8), False),
        "london": ("London", (-32, 11), False),
        "paris": ("Paris* 173 m", (-54, 2), True),
        "barcelona": ("Barcelona* 196 m", (-58, -14), True),
        "cairo": ("Cairo", (9, 5), False),
        "nairobi": ("Nairobi", (9, -5), False),
        "johannesburg": ("Johannesburg", (9, -6), False),
        "beijing": ("Beijing", (-28, 12), False),
        "seoul": ("Seoul 592 m", (8, 13), False),
        "shanghai": ("Shanghai", (-34, -2), False),
        "shenzhen": ("Shenzhen", (10, -13), False),
        "bangkok": ("Bangkok", (-32, -10), False),
        "tokyo": ("Tokyo", (10, -6), False),
        "sydney": ("Sydney", (-28, -11), False),
    }
    by_id = {c["city_id"]: c for c in cities}
    for cid, (lbl, (dx, dy), is_anc) in callouts.items():
        c = by_id[cid]
        ax.annotate(
            lbl,
            xy=(c["lon"], c["lat"]),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=4.9 if is_anc else 4.4,
            fontweight="bold" if is_anc else "normal",
            color=C_NAVY if is_anc else "#1E293B",
            arrowprops=dict(arrowstyle="-", color=C_NAVY if is_anc else "#94A3B8", lw=0.65 if is_anc else 0.45, shrinkA=0, shrinkB=2.5),
            zorder=6,
        )

    leg_handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_CORAL, markeredgecolor="white", ms=5.2, label="Regime I: Short-block (<140 m, fixed timing)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_AMBER, markeredgecolor="white", ms=5.2, label="Regime II: Intermediate (140–260 m, active no-hold)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=C_TEAL, markeredgecolor="white", ms=5.2, label="Regime III: Wide-block (>=260 m, full wave-hold)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="white", markeredgecolor=C_NAVY, markeredgewidth=1.4, ms=5.8, label="Microscopic SUMO anchor (*)"),
    ]
    ax.legend(handles=leg_handles, loc="lower left", frameon=True, facecolor="white", framealpha=0.95, edgecolor=C_LGRAY, fontsize=4.3, ncol=2)
    ax.set_xlim(-136, 180)
    ax.set_ylim(-55, 67)
    ax.set_xticks([-120, -60, 0, 60, 120])
    ax.set_xticklabels(["120°W", "60°W", "0°", "60°E", "120°E"], fontsize=5.4)
    ax.set_yticks([-30, 0, 30, 60])
    ax.set_yticklabels(["30°S", "0°", "30°N", "60°N"], fontsize=5.4)
    ax.set_title("Global geometric projection of the 3-city holding-horizon law (40 real OSM districts, major arterials)", pad=6)

    # --- Panel 6b: Dual-Scale Signalization Shift Dumbbell (L_all -> L_major) ---
    ax = fig.add_subplot(gs[1, 0])
    panel_tag(ax, "b", dx=-0.16, dy=1.08)

    pick_ids = [
        "london", "rome", "chicago", "new_york", "paris", "sydney", "barcelona",
        "san_francisco", "tokyo", "berlin", "cairo", "mexico_city", "shanghai",
        "nairobi", "bangkok", "beijing", "los_angeles", "salt_lake_city", "shenzhen", "seoul",
    ]
    picked = [by_id[cid] for cid in pick_ids]
    ys = np.arange(len(picked))

    ax.axvspan(40, 140, color="#FEE2E2", alpha=0.45, zorder=0)
    ax.axvspan(140, 260, color="#FEF3C7", alpha=0.45, zorder=0)
    ax.axvspan(260, 635, color="#CCFBF1", alpha=0.40, zorder=0)
    ax.axvline(140, color=C_CORAL, lw=0.75, ls="--", alpha=0.7)
    ax.axvline(260, color=C_TEAL, lw=0.75, ls="--", alpha=0.7)

    for yi, c in enumerate(picked):
        la = c["all_arterial_crossings"]["median_L_m"]
        lm = c["major_arterial_crossings"]["median_L_m"]
        col = reg_color[c["major_arterial_crossings"]["dominant_regime"]]
        ax.plot([la, lm], [yi, yi], color=col, lw=1.35 if c["sumo_anchor"] else 0.95, alpha=0.85, zorder=2)
        ax.scatter([la], [yi], s=18, facecolor="white", edgecolor=C_SLATE, linewidth=0.85, zorder=3)
        ax.scatter([lm], [yi], s=26 if c["sumo_anchor"] else 20, marker="D", color=col, edgecolor=C_NAVY if c["sumo_anchor"] else "white", linewidth=0.8 if c["sumo_anchor"] else 0.4, zorder=4)
        rows6.append([
            "6b", c["city_id"], c["name"], c["region"],
            la, lm, round(lm - la, 1),
            c["all_arterial_crossings"]["t_clr_s_w40"], c["major_arterial_crossings"]["t_clr_s_w40"],
            c["all_arterial_crossings"]["dominant_regime"], c["major_arterial_crossings"]["dominant_regime"],
            "", int(c["sumo_anchor"]),
        ])

    ax.text(90, len(picked) - 0.1, "R-I", ha="center", va="bottom", fontsize=4.9, fontweight="bold", color="#991B1B")
    ax.text(200, len(picked) - 0.1, "R-II", ha="center", va="bottom", fontsize=4.9, fontweight="bold", color="#92400E")
    ax.text(440, len(picked) - 0.1, "R-III (Full wave-hold)", ha="center", va="bottom", fontsize=4.9, fontweight="bold", color="#115E59")

    ylabels = [f"{c['name']}*" if c["sumo_anchor"] else c["name"] for c in picked]
    ax.set_yticks(ys)
    ax.set_yticklabels(ylabels, fontsize=5.1)
    for tick_lbl, c in zip(ax.get_yticklabels(), picked):
        if c["sumo_anchor"]:
            tick_lbl.set_fontweight("bold")
            tick_lbl.set_color(C_NAVY)
    ax.set_xlim(45, 625)
    ax.set_ylim(-0.7, len(picked) + 0.6)
    ax.set_xlabel("Median arterial block spacing $L$ (m)")
    ax.set_title("Signalization shift: all ($\\circ$) vs major ($\\diamond$) crossings", pad=6)

    # --- Panel 6c: 6-Continent Stacked Regime Shares (All Crossings vs Major Arterials) ---
    ax = fig.add_subplot(gs[1, 1])
    panel_tag(ax, "c", dx=-0.16, dy=1.08)

    reg_order = ["Europe", "Oceania", "North America", "Latin America", "Asia", "Africa & ME"]
    rs = om["regional_summary"]
    y_pos = np.arange(len(reg_order))
    h_bar = 0.34

    for ri, rname in enumerate(reg_order):
        rec = rs[rname]
        # Top bar: All crossings (lighter alpha); Bottom bar: Major arterials (solid)
        for offset, prefix, alpha in ((+h_bar / 2 + 0.02, "all", 0.50), (-h_bar / 2 - 0.02, "major", 0.92)):
            r1 = 100.0 * rec[f"{prefix}_mean_R1"]
            r2 = 100.0 * rec[f"{prefix}_mean_R2"]
            r3 = 100.0 * rec[f"{prefix}_mean_R3"]
            ax.barh(ri + offset, r1, height=h_bar, left=0.0, color=C_CORAL, alpha=alpha, edgecolor="white", lw=0.4)
            ax.barh(ri + offset, r2, height=h_bar, left=r1, color=C_AMBER, alpha=alpha, edgecolor="white", lw=0.4)
            ax.barh(ri + offset, r3, height=h_bar, left=r1 + r2, color=C_TEAL, alpha=alpha, edgecolor="white", lw=0.4)
            if prefix == "major" and r3 >= 30.0:
                ax.text(r1 + r2 + r3 / 2, ri + offset, f"{r3:.0f}%", ha="center", va="center", fontsize=4.7, fontweight="bold", color="white")
            if prefix == "all" and r1 >= 34.0:
                ax.text(r1 / 2, ri + offset, f"{r1:.0f}%", ha="center", va="center", fontsize=4.6, fontweight="bold", color="#7F1D1D")
            rows6.append([
                "6c", f"{rname}_{prefix}", rname, prefix,
                rec["n_cities"], rec[f"{prefix}_median_L_m"],
                round(r1, 2), round(r2, 2), round(r3, 2), "", "", "", "",
            ])

    ax.set_yticks(y_pos)
    ax.set_yticklabels([f"{r}\n(n={rs[r]['n_cities']})" for r in reg_order], fontsize=5.3)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of urban arterial blocks (%)")
    ax.set_title("Regional regime shift (top: all; bottom: major)", pad=6)

    save_fig(fig, "Fig6")
    save_csv(
        OUT_SD / "Source_Data_Fig6.csv",
        ["panel", "item", "name", "group", "val1", "val2", "val3", "val4", "val5", "val6", "val7", "val8", "val9"],
        rows6,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only-fig6", action="store_true")
    args = ap.parse_args()
    set_nature_style()
    if args.only_fig6:
        build_fig6()
        return 0
    copy_figs_1_to_4()
    build_fig5()
    build_fig6()
    print("ALL 6 Nature Cities v9.0 figures and 100% un-subsampled Source Data CSVs generated successfully!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
