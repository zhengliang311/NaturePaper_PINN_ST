#!/usr/bin/env python3
"""Inspect ALL V8-3 faithful original baselines, movement-safe directional, H2->H3 coupling, and zero-tuning Barcelona Eixample results!"""
import json
from pathlib import Path

EV = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\remote_evidence\v8_audit_20261205")
d = json.loads((EV / "v8_r3_faithful_sumo_master_summary.json").read_text(encoding="utf-8"))
print("=== MANIFEST & SAFETY AUDIT ===")
print(json.dumps(d["manifest_integrity_audit"], indent=2))

for bkey, b in sorted(d["results_by_bucket"].items()):
    print(f"\n=== {bkey} ===")
    for p, pd in sorted(b["policies"].items()):
        c = pd["common_od_vs_baseline"]
        print(f"  {p:34s}: OD={pd['mean_common_od_delay_vehh']:6.2f} veh-h ({c['ens_pct']:+6.2f}% [{c['ens_pct_ci95'][0]:+6.2f}, {c['ens_pct_ci95'][1]:+6.2f}], win={c['win_frac']:.2f}) | unent={pd['mean_unentered_veh']:5.1f} unfin={pd['mean_unfinished_veh']:5.1f} | lock={pd['crit_lockup_pct_mean']:5.2f}% | maxG={pd['max_link_cont_green_zone']}/{pd['g_max_zone']} | raw_rho={pd['max_raw_rho_observed']:.3f} clip={pd['n_rho_clipped_total']}")
    if b["direct_paired_comparisons"]:
        print("  DIRECT PAIRED:")
        for dk, dv in sorted(b["direct_paired_comparisons"].items()):
            print(f"    {dk:48s}: {dv['ens_pct']:+6.2f}% [{dv['ens_pct_ci95'][0]:+6.2f}, {dv['ens_pct_ci95'][1]:+6.2f}] (win={dv['win_frac']:.2f})")

print("\n=== SUBGROUP LEDGERS FOR KEY RELIEF CONFIGS ===")
for bkey, pols in (
    ("suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20", ["SA_WH", "Gregoire_2015_CA_BP_IncAware"]),
    ("suite_b_faithful_osm__slc_700e_sb_osm__directional_safe", ["SA_WH_Dir", "Gregoire_2015_CA_BP_IncAware_Dir"]),
    ("suite_barcelona_oos__barcelona_eixample_osm__div_b1_20", ["SA_WH", "Gregoire_2015_CA_BP_IncAware"]),
    ("suite_barcelona_oos__barcelona_eixample_osm__main", ["SA_WH", "Gregoire_2015_CA_BP_IncAware"]),
):
    if bkey not in d["results_by_bucket"]:
        continue
    print(f"\n  [{bkey}]")
    for p in pols:
        if p in d["results_by_bucket"][bkey]["policies"]:
            print(f"    Policy={p}:")
            for sg, sd in d["results_by_bucket"][bkey]["policies"][p]["subgroups_ledger"].items():
                vs = sd["vs_baseline"]
                vs_s = f"{vs['ens_pct']:+6.2f}% [{vs['ens_pct_ci95'][0]:+6.2f},{vs['ens_pct_ci95'][1]:+6.2f}]" if vs else "N/A"
                print(f"      {sg:18s}: n={sd['mean_n_veh']:6.1f}  {sd['mean_common_od_s_per_veh']:6.1f} s/veh  vs_base={vs_s}")
