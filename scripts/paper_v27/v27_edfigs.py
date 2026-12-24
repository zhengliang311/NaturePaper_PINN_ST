#!/usr/bin/env python3
"""Extended Data Fig. 1 & Extended Data Fig. 2 builders for Nature Cities v27.0.

Zero evidence dropped from v26.5 — all supporting calibration, corridor-envelope,
endpoint-tier and virtual-loop diagnostic panels are cleanly elevated into two
standalone Nature-grade Extended Data figures embedded in SI & exported with
pointwise-verified Source Data CSVs:

  - Extended Data Fig. 1 (`EDFig1`):
      * a: Barcelona 2x2 demand x protocol-bundle factorial (n = 800; 0% bypass slice).
      * b: Barcelona 1,874.9 veh h^-1 closures stratified by blocked lanes (n = 100).
      * c: Single-seed connected-queue gap rule, Paris legal through-lanes & 4-tier
           endpoint taxonomy across three corridors (n = 600; 1-s primary vs 5-s sensitivity).
  - Extended Data Fig. 2 (`EDFig2`):
      * a: Virtual 6-m inductive loop occupancy FPR vs washout FNR on NGSIM + UDOT sub-cycle r.
      * b: California 10-min fixed-clock 6-rung AUROC ladder with sharp 2^M missing-label bounds.
      * c: California Nov 2024 2x2 conformal coverage vs singleton {1} recall (29-missing
           marginal & outer same-completion bounds) + daily delayed Mondrian trace.
      * d: California Nov 2024 singleton {1} PPV frontier against 8.95% prevalence.
"""

from __future__ import annotations

from typing import Any
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
from matplotlib.patches import FancyBboxPatch, Rectangle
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


def _draw_lane_schematic(ax) -> None:
    """Nature-grade vector road schematic: single-seed gap rule & Paris through lanes."""
    ax.set_xlim(0, 10.60); ax.set_ylim(0, 3.45); ax.axis("off")
    ax.plot([4.96, 4.96], [0.15, 3.25], color="#E2E8F0", lw=0.75)

    # Left: Single-seed gap rule
    ax.add_patch(FancyBboxPatch((0.06, 0.84), 4.38, 1.38, boxstyle="round,pad=0.0,rounding_size=0.08", facecolor="#F1F5F9", edgecolor="#94A3B8", lw=0.65))
    ax.add_patch(Rectangle((2.16, 0.86), 2.26, 1.34, facecolor="#DBEAFE", edgecolor="none", alpha=0.58))
    ax.plot([4.42, 4.42], [0.78, 2.28], color="#0F172A", lw=1.7)
    ax.text(4.42, 2.38, "Stop\nline", ha="center", va="bottom", fontsize=4.8, fontweight="bold", color="#0F172A", linespacing=1.1)
    ax.plot([2.16, 4.42], [0.58, 0.58], color="#2563EB", lw=0.75)
    ax.plot([2.16, 2.16], [0.50, 0.68], color="#2563EB", lw=0.75)
    ax.plot([4.42, 4.42], [0.50, 0.68], color="#2563EB", lw=0.75)
    ax.text(3.15, 0.24, "≤25 m seed", ha="center", va="center", fontsize=4.65, fontweight="bold", color="#1D4ED8")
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


