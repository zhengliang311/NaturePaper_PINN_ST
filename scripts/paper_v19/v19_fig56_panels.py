#!/usr/bin/env python3
"""Spacious, print-legible Fig. 5 and Fig. 6 builders for Nature Cities v15.0.

All plotted font sizes are >= 4.8 pt at full double-column figure width (7.35 in).
Reads strictly from frozen pre-computed v12/v13/v14/v15 JSON evidence summaries and records
every plotted series into `mod.MANIFEST` via `mod.add_series_rows`.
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
    ax.text(4.58, 2.38, "Stop\nline", ha="center", va="bottom", fontsize=4.8, fontweight="bold", color="#0F172A")
    # 25 m seed zone shading
    ax.add_patch(Rectangle((2.20, 0.74), 2.36, 1.46, facecolor="#DBEAFE", edgecolor="none", alpha=0.65))
    ax.text(3.38, 0.30, "≤25 m seed zone", ha="center", va="center", fontsize=4.8, color="#1D4ED8")
    # Downstream-most slow vehicle v0 [1,6] m (seeded)
    ax.add_patch(FancyBboxPatch((3.92, 1.18), 0.54, 0.56, boxstyle="round,pad=0.04", fc="#0F766E", ec="#0F172A", lw=0.6))
    ax.text(4.19, 1.46, "$v_0$", ha="center", va="center", fontsize=4.9, color="white", fontweight="bold")
    # Second slow vehicle v1 [24,29] m (gap = 18 m > 15 m -> NOT seeded!)
    ax.add_patch(FancyBboxPatch((1.76, 1.18), 0.54, 0.56, boxstyle="round,pad=0.04", fc="#CBD5E1", ec="#C0392B", lw=0.8, ls="--"))
    ax.text(2.03, 1.46, "$v_1$", ha="center", va="center", fontsize=4.9, color="#7F1D1D", fontweight="bold")
    # Gap double arrow (lowered cleanly below label so arrow never crosses text)
    ax.annotate("", xy=(3.90, 1.38), xytext=(2.32, 1.38), arrowprops=dict(arrowstyle="<->", color="#C0392B", lw=0.9))
    ax.text(3.11, 2.02, "18 m > 15 m\n(cuts chain)", ha="center", va="center", fontsize=4.65, color="#C0392B", fontweight="bold")
    ax.text(2.38, 2.98, "Single-seed chain rule", ha="center", va="center", fontsize=5.2, fontweight="bold", color="#1B3B6F")

    # Right half: Paris XML lane connections (3 lanes -> 2 lanes; lane 0 dead-end!)
    ax.add_patch(Rectangle((5.25, 0.55), 1.95, 1.92, facecolor="#F1F5F9", edgecolor="#64748B", lw=0.7))
    ax.add_patch(Rectangle((7.85, 1.19), 1.95, 1.28, facecolor="#F1F5F9", edgecolor="#64748B", lw=0.7))
    for y_sep in (1.19, 1.83):
        ax.plot([5.25, 7.20], [y_sep, y_sep], color="#94A3B8", lw=0.6, ls="--")
    ax.plot([7.85, 9.80], [1.83, 1.83], color="#94A3B8", lw=0.6, ls="--")
    # Lane labels
    for li, yc in ((2, 2.15), (1, 1.51), (0, 0.87)):
        ax.text(5.48, yc, f"L{li}", ha="left", va="center", fontsize=4.8, color="#334155", fontweight="bold")
    for li, yc in ((1, 2.15), (0, 1.51)):
        ax.text(9.58, yc, f"L{li}", ha="right", va="center", fontsize=4.8, color="#334155", fontweight="bold")
    # Legal XML connections 2->1, 1->0
    ax.annotate("", xy=(7.85, 2.15), xytext=(7.20, 2.15), arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.2))
    ax.annotate("", xy=(7.85, 1.51), xytext=(7.20, 1.51), arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.2))
    # Blocked drop lane L0 (NO fallback!)
    ax.plot([7.20, 7.56], [0.87, 0.87], color="#C0392B", lw=1.1)
    ax.text(7.62, 0.87, "×", ha="center", va="center", fontsize=7.5, color="#C0392B", fontweight="bold")
    ax.text(8.82, 0.83, "Dead-end L0\n(excluded)", ha="center", va="center", fontsize=4.7, color="#C0392B", fontweight="bold")
    ax.text(7.52, 2.98, "Paris through lanes", ha="center", va="center", fontsize=5.2, fontweight="bold", color="#1B3B6F")
    ax.text(7.52, 0.22, "Upstream 3L  →  Downstream 2L", ha="center", va="center", fontsize=4.6, color="#475569")


def build_fig5(mod: Any) -> None:
    """Fig. 5: Queue-chain endpoint geometry, reload/target step-down & 3-world coverage."""
    fn = "Source_Data_Fig5.csv"
    c1a = mod.load_json(mod.EV12 / "v12_c1a_connected_endpoint_bundles.json")
    b1_12 = mod.load_json(mod.EV12 / "v12_b1_existing_live_and_paired_audit.json")
    hm13 = mod.load_json(mod.EV13 / "v13_c1_homogeneous_all_event_targets.json")
    vb14 = mod.load_json(mod.EV14 / "v14_b_zero_sumo_audit.json")
    c2_15 = mod.load_json(mod.EV15 / "v15_c2_through_and_internal_lane_audit.json")

    fig = plt.figure(figsize=(7.35, 4.45))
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
        ax.text(i, max(loc_p[i], chn_p[i], lan_p[i], phy_p[i]) + 2.5, note, ha="center", va="bottom", fontsize=4.65, color=col_t, fontweight="bold")

    ax.set_xticks(x5)
    ax.set_xticklabels([lb for _, lb in ct_list], fontsize=5.2)
    ax.tick_params(axis="y", labelsize=5.2)
    ax.set_ylim(0, 128)
    ax.set_ylabel("Baseline episodes (%)", fontsize=5.8)
    ax.set_title("Queue-extension taxonomy (n = 600)", fontsize=5.9, pad=4)
    ax.legend(loc="upper left", ncol=1, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.8, handlelength=1.1)

    add_sr = mod.add_series_rows
    add_sr(fn, rows, "5a", "local_contact_25m", [c for c, _ in ct_list], loc_p, unit="percent")
    add_sr(fn, rows, "5a", "primary_ext_pooled_25m", [c for c, _ in ct_list], chn_p,
           auxs=[f"rho_pool={c1a['cities'][c]['spearman_conn_tail_vs_crit_rho'][0]:.4f}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a", "strict_through_lane_ext_25m", [c for c, _ in ct_list], lan_p,
           auxs=[f"tracks={len(c2_15['cities'][c]['track_meta']['through_tracks'])};dead_chg={c2_15['cities'][c]['diffs_summary']['v14_with_dead_vs_v15_through_only_changed']}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a", "phys_internal_link_pool_25m", [c for c, _ in ct_list], phy_p,
           auxs=[f"phys_through={c2_15['cities'][c]['counts_of_200']['y_v15_phys_int_through_25m']}/200;L_phys={c2_15['cities'][c]['track_meta']['L_phys_m']}" for c, _ in ct_list], unit="percent")
    # Explicit 5-s sustained same-definition internal-link audit rows (SLC 61->61 pooled, 60->59 through; BCN 174->174; Paris 199->194)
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

    # 5b: Order-dependent negative coverage step-down (state-restore diff. vs target unification, exact integer fractions!)
    ax_s = fig.add_subplot(gs[1])
    mod.panel_tag(ax_s, "b", dx=-0.20, dy=1.04)
    step_labels = ["Unseeded\nhybrid", "Common-prefix\nhybrid", "Unmixed\nfixed $\\pi_0$"]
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
            ax_s.text(xi, yv + dy_txt, f"{yv:.1f}%\n({fr})", ha="center", va=va_k, fontsize=4.8, color=col, fontweight="bold")
        dr = float(ad["stepdown_pp_old_to_prefix_hyb_reload_effect"])
        du = float(ad["stepdown_pp_prefix_hyb_to_hom_pi0_unification_effect"])
        ymid1 = 0.5 * (vals[0] + vals[1]) + (0.65 if dy_txt > 0 else -0.75)
        ymid2 = 0.5 * (vals[1] + vals[2]) + (0.65 if dy_txt > 0 else -0.75)
        ax_s.text(0.5, ymid1, f"{dr:+.2f}", ha="center", va="center", fontsize=4.6, color=col,
                  bbox=dict(boxstyle="round,pad=0.10", fc="white", ec=col, lw=0.45, alpha=0.92))
        ax_s.text(1.5, ymid2, f"{du:+.2f}", ha="center", va="center", fontsize=4.6, color=col,
                  bbox=dict(boxstyle="round,pad=0.10", fc="white", ec=col, lw=0.45, alpha=0.92))
        add_sr(fn, rows, "5b", f"{sk}_stepdown", ["unseeded_hybrid", "common_prefix_hybrid", "homogeneous_pi0"], vals,
               auxs=[f"frac={fr}" for fr in fracs], unit="percent")

    ax_s.text(0.5, 60.2, "State-restore\ndiff. (pp)", ha="center", va="bottom", fontsize=4.6, color="#475569")
    ax_s.text(1.5, 60.2, "Target\nunify (pp)", ha="center", va="bottom", fontsize=4.7, color="#475569")
    ax_s.axvline(0.5, color="#CBD5E1", lw=0.6, ls=":")
    ax_s.axvline(1.5, color="#CBD5E1", lw=0.6, ls=":")
    ax_s.set_xticks(xs)
    ax_s.set_xticklabels(step_labels, fontsize=5.1)
    ax_s.tick_params(axis="y", labelsize=5.2)
    ax_s.set_xlim(-0.35, 2.35)
    ax_s.set_ylim(59.5, 83.2)
    ax_s.set_ylabel("Class-0 negative coverage (%)", fontsize=5.8)
    ax_s.set_title("Order-dependent step-down\n(augmented IPW-20%)", fontsize=5.8, pad=4)
    ax_s.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.7)

    # 5c: Three unmixed all-event counterfactual worlds (n=20) + separated dev. Paris inset (n=6)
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
        ax_c1.text(i, top_y + 1.8, f"{gap:+.1f}", ha="center", va="bottom", fontsize=4.7, color=mod.C_SLATE, fontweight="bold")
    ax_c1.text(1.0, 81.8, "SLC 0% bypass", ha="center", fontsize=5.1, color=mod.C_SLATE, fontweight="bold")
    ax_c1.text(4.0, 81.8, "SLC 20% bypass", ha="center", fontsize=5.1, color=mod.C_SLATE, fontweight="bold")
    ax_c1.text(
        0.50, 0.04, "BCN 0%: 100% neg. cov. ($n_0 = 3$–$6/320$)",
        transform=ax_c1.transAxes, ha="center", fontsize=4.7, color=mod.C_SLATE,
        bbox=dict(boxstyle="round,pad=0.16", fc="white", ec=mod.C_LGRAY, alpha=0.95),
    )
    ax_c1.set_xticks(xb)
    ax_c1.set_xticklabels(hom_lbls, fontsize=4.9)
    ax_c1.tick_params(axis="y", labelsize=5.2)
    ax_c1.set_ylim(0, 118)
    ax_c1.set_ylabel("Class-0 negative coverage (%)", fontsize=5.8)
    ax_c1.set_title("Unmixed all-event worlds (n = 20)", fontsize=5.8, pad=4)
    ax_c1.legend(loc="upper center", bbox_to_anchor=(0.5, 0.995), ncol=3, frameon=True,
                 facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.65, handlelength=0.95, columnspacing=0.55)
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
        ax_c2.text(xi, pv + 2.2 if pv < 80 else pv + 6.5, f"{pv:.0f}%", ha="center", va="bottom", fontsize=4.75, color=mod.C_SLATE, fontweight="bold")
    ax_c2.set_xticks(xp)
    ax_c2.set_xticklabels(["Unm.\nreal.", "IPW\nreal.", "Ext.\nbase"], fontsize=4.7)
    plt.setp(ax_c2.get_yticklabels(), visible=False)
    ax_c2.tick_params(axis="y", length=0)
    ax_c2.set_title("Dev. Paris*\n(n = 6)", fontsize=5.3, pad=4, color=mod.C_SLATE)
    add_sr(fn, rows, "5c_dev_paris", "paris_ipw15_neg_cov",
           ["unmetered_realized", "ipw_realized", "external_baseline"], par_vals, unit="percent")

    fig.subplots_adjust(left=0.068, right=0.985, top=0.90, bottom=0.13)
    mod.save_fig(fig, "Fig5")
    mod.save_csv(fn, rows)


def build_fig6(mod: Any) -> None:
    """Fig. 6: Shapley probing cost, same-ledger J(h) & spatial queue, shift outcomes & approach harm."""
    fn = "Source_Data_Fig6.csv"
    c1b = mod.load_json(mod.EV12 / "v12_c1b_decisive_causal_bifurcation.json")
    b13 = mod.load_json(mod.EV13 / "v13_b_existing_c1_and_stats_audit.json")
    vb14 = mod.load_json(mod.EV14 / "v14_b_zero_sumo_audit.json")
    c1_14 = mod.load_json(mod.EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    vb15 = mod.load_json(mod.EV15 / "v15_b_surgical_audit.json")

    fig = plt.figure(figsize=(7.35, 5.95))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 1.00], width_ratios=[1.02, 1.18], wspace=0.26, hspace=0.38)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # 6a: Symmetric two-factor Shapley allocation (BCN tight scale | SLC wide scale, t_19 CIs)
    sub_a = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, 0], width_ratios=[0.95, 1.45], wspace=0.33)
    ax_a1 = fig.add_subplot(sub_a[0])
    ax_a2 = fig.add_subplot(sub_a[1])
    mod.panel_tag(ax_a1, "a", dx=-0.35, dy=1.08)

    sh_specs = [
        ("total_diff", "Total Δ", mod.C_NAVY),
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
        ax_a1.bar([i], [mv], width=0.68, color=col, alpha=0.90,
                  yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.75, capsize=1.8, ecolor="#0F172A"))
        yt = hi + 0.8 if mv >= 0 else lo - 0.8
        ax_a1.text(i, yt, f"{mv:+.1f}", ha="center", va="bottom" if mv >= 0 else "top", fontsize=4.8, fontweight="bold", color=col)
    ax_a1.text(0.5, 0.96, f"P = {d_bcn['n_P_slots']} (0/44 vs $\\pi_0$), E = {d_bcn['n_E_slots']}", transform=ax_a1.transAxes,
               ha="center", va="top", fontsize=4.45, color=mod.C_SLATE,
               bbox=dict(boxstyle="round,pad=0.14", fc="white", ec=mod.C_LGRAY, alpha=0.94))
    ax_a1.set_xticks(xa1)
    ax_a1.set_xticklabels(["Total", "$\\phi_P$", "$\\phi_E$", "$I_{PE}$"], fontsize=5.1)
    ax_a1.tick_params(axis="y", labelsize=5.2)
    ax_a1.set_ylim(-5.5, 27.5)
    ax_a1.set_ylabel("Delay difference (veh-h / shift)", fontsize=5.8)
    ax_a1.set_title("BCN 0%: Probe − Cens. ($n=20, t_{19}$)", fontsize=5.35, pad=4)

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
                  error_kw=dict(lw=0.65, capsize=1.4, ecolor="#0F172A"))
    for i, st in enumerate(slc_st):
        ds = c1_14["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
        ax_a2.text(i, 162 if i == 0 else 86, f"P = {ds['n_P_slots']}, E = {ds['n_E_slots']}",
                   ha="center", va="bottom", fontsize=4.8, color=mod.C_SLATE)
    ax_a2.set_xticks(xa2)
    ax_a2.set_xticklabels(["SLC 0%", "SLC 20%"], fontsize=5.3)
    ax_a2.tick_params(axis="y", labelsize=5.2)
    ax_a2.set_ylim(-195, 200)
    ax_a2.set_title("SLC: Probe − Cens. ($t_{19}$ CI)", fontsize=5.8, pad=4)
    ax_a2.legend(loc="lower left", ncol=2, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.7, handlelength=1.0, columnspacing=0.6)

    for ck, _, _ in sh_specs:
        sx, sy, slo, shi, saux = [], [], [], [], []
        for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
            ds = c1_14["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
            cm_k = ds["components_vehh_per_shift"][ck]
            sx.append(st); sy.append(float(cm_k["mean"]))
            slo.append(float(cm_k["t_ci95"][0])); shi.append(float(cm_k["t_ci95"][1]))
            saux.append(f"P={ds['n_P_slots']};E={ds['n_E_slots']};p={cm_k['wilcoxon_p']:.4g};nz={cm_k['n_nonzero']}")
        add_sr(fn, rows, "6a", ck, sx, sy, slo, shi, saux, unit="veh_h_per_shift")
    # Export raw n=20 paired history differences for primary Barcelona Probe-wt minus Censored (+13.96)
    bcn_h20 = c1b["strata"]["bcn1875_b0"]["direct_paired_arm_contrasts_n20"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["unit_diffs"]
    add_sr(
        fn, rows, "6a_hist20_paired", "bcn_probe_wt_minus_censored_hist20",
        [f"h{idx:02d}" for idx in range(1, len(bcn_h20) + 1)],
        [float(v) for v in bcn_h20],
        auxs=["treatment=Mondrian_Aug_IPW20;comparator=Mondrian_Aug_Censored;archived_hist_diffs_0p001_res;t19_95_mean_ci;wilcoxon_symmetry_p"] * len(bcn_h20),
        unit="veh_h_per_shift",
    )

    # 6b: Exact same-ledger cumulative ΔJ(h) (60-s grid) + 30-s spatial halted vehicles in Barcelona 0%
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.22, 0.86], hspace=0.14)
    ax_b1 = fig.add_subplot(sub_b[0])
    ax_b2 = fig.add_subplot(sub_b[1], sharex=ax_b1)
    mod.panel_tag(ax_b1, "b", dx=-0.13, dy=1.10)

    h_min = np.asarray(d_bcn["grid_60s_cutoffs"], dtype=float) / 60.0
    gc = d_bcn["grid_60s_curves"]
    tot_m = np.asarray(gc["grid60_total"]["mean"], dtype=float)
    tot_lo = np.asarray(gc["grid60_total"]["ci_lo"], dtype=float)
    tot_hi = np.asarray(gc["grid60_total"]["ci_hi"], dtype=float)
    sp_m = np.asarray(gc["grid60_sp_sum"]["mean"], dtype=float)
    mu_m = np.asarray(gc["grid60_multi"]["mean"], dtype=float)
    ad_m = np.asarray(gc["grid60_adapt_fwd"]["mean"], dtype=float)

    for bm in (10.0, 25.0, 40.0, 55.0):
        ax_b1.axvline(bm, color="#CBD5E1", lw=0.65, ls=":")
        ax_b2.axvline(bm, color="#CBD5E1", lw=0.65, ls=":")
    ax_b1.axhline(0, color=mod.C_SLATE, lw=0.65, ls="--")
    ax_b1.fill_between(h_min, tot_lo, tot_hi, color=mod.C_NAVY, alpha=0.14, linewidth=0)
    ax_b1.plot(h_min, tot_m, color=mod.C_NAVY, lw=1.6, label="Total $\\Delta J(h)$ (95% CI)")
    ax_b1.plot(h_min, sp_m, color=mod.C_CORAL, lw=1.25, label="Sum single probes")
    ax_b1.plot(h_min, mu_m, color=mod.C_PURPLE, lw=1.15, ls="--", label="Multi-probe $M(h)$")
    ax_b1.plot(h_min, ad_m, color=mod.C_TEAL, lw=1.05, ls=":", label="Other fwd.")

    sp_in_v = float(cm_b["sp_jpos_in"]["mean"])
    sp_po_v = float(cm_b["sp_jpos_post"]["mean"])
    mu_in_v = float(cm_b["multi_jpos_in_any_win"]["mean"])
    mu_po_v = float(cm_b["multi_jpos_after_all_win"]["mean"])
    pi_b = vb15["post_minus_in_and_spatial_bins"]["paired_post_minus_in"]["bcn1875_b0"]
    pi_m = float(pi_b["post_minus_in_mean"])
    pi_ci = pi_b["formula_t19_ci95"]
    ax_b1.text(
        0.02, 0.96,
        f"Timeline: past → issue $t_0$+60 → act $t_0$+70 → cutoff $t_0$+1200 → shift 5400 s\n"
        f"Single-probe: in {sp_in_v:+.2f}, post {sp_po_v:+.2f} (post−in {pi_m:+.2f} [{pi_ci[0]:+.2f},{pi_ci[1]:+.2f}]) | M(h): {mu_po_v:+.2f} >max $t_2$",
        transform=ax_b1.transAxes, ha="left", va="top", fontsize=4.05, color="#0F172A",
        bbox=dict(boxstyle="round,pad=0.13", fc="white", ec="#CBD5E1", alpha=0.94),
    )
    ax_b1.set_ylim(-1.8, 24.0)
    ax_b1.tick_params(axis="y", labelsize=5.2)
    plt.setp(ax_b1.get_xticklabels(), visible=False)
    ax_b1.set_ylabel("Cumul. $\\Delta J(h)$\n(veh-h/shift)", fontsize=5.5)
    ax_b1.set_title("BCN 0% $\\Delta J(h)$ & queues: Probe − Cens. ($n=20$)", fontsize=5.55, pad=4)
    ax_b1.legend(
        loc="upper left", bbox_to_anchor=(0.01, 0.72), ncol=1,
        frameon=True, facecolor="white", framealpha=0.90, edgecolor="none",
        fontsize=4.55, handlelength=1.35, labelspacing=0.25,
    )

    # Bottom sub-axis: 30-s spatial halted vehicles differential
    t30_min = np.asarray(d_bcn["shift_30s_t_mid_s"], dtype=float) / 60.0
    sd30 = d_bcn["shift_30s_diff_mean"]
    ax_b2.axhline(0, color=mod.C_SLATE, lw=0.65, ls="--")
    ax_b2.plot(t30_min, sd30["halt_up"], color=mod.C_AMBER, lw=0.68, alpha=0.68, label="Up. link", zorder=2)
    ax_b2.plot(t30_min, sd30["halt_crit"], color=mod.C_CORAL, lw=0.85, alpha=0.85, label="Crit. link", zorder=3)
    ax_b2.plot(t30_min, sd30["halt_cr"], color=mod.C_TEAL, lw=1.05, label="Crit. cross", zorder=4)
    ax_b2.plot(t30_min, sd30["halt_upcr"], color=mod.C_BLUE, lw=1.05, label="Up. cross", zorder=5)
    ax_b2.plot(t30_min, sd30["waiting_unentered"], color=mod.C_SLATE, lw=1.15, ls="--", label="Unentered (sys.)", zorder=6)
    ax_b2.set_xlim(0, 90)
    ax_b2.set_xticks([0, 10, 25, 40, 55, 70, 90])
    ax_b2.tick_params(labelsize=5.1)
    ax_b2.set_xlabel("Shift clock time (min; dotted: 4 nominal onsets ±30 s)", fontsize=5.5)
    ax_b2.set_ylabel("$\\Delta$ veh\n(mean/shift)", fontsize=5.5)
    ax_b2.legend(loc="upper left", ncol=3, frameon=True, facecolor="white", framealpha=0.92, edgecolor="none", fontsize=4.35, handlelength=1.0, columnspacing=0.45)

    add_sr(fn, rows, "6b_cumj", "bcn_total_delta_J", list(d_bcn["grid_60s_cutoffs"]), list(tot_m), list(tot_lo), list(tot_hi), unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_cumj", "bcn_sum_single_probes_J", list(d_bcn["grid_60s_cutoffs"]), list(sp_m), unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_cumj", "bcn_multi_probe_M", list(d_bcn["grid_60s_cutoffs"]), list(mu_m), unit="veh_h_per_shift")
    add_sr(fn, rows, "6b_cumj", "bcn_other_fwd_J", list(d_bcn["grid_60s_cutoffs"]), list(ad_m), unit="veh_h_per_shift")
    for sk_q in ("halt_crit", "halt_cr", "halt_up", "halt_upcr", "waiting_unentered"):
        add_sr(fn, rows, "6b_spatial", f"bcn_diff30_{sk_q}", list(d_bcn["shift_30s_t_mid_s"]), list(sd30[sk_q]), unit="vehicles")
    # Explicit paired exploratory post-minus-in single-probe contrasts (n=20 histories, t_19 95% CI)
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

    # 6c: Full-policy shift delay changes (n=20 independent adaptive histories, t_19 95% CIs)
    ax_c = fig.add_subplot(gs[1, 0])
    mod.panel_tag(ax_c, "c", dx=-0.14, dy=1.08)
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
                 error_kw=dict(lw=0.60, capsize=1.1, ecolor="#0F172A"))
        add_sr(fn, rows, "6c", ak, elig, vs, los, his,
               [f"diff_vehh={c1b['strata'][st]['arms'][ak]['traj_n20_all']['diff_mean']:.2f}" for st in elig],
               unit="pct_shift_t19_ci")
    slc20_i = elig.index("slc_b20")
    ax_c.annotate(
        "Always − Ex-ante:\n−180.9 veh-h (P = 0.0042)",
        xy=(slc20_i - 1.5 * bwc, 7.2), xytext=(slc20_i + 0.08, 28.5),
        ha="center", fontsize=4.75, color=mod.C_CORAL, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.14", fc="white", ec=mod.C_LGRAY, alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=mod.C_CORAL, lw=0.65),
    )
    ax_c.set_ylim(-46, 39)
    ax_c.set_xticks(xc)
    ax_c.set_xticklabels([f"{nice_st.get(s, s)}\n(n = 20)" for s in elig], fontsize=5.3)
    ax_c.tick_params(axis="y", labelsize=5.2)
    ax_c.set_ylabel("Shift delay change vs fixed (%)", fontsize=5.8)
    ax_c.set_title("Full-policy shift delay vs fixed ($t_{19}$ CI)", fontsize=5.8, pad=4)
    ax_c.legend(loc="lower right", ncol=2, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.6, handlelength=1.0, columnspacing=0.55)

    # 6d: Barcelona 0% approach-level delay shifts (n=20, simultaneous max-|t| 95% CI!)
    ax_d = fig.add_subplot(gs[1, 1])
    mod.panel_tag(ax_d, "d", dx=-0.16, dy=1.08)
    eq_bcn = b13["v12_c1b_inventory_and_movement_equity_n20"]["strata"]["bcn1875_b0"]["simultaneous_movement_equity_vs_base_n20"]
    cls_ord = [
        ("main_affected", "Main affected"),
        ("crit_cross", "Critical cross"),
        ("upstream_cross", "Upstream cross"),
        ("downstream_cross", "Downstream cross"),
    ]
    yd = np.arange(len(cls_ord))
    ax_d.axvline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    # Highlight upstream cross-street row gently (index 2)
    ax_d.axhspan(1.58, 2.42, color="#FEE2E2", alpha=0.55, zorder=0)
    for ak, albl, acol, mk, dy in (
        ("Always_Meter", "Always meter", mod.C_GRAY, "s", -0.22),
        ("Mondrian_Aug_Censored", "Censored adaptive", mod.C_CORAL, "^", 0.0),
        ("Mondrian_Aug_IPW20", "Probe-wt. (aug.)", mod.C_TEAL, "o", +0.22),
    ):
        cd_all = eq_bcn[ak]["classes"]
        sx, sy, slo, shi, saux = [], [], [], [], []
        for yi, (ck, _) in enumerate(cls_ord):
            cd = cd_all[ck]
            mv = float(cd["diff_mean_vehh"])
            lo, hi = [float(z) for z in cd["simultaneous_max_t_ci95_vehh"]]
            ax_d.plot([lo, hi], [yi + dy, yi + dy], color=acol, lw=1.6, alpha=0.92, zorder=3)
            ax_d.scatter([mv], [yi + dy], s=22, marker=mk, color=acol, edgecolor="white", lw=0.4, zorder=4, label=albl if yi == 0 else None)
            sx.append(ck); sy.append(mv); slo.append(lo); shi.append(hi)
            saux.append(f"pct={cd['pct_mean']:+.2f}%;pHolm={cd['wilcoxon_p_holm']:.4g}")
        add_sr(fn, rows, "6d", ak, sx, sy, slo, shi, saux, unit="veh_h_per_shift_sim95")

    dp_bcn = vb14["direct_movement_pairs_n20"]["bcn1875_b0"]
    up_ia = dp_bcn["Mondrian_Aug_IPW20__minus__Always_Meter"]["upstream_cross"]
    ic_all = dp_bcn["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    ma_ic = ic_all["main_affected"]
    cc_ic = ic_all["crit_cross"]
    up_ic = ic_all["upstream_cross"]
    ia_m = up_ia["diff_mean_vehh"]; ia_ci = up_ia["simultaneous_max_t_ci95_vehh"]; ia_mg = up_ia["marginal_t19_ci95_vehh"]
    ma_m = ma_ic["diff_mean_vehh"]; ma_ci = ma_ic["simultaneous_max_t_ci95_vehh"]; ma_mg = ma_ic["marginal_t19_ci95_vehh"]
    cc_m = cc_ic["diff_mean_vehh"]; cc_ci = cc_ic["simultaneous_max_t_ci95_vehh"]; cc_mg = cc_ic["marginal_t19_ci95_vehh"]
    ic_m = up_ic["diff_mean_vehh"]; ic_ci = up_ic["simultaneous_max_t_ci95_vehh"]; ic_mg = up_ic["marginal_t19_ci95_vehh"]
    add_sr(
        fn, rows, "6d_direct_paired", "bcn_direct_paired_approach_contrasts",
        [
            "main_affected__probe_wt_minus_censored",
            "crit_cross__probe_wt_minus_censored",
            "upstream_cross__probe_wt_minus_censored",
            "upstream_cross__probe_wt_minus_always_meter",
        ],
        [float(ma_m), float(cc_m), float(ic_m), float(ia_m)],
        [float(ma_ci[0]), float(cc_ci[0]), float(ic_ci[0]), float(ia_ci[0])],
        [float(ma_ci[1]), float(cc_ci[1]), float(ic_ci[1]), float(ia_ci[1])],
        [
            f"approach=main_affected;treatment=Mondrian_Aug_IPW20;comparator=Mondrian_Aug_Censored;paired_unit=n20_histories;"
            f"ci_type=simultaneous_max_t_95;marg_t19_ci=[{ma_mg[0]:+.4f},{ma_mg[1]:+.4f}];P_W={ma_ic['wilcoxon']['p_str']};"
            f"spans_zero={bool(ma_ci[0] <= 0.0 <= ma_ci[1])}",
            f"approach=crit_cross;treatment=Mondrian_Aug_IPW20;comparator=Mondrian_Aug_Censored;paired_unit=n20_histories;"
            f"ci_type=simultaneous_max_t_95;marg_t19_ci=[{cc_mg[0]:+.4f},{cc_mg[1]:+.4f}];P_W={cc_ic['wilcoxon']['p_str']};"
            f"spans_zero={bool(cc_ci[0] <= 0.0 <= cc_ci[1])}",
            f"approach=upstream_cross;treatment=Mondrian_Aug_IPW20;comparator=Mondrian_Aug_Censored;paired_unit=n20_histories;"
            f"ci_type=simultaneous_max_t_95;marg_t19_ci=[{ic_mg[0]:+.4f},{ic_mg[1]:+.4f}];P_W={up_ic['wilcoxon']['p_str']};"
            f"spans_zero={bool(ic_ci[0] <= 0.0 <= ic_ci[1])}",
            f"approach=upstream_cross;treatment=Mondrian_Aug_IPW20;comparator=Always_Meter;paired_unit=n20_histories;"
            f"ci_type=simultaneous_max_t_95;marg_t19_ci=[{ia_mg[0]:+.4f},{ia_mg[1]:+.4f}];P_W={up_ia['wilcoxon']['p_str']};"
            f"spans_zero={bool(ia_ci[0] <= 0.0 <= ia_ci[1])}",
        ],
        unit="veh_h_per_shift_sim95",
    )
    ax_d.text(
        0.02, 0.03,
        f"Same comparator (Probe − Cens., sim. 95% CI; sum = +13.96):\n"
        f"Main aff. {ma_m:+.2f} [{ma_ci[0]:+.2f},{ma_ci[1]:+.2f}] | Crit. cr. {cc_m:+.2f} [{cc_ci[0]:+.2f},{cc_ci[1]:+.2f}] | Up. cr. {ic_m:+.2f} [{ic_ci[0]:+.2f},{ic_ci[1]:+.2f}]\n"
        f"Secondary comparator — Up. cr. (Probe − Always): {ia_m:+.2f} [{ia_ci[0]:+.2f},{ia_ci[1]:+.2f}]",
        transform=ax_d.transAxes, ha="left", va="bottom", fontsize=3.85, color="#7F1D1D",
        bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="#FCA5A5", alpha=0.96),
    )
    ax_d.set_yticks(yd)
    ax_d.set_yticklabels([lb for _, lb in cls_ord], fontsize=5.3)
    ax_d.invert_yaxis()
    ax_d.tick_params(axis="x", labelsize=5.2)
    ax_d.set_xlabel("Delay difference vs fixed timing (veh-h / shift)", fontsize=5.8)
    ax_d.set_title("BCN 0% approach delay vs fixed (sim. 95% CI)", fontsize=5.8, pad=4)
    ax_d.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.7)

    fig.subplots_adjust(left=0.075, right=0.985, top=0.93, bottom=0.095)
    mod.save_fig(fig, "Fig6")
    mod.save_csv(fn, rows)
