#!/usr/bin/env python3
"""Inspect compact numerical highlights of V8-1B, V8-1C, V8-1D, V8-2 JSONs."""
import json
from pathlib import Path

EV = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\remote_evidence\v8_audit_20261205")

print("=== V8-1B NGSIM ===")
ng = json.loads((EV / "v8_r1b_ngsim_session_lane0_loop_summary.json").read_text(encoding="utf-8"))
for site in ("peachtree", "lankershim"):
    s = ng[site]
    print(f"  [{site}] cycles={s['n_candidate_lane_cycles_total']} ge5m={s['n_cycles_post_growth_ge_5m_above_full_premax']} ge10m={s['n_cycles_post_growth_ge_10m_above_full_premax']} strict_cross={s['n_strict_post_resumption_first_official_int_crossings']}")
    print(f"    vlen_audit={s['session_vlength_match_audit']}")
    print(f"    lane0_audit={s['lane0_intersection_reconstruction_audit']}")
    if s["official_signal_log_moving_alignment_by_int"]:
        print(f"    sig_align_overall={s['official_signal_log_moving_alignment_overall']}")
        for k, v in s["official_signal_log_moving_alignment_by_int"].items():
            if v["alignment_frac"] < 0.85:
                print(f"      LOW_ALIGN {k}: {v}")
    for mk, bw in s["decomposed_virtual_fixed_loop_audit"].items():
        if mk in ("matched_duration_physical_body", "brief_event_any_queue_vs_body_loop"):
            print(f"    loop[{mk}]: " + ", ".join(f"{w}:FPR={d['false_positive_rate']:.3f}/FNR={d['false_negative_rate']:.3f}/mis={d['overall_misclassification_rate']:.3f}" for w, d in bw.items()))

print("\n=== V8-1C PARIS MCNEMAR ===")
pa = json.loads((EV / "v8_r1c_paris_mcnemar_summary.json").read_text(encoding="utf-8"))
for k in ("prop_dm", "sh_b_dm", "sh_n_dm"):
    d = pa["strictly_causal_past_only_baseline"]["paired_1to1_mcnemar_day_clustered"][k]
    print(f"  {k}: n={d['n_pairs']} real={d['real_rate']} plc={d['placebo_rate']} RR={d['rate_ratio']} table={d['paired_2x2_table']} McNemar_p={d['mcnemar_exact_two_sided_p']} day_CI={d['clustered_paired_diff_ci95']}")

print("\n=== V8-1D AUSTIN RAW-EXCLUDED ===")
au = json.loads((EV / "v8_r1d_austin_excluded_summary.json").read_text(encoding="utf-8"))
print(f"  skipped_by_raw_inc={au['n_placebo_candidates_excluded_by_raw_incidents']} combined={au['paired_1to1_combined']}")

print("\n=== V8-2 CALIFORNIA STOPPING-TIME ACI & SHARP AUROC BOUNDS ===")
ca = json.loads((EV / "v8_r2_ca_stopping_sharp_summary.json").read_text(encoding="utf-8"))
print("  cohort_audit_2024_11:", ca["h2_prospective"]["lead_10m"]["cohort_audit_2024_11"])
for rung in ("Info-0_geom_clock", "Info-1_pre_volume", "Info-2_realtime_detector_only", "Info-3_plus_archived_type", "Info-4a_hindsight_plus_dur", "Info-4b_hindsight_plus_full_sev"):
    d = ca["h2_prospective"]["lead_10m"]["ladder"][rung]["by_eval_month"]["2024-11"]
    print(f"  {rung:32s}: obs_AUROC={d['hgb_auroc_observable']} sharp_bounds={d['hgb_auroc_sharp_bounds']} unif_ref=[{d['hgb_auroc_sharp_detail']['uniform_all0_ref']},{d['hgb_auroc_sharp_detail']['uniform_all1_ref']}] ECE={d['hgb_ece_observable']}")
for rung in ("Info-2_realtime_detector_only", "Info-3_plus_archived_type"):
    dm = ca["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"][rung]["2024-11"]["online_aci_delayed_mondrian"]
    im = ca["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"][rung]["2024-11"]["online_aci_immediate_oracle_mondrian"]
    print(f"  ACI_Delayed_Mondrian [{rung}]: cov={dm['marginal_coverage']} pos_cov={dm['positive_coverage']} neg_cov={dm['negative_coverage']} amb_all={dm['all_issued_sets']['ambiguous_two_label_rate']} empty_all={dm['all_issued_sets']['empty_set_rate']} sp_ppv={dm['singleton_pos_ppv']} pend_last={dm['n_pending_at_last_issue']} pend_mend={dm['n_pending_at_month_end']} (oracle_pos_cov={im['positive_coverage']})")
