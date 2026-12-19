#!/usr/bin/env python3
"""Publication-grade, print-legible Fig. 5 and Fig. 6 builders for Nature Cities v24.0.

v24.0 upgrades (Astra v23 §§06, 08, 17, 19–21):
  - Fig. 5b: Visually separates probed-alert (`37/44`, `7/33`, `8/26`) and all-singleton-alert
    (`176/208`, `32/174`, `43/156`) pre-actuation denominators into paired side-by-side bars
    (eliminating single-bar denominator conflation), plus annotates & exports Path C exact
    per-probe cost attribution (BCN 37 pre-70s: `+7.37` = 64.8% vs 7 unresolved: `+4.00`,
    2.87x/probe; SLC 20% 8 pre-70s: `0.000` veh-h guard saturation).
  - Fig. 6: Native double-column print width (6.93 in) with EVERY non-subscript text span
    >= 6.25 pt (guaranteeing >= 6.10 pt embedded PDF font size) and 0 PyMuPDF bbox overlaps:
      * Panel 6a (top-left): Headline full-policy shift contrasts across BCN 0% and SLC 0%/20%,
        comparing unconditional `Aug. IPW20 − Censored` (`+13.96 [+6.42, +21.49]`) directly
        against closed-loop `Cond. gated IPW20` (`− Censored` and `− Aug. IPW20`) and
        `Pre-act. sensing` (`− Censored`).
      * Panel 6b (top-right): Top = BCN 0% single-probe time x approach breakdown (`+11.37`)
        with Path B exact later-departure cohort (`+7.00 = +4.08 art. + +1.60 crit. + +1.33 up.`)
        hatched directly inside post-window bars + Path A offset-drift callout (`43/44` probes,
        median 19 s); Bottom = shift-clock 60-s cumulative delta J(h).
      * Panel 6c (bottom-left): Full-policy shift delay changes vs fixed timing (`n = 20`)
        including `Pre-act. sens.` and `Cond. gated IPW20`.
      * Panel 6d (bottom-right): BCN 0% full-policy paired approach contrasts around zero
        (`Aug. IPW20 − Censored`, `Aug. IPW20 − Always`, and `Cond. gated − Aug. IPW20`).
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
    ax.text(3.38, 0.30, "≤25 m seed zone", ha="center", va="center", fontsize=5.0, color="#1D4ED8")
    ax.add_patch(FancyBboxPatch((3.92, 1.18), 0.54, 0.56, boxstyle="round,pad=0.04", fc="#0F766E", ec="#0F172A", lw=0.6))
    ax.text(4.19, 1.46, "$v_0$", ha="center", va="center", fontsize=5.0, color="white", fontweight="bold")
    ax.add_patch(FancyBboxPatch((1.76, 1.18), 0.54, 0.56, boxstyle="round,pad=0.04", fc="#CBD5E1", ec="#C0392B", lw=0.8, ls="--"))
    ax.text(2.03, 1.46, "$v_1$", ha="center", va="center", fontsize=5.0, color="#7F1D1D", fontweight="bold")
    ax.annotate("", xy=(3.90, 1.38), xytext=(2.32, 1.38), arrowprops=dict(arrowstyle="<->", color="#C0392B", lw=0.9))
    ax.text(3.11, 2.02, "18 m > 15 m\n(cuts chain)", ha="center", va="center", fontsize=4.8, color="#C0392B", fontweight="bold")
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
    ax.text(7.62, 0.87, "×", ha="center", va="center", fontsize=7.5, color="#C0392B", fontweight="bold")
    ax.text(8.82, 0.83, "Dead-end L0\n(excluded)", ha="center", va="center", fontsize=4.8, color="#C0392B", fontweight="bold")
    ax.text(7.52, 2.98, "Paris through lanes", ha="center", va="center", fontsize=5.3, fontweight="bold", color="#1B3B6F")
    ax.text(7.52, 0.22, "Upstream 3L  →  Downstream 2L", ha="center", va="center", fontsize=4.8, color="#475569")


def build_fig5(mod: Any) -> None:
    """Fig. 5: Queue-chain endpoints, separated probe/alert pre-actuation observability & 3-world coverage."""
    fn = "Source_Data_Fig5.csv"
    c1a = mod.load_json(mod.EV12 / "v12_c1a_connected_endpoint_bundles.json")
    b1_12 = mod.load_json(mod.EV12 / "v12_b1_existing_live_and_paired_audit.json")
    hm13 = mod.load_json(mod.EV13 / "v13_c1_homogeneous_all_event_targets.json")
    vb14 = mod.load_json(mod.EV14 / "v14_b_zero_sumo_audit.json")
    c2_15 = mod.load_json(mod.EV15 / "v15_c2_through_and_internal_lane_audit.json")
    v23_aud = mod.load_json(mod.EV23 / "v23_deterministic_audit.json")
    v24_aud = mod.load_json(mod.EV24 / "v24_zero_sim_and_udot_audit.json")

    fig = plt.figure(figsize=(7.35, 4.85))
    gs = GridSpec(1, 3, figure=fig, width_ratios=[1.16, 1.06, 1.30], wspace=0.29)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # ------------------------------------------------------------------
    # 5a: Lane schematic + Stage-1 1-s primary vs 5-s sensitivity (n=600)
    # ------------------------------------------------------------------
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

    ax.set_xticks(x5)
    ax.set_xticklabels([lb for _, lb in ct_list], fontsize=5.15)
    ax.tick_params(axis="y", labelsize=5.2)
    ax.set_ylim(0, 134)
    ax.set_ylabel("Baseline episodes (%)", fontsize=5.8)
    ax.set_title("1-s primary vs 5-s sensitivity/fallback (n = 600)", fontsize=5.45, pad=4)
    ax.legend(loc="upper left", ncol=1, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.65, handlelength=1.1)

    add_sr(fn, rows, "5a", "local_contact_25m", [c for c, _ in ct_list], loc_p, unit="percent")
    add_sr(fn, rows, "5a", "primary_ext_pooled_25m", [c for c, _ in ct_list], chn_p,
           auxs=[f"rho_pool={c1a['cities'][c]['spearman_conn_tail_vs_crit_rho'][0]:.4f};pre70_1s={pre70_s1[c]}/200" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a", "strict_through_lane_ext_25m", [c for c, _ in ct_list], lan_p,
           auxs=[f"tracks={len(c2_15['cities'][c]['track_meta']['through_tracks'])};dead_chg={c2_15['cities'][c]['diffs_summary']['v14_with_dead_vs_v15_through_only_changed']}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a", "phys_internal_link_pool_25m", [c for c, _ in ct_list], phy_p,
           auxs=[f"phys_through={c2_15['cities'][c]['counts_of_200']['y_v15_phys_int_through_25m']}/200;L_phys={c2_15['cities'][c]['track_meta']['L_phys_m']}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "5a_preact_61_70s", "preact_61_70s_1s_count", [c for c, _ in ct_list],
           [pre70_s1[c] for c, _ in ct_list],
           auxs=[f"of_200;preact_5s={pre70_s5[c]}/200;min_thit_s={pa1_s1[f'{c}__b0']['all_200']['min_thit_minus_t0_s']:.0f}" for c, _ in ct_list],
           unit="episodes_of_200")
    add_sr(fn, rows, "5a_preact_61_70s", "preact_61_70s_5s_count", [c for c, _ in ct_list],
           [pre70_s5[c] for c, _ in ct_list],
           auxs=[f"of_200;preact_1s={pre70_s1[c]}/200" for c, _ in ct_list],
           unit="episodes_of_200")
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

    # ------------------------------------------------------------------
    # 5b: Top = SEPARATED probe vs singleton-alert pre-actuation shares + Path C cost note (Astra §17!)
    #     Bottom = Order-dependent negative-coverage step-down (SLC 0% & 20%)
    # ------------------------------------------------------------------
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1], height_ratios=[0.96, 1.00], hspace=0.48)
    ax_p = fig.add_subplot(sub_b[0])
    mod.panel_tag(ax_p, "b", dx=-0.22, dy=1.15)
    s2_tbl = v23_aud["stage2_singleton_alert_pre_act_table"]
    pc_all = v24_aud["path_c_per_probe_join"]
    s2_ord = [
        ("bcn1875_b0", "BCN 0%"),
        ("slc_b0", "SLC 0%"),
        ("slc_b20", "SLC 20%"),
    ]
    xp2 = np.arange(len(s2_ord))
    w_p2 = 0.34
    prb_hit_pct = [100.0 * s2_tbl[k]["aug_ipw20_probed_pre_act"] / s2_tbl[k]["aug_ipw20_probed_total"] for k, _ in s2_ord]
    alt_hit_pct = [float(s2_tbl[k]["aug_ipw20_singleton_alerts_pre_act_pct"]) for k, _ in s2_ord]

    ax_p.bar(xp2 - w_p2 / 2, prb_hit_pct, width=w_p2 * 0.90, color=mod.C_CORAL, alpha=0.92, label="Probed alerts ≤70 s")
    ax_p.bar(xp2 + w_p2 / 2, alt_hit_pct, width=w_p2 * 0.90, color=mod.C_NAVY, alpha=0.88, label="All {1} alerts ≤70 s")
    for i, (sk, _) in enumerate(s2_ord):
        d = s2_tbl[sk]
        ax_p.text(i - w_p2 / 2, prb_hit_pct[i] + 2.5, f"{d['aug_ipw20_probed_pre_act']}/{d['aug_ipw20_probed_total']}",
                  ha="center", va="bottom", fontsize=4.35, fontweight="bold", color=mod.C_CORAL)
        ax_p.text(i + w_p2 / 2, alt_hit_pct[i] + 2.5, f"{d['aug_ipw20_singleton_alerts_pre_act']}/{d['aug_ipw20_singleton_alerts_total']}",
                  ha="center", va="bottom", fontsize=4.20, fontweight="bold", color=mod.C_NAVY)
    bcn_pc = pc_all["bcn1875_b0"]
    ax_p.text(
        0.98, 0.97,
        f"BCN per-probe: 37 pre-70s = +{bcn_pc['shift_avg_20hist_stats']['pre70_full']['mean']:.2f} (64.8%)\n"
        f"7 unres. = +{bcn_pc['shift_avg_20hist_stats']['unresolved_full']['mean']:.2f} (2.87×/prb.) | SLC20: 0.00",
        transform=ax_p.transAxes, ha="right", va="top", fontsize=3.85, color="#0F172A",
        bbox=dict(boxstyle="round,pad=0.12", fc="#FFF7ED", ec=mod.C_AMBER, lw=0.55, alpha=0.95),
    )
    ax_p.set_xticks(xp2)
    ax_p.set_xticklabels([lb for _, lb in s2_ord], fontsize=5.1)
    ax_p.tick_params(axis="y", labelsize=5.1)
    ax_p.set_ylim(0, 158)
    ax_p.set_yticks([0, 50, 100])
    ax_p.set_ylabel("Pre-70 s hit (%)", fontsize=5.6)
    ax_p.set_title("Pre-actuation share (separated denom.)", fontsize=5.55, pad=3)
    ax_p.legend(loc="upper right", bbox_to_anchor=(0.99, 0.73), ncol=1, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.05, handlelength=0.85)

    add_sr(fn, rows, "5b_stage2_preact_probes", "probed_pre_act_61_70s_pct",
           [k for k, _ in s2_ord], prb_hit_pct,
           auxs=[f"hit={s2_tbl[k]['aug_ipw20_probed_pre_act']}/{s2_tbl[k]['aug_ipw20_probed_total']};unresolved={pc_all[k]['n_unresolved_at_70']}" for k, _ in s2_ord],
           unit="percent")
    add_sr(fn, rows, "5b_stage2_preact_alerts", "singleton_alerts_pre_act_61_70s_pct",
           [k for k, _ in s2_ord], alt_hit_pct,
           auxs=[f"hit={s2_tbl[k]['aug_ipw20_singleton_alerts_pre_act']}/{s2_tbl[k]['aug_ipw20_singleton_alerts_total']};acted_hit={s2_tbl[k]['aug_ipw20_acted_pre_act']}/{s2_tbl[k]['aug_ipw20_acted_total']}" for k, _ in s2_ord],
           unit="percent")
    for sub_k, s_nm in (("pre70_full", "pre70_shift_vehh"), ("unresolved_full", "unresolved_shift_vehh")):
        add_sr(
            fn, rows, "5b_preact_cost_split", s_nm,
            [k for k, _ in s2_ord],
            [float(pc_all[k]["shift_avg_20hist_stats"][sub_k]["mean"]) for k, _ in s2_ord],
            [float(pc_all[k]["shift_avg_20hist_stats"][sub_k]["ci95_t"][0]) for k, _ in s2_ord],
            [float(pc_all[k]["shift_avg_20hist_stats"][sub_k]["ci95_t"][1]) for k, _ in s2_ord],
            [
                f"n={pc_all[k]['n_pre70_hit' if sub_k=='pre70_full' else 'n_unresolved_at_70']};"
                f"per_probe={pc_all[k]['per_probe_mean_vehh']['pre70' if sub_k=='pre70_full' else 'unresolved']:+.3f};"
                f"P_W={pc_all[k]['shift_avg_20hist_stats'][sub_k]['wilcoxon_p_unrounded']:.4g}"
                for k, _ in s2_ord
            ],
            unit="veh_h_per_shift",
        )

    ax_s = fig.add_subplot(sub_b[1])
    mod.panel_tag(ax_s, "c", dx=-0.22, dy=1.15)
    step_labels = ["Unseeded\nhybrid", "Common-pref.\nhybrid", "Fixed $\\pi_0$\ntarget"]
    xs = np.arange(3)
    cov_sd = vb14["coverage_shift_stepdown"]
    for sk, col, mk, lbl, dy_txt in (
        ("slc_b0", mod.C_NAVY, "o", "SLC 0% (probe-wt.)", -2.6),
        ("slc_b20", mod.C_TEAL, "s", "SLC 20% (probe-wt.)", +1.8),
    ):
        ad = cov_sd[sk]["arms"]["Mondrian_Aug_IPW20"]
        stages = [
            ad["legacy_v12_unseeded_hybrid"],
            ad["common_prefix_hybrid"],
            ad["homogeneous_pi0"],
        ]
        vals = [100.0 * st_d["neg_cov_num"] / st_d["neg_cov_den"] for st_d in stages]
        fracs = [f"{st_d['neg_cov_num']}/{st_d['neg_cov_den']}" for st_d in stages]
        ax_s.plot(xs, vals, color=col, lw=1.65, marker=mk, ms=4.5, label=lbl, zorder=4)
        for xi, (yv, fr) in enumerate(zip(vals, fracs)):
            va_k = "bottom" if dy_txt > 0 else "top"
            ax_s.text(xi, yv + dy_txt, f"{yv:.1f}%", ha="center", va=va_k, fontsize=4.65, color=col, fontweight="bold")
        add_sr(fn, rows, "5c_stepdown", f"{sk}_stepdown", ["unseeded_hybrid", "common_prefix_hybrid", "homogeneous_pi0"], vals,
               auxs=[f"frac={fr}" for fr in fracs], unit="percent")

    ax_s.axvline(0.5, color="#CBD5E1", lw=0.6, ls=":")
    ax_s.axvline(1.5, color="#CBD5E1", lw=0.6, ls=":")
    ax_s.set_xticks(xs)
    ax_s.set_xticklabels(step_labels, fontsize=4.85)
    ax_s.tick_params(axis="y", labelsize=5.1)
    ax_s.set_xlim(-0.35, 2.35)
    ax_s.set_ylim(59.0, 84.5)
    ax_s.set_ylabel("Neg. cov. (%)", fontsize=5.6)
    ax_s.set_title("Order-dependent step-down (SLC)", fontsize=5.65, pad=3)
    ax_s.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.45)

    # ------------------------------------------------------------------
    # 5d: Pure single-target counterfactual worlds (n=20) + Dev. Paris*
    # ------------------------------------------------------------------
    sub_c = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[2], width_ratios=[2.50, 0.96], wspace=0.11)
    ax_c1 = fig.add_subplot(sub_c[0])
    ax_c2 = fig.add_subplot(sub_c[1], sharey=ax_c1)
    mod.panel_tag(ax_c1, "d", dx=-0.16, dy=1.04)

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
        ax_c1.text(i, top_y + 1.8, f"{gap:+.1f}", ha="center", va="bottom", fontsize=4.75, color=mod.C_SLATE, fontweight="bold")
    ax_c1.text(1.0, 81.8, "SLC 0% bypass", ha="center", fontsize=5.15, color=mod.C_SLATE, fontweight="bold")
    ax_c1.text(4.0, 81.8, "SLC 20% bypass", ha="center", fontsize=5.15, color=mod.C_SLATE, fontweight="bold")
    ax_c1.text(
        0.50, 0.04, "BCN 0%: 100% neg. cov. ($n_0 = 3$–$6/320$)",
        transform=ax_c1.transAxes, ha="center", fontsize=4.75, color=mod.C_SLATE,
        bbox=dict(boxstyle="round,pad=0.16", fc="white", ec=mod.C_LGRAY, alpha=0.95),
    )
    ax_c1.set_xticks(xb)
    ax_c1.set_xticklabels(hom_lbls, fontsize=4.95)
    ax_c1.tick_params(axis="y", labelsize=5.2)
    ax_c1.set_ylim(0, 118)
    ax_c1.set_ylabel("Class-0 negative coverage (%)", fontsize=5.8)
    ax_c1.set_title("Single-target counterfactual worlds (n = 20)", fontsize=5.75, pad=4)
    ax_c1.legend(loc="upper center", bbox_to_anchor=(0.5, 0.995), ncol=3, frameon=True,
                 facecolor="white", framealpha=0.94, edgecolor="none", fontsize=4.75, handlelength=0.95, columnspacing=0.55)
    add_sr(fn, rows, "5d_hom", "neg_cov_external_Y0bar", hom_keys, v_base, unit="percent")
    add_sr(fn, rows, "5d_hom", "neg_cov_fixed_pi0", hom_keys, v_pi0, auxs=aux_pi0, unit="percent")
    add_sr(fn, rows, "5d_hom", "neg_cov_continuation_pi_gt_i", hom_keys, v_cont, unit="percent")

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
        ax_c2.text(xi, pv + 2.2 if pv < 80 else pv + 6.5, f"{pv:.0f}%", ha="center", va="bottom", fontsize=4.85, color=mod.C_SLATE, fontweight="bold")
    ax_c2.set_xticks(xp)
    ax_c2.set_xticklabels(["Unm.\nreal.", "IPW\nreal.", "Ext.\nbase"], fontsize=4.75)
    plt.setp(ax_c2.get_yticklabels(), visible=False)
    ax_c2.tick_params(axis="y", length=0)
    ax_c2.set_title("Dev. Paris*\n(n = 6)", fontsize=5.35, pad=4, color=mod.C_SLATE)
    add_sr(fn, rows, "5d_dev_paris", "paris_ipw15_neg_cov",
           ["unmetered_realized", "ipw_realized", "external_baseline"], par_vals, unit="percent")

    fig.subplots_adjust(left=0.068, right=0.985, top=0.90, bottom=0.12)
    mod.save_fig(fig, "Fig5")
    mod.save_csv(fn, rows)


def build_fig6(mod: Any) -> None:
    """Fig. 6 (v24.0): Native 6.93-in print width, ALL non-subscript text >= 6.25 pt (embedded PDF >= 6.10 pt)."""
    fn = "Source_Data_Fig6.csv"
    c1b = mod.load_json(mod.EV12 / "v12_c1b_decisive_causal_bifurcation.json")
    b13 = mod.load_json(mod.EV13 / "v13_b_existing_c1_and_stats_audit.json")
    vb14 = mod.load_json(mod.EV14 / "v14_b_zero_sumo_audit.json")
    c1_14 = mod.load_json(mod.EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    vb15 = mod.load_json(mod.EV15 / "v15_b_surgical_audit.json")
    v23_aud = mod.load_json(mod.EV23 / "v23_deterministic_audit.json")
    v24_aud = mod.load_json(mod.EV24 / "v24_zero_sim_and_udot_audit.json")
    v24_1 = mod.load_json(mod.EV24 / "v24_1_bcn_path_ab_summary.json")
    v24_2 = mod.load_json(mod.EV24 / "v24_2_cond_probing_summary.json")

    fig = plt.figure(figsize=(6.93, 7.05))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.24, 1.00], width_ratios=[1.05, 1.22], wspace=0.29, hspace=0.42)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    d_bcn = c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    bcn_v23 = v23_aud["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20"]
    h20_rows = bcn_v23["per_history_20"]

    # ------------------------------------------------------------------
    # 6a (TOP-LEFT): Full-policy contrasts: Uncond. Probe vs Closed-Loop Cond. Gated Probing
    # ------------------------------------------------------------------
    sub_a = GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, 0], width_ratios=[1.34, 1.02], wspace=0.36)
    ax_a1 = fig.add_subplot(sub_a[0])
    ax_a2 = fig.add_subplot(sub_a[1])
    mod.panel_tag(ax_a1, "a", dx=-0.36, dy=1.08)

    b2 = v24_2["strata"]["bcn1875_b0"]["paired_contrasts_20hist"]
    dg_bcn = v24_2["strata"]["bcn1875_b0"]["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
    bcn_bars = [
        ("Aug_IPW20_minus_Censored_ref", "IPW\n−Cen.", mod.C_CORAL),
        ("Cond_Gated_minus_Censored", "Gated\n−Cen.", mod.C_TEAL),
        ("Cond_Gated_minus_Aug_IPW20", "Gated\n−IPW", mod.C_NAVY),
        ("Censored_PreAct_Obs_minus_Censored", "Sens.\n−Cen.", mod.C_PURPLE),
    ]
    xb1 = np.arange(len(bcn_bars))
    ax_a1.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    for i, (ck, clb, col) in enumerate(bcn_bars):
        st_d = b2[ck]["total"]
        mv = float(st_d["mean"])
        lo, hi = [float(z) for z in st_d["ci95_t"]]
        ax_a1.bar([i], [mv], width=0.58, color=col, alpha=0.90,
                  yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.85, capsize=2.0, ecolor="#0F172A"))
        yt = hi + 1.1 if mv >= 0 else lo - 1.1
        ax_a1.text(i, yt, f"{mv:+.1f}", ha="center", va="bottom" if mv >= 0 else "top", fontsize=6.25, fontweight="bold", color=col)
    ax_a1.text(
        0.50, 0.97,
        f"Gated: {dg_bcn['n_realized_probes']} prb., {dg_bcn['n_cancelled_preact_probes']} canc.",
        transform=ax_a1.transAxes, ha="center", va="top", fontsize=6.25, color=mod.C_SLATE,
        bbox=dict(boxstyle="round,pad=0.14", fc="white", ec=mod.C_LGRAY, alpha=0.95),
    )
    ax_a1.set_xticks(xb1)
    ax_a1.set_xticklabels([lb for _, lb, _ in bcn_bars], fontsize=6.25)
    ax_a1.tick_params(axis="y", labelsize=6.25)
    ax_a1.set_xlim(-0.72, 3.68)
    ylo_b = min(float(b2[k]["total"]["ci95_t"][0]) for k, _, _ in bcn_bars)
    yhi_b = max(float(b2[k]["total"]["ci95_t"][1]) for k, _, _ in bcn_bars)
    ax_a1.set_ylim(min(-18.0, ylo_b - 6.5), max(31.0, yhi_b + 10.5))
    ax_a1.set_ylabel("Full-policy Δ delay\n(veh-h/shift)", fontsize=6.5)
    ax_a1.set_title("BCN 0% (closed loop)", fontsize=6.6, pad=4)

    slc_st = ["slc_b0", "slc_b20"]
    xb2 = np.arange(len(slc_st))
    bwb = 0.25
    slc_bars = [
        ("Aug_IPW20_minus_Censored_ref", "IPW20−Cens.", mod.C_CORAL),
        ("Cond_Gated_minus_Censored", "Gated−Cens.", mod.C_TEAL),
        ("Cond_Gated_minus_Aug_IPW20", "Gated−IPW20", mod.C_NAVY),
    ]
    ax_a2.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    ymin_s, ymax_s = -190.0, 190.0
    for ci_idx, (ck, clb, col) in enumerate(slc_bars):
        off = (ci_idx - 1.0) * bwb
        vs, los, his = [], [], []
        for st in slc_st:
            sd_k = v24_2["strata"][st]["paired_contrasts_20hist"][ck]["total"]
            mv = float(sd_k["mean"]); lo, hi = [float(z) for z in sd_k["ci95_t"]]
            vs.append(mv); los.append(lo); his.append(hi)
            ymin_s = min(ymin_s, lo - 30.0); ymax_s = max(ymax_s, hi + 35.0)
        ax_a2.bar(xb2 + off, vs, width=bwb * 0.88, color=col, alpha=0.90, label=clb,
                  yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]],
                  error_kw=dict(lw=0.75, capsize=1.6, ecolor="#0F172A"))
    for i, st in enumerate(slc_st):
        dg_s = v24_2["strata"][st]["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        ax_a2.text(i, max(ymax_s + 40.0, 247.0), f"{dg_s['n_realized_probes']}p/{dg_s['n_cancelled_preact_probes']}c",
                   ha="center", va="top", fontsize=6.25, color=mod.C_SLATE, fontweight="bold")
    ax_a2.set_xticks(xb2)
    ax_a2.set_xticklabels(["SLC 0%", "SLC 20%"], fontsize=6.25)
    ax_a2.tick_params(axis="y", labelsize=6.25)
    ytop_s = max(ymax_s + 48.0, 255.0)
    ax_a2.set_ylim(ymin_s, ytop_s)
    ax_a2.set_title("SLC (imprecise)", fontsize=6.6, pad=4)
    ax_a2.legend(loc="upper right", bbox_to_anchor=(0.99, 0.86), ncol=1, frameon=True, facecolor="white", framealpha=0.95, edgecolor=mod.C_LGRAY,
                 fontsize=6.25, handlelength=0.80, handletextpad=0.3, borderpad=0.22, labelspacing=0.20)

    # Export full Shapley + V24-2 closed-loop contrasts into Source Data Fig 6
    for ck in ("total_diff", "shapley_probe", "shapley_adapt", "interaction_pe"):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
            ds = c1_14["strata"][st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
            cm_k = ds["components_vehh_per_shift"][ck]
            sx.append(st); sy.append(float(cm_k["mean"]))
            slo.append(float(cm_k["t_ci95"][0])); shi.append(float(cm_k["t_ci95"][1]))
            saux.append(f"P={ds['n_P_slots']};E={ds['n_E_slots']};p={cm_k['wilcoxon_p']:.4g};nz={cm_k['n_nonzero']}")
        add_sr(fn, rows, "6a_full_policy", ck, sx, sy, slo, shi, saux, unit="veh_h_per_shift")
    ipw_prb_map = {"bcn1875_b0": 44, "slc_b0": 33, "slc_b20": 26}
    for ck_2 in ("Aug_IPW20_minus_Censored_ref", "Cond_Gated_minus_Censored", "Cond_Gated_minus_Aug_IPW20", "Censored_PreAct_Obs_minus_Censored"):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
            sd2 = v24_2["strata"][st]["paired_contrasts_20hist"][ck_2]["total"]
            dg2 = v24_2["strata"][st]["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
            if ck_2 == "Aug_IPW20_minus_Censored_ref":
                pr_cnt, can_cnt = ipw_prb_map[st], 0
            elif ck_2 == "Censored_PreAct_Obs_minus_Censored":
                pr_cnt, can_cnt = 0, 0
            else:
                pr_cnt, can_cnt = dg2["n_realized_probes"], dg2["n_cancelled_preact_probes"]
            sx.append(st); sy.append(float(sd2["mean"]))
            slo.append(float(sd2["ci95_t"][0])); shi.append(float(sd2["ci95_t"][1]))
            saux.append(f"probes={pr_cnt};cancelled={can_cnt};P_W={sd2['wilcoxon_p']:.4g};nz={sd2['wilcoxon_n_nonzero']}")
        add_sr(fn, rows, "6a_cond_probing", ck_2, sx, sy, slo, shi, saux, unit="veh_h_per_shift")
    add_sr(
        fn, rows, "6a_hist20_paired", "bcn_probe_wt_minus_censored_hist20",
        [f"h{int(r['traj_id']):02d}" for r in h20_rows],
        [float(r["total_diff"]) for r in h20_rows],
        auxs=["treatment=Mondrian_Aug_IPW20;comparator=Mondrian_Aug_Censored;exact_6dec_archive;t19_95_mean_ci"] * len(h20_rows),
        unit="veh_h_per_shift",
    )

    # ------------------------------------------------------------------
    # 6b (TOP-RIGHT): TOP = BCN 0% single-probe time x approach + Path B later-dep hatch + Path A offset note
    #                 BOTTOM = Shift-clock cumulative delta J(h)
    # ------------------------------------------------------------------
    sub_b = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.18, 0.96], hspace=0.46)
    ax_b1 = fig.add_subplot(sub_b[0])
    ax_b2 = fig.add_subplot(sub_b[1])
    mod.panel_tag(ax_b1, "b", dx=-0.16, dy=1.14)

    sp_cls_ord = [
        ("main_affected", "Affected\narterial"),
        ("crit_cross", "Critical\ncross"),
        ("upstream_cross", "Up.\ncross"),
        ("downstream_cross", "Down.\ncross"),
    ]
    sp_in_d = d_bcn["single_probe_by_class_in"]
    sp_po_d = d_bcn["single_probe_by_class_post"]
    pb_po = v24_1["path_b_cross_table_post_window_4x3"]
    pa_v1 = v24_1["path_a_signal_phase_offset_audit"]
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
    # Path B hatched overlay showing exact later-departing cohort share inside post-window bars!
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
        0.99, 0.97,
        f"Later dep.: +4.08 / +1.60 / +1.33\nOffset drift: {pa_v1['n_probes_nonzero_post_cutoff_drift']}/44 (med {pa_v1['nonzero_drift_shift_s_summary']['median']:.0f} s)",
        transform=ax_b1.transAxes, ha="right", va="top", fontsize=6.25, color="#1E293B",
        bbox=dict(boxstyle="round,pad=0.14", fc="#FFF7ED", ec=mod.C_AMBER, lw=0.6, alpha=0.95),
    )

    ax_b1.set_xticks(xb_c)
    ax_b1.set_xticklabels([lb for _, lb in sp_cls_ord], fontsize=6.25)
    ax_b1.tick_params(axis="y", labelsize=6.25)
    ax_b1.set_ylim(-2.5, 20.5)
    ax_b1.set_ylabel("Single-probe Δ\n(veh-h/shift)", fontsize=6.5)
    ax_b1.set_title("BCN 0% time × approach × cohort ($+11.4$)", fontsize=6.45, pad=4)
    ax_b1.legend(loc="upper left", ncol=1, frameon=True, facecolor="white", framealpha=0.94, edgecolor="none", fontsize=6.25, handlelength=0.85, labelspacing=0.22)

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
            [f"P_W={pb_po[k][coh_k]['wilcoxon_p']:.4g}" for k, _ in sp_cls_ord],
            unit="veh_h_per_shift",
        )
    add_sr(
        fn, rows, "6b_signal_offset", "bcn_signal_offset_drift_counts",
        ["nonzero_drift_probes", "zero_drift_probes", "local_tls_drift", "meter_tls_drift", "rel_offset_drift", "median_shift_s"],
        [
            int(pa_v1["n_probes_nonzero_post_cutoff_drift"]),
            int(pa_v1["n_probes_zero_post_cutoff_drift"]),
            int(pa_v1["n_probes_local_tls_drift"]),
            int(pa_v1["n_probes_meter_tls_drift"]),
            int(pa_v1["n_probes_rel_local_minus_meter_offset_drift"]),
            float(pa_v1["nonzero_drift_shift_s_summary"]["median"]),
        ],
        auxs=["of_44;post_mean=+9.8592", "of_44;post_mean=0.0000", "of_44", "of_44", "of_44", "min=1s;max=45s;cycle=90s"],
        unit="probes_or_seconds",
    )

    c_keys_exp = [
        "interaction_I_main_vs_crit", "in_window_crit_minus_main", "post_window_main_minus_crit",
        "main_post_minus_in", "crit_post_minus_in", "slot3_terminal_shift_avg_post",
        "slot3_terminal_shift_avg_post_minus_in", "slot012_nonterminal_shift_avg_post",
        "slot012_nonterminal_shift_avg_post_minus_in",
    ]
    c_xs, c_ys, c_los, c_his, c_aux = [], [], [], [], []
    for ck_e in c_keys_exp:
        cd_e = bcn_v23["paired_20_history_contrasts"][ck_e]
        c_xs.append(ck_e); c_ys.append(float(cd_e["mean"]))
        c_los.append(float(cd_e["ci95_t"][0])); c_his.append(float(cd_e["ci95_t"][1]))
        c_aux.append(f"tier={cd_e['inferential_tier']};t_p={cd_e['t_p_two_sided']:.4g};W_p={cd_e['wilcoxon_p_exact_two_sided']:.4g};pos_neg_zero={cd_e['n_pos']}/{cd_e['n_neg']}/{cd_e['n_zero']}")
    cp_bcn = v23_aud["post_window_departure_cohort_20h"]["bcn1875_b0"]
    c_xs.append("post_window_departure_cohort"); c_ys.append(float(cp_bcn["mean"]))
    c_los.append(float(cp_bcn["ci95_t"][0])); c_his.append(float(cp_bcn["ci95_t"][1]))
    c_aux.append(f"tier=exploratory_post_hoc;t_p={cp_bcn['t_p_two_sided']:.4g};W_p={cp_bcn['wilcoxon_p_exact_two_sided']:.4g}")
    add_sr(fn, rows, "6b_paired_interaction", "bcn_exploratory_20hist_contrasts", c_xs, c_ys, c_los, c_his, c_aux, unit="veh_h_per_shift")

    h_ids = [f"h{int(r['traj_id']):02d}" for r in h20_rows]
    for col_h in ("in_main", "post_main", "in_crit", "post_crit", "interaction_I", "sp_cohort_post"):
        add_sr(fn, rows, "6b_hist20_time_class", f"bcn_hist20_{col_h}", h_ids, [float(r[col_h]) for r in h20_rows], unit="veh_h_per_shift")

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
    ax_b2.plot(h_min, tot_m, color=mod.C_NAVY, lw=1.7, label="Full ($+14.0$)")
    ax_b2.plot(h_min, sp_m, color=mod.C_CORAL, lw=1.35, label="Single ($+11.4$)")
    ax_b2.plot(h_min, mu_m, color=mod.C_PURPLE, lw=1.20, ls="--", label="Multi ($+3.1$)")
    ax_b2.plot(h_min, ad_m, color=mod.C_TEAL, lw=1.10, ls=":", label="Other ($-0.5$)")
    ax_b2.set_xlim(0, 90)
    ax_b2.set_xticks([0, 10, 25, 40, 55, 70, 90])
    ax_b2.set_ylim(-2.5, 25.0)
    ax_b2.tick_params(labelsize=6.25)
    ax_b2.set_xlabel("Shift clock $h$ (min; dotted: 4 blockages ±30 s)", fontsize=6.45)
    ax_b2.set_ylabel("Cumul. $\\Delta J(h)$\n(veh-h/shift)", fontsize=6.45)
    ax_b2.legend(loc="upper left", ncol=2, frameon=True, facecolor="white", framealpha=0.93, edgecolor="none",
                 fontsize=6.25, handlelength=0.90, columnspacing=0.45, handletextpad=0.3)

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
        d_pi = pi_all[st_pi]; dps = d_pi["direct_per_history_stats"]; ci_p = dps["t_ci95"]
        pi_xs.append(f"{st_pi}__post_minus_in_single_probe"); pi_ys.append(float(dps["mean"]))
        pi_los.append(float(ci_p[0])); pi_his.append(float(ci_p[1]))
        pi_auxs.append(f"in={d_pi['in_mean']:+.4f};post={d_pi['post_mean']:+.4f};P_enum={dps['wilcoxon']['exact_sign_flip_p']:.6g}")
    add_sr(fn, rows, "6b_paired_contrast", "exploratory_post_minus_in_single_probe", pi_xs, pi_ys, pi_los, pi_his, pi_auxs, unit="veh_h_per_shift")

    # ------------------------------------------------------------------
    # 6c: Full-policy shift delay changes vs fixed timing (incl. V24-2 Cond. Gated!)
    # ------------------------------------------------------------------
    ax_c = fig.add_subplot(gs[1, 0])
    mod.panel_tag(ax_c, "c", dx=-0.18, dy=1.08)
    nice_st = {"slc_b0": "SLC 0%", "slc_b20": "SLC 20%", "bcn1875_b0": "BCN 0%"}
    elig = list(c1b["strata"].keys())
    arms_6c = [
        ("Always_Meter", "Always", mod.C_GRAY, "v12"),
        ("ExAnte_NetBenefit", "Ex-ante", mod.C_PURPLE, "v12"),
        ("Mondrian_Aug_Censored", "Censored", mod.C_CORAL, "v12"),
        ("Mondrian_Aug_IPW20", "IPW20", mod.C_AMBER, "v12"),
        ("Censored_PreAct_Obs", "Pre-act.", mod.C_BLUE, "v24"),
        ("Cond_PreAct_Gated_IPW20", "Gated", mod.C_TEAL, "v24"),
    ]
    xc = np.arange(len(elig))
    bwc = 0.132
    ax_c.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    for ai, (ak, albl, acol, src) in enumerate(arms_6c):
        off = (ai - 2.5) * bwc
        vs, los, his, aux_c = [], [], [], []
        for st in elig:
            if src == "v12":
                ts = c1b["strata"][st]["arms"][ak]["traj_n20_all"]
                vs.append(float(ts["pct_mean"]))
                los.append(float(ts["pct_t_ci95"][0]))
                his.append(float(ts["pct_t_ci95"][1]))
                aux_c.append(f"diff_vehh={ts['diff_mean']:.2f}")
            else:
                ss2 = v24_2["strata"][st]
                dg2 = ss2["new_arm_diagnostics"][ak]
                vf_k = f"{ak}_minus_Baseline_Fixed"
                vf2 = ss2["vs_baseline_fixed_20hist"][vf_k]
                vs.append(float(vf2["pct_of_base_mean"]))
                los.append(float(vf2["pct_ci95_base_scaled"][0]))
                his.append(float(vf2["pct_ci95_base_scaled"][1]))
                aux_c.append(f"diff_vehh={float(vf2['diff_mean_vehh']):.2f};probes={dg2['n_realized_probes']};cancelled={dg2['n_cancelled_preact_probes']}")
        if src == "v12":
            ax_c.bar(xc + off, vs, width=bwc * 0.90, color=acol, alpha=0.90, label=albl,
                     yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]],
                     error_kw=dict(lw=0.65, capsize=1.2, ecolor="#0F172A"))
        else:
            ax_c.bar(xc + off, vs, width=bwc * 0.90, color=acol, alpha=0.92, hatch="//", edgecolor="white", lw=0.35, label=albl,
                     yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]],
                     error_kw=dict(lw=0.65, capsize=1.2, ecolor="#0F172A"))
        add_sr(fn, rows, "6c", ak, elig, vs, los, his, aux_c, unit="pct_shift_vs_fixed")
    slc20_i = elig.index("slc_b20")
    ax_c.annotate(
        "Always − Ex-ante:\n−180.9 (P=0.004)",
        xy=(slc20_i - 1.5 * bwc, 7.2), xytext=(slc20_i + 0.08, 33.5),
        ha="center", fontsize=6.25, color=mod.C_CORAL, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.14", fc="white", ec=mod.C_LGRAY, alpha=0.95),
        arrowprops=dict(arrowstyle="->", color=mod.C_CORAL, lw=0.70),
    )
    ax_c.set_ylim(-50, 48)
    ax_c.set_xticks(xc)
    ax_c.set_xticklabels([f"{nice_st.get(s, s)}\n(n=20)" for s in elig], fontsize=6.25)
    ax_c.tick_params(axis="y", labelsize=6.25)
    ax_c.set_ylabel("Delay change vs fixed (%)", fontsize=6.6)
    ax_c.set_title("Full-policy shift delay (n=20)", fontsize=6.65, pad=4)
    ax_c.legend(loc="lower right", ncol=2, frameon=True, facecolor="white", framealpha=0.95, edgecolor="none",
                fontsize=6.25, handlelength=0.9, columnspacing=0.45, handletextpad=0.3)

    # ------------------------------------------------------------------
    # 6d: BCN 0% direct paired approach contrasts around zero (incl. Cond. Gated − IPW20!)
    # ------------------------------------------------------------------
    ax_d = fig.add_subplot(gs[1, 1])
    mod.panel_tag(ax_d, "d", dx=-0.20, dy=1.08)
    cls_ord = [
        ("main_affected", "Affected\narterial"),
        ("crit_cross", "Critical\ncross"),
        ("upstream_cross", "Upstream\ncross"),
        ("downstream_cross", "Downstream\ncross"),
    ]
    yd = np.arange(len(cls_ord))
    ax_d.axvline(0, color=mod.C_SLATE, lw=0.85, ls="--")
    ax_d.axhspan(1.56, 2.44, color="#FEF2F2", alpha=0.70, zorder=0)

    s17_bcn = v24_aud["table_s17b_full_class_contrasts"]["bcn1875_b0"]
    ic_all = s17_bcn["IPW20_minus_Censored"]["classes"]
    ia_all = s17_bcn["IPW20_minus_Always"]["classes"]
    cg_ipw = v24_2["strata"]["bcn1875_b0"]["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]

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

    cg_tot = float(cg_ipw["total"]["mean"])
    for pair_key, pdict, lbl_p, col_p, mk_p, dy_p, is_v24 in (
        ("cond_gated_minus_ipw20", cg_ipw["classes"], f"Gated − IPW20 ($\\Sigma={cg_tot:+.1f}$)", mod.C_NAVY, "D", -0.24, True),
        ("probe_wt_minus_censored", ic_all, "IPW20 − Cens. ($\\Sigma=+14.0$)", mod.C_TEAL, "o", 0.00, False),
        ("probe_wt_minus_always_meter", ia_all, "IPW20 − Always ($\\Sigma=+50.8$)", mod.C_CORAL, "s", +0.24, False),
    ):
        sx, sy, slo, shi, saux = [], [], [], [], []
        for yi, (ck, _) in enumerate(cls_ord):
            cd = pdict[ck]
            mv = float(cd["mean"])
            lo, hi = [float(z) for z in cd["sim_ci95_bonf_full"]]
            mg = [float(z) for z in cd["ci95_t"]]
            p_str = cd["wilcoxon_p_sci"]
            ax_d.plot([lo, hi], [yi + dy_p, yi + dy_p], color=col_p, lw=1.75, alpha=0.92, zorder=3)
            ax_d.scatter([mv], [yi + dy_p], s=24, marker=mk_p, color=col_p, edgecolor="white", lw=0.45, zorder=4, label=lbl_p if yi == 0 else None)
            if ck != "downstream_cross":
                if is_v24 and mv < 0:
                    ax_d.text(lo - 0.7, yi + dy_p, f"{mv:+.1f}", ha="right", va="center", fontsize=6.25, color=col_p, fontweight="bold")
                else:
                    ax_d.text(hi + 0.7, yi + dy_p, f"{mv:+.1f}", ha="left", va="center", fontsize=6.25, color=col_p, fontweight="bold")
            sx.append(f"{ck}__{pair_key}"); sy.append(mv); slo.append(lo); shi.append(hi)
            saux.append(f"approach={ck};pair={pair_key};ci_method=bonferroni_4class;marg_t19=[{mg[0]:+.4f},{mg[1]:+.4f}];P_W={p_str}")
        add_sr(fn, rows, "6d_direct_paired", f"bcn_{pair_key}", sx, sy, slo, shi, saux, unit="veh_h_per_shift_sim95_bonf")

    ax_d.set_yticks(yd)
    ax_d.set_yticklabels([lb for _, lb in cls_ord], fontsize=6.25)
    ax_d.invert_yaxis()
    ax_d.set_xlim(-17.5, 42.5)
    ax_d.tick_params(axis="x", labelsize=6.25)
    ax_d.set_xlabel("Full-policy paired diff. (veh-h/shift; sim. 95% CI)", fontsize=6.45)
    ax_d.set_title("BCN 0% approach contrasts ($n=20$)", fontsize=6.65, pad=4)
    ax_d.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.95, edgecolor=mod.C_LGRAY, fontsize=6.25)

    fig.subplots_adjust(left=0.088, right=0.985, top=0.935, bottom=0.085)
    mod.save_fig(fig, "Fig6")
    mod.save_csv(fn, rows)
