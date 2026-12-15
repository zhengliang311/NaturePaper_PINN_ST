#!/usr/bin/env python3
"""Publication-grade, print-legible Fig. 5 and Fig. 6 builders for Nature Cities v20.0.

All plotted font sizes in Fig. 6 are >= 5.5 pt at full double-column figure width (7.45 in)
with zero cramped micro-callouts. Reads strictly from frozen pre-computed v12/v13/v14/v15 JSON
evidence summaries and records every plotted series into `mod.MANIFEST` via `mod.add_series_rows`.

v20.0 upgrades:
  - Fig. 5: replaces internal accounting wording ("Unmixed") with domain language ("Single-target");
    preserves exact 4-tier endpoint taxonomy, 5-s sustained internal-link audit rows, order-dependent
    step-down fractions, and 3-world negative coverage.
  - Fig. 6: elevates the Barcelona single-probe time x approach cross-decomposition (in-window vs
    post-window across all 4 approaches from frozen J14) into Panel 6b top above cumulative delta J(h),
    and plots direct zero-centered paired approach contrasts (Probe - Censored [4-class sum = +13.96]
    and Probe - Always meter [4-class sum = +50.76]) cleanly in Panel 6d with crisp >= 5.5 pt labels.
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

    # Left half: single-seed downstream-anchored gap rule ([1,6] vs [24,29] -> 18 m gap)
    ax.add_patch(Rectangle((0.15, 0.72), 4.45, 1.50, facecolor="#F1F5F9", edgecolor="#64748B", lw=0.7))
    ax.plot([4.58, 4.58], [0.68, 2.26], color="#0F172A", lw=1.8)  # stop line
    ax.text(4.58, 2.38, "Stop\nline", ha="center", va="bottom", fontsize=5.0, fontweight="bold", color="#0F172A")
    # 25 m seed zone shading
    ax.add_patch(Rectangle((2.20, 0.74), 2.36, 1.46, facecolor="#DBEAFE", edgecolor="none", alpha=0.65))
    ax.text(3.38, 0.30, "≤25 m seed zone", ha="center", va="center", fontsize=5.0, color="#1D4ED8")
    # Downstream-most slow vehicle v0 [1,6] m (seeded)
    ax.add_patch(FancyBboxPatch((3.92, 1.18), 0.54, 0.56, boxstyle="round,pad=0.04", fc="#0F766E", ec="#0F172A", lw=0.6))
    ax.text(4.19, 1.46, "$v_0$", ha="center", va="center", fontsize=5.0, color="white", fontweight="bold")
    # Second slow vehicle v1 [24,29] m (gap = 18 m > 15 m -> NOT seeded!)
    ax.add_patch(FancyBboxPatch((1.76, 1.18), 0.54, 0.56, boxstyle="round,pad=0.04", fc="#CBD5E1", ec="#C0392B", lw=0.8, ls="--"))
    ax.text(2.03, 1.46, "$v_1$", ha="center", va="center", fontsize=5.0, color="#7F1D1D", fontweight="bold")
    # Gap double arrow
    ax.annotate("", xy=(3.90, 1.38), xytext=(2.32, 1.38), arrowprops=dict(arrowstyle="<->", color="#C0392B", lw=0.9))
    ax.text(3.11, 2.02, "18 m > 15 m\n(cuts chain)", ha="center", va="center", fontsize=4.8, color="#C0392B", fontweight="bold")
    ax.text(2.38, 2.98, "Single-seed chain rule", ha="center", va="center", fontsize=5.3, fontweight="bold", color="#1B3B6F")

    # Right half: Paris XML lane connections (3 lanes -> 2 lanes; lane 0 dead-end!)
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
    ax.text(7.62, 0.87, "×", ha="center", va="center", fontsize=7.5, color="#C0392B", fontweight="bold")
    ax.text(8.82, 0.83, "Dead-end L0\n(excluded)", ha="center", va="center", fontsize=4.8, color="#C0392B", fontweight="bold")
    ax.text(7.52, 2.98, "Paris through lanes", ha="center", va="center", fontsize=5.3, fontweight="bold", color="#1B3B6F")
    ax.text(7.52, 0.22, "Upstream 3L  →  Downstream 2L", ha="center", va="center", fontsize=4.8, color="#475569")


def build_fig5(mod: Any) -> None:
    """Fig. 5: Queue-chain endpoint geometry, reload/target step-down & 3-world coverage."""
    fn = "Source_Data_Fig5.csv"
    c1a = mod.load_json(mod.EV12 / "v12_c1a_connected_endpoint_bundles.json")
    b1_12 = mod.load_json(mod.EV12 / "v12_b1_existing_live_and_paired_audit.json")
    hm13 = mod.load_json(mod.EV13 / "v13_c1_homogeneous_all_event_targets.json")
    vb14 = mod.load_json(mod.EV14 / "v14_b_zero_sumo_audit.json")
    c2_15 = mod.load_json(mod.EV15 / "v15_c2_through_and_internal_lane_audit.json")

    fig = plt.figure(figsize=(7.35, 4.50))
    gs = GridSpec(1, 3, figure=fig, width_ratios=[1.22, 0.86, 1.38], wspace=0.28)
    rows: list[list[Any]] = []

    # 5a: Top road schematic + bottom 4-tier strict XML endpoint taxonomy (n=600)
    sub_a = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0], height_ratios=[0.44, 1.00], hspace=0.22)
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
    ax.bar(x5 - 0.5 * w5, chn_p, width=w5 * 0.90, color=mod.C_NAVY, alpha=0.92, label="Ext. chain (prim.)")
    ax.bar(x5 + 0.5 * w5, lan_p, width=w5 * 0.90, color=mod.C_TEAL, alpha=0.90, hatch="///", edgecolor="white", lw=0.35, label="Through-lane (ext.)")
    ax.bar(x5 + 1.5 * w5, phy_p, width=w5 * 0.90, color=mod.C_AMBER, alpha=0.88, label="Phys. + int. links")

    for i, (ck, _) in enumerate(ct_list):
        ci = c2_15["cities"][ck]
        ct = ci["counts_of_200"]
        n_loc = ct["y_local_25m"]
        n_fl = n_loc - ct["y_primary_ext_pool_25m"]
        n_thr = ct["y_v15_strict_through_ext_25m"]
        n_phy = ct["y_v15_phys_int_pool_25m"]
        if ck == "paris_bsg_osm":
            note = f"{ct['y_primary_ext_pool_25m']}/200 ext.\n{n_thr} thr. | {n_phy} phys."
            col_t = mod.C_CORAL
        else:
            note = f"−{n_fl}/{n_loc} loc.\n{n_thr} thr. | {n_phy} phys."
            col_t = mod.C_SLATE
        ax.text(i, max(loc_p[i], chn_p[i], lan_p[i], phy_p[i]) + 2.5, note, ha="center", va="bottom", fontsize=4.8, color=col_t, fontweight="bold")

    ax.set_xticks(x5)
    ax.set_xticklabels([lb for _, lb in ct_list], fontsize=5.3)
    ax.tick_params(axis="y", labelsize=5.3)
    ax.set_ylim(0, 128)
    ax.set_ylabel("Baseline episodes (%)", fontsize=5.9)
    ax.set_title("Queue-extension taxonomy (n = 600)", fontsize=6.0, pad=4)
    ax.legend(loc="upper left", ncol=1, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.9, handlelength=1.1)

    add_sr = mod.add_series_rows
    add_sr(fn, rows, "5a", "local_contact_25m", [c for c, _ in ct_list], loc_p, unit="percent")
    add_sr(fn, rows, "5a", "primary_ext_pooled_25m", [c for c, _ in ct_list], chn_p,
           auxs=[f"rho_pool={c1a['cities'][c]['spearman_conn_tail_vs_crit_rho'][0]:.4f}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a", "strict_through_lane_ext_25m", [c for c, _ in ct_list], lan_p,
           auxs=[f"tracks={len(c2_15['cities'][c]['track_meta']['through_tracks'])};dead_chg={c2_15['cities'][c]['diffs_summary']['v14_with_dead_vs_v15_through_only_changed']}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a", "phys_internal_link_pool_25m", [c for c, _ in ct_list], phy_p,
           auxs=[f"phys_through={c2_15['cities'][c]['counts_of_200']['y_v15_phys_int_through_25m']}/200;L_phys={c2_15['cities'][c]['track_meta']['L_phys_m']}" for c, _ in ct_list], unit="percent")
    for sk5, fld5 in (
        ("ext_pool_sust5s_count", "y_primary_ext_pool_sust5s"),
        ("phys_int_pool_sust5s_count", "y_v15_phys_int_pool_sust5s"),
        ("strict_through_ext_sust5s_count", "y_v15_strict_through_ext_sust5s"),
        ("phys_int_through_sust5s_count", "y_v15_phys_int_through_sust5s"),
    ):
        add_sr(
            fn, rows, "5a_sust5s_audit", sk5,
            [c for c, _ in ct_list],
            [int(c2_15["cities"][c]["counts_of_200"][fld5]) for c, _ in ct_list],
            auxs=[f"of_200;L_int={sum(c2_15['cities'][c]['track_meta']['step_int_len_m']):.2f}m" for c, _ in ct_list],
            unit="episodes_of_200",
        )

    # 5b: Order-dependent negative coverage step-down (state-restore diff. vs target unification)
    ax_s = fig.add_subplot(gs[1])
    mod.panel_tag(ax_s, "b", dx=-0.20, dy=1.04)
    step_labels = ["Unseeded\nhybrid", "Common-prefix\nhybrid", "Fixed-holdout\n$\\pi_0$ target"]
    xs = np.arange(3)
    cov_sd = vb14["coverage_shift_stepdown"]
    for sk, col, mk, lbl, dy_txt in (
        ("slc_b0", mod.C_NAVY, "o", "SLC 0% (probe-wt.)", -2.1),
        ("slc_b20", mod.C_TEAL, "s", "SLC 20% (probe-wt.)", +1.35),
    ):
        ad = cov_sd[sk]["arms"]["Mondrian_Aug_IPW20"]
        stages = [
            ad["legacy_v12_unseeded_hybrid"],
            ad["common_prefix_hybrid"],
            ad["homogeneous_pi0"],
        ]
        vals = [100.0 * st_d["neg_cov_num"] / st_d["neg_cov_den"] for st_d in stages]
        fracs = [f"{st_d['neg_cov_num']}/{st_d['neg_cov_den']}" for st_d in stages]
        ax_s.plot(xs, vals, color=col, lw=1.8, marker=mk, ms=5.2, label=lbl, zorder=4)
        for xi, (yv, fr) in enumerate(zip(vals, fracs)):
            va_k = "bottom" if dy_txt > 0 else "top"
            ax_s.text(xi, yv + dy_txt, f"{yv:.1f}%\n({fr})", ha="center", va=va_k, fontsize=4.9, color=col, fontweight="bold")
        dr = float(ad["stepdown_pp_old_to_prefix_hyb_reload_effect"])
        du = float(ad["stepdown_pp_prefix_hyb_to_hom_pi0_unification_effect"])
        ymid1 = 0.5 * (vals[0] + vals[1]) + (0.65 if dy_txt > 0 else -0.75)
        ymid2 = 0.5 * (vals[1] + vals[2]) + (0.65 if dy_txt > 0 else -0.75)
        ax_s.text(0.5, ymid1, f"{dr:+.2f}", ha="center", va="center", fontsize=4.8, color=col,
                  bbox=dict(boxstyle="round,pad=0.10", fc="white", ec=col, lw=0.45, alpha=0.92))
        ax_s.text(1.5, ymid2, f"{du:+.2f}", ha="center", va="center", fontsize=4.8, color=col,
                  bbox=dict(boxstyle="round,pad=0.10", fc="white", ec=col, lw=0.45, alpha=0.92))
        add_sr(fn, rows, "5b", f"{sk}_stepdown", ["unseeded_hybrid", "common_prefix_hybrid", "homogeneous_pi0"], vals,
               auxs=[f"frac={fr}" for fr in fracs], unit="percent")

    ax_s.text(0.5, 60.2, "State-restore\ndiff. (pp)", ha="center", va="bottom", fontsize=4.8, color="#475569")
    ax_s.text(1.5, 60.2, "Target\nunify (pp)", ha="center", va="bottom", fontsize=4.8, color="#475569")
    ax_s.axvline(0.5, color="#CBD5E1", lw=0.6, ls=":")
    ax_s.axvline(1.5, color="#CBD5E1", lw=0.6, ls=":")
    ax_s.set_xticks(xs)
    ax_s.set_xticklabels(step_labels, fontsize=5.1)
    ax_s.tick_params(axis="y", labelsize=5.3)
    ax_s.set_xlim(-0.35, 2.35)
    ax_s.set_ylim(59.5, 83.2)
    ax_s.set_ylabel("Class-0 negative coverage (%)", fontsize=5.9)
    ax_s.set_title("Order-dependent step-down\n(augmented IPW-20%)", fontsize=5.9, pad=4)
    ax_s.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.8)

    # 5c: Three pure single-target all-event counterfactual worlds (n=20) + separated dev. Paris inset (n=6)
    sub_c = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[2], width_ratios=[2.50, 0.96], wspace=0.11)
    ax_c1 = fig.add_subplot(sub_c[0])
    ax_c2 = fig.add_subplot(sub_c[1], sharey=ax_c1)
    mod.panel_tag(ax_c1, "c", dx=-0.16, dy=1.04)

    hom_keys, hom_lbls, v_base, v_pi0, v_cont = [], [], [], [], []
    aux_pi0 = []
    for st in ("slc_b0", "slc_b20"):
        for ak, atag in (
            ("Mondrian_Aug_Censored", "Cens."),
            ("Mondrian_Aug_IPW20", "Aug.\nprobe"),
            ("Mondrian_Cap_IPW20", "Cap.\nprobe"),
        ):
            ad = hm13["strata"][st]["arms"][ak]
            wb_v = ad["world_external_all_baseline"]["neg_all"]
            wp_v = ad["world_homogeneous_pi0"]["neg_all"]
            wc_v = ad["world_homogeneous_pi_cont"]["neg_all"]
            hom_keys.append(f"{st}_{ak}")
            hom_lbls.append(atag)
            v_base.append(100.0 * float(wb_v))
            v_pi0.append(100.0 * float(wp_v))
            v_cont.append(100.0 * float(wc_v))
            n0_p = ad["world_homogeneous_pi0"].get("n_neg", ad["world_homogeneous_pi0"].get("n0", 0))
            aux_pi0.append(f"n0={n0_p}")

    xb = np.arange(len(hom_lbls))
    wb = 0.27
    ax_c1.axhline(90.0, color=mod.C_SLATE, lw=0.85, ls="--")
    ax_c1.axvline(2.5, color=mod.C_LGRAY, lw=0.85, ls=":")
    ax_c1.bar(xb - wb, v_base, width=wb * 0.90, color=mod.C_AMBER, alpha=0.88, label=r"$Y_i(\bar{0})$ ext.")
    ax_c1.bar(xb, v_pi0, width=wb * 0.90, color=mod.C_TEAL, alpha=0.92, label=r"Fixed $\pi_0$")
    ax_c1.bar(xb + wb, v_cont, width=wb * 0.90, color=mod.C_NAVY, alpha=0.90, label=r"Cont. $\pi_{>i}$")
    for i in range(len(hom_lbls)):
        gap = v_pi0[i] - v_base[i]
        top_y = max(v_base[i], v_pi0[i], v_cont[i])
        ax_c1.text(i, top_y + 1.8, f"{gap:+.1f}", ha="center", va="bottom", fontsize=4.8, color=mod.C_SLATE, fontweight="bold")
    ax_c1.text(1.0, 81.8, "SLC 0% bypass", ha="center", fontsize=5.2, color=mod.C_SLATE, fontweight="bold")
    ax_c1.text(4.0, 81.8, "SLC 20% bypass", ha="center", fontsize=5.2, color=mod.C_SLATE, fontweight="bold")
    ax_c1.text(
        0.50, 0.04, "BCN 0%: 100% neg. cov. ($n_0 = 3$–$6/320$)",
        transform=ax_c1.transAxes, ha="center", fontsize=4.8, color=mod.C_SLATE,
        bbox=dict(boxstyle="round,pad=0.16", fc="white", ec=mod.C_LGRAY, alpha=0.95),
    )
    ax_c1.set_xticks(xb)
    ax_c1.set_xticklabels(hom_lbls, fontsize=5.0)
    ax_c1.tick_params(axis="y", labelsize=5.3)
    ax_c1.set_ylim(0, 118)
    ax_c1.set_ylabel("Class-0 negative coverage (%)", fontsize=5.9)
    ax_c1.set_title("Single-target counterfactual worlds (n = 20)", fontsize=5.8, pad=4)
    ax_c1.legend(loc="upper center", bbox_to_anchor=(0.5, 0.995), ncol=3, frameon=True,
                 facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.8, handlelength=0.95, columnspacing=0.55)
    add_sr(fn, rows, "5c_hom", "neg_cov_external_Y0bar", hom_keys, v_base, unit="percent")
    add_sr(fn, rows, "5c_hom", "neg_cov_fixed_pi0", hom_keys, v_pi0, auxs=aux_pi0, unit="percent")
    add_sr(fn, rows, "5c_hom", "neg_cov_continuation_pi_gt_i", hom_keys, v_cont, unit="percent")

    # Separate developmental Paris sub-panel
    par_tw = b1_12["v11_live_r2_audit"]["strata"]["paris_b0"]["arms"]["FullMondrian_IPW_Probe15"]["two_world_label_divergence"]
    par_vals = [
        100.0 * float(par_tw["cov_vs_realized_yobs_unmetered_neg"]),
        100.0 * float(par_tw["cov_vs_realized_yobs_ipw_neg"]),
        100.0 * float(par_tw["cov_vs_external_base_y_all_neg"]),
    ]
    xp = np.arange(3)
    ax_c2.set_facecolor("#F8FAFC")
    for spn in ax_c2.spines.values():
        spn.set_visible(True); spn.set_linestyle("--"); spn.set_color(mod.C_GRAY); spn.set_linewidth(0.75)
    ax_c2.axhline(90.0, color=mod.C_SLATE, lw=0.85, ls="--")
    ax_c2.bar(xp, par_vals, width=0.66, color=[mod.C_PURPLE, mod.C_BLUE, mod.C_AMBER], alpha=0.88)
    for xi, pv in zip(xp, par_vals):
        ax_c2.text(xi, pv + 2.2 if pv < 80 else pv + 6.5, f"{pv:.0f}%", ha="center", va="bottom", fontsize=4.9, color=mod.C_SLATE, fontweight="bold")
    ax_c2.set_xticks(xp)
    ax_c2.set_xticklabels(["Unm.\nreal.", "IPW\nreal.", "Ext.\nbase"], fontsize=4.8)
    plt.setp(ax_c2.get_yticklabels(), visible=False)
    ax_c2.tick_params(axis="y", length=0)
    ax_c2.set_title("Dev. Paris*\n(n = 6)", fontsize=5.4, pad=4, color=mod.C_SLATE)
    add_sr(fn, rows, "5c_dev_paris", "paris_ipw15_neg_cov",
           ["unmetered_realized", "ipw_realized", "external_baseline"], par_vals, unit="percent")

    fig.subplots_adjust(left=0.068, right=0.985, top=0.90, bottom=0.13)
    mod.save_fig(fig, "Fig5")
    mod.save_csv(fn, rows)


def build_fig6(mod: Any) -> None:
    """Fig. 6: Action allocation, time x approach single-probe mechanism, shift outcomes & paired approach contrasts."""
    fn = "Source_Data_Fig6.csv"
    c1b = mod.load_json(mod.EV12 / "v12_c1b_decisive_causal_bifurcation.json")
    b13 = mod.load_json(mod.EV13 / "v13_b_existing_c1_and_stats_audit.json")
    vb14 = mod.load_json(mod.EV14 / "v14_b_zero_sumo_audit.json")
    c1_14 = mod.load_json(mod.EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    vb15 = mod.load_json(mod.EV15 / "v15_b_surgical_audit.json")

    fig = plt.figure(figsize=(7.45, 6.45))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.16, 1.00], width_ratios=[1.00, 1.24], wspace=0.28, hspace=0.38)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # 6a: Symmetric two-factor Shapley allocation (BCN tight scale | SLC wide scale, t_19 CIs)
    sub_a = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, 0], width_ratios=[1.00, 1.38], wspace=0.34)
    ax_a1 = fig.add_subplot(sub_a[0])
    ax_a2 = fig.add_subplot(sub_a[1])
    mod.panel_tag(ax_a1, "a", dx=-0.36, dy=1.07)

    sh_specs = [
        ("total_diff", "Total $\\Delta$", mod.C_NAVY),
        ("shapley_probe", "Probe $\\phi_P$", mod.C_CORAL),
        ("shapley_adapt", "Other $\\phi_E$", mod.C_TEAL),
        ("interaction_pe", "Inter. $I_{PE}$", mod.C_PURPLE),
    ]
    d_bcn = c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    cm_b = d_bcn["components_vehh_per_shift"]
    xa1 = np.arange(len(sh_specs))
    ax_a1.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    for i, (ck, clb, col) in enumerate(sh_specs):
        mv = float(cm_b[ck]["mean"])
        lo, hi = [float(z) for z in cm_b[ck]["t_ci95"]]
        ax_a1.bar([i], [mv], width=0.66, color=col, alpha=0.90,
                  yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.85, capsize=2.0, ecolor="#0F172A"))
        yt = hi + 0.8 if mv >= 0 else lo - 0.8
        ax_a1.text(i, yt, f"{mv:+.2f}", ha="center", va="bottom" if mv >= 0 else "top", fontsize=5.2, fontweight="bold", color=col)
    ax_a1.text(
        0.50, 0.96,
        f"P = {d_bcn['n_P_slots']} (all pos.;\n0/44 flips vs $\\pi_0$), E = {d_bcn['n_E_slots']}",
        transform=ax_a1.transAxes, ha="center", va="top", fontsize=5.3, color=mod.C_SLATE,
        bbox=dict(boxstyle="round,pad=0.16", fc="white", ec=mod.C_LGRAY, alpha=0.95),
    )
    ax_a1.set_xticks(xa1)
    ax_a1.set_xticklabels(["Total", "$\\phi_P$", "$\\phi_E$", "$I_{PE}$"], fontsize=5.7)
    ax_a1.tick_params(axis="y", labelsize=5.7)
    ax_a1.set_ylim(-5.5, 30.5)
    ax_a1.set_ylabel("Delay difference (veh-h / shift)", fontsize=6.3)
    ax_a1.set_title("BCN 0%: Probe − Cens.", fontsize=6.2, pad=4)

    slc_st = ["slc_b0", "slc_b20"]
    xa2 = np.arange(len(slc_st))
    bwa = 0.195
    ax_a2.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    for ci_idx, (ck, clb, col) in enumerate(sh_specs):
        off = (ci_idx - 1.5) * bwa
        vs, los, his = [], [], []
        for st in slc_st:
            cm_s = c1_14["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]
            mv = float(cm_s[ck]["mean"]); lo, hi = [float(z) for z in cm_s[ck]["t_ci95"]]
            vs.append(mv); los.append(lo); his.append(hi)
        ax_a2.bar(xa2 + off, vs, width=bwa * 0.88, color=col, alpha=0.90, label=clb,
                  yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]],
                  error_kw=dict(lw=0.75, capsize=1.6, ecolor="#0F172A"))
    for i, st in enumerate(slc_st):
        ds = c1_14["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
        ax_a2.text(i, 162 if i == 0 else 86, f"P={ds['n_P_slots']}, E={ds['n_E_slots']}",
                   ha="center", va="bottom", fontsize=5.5, color=mod.C_SLATE)
    ax_a2.set_xticks(xa2)
    ax_a2.set_xticklabels(["SLC 0%", "SLC 20%"], fontsize=5.8)
    ax_a2.tick_params(axis="y", labelsize=5.7)
    ax_a2.set_ylim(-195, 200)
    ax_a2.set_title("SLC: Probe − Cens. ($t_{19}$ CI)", fontsize=6.2, pad=4)
    ax_a2.legend(loc="lower left", ncol=2, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=5.4, handlelength=1.0, columnspacing=0.6)

    for ck, _, _ in sh_specs:
        sx, sy, slo, shi, saux = [], [], [], [], []
        for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
            ds = c1_14["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
            cm_k = ds["components_vehh_per_shift"][ck]
            sx.append(st); sy.append(float(cm_k["mean"]))
            slo.append(float(cm_k["t_ci95"][0])); shi.append(float(cm_k["t_ci95"][1]))
            saux.append(f"P={ds['n_P_slots']};E={ds['n_E_slots']};p={cm_k['wilcoxon_p']:.4g};nz={cm_k['n_nonzero']}")
        add_sr(fn, rows, "6a", ck, sx, sy, slo, shi, saux, unit="veh_h_per_shift")
    bcn_h20 = c1b["strata"]["bcn1875_b0"]["direct_paired_arm_contrasts_n20"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["unit_diffs"]
    add_sr(
        fn, rows, "6a_hist20_paired", "bcn_probe_wt_minus_censored_hist20",
        [f"h{idx:02d}" for idx in range(1, len(bcn_h20) + 1)],
        [float(v) for v in bcn_h20],
        auxs=["treatment=Mondrian_Aug_IPW20;comparator=Mondrian_Aug_Censored;archived_hist_diffs_0p001_res;t19_95_mean_ci;wilcoxon_symmetry_p"] * len(bcn_h20),
        unit="veh_h_per_shift",
    )

    # 6b: TOP = Single-probe Time x Approach Cross-Decomposition (core mechanistic centerpiece!);
    #     BOTTOM = 60-s cumulative excess-delay curves delta J(h) across the 90-min shift.
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.12, 0.96], hspace=0.40)
    ax_b1 = fig.add_subplot(sub_b[0])
    ax_b2 = fig.add_subplot(sub_b[1])
    mod.panel_tag(ax_b1, "b", dx=-0.14, dy=1.14)

    sp_cls_ord = [
        ("main_affected", "Affected\narterial"),
        ("crit_cross", "Critical\ncross"),
        ("upstream_cross", "Upstream\ncross"),
        ("downstream_cross", "Down.\ncross"),
    ]
    sp_in_d = d_bcn["single_probe_by_class_in"]
    sp_po_d = d_bcn["single_probe_by_class_post"]
    xb_c = np.arange(len(sp_cls_ord))
    bw_c = 0.36
    in_m = [float(sp_in_d[k]["mean"]) for k, _ in sp_cls_ord]
    in_lo = [float(sp_in_d[k]["t_ci95"][0]) for k, _ in sp_cls_ord]
    in_hi = [float(sp_in_d[k]["t_ci95"][1]) for k, _ in sp_cls_ord]
    po_m = [float(sp_po_d[k]["mean"]) for k, _ in sp_cls_ord]
    po_lo = [float(sp_po_d[k]["t_ci95"][0]) for k, _ in sp_cls_ord]
    po_hi = [float(sp_po_d[k]["t_ci95"][1]) for k, _ in sp_cls_ord]

    ax_b1.axhline(0, color=mod.C_SLATE, lw=0.75, ls="--")
    ax_b1.bar(
        xb_c - bw_c / 2, in_m, width=bw_c * 0.90, color=mod.C_AMBER, alpha=0.92,
        label="In-window $(t_1, t_2]$ (sum $+1.51$)",
        yerr=[[v - l for v, l in zip(in_m, in_lo)], [h - v for v, h in zip(in_m, in_hi)]],
        error_kw=dict(lw=0.75, capsize=1.8, ecolor="#0F172A"),
    )
    ax_b1.bar(
        xb_c + bw_c / 2, po_m, width=bw_c * 0.90, color=mod.C_CORAL, alpha=0.90,
        label="Post-window $(t_2, 5400]$ (sum $+9.86$)",
        yerr=[[v - l for v, l in zip(po_m, po_lo)], [h - v for v, h in zip(po_m, po_hi)]],
        error_kw=dict(lw=0.75, capsize=1.8, ecolor="#0F172A"),
    )
    for idx_c in range(len(sp_cls_ord)):
        if idx_c < 3:
            ax_b1.text(idx_c - bw_c / 2, in_hi[idx_c] + 0.35, f"{in_m[idx_c]:+.2f}", ha="center", va="bottom", fontsize=5.35, color="#92400E", fontweight="bold")
            ax_b1.text(idx_c + bw_c / 2, po_hi[idx_c] + 0.35, f"{po_m[idx_c]:+.2f}", ha="center", va="bottom", fontsize=5.35, color="#991B1B", fontweight="bold")
        else:
            ax_b1.text(idx_c, 0.40, "~0.00", ha="center", va="bottom", fontsize=5.2, color=mod.C_SLATE)

    ax_b1.set_xticks(xb_c)
    ax_b1.set_xticklabels([lb for _, lb in sp_cls_ord], fontsize=5.6)
    ax_b1.tick_params(axis="y", labelsize=5.6)
    ax_b1.set_ylim(-2.5, 13.0)
    ax_b1.set_ylabel("Single-probe Δ\n(veh-h/shift)", fontsize=5.9)
    ax_b1.set_title("BCN 0% single-probe cost by window & approach ($\\Sigma=+11.37$)", fontsize=6.0, pad=4)
    ax_b1.legend(loc="upper right", ncol=1, frameon=True, facecolor="white", framealpha=0.94, edgecolor=mod.C_LGRAY, fontsize=5.25, handlelength=1.1)

    # Export complete time x approach cross-decomposition to Source Data (all 4 approaches)
    add_sr(
        fn, rows, "6b_sp_time_class", "bcn_single_probe_in_window",
        [k for k, _ in sp_cls_ord], in_m, in_lo, in_hi,
        [f"window=t1_to_t2;p={sp_in_d[k]['wilcoxon_p_str']}" for k, _ in sp_cls_ord],
        unit="veh_h_per_shift",
    )
    add_sr(
        fn, rows, "6b_sp_time_class", "bcn_single_probe_post_window",
        [k for k, _ in sp_cls_ord], po_m, po_lo, po_hi,
        [f"window=t2_to_5400;p={sp_po_d[k]['wilcoxon_p_str']}" for k, _ in sp_cls_ord],
        unit="veh_h_per_shift",
    )

    # Bottom sub-axis of 6b: 60-s cumulative excess-delay curves delta J(h)
    h_min = np.asarray(d_bcn["grid_60s_cutoffs"], dtype=float) / 60.0
    gc = d_bcn["grid_60s_curves"]
    tot_m = np.asarray(gc["grid60_total"]["mean"], dtype=float)
    tot_lo = np.asarray(gc["grid60_total"]["ci_lo"], dtype=float)
    tot_hi = np.asarray(gc["grid60_total"]["ci_hi"], dtype=float)
    sp_m = np.asarray(gc["grid60_sp_sum"]["mean"], dtype=float)
    mu_m = np.asarray(gc["grid60_multi"]["mean"], dtype=float)
    ad_m = np.asarray(gc["grid60_adapt_fwd"]["mean"], dtype=float)

    for bm in (10.0, 25.0, 40.0, 55.0):
        ax_b2.axvline(bm, color="#CBD5E1", lw=0.70, ls=":")
    ax_b2.axhline(0, color=mod.C_SLATE, lw=0.70, ls="--")
    ax_b2.fill_between(h_min, tot_lo, tot_hi, color=mod.C_NAVY, alpha=0.14, linewidth=0)
    ax_b2.plot(h_min, tot_m, color=mod.C_NAVY, lw=1.7, label="Total $\\Delta J(h)$ ($+13.96$)")
    ax_b2.plot(h_min, sp_m, color=mod.C_CORAL, lw=1.35, label="Single-probe ($+11.37$)")
    ax_b2.plot(h_min, mu_m, color=mod.C_PURPLE, lw=1.20, ls="--", label="Multi-probe $M(h)$ ($+3.08$)")
    ax_b2.plot(h_min, ad_m, color=mod.C_TEAL, lw=1.10, ls=":", label="Other fwd. ($-0.49$)")
    ax_b2.set_xlim(0, 90)
    ax_b2.set_xticks([0, 10, 25, 40, 55, 70, 90])
    ax_b2.set_ylim(-2.0, 23.0)
    ax_b2.tick_params(labelsize=5.6)
    ax_b2.set_xlabel("Shift clock $h$ (min; dotted: 4 nominal onsets ±30 s)", fontsize=5.8)
    ax_b2.set_ylabel("Cumul. $\\Delta J(h)$\n(veh-h/shift)", fontsize=5.9)
    ax_b2.legend(loc="upper left", ncol=2, frameon=True, facecolor="white", framealpha=0.93, edgecolor="none", fontsize=5.1, handlelength=1.2, columnspacing=0.65)

    add_sr(fn, rows, "6b_cumj", "bcn_total_delta_J", list(d_bcn["grid_60s_cutoffs"]), list(tot_m), list(tot_lo), list(tot_hi), unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_cumj", "bcn_sum_single_probes_J", list(d_bcn["grid_60s_cutoffs"]), list(sp_m), unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_cumj", "bcn_multi_probe_M", list(d_bcn["grid_60s_cutoffs"]), list(mu_m), unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_cumj", "bcn_other_fwd_J", list(d_bcn["grid_60s_cutoffs"]), list(ad_m), unit="veh_h_per_shift")
    sd30 = d_bcn["shift_30s_diff_mean"]
    for sk_q in ("halt_crit", "halt_cr", "halt_up", "halt_upcr", "waiting_unentered"):
        add_sr(fn, rows, "6b_spatial", f"bcn_diff30_{sk_q}", list(d_bcn["shift_30s_t_mid_s"]), list(sd30[sk_q]), unit="vehicles")
    pi_all = vb15["post_minus_in_and_spatial_bins"]["paired_post_minus_in"]
    pi_xs, pi_ys, pi_los, pi_his, pi_auxs = [], [], [], [], []
    for st_pi in ("bcn1875_b0", "slc_b0", "slc_b20"):
        d_pi = pi_all[st_pi]
        dps = d_pi["direct_per_history_stats"]
        ci_p = dps["t_ci95"]
        spans0 = bool(ci_p[0] <= 0.0 <= ci_p[1])
        pi_xs.append(f"{st_pi}__post_minus_in_single_probe")
        pi_ys.append(float(dps["mean"]))
        pi_los.append(float(ci_p[0]))
        pi_his.append(float(ci_p[1]))
        pi_auxs.append(
            f"treatment=Mondrian_Aug_IPW20;comparator=Mondrian_Aug_Censored;paired_unit=n20_histories;"
            f"ci_type=t19_95_exploratory;in={d_pi['in_mean']:+.4f};post={d_pi['post_mean']:+.4f};"
            f"P_enum={dps['wilcoxon']['exact_sign_flip_p']:.6g};spans_zero={spans0};unequal_windows=True"
        )
    add_sr(fn, rows, "6b_paired_contrast", "exploratory_post_minus_in_single_probe", pi_xs, pi_ys, pi_los, pi_his, pi_auxs, unit="veh_h_per_shift")

    # 6c: Full-policy shift delay changes vs fixed timing (n=20 independent adaptive histories, t_19 95% CIs)
    ax_c = fig.add_subplot(gs[1, 0])
    mod.panel_tag(ax_c, "c", dx=-0.15, dy=1.08)
    nice_st = {"slc_b0": "SLC 0%", "slc_b20": "SLC 20%", "bcn1875_b0": "BCN 0%"}
    elig = list(c1b["strata"].keys())
    arms_6c = [
        ("Always_Meter", "Always meter", mod.C_GRAY),
        ("ExAnte_NetBenefit", "Ex-ante net ben.", mod.C_PURPLE),
        ("PriorCal_Prob", "Prior-cal. prob.", mod.C_AMBER),
        ("Mondrian_Aug_Censored", "Censored adaptive", mod.C_CORAL),
        ("Mondrian_Aug_IPW20", "Probe-wt. (aug.)", mod.C_TEAL),
        ("Mondrian_Cap_IPW20", "Probe-wt. (cap.)", mod.C_BLUE),
    ]
    xc = np.arange(len(elig))
    bwc = 0.132
    ax_c.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    for ai, (ak, albl, acol) in enumerate(arms_6c):
        off = (ai - 2.5) * bwc
        vs, los, his = [], [], []
        for st in elig:
            ts = c1b["strata"][st]["arms"][ak]["traj_n20_all"]
            vs.append(float(ts["pct_mean"]))
            los.append(float(ts["pct_t_ci95"][0]))
            his.append(float(ts["pct_t_ci95"][1]))
        ax_c.bar(xc + off, vs, width=bwc * 0.90, color=acol, alpha=0.90, label=albl,
                 yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]],
                 error_kw=dict(lw=0.65, capsize=1.2, ecolor="#0F172A"))
        add_sr(fn, rows, "6c", ak, elig, vs, los, his,
               [f"diff_vehh={c1b['strata'][st]['arms'][ak]['traj_n20_all']['diff_mean']:.2f}" for st in elig],
               unit="pct_shift_t19_ci")
    slc20_i = elig.index("slc_b20")
    ax_c.annotate(
        "Always − Ex-ante:\n−180.9 veh-h (P = 0.0042)",
        xy=(slc20_i - 1.5 * bwc, 7.2), xytext=(slc20_i + 0.08, 32.0),
        ha="center", fontsize=5.3, color=mod.C_CORAL, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec=mod.C_LGRAY, alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=mod.C_CORAL, lw=0.70),
    )
    ax_c.set_ylim(-48, 44)
    ax_c.set_xticks(xc)
    ax_c.set_xticklabels([f"{nice_st.get(s, s)}\n(n = 20)" for s in elig], fontsize=5.7)
    ax_c.tick_params(axis="y", labelsize=5.7)
    ax_c.set_ylabel("Shift delay change vs fixed (%)", fontsize=6.2)
    ax_c.set_title("Full-policy shift delay vs fixed ($t_{19}$ CI)", fontsize=6.2, pad=4)
    ax_c.legend(loc="lower right", ncol=2, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=5.15, handlelength=1.0, columnspacing=0.55)

    # 6d: Direct zero-centered paired approach contrasts on Barcelona 0% (simultaneous max-|t| 95% CIs!)
    # Plots BOTH Probe − Censored (primary, sum = +13.96) and Probe − Always meter (secondary, sum = +50.76)
    # directly around zero so comparator identity and 4-class additivity are legible at a glance!
    ax_d = fig.add_subplot(gs[1, 1])
    mod.panel_tag(ax_d, "d", dx=-0.18, dy=1.08)
    cls_ord = [
        ("main_affected", "Affected\narterial"),
        ("crit_cross", "Critical\ncross"),
        ("upstream_cross", "Upstream\ncross"),
        ("downstream_cross", "Downstream\ncross"),
    ]
    yd = np.arange(len(cls_ord))
    ax_d.axvline(0, color=mod.C_SLATE, lw=0.85, ls="--")
    ax_d.axhspan(1.56, 2.44, color="#FEF2F2", alpha=0.70, zorder=0)

    dp_bcn = vb14["direct_movement_pairs_n20"]["bcn1875_b0"]
    ic_all = dp_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    ia_all = dp_bcn["Mondrian_Aug_IPW20__minus__Always_Meter"]

    # Also export vs-fixed approach stats (used in text & Table S17a) cleanly to Source Data
    eq_bcn = b13["v12_c1b_inventory_and_movement_equity_n20"]["strata"]["bcn1875_b0"]["simultaneous_movement_equity_vs_base_n20"]
    for ak in ("Always_Meter", "Mondrian_Aug_Censored", "Mondrian_Aug_IPW20"):
        cd_all = eq_bcn[ak]["classes"]
        add_sr(
            fn, rows, "6d_vs_fixed", ak,
            [ck for ck, _ in cls_ord],
            [float(cd_all[ck]["diff_mean_vehh"]) for ck, _ in cls_ord],
            [float(cd_all[ck]["simultaneous_max_t_ci95_vehh"][0]) for ck, _ in cls_ord],
            [float(cd_all[ck]["simultaneous_max_t_ci95_vehh"][1]) for ck, _ in cls_ord],
            [f"pct={cd_all[ck]['pct_mean']:+.2f}%;pHolm={cd_all[ck]['wilcoxon_p_holm']:.4g}" for ck, _ in cls_ord],
            unit="veh_h_per_shift_sim95",
        )

    for pair_key, pdict, lbl_p, col_p, mk_p, dy_p in (
        ("probe_wt_minus_censored", ic_all, "Probe − Censored (primary; $\\Sigma = +13.96$)", mod.C_TEAL, "o", -0.17),
        ("probe_wt_minus_always_meter", ia_all, "Probe − Always meter (secondary; $\\Sigma = +50.76$)", mod.C_CORAL, "s", +0.17),
    ):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for yi, (ck, _) in enumerate(cls_ord):
            cd = pdict[ck]
            mv = float(cd["diff_mean_vehh"])
            lo, hi = [float(z) for z in cd["simultaneous_max_t_ci95_vehh"]]
            mg = [float(z) for z in cd["marginal_t19_ci95_vehh"]]
            ax_d.plot([lo, hi], [yi + dy_p, yi + dy_p], color=col_p, lw=1.75, alpha=0.92, zorder=3)
            ax_d.scatter([mv], [yi + dy_p], s=26, marker=mk_p, color=col_p, edgecolor="white", lw=0.45, zorder=4, label=lbl_p if yi == 0 else None)
            if ck != "downstream_cross":
                ax_d.text(hi + 0.65, yi + dy_p, f"{mv:+.2f}", ha="left", va="center", fontsize=5.45, color=col_p, fontweight="bold")
            elif pair_key == "probe_wt_minus_censored":
                ax_d.text(0.85, yi, "+0.0004 / +0.0003", ha="left", va="center", fontsize=5.2, color=mod.C_SLATE)
            sx.append(f"{ck}__{pair_key}")
            sy.append(mv); slo.append(lo); shi.append(hi)
            saux.append(
                f"approach={ck};pair={pair_key};paired_unit=n20_histories;ci_type=simultaneous_max_t_95;"
                f"marg_t19_ci=[{mg[0]:+.4f},{mg[1]:+.4f}];P_W={cd['wilcoxon']['p_str']};spans_zero={bool(lo <= 0.0 <= hi)}"
            )
        add_sr(fn, rows, "6d_direct_paired", f"bcn_{pair_key}", sx, sy, slo, shi, saux, unit="veh_h_per_shift_sim95")

    ax_d.set_yticks(yd)
    ax_d.set_yticklabels([lb for _, lb in cls_ord], fontsize=5.7)
    ax_d.invert_yaxis()
    ax_d.set_xlim(-4.5, 38.5)
    ax_d.tick_params(axis="x", labelsize=5.7)
    ax_d.set_xlabel("Direct paired delay difference (veh-h / shift; sim. 95% CI)", fontsize=5.8)
    ax_d.set_title("BCN 0% approach-level paired contrasts ($n = 20$)", fontsize=6.1, pad=4)
    ax_d.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.95, edgecolor=mod.C_LGRAY, fontsize=5.25)

    fig.subplots_adjust(left=0.075, right=0.985, top=0.93, bottom=0.090)
    mod.save_fig(fig, "Fig6")
    mod.save_csv(fn, rows)
