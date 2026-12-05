#!/usr/bin/env python3
"""Dump exact single-source-of-truth numerical digest across ALL V8 + verified V7 carry-over JSONs."""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV7 = ROOT / "artifacts/remote_evidence/v7_audit_20261204"

ca = json.loads((EV8 / "v8_r2_ca_stopping_sharp_summary.json").read_text(encoding="utf-8"))
print("=== 1. CA H1 FIVE MONTHS ===")
tot_issued = tot_obs = tot_matched = tot_rescued = 0
for m, d in sorted(ca["h1_by_month"].items()):
    iso = d["issue_time_observability"]
    mr = d["matched_real_only"]
    mp = d["placebo_all_raw_excluded"]
    rw = mr["wedges"]["shadow_wedge"]
    pw = mp["wedges"]["shadow_wedge"]
    tot_issued += iso["n_issued"]
    tot_obs += iso["n_observable"]
    tot_matched += mr["n"]
    tot_rescued += d["full_real_observable"]["rescued_long_fn_count"]
    print(
        f"  {m}: issued={iso['n_issued']} obs={iso['n_observable']} ({iso['unobservable_pct']}%) matched={mr['n']} rescued={d['full_real_observable']['rescued_long_fn_count']} "
        f"| prop={mr['prop_rate']*100:.2f}%/{mp['prop_rate']*100:.2f}% ({mr['prop_rate']/mp['prop_rate']:.2f}x) "
        f"| sh_b={mr['sh_b_all']*100:.2f}%/{mp['sh_b_all']*100:.2f}% ({mr['sh_b_all']/mp['sh_b_all']:.2f}x) "
        f"| wedge_uncond={rw['sh_b_all']*100:.2f}%/{pw['sh_b_all']*100:.2f}% ({rw['sh_b_all']/max(1e-9,pw['sh_b_all']):.2f}x) "
        f"| wedge_cond={rw['sh_b_given_prop']*100:.1f}%/{pw['sh_b_given_prop']*100:.1f}%"
    )
print(f"  TOTALS: issued={tot_issued}, obs={tot_obs} ({100*tot_obs/tot_issued:.2f}%), matched={tot_matched}, rescued={tot_rescued}")

print("\n=== 2. CA H2 LEAD-10M CONFORMAL & DELAYED ACI (2024-11) ===")
for rung in ("Info-2_realtime_detector_only", "Info-3_plus_archived_type"):
    c11 = ca["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"][rung]["2024-11"]
    print(f"  [{rung}] keys={list(c11.keys())}")
    for k in ("naive_marginal_split", "mondrian_static_split", "online_aci_delayed_mondrian", "online_aci_immediate_oracle_mondrian"):
        if k in c11:
            v = {kk: vv for kk, vv in c11[k].items() if kk != "daily_trace"}
            print(f"    {k}: {v}")
    for k in c11:
        if "frontier" in k or "sweep" in k or "alpha" in k:
            print(f"    {k}: {c11[k]}")

print("\n=== 3. CA H2 ALL 3 EVAL MONTHS (2024-05/10/11) ===")
for rung in ("Info-0_geom_clock", "Info-1_pre_volume", "Info-2_realtime_detector_only", "Info-3_plus_archived_type", "Info-4a_hindsight_plus_dur", "Info-4b_hindsight_plus_full_sev"):
    b = ca["h2_prospective"]["lead_10m"]["ladder"][rung]["by_eval_month"]
    parts = [f"{m}:{b[m]['hgb_auroc_observable']:.4f}[{b[m]['hgb_auroc_sharp_bounds'][0]:.4f},{b[m]['hgb_auroc_sharp_bounds'][1]:.4f}]" for m in ("2024-05", "2024-10", "2024-11")]
    print(f"  {rung:32s}: " + " | ".join(parts))

print("\n=== 4. V8-3 KEY SUBGROUP LEDGERS (WITH CIs) ===")
r3 = json.loads((EV8 / "v8_r3_faithful_sumo_master_summary.json").read_text(encoding="utf-8"))
for bk, pol in [
    ("suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20", "Upstream_FixedHold"),
    ("suite_b_faithful_osm__slc_700e_sb_osm__div_b1_20_devcal", "SA_WH"),
    ("suite_b_faithful_osm__slc_700e_sb_osm__directional_safe_devcal", "SA_WH_Dir"),
    ("suite_barcelona_oos__barcelona_eixample_osm__div_b1_20", "Upstream_NoHold"),
    ("suite_barcelona_oos__barcelona_eixample_osm__div_b1_20", "SA_WH"),
    ("suite_b_faithful_osm__paris_bsg_osm__main", "SA_WH"),
]:
    pd = r3["results_by_bucket"][bk]["policies"][pol]
    c = pd["common_od_vs_baseline"]
    print(f"  [{bk} :: {pol}] OD={pd['mean_common_od_delay_vehh']:.2f} ({c['ens_pct']:+.2f}% [{c['ens_pct_ci95'][0]:+.2f},{c['ens_pct_ci95'][1]:+.2f}], win={c['win_frac']:.2f}) unent={pd['mean_unentered_veh']:.1f} unfin={pd['mean_unfinished_veh']:.1f} lock={pd['crit_lockup_pct_mean']:.2f}% maxG={pd['max_link_cont_green_zone']}/{pd['g_max_zone']}")
    for sg, sd in pd["subgroups_ledger"].items():
        vs = sd["vs_baseline"]
        print(f"    {sg:18s}: n={sd['mean_n_veh']:6.1f}  {sd['mean_common_od_s_per_veh']:6.1f} s/veh  vs_base={vs['ens_pct']:+6.2f}% [{vs['ens_pct_ci95'][0]:+6.2f},{vs['ens_pct_ci95'][1]:+6.2f}]")

print("\n=== 5. V8-3 SPATIAL MAPS KEYS ===")
sp = json.loads((EV8 / "v8_r3_spatial_maps.json").read_text(encoding="utf-8"))
for k, v in sp.items():
    print(f"  {k}: {list(v.keys()) if isinstance(v, dict) else type(v)}")
    if isinstance(v, dict) and "edges" in v:
        print(f"    n_edges={len(v['edges'])}")
    elif isinstance(v, dict):
        for kk, vv in v.items():
            print(f"    {kk}: len={len(vv) if hasattr(vv,'__len__') else vv}")

print("\n=== 6. V7 CARRY-OVER A1/A2/TAU_BLIND KEYS ===")
r7 = json.loads((EV7 / "v7_r3_fair_sumo_master_summary.json").read_text(encoding="utf-8"))
for bk in sorted(r7["results_by_bucket"].keys()):
    if "suite_a" in bk or "tau_blind" in bk or "dur" in bk:
        b = r7["results_by_bucket"][bk]
        pol_str = ", ".join(f"{p}:{pd['common_od_vs_baseline']['ens_pct']:+.1f}%" for p, pd in sorted(b["policies"].items()) if p in ("SA_WH", "Gregoire_CA_BP_Std", "Upstream_FixedHold"))
        print(f"  {bk:64s}: {pol_str}")
