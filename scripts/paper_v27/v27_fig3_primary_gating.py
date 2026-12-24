#!/usr/bin/env python3
"""Figure 3 builder for Nature Cities v27.0:
Primary-Arena Intervention: Pre-Actuation Gating, Exact Cancel-Only Isolation,
40-History Within-Corridor OOS Replication & Symmetric Approach Contrasts.

Native 6.93-in print width with EVERY non-subscript Arial span >= 6.11 pt.
Panels:
  - 3a (Top-Left): In-sample Barcelona exact additive decomposition G - P = (B - P) + (G - B).
  - 3b (Top-Right): Pre-registered 40 unseen Barcelona histories (0% bypass, 5-s noisy sensor, 20% Rossello diversion).
  - 3c (Bottom-Left): Full-policy shift delay changes vs fixed timing (BCN 0% alongside SLC 0% & 20%).
  - 3d (Bottom-Right): Symmetric Barcelona approach contrasts (G - P, P - C, and strong-baseline G - A; 4-class Bonferroni).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
import numpy as np
from scipy.stats import wilcoxon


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


def build_fig3(mod: Any) -> None:
    fn = "Source_Data_Fig3.csv"
    c1b = mod.load_json(mod.EV12 / "v12_c1b_decisive_causal_bifurcation.json")
    c1_14 = mod.load_json(mod.EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json")
    v25_1 = mod.load_json(mod.EV25 / "v25_1_armB_and_true_cont_summary.json")
    v25_2 = mod.load_json(mod.EV25 / "v25_2_oos_transfer_and_sensor_summary.json")

    fig = plt.figure(figsize=(6.93, 6.75), facecolor="white")
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.08, 1.05], width_ratios=[1.02, 1.08], wspace=0.28, hspace=0.40)
    rows: list[list[Any]] = []
    add_sr = mod.add_series_rows

    # ------------------------------------------------------------------
    # 3a (Top-Left): BCN 0% In-sample additive decomposition (G - P = (B - P) + (G - B))
    # ------------------------------------------------------------------
    ax_a = fig.add_subplot(gs[0, 0])
    mod.panel_tag(ax_a, "a", dx=-0.18, dy=1.08)
    _clean_ax(ax_a, grid_axis="y")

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
    ax_a.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    for i, (ck, clb, col) in enumerate(bcn_bars):
        st_d = b1[ck]["total"]
        mv = float(st_d["mean"])
        lo, hi = [float(z) for z in st_d["ci95_t"]]
        ax_a.bar([i], [mv], width=0.58, color=col, alpha=0.90,
                 yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.80, capsize=1.8, ecolor="#0F172A"), zorder=3)
        yt = hi + 0.9 if mv >= 0 else lo - 0.9
        lbl_v = "0.0" if abs(mv) < 0.05 else f"{mv:+.1f}"
        ax_a.text(i, yt, lbl_v, ha="center", va="bottom" if mv >= 0 else "top", fontsize=6.30, fontweight="bold", color=col)
    f_txt = (
        f"Recov.: {b1_fiel['point_pct']:.1f}% (Fieller {b1_fiel['ci95_fieller_pct'][0]:.0f}–{b1_fiel['ci95_fieller_pct'][1]:.0f}%)\n"
        "Exact G−B = 0.00 (100/100; Q0 + Q1 > 1)"
    )
    ax_a.text(
        0.52, 0.975, f_txt,
        transform=ax_a.transAxes, ha="center", va="top", fontsize=6.20, color=mod.C_SLATE, linespacing=1.24,
        bbox=dict(boxstyle="round,pad=0.22", fc="#F1F5F9", ec="none", alpha=0.95),
    )
    ax_a.set_xticks(xb1); ax_a.set_xticklabels([lb for _, lb, _ in bcn_bars], fontsize=6.30)
    ax_a.tick_params(axis="y", labelsize=6.35)
    ax_a.set_xlim(-0.52, 4.52)
    ax_a.set_ylim(-23.5, 36.5)
    ax_a.set_yticks([-20, -10, 0, 10, 20, 30])
    ax_a.set_ylabel("Paired Δ delay (veh-h/shift)", fontsize=6.6)
    ax_a.set_title("BCN 0% in-sample mechanism isolation ($n=20$)", fontsize=6.65, pad=4)

    # ------------------------------------------------------------------
    # 3b (Top-Right): Pre-registered unseen 40-history replication (0%, noisy 5-s, 20% div.)
    # ------------------------------------------------------------------
    ax_b = fig.add_subplot(gs[0, 1])
    mod.panel_tag(ax_b, "b", dx=-0.16, dy=1.08)
    _clean_ax(ax_b, grid_axis="y")

    oos0 = v25_2["strata"]["bcn1875_b0_oos"]["paired_contrasts_20hist"]
    oos20 = v25_2["strata"]["bcn1875_b20_oos"]["paired_contrasts_20hist"]
    f_o0 = v25_2["strata"]["bcn1875_b0_oos"]["fieller_surcharge_recovery_G"]["point_pct"]
    f_on = v25_2["strata"]["bcn1875_b0_oos"]["fieller_surcharge_recovery_G_noisy"]["point_pct"]
    f_o20 = v25_2["strata"]["bcn1875_b20_oos"]["fieller_surcharge_recovery_G"]["point_pct"]
    oos_items = [
        (oos0["Aug_IPW20_minus_Censored"]["total"], "P−C", mod.C_CORAL, None),
        (oos0["Cond_Gated_minus_Aug_IPW20"]["total"], "G−P", mod.C_NAVY, f"{f_o0:.1f}%"),
        (oos0["SensorNoise_minus_Aug_IPW20"]["total"], "Gn−P", mod.C_TEAL, f"{f_on:.1f}%"),
        (oos20["Aug_IPW20_minus_Censored"]["total"], "P−C", mod.C_AMBER, None),
        (oos20["Cond_Gated_minus_Aug_IPW20"]["total"], "G−P", mod.C_PURPLE, f"{f_o20:.1f}%"),
    ]
    xb2 = np.array([0.0, 1.0, 2.0, 3.25, 4.25])
    ax_b.axvspan(2.62, 4.75, color="#F8FAFC", alpha=0.92, zorder=0)
    ax_b.axhline(0, color=mod.C_SLATE, lw=0.8, ls="--")
    ax_b.axvline(2.62, color="#CBD5E1", lw=0.85, ls=":")
    for xi, (sd_o, lb_o, col_o, rec_o) in zip(xb2, oos_items):
        mv = float(sd_o["mean"]); lo, hi = [float(z) for z in sd_o["ci95_t"]]
        ax_b.bar([xi], [mv], width=0.60, color=col_o, alpha=0.90,
                 yerr=[[mv - lo], [hi - mv]], error_kw=dict(lw=0.80, capsize=1.8, ecolor="#0F172A"), zorder=3)
        yt = hi + 0.9 if mv >= 0 else lo - 0.9
        txt = f"{mv:+.1f}" if rec_o is None else f"{mv:+.1f}\n({rec_o})"
        ax_b.text(xi, yt, txt, ha="center", va="bottom" if mv >= 0 else "top", fontsize=6.20, fontweight="bold", color=col_o, linespacing=1.18)
    ax_b.text(1.00, 34.8, "Unseen 0% bypass (n=20)\nExact & 5-s noisy sensor", ha="center", va="top", fontsize=6.20, fontweight="bold", color=mod.C_NAVY, linespacing=1.22)
    ax_b.text(3.75, 34.8, "Unseen 20% div.\n(Rosselló, n=20)", ha="center", va="top", fontsize=6.20, fontweight="bold", color=mod.C_PURPLE, linespacing=1.22)
    ax_b.set_xticks(xb2); ax_b.set_xticklabels([lb for _, lb, _, _ in oos_items], fontsize=6.30)
    ax_b.tick_params(axis="y", labelsize=6.35)
    ax_b.set_xlim(-0.55, 4.75)
    ax_b.set_ylim(-23.5, 36.5)
    ax_b.set_yticks([-20, -10, 0, 10, 20, 30])
    ax_b.set_title("Pre-registered 40 unseen BCN histories (frozen 0% model)", fontsize=6.55, pad=4)

    # Export mechanism contrasts, Fieller CIs, noisy confusion counts & all 20-history paired vectors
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
    con_clean = {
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
        add_sr(fn, rows, "3a_full_policy", ck, sx, sy, slo, shi, saux, unit="veh_h_per_shift")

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
            if ck_v25 in ("Cond_Gated_minus_Aug_IPW20", "Cancel_Only_minus_Aug_IPW20"):
                saux.append(f"P_W={sd2['wilcoxon_p_sci']};nz={sd2['wilcoxon_n_nonzero']};lag_sat={dg2['n_cancelled_lagged_obs_up_rho_ge_065']}/{dg2['n_cancelled_preact_probes']};nz_dG={dg2['n_cancelled_nonzero_exec_green_delta_vs_P']}")
            else:
                saux.append(f"P_W={sd2['wilcoxon_p_sci']};nz={sd2['wilcoxon_n_nonzero']}")
        add_sr(fn, rows, "3a_mechanism_decomp", con_clean[ck_v25], sx, sy, slo, shi, saux, unit="veh_h_per_shift")

    for st_o in ("bcn1875_b0_oos", "bcn1875_b20_oos"):
        pc_o = v25_2["strata"][st_o]["paired_contrasts_20hist"]
        o_keys = list(pc_o.keys())
        add_sr(
            fn, rows, "3b_oos_transfer", f"{st_o}_contrasts",
            [con_clean.get(k, k) for k in o_keys],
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
        f_lbls.append(flb); f_pts.append(float(fd["point_pct"]))
        f_los.append(float(fd["ci95_fieller_pct"][0]) if fd.get("bounded") else None)
        f_his.append(float(fd["ci95_fieller_pct"][1]) if fd.get("bounded") else None)
        f_auxs.append(f"bounded={fd.get('bounded', False)}")
    add_sr(fn, rows, "3a_fieller_recovery", "probing_surcharge_recovery_pct", f_lbls, f_pts, f_los, f_his, f_auxs, unit="percent")
    dg_n0 = v25_2["strata"]["bcn1875_b0_oos"]["arm_diagnostics"]["Cond_PreAct_SensorNoise_IPW20"]
    sc_n0 = dg_n0["sensor_s1_confusion_counts"]
    add_sr(
        fn, rows, "3b_noisy_sensor_confusion", "bcn0_oos_s1_alert_sensor_counts",
        ["TP_preact", "FN_lag_missed", "FN_missed", "TN_unresolved", "FP_with_true_y0"],
        [int(sc_n0.get("TP_preact", 0)), int(sc_n0.get("FN_lag_missed", 0)), int(sc_n0.get("FN_missed", 0)), int(sc_n0.get("TN_unresolved", 0)), int(dg_n0.get("sensor_fp_with_true_pi0_zero", 0))],
        auxs=[f"total_s1={dg_n0['n_singleton_1_alerts']};cancelled={dg_n0['n_cancelled_preact_probes']}"] * 5,
        unit="singleton_alerts",
    )

    for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
        v20 = v25_1["strata"][st]["per_history_20_vectors"]["total_shift_mean_vehh"]
        tids = [f"h{i:02d}" for i in range(1, 21)]
        for ak_v, vals_v in v20.items():
            add_sr(fn, rows, f"3a_hist20_all_arms_{st}", arm_clean.get(ak_v, ak_v), tids, vals_v, unit="veh_h_per_shift")
    for st_o in ("bcn1875_b0_oos", "bcn1875_b20_oos"):
        v20_o = v25_2["strata"][st_o]["per_history_20_vectors"]["total_shift_mean_vehh"]
        tids_o = [f"h{i:02d}" for i in range(21, 41)]
        for ak_v, vals_v in v20_o.items():
            add_sr(fn, rows, f"3b_hist20_all_arms_{st_o}", arm_clean.get(ak_v, ak_v), tids_o, vals_v, unit="veh_h_per_shift")

    # ------------------------------------------------------------------
    # 3c (Bottom-Left): Full-policy shift delay vs fixed timing (all 6 arms)
    # ------------------------------------------------------------------
    ax_c = fig.add_subplot(gs[1, 0])
    mod.panel_tag(ax_c, "c", dx=-0.18, dy=1.08)
    _clean_ax(ax_c, grid_axis="y")
    for xd_div in (0.5, 1.5):
        ax_c.axvline(xd_div, color="#E2E8F0", lw=0.75, ls=":", zorder=0)
    nice_st = {"slc_b0": "SLC 0%", "slc_b20": "SLC 20%", "bcn1875_b0": "BCN 0%"}
    elig = list(c1b["strata"].keys())
    arms_3c = [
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
    for ai, (ak, albl, acol, src) in enumerate(arms_3c):
        off = (ai - 2.5) * bwc
        vs, los, his, aux_c = [], [], [], []
        for st in elig:
            if st == "slc_b0" and ak == "ExAnte_NetBenefit":
                vectors = v25_1["strata"][st]["per_history_20_vectors"]["total_shift_mean_vehh"]
                fixed = np.asarray(vectors["Baseline_Fixed"])
                paired = c1b["strata"][st]["direct_paired_arm_contrasts_n20"]
                a_minus_e = paired["Always_Meter__minus__ExAnte_NetBenefit"]["unit_diffs"]
                delta = np.asarray(vectors["Always_Meter"]) - fixed - a_minus_e
                mean = float(np.mean(delta))
                scale = 100.0 / np.mean(fixed)
                half_width = 2.093024054408263 * np.std(delta, ddof=1) / np.sqrt(len(delta))
                vs.append(mean * scale); los.append((mean - half_width) * scale); his.append((mean + half_width) * scale)
                aux_c.append(f"diff_vehh={mean:.6f}")
                x_ex = elig.index(st) + off
                ax_c.annotate(
                    f"{mean:.2f} veh-h\n({mean * scale:.2f}%)",
                    xy=(x_ex, 0), xytext=(x_ex + 0.09, 15),
                    ha="center", fontsize=6.30, color=acol, fontweight="bold",
                    arrowprops=dict(arrowstyle="->", color=acol, lw=0.70),
                )
            elif src == "v12":
                ts = c1b["strata"][st]["arms"][ak]["traj_n20_all"]
                vs.append(float(ts["pct_mean"])); los.append(float(ts["pct_t_ci95"][0])); his.append(float(ts["pct_t_ci95"][1]))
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
        add_sr(fn, rows, "3c", arm_clean.get(ak, ak), elig, vs, los, his, aux_c, unit="pct_shift_vs_fixed")

    slc20_i = elig.index("slc_b20")
    ex_ante_hi = c1b["strata"]["slc_b20"]["arms"]["ExAnte_NetBenefit"]["traj_n20_all"]["pct_t_ci95"][1]
    ax_c.annotate(
        "Always − Ex-ante:\n−180.9 veh-h ($\\mathit{P}=0.004$)",
        xy=(slc20_i - 1.5 * bwc, ex_ante_hi + 1.0), xytext=(slc20_i - 0.36, 35.5),
        ha="center", fontsize=6.30, color=mod.C_CORAL, fontweight="bold",
        arrowprops=dict(arrowstyle="->", color=mod.C_CORAL, lw=0.70),
    )
    ax_c.set_ylim(-50, 49)
    ax_c.set_xticks(xc); ax_c.set_xticklabels([f"{nice_st.get(s, s)}\n(n=20)" for s in elig], fontsize=6.25)
    ax_c.tick_params(axis="y", labelsize=6.25)
    ax_c.set_ylabel("Delay change vs fixed (%)", fontsize=6.6)
    ax_c.set_title("Full-policy shift delay (n=20)", fontsize=6.65, pad=4)
    ax_c.legend(loc="lower right", ncol=2, frameon=False,
                fontsize=6.25, handlelength=0.9, columnspacing=0.45, handletextpad=0.3)

    # ------------------------------------------------------------------
    # 3d (Bottom-Right): BCN 0% direct paired approach contrasts (G-P, P-C, G-A)
    # ------------------------------------------------------------------
    ax_d = fig.add_subplot(gs[1, 1])
    mod.panel_tag(ax_d, "d", dx=-0.20, dy=1.08)
    _clean_ax(ax_d, grid_axis="x")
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

    add_sr(
        fn, rows, "3d_vs_fixed_direct", "preact_gated_probing",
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
                    ax_d.text(lo - 0.95, yi + dy_p, f"{mv:+.1f}", ha="right", va="center", fontsize=6.30, color=col_p, fontweight="bold")
                else:
                    ax_d.text(hi + 0.95, yi + dy_p, f"{mv:+.1f}", ha="left", va="center", fontsize=6.30, color=col_p, fontweight="bold")
            sx.append(f"{ck}__{pair_key}"); sy.append(mv); slo.append(lo); shi.append(hi)
            saux.append(f"approach={ck};pair={pair_key};ci_method=bonferroni_4class;marg_t19=[{mg[0]:+.4f},{mg[1]:+.4f}];{test_aux}")
        add_sr(fn, rows, "3d_direct_paired", f"bcn_{pair_key}", sx, sy, slo, shi, saux, unit="veh_h_per_shift_sim95_bonf")

    ax_d.set_yticks(yd); ax_d.set_yticklabels([lb for _, lb in cls_ord], fontsize=6.25)
    ax_d.invert_yaxis()
    ax_d.set_xlim(-17.8, 37.5)
    ax_d.tick_params(axis="x", labelsize=6.25)
    ax_d.set_xlabel("Full-policy paired diff. (veh-h/shift; sim. 95% CI)", fontsize=6.45)
    ax_d.set_title("BCN 0% approach contrasts ($n=20$)", fontsize=6.65, pad=4)
    ax_d.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.95, edgecolor="#E2E8F0", fontsize=6.25)

    fig.subplots_adjust(left=0.095, right=0.985, top=0.935, bottom=0.085)
    mod.save_fig(fig, "Fig3")
    mod.save_csv(fn, rows)
