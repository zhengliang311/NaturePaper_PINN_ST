#!/usr/bin/env python3
"""Print extra V10-3 subgroups, shift slices, and 40-city Boeing exact JSON keys."""
from __future__ import annotations
import json
from pathlib import Path

EV10 = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\remote_evidence\v10_closure_20261205")
st = json.loads((EV10 / "v10_master_statistics.json").read_text(encoding="utf-8"))
r3 = st["v10_r3_same_clock_bridge"]
print("--- V10-3 Single-inc baseline means ---")
for cell in ("b0_SA_WH_Dir_Causal", "b20_SA_WH_Dir_Causal", "b0_FixedHold_Causal", "b20_FixedHold_Causal"):
    s = r3["factorial_2x2_single_incident_200"][cell]["Delayed_ACI_Ref_g02_1"]["slices"]["all_200"]["vs_baseline_pos_vehh"]
    print(cell, "base=", s["base_mean"], "aci=", s["treat_mean"], "pct=", s["pct_change_of_mean"], s["pct_change_pct_boot_95ci"])
print("--- V10-3 Subgroups b0_SA_WH_Dir_Causal Delayed_ACI_Ref_g02_1 ---")
for k, v in r3["factorial_2x2_single_incident_200"]["b0_SA_WH_Dir_Causal"]["Delayed_ACI_Ref_g02_1"]["subgroups_all_200_pos_vehh"].items():
    print(f"  {k:18s}: diff={v['diff_mean']:+7.2f} {v['diff_mean_pct_boot_95ci']} ({v['pct_change_of_mean']:+.2f}%)")
print("--- V10-3 Subgroups b20_SA_WH_Dir_Causal Always_Meter ---")
for k, v in r3["factorial_2x2_single_incident_200"]["b20_SA_WH_Dir_Causal"]["Always_Meter"]["subgroups_all_200_pos_vehh"].items():
    print(f"  {k:18s}: diff={v['diff_mean']:+7.2f} {v['diff_mean_pct_boot_95ci']} ({v['pct_change_of_mean']:+.2f}%)")
print("--- V10-3 Continuous shift base means & nominal vs surge ---")
sh = r3["continuous_90min_live_shifts"]["cells_2x2"]
for ck in ("b0_SA_WH_Dir", "b20_SA_WH_Dir", "b0_FixedHold", "b20_FixedHold"):
    for sl in ("all_40", "nominal_20", "surge_20"):
        lc = sh[ck]["Live_Conformal_1"][sl]["per_shift_vs_base_vehh"]
        al = sh[ck]["Always_Meter"][sl]["per_shift_vs_base_vehh"]
        print(f"  {ck:14s} {sl:10s}: base={lc['base_mean']:7.1f} | Conf={lc['diff_mean']:+7.1f} {lc['diff_mean_pct_boot_95ci']} ({lc['pct_change_of_mean']:+.1f}%) | Alw={al['diff_mean']:+7.1f} {al['diff_mean_pct_boot_95ci']} ({al['pct_change_of_mean']:+.1f}%)")
print("--- V10-1C Boeing sample city & global keys ---")
om = json.loads((EV10 / "v10_r1_40city_boeing_morphology.json").read_text(encoding="utf-8"))
print("city0 major keys:", om["cities"][0]["major_arterial_crossings"])
print("city0 sig keys:", om["cities"][0]["mapped_signal_spacing"])
print("global_summary:", om["global_summary"])
print("top/bot major L:", [(c["name"], c["all_arterial_crossings"]["median_L_m"], c["mapped_signal_spacing"]["median_L_m"], c["major_arterial_crossings"]["median_L_m"]) for c in sorted(om["cities"], key=lambda x: x["major_arterial_crossings"]["median_L_m"])[:5]])
print("top5 major L:", [(c["name"], c["all_arterial_crossings"]["median_L_m"], c["mapped_signal_spacing"]["median_L_m"], c["major_arterial_crossings"]["median_L_m"]) for c in sorted(om["cities"], key=lambda x: -x["major_arterial_crossings"]["median_L_m"])[:6]])
print("insuff sig:", [c["name"] for c in om["cities"] if c["mapped_signal_spacing"].get("dominant_band") == "Insufficient" or c["mapped_signal_spacing"]["n_blocks"] < 5])
print("v9 aux 82 noinc:", st["v9_closed_loop_readonly_audit"]["unit_corrected_vs_baseline"]["bypass20_fixedhold"]["Conformal_Abstain_Singleton1"]["per_shift_vehh"]["diff_mean_pct_boot_95ci"])
