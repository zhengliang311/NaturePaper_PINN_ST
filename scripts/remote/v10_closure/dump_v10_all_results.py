#!/usr/bin/env python3
"""Print complete, zero-spin numerical readout of all v10.0 server-computed summaries
and export `manifests/v10_scheduleurm_job_ledger.json`."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"

# 1. Export scheduleurm ledger for all v10_closure tasks
q = json.load(open(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json", encoding="utf-8"))
v10_tasks = [t for t in q.get("tasks", []) if t.get("project") == "v10_closure"]
ledger = {
    "n_total_submitted_records": len(v10_tasks),
    "status_counts_in_queue_snapshot": dict(Counter(t.get("status") for t in v10_tasks)),
    "note": "Includes 3 orphaned pid=None launching tasks (t44573, t44594, t44633) superseded by completed retries (t44694, t44695, t44696), 2 V10-1 r1 tasks superseded by r2 (t44684, t44685), and 1 d0_fa_b1 baseline superseded by t44729. All 153 HPC shards (5,420 runs) and 3 gpu2 empirical summaries verified by exact set-equality manifest checks.",
    "tasks": [
        {
            "id": t["id"], "signature": t.get("signature"), "status": t.get("status"),
            "node": t.get("node"), "exit_code": t.get("exit_code"), "pid": t.get("pid"),
        }
        for t in sorted(v10_tasks, key=lambda x: x["id"])
    ],
}
(EV10 / "manifests/v10_scheduleurm_job_ledger.json").write_text(json.dumps(ledger, indent=2), encoding="utf-8")

st = json.loads((EV10 / "v10_master_statistics.json").read_text(encoding="utf-8"))

print("=== 0. V9 READ-ONLY AUDIT (UNIT-CORRECTED!) ===")
v9 = st["v9_closed_loop_readonly_audit"]
print("runs:", v9["manifest"]["observed"], "dh_ok:", v9["demand_hash_invariant"], "tel:", v9["teleports_total"], "col:", v9["collisions_total"])
for m, sm in v9["unit_corrected_vs_baseline"].items():
    print(f"  MODE {m}:")
    for pol, v in sm.items():
        ps = v["per_shift_vehh"]
        pa = v["per_alert_slot_div3_vehh"]
        print(f"    {pol:30s}: shift mean={ps['diff_mean']:+7.2f} {ps['diff_mean_pct_boot_95ci']} med={ps['diff_median']:+7.2f} | alert mean={pa['diff_mean']:+6.2f} {pa['diff_mean_pct_boot_95ci']} | >500={v['n_gt_500_vehh']}/{v['base_n_gt_500_vehh']}")

print("\n=== 1. V10-2A TRUE MOVEMENT-LEVEL VARAIYA (2013 EQ. 21) & GREGOIRE (2015 ALG. 1) ===")
r2 = st["v10_r2"]
print("R2 total:", r2["manifest"]["observed"], "col:", r2["collisions_total"], "tel:", r2["teleports_total"], "sv:", r2["safety_violations_total"])
for scen, sms in r2["v10_2a_movement_level_pressure"].items():
    for sm, d in sms.items():
        print(f"  {scen} | {sm} (base={d['baseline_pos_excess_mean_vehh']:.2f} veh-h, signed={d['baseline_signed_excess_mean_vehh']:.2f}):")
        for pol, pv in d["policies"].items():
            px = pv["pos_excess_vehh"]
            print(f"    {pol:38s}: {px['pct_change_of_mean']:+7.2f}% {px['pct_change_pct_boot_95ci']}  diff={px['diff_mean']:+7.2f}  win={px['win_rate_lt_base']*100:5.1f}%  p_wil={px['wilcoxon_two_sided_p']}  maxG={pv['max_cont_green_zone']} col={pv['collisions_total']}")

print("\n=== 2. V10-2B BASELINE SPILLBACK BY DURATION & MATCHED-POLICY PPV* ===")
for sm, v in r2["v10_2b_baseline_spillback_by_duration"].items():
    print(f"  {sm:12s}: dur={v['inc_dur_s']:3d}s byp={v['bypass_frac']:.2f} div={v['div_on']} base={v['base_mean_vehh']:6.2f} max_crit_rho={v['mean_max_crit_rho']:.3f} spill>=0.65={v['n_spill_ge_065']}/{v['n_seeds']}")
for bt, arms in r2["v10_2b_matched_policy_ppv"].items():
    print(f"  BYPASS {bt}:")
    for ak, av in arms.items():
        tp = av["tp_d360_vs_base_vehh"]
        print(f"    {ak:28s}: TP d360={tp['pct_change_of_mean']:+6.2f}% ({tp['diff_mean']:+7.2f} veh-h, CI {tp['diff_mean_pct_boot_95ci']}, G_TP={av['g_tp_mean_saved_vehh']:+.2f})")
        for nl in ("dur0_incident_free_matched_div", "dur0_incident_free_no_div", "dur120_real_short_incident", "dur180_real_short_incident"):
            nv = av["neg_regimes"][nl]
            print(f"      {nl:32s}: C_FP={nv['c_fp_mean_added_vehh']:+6.2f}  PPV*={nv['ppv_star_pct']}% (CI {nv['ppv_star_pct_boot_95ci']}, {nv['ppv_star_status']})  CA_always={nv['illustrative_ca_always_ev_vehh']:+.2f}  CA_s1={nv['illustrative_ca_single1_ev_per_acted_vehh']:+.2f}")

print("\n=== 3. V10-3 SAME-TARGET, SAME-CLOCK ONLINE BRIDGE (200 HELD-OUT TEST REAL INCIDENTS) ===")
r3 = st["v10_r3_same_clock_bridge"]
print("R3 total C1/C3:", r3["manifests"]["c1"]["observed"], r3["manifests"]["c3_single_incident"]["observed"], "col:", r3["collisions_total"])
print("Causal exit lag:", r3["causal_exit_lag_audit"])
print("Same-target empirical PPV*:", r3["same_target_empirical_ppv_star"])
fc = r3["forecast_and_aci"]
print("LR discrimination:", fc["discrimination_and_calibration"]["logreg_l2"])
print("GBDT discrimination:", fc["discrimination_and_calibration"]["gbdt_stumps"])
for ck in ("static_mondrian_g00", "delayed_aci_ref_g02", "delayed_aci_ref_g05", "delayed_aci_action_censored_g02"):
    cv = fc["conformal_variants_logreg"][ck]
    print(f"  Conformal {ck:32s}: ALL cov={cv['overall']['marginal_coverage']:.3f}/pos={cv['overall']['pos_coverage']:.3f}/neg={cv['overall']['neg_coverage']:.3f} s1={cv['overall']['frac_single_1']:.3f} ppv={cv['overall']['ppv_single_1']} emp={cv['overall']['frac_empty']:.3f} | NOM pos={cv['test_nominal']['pos_coverage']:.3f} | SURGE pos={cv['test_surge_15pct']['pos_coverage']:.3f}")

print("\n--- V10-3 2x2 CAUSAL-EXIT COUNTERFACTUALS (ALL 200 / Y=0 140 / Y=1 60) ---")
for cell in ("b0_FixedHold_Causal", "b0_SA_WH_Dir_Causal", "b20_FixedHold_Causal", "b20_SA_WH_Dir_Causal", "b0_SA_WH_Dir_OracleExit", "b20_FixedHold_OracleExit"):
    cd = r3["factorial_2x2_single_incident_200"][cell]
    print(f"  CELL {cell}:")
    for rn in ("Always_Meter", "NoAbstain_AllNonZero_ACI", "Static_Mondrian_1", "Delayed_ACI_Ref_g02_1", "Delayed_ACI_ActionCensored_g02_1", "EqualRate_Prob_Cal", "EqualRate_Prob_MatchedTest", "LabelOracle_SameRule"):
        sa = cd[rn]["slices"]["all_200"]
        s0 = cd[rn]["slices"]["y0_real_nonprop"]
        s1 = cd[rn]["slices"]["y1_real_prop"]
        vb = sa["vs_baseline_pos_vehh"]
        va = sa["vs_always_meter_pos_vehh"]
        print(f"    {rn:33s} act={sa['n_acted']:3d} ppv={str(sa['ppv']):>6s} | ALL vs base={vb['diff_mean']:+6.2f} {vb['diff_mean_pct_boot_95ci']} ({vb['pct_change_of_mean']:+6.2f}%, med={vb['diff_median']:+5.2f}) | vs Always={va['diff_mean']:+6.2f} p={va['wilcoxon_two_sided_p']} | Y0={s0['vs_baseline_pos_vehh']['diff_mean']:+5.2f} | Y1={s1['vs_baseline_pos_vehh']['diff_mean']:+6.2f}")
    h2h = cd["head_to_head_all_200"]
    print(f"      H2H ACI vs EqRate_MatchedTest: diff={h2h['aci_ref_g02_vs_eqrate_matched_test']['diff_mean']:+.3f} {h2h['aci_ref_g02_vs_eqrate_matched_test']['diff_mean_pct_boot_95ci']} p_wil={h2h['aci_ref_g02_vs_eqrate_matched_test']['wilcoxon_two_sided_p']}")
    print(f"      H2H ACI vs Static_Mondrian:    diff={h2h['aci_ref_g02_vs_static_mondrian']['diff_mean']:+.3f} {h2h['aci_ref_g02_vs_static_mondrian']['diff_mean_pct_boot_95ci']}")

print("\n--- V10-3 MOVEMENT-LEVEL MP ON SAME 200 INCIDENTS ---")
for k, v in r3["movement_mp_200"].items():
    a = v["all_200_vs_base"]
    print(f"  {k:20s}: ALL={a['diff_mean']:+7.2f} ({a['pct_change_of_mean']:+6.2f}%, CI {a['pct_change_pct_boot_95ci']}) | Y0={v['y0_vs_base']['diff_mean']:+6.2f} | Y1={v['y1_vs_base']['diff_mean']:+6.2f}")

print("\n--- V10-3 PURE UNCONFOUNDED 2x2 FACTORIAL CONTRASTS ---")
for tr in ("Always_Meter", "Delayed_ACI_Ref_g02_1", "LabelOracle_SameRule"):
    print(f"  TRIGGER {tr}:")
    for k, v in r3["pure_2x2_factorial_contrasts"][tr].items():
        print(f"    {k:50s}: mean={v['diff_mean']:+7.2f} {v['diff_mean_pct_boot_95ci']} p_wil={v['wilcoxon_two_sided_p']}")

print("\n=== 4. V10-3 CONTINUOUS 90-MIN (5,400-s) LIVE-PREDICTOR MULTI-EVENT SHIFTS (720 RUNS) ===")
sh = r3["continuous_90min_live_shifts"]
print("SH runs:", sh["manifest"]["observed"], "col:", sh["collisions_total"], "tel:", sh["teleports_total"])
for ck, tps in sh["cells_2x2"].items():
    print(f"  CELL {ck}:")
    for tp, sls in tps.items():
        a = sls["all_40"]
        ps = a["per_shift_vs_base_vehh"]
        pi = a["per_incident_div3_vs_base_vehh"]
        pa = a["per_shift_vs_always_vehh"]
        print(f"    {tp:18s} acted={a['n_acted_total']:3d}/120 | shift={ps['diff_mean']:+7.2f} {ps['diff_mean_pct_boot_95ci']} med={ps['diff_median']:+6.2f} | inc={pi['diff_mean']:+6.2f} | vsAlw={pa['diff_mean']:+7.2f} med={pa['diff_median']:+6.2f} win={pa['win_rate_lt_base']*100:5.1f}% p={pa['wilcoxon_two_sided_p']} | >300={a['n_gt_300_vehh']}/{a['base_n_gt_300_vehh']} >500={a['n_gt_500_vehh']}/{a['base_n_gt_500_vehh']} endHalt={a['mean_end_halted_zone']:.1f} arr10m={a['mean_last_10min_arrived']:.0f}")

print("\n=== 5. V10-1C 40-CITY BOEING REGIONAL SUMMARY ===")
om = json.loads((EV10 / "v10_r1_40city_boeing_morphology.json").read_text(encoding="utf-8"))
for reg, rv in om["regional_summary"].items():
    print(f"  {reg:15s} (n={rv['n_cities']}): all_med={rv['all_city_median_of_medians_L_m']:5.1f}m eq_R1={rv['all_city_equal_weight_shares']['lt_140m']*100:4.1f}% pool_R1={rv['all_block_pooled_shares']['lt_140m']*100:4.1f}% | maj_med={rv['major_city_median_of_medians_L_m']:5.1f}m eq_R3={rv['major_city_equal_weight_shares']['ge_260m']*100:4.1f}% pool_R3={rv['major_block_pooled_shares']['ge_260m']*100:4.1f}%")
