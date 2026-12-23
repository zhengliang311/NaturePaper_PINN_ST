#!/usr/bin/env python3
"""Publication-grade Fig. 5 and Fig. 6 builders for Nature Cities v26.1.

v26.0 visual upgrades (zero new simulations, zero developmental clutter):
  - Fig. 5:
      * 5a: Single-seed gap rule & Paris through-lanes schematic + 1-s vs 5-s taxonomy (n=600).
      * 5b: Pre-actuation hit share (probed alerts vs all {1} alerts hitting <=70 s).
      * 5c (UPGRADED from internal v12 bug-stepdown!): Direct per-probe cost attribution comparing
        already-hit (<=70 s) vs unresolved (>70 s) probes on Barcelona 0% (+7.37 [64.8%] vs +4.00
        [2.87x/probe]) alongside Salt Lake City 0% & 20% (20%: zero cost, 7/8 lagged guards saturated).
      * 5d (CLEANED!): Three single-target all-event counterfactual worlds (external Y(0), fixed pi_0,
        live pi_{>i}) on SLC 0% & 20% without developmental Paris n=6 clutter!
  - Fig. 6: Native 6.93-in print width, EVERY non-subscript embedded Arial span >= 6.11 pt,
    0 PyMuPDF overlaps, displaying exact cancel-only additive isolation (G-P = (B-P) + (G-B)),
    within-corridor replication on 40 unseen histories (0%, 5-s noisy sensor, 20% diversion),
    time x approach x cohort breakdown (+7.00 later departures & 43/44 offset co-occurrence),
    full-policy shift delay vs fixed timing, and symmetric approach contrasts (G-P, P-C, G-A).
"""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from typing import Any
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
from matplotlib.patches import FancyBboxPatch, Rectangle
import numpy as np
from scipy.stats import wilcoxon


def _clean_ax56(ax, grid_axis: str = "y") -> None:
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


def _draw_lane_schematic(ax) -> None:
    """Nature-grade vector road schematic: single-seed gap rule & Paris through lanes."""
    ax.set_xlim(0, 10.60)
    ax.set_ylim(0, 3.45)
    ax.axis("off")

    # Subtle vertical hairline divider between the two mini-schematics
    ax.plot([4.96, 4.96], [0.15, 3.25], color="#E2E8F0", lw=0.75)

    # Left: Single-seed gap rule with rounded vehicle capsules & dimension bracket
    ax.add_patch(FancyBboxPatch((0.06, 0.84), 4.38, 1.38, boxstyle="round,pad=0.0,rounding_size=0.08", facecolor="#F1F5F9", edgecolor="#94A3B8", lw=0.65))
    ax.add_patch(Rectangle((2.16, 0.86), 2.26, 1.34, facecolor="#DBEAFE", edgecolor="none", alpha=0.58))
    ax.plot([4.42, 4.42], [0.78, 2.28], color="#0F172A", lw=1.7)
    ax.text(4.42, 2.38, "Stop\nline", ha="center", va="bottom", fontsize=4.8, fontweight="bold", color="#0F172A", linespacing=1.1)
    # Dimension bracket for <=25 m seed zone
    ax.plot([2.16, 4.42], [0.58, 0.58], color="#2563EB", lw=0.75)
    ax.plot([2.16, 2.16], [0.50, 0.68], color="#2563EB", lw=0.75)
    ax.plot([4.42, 4.42], [0.50, 0.68], color="#2563EB", lw=0.75)
    ax.text(3.15, 0.24, "≤25 m seed", ha="center", va="center", fontsize=4.55, fontweight="bold", color="#1D4ED8")
    # Rounded vehicle capsules
    ax.add_patch(FancyBboxPatch((3.72, 1.06), 0.60, 0.54, boxstyle="round,pad=0.0,rounding_size=0.18", fc="#0F766E", ec="white", lw=0.7))
    ax.text(4.02, 1.33, "$v_0$", ha="center", va="center", fontsize=4.85, color="white", fontweight="bold")
    ax.add_patch(FancyBboxPatch((1.52, 1.06), 0.60, 0.54, boxstyle="round,pad=0.0,rounding_size=0.18", fc="#E2E8F0", ec="#C0392B", lw=0.85, ls="--"))
    ax.text(1.82, 1.33, "$v_1$", ha="center", va="center", fontsize=4.85, color="#7F1D1D", fontweight="bold")
    ax.annotate("", xy=(3.68, 1.33), xytext=(2.16, 1.33), arrowprops=dict(arrowstyle="<->", color="#C0392B", lw=0.85))
    ax.text(2.90, 1.92, "18 m > 15 m\n(cuts chain)", ha="center", va="center", fontsize=4.45, color="#C0392B", fontweight="bold", linespacing=1.12)
    ax.text(2.25, 3.06, "Single-seed chain rule", ha="center", va="center", fontsize=5.35, fontweight="bold", color="#1B3B6F")

    # Right: Paris legal through lanes vs excluded dead-end L0
    ax.add_patch(FancyBboxPatch((5.46, 0.64), 1.96, 1.88, boxstyle="round,pad=0.0,rounding_size=0.08", facecolor="#F1F5F9", edgecolor="#94A3B8", lw=0.65))
    ax.add_patch(FancyBboxPatch((8.10, 1.27), 1.96, 1.25, boxstyle="round,pad=0.0,rounding_size=0.08", facecolor="#F1F5F9", edgecolor="#94A3B8", lw=0.65))
    ax.add_patch(Rectangle((5.48, 0.66), 1.92, 0.60, facecolor="#FEE2E2", edgecolor="none", alpha=0.55, hatch="///"))
    for y_sep in (1.27, 1.90):
        ax.plot([5.48, 7.40], [y_sep, y_sep], color="#94A3B8", lw=0.6, ls="--")
    ax.plot([8.12, 10.04], [1.90, 1.90], color="#94A3B8", lw=0.6, ls="--")
    for li, yc in ((2, 2.21), (1, 1.58), (0, 0.96)):
        ax.text(5.68, yc, f"L{li}", ha="left", va="center", fontsize=4.85, color="#991B1B" if li == 0 else "#334155", fontweight="bold")
    for li, yc in ((1, 2.21), (0, 1.58)):
        ax.text(9.86, yc, f"L{li}", ha="right", va="center", fontsize=4.85, color="#334155", fontweight="bold")
    ax.annotate("", xy=(8.08, 2.21), xytext=(7.44, 2.21), arrowprops=dict(arrowstyle="-|>", color="#0F766E", lw=1.15, mutation_scale=7.5))
    ax.annotate("", xy=(8.08, 1.58), xytext=(7.44, 1.58), arrowprops=dict(arrowstyle="-|>", color="#0F766E", lw=1.15, mutation_scale=7.5))
    ax.plot([7.44, 7.76], [0.96, 0.96], color="#C0392B", lw=1.1)
    ax.text(7.86, 0.96, "×", ha="center", va="center", fontsize=7.0, color="#C0392B", fontweight="bold")
    ax.text(9.26, 0.92, "Dead-end L0\n(excluded)", ha="center", va="center", fontsize=4.65, color="#C0392B", fontweight="bold", linespacing=1.15)
    ax.text(7.82, 3.06, "Paris through lanes", ha="center", va="center", fontsize=5.35, fontweight="bold", color="#1B3B6F")
    ax.text(7.88, 0.24, "Up. 3-lane → Down. 2-lane", ha="center", va="center", fontsize=4.55, color="#334155")


