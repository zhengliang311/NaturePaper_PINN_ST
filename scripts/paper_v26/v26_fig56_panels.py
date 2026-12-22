#!/usr/bin/env python3
"""Publication-grade Fig. 5 and Fig. 6 builders for Nature Cities v26.0.

v26.0 visual upgrades (zero new simulations, zero developmental clutter):
  - Fig. 5:
      * 5a: Single-seed gap rule & Paris through-lanes schematic + Stage-1 1-s vs 5-s taxonomy (n=600).
      * 5b: Stage-2 separated pre-actuation hit share (probed alerts vs all {1} alerts hitting <=70 s).
      * 5c (UPGRADED from internal v12 bug-stepdown!): Direct per-probe cost attribution comparing
        already-hit (<=70 s) vs unresolved (>70 s) probes on Barcelona 0% (+7.37 [64.8%] vs +4.00
        [2.87x/probe]) alongside Salt Lake City 0% & 20% (exact 0.000 under saturated guards)!
      * 5d (CLEANED!): Three single-target all-event counterfactual worlds (external Y(0), fixed pi_0,
        live pi_{>i}) on SLC 0% & 20% without developmental Paris n=6 clutter!
  - Fig. 6: Native 6.93-in print width, EVERY non-subscript embedded Arial span >= 6.11 pt,
    0 PyMuPDF overlaps, displaying exact cancel-only additive isolation (G-P = (B-P) + (G-B)),
    pre-registered unseen 40-history OOS transfer (0%, 5-s noisy sensor, 20% Rossello OSM bypass),
    time x approach x cohort breakdown (+7.00 later departures & 43/44 offset co-occurrence),
    full-policy shift delay vs fixed timing, and symmetric approach contrasts (G-P, P-C, G-A).
"""

from __future__ import annotations

from typing import Any
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
from matplotlib.patches import FancyBboxPatch, Rectangle
import numpy as np