def build_edfig1(mod: Any) -> None:
    """Extended Data Fig. 1: Barcelona factorial & lane envelope + connected-queue endpoints."""
    fn = "Source_Data_EDFig1.csv"
    b1 = mod.load_json(mod.EV11 / "v11_b1_identity_and_stats_closure.json")
    c2 = mod.load_json(mod.EV11 / "v11_c2_bcn_single_factor_demand.json")
    c1a = mod.load_json(mod.EV12 / "v12_c1a_connected_endpoint_bundles.json")
    c2_15 = mod.load_json(mod.EV15 / "v15_c2_through_and_internal_lane_audit.json")
    v23_aud = mod.load_json(mod.EV23 / "v23_deterministic_audit.json")

    fig = plt.figure(figsize=(7.35, 5.15), facecolor="white")
    gs = GridSpec(1, 3, figure=fig, width_ratios=[1.14, 1.00, 1.24], wspace=0.31)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # ED1a: Barcelona 2x2 demand x protocol-bundle factorial (n=800)
    ax_a = fig.add_subplot(gs[0])
    mod.panel_tag(ax_a, "a", dx=-0.20, dy=1.08)
    _clean_ax(ax_a, grid_axis="y")
    bcn_cells = [
        ("d1350_P_old_b0", "1,350\nFixed exit", "d1350_FixedExit_b0"),
        ("d1875_P_old_b0", "1,875\nFixed exit", "d1875_FixedExit_b0"),
        ("d1350_P_new_b0", "1,350\nState exit", "d1350_StateExit_b0"),
        ("d1875_P_new_b0", "1,875\nState exit", "d1875_StateExit_b0"),
    ]
    c2_arms = [
        ("NoHold", "No-hold", mod.C_PURPLE),
        ("FixedHold", "Fixed hold", mod.C_TEAL),
        ("SA_WH", "Soft hold", mod.C_NAVY),
        ("Gregoire_Exact", "Grégoire", mod.C_AMBER),
    ]
    xe = np.arange(len(bcn_cells)); bwe = 0.19
    ax_a.axhline(0, color=mod.C_SLATE, lw=0.75, ls="--")
    for ai, (ak, albl, acol) in enumerate(c2_arms):
        off = (ai - 1.5) * bwe
        vs = [float(c2["cells"][ck]["arms"][ak]["pct_mean"]) for ck, _, _ in bcn_cells]
        los = [float(c2["cells"][ck]["arms"][ak]["pct_ci95"][0]) for ck, _, _ in bcn_cells]
        his = [float(c2["cells"][ck]["arms"][ak]["pct_ci95"][1]) for ck, _, _ in bcn_cells]
        ax_a.bar(xe + off, vs, width=bwe * 0.90, color=acol, alpha=0.90, label=albl,
                 yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]],
                 error_kw=dict(lw=0.60, capsize=1.2, ecolor="#0F172A"), zorder=3)
        add_sr(fn, rows, "ED1a", ak.replace("SA_WH", "SoftHold"), [csv_lb for _, _, csv_lb in bcn_cells], vs, los, his,
               [f"cap={c2['cells'][ck]['arms'][ak]['safety_cap_exits']}/20" for ck, _, _ in bcn_cells], unit="pct_vs_fixed")
    ax_a.set_xticks(xe); ax_a.set_xticklabels([lb for _, lb, _ in bcn_cells], fontsize=5.15)
    ax_a.set_ylim(-14, 39.5)
    ax_a.set_ylabel("Delay change (%, 0% bypass)", fontsize=5.8)
    ax_a.set_title("Barcelona demand × bundle (0% bypass, 400 of 800)", fontsize=5.45, pad=4)
    ax_a.legend(loc="upper right", ncol=2, frameon=False, fontsize=4.95)

    # ED1b: Barcelona 1,874.9 veh/h by blocked lanes (n=100)
    ax_b = fig.add_subplot(gs[1])
    mod.panel_tag(ax_b, "b", dx=-0.20, dy=1.08)
    _clean_ax(ax_b, grid_axis="y")
    bl = b1["bcn_1875_blocked_lane_stratification"]["by_bypass_and_lanes"]["b0_0pct"]
    lanes_ord = [("2L_of_4", "2/4 lanes\n(n=18)"), ("3L_of_4", "3/4 lanes\n(n=41)"), ("4L_of_4", "4/4 lanes\n(n=41)")]
    l_arms = [
        ("NoHold_Causal", "No-hold", mod.C_PURPLE),
        ("FixedHold_Causal", "Fixed hold", mod.C_TEAL),
        ("SA_WH_Causal", "Soft hold", mod.C_NAVY),
        ("Gregoire_Exact", "Grégoire", mod.C_AMBER),
    ]
    xf = np.arange(len(lanes_ord)); bwf = 0.19
    ax_b.axhline(0, color=mod.C_SLATE, lw=0.75, ls="--")
    for ai, (ak, albl, acol) in enumerate(l_arms):
        off = (ai - 1.5) * bwf
        vs = [float(bl[lk]["policies"][ak]["pct_mean"]) for lk, _ in lanes_ord]
        los = [float(bl[lk]["policies"][ak]["pct_ci95"][0]) for lk, _ in lanes_ord]
        his = [float(bl[lk]["policies"][ak]["pct_ci95"][1]) for lk, _ in lanes_ord]
        ax_b.bar(xf + off, vs, width=bwf * 0.90, color=acol, alpha=0.90, label=albl,
                 yerr=[[v - l for v, l in zip(vs, los)], [h - v for v, h in zip(vs, his)]],
                 error_kw=dict(lw=0.60, capsize=1.2, ecolor="#0F172A"), zorder=3)
        add_sr(fn, rows, "ED1b", ak.replace("SA_WH_Causal", "SoftHold"), [lk for lk, _ in lanes_ord], vs, los, his, unit="pct_vs_fixed")
    ax_b.set_xticks(xf); ax_b.set_xticklabels([lb for _, lb in lanes_ord], fontsize=5.15)
    ax_b.set_ylim(-14, 23.5)
    ax_b.set_ylabel("Delay change (%, 0% bypass)", fontsize=5.8)
    ax_b.set_title("Barcelona by blocked lanes ($n=100$)", fontsize=5.95, pad=4)
    ax_b.legend(loc="upper right", ncol=2, frameon=False, fontsize=4.95)

    # ED1c: Connected-queue schematic + 4-tier endpoint taxonomy (n=600)
    sub_c = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[2], height_ratios=[0.44, 1.00], hspace=0.22)
    ax_sch = fig.add_subplot(sub_c[0])
    mod.panel_tag(ax_sch, "c", dx=-0.15, dy=1.08)
    _draw_lane_schematic(ax_sch)

    ax_c = fig.add_subplot(sub_c[1])
    _clean_ax(ax_c, grid_axis="y")
    ct_list = [
        ("slc_700e_sb_osm", "SLC\n(402 m; 5 tr.)"),
        ("barcelona_imd_1875", "Barcelona\n(151 m; 4 tr.)"),
        ("paris_bsg_osm", "Paris*\n(202 m; 2 tr.)"),
    ]
    x5 = np.arange(len(ct_list)); w5 = 0.195
    loc_p = [100.0 * c2_15["cities"][c]["counts_of_200"]["y_local_25m"] / 200.0 for c, _ in ct_list]
    chn_p = [100.0 * c2_15["cities"][c]["counts_of_200"]["y_primary_ext_pool_25m"] / 200.0 for c, _ in ct_list]
    lan_p = [100.0 * c2_15["cities"][c]["counts_of_200"]["y_v15_strict_through_ext_25m"] / 200.0 for c, _ in ct_list]
    phy_p = [100.0 * c2_15["cities"][c]["counts_of_200"]["y_v15_phys_int_pool_25m"] / 200.0 for c, _ in ct_list]

    ax_c.bar(x5 - 1.5 * w5, loc_p, width=w5 * 0.90, color=mod.C_LGRAY, edgecolor=mod.C_SLATE, lw=0.45, label="Local ≤25 m", zorder=3)
    ax_c.bar(x5 - 0.5 * w5, chn_p, width=w5 * 0.90, color=mod.C_NAVY, alpha=0.92, label="Ext. chain (1-s prim.)", zorder=3)
    ax_c.bar(x5 + 0.5 * w5, lan_p, width=w5 * 0.90, color=mod.C_TEAL, alpha=0.90, hatch="///", edgecolor="white", lw=0.35, label="Through-lane (1-s)", zorder=3)
    ax_c.bar(x5 + 1.5 * w5, phy_p, width=w5 * 0.90, color=mod.C_AMBER, alpha=0.88, label="Phys. + int. (1-s)", zorder=3)

    pa1_s1 = v23_aud["stage1_and_stage2_pre_actuation_audit"]["stage1_c1a_cal"]
    pre70_s1 = {c: int(pa1_s1[f"{c}__b0"]["all_200"]["y_conn_25m_pre_act_61_70s"]) for c, _ in ct_list}
    pre70_s5 = {c: int(pa1_s1[f"{c}__b0"]["all_200"]["y_conn_sust5s_pre_act_61_70s"]) for c, _ in ct_list}
    for i, (ck, _) in enumerate(ct_list):
        ct = c2_15["cities"][ck]["counts_of_200"]
        n_loc = ct["y_local_25m"]
        n_fl = n_loc - ct["y_primary_ext_pool_25m"]
        n_s5 = ct["y_primary_ext_pool_sust5s"]
        if ck == "paris_bsg_osm":
            note = f"{ct['y_primary_ext_pool_25m']}/200 (stopped)\n5-s:{n_s5} | ≤70s:{pre70_s1[ck]}"
            col_t = mod.C_CORAL
        else:
            note = f"−{n_fl}/{n_loc} loc.\n5-s:{n_s5} | ≤70s:{pre70_s1[ck]}"
            col_t = mod.C_SLATE
        ax_c.text(i, max(loc_p[i], chn_p[i], lan_p[i], phy_p[i]) + 2.5, note, ha="center", va="bottom", fontsize=4.85, color=col_t, fontweight="bold")
    ax_c.set_xticks(x5); ax_c.set_xticklabels([lb for _, lb in ct_list], fontsize=5.15)
    ax_c.set_yticks([0, 20, 40, 60, 80, 100]); ax_c.spines["left"].set_bounds(0, 100)
    ax_c.set_ylim(0, 134); ax_c.set_ylabel("Baseline episodes (%)", fontsize=5.7)
    ax_c.set_title("1-s primary vs 5-s sensitivity ($n=600$)", fontsize=5.7, pad=4)
    ax_c.legend(loc="upper left", ncol=1, frameon=False, fontsize=4.85, handlelength=1.1)

    add_sr(fn, rows, "ED1c", "local_contact_25m", [c for c, _ in ct_list], loc_p, unit="percent")
    add_sr(fn, rows, "ED1c", "primary_ext_pooled_25m", [c for c, _ in ct_list], chn_p,
           auxs=[f"rho_pool={c1a['cities'][c]['spearman_conn_tail_vs_crit_rho'][0]:.4f};full_window_5s={c2_15['cities'][c]['counts_of_200']['y_primary_ext_pool_sust5s']}/200;pre70_1s={pre70_s1[c]}/200" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "ED1c", "primary_ext_pooled_sust5s", [c for c, _ in ct_list],
           [100.0 * c2_15["cities"][c]["counts_of_200"]["y_primary_ext_pool_sust5s"] / 200.0 for c, _ in ct_list],
           auxs=[f"count={c2_15['cities'][c]['counts_of_200']['y_primary_ext_pool_sust5s']}/200;pre70_5s={pre70_s5[c]}/200" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "ED1c", "strict_through_lane_ext_25m", [c for c, _ in ct_list], lan_p,
           auxs=[f"tracks={len(c2_15['cities'][c]['track_meta']['through_tracks'])};dead_chg={c2_15['cities'][c]['diffs_summary']['v14_with_dead_vs_v15_through_only_changed']}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "ED1c", "phys_internal_link_pool_25m", [c for c, _ in ct_list], phy_p,
           auxs=[f"phys_through={c2_15['cities'][c]['counts_of_200']['y_v15_phys_int_through_25m']}/200;L_phys={c2_15['cities'][c]['track_meta']['L_phys_m']}" for c, _ in ct_list], unit="percent")
    add_sr(fn, rows, "ED1c_preact_61_70s", "preact_61_70s_1s_count", [c for c, _ in ct_list], [pre70_s1[c] for c, _ in ct_list],
           auxs=[f"of_200;preact_5s={pre70_s5[c]}/200;min_thit_s={pa1_s1[f'{c}__b0']['all_200']['min_thit_minus_t0_s']:.0f}" for c, _ in ct_list], unit="episodes_of_200")

    fig.subplots_adjust(left=0.072, right=0.985, top=0.915, bottom=0.120)
    mod.save_fig(fig, "EDFig1")
    mod.save_csv(fn, rows)


def build_edfig2(mod: Any) -> None:
    """Extended Data Fig. 2: Virtual 6-m loops & California 13,969-forecast conformal replay."""
    fn = "Source_Data_EDFig2.csv"
    ng10 = mod.load_json(mod.EV10 / "v10_r1_ngsim_ambiguity_summary.json")
    r2 = mod.load_json(mod.EV8 / "v8_r2_ca_stopping_sharp_summary.json")
    v23_aud = mod.load_json(mod.EV23 / "v23_deterministic_audit.json")
    v25_aud = mod.load_json(mod.EV25 / "v25_zero_sim_and_readonly_audit.json")

    fig = plt.figure(figsize=(7.25, 5.85), facecolor="white")
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.05, 1.15], width_ratios=[1.04, 1.05], wspace=0.33, hspace=0.48)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # ED2a: Virtual 6-m loops + UDOT sub-cycle r
    sub_a = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 0], height_ratios=[1.15, 0.90], hspace=0.72)
    ax_a1 = fig.add_subplot(sub_a[0])
    mod.panel_tag(ax_a1, "a", dx=-0.14, dy=1.24)
    _clean_ax(ax_a1, grid_axis="y")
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
    ax_a1.plot(xw, pt_fnr, "o-", color=mod.C_CORAL, lw=1.5, ms=3.2, label="Peachtree washout FNR")
    ax_a1.plot(xw, lk_fnr, "s-", color=mod.C_AMBER, lw=1.4, ms=3.0, label="Lankershim washout FNR")
    ax_a1.plot(xw, pt_fpr, "^--", color=mod.C_NAVY, lw=1.15, ms=2.9, label="Peachtree occ. FPR (≥25%)")
    ax_a1.plot(xw, lk_fpr, "v--", color=mod.C_TEAL, lw=1.15, ms=2.9, label="Lankershim occ. FPR (≥25%)")
    ax_a1.text(0.42, 0.45, f"10-s PPV: PT {pt10_ppv:.1f}% ({pt10_tp}/{pt10_tp+pt10_fp}),\nLK {lk10_ppv:.1f}% ({lk10_tp}/{lk10_tp+lk10_fp:,}); matched-dur.\nFNR <0.4% (PT 0/76, LK 1/274; PT 300 s NA)", transform=ax_a1.transAxes, ha="left", va="center", fontsize=4.35, color=mod.C_SLATE, bbox=dict(boxstyle="round,pad=0.18", fc="#F8FAFC", ec="none", alpha=0.94))
    ax_a1.set_xticks(xw); ax_a1.set_xticklabels(wins); ax_a1.set_ylim(-4, 86)
    ax_a1.set_xlabel("Inductive-loop aggregation bin"); ax_a1.set_ylabel("Error rate (%)")
    ax_a1.set_title("Six-meter loop: occupancy-rule FPR vs washout FNR", pad=4)
    ax_a1.legend(loc="upper left", bbox_to_anchor=(-0.01, 1.02), frameon=False, fontsize=4.45)
    add_sr(fn, rows, "ED2a_ngsim", "peachtree_washout_fnr", wins, pt_fnr, unit="percent")
    add_sr(fn, rows, "ED2a_ngsim", "lankershim_washout_fnr", wins, lk_fnr, unit="percent")
    add_sr(fn, rows, "ED2a_ngsim", "peachtree_occ_fpr", wins, pt_fpr, auxs=[f"ppv_10s={pt10_ppv:.2f}% ({pt10_tp}/{pt10_tp+pt10_fp})" if w == "10s" else "" for w in wins], unit="percent")
    add_sr(fn, rows, "ED2a_ngsim", "lankershim_occ_fpr", wins, lk_fpr, auxs=[f"ppv_10s={lk10_ppv:.2f}% ({lk10_tp}/{lk10_tp+lk10_fp})" if w == "10s" else "" for w in wins], unit="percent")
    add_sr(fn, rows, "ED2a_ngsim_10s_ppv", "alarm_ppv_10s", ["peachtree", "lankershim"], [pt10_ppv, lk10_ppv], auxs=[f"tp={pt10_tp};fp={pt10_fp};alarms={pt10_tp+pt10_fp}", f"tp={lk10_tp};fp={lk10_fp};alarms={lk10_tp+lk10_fp}"], unit="percent")
    add_sr(
        fn, rows, "ED2a_ngsim_matched_dur", "peachtree_matched_dur_fnr", wins,
        [None if pt_md[w]["false_negative_rate"] is None else 100.0 * float(pt_md[w]["false_negative_rate"]) for w in wins],
        auxs=[f"fn={pt_md[w]['fn']};tp={pt_md[w]['tp']};den={int(pt_md[w]['fn'])+int(pt_md[w]['tp'])}" + (";NA_zero_pos" if pt_md[w]["false_negative_rate"] is None else "") for w in wins],
        unit="percent",
    )
    add_sr(
        fn, rows, "ED2a_ngsim_matched_dur", "lankershim_matched_dur_fnr", wins,
        [None if lk_md[w]["false_negative_rate"] is None else 100.0 * float(lk_md[w]["false_negative_rate"]) for w in wins],
        auxs=[f"fn={lk_md[w]['fn']};tp={lk_md[w]['tp']};den={int(lk_md[w]['fn'])+int(lk_md[w]['tp'])}" for w in wins],
        unit="percent",
    )

    ax_a2 = fig.add_subplot(sub_a[1])
    _clean_ax(ax_a2, grid_axis="y")
    cons_f = v25_aud["udot_ltm_self_contained_audit"]["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]
    cons_o = v25_aud["udot_ltm_self_contained_audit"]["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["old"]["models_matched_ctm_inflow"]
    m_ord = [("CycleAvg_4h_Const", "CA-4h"), ("CycleAvg_108s_Rolling", "CA-108s"), ("PointQueue", "PQ"), ("Newell_LTM", "Newell-LTM"), ("Godunov_CTM", "CTM")]
    r_vals = [float(cons_f[k]["pearson_r_stopzone"]) for k, _ in m_ord]
    xm = np.arange(len(m_ord))
    ax_a2.bar(xm, r_vals, width=0.58, color=["#CBD5E1", "#94A3B8", "#60A5FA", "#0F766E", "#1B3B6F"], alpha=0.92, zorder=3)
    ax_a2.axhline(0, color=mod.C_SLATE, lw=0.6)
    for i, rv in enumerate(r_vals):
        ax_a2.text(i, max(0.02, rv + 0.03), f"{rv:.2f}", ha="center", va="bottom", fontsize=4.8, fontweight="bold", color=mod.C_SLATE)
    ax_a2.set_xticks(xm); ax_a2.set_xticklabels([lb for _, lb in m_ord], fontsize=5.0)
    ax_a2.set_ylim(-0.10, 0.78); ax_a2.set_ylabel("UDOT $r$")
    ax_a2.set_title("Sub-cycle correlation under matched inflow", fontsize=5.8, pad=3)
    add_sr(fn, rows, "ED2a_udot", "pearson_r_stopzone", [k for k, _ in m_ord], r_vals, auxs=[f"old_r={cons_o[k]['pearson_r_stopzone']:.4f}" for k, _ in m_ord], unit="pearson_r")

    # ED2b: California 10-min fixed-clock AUROC ladder
    ax_b = fig.add_subplot(gs[0, 1])
    mod.panel_tag(ax_b, "b", dx=-0.15, dy=1.12)
    _clean_ax(ax_b, grid_axis="y")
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
    ax_b.axvspan(2.5, 3.5, color="#F8FAFC", alpha=0.85, zorder=0)
    ax_b.axvspan(3.5, 5.4, color="#FEF2F2", alpha=0.32, zorder=0)
    for em, col, mk, off in (("2024-05", mod.C_BLUE, "o-", -0.06), ("2024-10", mod.C_AMBER, "s-", 0.00), ("2024-11", mod.C_NAVY, "D-", 0.06)):
        ys = [float(lad[k]["by_eval_month"][em]["hgb_auroc_observable"]) for k, _ in rungs]
        blo = [float(lad[k]["by_eval_month"][em]["hgb_auroc_sharp_bounds"][0]) for k, _ in rungs]
        bhi = [float(lad[k]["by_eval_month"][em]["hgb_auroc_sharp_bounds"][1]) for k, _ in rungs]
        m_cens = int(lad["Info-2_realtime_detector_only"]["by_eval_month"][em]["n_censored"])
        ax_b.errorbar(xr + off, ys, yerr=[[y - l for y, l in zip(ys, blo)], [h - y for y, h in zip(ys, bhi)]], fmt=mk, color=col, lw=1.4, ms=3.4, capsize=2.0, label=f"HGB ({em}, M={m_cens})", zorder=3)
        add_sr(fn, rows, "ED2b", f"hgb_{em}", [lb.replace("\n", " ") for _, lb in rungs], ys, blo, bhi, [f"ece={lad[k]['by_eval_month'][em]['hgb_ece_observable']};M_cens={m_cens}" for k, _ in rungs], unit="auroc")
    ax_b.axvline(2.5, color=mod.C_GRAY, lw=0.75, ls=":"); ax_b.axvline(3.5, color=mod.C_CORAL, lw=0.9, ls="--")
    ax_b.text(1.05, 0.562, "Issue-time inputs", ha="center", fontsize=4.7, color=mod.C_TEAL, fontweight="bold")
    ax_b.text(3.00, 0.562, "Catalog", ha="center", fontsize=4.5, color=mod.C_SLATE, fontweight="bold")
    ax_b.text(4.55, 0.562, "Hindsight\nreference", ha="center", fontsize=4.7, color=mod.C_CORAL, fontweight="bold")
    i2_11 = lad["Info-2_realtime_detector_only"]["by_eval_month"]["2024-11"]
    ax_b.annotate(f"Live det.: {i2_11['hgb_auroc_observable']:.4f}\n[{i2_11['hgb_auroc_sharp_bounds'][0]:.4f}, {i2_11['hgb_auroc_sharp_bounds'][1]:.4f}]", xy=(2.06, i2_11["hgb_auroc_observable"]), xytext=(0.04, 0.720), fontsize=4.65, fontweight="bold", color=mod.C_NAVY, arrowprops=dict(arrowstyle="->", color=mod.C_NAVY, lw=0.75))
    ax_b.set_xticks(xr); ax_b.set_xticklabels([lb for _, lb in rungs], fontsize=4.85)
    ax_b.set_ylim(0.55, 0.90); ax_b.set_ylabel("Fixed-model AUROC (exact $2^M$ bounds)")
    ax_b.set_title("California 10-min retrospective information ladder", pad=5)
    ax_b.legend(loc="upper left", frameon=False, fontsize=4.75)

    # ED2c: California 2x2 conformal comparison + daily delayed trace
    sub_c = GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[1, 0], height_ratios=[1.12, 1.00], hspace=0.62)
    ax_c1 = fig.add_subplot(sub_c[0])
    ax_c2 = fig.add_subplot(sub_c[1])
    mod.panel_tag(ax_c1, "c", dx=-0.14, dy=1.22)
    _clean_ax(ax_c1, grid_axis="y"); _clean_ax(ax_c2, grid_axis="y")
    cf = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]
    c11 = cf["Info-2_realtime_detector_only"]["2024-11"]
    dm = c11["online_aci_delayed_mondrian"]
    d_mrg = c11["online_aci_delayed_marginal"]
    st_mrg = c11["static_split_conformal"]["naive_marginal"]
    st_mon = c11["static_split_conformal"]["mondrian_class_conditional"]
    ca_aud23 = v23_aud["california_nov2024_2x2_conformal_recall_audit"]["arms"]
    ca_bnd24 = v25_aud["california_29_missing_joint_and_marginal_bounds"]["variants"]
    ca_jnt25 = v25_aud["california_29_missing_joint_and_marginal_bounds"]["joint_same_completion_diff_pp"]

    arms_2x2 = [
        ("static_unstrat", "Static\nunstrat.", st_mrg),
        ("delayed_unstrat", "Delayed\nunstrat.", d_mrg),
        ("static_mondrian", "Static\nMondrian", st_mon),
        ("delayed_mondrian", "Delayed\nMondrian", dm),
    ]
    x4 = np.arange(len(arms_2x2)); w4 = 0.25
    m_cov = [100.0 * float(a["marginal_coverage"]) for _, _, a in arms_2x2]
    p_cov = [100.0 * float(a["positive_coverage"]) for _, _, a in arms_2x2]
    n_cov = [100.0 * float(a["negative_coverage"]) for _, _, a in arms_2x2]
    s1_rec = [float(ca_aud23[k]["reconstructed_singleton_alarm_recall_pct"]) for k, _, _ in arms_2x2]
    pos_01 = [int(ca_aud23[k]["reconstructed_pos_in_ambiguous_01_int"]) for k, _, _ in arms_2x2]
    rec_lo = [ca_bnd24[k]["sharp_lower_recall_pct"] if k in ca_bnd24 else None for k, _, _ in arms_2x2]
    rec_hi = [ca_bnd24[k]["sharp_upper_recall_pct"] if k in ca_bnd24 else None for k, _, _ in arms_2x2]

    ax_c1.axhline(90.0, color=mod.C_SLATE, lw=0.75, ls="--")
    ax_c1.bar(x4 - w4, m_cov, width=w4 * 0.90, color=mod.C_TEAL, alpha=0.88, label="Marginal cov.", zorder=3)
    ax_c1.bar(x4, p_cov, width=w4 * 0.90, color=mod.C_CORAL, alpha=0.92, label="Pos. set cov.", zorder=3)
    ax_c1.bar(x4 + w4, s1_rec, width=w4 * 0.90, color=mod.C_NAVY, alpha=0.92, label="{1} alarm recall", zorder=3)
    for xi, (pv, rv, rlo, rhi) in enumerate(zip(p_cov, s1_rec, rec_lo, rec_hi)):
        if rlo is not None and rhi is not None:
            ax_c1.errorbar([xi + w4], [rv], yerr=[[rv - rlo], [rhi - rv]], fmt="none", ecolor="#0F172A", lw=0.9, capsize=1.8, zorder=5)
        ax_c1.text(xi, pv + (3.2 if pv > 50.0 else 2.5), f"{pv:.1f}%", ha="center", va="bottom", fontsize=4.35, fontweight="bold", color=mod.C_CORAL)
        ax_c1.text(xi + w4 + 0.04, (rhi if rhi is not None else rv) + 2.5, f"{rv:.1f}%", ha="center", va="bottom", fontsize=4.25, fontweight="bold", color=mod.C_NAVY)
    ax_c1.text(
        0.50, 0.99,
        f"29-missing bounds: static 39.5–40.5% vs delayed 36.2–37.1%\n(+2.38 pp marg.; outer +{ca_jnt25['min_pp']:.2f} to +{ca_jnt25['max_pp']:.2f} pp)",
        transform=ax_c1.transAxes, ha="center", va="top", fontsize=4.40, color=mod.C_SLATE,
        bbox=dict(boxstyle="round,pad=0.16", fc="#F8FAFC", ec="none", alpha=0.95),
    )
    ax_c1.set_xticks(x4); ax_c1.set_xticklabels([lb for _, lb, _ in arms_2x2], fontsize=4.75)
    ax_c1.set_ylim(0, 154); ax_c1.set_yticks([0, 25, 50, 75, 100]); ax_c1.spines["left"].set_bounds(0, 100)
    ax_c1.set_ylabel("Rate (%)"); ax_c1.set_title("California 2024-11: set coverage vs singleton {1} recall", fontsize=5.80, pad=3)
    ax_c1.legend(loc="upper center", bbox_to_anchor=(0.50, 0.835), ncol=3, frameon=False, fontsize=4.40, handlelength=0.85, columnspacing=0.50)

    add_sr(fn, rows, "ED2c_conformal_2x2", "marginal_cov_2x2", [k for k, _, _ in arms_2x2], m_cov,
           auxs=[f"n_obs={a['n_observable']};empty_obs={100*a['empty_set_rate']:.2f}%;empty_all={100*a['all_issued_sets']['empty_set_rate']:.2f}%" for _, _, a in arms_2x2], unit="percent")
    add_sr(fn, rows, "ED2c_conformal_2x2", "positive_cov_2x2", [k for k, _, _ in arms_2x2], p_cov,
           auxs=[f"ppv_s1={100*a['singleton_pos_ppv']:.2f}%" if a.get("singleton_pos_ppv") is not None else "ppv_s1=NA" for _, _, a in arms_2x2], unit="percent")
    add_sr(fn, rows, "ED2c_conformal_2x2", "negative_cov_2x2", [k for k, _, _ in arms_2x2], n_cov,
           auxs=[f"s1_cnt={a['singleton_pos_count']};abstain_obs={100*a['ambiguous_two_label_rate']:.2f}%" for _, _, a in arms_2x2], unit="percent")
    add_sr(
        fn, rows, "ED2c_conformal_2x2", "singleton_recall_2x2",
        [k for k, _, _ in arms_2x2], s1_rec,
        ci_los=["" if v is None else v for v in rec_lo], ci_his=["" if v is None else v for v in rec_hi],
        auxs=[
            (f"tp={ca_aud23[k]['reconstructed_singleton_tp_int']};n_alarm_obs={ca_aud23[k]['singleton_pos_obs_count']};n_pos_obs=1248;"
             + (f"sharp29=[{ca_bnd24[k]['sharp_lower_fraction']},{ca_bnd24[k]['sharp_upper_fraction']}];h_miss={ca_bnd24[k]['h_missing_in_single1']}" if k in ca_bnd24 else "unstrat"))
            for k, _, _ in arms_2x2
        ], unit="percent",
    )
    add_sr(fn, rows, "ED2c_conformal_2x2", "pos_in_ambiguous_01_2x2", [k for k, _, _ in arms_2x2], pos_01,
           auxs=[f"of_1248_pos;covered={ca_aud23[k]['reconstructed_pos_covered_int']}" for k, _, _ in arms_2x2], unit="positives")
    add_sr(
        fn, rows, "ED2c_joint_recall_diff_29missing", "static_minus_delayed_same_completion_pp",
        ["min_joint_diff", "max_joint_diff"], [float(ca_jnt25["min_pp"]), float(ca_jnt25["max_pp"])],
        auxs=[
            f"frac={ca_jnt25['min_fraction']};strictly_pos_all_2p29={ca_jnt25['strictly_positive_for_all_joint_completions']}",
            f"frac={ca_jnt25['max_fraction']};marg_disjoint_pp={v25_aud['california_29_missing_joint_and_marginal_bounds']['marginal_disjoint_gap_pp']:.2f}",
        ], unit="percentage_points",
    )

    tr_d = dm["daily_trace"]
    days = [int(xd["day"]) for xd in tr_d]
    cov_d = [100 * float(xd["marginal_cov"]) for xd in tr_d]
    pos_d = [100 * float(xd["pos_cov"]) for xd in tr_d]
    amb_d = [100 * float(xd["ambiguous_rate_all_issued"]) for xd in tr_d]
    ax_c2.axhline(90.0, color=mod.C_SLATE, lw=0.75, ls="--", label="Target (90%)")
    ax_c2.plot(days, cov_d, "o-", color=mod.C_TEAL, lw=1.25, ms=2.0, label=f"Delayed Mond. marg. ({100*dm['marginal_coverage']:.2f}%)")
    ax_c2.plot(days, pos_d, "s:", color=mod.C_NAVY, lw=0.95, ms=1.8, alpha=0.88, label=f"Delayed Mond. pos. ({100*dm['positive_coverage']:.2f}%)")
    ax_c2.fill_between(days, 0, amb_d, color=mod.C_AMBER, alpha=0.14, label=f"Abstention {{0,1}} ({100*dm['all_issued_sets']['ambiguous_two_label_rate']:.1f}%)")
    ax_c2.set_xlim(1, max(days)); ax_c2.set_ylim(0, 108); ax_c2.spines["left"].set_bounds(0, 100)
    ax_c2.set_xlabel("Day of November 2024 (13,969 forecasts; 29 censored)")
    ax_c2.set_ylabel("Daily rate (%)")
    ax_c2.legend(loc="lower right", ncol=2, frameon=False, fontsize=4.35, handlelength=0.9, columnspacing=0.45)
    add_sr(fn, rows, "ED2c", "marginal_cov", days, cov_d, unit="percent")
    add_sr(fn, rows, "ED2c", "positive_cov", days, pos_d, unit="percent")
    add_sr(fn, rows, "ED2c", "abstention_01", days, amb_d, unit="percent")

    # ED2d (Bottom-Right): California {1} PPV frontier against 8.95% base rate (full spacious quadrant!)
    ax_d = fig.add_subplot(gs[1, 1])
    mod.panel_tag(ax_d, "d", dx=-0.15, dy=1.10)
    _clean_ax(ax_d, grid_axis="y")
    fr_i2 = cf["Info-2_realtime_detector_only"]["2024-11"]["operational_reliability_abstention_frontier"]
    fr_i3 = cf["Info-3_plus_archived_type"]["2024-11"]["operational_reliability_abstention_frontier"]
    alphas = [x["alpha"] for x in fr_i2]
    amb_i2 = [100 * float(x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"]) for x in fr_i2]
    ppv_i2 = [100 * float(x["delayed_aci_mondrian"]["singleton_pos_ppv"]) for x in fr_i2]
    amb_i3 = [100 * float(x["delayed_aci_mondrian"]["all_issued_sets"]["ambiguous_two_label_rate"]) for x in fr_i3]
    ppv_i3 = [100 * float(x["delayed_aci_mondrian"]["singleton_pos_ppv"]) for x in fr_i3]
    ax_d.plot(amb_i2, ppv_i2, "o-", color=mod.C_NAVY, lw=1.6, ms=4.0, label="Live 5-min detector {1} PPV", zorder=4)
    ax_d.plot(amb_i3, ppv_i3, "D-", color=mod.C_TEAL, lw=1.45, ms=3.5, label="+ Catalog incident type {1} PPV", zorder=4)
    ax_d.axhline(8.95, color=mod.C_GRAY, lw=1.0, ls="--", zorder=2)
    ax_d.text(0.98, 0.24, "Speed-drop prevalence (8.95%)", transform=ax_d.transAxes, ha="right", va="bottom", fontsize=5.1, color="#64748B", fontweight="bold")
    for av, xa, yp in zip(alphas, amb_i2, ppv_i2):
        ax_d.annotate(f"$\\alpha={av:.2f}$", xy=(xa, yp), xytext=(xa + 0.8, yp - 2.0), fontsize=4.85, color=mod.C_NAVY, ha="center", va="top")
    ax_d.set_ylim(0, 44)
    ax_d.set_xlabel("Abstention {0,1} set rate (%)", fontsize=5.6)
    ax_d.set_ylabel("Singleton {1} alarm PPV (%)", fontsize=5.6)
    ax_d.set_title("California 2024-11 singleton {1} precision–abstention frontier", fontsize=5.85, pad=4)
    ax_d.legend(loc="upper left", frameon=False, fontsize=5.15)
    add_sr(fn, rows, "ED2d_ca", "live_detector_ppv", amb_i2, ppv_i2, auxs=[f"alpha={a:.2f}" for a in alphas], unit="percent")
    add_sr(fn, rows, "ED2d_ca", "plus_type_ppv", amb_i3, ppv_i3, auxs=[f"alpha={a:.2f}" for a in alphas], unit="percent")

    fig.subplots_adjust(left=0.080, right=0.985, top=0.935, bottom=0.085)
    mod.save_fig(fig, "EDFig2")
    mod.save_csv(fn, rows)
