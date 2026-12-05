#!/usr/bin/env python3
"""Programmatically assemble paper/supplementary_information_v9.md from verified v8 SI
+ Supplementary Note 6 (40-city real-OSM dual-scale morphology table)
+ Supplementary Note 7 (1,000-run dynamic multi-event closed-loop SUMO validation table)."""

from __future__ import annotations

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SI8 = ROOT / "paper" / "supplementary_information_v8.md"
SI9 = ROOT / "paper" / "supplementary_information_v9.md"
OSM_JSON = ROOT / "artifacts/remote_evidence/v9_elevation_20261205/v9_global_40city_osm_morphology.json"
CL_JSON = ROOT / "artifacts/remote_evidence/v9_elevation_20261205/v9_dynamic_closed_loop_master_summary.json"


def main() -> int:
    si8 = SI8.read_text(encoding="utf-8")
    om = json.loads(OSM_JSON.read_text(encoding="utf-8"))

    lines = [
        "",
        "## Supplementary Note 6: Global 40-city real OpenStreetMap dual-scale arterial morphology atlas",
        "",
        "To project our three-city microscopic SUMO holding-horizon law (Regime I short-block $L < 140$ m; Regime II intermediate $140 \\le L < 260$ m; Regime III wide-block $L \\ge 260$ m) onto global urban street networks, we extracted topologically simplified arterial road graphs (`trunk`, `primary`, `secondary`, `tertiary` and links) across 40 major urban cores (`4.0 km` $\\times$ `4.0 km` = 16 km$^2$) spanning six continents. Divided-carriageway intersections within 25 m were consolidated via spatial union-find, degree-2 chains were traversed continuously across OpenStreetMap way-ID splits ($40 \\le L \\le 1{,}500$ m), and degree-1 crop-box boundary stubs were excluded strictly, yielding `12,803` all-arterial interior blocks ($L_{\\mathrm{all}}$) and `6,669` major primary/secondary arterial blocks ($L_{\\mathrm{major}}$). This atlas is strictly a geometric projection of the three-city operating law rather than 40 city-specific microsimulations; note that Johannesburg contains only 4 interior major-arterial blocks inside its 16-km$^2$ central crop (`39` all-arterial blocks), so its $L_{\\mathrm{major}}$ median reflects sparse primary-arterial spacing.",
        "",
        "| City | Region | $N_{\\mathrm{all}}$ | $L_{\\mathrm{all}}$ (m) | Reg. (all) | $N_{\\mathrm{maj}}$ | $L_{\\mathrm{maj}}$ (m) | $T_{\\mathrm{clr}}$ (s) | Reg. (maj) |",
        "|---|---|---:|---:|---|---:|---:|---:|---|",
    ]
    for c in sorted(om["cities"], key=lambda x: (x["region"], -x["major_arterial_crossings"]["median_L_m"])):
        a, m = c["all_arterial_crossings"], c["major_arterial_crossings"]
        anc = " (SUMO)" if c["sumo_anchor"] else ""
        ra = a["dominant_regime"].replace("Regime_", "R-").replace("_ShortBlock", "").replace("_Intermediate", "").replace("_WideBlock", "")
        rm = m["dominant_regime"].replace("Regime_", "R-").replace("_ShortBlock", "").replace("_Intermediate", "").replace("_WideBlock", "")
        lines.append(f"| {c['name']}{anc} | {c['region']} | {a['n_blocks']} | {a['median_L_m']:.1f} | {ra} | {m['n_blocks']} | {m['median_L_m']:.1f} | {m['t_clr_s_w40']:.1f} | {rm} |")

    lines.extend([
        "",
        "### 6.1 Regional morphology summary across six continents",
        "",
        "| World region | Cities | All median $L$ (m) | All R-I / R-II / R-III | Major median $L$ (m) | Major R-I / R-II / R-III |",
        "|---|---:|---:|---|---:|---|",
    ])
    for reg in ("Europe", "Oceania", "North America", "Latin America", "Asia", "Africa & ME"):
        r = om["regional_summary"][reg]
        lines.append(
            f"| {reg} | {r['n_cities']} | {r['all_median_L_m']:.1f} | "
            f"{100*r['all_mean_R1']:.1f}% / {100*r['all_mean_R2']:.1f}% / {100*r['all_mean_R3']:.1f}% | "
            f"{r['major_median_L_m']:.1f} | "
            f"{100*r['major_mean_R1']:.1f}% / {100*r['major_mean_R2']:.1f}% / {100*r['major_mean_R3']:.1f}% |"
        )

    lines.extend([
        "",
        "## Supplementary Note 7: End-to-end dynamic multi-event closed-loop SUMO validation (1,000 runs)",
        "",
    ])
    if CL_JSON.exists():
        cl = json.loads(CL_JSON.read_text(encoding="utf-8"))
        au = cl["manifest_and_safety_audit"]
        lines.extend([
            f"We executed `{au['n_runs_total']:,}` continuous 5,400-s (90-min) real OpenStreetMap Salt Lake City `700 East` operational shifts (100 paired shift seeds $\\times$ 5 trigger architectures $\\times$ 2 control modes = 3,000 operational alert episodes at $t = 450, 1{{,}}950, 3{{,}}450$ s). Safety and conservation checks confirmed `{au['n_duplicate_keys']}` duplicates, `{au['global_teleports_total']}` teleports, `{au['global_safety_violations_total']}` signal-safety violations, `{au['global_max_cont_green_violation_count']}` continuous maximum-green violations (max observed `{au['global_max_cont_green_observed']}` / 86 s), `{au['global_collisions_total']}` collisions, and exact decoupled demand-hash invariance across all five policies on every shift.",
            "",
            "| Control mode | Trigger architecture | Realized trig. / TP / FP (PPV) | Shift delay (veh-h) | vs Fixed (veh-h/alert) [95% CI] | Perm. $P$ |",
            "|---|---|---|---:|---|---:|",
        ])
        mode_labels = {
            "bypass20_fixedhold": "SLC 20% byp. FixedHold",
            "nobypass_dir_sawh": "SLC 0% byp. SA-WH Dir.",
        }
        pol_labels = [
            ("Baseline_Fixed_NeverMeter", "Baseline fixed (never meter)"),
            ("Uncalibrated_AlwaysMeter", "Uncalibrated always-meter"),
            ("NoAbstain_ActOn_1_or_01", "No abstention ({1} U {0,1})"),
            ("Conformal_Abstain_Singleton1", "Conformal abstain ({1} only)"),
            ("Oracle_PerfectForesight", "Oracle perfect foresight"),
        ]
        for mk, ml in mode_labels.items():
            pm = cl["by_control_mode"][mk]["policies"]
            for idx, (pk, pl) in enumerate(pol_labels):
                p = pm[pk]
                vs = p["vs_baseline_fixed"]
                ppv_s = f"{100*p['realized_ppv']:.1f}%" if p["realized_ppv"] is not None else "—"
                mcol = f"**{ml}**" if idx == 0 else ""
                ci = vs["diff_ci95_vehh_per_alert"]
                lines.append(
                    f"| {mcol} | {pl} | {p['total_triggers']} / {p['total_tp']} / {p['total_fp']} ({ppv_s}) | "
                    f"{p['mean_common_od_vehh_per_shift']:.2f} | "
                    f"{vs['mean_diff_vehh_per_alert']:+.2f} [{ci[0]:+.2f}, {ci[1]:+.2f}] | "
                    f"{vs['paired_perm_p']:.4g} |"
                )
        lines.extend([
            "",
            "### 7.1 Direct paired shift-level contrasts, robust medians, normal-shift savings and tipping tail",
            "",
            "| Control mode | Direct paired comparison | Median diff (veh-h/shift) [95% CI] | Mean diff (veh-h/shift) [95% CI] | Win frac | Wilcoxon $P$ | Perm. $P$ |",
            "|---|---|---:|---:|---:|---:|---:|",
        ])
        import numpy as np
        from scipy.stats import wilcoxon
        rng = np.random.default_rng(20261205)
        for mk, ml in mode_labels.items():
            dc = cl["by_control_mode"][mk]["direct_paired_comparisons"]
            sh = cl["by_control_mode"][mk]["all_shifts_compact"]
            c_arr = np.array([s["conformal_vehh"] for s in sh], dtype=float)
            a_arr = np.array([s["always_vehh"] for s in sh], dtype=float)
            n_arr = np.array([s["no_abstain_vehh"] for s in sh], dtype=float)
            for ck, clbl, ref_arr in (
                ("Conformal_vs_Uncalibrated_AlwaysMeter", "Conformal {1} vs Always-meter", a_arr),
                ("Conformal_vs_NoAbstain_ActOn_1_or_01", "Conformal {1} vs No abstention", n_arr),
            ):
                v = dc[ck]
                diff = c_arr - ref_arr
                idx = rng.integers(0, len(diff), size=(10000, len(diff)))
                mci = np.quantile(np.median(diff[idx], axis=1), [0.025, 0.975])
                nz = diff[np.abs(diff) > 1e-9]
                wp = float(wilcoxon(nz).pvalue) if len(nz) > 0 else 1.0
                ds = v["diff_ci95_vehh_per_shift"]
                lines.append(
                    f"| {ml} | {clbl} | {float(np.median(diff)):+.2f} [{mci[0]:+.2f}, {mci[1]:+.2f}] | "
                    f"{v['mean_diff_vehh_per_shift']:+.2f} [{ds[0]:+.2f}, {ds[1]:+.2f}] | "
                    f"{100*v['win_frac_strict']:.1f}% | {wp:.3e} | {v['paired_perm_p']:.4g} |"
                )
        lines.extend([
            "",
            "Across the 82 incident-free shifts (0 tipping events across all policies), conformal `{1}` abstention reduces routine false-alarm burden by **91.3%** under `20%` bypass (`+44.51` to `+3.88` veh-h/shift; 100% win vs always-meter) and **90.7%** under `0%` bypass (`+29.07` to `+2.71` veh-h/shift; 100% win vs always-meter). Across all 100 shifts, catastrophic gridlock-tipping counts (`>500` veh-h/shift) are `6` (baseline), `8` (always-meter), `6` (no-abstention), `5` (conformal `{1}`), and `5` (oracle) under `20%` bypass, versus `5`, `3`, `4`, `7`, and `7` under `0%` bypass—demonstrating that prolonged 420–480 s blockages without spatial diversion create a heavy-tailed bistable tipping hazard even under oracle foresight.",
        ])
    else:
        lines.append("Pending final dynamic closed-loop master summary.")

    # Note also update SI Note 4 Barcelona demand provenance sentence cleanly!
    si_text = si8.replace(
        "All delay values report finite-horizon Common-OD excess travel time",
        "Salt Lake City (1,396.5 veh h$^{-1}$) and Paris (869.8 veh h$^{-1}$) use field-measured municipal corridor volumes, whereas out-of-sample Barcelona Eixample pairs real OpenStreetMap Cerdà geometry with synthetically calibrated peak arterial demand (1,350 veh h$^{-1}$). All delay values report finite-horizon Common-OD excess travel time",
    )
    SI9.write_text(si_text.rstrip() + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {SI9} ({SI9.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
