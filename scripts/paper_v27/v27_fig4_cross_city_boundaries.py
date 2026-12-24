#!/usr/bin/env python3
"""Figure 4 builder for Nature Cities v27.0:
Cross-City Generalization & Failure Boundaries (Salt Lake City & Paris vs Barcelona).

Panels:
  - 4a (Top full-width): 3 real OpenStreetMap corridors (SLC 402 m, Paris 202 m, BCN 151 m)
    with 5-seed simulated fixed-timing mean storage fraction (assumed peak demand).
  - 4b (Mid-Left): Salt Lake City single-target 3-world counterfactual negative coverage
    across Censored, Probe-weighted & Pre-actuation-gated arms (n = 20; 0/960 label disagreements).
  - 4c (Mid-Right): Salt Lake City trigger-conditional selection reversal (NB_A vs pool average;
    fixed hold +5.31 -> -29.54 veh-h/acted; censoring bias +33.43 on directional soft hold).
  - 4d (Bot-Left): Movement-level pressure (Varaiya & Gregoire incl. Paris Rue Danton) vs
    upstream metering across Paris, Barcelona (1,350) & Salt Lake City (Paris chronic failure).
  - 4e (Bot-Right): Salt Lake City directional soft-hold 2x2 approach matrix (n = 200;
    thick marginal vs thin max-|t| simultaneous 95% CIs).
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
import matplotlib.patheffects as pe
import numpy as np


def _clean_ax(ax, grid_axis: str = "y") -> None:
    ax.set_axisbelow(True)
    if grid_axis in ("x", "y", "both"):
        ax.grid(True, axis=grid_axis, color="#E2E8F0", lw=0.45, zorder=0)
    for sp in ("left", "bottom"):
        if sp in ax.spines:
            ax.spines[sp].set_color("#475569")
            ax.spines[sp].set_linewidth(0.65)
    for sp in ("top", "right"):
        if sp in ax.spines:
            ax.spines[sp].set_visible(False)


def build_fig4(mod: Any) -> None:
    fn = "Source_Data_Fig4.csv"
    r3_v8 = mod.load_json(mod.EV8 / "v8_r3_faithful_sumo_master_summary.json")
    sp = mod.load_json(mod.EV8 / "v8_r3_spatial_maps.json")
    st = mod.load_json(mod.EV10 / "v10_master_statistics.json")
    b1 = mod.load_json(mod.EV11 / "v11_b1_identity_and_stats_closure.json")
    hm13 = mod.load_json(mod.EV13 / "v13_c1_homogeneous_all_event_targets.json")
    p20_data = mod.load_json(mod.EV20 / "v20_paris_danton_fix_summary.json")
    v25_1 = mod.load_json(mod.EV25 / "v25_1_armB_and_true_cont_summary.json")
    t2a = st["v10_r2"]["v10_2a_movement_level_pressure"]
    rb = r3_v8["results_by_bucket"]

    slc_e, slc_j = mod.v8fig.parse_osm_polylines(mod.OSM_DIR / "slc_700e_central_real.net.xml")
    par_e, par_j = mod.v8fig.parse_osm_polylines(mod.OSM_DIR / "paris_bsg_real.net.xml")
    bcn_e, bcn_j = mod.v8fig.parse_osm_polylines(mod.OSM_DIR / "barcelona_eixample_real.net.xml")
    slc_sp = sp["suite_b_faithful_osm__slc_700e_sb_osm__main"]["Baseline_Fixed"]
    par_sp = sp["suite_b_faithful_osm__paris_bsg_osm__main"]["Baseline_Fixed"]
    bcn_sp = sp["suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"]["Baseline_Fixed"]

    def get_bounds(edges, occ_keys, rotate_sb, px=150, py=180):
        pts = [np.column_stack([-edges[e][:, 1], edges[e][:, 0]]) if rotate_sb else edges[e] for e in occ_keys if e in edges]
        arr = np.vstack(pts)
        return (float(arr[:, 0].min()) - px, float(arr[:, 0].max()) + px), (float(arr[:, 1].min()) - py, float(arr[:, 1].max()) + py)

    fig = plt.figure(figsize=(7.35, 7.60), facecolor="white")
    gs = GridSpec(3, 1, figure=fig, height_ratios=[0.90, 1.18, 1.12], hspace=0.44)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    def draw_city_osm_panel(
        ax_m, edges, juncs, storage_map, rotate_sb, xlim, ylim, title, scale_m, blk_eid, meter_jids, labels
    ) -> None:
        def tx(pts: np.ndarray) -> np.ndarray:
            return np.column_stack([-pts[:, 1], pts[:, 0]]) if rotate_sb else pts

        def tx_pt(xy: tuple[float, float]) -> tuple[float, float]:
            return (-xy[1], xy[0]) if rotate_sb else xy

        bg_segs, mon_segs, mon_vals = [], [], []
        for eid, pts in edges.items():
            p2 = tx(pts)
            if eid in storage_map:
                mon_segs.append(p2); mon_vals.append(float(storage_map[eid]))
            else:
                bg_segs.append(p2)

        ax_m.set_facecolor("#F8FAFC")
        for sp_ax in ax_m.spines.values():
            sp_ax.set_visible(True); sp_ax.set_color(mod.C_LGRAY); sp_ax.set_linewidth(0.55)
        if bg_segs:
            ax_m.add_collection(LineCollection(bg_segs, colors="#CBD5E1", linewidths=0.45, alpha=0.80, zorder=1))
        if mon_segs:
            v_arr = np.array(mon_vals, dtype=float)
            order = np.argsort(v_arr)
            s_ord = [mon_segs[k] for k in order]; v_ord = v_arr[order]
            lws = 1.05 + 2.25 * np.clip(v_ord * 1.45, 0.0, 1.0)
            lc = LineCollection(s_ord, cmap=mod.OCC_CMAP, norm=Normalize(0.0, 0.65), linewidths=lws, capstyle="round", zorder=3)
            lc.set_array(v_ord); ax_m.add_collection(lc)
        if blk_eid in edges:
            bpts = tx(edges[blk_eid]); mid = bpts[len(bpts) // 2]
            ax_m.scatter([mid[0]], [mid[1]], s=38, color="#991B1B", marker="X", edgecolor="white", lw=0.65, zorder=7)
        for mjid in meter_jids:
            if mjid in juncs:
                mx, my = tx_pt(juncs[mjid])
                ax_m.scatter([mx], [my], s=34, color=mod.C_NAVY, marker="*", edgecolor="white", lw=0.45, zorder=7)
        ax_m.set_xlim(*xlim); ax_m.set_ylim(*ylim); ax_m.set_xticks([]); ax_m.set_yticks([])
        ax_m.set_title(title, fontsize=5.80, pad=4)
        dx, dy = xlim[1] - xlim[0], ylim[1] - ylim[0]
        for fx, fy, txt, col in labels:
            t_obj = ax_m.text(
                xlim[0] + fx * dx, ylim[0] + fy * dy, txt, fontsize=4.65, fontweight="bold", color=col,
                ha="center", va="center", bbox=dict(boxstyle="round,pad=0.13", fc="white", ec="none", alpha=0.84), zorder=8,
            )
            t_obj.set_path_effects([pe.withStroke(linewidth=1.3, foreground="white")])
        sx0, sy0 = xlim[0] + 0.05 * dx, ylim[0] + 0.08 * dy
        ax_m.plot([sx0, sx0 + scale_m], [sy0, sy0], color="#0F172A", lw=1.6, zorder=9)
        ax_m.text(sx0 + scale_m / 2, sy0 + 0.035 * dy, f"{scale_m} m", ha="center", va="bottom", fontsize=4.7, fontweight="bold", color="#0F172A")

    # ------------------------------------------------------------------
    # 4a (Top): Three mapped real OSM corridors
    # ------------------------------------------------------------------
    sub_a = GridSpecFromSubplotSpec(1, 3, subplot_spec=gs[0], wspace=0.07)
    a1, a2, a3 = fig.add_subplot(sub_a[0]), fig.add_subplot(sub_a[1]), fig.add_subplot(sub_a[2])
    mod.panel_tag(a1, "a", dx=-0.08, dy=1.15)
    fig.text(0.49, 0.966, "Three mapped OpenStreetMap corridors (5-seed fixed-timing mean storage, assumed demand)", ha="center", va="top", fontsize=6.15, fontweight="bold", color="#334155")
    draw_city_osm_panel(a1, slc_e, slc_j, slc_sp, True, *get_bounds(slc_e, list(slc_sp), True, 180, 220), "SLC: 700 E (402 m; storage-bound)", 400, "1294636794", ["GS_cluster_1571999247_83630614", "GS_cluster_1571999274_83547463"], [(0.52, 0.88, "700 E (SB →)", mod.C_SLATE), (0.50, 0.22, "500 E bypass", mod.C_TEAL), (0.76, 0.64, "Blockage (X)", "#991B1B")])
    draw_city_osm_panel(a2, par_e, par_j, par_sp, False, *get_bounds(par_e, list(par_sp), False, 120, 140), "Paris: St-Germain (202 m; chronic lock-up)", 200, "204056319#0", ["joinedS_25183389_367505", "cluster_2496113388_24983568_24983651_5904976363"], [(0.50, 0.88, "Bd St-Germain (EB →)", mod.C_SLATE), (0.58, 0.20, "Bd St-Michel", mod.C_SLATE), (0.73, 0.66, "Blockage (X)", "#991B1B")])
    draw_city_osm_panel(a3, bcn_e, bcn_j, bcn_sp, False, *get_bounds(bcn_e, list(bcn_sp), False, 150, 160), "BCN: València (151 m; primary arena)", 300, "525638418", ["cluster_301572306_301572951_71643537", "30243323"], [(0.50, 0.90, "C. de València (EB →)", mod.C_SLATE), (0.52, 0.74, "Rosselló bypass", mod.C_TEAL), (0.78, 0.44, "Blockage (X)", "#991B1B")])
    sm_c = plt.cm.ScalarMappable(cmap=mod.OCC_CMAP, norm=Normalize(0.0, 0.65))
    cax = fig.add_axes([0.928, 0.730, 0.011, 0.175])
    cb4 = fig.colorbar(sm_c, cax=cax, extend="max")
    cb4.set_label("Sim. mean storage (≥0.65 sat.)", fontsize=4.65); cb4.ax.tick_params(labelsize=4.65)
    a3.text(0.98, 0.03, "Grey: unmonitored / zero-mean\nBlue: monitored low storage", transform=a3.transAxes, ha="right", va="bottom", fontsize=4.25, color=mod.C_SLATE, bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.88))
    for ctag, sbk in (("slc_700e_main", slc_sp), ("paris_bsg_main", par_sp), ("barcelona_div20", bcn_sp)):
        eids = sorted(sbk)
        add_sr(fn, rows, "4a", ctag, eids, [float(sbk[e]) for e in eids], auxs=["mean_5seed_96step_t0p180_to_tcp300_real_map_assumed_demand"] * len(eids), unit="mean_storage_fraction_0_to_1")

    # ------------------------------------------------------------------
    # Row 2: 4b (Left: SLC 3-world counterfactual coverage) + 4c (Right: SLC NB_A selection reversal)
    # ------------------------------------------------------------------
    sub_mid = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[1], width_ratios=[1.22, 1.00], wspace=0.26)
    ax_b = fig.add_subplot(sub_mid[0])
    mod.panel_tag(ax_b, "b", dx=-0.14, dy=1.08)
    _clean_ax(ax_b, grid_axis="y")
    ax_b.axvspan(2.5, 5.55, color="#F8FAFC", alpha=0.90, zorder=0)
    arm_clean = {
        "Mondrian_Aug_Censored": "censored_updating",
        "Mondrian_Aug_IPW20": "uncond_probing_20",
        "Cancel_Only_PreAct_IPW20": "cancel_only_probing",
        "Cond_PreAct_Gated_IPW20": "preact_gated_probing",
        "Censored_PreAct_Obs": "preact_sensing_only",
    }
    s_groups = [
        ("slc_b0", "Mondrian_Aug_Censored", "Cens.", "hm13"),
        ("slc_b0", "Mondrian_Aug_IPW20", "Probe-wt.", "hm13"),
        ("slc_b0", "Cond_PreAct_Gated_IPW20", "Gated", "v25"),
        ("slc_b20", "Mondrian_Aug_Censored", "Cens.", "hm13"),
        ("slc_b20", "Mondrian_Aug_IPW20", "Probe-wt.", "hm13"),
        ("slc_b20", "Cond_PreAct_Gated_IPW20", "Gated", "v25"),
    ]
    x_w = np.arange(len(s_groups)); bw = 0.255
    worlds = [
        ("world_external_all_baseline", "world_bar0", "Ext. $Y(\\bar{0})$", mod.C_LGRAY),
        ("world_homogeneous_pi0", "world_pi0", "Fixed $\\pi_0$", mod.C_NAVY),
        ("world_homogeneous_pi_cont", "world_true_online_pi_cont", "Live $\\pi_{>i}^{\\mathrm{online}}$", mod.C_TEAL),
    ]
    ax_b.axhline(90.0, color=mod.C_SLATE, lw=0.80, ls=":", zorder=2)
    ax_b.text(5.45, 90.8, "Nominal 90% target", ha="right", va="bottom", fontsize=4.85, color="#475569", fontweight="bold")
    world_values = []
    for wi, (wk13, wk25, wlb, wcol) in enumerate(worlds):
        off = (wi - 1.0) * bw
        fracs = []
        for st_k, ak, _, src in s_groups:
            if src == "hm13":
                world = hm13["strata"][st_k]["arms"][ak][wk13]
                n_neg = world["n_neg"]
                fracs.append(f"{round(world['neg_all'] * n_neg)}/{n_neg}")
            else:
                fracs.append(v25_1["strata"][st_k]["new_arm_diagnostics"][ak]["coverage_4worlds"][wk25]["neg_frac"])
        vals = [float(100 * Fraction(frac)) for frac in fracs]
        ec = mod.C_SLATE if wi == 0 else "none"
        ax_b.bar(x_w + off, vals, width=bw * 0.88, color=wcol, edgecolor=ec, lw=0.4, alpha=0.92, label=wlb, zorder=3)
        world_values.append(vals)
        add_sr(fn, rows, "4b_3worlds", wk25, [f"{st_k}__{arm_clean[ak]}" for st_k, ak, _, _ in s_groups], vals,
               auxs=[f"frac={frac}" for frac in fracs], unit="percent")

    for x, group in zip(x_w, zip(*world_values)):
        for wi, v in enumerate(group):
            xi = x + (wi - 1) * bw + (-0.04 if wi == 0 else (0.04 if wi == 2 else 0.0))
            if wi == 1:
                ax_b.plot([x, x], [v + 0.30, max(group) + 1.90], color=mod.C_NAVY, lw=0.50, alpha=0.65, zorder=4)
            ax_b.annotate(f"{v:.1f}", xy=(xi, max(group) if wi == 1 else max(v, group[1])),
                          xytext=(0, 10.5 if wi == 1 else 2.2), textcoords="offset points",
                          ha="center", va="bottom", fontsize=4.8, fontweight="bold",
                          color=(mod.C_SLATE, mod.C_NAVY, mod.C_TEAL)[wi])

    world_keys = ["world_bar0", "world_pi0", "world_true_online_pi_cont", "world_fixed_future_pi_cont"]
    gated = [s["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"] for s in v25_1["strata"].values()]
    n_events = sum(dg["n_events"] for dg in gated)
    disagreements = sum(dg["n_disagree_true_online_vs_fixed_future_pi_cont"] for dg in gated)
    shifts = sum(dg["n_events_later_action_diff_under_true_online"] for dg in gated)
    for st_k in ("bcn1875_b0", "slc_b0", "slc_b20"):
        for ak in ("Cancel_Only_PreAct_IPW20", "Cond_PreAct_Gated_IPW20", "Censored_PreAct_Obs"):
            dg = v25_1["strata"][st_k]["new_arm_diagnostics"][ak]
            cw = dg["coverage_4worlds"]
            add_sr(
                fn, rows, "4b_true_online_pi_cont", f"{st_k}__{arm_clean[ak]}",
                world_keys,
                [float(100 * Fraction(cw[key]["neg_frac"])) for key in world_keys],
                auxs=[
                    f"frac={cw['world_bar0']['neg_frac']}",
                    f"frac={cw['world_pi0']['neg_frac']}",
                    f"frac={cw['world_true_online_pi_cont']['neg_frac']};disagree_vs_fixed={dg['n_disagree_true_online_vs_fixed_future_pi_cont']}",
                    f"frac={cw['world_fixed_future_pi_cont']['neg_frac']}",
                ],
                unit="percent",
            )
    ax_b.axvline(2.5, color="#CBD5E1", lw=0.75, ls=":")
    ax_b.text(1.0, 86.2, "SLC 0%", ha="center", va="center", fontsize=5.2, fontweight="bold", color=mod.C_NAVY)
    ax_b.text(4.0, 86.2, "SLC 20%", ha="center", va="center", fontsize=5.2, fontweight="bold", color=mod.C_TEAL)
    slc_gated = [v25_1["strata"][k]["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"] for k in ("slc_b0", "slc_b20")]
    slc_events = sum(dg["n_events"] for dg in slc_gated)
    slc_disagreements = sum(dg["n_disagree_true_online_vs_fixed_future_pi_cont"] for dg in slc_gated)
    ax_b.text(
        0.50, 0.985,
        f"Gated live vs fixed (1,280 SLC / 1,920 pooled arm-events; BCN 100%)\n{slc_disagreements}/{slc_events} SLC ({disagreements}/{n_events} pooled) disagr.; ≤210/640 (≤236/960) unres.; {shifts} shifts",
        transform=ax_b.transAxes, ha="center", va="top", fontsize=4.60, color=mod.C_NAVY,
        bbox=dict(boxstyle="round,pad=0.22", fc="#EFF6FF", ec="none", alpha=0.95),
    )
    ax_b.set_xlim(-0.55, 5.55)
    ax_b.set_xticks(x_w); ax_b.set_xticklabels([lb for _, _, lb, _ in s_groups], fontsize=5.0)
    ax_b.set_ylim(54, 108); ax_b.set_yticks([60, 70, 80, 90, 100]); ax_b.spines["left"].set_bounds(54, 100)
    ax_b.set_ylabel("All-event negative coverage (%)", fontsize=5.6)
    ax_b.set_title("SLC continuous shifts: 3-world negative coverage ($n=20$)", fontsize=5.9, pad=4)
    ax_b.legend(loc="upper center", bbox_to_anchor=(0.50, 0.870), ncol=3, frameon=False, fontsize=4.85, handlelength=0.85, columnspacing=0.60)

    # 4c (Mid-Right): Salt Lake City trigger-conditional NB_A selection reversal
    ax_c = fig.add_subplot(sub_mid[1])
    mod.panel_tag(ax_c, "c", dx=-0.16, dy=1.08)
    _clean_ax(ax_c, grid_axis="y")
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
    ax_c.axhline(0, color=mod.C_SLATE, lw=0.75, ls="--")
    ax_c.bar(xt - wt / 2, ba_vals, width=wt, color=mod.C_TEAL, alpha=0.90, label=r"Exact $\mathrm{NB}_A = p_A g_A - (1-p_A)c_A$", zorder=3)
    ax_c.bar(xt + wt / 2, bn_vals, width=wt, color=mod.C_AMBER, alpha=0.84, label=r"Pool avg. $p_A g_{\mathrm{all}} - (1-p_A)c_{\mathrm{all}}$", zorder=3)
    ax_c.annotate(
        "Selection sign flip:\n+5.31 → −29.54 veh-h",
        xy=(0 - wt / 2, ba_vals[0]), xytext=(2.45, -45.5),
        fontsize=4.85, color=mod.C_CORAL, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.22", fc="#FEF2F2", ec="none", alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=mod.C_CORAL, lw=0.75, connectionstyle="arc3,rad=-0.16"),
    )
    ax_c.set_xticks(xt); ax_c.set_xticklabels([lb for _, _, lb in t_show], fontsize=4.85)
    ax_c.set_ylim(-62, 118)
    ax_c.set_ylabel("Saved per action (veh-h)", fontsize=5.6)
    ax_c.set_title(r"SLC selection reversal: exact $\mathrm{NB}_A$ vs pool avg. ($n=200$)", fontsize=5.85, pad=4)
    ax_c.legend(loc="upper left", frameon=False, fontsize=4.85)
    add_sr(fn, rows, "4c_slc_ba", "exact_B_A", [k for k, _, _ in t_show], ba_vals, auxs=[f"pA={tk['p_A_ppv']:.3f}" for _, tk, _ in t_show], unit="veh_h_per_acted")
    add_sr(fn, rows, "4c_slc_ba", "naive_pool_B", [k for k, _, _ in t_show], bn_vals, unit="veh_h_per_acted")

    # ------------------------------------------------------------------
    # Row 3: 4d (Left: Pressure vs metering across Paris/BCN/SLC) + 4e (Right: SLC 2x2 approach matrix)
    # ------------------------------------------------------------------
    sub_bot = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[2], width_ratios=[1.32, 0.90], wspace=0.28)
    ax_d = fig.add_subplot(sub_bot[0])
    mod.panel_tag(ax_d, "d", dx=-0.13, dy=1.08)
    _clean_ax(ax_d, grid_axis="y")
    ax_d.axvspan(1.5, 3.5, color="#F8FAFC", alpha=0.85, zorder=0)
    groups = [
        ("Paris\n0%", "paris_bsg_osm", "main_b0", "suite_b_faithful_osm__paris_bsg_osm__main"),
        ("Paris\n20%", "paris_bsg_osm", "div_b1_20", "suite_b_faithful_osm__paris_bsg_osm__div_b1_20"),
        ("BCN 1,350\n0%", "barcelona_eixample_osm", "main_b0", "suite_barcelona_oos__barcelona_eixample_osm__main"),
        ("BCN 1,350\n20%", "barcelona_eixample_osm", "div_b1_20", "suite_barcelona_oos__barcelona_eixample_osm__div_b1_20"),
        ("SLC\n0%", "slc_700e_sb_osm", "main_b0", "suite_b_faithful_osm__slc_700e_sb_osm__main"),
        ("SLC\n20%", "slc_700e_sb_osm", "div_b1_20", "suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20"),
    ]
    bar_specs = [
        ("Varaiya_2013_MP_Exact", "v10", "Varaiya uninf.", "#EF4444"),
        ("Varaiya_2013_MP_IncAware_Exact", "v10", "Varaiya inc.", "#991B1B"),
        ("Gregoire_2015_CA_BP_Exact", "v10", "Grégoire uninf.", "#F59E0B"),
        ("Gregoire_2015_CA_BP_IncAware_Exact", "v10", "Grégoire inc.", "#B45309"),
        ("SA_WH", "v8", "Soft hold", mod.C_NAVY),
        ("Upstream_FixedHold", "v8_fh", "Fixed hold", mod.C_TEAL),
        ("Upstream_NoHold", "v8_nh", "No-hold", mod.C_PURPLE),
    ]
    xg = np.arange(len(groups)); bw4 = 0.112
    ax_d.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    for bi, (pk, src, lbl, col) in enumerate(bar_specs):
        offs = (bi - 3.0) * bw4
        vals, elo, ehi = [], [], []
        sx, sy, slo, shi, saux = [], [], [], [], []
        for gl, scen, sm10, bk8 in groups:
            arm_aux = ""
            if src == "v10":
                if scen == "paris_bsg_osm":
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
                pk_clean = pk.replace("SA_WH", "SoftHold")
                sx.append(f"{gl.replace(chr(10),' ')} ({pk_clean})"); sy.append(v); slo.append(ci[0]); shi.append(ci[1]); saux.append(arm_aux)
        m_ok = np.isfinite(vals)
        ax_d.bar(xg[m_ok] + offs, np.array(vals)[m_ok], width=bw4 * 0.90, color=col, alpha=0.90, label=lbl, yerr=[np.array(elo)[m_ok], np.array(ehi)[m_ok]], error_kw=dict(lw=0.55, capsize=1.0, ecolor="#1E293B"), zorder=3)
        add_sr(fn, rows, "4d", pk.replace("SA_WH", "SoftHold"), sx, sy, slo, shi, saux, unit="pct_vs_fixed")
    ax_d.set_xticks(xg); ax_d.set_xticklabels([g[0] for g in groups], fontsize=4.95)
    ax_d.set_ylim(-68, 128); ax_d.set_ylabel("Delay change vs fixed (%)", fontsize=5.6)
    ax_d.set_title("Cross-city baselines: pressure vs metering (360-s; Paris Danton incl.)", fontsize=5.8, pad=4)
    ax_d.legend(loc="upper left", ncol=4, frameon=False, fontsize=4.35, columnspacing=0.65, handlelength=0.95, handletextpad=0.30)

    # 4e (Bot-Right): SLC directional soft-hold 2x2 approach matrix
    ax_e = fig.add_subplot(sub_bot[1])
    mod.panel_tag(ax_e, "e", dx=-0.24, dy=1.08)
    _clean_ax(ax_e, grid_axis="x")
    sg_map = [
        ("main_affected", "Main aff."),
        ("main_opposing", "Main opp."),
        ("crit_cross", "Crit. cross"),
        ("upstream_cross", "Up. cross"),
        ("downstream_cross", "Down. cross"),
        ("bypass_diverted", "Bypass div."),
    ]
    sim_all = b1.get("slc_simultaneous_movement_class_stats", {})
    s9_fam = mod.load_json(mod.EV25 / "v25_zero_sim_and_readonly_audit.json")["table_s9_live_44_cells"]["families"]
    s_b0_ref = sim_all.get("b0_SA_WH_Dir_Causal__Delayed_ACI_Ref_1", {}).get("classes", {})
    s_b0_alw = sim_all.get("b0_SA_WH_Dir_Causal__Always_Meter", {}).get("classes", {})
    s_b20_ref = sim_all.get("b20_SA_WH_Dir_Causal__Delayed_ACI_Ref_1", {}).get("classes", {})
    s_b20_alw = sim_all.get("b20_SA_WH_Dir_Causal__Always_Meter", {}).get("classes", {})
    ys = np.arange(len(sg_map))
    for yr_band in (1, 3, 5):
        ax_e.axhspan(yr_band - 0.45, yr_band + 0.45, color="#F8FAFC", alpha=0.92, zorder=0)
    ax_e.axvline(0, color=mod.C_SLATE, lw=0.75, ls="--")
    for sk_name, fam_key, sdict, dy_off, col, mk, lbl in (
        ("b0_dir_ref_aci_sim", "b0_Dir_Ref1", s_b0_ref, -0.27, mod.C_NAVY, "o", "0% Ref {1} (2/5)"),
        ("b0_dir_always_sim", "b0_Dir_Always", s_b0_alw, -0.09, mod.C_BLUE, "s", "0% Always (1/5)"),
        ("b20_dir_ref_aci_sim", "b20_Dir_Ref1", s_b20_ref, +0.09, mod.C_AMBER, "^", "20% Ref {1} (3/6)"),
        ("b20_dir_always_sim", "b20_Dir_Always", s_b20_alw, +0.27, mod.C_TEAL, "D", "20% Always (5/6)"),
    ):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for yi, (k, lb) in enumerate(sg_map):
            if k not in sdict:
                continue
            cd = sdict[k]
            p_unr = float(s9_fam[fam_key][k]["wilcoxon_p_holm_unrounded"])
            dm_v = float(cd["pct_mean"])
            m_lo, m_hi = [float(z) for z in cd["marginal_ci95_pct"]]
            sim_lo, sim_hi = [float(z) for z in cd["simultaneous_max_t_ci95_pct"]]
            ax_e.plot([sim_lo, sim_hi], [yi + dy_off, yi + dy_off], color=col, lw=0.70, alpha=0.85, zorder=3)
            ax_e.plot([m_lo, m_hi], [yi + dy_off, yi + dy_off], color=col, lw=1.85, alpha=0.92, zorder=4)
            ax_e.scatter([dm_v], [yi + dy_off], s=14, marker=mk, color=col, zorder=5, label=lbl if yi == 0 else None)
            sx.append(k); sy.append(dm_v); slo.append(sim_lo); shi.append(sim_hi)
            saux.append(f"marg=[{m_lo:.2f},{m_hi:.2f}];pHolm={p_unr:.4g}")
        add_sr(fn, rows, "4e", sk_name, sx, sy, slo, shi, saux, unit="pct_vs_fixed")
    ax_e.set_yticks(ys); ax_e.set_yticklabels([lb for _, lb in sg_map], fontsize=5.0)
    ax_e.set_ylim(7.15, -0.55); ax_e.set_xlim(-64, 28)
    ax_e.set_xlabel("Subgroup delay change (%)", fontsize=5.6)
    ax_e.set_title("SLC dir. soft hold 2×2 ($n=200$; thick: marg.)", fontsize=5.75, pad=4)
    ax_e.legend(loc="lower center", ncol=2, frameon=True, facecolor="white", framealpha=0.95, edgecolor="none", fontsize=4.45, handlelength=0.9, columnspacing=0.45, labelspacing=0.18)

    fig.subplots_adjust(left=0.078, right=0.915, top=0.930, bottom=0.060)
    mod.save_fig(fig, "Fig4")
    mod.save_csv(fn, rows)
