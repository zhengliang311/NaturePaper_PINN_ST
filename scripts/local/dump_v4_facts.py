import json, pathlib

d = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\remote_evidence\v4_flagship_20261202")
a3 = json.loads((d / "track_a3_v4_summary.json").read_text(encoding="utf-8"))
b3 = json.loads((d / "track_b3_udot_clean_summary.json").read_text(encoding="utf-8"))
au = json.loads((d / "austin_15min_signalized_summary.json").read_text(encoding="utf-8"))

print("=== TRACK A3 (CA Unified DM H2) ===")
for lead in ["strict_5m_lead_0pct_overlap", "strict_10m_lead_0pct_overlap"]:
    L = a3["california_zero_overlap_causal_ladder_delta_matched"][lead]
    print(f"{lead}: n_dev={L['n_dev_eligible']} (pos={L['pos_rate_dev']}), n_24={L['n_2024_eligible']} (pos={L['pos_rate_2024']})")
    for r in ["Info-0", "Info-1", "Info-2", "Info-3", "Info-4_expost_ceiling"]:
        x = L["rungs"][r]
        print(f"  {r:22s}: DEV={x['dev_oof_auroc']:.4f} Conf24={x['conf_2024_auroc']:.4f}")
    c3 = L["rungs"]["Info-3"]
    print("  Info-3 DEV ECE/cov/sel60:", c3["dev_calibration_and_abstention"]["ece_10bin"],
          c3["dev_calibration_and_abstention"]["conformal_90pct_dev_internal_split"]["empirical_coverage"],
          c3["dev_calibration_and_abstention"]["selective_curve"][-1]["auroc"])
    print("  Info-3 24  ECE/cov/sel60:", c3["conf_2024_calibration_and_abstention"]["ece_10bin"],
          c3["conf_2024_calibration_and_abstention"]["conformal_90pct_strictly_out_of_time"]["empirical_coverage"],
          c3["conf_2024_calibration_and_abstention"]["selective_curve"][-1]["auroc"])

print("\n=== TRACK B3 (UDOT Clean Single-Version) ===")
for k, v in b3["primary_n_lanes_2"]["pooled"].items():
    print(f"  n_lanes=2 {k}:", {m: (mv["rmse"], mv.get("rel_pct_vs_cyc"), mv["r"]) for m, mv in v["models"].items()})
print("  n_lanes=2 Shadow:", b3["primary_n_lanes_2"]["pooled_shadow"])
print("  n_lanes=3 DEV CTM:", b3["sensitivity_n_lanes_3"]["pooled"]["dev"]["models"]["godunov_ctm_1s"])
print("  n_lanes=3 Conf CTM:", b3["sensitivity_n_lanes_3"]["pooled"]["conf"]["models"]["godunov_ctm_1s"])

print("\n=== AUSTIN 15-MIN SIGNALIZED ===")
for sp in ["dev_2019_delta_matched", "locked_2021_03_full_uptime", "locked_2021_pooled_mar_may_sensitivity"]:
    for st in ["all_arterial_incidents", "crash_collision_stratum"]:
        x = au[sp][st]
        print(f"  {sp[:14]} {st[:5]}: REAL n={x['real']['n']} prop={x['real']['prop']['rate']} {x['real']['prop']['ci95']} sh_b={x['real']['sh_b_all']['rate']} {x['real']['sh_b_all']['ci95']} | PLC n={x['placebo']['n']} prop={x['placebo']['prop']['rate']} sh_b={x['placebo']['sh_b_all']['rate']} | ratios prop={x['prop_excess_ratio']}x sh={x['sh_b_excess_ratio']}x")
print("  Austin H2 ladder:", json.dumps(au["zero_overlap_15m_lead_h2_ladder"], indent=2))
