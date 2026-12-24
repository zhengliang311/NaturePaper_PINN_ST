#!/usr/bin/env python3
"""Figure 2 builder for Nature Cities v27.0:
Physical Wave Mechanism & Primary-Arena Probing Paradox (Barcelona).

Panels:
  - 2a (Top-Left): Two-front kinematic reach (L > x_0, q_res = 0) & signal secant (w_sec < gamma w).
  - 2b (Top-Right): Pre-actuation hit share (separated denominators: probed alerts vs all {1} alerts <= 70 s).
  - 2c (Bottom-Left): Per-probe delay attribution comparing pre-70 s already-hit vs unresolved probes
    (Barcelona 37 pre-70 s +7.37 [64.8%] vs 7 unresolved +4.00 [2.87x/probe]; SLC 0% & 20% exact 0).
  - 2d (Bottom-Right, 2-row stacked): Barcelona 0% single-probe time x approach x cohort breakdown
    (+1.51 in-window vs +9.86 post-window, +7.00 later departures, 43/44 persistent offset shifts)
    and 60-s shift-clock cumulative delta J(h).
"""

from __future__ import annotations

from typing import Any
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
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


def build_fig2(mod: Any) -> None:
    fn = "Source_Data_Fig2.csv"
    c1_14 = mod.load_json(mod.EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    v23_aud = mod.load_json(mod.EV23 / "v23_deterministic_audit.json")
    v24_1 = mod.load_json(mod.EV24 / "v24_1_bcn_path_ab_summary.json")
    v25_aud = mod.load_json(mod.EV25 / "v25_zero_sim_and_readonly_audit.json")
    v25_1 = mod.load_json(mod.EV25 / "v25_1_armB_and_true_cont_summary.json")

    fig = plt.figure(figsize=(7.25, 6.45), facecolor="white")
    gs = GridSpec(2, 2, figure=fig, height_ratios=[0.95, 1.32], width_ratios=[1.02, 1.12], wspace=0.31, hspace=0.40)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # ------------------------------------------------------------------
    # 2a (Top-Left): Exact two-front wave geometry & post-reopening wedge
    # ------------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 0])
    mod.panel_tag(ax, "a", dx=-0.16, dy=1.10)
    _clean_ax(ax, grid_axis="none")
    t0, tc = 1.4, 3.2
    s_b, w_f, w_sec = 1.60, 4.50, 2.25
    t_star_f = tc + s_b * (tc - t0) / (w_f - s_b)
    x_star_f = s_b * (t_star_f - t0)
    t_star_s = tc + s_b * (tc - t0) / (w_sec - s_b)
    x_star_s = s_b * (t_star_s - t0)
    L_open = 0.80 * x_star_f
    t_hit = t0 + L_open / s_b
    t_clr_L = tc + L_open / w_f

    ax.axvspan(t0, tc, color="#FEE2E2", alpha=0.50, zorder=0)
    ax.axvspan(tc, t_star_f, color="#FEF3C7", alpha=0.40, zorder=0)
    ax.plot([t0, t_star_s], [0, x_star_s], color=mod.C_CORAL, lw=2.0, label="Queue-growth front ($s$)")
    ax.plot([tc, t_star_f], [0, x_star_f], color=mod.C_NAVY, lw=1.9, label="Upstream release wave ($w$)")
    ax.plot([tc, t_star_s], [0, x_star_s], color=mod.C_TEAL, lw=1.45, ls="--", label=r"Constructed mean-service secant ($\bar{w}_{\mathrm{sec}} < \gamma w$)")
    ax.axhline(L_open, color=mod.C_SLATE, lw=0.80, ls=":")
    ax.axhline(x_star_f, color=mod.C_GRAY, lw=0.70, ls="-.")
    ax.plot([t_hit, t_clr_L], [L_open, L_open], color=mod.C_CORAL, lw=3.0, solid_capstyle="round", zorder=4)
    ax.scatter([t_hit, t_star_f], [L_open, x_star_f], s=[28, 24], color=[mod.C_CORAL, mod.C_NAVY], zorder=5, edgecolor="white", lw=0.6)
    ax.annotate("Post-reopening\ncontact ($\\tau_{\\mathrm{obs}} > 0$)", xy=(t_clr_L, L_open), xytext=(t_star_f + 1.15, L_open - 1.55), fontsize=5.2, linespacing=1.25, fontweight="bold", color=mod.C_CORAL, arrowprops=dict(arrowstyle="->", color=mod.C_CORAL, lw=0.8))
    ax.annotate("Maximum reach $x^*$\n(grazing if $L=x^*$)", xy=(t_star_f, x_star_f), xytext=(t_star_f - 2.65, x_star_f + 1.35), fontsize=5.0, color=mod.C_NAVY, arrowprops=dict(arrowstyle="->", color=mod.C_NAVY, lw=0.75))
    ax.text((t0 + tc) / 2, 0.58, "Blocked\n($\\Delta, q_{\\mathrm{res}}=0$)", transform=ax.get_xaxis_transform(), ha="center", va="bottom", fontsize=5.1, linespacing=1.25, color="#991B1B", fontweight="bold")
    ax.text(t_star_f + 0.50, 0.25, "Wedge\n($\\Phi<1,\\,\\Psi>1$)", ha="left", va="bottom", fontsize=5.1, linespacing=1.25, color="#92400E", fontweight="bold")
    ax.set_xlim(0.8, t_star_s + 0.90)
    ax.set_ylim(0, x_star_s * 1.24)
    ax.set_xticks([t0, tc, t_hit]); ax.set_xticklabels(["$t_0$", "$t_c$", "   $t_{\\mathrm{reach}}$"], fontsize=5.5)
    ax.set_yticks([0, L_open, x_star_f]); ax.set_yticklabels(["0", "$L$", "$x^*$"], fontsize=5.5)
    ax.set_xlabel("Time relative to blockage onset (arb. units)", fontsize=5.8)
    ax.set_ylabel("Upstream distance (arb. units)", fontsize=5.8)
    ax.set_title("Two-front reach ($L > x_0$) and post-reopening wedge", fontsize=6.2, pad=4)
    ax.legend(loc="upper left", frameon=False, fontsize=5.1)

    add_sr(fn, rows, "2a_kinematics", "queue_growth_front", [t0, t_star_s], [0.0, x_star_s], unit="arb_units")
    add_sr(fn, rows, "2a_kinematics", "upstream_release_wave", [tc, t_star_f], [0.0, x_star_f], unit="arb_units")
    add_sr(fn, rows, "2a_kinematics", "avg_service_secant", [tc, t_star_s], [0.0, x_star_s], unit="arb_units")
    add_sr(fn, rows, "2a_kinematics", "open_interval_contact", [t_hit, t_clr_L], [L_open, L_open], unit="arb_units")

    # ------------------------------------------------------------------
    # 2b (Top-Right): Pre-actuation hit share (separated denominators)
    # ------------------------------------------------------------------
    ax_p = fig.add_subplot(gs[0, 1])
    mod.panel_tag(ax_p, "b", dx=-0.15, dy=1.10)
    _clean_ax(ax_p, grid_axis="y")
    s2_tbl = v23_aud["stage2_singleton_alert_pre_act_table"]
    s2_ord = [("bcn1875_b0", "Barcelona 0%\n(primary arena)"), ("slc_b0", "Salt Lake City 0%\n(generalization)"), ("slc_b20", "Salt Lake City 20%\n(generalization)")]
    xp2 = np.arange(len(s2_ord)); w_p2 = 0.36
    prb_hit_pct = [100.0 * s2_tbl[k]["aug_ipw20_probed_pre_act"] / s2_tbl[k]["aug_ipw20_probed_total"] for k, _ in s2_ord]
    alt_hit_pct = [float(s2_tbl[k]["aug_ipw20_singleton_alerts_pre_act_pct"]) for k, _ in s2_ord]

    ax_p.axvspan(-0.48, 0.48, color="#FEF2F2", alpha=0.45, zorder=0)
    ax_p.bar(xp2 - w_p2 / 2, prb_hit_pct, width=w_p2 * 0.88, color=mod.C_CORAL, alpha=0.92, label="Probed alerts hitting ≤70 s", zorder=3)
    ax_p.bar(xp2 + w_p2 / 2, alt_hit_pct, width=w_p2 * 0.88, color=mod.C_NAVY, alpha=0.88, label="All singleton {1} alerts ≤70 s", zorder=3)
    for i, (sk, _) in enumerate(s2_ord):
        d = s2_tbl[sk]
        ax_p.text(i - w_p2 / 2, prb_hit_pct[i] + 2.5, f"{d['aug_ipw20_probed_pre_act']}/{d['aug_ipw20_probed_total']}\n({prb_hit_pct[i]:.1f}%)", ha="center", va="bottom", fontsize=5.1, fontweight="bold", color=mod.C_CORAL, linespacing=1.15)
        ax_p.text(i + w_p2 / 2, alt_hit_pct[i] + 2.5, f"{d['aug_ipw20_singleton_alerts_pre_act']}/{d['aug_ipw20_singleton_alerts_total']}\n({alt_hit_pct[i]:.1f}%)", ha="center", va="bottom", fontsize=5.1, fontweight="bold", color=mod.C_NAVY, linespacing=1.15)
    ax_p.set_xticks(xp2); ax_p.set_xticklabels([lb for _, lb in s2_ord], fontsize=5.45)
    ax_p.set_yticks([0, 20, 40, 60, 80, 100])
    ax_p.spines["left"].set_bounds(0, 100)
    ax_p.tick_params(axis="y", labelsize=5.5)
    ax_p.set_ylim(0, 124)
    ax_p.set_ylabel("Confirmed by +70 s (%)", fontsize=5.8)
    ax_p.set_title("Pre-actuation hit share (separated denominators)", fontsize=6.2, pad=4)
    ax_p.legend(loc="upper right", frameon=False, fontsize=5.15, handlelength=1.0)

    add_sr(fn, rows, "2b_preact_stage2", "probed_alerts_hit_le70s_pct", [k for k, _ in s2_ord], prb_hit_pct,
           auxs=[f"{s2_tbl[k]['aug_ipw20_probed_pre_act']}/{s2_tbl[k]['aug_ipw20_probed_total']}" for k, _ in s2_ord], unit="percent")
    add_sr(fn, rows, "2b_preact_stage2", "all_singleton1_alerts_hit_le70s_pct", [k for k, _ in s2_ord], alt_hit_pct,
           auxs=[f"{s2_tbl[k]['aug_ipw20_singleton_alerts_pre_act']}/{s2_tbl[k]['aug_ipw20_singleton_alerts_total']}" for k, _ in s2_ord], unit="percent")

    # ------------------------------------------------------------------
    # 2c (Bottom-Left): Per-probe delay attribution (pre-70 s vs unresolved)
    # ------------------------------------------------------------------
    ax_c = fig.add_subplot(gs[1, 0])
    mod.panel_tag(ax_c, "c", dx=-0.16, dy=1.08)
    _clean_ax(ax_c, grid_axis="y")
    pc_all = v25_aud["path_c_per_probe_join"]
    bcn_pc = pc_all["bcn1875_b0"]
    s0_pc = pc_all["slc_b0"]
    s2_pc = pc_all["slc_b20"]
    s2_dg = v25_1["strata"]["slc_b20"]["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    n_cancel = s2_dg["n_cancelled_preact_probes"]
    c_bars = [
        ("BCN 0%\nPre-70 s\n(37 probes)", float(bcn_pc["shift_avg_20hist_stats"]["pre70_full"]["mean"]), bcn_pc["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"], mod.C_CORAL, "64.8% share\n+4.25 later dep."),
        ("BCN 0%\nUnresolved\n(7 probes)", float(bcn_pc["shift_avg_20hist_stats"]["unresolved_full"]["mean"]), bcn_pc["shift_avg_20hist_stats"]["unresolved_full"]["ci95_t"], mod.C_AMBER, f"35.2% share\n({bcn_pc['per_probe_mean_vehh']['ratio_unr_over_pre']:.2f}×/probe)"),
        ("SLC 0%\nPre-70 s\n(7 probes)", float(s0_pc["shift_avg_20hist_stats"]["pre70_full"]["mean"]), s0_pc["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"], mod.C_NAVY, "spans 0\n(5/7 lag-sat.)"),
        ("SLC 20%\nPre-70 s\n(8 probes)", float(s2_pc["shift_avg_20hist_stats"]["pre70_full"]["mean"]), s2_pc["shift_avg_20hist_stats"]["pre70_full"]["ci95_t"], mod.C_TEAL, "exact 0.000\n(7/8 lag-sat.)"),
    ]
    xc5 = np.arange(len(c_bars))
    ax_c.axvspan(-0.48, 1.48, color="#FEF2F2", alpha=0.38, zorder=0)
    ax_c.axhline(0, color=mod.C_SLATE, lw=0.80, ls="--")
    ax_c.axvline(1.5, color="#CBD5E1", lw=0.85, ls=":")
    for ci, (clb, mv, ci95, col, tag) in enumerate(c_bars):
        lo, hi = float(ci95[0]), float(ci95[1])
        ax_c.bar([ci], [mv], width=0.56, color=col, alpha=0.90, yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.80, capsize=1.8, ecolor="#0F172A"), zorder=3)
        yt = max(hi, mv) + 1.05
        mv_txt = "0.00" if abs(mv) < 0.005 else f"{mv:+.2f}"
        ax_c.text(ci, yt, f"{mv_txt}\n{tag}", ha="center", va="bottom", fontsize=5.15, fontweight="bold", color=col, linespacing=1.22)
    ax_c.text(0.50, 0.96, "BCN paired early − unresolved: +3.38 [−4.19, +10.94] ($\\mathit{P}_t = 0.362$)\nAll 12 final-slot probes were early hits (remaining-time confound)",
              transform=ax_c.transAxes, ha="center", va="top", fontsize=5.0, color="#334155", linespacing=1.28,
              bbox=dict(boxstyle="round,pad=0.26", fc="#F8FAFC", ec="none", alpha=0.95))
    ax_c.set_xticks(xc5); ax_c.set_xticklabels([x[0] for x in c_bars], fontsize=5.3)
    ax_c.tick_params(axis="y", labelsize=5.5)
    ax_c.set_ylim(-11.5, 43.0)
    ax_c.set_ylabel("Shift-average single-probe Δ (veh-h)", fontsize=5.8)
    ax_c.set_title("Shift-average delay contributions by probe status", fontsize=6.10, pad=4)

    add_sr(
        fn, rows, "2c_probe_cost", "shift_average_cost_pre70_vs_unresolved",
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
            f"per_probe={s2_pc['per_probe_mean_vehh']['pre70']:.3f};lag_sat={s2_dg['n_cancelled_lagged_obs_up_rho_ge_065']}/{n_cancel};exec_green_chg={s2_dg['n_cancelled_nonzero_exec_green_delta_vs_P']}/{n_cancel}",
            f"per_probe={pc_all['slc_b20']['per_probe_mean_vehh']['unresolved']:+.2f};spans_zero",
        ],
        unit="veh_h_per_shift",
    )
    bcn_st = bcn_pc["shift_avg_20hist_stats"]
    pre_lat_st = bcn_st["pre70_cohort_post"]
    pre_id_st = bcn_st["pre70_identical_prefix_full"]
    n_h = int(bcn_st["pre70_full"]["n_histories"])
    m_p, sd_p = float(bcn_st["pre70_full"]["mean"]), float(bcn_st["pre70_full"]["sd"])
    m_u, sd_u = float(bcn_st["unresolved_full"]["mean"]), float(bcn_st["unresolved_full"]["sd"])
    sd_a = float(bcn_st["all_single_probe_full"]["sd"])
    eu_m = m_p - m_u
    eu_se = float(np.sqrt((2.0 * (sd_p**2 + sd_u**2) - sd_a**2) / n_h))
    from scipy import stats as _sp_stats
    eu_tcrit = float(_sp_stats.t.ppf(0.975, n_h - 1))
    eu_pt = float(2.0 * _sp_stats.t.sf(abs(eu_m / eu_se), n_h - 1))
    add_sr(
        fn, rows, "2c_probe_cost", "bcn_annotated_diagnostics",
        ["pre70_later_departures", "paired_early_minus_unresolved", "pre70_identical_prefix_24of37"],
        [float(pre_lat_st["mean"]), eu_m, float(pre_id_st["mean"])],
        [float(pre_lat_st["ci95_t"][0]), eu_m - eu_tcrit * eu_se, float(pre_id_st["ci95_t"][0])],
        [float(pre_lat_st["ci95_t"][1]), eu_m + eu_tcrit * eu_se, float(pre_id_st["ci95_t"][1])],
        auxs=[
            f"P_W={pre_lat_st['wilcoxon_p_unrounded']:.4f};n_probes=37",
            f"P_t={eu_pt:.4f};slot4_confound=12_of_12_early",
            f"P_W={pre_id_st['wilcoxon_p_unrounded']:.4f};n_probes=24",
        ],
        unit="veh_h_per_shift",
    )

    # ------------------------------------------------------------------
    # 2d (Bottom-Right, 2-row stacked): Barcelona time x approach x cohort & cumulative delta J(h)
    # ------------------------------------------------------------------
    d_bcn = c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    sub_d = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 1], height_ratios=[1.18, 0.94], hspace=0.46)
    ax_d1 = fig.add_subplot(sub_d[0])
    ax_d2 = fig.add_subplot(sub_d[1])
    mod.panel_tag(ax_d1, "d", dx=-0.16, dy=1.14)
    _clean_ax(ax_d1, grid_axis="y")
    _clean_ax(ax_d2, grid_axis="y")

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

    ax_d1.axhline(0, color=mod.C_SLATE, lw=0.75, ls="--")
    ax_d1.bar(
        xb_c - bw_c / 2, in_m, width=bw_c * 0.90, color=mod.C_AMBER, alpha=0.92,
        label="In-win. ($+1.5$)",
        yerr=[[v - l for v, l in zip(in_m, in_lo)], [h - v for v, h in zip(in_m, in_hi)]],
        error_kw=dict(lw=0.75, capsize=1.7, ecolor="#0F172A"),
    )
    ax_d1.bar(
        xb_c + bw_c / 2, po_m, width=bw_c * 0.90, color=mod.C_CORAL, alpha=0.55,
        label="Post-win. ($+9.9$)",
        yerr=[[v - l for v, l in zip(po_m, po_lo)], [h - v for v, h in zip(po_m, po_hi)]],
        error_kw=dict(lw=0.75, capsize=1.7, ecolor="#0F172A"),
    )
    ax_d1.bar(
        xb_c + bw_c / 2, po_later, width=bw_c * 0.90, color=mod.C_CORAL, alpha=0.94,
        hatch="///", edgecolor="white", lw=0.35, label="Later dep. ($+7.0$)",
    )
    for idx_c in range(len(sp_cls_ord)):
        if idx_c < 3:
            ax_d1.text(idx_c - bw_c / 2, in_hi[idx_c] + 0.35, f"{in_m[idx_c]:+.2f}", ha="center", va="bottom", fontsize=5.35, color="#92400E", fontweight="bold")
            ax_d1.text(idx_c + bw_c / 2, po_hi[idx_c] + 0.35, f"{po_m[idx_c]:+.2f}", ha="center", va="bottom", fontsize=5.35, color="#991B1B", fontweight="bold")
        else:
            ax_d1.text(idx_c, 0.45, "~0.0", ha="center", va="bottom", fontsize=5.35, color=mod.C_SLATE)
    ax_d1.text(
        0.98, 0.97,
        f"Later dep.: +4.08 / +1.60 / +1.33\nOffset: {off_p['n_first_cycle_nonzero']}/44 1st & last ({off_p['n_all_post_cutoff_cycles_nonzero']}/44 all)\nMed. (nz): 1st {off_p['nonzero_first_shift_s_median_min_max'][0]:.0f} s, cross-cyc. {off_p['nonzero_cross_cycle_median_shift_s_median_min_max'][0]:.0f} s, last {off_p['nonzero_last_cycle_shift_s_median_min_max'][0]:.0f} s",
        transform=ax_d1.transAxes, ha="right", va="top", fontsize=4.65, color="#1E293B", linespacing=1.18,
        bbox=dict(boxstyle="round,pad=0.20", fc="#FFFBEB", ec="none", alpha=0.95),
    )
    ax_d1.set_xticks(xb_c); ax_d1.set_xticklabels([lb for _, lb in sp_cls_ord], fontsize=5.45)
    ax_d1.tick_params(axis="y", labelsize=5.45)
    ax_d1.set_ylim(-2.5, 21.0)
    ax_d1.set_ylabel("Single-probe Δ\n(veh-h/shift)", fontsize=5.7)
    ax_d1.set_title("BCN 0% time × approach × cohort ($+11.4$)", fontsize=6.1, pad=4)
    ax_d1.legend(loc="upper left", ncol=1, frameon=False, fontsize=5.2, handlelength=0.85, labelspacing=0.22)

    add_sr(fn, rows, "2d_sp_time_class", "bcn_single_probe_in_window", [k for k, _ in sp_cls_ord], in_m, in_lo, in_hi,
           [f"window=t1_to_t2;p={sp_in_d[k]['wilcoxon_p_str']}" for k, _ in sp_cls_ord], unit="veh_h_per_shift")
    add_sr(fn, rows, "2d_sp_time_class", "bcn_single_probe_post_window", [k for k, _ in sp_cls_ord], po_m, po_lo, po_hi,
           [f"window=t2_to_5400;p={sp_po_d[k]['wilcoxon_p_str']}" for k, _ in sp_cls_ord], unit="veh_h_per_shift")
    for coh_k in ("pre_win", "in_win", "post_win"):
        add_sr(
            fn, rows, "2d_post_cohort_4x3", f"bcn_post_window_cohort_{coh_k}",
            [k for k, _ in sp_cls_ord],
            [float(pb_po[k][coh_k]["mean"]) for k, _ in sp_cls_ord],
            [float(pb_po[k][coh_k]["ci95_t"][0]) for k, _ in sp_cls_ord],
            [float(pb_po[k][coh_k]["ci95_t"][1]) for k, _ in sp_cls_ord],
            [("P_W=—" if int(pb_po[k][coh_k].get("wilcoxon_n_nonzero", pb_po[k][coh_k].get("n_pos", 0) + pb_po[k][coh_k].get("n_neg", 0))) == 0 else f"P_W={pb_po[k][coh_k]['wilcoxon_p']:.4g}") for k, _ in sp_cls_ord],
            unit="veh_h_per_shift",
        )
    add_sr(
        fn, rows, "2d_signal_offset", "bcn_signal_offset_persistence",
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
        ax_d2.axvline(bm, color="#CBD5E1", lw=0.75, ls=":")
    ax_d2.scatter([10.0, 25.0, 40.0, 55.0], [26.0, 26.0, 26.0, 26.0], marker="v", s=12, color="#94A3B8", zorder=4)
    ax_d2.axhline(0, color=mod.C_SLATE, lw=0.70, ls="--")
    ax_d2.fill_between(h_min, tot_lo, tot_hi, color=mod.C_NAVY, alpha=0.14, linewidth=0)
    ax_d2.plot(h_min, tot_m, color=mod.C_NAVY, lw=1.7, label="Full ($+14.0$)")
    ax_d2.plot(h_min, sp_m, color=mod.C_CORAL, lw=1.35, label="Single ($+11.4$)")
    ax_d2.plot(h_min, mu_m, color=mod.C_PURPLE, lw=1.20, ls="--", label="Multi ($+3.1$)")
    ax_d2.plot(h_min, ad_m, color=mod.C_TEAL, lw=1.10, ls=":", label="Other ($-0.5$)")
    ax_d2.set_xlim(0, 90)
    ax_d2.set_xticks([0, 10, 25, 40, 55, 70, 90])
    ax_d2.set_ylim(-2.5, 27.0)
    ax_d2.tick_params(labelsize=5.45)
    ax_d2.set_xlabel("Shift clock $h$ (min; markers: 4 blockages ±30 s)", fontsize=5.7)
    ax_d2.set_ylabel("Cumul. $\\Delta J(h)$\n(veh-h/shift)", fontsize=5.7)
    ax_d2.legend(loc="upper left", bbox_to_anchor=(0.0, 0.94), ncol=2, frameon=False,
                 fontsize=5.2, handlelength=0.90, columnspacing=0.45, handletextpad=0.3)

    add_sr(fn, rows, "2d_cumj", "bcn_total_delta_J", list(d_bcn["grid_60s_cutoffs"]), list(tot_m), list(tot_lo), list(tot_hi), unit="veh_h_per_shift")
    add_sr(fn, rows, "2d_cumj", "bcn_sum_single_probes_J", list(d_bcn["grid_60s_cutoffs"]), list(sp_m), unit="veh_h_per_shift")
    add_sr(fn, rows, "2d_cumj", "bcn_multi_probe_M", list(d_bcn["grid_60s_cutoffs"]), list(mu_m), unit="veh_h_per_shift")
    add_sr(fn, rows, "2d_cumj", "bcn_other_fwd_J", list(d_bcn["grid_60s_cutoffs"]), list(ad_m), unit="veh_h_per_shift")
    sd30 = d_bcn["shift_30s_diff_mean"]
    for sk_q in ("halt_crit", "halt_cr", "halt_up", "halt_upcr", "waiting_unentered"):
        add_sr(fn, rows, "2d_spatial", f"bcn_diff30_{sk_q}", list(d_bcn["shift_30s_t_mid_s"]), list(sd30[sk_q]), unit="vehicles")

    fig.subplots_adjust(left=0.088, right=0.985, top=0.945, bottom=0.075)
    mod.save_fig(fig, "Fig2")
    mod.save_csv(fn, rows)