def build_fig5(mod: Any) -> None:
    """Fig. 5: Queue-chain endpoints, pre-actuation observability, per-probe cost split & 3-world coverage."""
    fn = "Source_Data_Fig5.csv"
    c1a = mod.load_json(mod.EV12 / "v12_c1a_connected_endpoint_bundles.json")
    hm13 = mod.load_json(mod.EV13 / "v13_c1_homogeneous_all_event_targets.json")
    c2_15 = mod.load_json(mod.EV15 / "v15_c2_through_and_internal_lane_audit.json")
    v23_aud = mod.load_json(mod.EV23 / "v23_deterministic_audit.json")
    v25_aud = mod.load_json(mod.EV25 / "v25_zero_sim_and_readonly_audit.json")
    v25_1 = mod.load_json(mod.EV25 / "v25_1_armB_and_true_cont_summary.json")

    fig = plt.figure(figsize=(7.35, 4.90))
    gs = GridSpec(1, 3, figure=fig, width_ratios=[1.12, 1.08, 1.32], wspace=0.29)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # 5a: Lane schematic + 1-s primary vs 5-s sensitivity (n=600)
    sub_a = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0], height_ratios=[0.44, 1.00], hspace=0.24)
    ax_sch = fig.add_subplot(sub_a[0])
    mod.panel_tag(ax_sch, "a", dx=-0.13, dy=1.08)
    _draw_lane_schematic(ax_sch)

    ax = fig.add_subplot(sub_a[1])
    _clean_ax56(ax, grid_axis="y")
    ct_list = [
        ("slc_700e_sb_osm", "SLC\n(402 m; 5 tr.)"),
        ("barcelona_imd_1875", "Barcelona\n(151 m; 4 tr.)"),
        ("paris_bsg_osm", "Paris*\n(202 m; 2 tr.)"),
    ]
    x5 = np.arange(len(ct_list))
    w5 = 0.195
    loc_p = [100.0 * c2_15["cities"][c]["counts_of_200"]["y_local_25m"] / 200.0 for c, _ in ct_list]
    chn_p = [100.0 * c2_15["cities"][c]["counts_of_200"]["y_primary_ext_pool_25m"] / 200.0 for c, _ in ct_list]
    lan_p = [100.0 * c2_15["cities"][c]["counts_of_200"]["y_v15_strict_through_ext_25m"] / 200.0 for c, _ in ct_list]
    phy_p = [100.0 * c2_15["cities"][c]["counts_of_200"]["y_v15_phys_int_pool_25m"] / 200.0 for c, _ in ct_list]

    ax.bar(x5 - 1.5 * w5, loc_p, width=w5 * 0.90, color=mod.C_LGRAY, edgecolor=mod.C_SLATE, lw=0.45, label="Local ≤25 m", zorder=3)
    ax.bar(x5 - 0.5 * w5, chn_p, width=w5 * 0.90, color=mod.C_NAVY, alpha=0.92, label="Ext. chain (1-s prim.)", zorder=3)
    ax.bar(x5 + 0.5 * w5, lan_p, width=w5 * 0.90, color=mod.C_TEAL, alpha=0.90, hatch="///", edgecolor="white", lw=0.35, label="Through-lane (1-s)", zorder=3)
    ax.bar(x5 + 1.5 * w5, phy_p, width=w5 * 0.90, color=mod.C_AMBER, alpha=0.88, label="Phys. + int. (1-s)", zorder=3)

    pa1_s1 = v23_aud["stage1_and_stage2_pre_actuation_audit"]["stage1_c1a_cal"]
    pre70_s1 = {c: int(pa1_s1[f"{c}__b0"]["all_200"]["y_conn_25m_pre_act_61_70s"]) for c, _ in ct_list}
    pre70_s5 = {c: int(pa1_s1[f"{c}__b0"]["all_200"]["y_conn_sust5s_pre_act_61_70s"]) for c, _ in ct_list}
    for i, (ck, _) in enumerate(ct_list):
        ci = c2_15["cities"][ck]
        ct = ci["counts_of_200"]
        n_loc = ct["y_local_25m"]
        n_fl = n_loc - ct["y_primary_ext_pool_25m"]
        n_s5 = ct["y_primary_ext_pool_sust5s"]
        if ck == "paris_bsg_osm":
            note = f"{ct['y_primary_ext_pool_25m']}/200 (stopped)\n5-s:{n_s5} | ≤70s:{pre70_s1[ck]}"
            col_t = mod.C_CORAL
        else:
            note = f"−{n_fl}/{n_loc} loc.\n5-s:{n_s5} | ≤70s:{pre70_s1[ck]}"
            col_t = mod.C_SLATE
        ax.text(i, max(loc_p[i], chn_p[i], lan_p[i], phy_p[i]) + 2.5, note, ha="center", va="bottom", fontsize=4.75, color=col_t, fontweight="bold")

    ax.set_xticks(x5); ax.set_xticklabels([lb for _, lb in ct_list], fontsize=5.15)
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.spines["left"].set_bounds(0, 100)
    ax.tick_params(axis="y", labelsize=5.2)
    ax.set_ylim(0, 134)
    ax.set_ylabel("Baseline episodes (%)", fontsize=5.8)
    ax.set_title("1-s primary vs 5-s sensitivity (n = 600)", fontsize=5.50, pad=4)
    ax.legend(loc="upper left", ncol=1, frameon=False, fontsize=4.75, handlelength=1.1)

    add_sr(fn, rows, "5a", "local_contact_25m", [c for c, _ in ct_list], loc_p, unit="percent")
    add_sr(fn, rows, "5a", "primary_ext_pooled_25m", [c for c, _ in ct_list], chn_p,
           auxs=[f"rho_pool={c1a['cities'][c]['spearman_conn_tail_vs_crit_rho'][0]:.4f};pre70_1s={pre70_s1[c]}/200" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a", "strict_through_lane_ext_25m", [c for c, _ in ct_list], lan_p,
           auxs=[f"tracks={len(c2_15['cities'][c]['track_meta']['through_tracks'])};dead_chg={c2_15['cities'][c]['diffs_summary']['v14_with_dead_vs_v15_through_only_changed']}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a", "phys_internal_link_pool_25m", [c for c, _ in ct_list], phy_p,
           auxs=[f"phys_through={c2_15['cities'][c]['counts_of_200']['y_v15_phys_int_through_25m']}/200;L_phys={c2_15['cities'][c]['track_meta']['L_phys_m']}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a_preact_61_70s", "preact_61_70s_1s_count", [c for c, _ in ct_list], [pre70_s1[c] for c, _ in ct_list],
           auxs=[f"of_200;preact_5s={pre70_s5[c]}/200;min_thit_s={pa1_s1[f'{c}__b0']['all_200']['min_thit_minus_t0_s']:.0f}" for c, _ in ct_list], unit="episodes_of_200")

    # 5b (top-mid): Separated probe vs singleton-alert pre-actuation share
    # 5c (bot-mid): Direct per-probe cost attribution (pre-70 s already-hit vs unresolved)
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1], height_ratios=[0.96, 1.04], hspace=0.50)
    ax_p = fig.add_subplot(sub_b[0])
    mod.panel_tag(ax_p, "b", dx=-0.22, dy=1.16)
    _clean_ax56(ax_p, grid_axis="y")
    s2_tbl = v23_aud["stage2_singleton_alert_pre_act_table"]
    pc_all = v25_aud["path_c_per_probe_join"]
    s2_ord = [("bcn1875_b0", "BCN 0%"), ("slc_b0", "SLC 0%"), ("slc_b20", "SLC 20%")]
    xp2 = np.arange(len(s2_ord)); w_p2 = 0.42
    prb_hit_pct = [100.0 * s2_tbl[k]["aug_ipw20_probed_pre_act"] / s2_tbl[k]["aug_ipw20_probed_total"] for k, _ in s2_ord]
    alt_hit_pct = [float(s2_tbl[k]["aug_ipw20_singleton_alerts_pre_act_pct"]) for k, _ in s2_ord]

    ax_p.bar(xp2 - w_p2 / 2, prb_hit_pct, width=w_p2 * 0.84, color=mod.C_CORAL, alpha=0.92, label="Probed alerts ≤70 s", zorder=3)
    ax_p.bar(xp2 + w_p2 / 2, alt_hit_pct, width=w_p2 * 0.84, color=mod.C_NAVY, alpha=0.88, label="All {1} alerts ≤70 s", zorder=3)
    for i, (sk, _) in enumerate(s2_ord):
        d = s2_tbl[sk]
        ax_p.text(i - w_p2 / 2 - 0.02, prb_hit_pct[i] + 2.8, f"{d['aug_ipw20_probed_pre_act']}/{d['aug_ipw20_probed_total']}", ha="center", va="bottom", fontsize=4.75, fontweight="bold", color=mod.C_CORAL)
        ax_p.text(i + w_p2 / 2 + 0.02, alt_hit_pct[i] + 2.8, f"{d['aug_ipw20_singleton_alerts_pre_act']}/{d['aug_ipw20_singleton_alerts_total']}", ha="center", va="bottom", fontsize=4.75, fontweight="bold", color=mod.C_NAVY)
    ax_p.set_xticks(xp2); ax_p.set_xticklabels([lb for _, lb in s2_ord], fontsize=4.95)
    ax_p.set_yticks([0, 20, 40, 60, 80, 100])
    ax_p.spines["left"].set_bounds(0, 100)
    ax_p.tick_params(axis="y", labelsize=4.9)
    ax_p.set_ylim(0, 118)
    ax_p.set_ylabel("Hit by +70 s (%)", fontsize=5.3)
    ax_p.set_title("Pre-actuation hit share (separated denoms)", fontsize=5.15, pad=4)
    ax_p.legend(loc="upper right", frameon=False, fontsize=4.75, handlelength=0.9)

    add_sr(fn, rows, "5b_preact_stage2", "probed_alerts_hit_le70s_pct", [k for k, _ in s2_ord], prb_hit_pct,
           auxs=[f"{s2_tbl[k]['aug_ipw20_probed_pre_act']}/{s2_tbl[k]['aug_ipw20_probed_total']}" for k, _ in s2_ord], unit="percent")
    add_sr(fn, rows, "5b_preact_stage2", "all_singleton1_alerts_hit_le70s_pct", [k for k, _ in s2_ord], alt_hit_pct,
           auxs=[f"{s2_tbl[k]['aug_ipw20_singleton_alerts_pre_act']}/{s2_tbl[k]['aug_ipw20_singleton_alerts_total']}" for k, _ in s2_ord], unit="percent")

    # 5c (UPGRADED!): Per-probe shift-average delay split (Pre-70 s already-hit vs Unresolved at 70 s)
    ax_c = fig.add_subplot(sub_b[1])
    mod.panel_tag(ax_c, "c", dx=-0.22, dy=1.16)
    _clean_ax56(ax_c, grid_axis="y")
    bcn_pc = pc_all["bcn1875_b0"]
    s0_pc = pc_all["slc_b0"]
    s2_pc = pc_all["slc_b20"]
    s2_dg = v25_1["strata"]["slc_b20"]["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    n_cancel = s2_dg["n_cancelled_preact_probes"]
    c_bars = [
        ("BCN 0%\nPre-70 s\n(37 prb.)", float(bcn_pc["shift_avg_20hist_stats"]["pre70_full"]["mean"]), bcn_pc["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"], mod.C_CORAL, "64.8%"),
        ("BCN 0%\nUnres.\n(7 prb.)", float(bcn_pc["shift_avg_20hist_stats"]["unresolved_full"]["mean"]), bcn_pc["shift_avg_20hist_stats"]["unresolved_full"]["ci95_t"], mod.C_AMBER, f"{bcn_pc['per_probe_mean_vehh']['ratio_unr_over_pre']:.2f}×/prb"),
        ("SLC 0%\nPre-70 s\n(7 prb.)", float(s0_pc["shift_avg_20hist_stats"]["pre70_full"]["mean"]), s0_pc["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"], mod.C_NAVY, "spans 0"),
        ("SLC 20%\nPre-70 s\n(8 prb.)", float(s2_pc["shift_avg_20hist_stats"]["pre70_full"]["mean"]), s2_pc["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"], mod.C_TEAL, "exact 0"),
    ]
    xc5 = np.arange(len(c_bars))
    ax_c.axhline(0, color=mod.C_SLATE, lw=0.75, ls="--")
    ax_c.axvline(1.5, color="#E2E8F0", lw=0.75, ls=":")
    for ci, (clb, mv, ci95, col, tag) in enumerate(c_bars):
        lo, hi = float(ci95[0]), float(ci95[1])
        ax_c.bar([ci], [mv], width=0.58, color=col, alpha=0.90, yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.75, capsize=1.6, ecolor="#0F172A"), zorder=3)
        yt = max(hi, mv) + 1.1
        ax_c.text(ci, yt, f"{mv:+.2f}\n({tag})", ha="center", va="bottom", fontsize=4.75, fontweight="bold", color=col, linespacing=1.25)
    ax_c.set_xticks(xc5); ax_c.set_xticklabels([x[0] for x in c_bars], fontsize=4.75)
    ax_c.tick_params(axis="y", labelsize=4.9)
    ax_c.set_ylim(-12.0, 34.0)
    ax_c.set_ylabel("Shift-avg. Δ (veh-h)", fontsize=5.3)
    ax_c.set_title("Per-probe delay: pre-70 s vs unresolved", fontsize=5.15, pad=4)

    add_sr(
        fn, rows, "5c_probe_cost", "per_probe_cost_pre70_vs_unresolved",
        ["bcn_pre70_37", "bcn_unresolved_7", "slc0_pre70_7", "slc0_unresolved_26", "slc20_pre70_8", "slc20_unresolved_18"],
        [
            pc_all["bcn1875_b0"]["shift_avg_20hist_stats"]["pre70_full"]["mean"],
            pc_all["bcn1875_b0"]["shift_avg_20hist_stats"]["unresolved_full"]["mean"],
            pc_all["slc_b0"]["shift_avg_20hist_stats"]["pre70_full"]["mean"],
            pc_all["slc_b0"]["shift_avg_20hist_stats"]["unresolved_full"]["mean"],
            pc_all["slc_b20"]["shift_avg_20hist_stats"]["pre70_full"]["mean"],
            pc_all["slc_b20"]["shift_avg_20hist_stats"]["unresolved_full"]["mean"],
        ],
        [
            pc_all["bcn1875_b0"]["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"][0],
            pc_all["bcn1875_b0"]["shift_avg_20hist_stats"]["unresolved_full"]["ci95_t"][0],
            pc_all["slc_b0"]["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"][0],
            pc_all["slc_b0"]["shift_avg_20hist_stats"]["unresolved_full"]["ci95_t"][0],
            pc_all["slc_b20"]["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"][0],
            pc_all["slc_b20"]["shift_avg_20hist_stats"]["unresolved_full"]["ci95_t"][0],
        ],
        [
            pc_all["bcn1875_b0"]["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"][1],
            pc_all["bcn1875_b0"]["shift_avg_20hist_stats"]["unresolved_full"]["ci95_t"][1],
            pc_all["slc_b0"]["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"][1],
            pc_all["slc_b0"]["shift_avg_20hist_stats"]["unresolved_full"]["ci95_t"][1],
            pc_all["slc_b20"]["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"][1],
            pc_all["slc_b20"]["shift_avg_20hist_stats"]["unresolved_full"]["ci95_t"][1],
        ],
        auxs=[
            f"share=64.8pct;per_probe={pc_all['bcn1875_b0']['per_probe_mean_vehh']['pre70']:+.2f};slot4=12_of_12",
            f"share=35.2pct;per_probe={pc_all['bcn1875_b0']['per_probe_mean_vehh']['unresolved']:+.2f};ratio={pc_all['bcn1875_b0']['per_probe_mean_vehh']['ratio_unr_over_pre']:.2f}x",
            f"per_probe={pc_all['slc_b0']['per_probe_mean_vehh']['pre70']:+.2f};spans_zero",
            f"per_probe={pc_all['slc_b0']['per_probe_mean_vehh']['unresolved']:+.2f};spans_zero",
            f"per_probe={s2_pc['per_probe_mean_vehh']['pre70']:.3f}"
            f";lag_sat={s2_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{n_cancel}"
            f";exec_green_chg={s2_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{n_cancel}",
            f"per_probe={pc_all['slc_b20']['per_probe_mean_vehh']['unresolved']:+.2f};spans_zero",
        ],
        unit="veh_h_per_shift",
    )

    # 5d (right column): Clean single-target 3-world all-event coverage (including Gated G true online!)
    ax = fig.add_subplot(gs[2])
    mod.panel_tag(ax, "d", dx=-0.15, dy=1.08)
    _clean_ax56(ax, grid_axis="y")
    ax.axvspan(2.5, 5.55, color="#F8FAFC", alpha=0.90, zorder=0)
    arm_clean = {
        "Baseline_Fixed": "fixed_timing",
        "Always_Meter": "always_meter",
        "ExAnte_NetBenefit": "ex_ante_net_benefit",
        "Mondrian_Aug_Censored": "censored_updating",
        "Mondrian_Aug_IPW20": "uncond_probing_20",
        "Cancel_Only_PreAct_IPW20": "cancel_only_probing",
        "Cond_PreAct_Gated_IPW20": "preact_gated_probing",
        "Censored_PreAct_Obs": "preact_sensing_only",
        "Cond_PreAct_SensorNoise_IPW20": "noisy_sensor_gated",
    }
    s_groups = [
        ("slc_b0", "Mondrian_Aug_Censored", "Cens.", "hm13"),
        ("slc_b0", "Mondrian_Aug_IPW20", "Probe-wt.", "hm13"),
        ("slc_b0", "Cond_PreAct_Gated_IPW20", "Gated", "v25"),
        ("slc_b20", "Mondrian_Aug_Censored", "Cens.", "hm13"),
        ("slc_b20", "Mondrian_Aug_IPW20", "Probe-wt.", "hm13"),
        ("slc_b20", "Cond_PreAct_Gated_IPW20", "Gated", "v25"),
    ]
    x_w = np.arange(len(s_groups))
    bw = 0.255
    worlds = [
        ("world_external_all_baseline", "world_bar0", "Ext. $Y(\\bar{0})$", mod.C_LGRAY),
        ("world_homogeneous_pi0", "world_pi0", "Fixed $\\pi_0$", mod.C_NAVY),
        ("world_homogeneous_pi_cont", "world_true_online_pi_cont", "Live $\\pi_{>i}^{\\mathrm{online}}$", mod.C_TEAL),
    ]
    ax.axhline(90.0, color=mod.C_SLATE, lw=0.80, ls=":", zorder=2)
    ax.text(5.45, 90.8, "Nominal 90% target", ha="right", va="bottom", fontsize=4.65, color="#475569", fontweight="bold")
    world_values = []
    for wi, (wk13, wk25, wlb, wcol) in enumerate(worlds):
        off = (wi - 1.0) * bw
        fracs = []
        for st, ak, _, src in s_groups:
            if src == "hm13":
                world = hm13["strata"][st]["arms"][ak][wk13]
                n_neg = world["n_neg"]
                fracs.append(f"{round(world['neg_all'] * n_neg)}/{n_neg}")
            else:
                fracs.append(v25_1["strata"][st]["new_arm_diagnostics"][ak]["coverage_4worlds"][wk25]["neg_frac"])
        vals = [float(100 * Fraction(frac)) for frac in fracs]
        ec = mod.C_SLATE if wi == 0 else "none"
        ax.bar(x_w + off, vals, width=bw * 0.88, color=wcol, edgecolor=ec, lw=0.4, alpha=0.92, label=wlb, zorder=3)
        world_values.append(vals)
        add_sr(fn, rows, "5d_3worlds", wk25, [f"{st}__{arm_clean[ak]}" for st, ak, _, _ in s_groups], vals,
               auxs=[f"frac={frac}" for frac in fracs], unit="percent")

    # De-collide triple bar-top numbers cleanly with staggered middle label & gentle outer nudge
    for x, group in zip(x_w, zip(*world_values)):
        for wi, v in enumerate(group):
            xi = x + (wi - 1) * bw + (-0.04 if wi == 0 else (0.04 if wi == 2 else 0.0))
            if wi == 1:
                ax.plot([x, x], [v + 0.30, max(group) + 1.90], color=mod.C_NAVY, lw=0.50, alpha=0.65, zorder=4)
            ax.annotate(f"{v:.1f}", xy=(xi, max(group) if wi == 1 else max(v, group[1])),
                        xytext=(0, 10.5 if wi == 1 else 2.2), textcoords="offset points",
                        ha="center", va="bottom", fontsize=4.65, fontweight="bold",
                        color=(mod.C_SLATE, mod.C_NAVY, mod.C_TEAL)[wi])

    # Export complete 4-world true online vs fixed-future coverage audit for B, G, S!
    world_keys = ["world_bar0", "world_pi0", "world_true_online_pi_cont", "world_fixed_future_pi_cont"]
    gated = [s["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"] for s in v25_1["strata"].values()]
    n_events = sum(dg["n_events"] for dg in gated)
    disagreements = sum(dg["n_disagree_true_online_vs_fixed_future_pi_cont"] for dg in gated)
    shifts = sum(dg["n_events_later_action_diff_under_true_online"] for dg in gated)
    for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
        for ak in ("Cancel_Only_PreAct_IPW20", "Cond_PreAct_Gated_IPW20", "Censored_PreAct_Obs"):
            dg = v25_1["strata"][st]["new_arm_diagnostics"][ak]
            cw = dg["coverage_4worlds"]
            add_sr(
                fn, rows, "5d_true_online_pi_cont", f"{st}__{arm_clean[ak]}",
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

    ax.axvline(2.5, color="#CBD5E1", lw=0.75, ls=":")
    ax.text(1.0, 86.2, "SLC 0%", ha="center", va="center", fontsize=5.1, fontweight="bold", color=mod.C_NAVY)
    ax.text(4.0, 86.2, "SLC 20%", ha="center", va="center", fontsize=5.1, fontweight="bold", color=mod.C_TEAL)
    ax.text(
        0.50, 0.985,
        "Gated online vs fixed future (BCN 0%: 100% across worlds)\n"
        f"{disagreements}/{n_events} label disagreements ({shifts}/{n_events} detected action shifts)",
        transform=ax.transAxes, ha="center", va="top", fontsize=4.75, color=mod.C_NAVY,
        bbox=dict(boxstyle="round,pad=0.26", fc="#EFF6FF", ec="none", alpha=0.95),
    )
    ax.set_xlim(-0.55, 5.55)
    ax.set_xticks(x_w); ax.set_xticklabels([lb for _, _, lb, _ in s_groups], fontsize=4.85)
    ax.tick_params(axis="y", labelsize=5.1)
    ax.set_ylim(54, 107)
    ax.set_yticks([60, 70, 80, 90, 100])
    ax.spines["left"].set_bounds(54, 100)
    ax.set_ylabel("All-event negative coverage (%)", fontsize=5.6)
    ax.set_title("Single-target 3-world coverage ($n = 20$)", fontsize=5.65, pad=4)
    ax.legend(loc="upper center", bbox_to_anchor=(0.50, 0.875), ncol=3, frameon=False,
              fontsize=4.65, handlelength=0.85, columnspacing=0.55)

    fig.subplots_adjust(left=0.068, right=0.985, top=0.915, bottom=0.110)
    mod.save_fig(fig, "Fig5")
    mod.save_csv(fn, rows)


def build_fig6(mod: Any) -> None:
    """Fig. 6: Native 6.93-in print width, embedded non-subscript Arial >= 6.11 pt."""
    fn = "Source_Data_Fig6.csv"
    c1b = mod.load_json(mod.EV12 / "v12_c1b_decisive_causal_bifurcation.json")
    c1_14 = mod.load_json(mod.EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    v24_1 = mod.load_json(mod.EV24 / "v24_1_bcn_path_ab_summary.json")
    v25_aud = mod.load_json(mod.EV25 / "v25_zero_sim_and_readonly_audit.json")
    v25_1 = mod.load_json(mod.EV25 / "v25_1_armB_and_true_cont_summary.json")
    v25_2 = mod.load_json(mod.EV25 / "v25_2_oos_transfer_and_sensor_summary.json")

    fig = plt.figure(figsize=(6.93, 7.15))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.24, 1.00], width_ratios=[1.08, 1.20], wspace=0.29, hspace=0.43)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    d_bcn = c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]

    # ------------------------------------------------------------------
    # 6a (TOP-LEFT): Left = BCN 0% In-Sample Additive Decomposition (G-P = (B-P) + (G-B))
    #                Right = Within-corridor replication (t21-t40: BCN 0% OOS + G_noisy & BCN 20% OOS)
    # ------------------------------------------------------------------
    # Use the top row's gutter for the paired contrasts without changing the bottom row.
    top = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, :], wspace=0.16)
    sub_a = GridSpecFromSubplotSpec(1, 2, subplot_spec=top[0], width_ratios=[0.98, 1.02], wspace=0.205)
    ax_a1 = fig.add_subplot(sub_a[0])
    ax_a2 = fig.add_subplot(sub_a[1])
    mod.panel_tag(ax_a1, "a", dx=-0.34, dy=1.08)
    _clean_ax56(ax_a1, grid_axis="y")
    _clean_ax56(ax_a2, grid_axis="y")

    b1 = v25_1["strata"]["bcn1875_b0"]["paired_contrasts_20hist"]
    b1_fiel = v25_1["strata"]["bcn1875_b0"]["fieller_surcharge_recovery_G"]
    bcn_bars = [
        ("Aug_IPW20_minus_Censored_ref", "P−C", mod.C_CORAL),
        ("Cancel_Only_minus_Aug_IPW20", "B−P", mod.C_PURPLE),
        ("Cond_Gated_minus_Cancel_Only", "G−B", mod.C_BLUE),
        ("Cond_Gated_minus_Aug_IPW20", "G−P", mod.C_NAVY),
        ("Cond_Gated_minus_Censored", "G−C", mod.C_TEAL),
    ]
    xb1 = np.arange(len(bcn_bars))
    ax_a1.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    for i, (ck, clb, col) in enumerate(bcn_bars):
        st_d = b1[ck]["total"]
        mv = float(st_d["mean"])
        lo, hi = [float(z) for z in st_d["ci95_t"]]
        ax_a1.bar([i], [mv], width=0.60, color=col, alpha=0.90,
                  yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.80, capsize=1.7, ecolor="#0F172A"), zorder=3)
        yt = hi + 0.9 if mv >= 0 else lo - 0.9
        ax_a1.text(i, yt, f"{mv:+.1f}", ha="center", va="bottom" if mv >= 0 else "top", fontsize=6.25, fontweight="bold", color=col)
    if b1_fiel.get("bounded"):
        f_txt = f"Recov: {b1_fiel['point_pct']:.1f}% ({b1_fiel['ci95_fieller_pct'][0]:.0f}–{b1_fiel['ci95_fieller_pct'][1]:.0f}%)"
    else:
        f_txt = f"Recov: {b1_fiel['point_pct']:.1f}%"
    ax_a1.text(
        0.50, 0.985, f_txt,
        transform=ax_a1.transAxes, ha="center", va="top", fontsize=6.25, color=mod.C_SLATE,
        bbox=dict(boxstyle="round,pad=0.14", fc="#F1F5F9", ec="none", alpha=0.95),
    )
    ax_a1.set_xticks(xb1)
    ax_a1.set_xticklabels([lb for _, lb, _ in bcn_bars], fontsize=6.25)
    ax_a1.tick_params(axis="y", labelsize=6.35)
    ax_a1.set_xlim(-0.47, 4.37)
    # Lock identical y-axis scale across 6a-left and 6a-right so y=0 is one crisp horizon!
    ax_a1.set_ylim(-23.5, 34.5)
    ax_a1.set_yticks([-20, -10, 0, 10, 20, 30])
    ax_a1.set_ylabel("Paired Δ delay\n(veh-h/shift)", fontsize=6.5)
    ax_a1.set_title("BCN 0% (in-sample)", fontsize=6.55, pad=4)

    # Right subpanel 6a2: Pre-registered unseen OOS histories (n=20/stratum)
    oos0 = v25_2["strata"]["bcn1875_b0_oos"]["paired_contrasts_20hist"]
    oos20 = v25_2["strata"]["bcn1875_b20_oos"]["paired_contrasts_20hist"]
    oos_items = [
        (oos0["Aug_IPW20_minus_Censored"]["total"], "P−C", mod.C_CORAL),
        (oos0["Cond_Gated_minus_Aug_IPW20"]["total"], "G−P", mod.C_NAVY),
        (oos0["SensorNoise_minus_Aug_IPW20"]["total"], "Gn−P", mod.C_TEAL),
        (oos20["Aug_IPW20_minus_Censored"]["total"], "P−C", mod.C_AMBER),
        (oos20["Cond_Gated_minus_Aug_IPW20"]["total"], "G−P", mod.C_PURPLE),
    ]
    xb2 = np.array([0.0, 0.96, 2.03, 3.09, 4.05])
    ax_a2.axvspan(2.48, 4.50, color="#F8FAFC", alpha=0.90, zorder=0)
    ax_a2.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    ax_a2.axvline(2.48, color="#CBD5E1", lw=0.85, ls=":")
    for xi, (sd_o, lb_o, col_o) in zip(xb2, oos_items):
        mv = float(sd_o["mean"]); lo, hi = [float(z) for z in sd_o["ci95_t"]]
        ax_a2.bar([xi], [mv], width=0.62, color=col_o, alpha=0.90,
                  yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.80, capsize=1.7, ecolor="#0F172A"), zorder=3)
        yt = hi + 0.9 if mv >= 0 else lo - 0.9
        ax_a2.text(xi, yt, f"{mv:+.1f}", ha="center", va="bottom" if mv >= 0 else "top", fontsize=6.25, fontweight="bold", color=col_o)
    ax_a2.text(1.00, 33.2, "0% bypass", ha="center", va="top", fontsize=6.25, fontweight="bold", color=mod.C_NAVY)
    ax_a2.text(3.45, 33.2, "20% div.", ha="center", va="top", fontsize=6.25, fontweight="bold", color=mod.C_PURPLE)
    ax_a2.set_xticks(xb2)
    ax_a2.set_xticklabels([lb for _, lb, _ in oos_items], fontsize=6.25)
    ax_a2.tick_params(axis="y", labelsize=6.35)
    ax_a2.set_xlim(-0.48, 4.43)
    ax_a2.set_ylim(-23.5, 34.5)
    ax_a2.set_yticks([-20, -10, 0, 10, 20, 30])
    ax_a2.set_title("Unseen BCN (n=20)", x=0.45, fontsize=6.55, pad=4)

    # Export mechanism contrasts & complete 20-history paired vectors with clean domain keys!
    arm_clean6 = {
        "Baseline_Fixed": "fixed_timing",
        "Always_Meter": "always_meter",
        "ExAnte_NetBenefit": "ex_ante_net_benefit",
        "Mondrian_Aug_Censored": "censored_updating",
        "Mondrian_Aug_IPW20": "uncond_probing_20",
        "Cancel_Only_PreAct_IPW20": "cancel_only_probing",
        "Cond_PreAct_Gated_IPW20": "preact_gated_probing",
        "Censored_PreAct_Obs": "preact_sensing_only",
        "Cond_PreAct_SensorNoise_IPW20": "noisy_sensor_gated",
    }
    con_clean6 = {
        "Aug_IPW20_minus_Censored": "uncond_probe_minus_censored",
        "Aug_IPW20_minus_Censored_ref": "uncond_probe_minus_censored",
        "Cancel_Only_minus_Aug_IPW20": "cancel_only_minus_uncond_probe",
        "Cond_Gated_minus_Cancel_Only": "gated_minus_cancel_only",
        "Cond_Gated_minus_Aug_IPW20": "gated_minus_uncond_probe",
        "Cond_Gated_minus_Censored": "gated_minus_censored",
        "Cond_Gated_minus_Always": "gated_minus_always",
        "Cond_Gated_minus_Baseline_Fixed": "gated_minus_fixed",
        "Censored_PreAct_Obs_minus_Censored": "sensing_only_minus_censored",
        "SensorNoise_minus_Aug_IPW20": "noisy_gated_minus_uncond_probe",
        "SensorNoise_minus_Cond_Gated": "noisy_gated_minus_exact_gated",
        "SensorNoise_minus_Censored": "noisy_gated_minus_censored",
        "SensorNoise_minus_Always": "noisy_gated_minus_always",
    }
    for ck in ("total_diff", "shapley_probe", "shapley_adapt", "interaction_pe"):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
            ds = c1_14["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
            cm_k = ds["components_vehh_per_shift"][ck]
            sx.append(st); sy.append(float(cm_k["mean"]))
            slo.append(float(cm_k["t_ci95"][0])); shi.append(float(cm_k["t_ci95"][1]))
            saux.append(f"P={ds['n_P_slots']};E={ds['n_E_slots']};p={cm_k['wilcoxon_p']:.4g};nz={cm_k['n_nonzero']}")
        add_sr(fn, rows, "6a_full_policy", ck, sx, sy, slo, shi, saux, unit="veh_h_per_shift")

    for ck_v25 in (
        "Aug_IPW20_minus_Censored_ref", "Cancel_Only_minus_Aug_IPW20", "Cond_Gated_minus_Cancel_Only",
        "Cond_Gated_minus_Aug_IPW20", "Cond_Gated_minus_Censored", "Cond_Gated_minus_Always",
        "Censored_PreAct_Obs_minus_Censored",
    ):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
            sd2 = v25_1["strata"][st]["paired_contrasts_20hist"][ck_v25]["total"]
            dg2 = v25_1["strata"][st]["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
            sx.append(st); sy.append(float(sd2["mean"]))
            slo.append(float(sd2["ci95_t"][0])); shi.append(float(sd2["ci95_t"][1]))
            saux.append(f"P_W={sd2['wilcoxon_p_sci']};nz={sd2['wilcoxon_n_nonzero']};lag_sat={dg2['n_cancelled_lagged_obs_up_rho_ge_065']}/{dg2['n_cancelled_preact_probes']};nz_dG={dg2['n_cancelled_nonzero_exec_green_delta_vs_P']}")
        add_sr(fn, rows, "6a_mechanism_decomp", con_clean6[ck_v25], sx, sy, slo, shi, saux, unit="veh_h_per_shift")

    # Export unseen OOS contrasts, Fieller surcharge-recovery CIs & noisy-sensor 4-cell confusion counts!
    for st_o in ("bcn1875_b0_oos", "bcn1875_b20_oos"):
        pc_o = v25_2["strata"][st_o]["paired_contrasts_20hist"]
        o_keys = list(pc_o.keys())
        add_sr(
            fn, rows, "6a_oos_transfer", f"{st_o}_contrasts",
            [con_clean6.get(k, k) for k in o_keys],
            [float(pc_o[k]["total"]["mean"]) for k in o_keys],
            [float(pc_o[k]["total"]["ci95_t"][0]) for k in o_keys],
            [float(pc_o[k]["total"]["ci95_t"][1]) for k in o_keys],
            [f"P_W={pc_o[k]['total']['wilcoxon_p_sci']};nz={pc_o[k]['total']['wilcoxon_n_nonzero']}" for k in o_keys],
            unit="veh_h_per_shift",
        )
    f_lbls, f_pts, f_los, f_his, f_auxs = [], [], [], [], []
    for flb, fd in (
        ("bcn0_insample_gated", v25_1["strata"]["bcn1875_b0"]["fieller_surcharge_recovery_G"]),
        ("bcn0_oos_gated", v25_2["strata"]["bcn1875_b0_oos"]["fieller_surcharge_recovery_G"]),
        ("bcn0_oos_noisy_gated", v25_2["strata"]["bcn1875_b0_oos"]["fieller_surcharge_recovery_G_noisy"]),
        ("bcn20_oos_gated", v25_2["strata"]["bcn1875_b20_oos"]["fieller_surcharge_recovery_G"]),
    ):
        f_lbls.append(flb)
        f_pts.append(float(fd["point_pct"]))
        f_los.append(float(fd["ci95_fieller_pct"][0]) if fd.get("bounded") else None)
        f_his.append(float(fd["ci95_fieller_pct"][1]) if fd.get("bounded") else None)
        f_auxs.append(f"bounded={fd.get('bounded', False)}")
    add_sr(fn, rows, "6a_fieller_recovery", "probing_surcharge_recovery_pct", f_lbls, f_pts, f_los, f_his, f_auxs, unit="percent")
    dg_n0 = v25_2["strata"]["bcn1875_b0_oos"]["arm_diagnostics"]["Cond_PreAct_SensorNoise_IPW20"]
    sc_n0 = dg_n0["sensor_s1_confusion_counts"]
    add_sr(
        fn, rows, "6a_noisy_sensor_confusion", "bcn0_oos_s1_alert_sensor_counts",
        ["TP_preact", "FN_lag_missed", "FN_missed", "TN_unresolved", "FP_with_true_y0"],
        [int(sc_n0.get("TP_preact", 0)), int(sc_n0.get("FN_lag_missed", 0)), int(sc_n0.get("FN_missed", 0)), int(sc_n0.get("TN_unresolved", 0)), int(dg_n0.get("sensor_fp_with_true_pi0_zero", 0))],
        auxs=[f"total_s1={dg_n0['n_singleton_1_alerts']};cancelled={dg_n0['n_cancelled_preact_probes']}"] * 5,
        unit="singleton_alerts",
    )

    # Export COMPLETE 20-history paired shift-mean vectors (public verification!)
    for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
        v20 = v25_1["strata"][st]["per_history_20_vectors"]["total_shift_mean_vehh"]
        tids = [f"h{i:02d}" for i in range(1, 21)]
        for ak_v, vals_v in v20.items():
            add_sr(fn, rows, f"6a_hist20_all_arms_{st}", arm_clean6.get(ak_v, ak_v), tids, vals_v, unit="veh_h_per_shift")
    for st_o in ("bcn1875_b0_oos", "bcn1875_b20_oos"):
        v20_o = v25_2["strata"][st_o]["per_history_20_vectors"]["total_shift_mean_vehh"]
        tids_o = [f"h{i:02d}" for i in range(21, 41)]
        for ak_v, vals_v in v20_o.items():
            add_sr(fn, rows, f"6a_hist20_all_arms_{st_o}", arm_clean6.get(ak_v, ak_v), tids_o, vals_v, unit="veh_h_per_shift")

    # ------------------------------------------------------------------
    # 6b (TOP-RIGHT): TOP = BCN 0% single-probe time x approach + Path B later-dep hatch + cycle-by-cycle offset note
    #                 BOTTOM = Shift-clock cumulative delta J(h)
    # ------------------------------------------------------------------
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=top[1], height_ratios=[1.18, 0.96], hspace=0.46)
    ax_b1 = fig.add_subplot(sub_b[0])
    ax_b2 = fig.add_subplot(sub_b[1])
    mod.panel_tag(ax_b1, "b", dx=-0.16, dy=1.14)
    _clean_ax56(ax_b1, grid_axis="y")
    _clean_ax56(ax_b2, grid_axis="y")

    sp_cls_ord = [
        ("main_affected", "Affected\narterial"),
        ("crit_cross", "Critical\ncross"),
        ("upstream_cross", "Up.\ncross"),
        ("downstream_cross", "Down.\ncross"),
    ]
    sp_in_d = d_bcn["single_probe_by_class_in"]
    sp_po_d = d_bcn["single_probe_by_class_post"]
    pb_po = v24_1["path_b_cross_table_post_window_4x3"]
    off_p = v25_aud["bcn_v24_1_persistence_excl_counts_and_v14_recon"]["signal_offset_persistence"]
    xb_c = np.arange(len(sp_cls_ord))
    bw_c = 0.36
    in_m = [float(sp_in_d[k]["mean"]) for k, _ in sp_cls_ord]
    in_lo = [float(sp_in_d[k]["t_ci95"][0]) for k, _ in sp_cls_ord]
    in_hi = [float(sp_in_d[k]["t_ci95"][1]) for k, _ in sp_cls_ord]
    po_m = [float(sp_po_d[k]["mean"]) for k, _ in sp_cls_ord]
    po_lo = [float(sp_po_d[k]["t_ci95"][0]) for k, _ in sp_cls_ord]
    po_hi = [float(sp_po_d[k]["t_ci95"][1]) for k, _ in sp_cls_ord]
    po_later = [float(pb_po[k]["post_win"]["mean"]) for k, _ in sp_cls_ord]

    ax_b1.axhline(0, color=mod.C_SLATE, lw=0.75, ls="--")
    ax_b1.bar(
        xb_c - bw_c / 2, in_m, width=bw_c * 0.90, color=mod.C_AMBER, alpha=0.92,
        label="In-win. ($+1.5$)",
        yerr=[[v - l for v, l in zip(in_m, in_lo)], [h - v for v, h in zip(in_m, in_hi)]],
        error_kw=dict(lw=0.75, capsize=1.8, ecolor="#0F172A"),
    )
    ax_b1.bar(
        xb_c + bw_c / 2, po_m, width=bw_c * 0.90, color=mod.C_CORAL, alpha=0.55,
        label="Post-win. ($+9.9$)",
        yerr=[[v - l for v, l in zip(po_m, po_lo)], [h - v for v, h in zip(po_m, po_hi)]],
        error_kw=dict(lw=0.75, capsize=1.8, ecolor="#0F172A"),
    )
    ax_b1.bar(
        xb_c + bw_c / 2, po_later, width=bw_c * 0.90, color=mod.C_CORAL, alpha=0.94,
        hatch="///", edgecolor="white", lw=0.35, label="Later dep. ($+7.0$)",
    )
    for idx_c in range(len(sp_cls_ord)):
        if idx_c < 3:
            ax_b1.text(idx_c - bw_c / 2, in_hi[idx_c] + 0.35, f"{in_m[idx_c]:+.2f}", ha="center", va="bottom", fontsize=6.25, color="#92400E", fontweight="bold")
            ax_b1.text(idx_c + bw_c / 2, po_hi[idx_c] + 0.35, f"{po_m[idx_c]:+.2f}", ha="center", va="bottom", fontsize=6.25, color="#991B1B", fontweight="bold")
        else:
            ax_b1.text(idx_c, 0.45, "~0.0", ha="center", va="bottom", fontsize=6.25, color=mod.C_SLATE)

    ax_b1.text(
        0.98, 0.96,
        f"Later dep.: +4.08 / +1.60 / +1.33\nOffset: {off_p['n_first_cycle_nonzero']}/44 1st & last ({off_p['n_all_post_cutoff_cycles_nonzero']}/44 all; {off_p['nonzero_first_shift_s_median_min_max'][0]:.0f}/{off_p['nonzero_cross_cycle_median_shift_s_median_min_max'][0]:.0f} s)",
        transform=ax_b1.transAxes, ha="right", va="top", fontsize=6.25, color="#1E293B",
        bbox=dict(boxstyle="round,pad=0.28", fc="#FFFBEB", ec="none", alpha=0.95),
    )

    ax_b1.set_xticks(xb_c)
    ax_b1.set_xticklabels([lb for _, lb in sp_cls_ord], fontsize=6.25)
    ax_b1.tick_params(axis="y", labelsize=6.25)
    ax_b1.set_ylim(-2.5, 21.0)
    ax_b1.set_ylabel("Single-probe Δ\n(veh-h/shift)", fontsize=6.5)
    ax_b1.set_title("BCN 0% time × approach × cohort ($+11.4$)", fontsize=6.45, pad=4)
    ax_b1.legend(loc="upper left", ncol=1, frameon=False, fontsize=6.25, handlelength=0.85, labelspacing=0.22)

    add_sr(fn, rows, "6b_sp_time_class", "bcn_single_probe_in_window", [k for k, _ in sp_cls_ord], in_m, in_lo, in_hi,
           [f"window=t1_to_t2;p={sp_in_d[k]['wilcoxon_p_str']}" for k, _ in sp_cls_ord], unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_sp_time_class", "bcn_single_probe_post_window", [k for k, _ in sp_cls_ord], po_m, po_lo, po_hi,
           [f"window=t2_to_5400;p={sp_po_d[k]['wilcoxon_p_str']}" for k, _ in sp_cls_ord], unit="veh_h_per_shift")
    for coh_k in ("pre_win", "in_win", "post_win"):
        add_sr(
            fn, rows, "6b_post_cohort_4x3", f"bcn_post_window_cohort_{coh_k}",
            [k for k, _ in sp_cls_ord],
            [float(pb_po[k][coh_k]["mean"]) for k, _ in sp_cls_ord],
            [float(pb_po[k][coh_k]["ci95_t"][0]) for k, _ in sp_cls_ord],
            [float(pb_po[k][coh_k]["ci95_t"][1]) for k, _ in sp_cls_ord],
            [("P_W=—" if int(pb_po[k][coh_k].get("wilcoxon_n_nonzero", pb_po[k][coh_k].get("n_pos", 0) + pb_po[k][coh_k].get("n_neg", 0))) == 0 else f"P_W={pb_po[k][coh_k]['wilcoxon_p']:.4g}") for k, _ in sp_cls_ord],
            unit="veh_h_per_shift",
        )
    add_sr(
        fn, rows, "6b_signal_offset", "bcn_signal_offset_persistence",
        ["first_cycle_nz", "last_cycle_nz", "all_post_cycles_nz", "med_first_s", "med_cross_cycle_s", "med_last_s", "med_rel_offset_s"],
        [
            off_p["n_first_cycle_nonzero"], off_p["n_last_cycle_nonzero"], off_p["n_all_post_cutoff_cycles_nonzero"],
            off_p["nonzero_first_shift_s_median_min_max"][0],
            off_p["nonzero_cross_cycle_median_shift_s_median_min_max"][0],
            off_p["nonzero_last_cycle_shift_s_median_min_max"][0],
            off_p["nonzero_first_rel_offset_shift_s_median_min_max"][0],
        ],
        auxs=["of_44;2x2=1/0/0/43", "of_44", f"of_44;min_frac={off_p['max_frac_nonzero_cycles_min_median_max'][0]:.2f}",
              "min=1;max=45", "min=1;max=41", "min=1;max=45", "min=1;max=37"],
        unit="probes_or_seconds",
    )

    h_min = np.asarray(d_bcn["grid_60s_cutoffs"], dtype=float) / 60.0
    gc = d_bcn["grid_60s_curves"]
    tot_m = np.asarray(gc["grid60_total"]["mean"], dtype=float)
    tot_lo = np.asarray(gc["grid60_total"]["ci_lo"], dtype=float)
    tot_hi = np.asarray(gc["grid60_total"]["ci_hi"], dtype=float)
    sp_m = np.asarray(gc["grid60_sp_sum"]["mean"], dtype=float)
    mu_m = np.asarray(gc["grid60_multi"]["mean"], dtype=float)
    ad_m = np.asarray(gc["grid60_adapt_fwd"]["mean"], dtype=float)

    for bm in (10.0, 25.0, 40.0, 55.0):
        ax_b2.axvline(bm, color="#CBD5E1", lw=0.75, ls=":")
    ax_b2.scatter([10.0, 25.0, 40.0, 55.0], [26.0, 26.0, 26.0, 26.0], marker="v", s=12, color="#94A3B8", zorder=4)
    ax_b2.axhline(0, color=mod.C_SLATE, lw=0.70, ls="--")
    ax_b2.fill_between(h_min, tot_lo, tot_hi, color=mod.C_NAVY, alpha=0.14, linewidth=0)
    ax_b2.plot(h_min, tot_m, color=mod.C_NAVY, lw=1.7, label="Full ($+14.0$)")
    ax_b2.plot(h_min, sp_m, color=mod.C_CORAL, lw=1.35, label="Single ($+11.4$)")
    ax_b2.plot(h_min, mu_m, color=mod.C_PURPLE, lw=1.20, ls="--", label="Multi ($+3.1$)")
    ax_b2.plot(h_min, ad_m, color=mod.C_TEAL, lw=1.10, ls=":", label="Other ($-0.5$)")
    ax_b2.set_xlim(0, 90)
    ax_b2.set_xticks([0, 10, 25, 40, 55, 70, 90])
    ax_b2.set_ylim(-2.5, 27.0)
    ax_b2.tick_params(labelsize=6.25)
    ax_b2.set_xlabel("Shift clock $h$ (min; markers: 4 blockages ±30 s)", fontsize=6.45)
    ax_b2.set_ylabel("Cumul. $\\Delta J(h)$\n(veh-h/shift)", fontsize=6.45)
    ax_b2.legend(loc="upper left", bbox_to_anchor=(0.0, 0.94), ncol=2, frameon=False,
                 fontsize=6.25, handlelength=0.90, columnspacing=0.45, handletextpad=0.3)

    add_sr(fn, rows, "6b_cumj", "bcn_total_delta_J", list(d_bcn["grid_60s_cutoffs"]), list(tot_m), list(tot_lo), list(tot_hi), unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_cumj", "bcn_sum_single_probes_J", list(d_bcn["grid_60s_cutoffs"]), list(sp_m), unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_cumj", "bcn_multi_probe_M", list(d_bcn["grid_60s_cutoffs"]), list(mu_m), unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_cumj", "bcn_other_fwd_J", list(d_bcn["grid_60s_cutoffs"]), list(ad_m), unit="veh_h_per_shift")
    sd30 = d_bcn["shift_30s_diff_mean"]
    for sk_q in ("halt_crit", "halt_cr", "halt_up", "halt_upcr", "waiting_unentered"):
        add_sr(fn, rows, "6b_spatial", f"bcn_diff30_{sk_q}", list(d_bcn["shift_30s_t_mid_s"]), list(sd30[sk_q]), unit="vehicles")

    # ------------------------------------------------------------------
    # 6c: Full-policy shift delay changes vs fixed timing (incl. Cancel-Only B & Cond. Gated G; explicit veh-h unit!)
    # ------------------------------------------------------------------
    ax_c = fig.add_subplot(gs[1, 0])
    mod.panel_tag(ax_c, "c", dx=-0.18, dy=1.08)
    _clean_ax56(ax_c, grid_axis="y")
    for xd_div in (0.5, 1.5):
        ax_c.axvline(xd_div, color="#E2E8F0", lw=0.75, ls=":", zorder=0)
    nice_st = {"slc_b0": "SLC 0%", "slc_b20": "SLC 20%", "bcn1875_b0": "BCN 0%"}
    elig = list(c1b["strata"].keys())
    arms_6c = [
        ("Always_Meter", "Always", mod.C_GRAY, "v12"),
        ("ExAnte_NetBenefit", "Ex-ante", mod.C_PURPLE, "v12"),
        ("Mondrian_Aug_Censored", "Censored", mod.C_CORAL, "v12"),
        ("Mondrian_Aug_IPW20", "Probe-wt.", mod.C_AMBER, "v12"),
        ("Cancel_Only_PreAct_IPW20", "Cancel", mod.C_BLUE, "v25"),
        ("Cond_PreAct_Gated_IPW20", "Gated", mod.C_TEAL, "v25"),
    ]
    xc = np.arange(len(elig))
    bwc = 0.132
    ax_c.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    for ai, (ak, albl, acol, src) in enumerate(arms_6c):
        off = (ai - 2.5) * bwc
        vs, los, his, aux_c = [], [], [], []
        for st in elig:
            if st == "slc_b0" and ak == "ExAnte_NetBenefit":
                # Reconstruct E − F = (A − F) − (A − E) before rounding the shift means.
                vectors = v25_1["strata"][st]["per_history_20_vectors"]["total_shift_mean_vehh"]
                fixed = np.asarray(vectors["Baseline_Fixed"])
                paired = c1b["strata"][st]["direct_paired_arm_contrasts_n20"]
                a_minus_e = paired["Always_Meter__minus__ExAnte_NetBenefit"]["unit_diffs"]
                delta = np.asarray(vectors["Always_Meter"]) - fixed - a_minus_e
                mean = float(np.mean(delta))
                scale = 100.0 / np.mean(fixed)
                half_width = 2.093024054408263 * np.std(delta, ddof=1) / np.sqrt(len(delta))
                vs.append(mean * scale)
                los.append((mean - half_width) * scale)
                his.append((mean + half_width) * scale)
                aux_c.append(f"diff_vehh={mean:.6f}")
                x_ex = elig.index(st) + off
                ax_c.annotate(
                    f"{mean:.2f} veh-h\n({mean * scale:.2f}%)",
                    xy=(x_ex, 0), xytext=(x_ex + 0.09, 15),
                    ha="center", fontsize=6.35, color=acol, fontweight="bold",
                    arrowprops=dict(arrowstyle="->", color=acol, lw=0.70),
                )
            elif src == "v12":
                ts = c1b["strata"][st]["arms"][ak]["traj_n20_all"]
                vs.append(float(ts["pct_mean"]))
                los.append(float(ts["pct_t_ci95"][0]))
                his.append(float(ts["pct_t_ci95"][1]))
                aux_c.append(f"diff_vehh={ts['diff_mean']:.2f}")
            else:
                ss25 = v25_1["strata"][st]
                base_m = float(ss25["arm_mean_shift_delays_vehh"]["Baseline_Fixed"])
                v_arm = np.asarray(ss25["per_history_20_vectors"]["total_shift_mean_vehh"][ak], dtype=float)
                v_bas = np.asarray(ss25["per_history_20_vectors"]["total_shift_mean_vehh"]["Baseline_Fixed"], dtype=float)
                d_arr = v_arm - v_bas
                pct_m = 100.0 * float(np.mean(d_arr)) / base_m
                se_pct = 100.0 * float(np.std(d_arr, ddof=1)) / (np.sqrt(20.0) * base_m)
                tc19 = 2.093024054408263
                vs.append(pct_m); los.append(pct_m - tc19 * se_pct); his.append(pct_m + tc19 * se_pct)
                dg25 = ss25["new_arm_diagnostics"][ak]
                aux_c.append(f"diff_vehh={float(np.mean(d_arr)):.2f};probes={dg25['n_realized_probes']};cancelled={dg25['n_cancelled_preact_probes']}")
        if src == "v12":
            ax_c.bar(xc + off, vs, width=bwc * 0.90, color=acol, alpha=0.90, label=albl,
                     yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]],
                     error_kw=dict(lw=0.65, capsize=1.2, ecolor="#0F172A"))
        else:
            ax_c.bar(xc + off, vs, width=bwc * 0.90, color=acol, alpha=0.92, hatch="//", edgecolor="white", lw=0.35, label=albl,
                     yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]],
                     error_kw=dict(lw=0.65, capsize=1.2, ecolor="#0F172A"))
        add_sr(fn, rows, "6c", arm_clean6.get(ak, ak), elig, vs, los, his, aux_c, unit="pct_shift_vs_fixed")

    slc20_i = elig.index("slc_b20")
    ex_ante_hi = c1b["strata"]["slc_b20"]["arms"]["ExAnte_NetBenefit"]["traj_n20_all"]["pct_t_ci95"][1]
    ax_c.annotate(
        "Always − Ex-ante:\n−180.9 veh-h ($\\mathit{P}=0.004$)",
        xy=(slc20_i - 1.5 * bwc, ex_ante_hi + 1.0), xytext=(slc20_i - 0.38, 35.5),
        ha="center", fontsize=6.35, color=mod.C_CORAL, fontweight="bold",
        arrowprops=dict(arrowstyle="->", color=mod.C_CORAL, lw=0.70),
    )
    ax_c.set_ylim(-50, 49)
    ax_c.set_xticks(xc)
    ax_c.set_xticklabels([f"{nice_st.get(s, s)}\n(n=20)" for s in elig], fontsize=6.25)
    ax_c.tick_params(axis="y", labelsize=6.25)
    ax_c.set_ylabel("Delay change vs fixed (%)", fontsize=6.6)
    ax_c.set_title("Full-policy shift delay (n=20)", fontsize=6.65, pad=4)
    ax_c.legend(loc="lower right", ncol=2, frameon=False,
                fontsize=6.25, handlelength=0.9, columnspacing=0.45, handletextpad=0.3)

    # ------------------------------------------------------------------
    # 6d: BCN 0% direct paired approach contrasts around zero — SYMMETRICALLY showing Gated - IPW20, IPW20 - Cens., AND Gated - Always!
    # ------------------------------------------------------------------
    ax_d = fig.add_subplot(gs[1, 1])
    mod.panel_tag(ax_d, "d", dx=-0.20, dy=1.08)
    _clean_ax56(ax_d, grid_axis="x")
    cls_ord = [
        ("main_affected", "Affected\narterial"),
        ("crit_cross", "Critical\ncross"),
        ("upstream_cross", "Upstream\ncross"),
        ("downstream_cross", "Downstream\ncross"),
    ]
    yd = np.arange(len(cls_ord))
    ax_d.axvline(0, color=mod.C_SLATE, lw=0.85, ls="--")
    for yb_z in (1, 3):
        ax_d.axhspan(yb_z - 0.45, yb_z + 0.45, color="#F8FAFC", alpha=0.95, zorder=0)

    b1_pc = v25_1["strata"]["bcn1875_b0"]["paired_contrasts_20hist"]
    cg_ipw = b1_pc["Cond_Gated_minus_Aug_IPW20"]
    ipw_cen = b1_pc["Aug_IPW20_minus_Censored_ref"]
    cg_alw = b1_pc["Cond_Gated_minus_Always"]
    cg_fix = b1_pc["Cond_Gated_minus_Baseline_Fixed"]

    # Export direct G - F simultaneous 4-approach CIs into Source Data!
    add_sr(
        fn, rows, "6d_vs_fixed_direct", "preact_gated_probing",
        [ck for ck, _ in cls_ord],
        [float(cg_fix["classes"][ck]["mean"]) for ck, _ in cls_ord],
        [float(cg_fix["classes"][ck]["sim_ci95_bonf_full"][0]) for ck, _ in cls_ord],
        [float(cg_fix["classes"][ck]["sim_ci95_bonf_full"][1]) for ck, _ in cls_ord],
        [f"P_W={cg_fix['classes'][ck]['wilcoxon_p_sci']};pHolm={cg_fix['classes'][ck]['holm_p_full']}" for ck, _ in cls_ord],
        unit="veh_h_per_shift_sim95_bonf",
    )

    cg_ipw_tot = float(cg_ipw["total"]["mean"])
    ipw_cen_tot = float(ipw_cen["total"]["mean"])
    cg_alw_tot = float(cg_alw["total"]["mean"])
    # Preserve the equal absolute differences for histories 10 and 14 before midranking.
    by_class = v25_1["strata"]["bcn1875_b0"]["per_history_20_vectors"]["class_shift_mean_vehh"]
    downstream_delta = [
        Decimal(str(p)) - Decimal(str(c))
        for p, c in zip(by_class["Mondrian_Aug_IPW20"]["downstream_cross"],
                        by_class["Mondrian_Aug_Censored"]["downstream_cross"])
    ]
    downstream_test = wilcoxon(np.asarray(downstream_delta, dtype=float), method="approx")
    for pair_key, pdict, lbl_p, col_p, mk_p, dy_p in (
        ("gated_minus_probe_wt", cg_ipw["classes"], f"Gated − Probe-wt. ($\\Sigma={cg_ipw_tot:+.1f}$)", mod.C_NAVY, "D", -0.24),
        ("probe_wt_minus_censored", ipw_cen["classes"], f"Probe-wt. − Cens. ($\\Sigma={ipw_cen_tot:+.1f}$)", mod.C_TEAL, "o", 0.00),
        ("gated_minus_always", cg_alw["classes"], f"Gated − Always ($\\Sigma={cg_alw_tot:+.1f}$)", mod.C_CORAL, "s", +0.24),
    ):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for yi, (ck, _) in enumerate(cls_ord):
            cd = pdict[ck]
            mv = float(cd["mean"])
            lo, hi = [float(z) for z in cd["sim_ci95_bonf_full"]]
            mg = [float(z) for z in cd["ci95_t"]]
            test_aux = f"P_W={cd['wilcoxon_p_sci']}"
            if pair_key == "probe_wt_minus_censored" and ck == "downstream_cross":
                test_aux = f"W={downstream_test.statistic:.1f};P_W={downstream_test.pvalue:.4f}"
            ax_d.plot([lo, hi], [yi + dy_p, yi + dy_p], color=col_p, lw=1.75, alpha=0.92, zorder=3)
            ax_d.scatter([mv], [yi + dy_p], s=24, marker=mk_p, color=col_p, edgecolor="white", lw=0.45, zorder=4, label=lbl_p if yi == 0 else None)
            if ck != "downstream_cross":
                if mv < 0:
                    ax_d.text(lo - 0.95, yi + dy_p, f"{mv:+.1f}", ha="right", va="center", fontsize=6.35, color=col_p, fontweight="bold")
                else:
                    ax_d.text(hi + 0.95, yi + dy_p, f"{mv:+.1f}", ha="left", va="center", fontsize=6.35, color=col_p, fontweight="bold")
            sx.append(f"{ck}__{pair_key}"); sy.append(mv); slo.append(lo); shi.append(hi)
            saux.append(f"approach={ck};pair={pair_key};ci_method=bonferroni_4class;marg_t19=[{mg[0]:+.4f},{mg[1]:+.4f}];{test_aux}")
        add_sr(fn, rows, "6d_direct_paired", f"bcn_{pair_key}", sx, sy, slo, shi, saux, unit="veh_h_per_shift_sim95_bonf")

    ax_d.set_yticks(yd)
    ax_d.set_yticklabels([lb for _, lb in cls_ord], fontsize=6.25)
    ax_d.invert_yaxis()
    ax_d.set_xlim(-17.8, 37.5)
    ax_d.tick_params(axis="x", labelsize=6.25)
    ax_d.set_xlabel("Full-policy paired diff. (veh-h/shift; sim. 95% CI)", fontsize=6.45)
    ax_d.set_title("BCN 0% approach contrasts ($n=20$)", fontsize=6.65, pad=4)
    ax_d.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.95, edgecolor="#E2E8F0", fontsize=6.25)

    fig.subplots_adjust(left=0.088, right=0.985, top=0.935, bottom=0.085)
    mod.save_fig(fig, "Fig6")
    mod.save_csv(fn, rows)
