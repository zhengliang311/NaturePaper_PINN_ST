import json, pathlib

p = pathlib.Path(r"C:\Users\Liang\.gemini\antigravity\brain\497e0c92-2464-49c2-94c6-3e701c22482b\.system_generated\steps\1915\output.txt")
d = json.loads(p.read_text(encoding="utf-8"))
print("t43937 status:", d.get("status"))
txt = d["tail"]
i = txt.find("===SUMMARY_JSON_START===")
j = txt.find("===SUMMARY_JSON_END===")
assert i >= 0 and j > i, "Markers not found!"
obj = json.loads(txt[i + len("===SUMMARY_JSON_START===") : j].strip())
out = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\remote_evidence\v4_flagship_20261202\real_osm_paris_20seed_summary.json")
out.write_text(json.dumps(obj, indent=2), encoding="utf-8")
print("SAVED real_osm_paris_20seed_summary.json!")
print("GOVERNANCE:", json.dumps(obj["governance"], indent=2))
print("\n=== MAIN FIXED DEMAND (N=20, seeds 301..320) ===")
for pol, m in obj["main_fixed_demand_20seed"].items():
    print(f"  {pol:26s}: tot={m['tot_delay_mean']:8.1f} ens={m['ens_tot_pct']:+6.2f}% {m['ens_tot_ci95']} | pmean={m['paired_tot_pct_mean']:+6.2f}% med={m['median_paired_pct']:+6.2f}% | cross={m['cross_crit_ens_pct']:+6.2f}% | lock={m['crit_lockup_mean_s']:5.1f}s | unent={m['unentered_mean']:5.1f} (dl={100*m['deadlock_rate_unent_gt0']:.0f}%)")
print("\n=== DIRECT PAIRED COMPARISONS ===")
print(json.dumps(obj["direct_paired_comparisons_20seed"], indent=2))
print("\n=== TAU_BLIND 9/9 SWEEP ===")
for r in obj["tau_blind_9pt_sweep_20seed"]:
    print(f"  tau={r['tau_blind']:3d}s (norm={r['tau_over_Tcascade']:4.2f}): ens={r['ens_tot_pct']:+6.2f}% {r['ens_tot_ci95']} pmean={r['paired_tot_pct_mean']:+6.2f}% lock={r['crit_lockup_mean_s']:5.1f}s unent={r['unentered_mean']:5.1f}")
print("\n=== PARALLEL BYPASS B1/B2 (N=10) ===")
for btag, bd in obj["parallel_bypass_rerouting_10seed"].items():
    print(f"  [{btag}]")
    for pol, m in bd.items():
        print(f"    {pol:26s}: tot={m['tot_delay_mean']:8.1f} ens={m['ens_tot_pct']:+6.2f}% {m['ens_tot_ci95']} | cross={m['cross_crit_ens_pct']:+6.2f}% | lock={m['crit_lockup_mean_s']:5.1f}s | unent={m['unentered_mean']:5.1f}")