def _draw_lane_schematic(ax) -> None:
    """Compact road-geometry schematic illustrating single-seed gap rule & Paris XML links."""
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 3.35)
    ax.axis("off")

    ax.add_patch(Rectangle((0.15, 0.72), 4.45, 1.50, facecolor="#F1F5F9", edgecolor="#64748B", lw=0.7))
    ax.plot([4.58, 4.58], [0.68, 2.26], color="#0F172A", lw=1.8)
    ax.text(4.58, 2.38, "Stop\nline", ha="center", va="bottom", fontsize=5.0, fontweight="bold", color="#0F172A")
    ax.add_patch(Rectangle((2.20, 0.74), 2.36, 1.46, facecolor="#DBEAFE", edgecolor="none", alpha=0.65))
    ax.text(3.05, 0.28, "≤25 m seed zone", ha="center", va="center", fontsize=5.0, color="#1D4ED8")
    ax.add_patch(FancyBboxPatch((3.92, 0.96), 0.54, 0.52, boxstyle="round,pad=0.04", fc="#0F766E", ec="#0F172A", lw=0.6))
    ax.text(4.19, 1.22, "$v_0$", ha="center", va="center", fontsize=5.0, color="white", fontweight="bold")
    ax.add_patch(FancyBboxPatch((1.76, 0.96), 0.54, 0.52, boxstyle="round,pad=0.04", fc="#CBD5E1", ec="#C0392B", lw=0.8, ls="--"))
    ax.text(2.03, 1.22, "$v_1$", ha="center", va="center", fontsize=5.0, color="#7F1D1D", fontweight="bold")
    ax.annotate("", xy=(3.90, 1.22), xytext=(2.32, 1.22), arrowprops=dict(arrowstyle="<->", color="#C0392B", lw=0.9))
    ax.text(3.11, 1.88, "18 m > 15 m\n(cuts chain)", ha="center", va="center", fontsize=4.65, color="#C0392B", fontweight="bold")
    ax.text(2.38, 2.98, "Single-seed chain rule", ha="center", va="center", fontsize=5.3, fontweight="bold", color="#1B3B6F")

    ax.add_patch(Rectangle((5.25, 0.55), 1.95, 1.92, facecolor="#F1F5F9", edgecolor="#64748B", lw=0.7))
    ax.add_patch(Rectangle((7.85, 1.19), 1.95, 1.28, facecolor="#F1F5F9", edgecolor="#64748B", lw=0.7))
    for y_sep in (1.19, 1.83):
        ax.plot([5.25, 7.20], [y_sep, y_sep], color="#94A3B8", lw=0.6, ls="--")
    ax.plot([7.85, 9.80], [1.83, 1.83], color="#94A3B8", lw=0.6, ls="--")
    for li, yc in ((2, 2.15), (1, 1.51), (0, 0.87)):
        ax.text(5.48, yc, f"L{li}", ha="left", va="center", fontsize=4.9, color="#334155", fontweight="bold")
    for li, yc in ((1, 2.15), (0, 1.51)):
        ax.text(9.58, yc, f"L{li}", ha="right", va="center", fontsize=4.9, color="#334155", fontweight="bold")
    ax.annotate("", xy=(7.85, 2.15), xytext=(7.20, 2.15), arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.2))
    ax.annotate("", xy=(7.85, 1.51), xytext=(7.20, 1.51), arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.2))
    ax.plot([7.20, 7.56], [0.87, 0.87], color="#C0392B", lw=1.1)
    ax.text(7.58, 0.87, "×", ha="center", va="center", fontsize=7.2, color="#C0392B", fontweight="bold")
    ax.text(8.98, 0.83, "Dead-end L0\n(excluded)", ha="center", va="center", fontsize=4.75, color="#C0392B", fontweight="bold")
    ax.text(7.52, 2.98, "Paris through lanes", ha="center", va="center", fontsize=5.3, fontweight="bold", color="#1B3B6F")
    ax.text(7.65, 0.22, "Upstream 3L → Downstream 2L", ha="center", va="center", fontsize=4.8, color="#475569")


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

    # 5a: Lane schematic + Stage-1 1-s primary vs 5-s sensitivity (n=600)
    sub_a = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0], height_ratios=[0.44, 1.00], hspace=0.24)
    ax_sch = fig.add_subplot(sub_a[0])
    mod.panel_tag(ax_sch, "a", dx=-0.13, dy=1.08)
    _draw_lane_schematic(ax_sch)

    ax = fig.add_subplot(sub_a[1])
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

    ax.bar(x5 - 1.5 * w5, loc_p, width=w5 * 0.90, color=mod.C_LGRAY, edgecolor=mod.C_SLATE, lw=0.45, label="Local ≤25 m")
    ax.bar(x5 - 0.5 * w5, chn_p, width=w5 * 0.90, color=mod.C_NAVY, alpha=0.92, label="Ext. chain (1-s prim.)")
    ax.bar(x5 + 0.5 * w5, lan_p, width=w5 * 0.90, color=mod.C_TEAL, alpha=0.90, hatch="///", edgecolor="white", lw=0.35, label="Through-lane (1-s)")
    ax.bar(x5 + 1.5 * w5, phy_p, width=w5 * 0.90, color=mod.C_AMBER, alpha=0.88, label="Phys. + int. (1-s)")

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
        ax.text(i, max(loc_p[i], chn_p[i], lan_p[i], phy_p[i]) + 2.5, note, ha="center", va="bottom", fontsize=4.55, color=col_t, fontweight="bold")

    ax.set_xticks(x5); ax.set_xticklabels([lb for _, lb in ct_list], fontsize=5.15)
    ax.tick_params(axis="y", labelsize=5.2)
    ax.set_ylim(0, 134)
    ax.set_ylabel("Baseline episodes (%)", fontsize=5.8)
    ax.set_title("1-s primary vs 5-s sensitivity (n = 600)", fontsize=5.50, pad=4)
    ax.legend(loc="upper left", ncol=1, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.60, handlelength=1.1)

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
    s2_tbl = v23_aud["stage2_singleton_alert_pre_act_table"]
    pc_all = v25_aud["path_c_per_probe_join"]
    s2_ord = [("bcn1875_b0", "BCN 0%"), ("slc_b0", "SLC 0%"), ("slc_b20", "SLC 20%")]
    xp2 = np.arange(len(s2_ord)); w_p2 = 0.34
    prb_hit_pct = [100.0 * s2_tbl[k]["aug_ipw20_probed_pre_act"] / s2_tbl[k]["aug_ipw20_probed_total"] for k, _ in s2_ord]
    alt_hit_pct = [float(s2_tbl[k]["aug_ipw20_singleton_alerts_pre_act_pct"]) for k, _ in s2_ord]

    ax_p.bar(xp2 - w_p2 / 2, prb_hit_pct, width=w_p2 * 0.90, color=mod.C_CORAL, alpha=0.92, label="Probed alerts ≤70 s")
    ax_p.bar(xp2 + w_p2 / 2, alt_hit_pct, width=w_p2 * 0.90, color=mod.C_NAVY, alpha=0.88, label="All {1} alerts ≤70 s")
    for i, (sk, _) in enumerate(s2_ord):
        d = s2_tbl[sk]
        ax_p.text(i - w_p2 / 2, prb_hit_pct[i] + 2.8, f"{d['aug_ipw20_probed_pre_act']}/{d['aug_ipw20_probed_total']}", ha="center", va="bottom", fontsize=4.35, fontweight="bold", color=mod.C_CORAL)
        ax_p.text(i + w_p2 / 2, alt_hit_pct[i] + 2.8, f"{d['aug_ipw20_singleton_alerts_pre_act']}/{d['aug_ipw20_singleton_alerts_total']}", ha="center", va="bottom", fontsize=4.20, fontweight="bold", color=mod.C_NAVY)
    ax_p.set_xticks(xp2); ax_p.set_xticklabels([lb for _, lb in s2_ord], fontsize=4.95)
    ax_p.tick_params(axis="y", labelsize=4.9)
    ax_p.set_ylim(0, 114)
    ax_p.set_ylabel("Hit by +70 s (%)", fontsize=5.3)
    ax_p.set_title("Pre-actuation hit share (separated denoms)", fontsize=5.15, pad=4)
    ax_p.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.35, handlelength=0.9)

    add_sr(fn, rows, "5b_preact_stage2", "probed_alerts_hit_le70s_pct", [k for k, _ in s2_ord], prb_hit_pct,
           auxs=[f"{s2_tbl[k]['aug_ipw20_probed_pre_act']}/{s2_tbl[k]['aug_ipw20_probed_total']}" for k, _ in s2_ord], unit="percent")
    add_sr(fn, rows, "5b_preact_stage2", "all_singleton1_alerts_hit_le70s_pct", [k for k, _ in s2_ord], alt_hit_pct,
           auxs=[f"{s2_tbl[k]['aug_ipw20_singleton_alerts_pre_act']}/{s2_tbl[k]['aug_ipw20_singleton_alerts_total']}" for k, _ in s2_ord], unit="percent")

    # 5c (UPGRADED!): Per-probe shift-average delay split (Pre-70 s already-hit vs Unresolved at 70 s)
    ax_c = fig.add_subplot(sub_b[1])
    mod.panel_tag(ax_c, "c", dx=-0.22, dy=1.16)
    bcn_pc = pc_all["bcn1875_b0"]
    s0_pc = pc_all["slc_b0"]
    s2_pc = pc_all["slc_b20"]
    c_bars = [
        ("BCN 0%\nPre-70 s\n(37 prb.)", float(bcn_pc["shift_avg_20hist_stats"]["pre70_full"]["mean"]), bcn_pc["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"], mod.C_CORAL, "64.8%"),
        ("BCN 0%\nUnres.\n(7 prb.)", float(bcn_pc["shift_avg_20hist_stats"]["unresolved_full"]["mean"]), bcn_pc["shift_avg_20hist_stats"]["unresolved_full"]["ci95_t"], mod.C_AMBER, f"{bcn_pc['per_probe_mean_vehh']['ratio_unr_over_pre']:.2f}×/prb"),
        ("SLC 0%\nPre-70 s\n(7 prb.)", float(s0_pc["shift_avg_20hist_stats"]["pre70_full"]["mean"]), s0_pc["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"], mod.C_NAVY, "spans 0"),
        ("SLC 20%\nPre-70 s\n(8 prb.)", float(s2_pc["shift_avg_20hist_stats"]["pre70_full"]["mean"]), s2_pc["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"], mod.C_TEAL, "exact 0"),
    ]
    xc5 = np.arange(len(c_bars))
    ax_c.axhline(0, color=mod.C_SLATE, lw=0.75, ls="--")
    for ci, (clb, mv, ci95, col, tag) in enumerate(c_bars):
        lo, hi = float(ci95[0]), float(ci95[1])
        ax_c.bar([ci], [mv], width=0.58, color=col, alpha=0.90, yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.75, capsize=1.6, ecolor="#0F172A"))
        yt = max(hi, mv) + 1.1
        ax_c.text(ci, yt, f"{mv:+.2f}\n({tag})", ha="center", va="bottom", fontsize=4.05, fontweight="bold", color=col, linespacing=1.12)
    ax_c.set_xticks(xc5); ax_c.set_xticklabels([x[0] for x in c_bars], fontsize=4.35)
    ax_c.tick_params(axis="y", labelsize=4.9)
    ax_c.set_ylim(-11.5, 31.5)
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
            "per_probe=0.000;guard_saturated_all_8",
            f"per_probe={pc_all['slc_b20']['per_probe_mean_vehh']['unresolved']:+.2f};spans_zero",
        ],
        unit="veh_h_per_shift",
    )

    # 5d (right column): Clean single-target 3-world all-event coverage (including Gated G true online!)
    ax = fig.add_subplot(gs[2])
    mod.panel_tag(ax, "d", dx=-0.15, dy=1.08)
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
        ("slc_b0", "Mondrian_Aug_Censored", "SLC 0%\nCens.", "hm13"),
        ("slc_b0", "Mondrian_Aug_IPW20", "SLC 0%\nProbe-wt.", "hm13"),
        ("slc_b0", "Cond_PreAct_Gated_IPW20", "SLC 0%\nGated", "v25"),
        ("slc_b20", "Mondrian_Aug_Censored", "SLC 20%\nCens.", "hm13"),
        ("slc_b20", "Mondrian_Aug_IPW20", "SLC 20%\nProbe-wt.", "hm13"),
        ("slc_b20", "Cond_PreAct_Gated_IPW20", "SLC 20%\nGated", "v25"),
    ]
    x_w = np.arange(len(s_groups))
    bw = 0.26
    worlds = [
        ("world_external_all_baseline", "world_bar0", "Ext. $Y(\\bar{0})$", mod.C_LGRAY),
        ("world_homogeneous_pi0", "world_pi0", "Fixed $\\pi_0$", mod.C_NAVY),
        ("world_homogeneous_pi_cont", "world_true_online_pi_cont", "Live $\\pi_{>i}^{\\mathrm{online}}$", mod.C_TEAL),
    ]
    ax.axhline(90.0, color=mod.C_SLATE, lw=0.80, ls=":", label="Nominal 90% target")
    for wi, (wk13, wk25, wlb, wcol) in enumerate(worlds):
        off = (wi - 1.0) * bw
        vals = []
        for st, ak, _, src in s_groups:
            if src == "hm13":
                vals.append(100.0 * float(hm13["strata"][st]["arms"][ak][wk13]["neg_all"]))
            else:
                vals.append(float(v25_1["strata"][st]["new_arm_diagnostics"][ak]["coverage_4worlds"][wk25]["neg_pooled_pct"]))
        ec = mod.C_SLATE if wi == 0 else "none"
        ax.bar(x_w + off, vals, width=bw * 0.90, color=wcol, edgecolor=ec, lw=0.4, alpha=0.92, label=wlb)
        for xi, v in zip(x_w + off, vals):
            y_off = 3.2 if wi == 1 else 0.7
            ax.text(xi, v + y_off, f"{v:.1f}", ha="center", va="bottom", fontsize=3.40, fontweight="bold",
                    color=mod.C_SLATE if wi == 0 else wcol)
        add_sr(fn, rows, "5d_3worlds", wk25, [f"{st}__{arm_clean[ak]}" for st, ak, _, _ in s_groups], vals, unit="percent")

    # Export complete 4-world true online vs fixed-future coverage audit for B, G, S!
    for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
        for ak in ("Cancel_Only_PreAct_IPW20", "Cond_PreAct_Gated_IPW20", "Censored_PreAct_Obs"):
            dg = v25_1["strata"][st]["new_arm_diagnostics"][ak]
            cw = dg["coverage_4worlds"]
            add_sr(
                fn, rows, "5d_true_online_pi_cont", f"{st}__{arm_clean[ak]}",
                ["world_bar0", "world_pi0", "world_true_online_pi_cont", "world_fixed_future_pi_cont"],
                [
                    float(cw["world_bar0"]["neg_pooled_pct"]),
                    float(cw["world_pi0"]["neg_pooled_pct"]),
                    float(cw["world_true_online_pi_cont"]["neg_pooled_pct"]),
                    float(cw["world_fixed_future_pi_cont"]["neg_pooled_pct"]),
                ],
                auxs=[
                    f"frac={cw['world_bar0']['neg_frac']}",
                    f"frac={cw['world_pi0']['neg_frac']}",
                    f"frac={cw['world_true_online_pi_cont']['neg_frac']};disagree_vs_fixed={dg['n_disagree_true_online_vs_fixed_future_pi_cont']}",
                    f"frac={cw['world_fixed_future_pi_cont']['neg_frac']}",
                ],
                unit="percent",
            )

    ax.axvline(2.5, color=mod.C_LGRAY, lw=0.75, ls=":")
    ax.text(
        0.50, 0.97,
        "True online $\\pi_{>i}^{\\mathrm{online}}$ vs fixed-future: 0/960 label disagreements\n(8/960 later-slot action shifts; BCN 0%: 100.0% across all worlds)",
        transform=ax.transAxes, ha="center", va="top", fontsize=3.85, color=mod.C_NAVY,
        bbox=dict(boxstyle="round,pad=0.14", fc="#EFF6FF", ec=mod.C_BLUE, lw=0.55, alpha=0.95),
    )
    ax.set_xticks(x_w); ax.set_xticklabels([lb for _, _, lb, _ in s_groups], fontsize=4.35)
    ax.tick_params(axis="y", labelsize=5.1)
    ax.set_ylim(54, 106)
    ax.set_yticks([60, 70, 80, 90, 100])
    ax.set_ylabel("All-event negative coverage (%)", fontsize=5.6)
    ax.set_title("Single-target 3-world coverage ($n = 20$)", fontsize=5.65, pad=4)
    ax.legend(loc="upper center", bbox_to_anchor=(0.50, 0.855), ncol=2, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none",
              fontsize=4.05, handlelength=0.90, columnspacing=0.45)

    fig.subplots_adjust(left=0.068, right=0.985, top=0.915, bottom=0.110)
    mod.save_fig(fig, "Fig5")
    mod.save_csv(fn, rows)


def build_fig6(mod: Any) -> None:
    """Fig. 6 (v26.0): Native 6.93-in print width, embedded Arial >= 6.11 pt (0 overlaps)."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "paper_v25"))
    import v25_fig56_panels as p25
    p25.build_fig6(mod)
