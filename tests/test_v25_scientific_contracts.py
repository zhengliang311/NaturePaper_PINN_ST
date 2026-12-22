#!/usr/bin/env python3
"""Substantive scientific contract tests for Paper 1 v25.0.

Directly imports production v25 modules (V25-1 Arm B & true online continuation worker,
V25-2 OOS & noisy-sensor worker, self-contained UDOT LTM audit, Peachtree primary-key
lookup, California joint same-completion recall bound, and 50-entry verified bibliography)
to verify every Astra v24 technical, statistical, and pre-registration contract.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
for _p in (
    ROOT / "scripts/remote/v25_closure",
    ROOT / "scripts/remote/v14_closure",
    ROOT / "scripts/remote/v13_closure",
    ROOT / "scripts/remote/v12_closure",
    ROOT / "scripts/remote/v11_closure",
    ROOT / "scripts/remote/v10_closure",
    ROOT / "scripts/remote/v8_audit",
    ROOT / "scripts/paper_v25",
):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import run_v25_1_armB_and_true_cont_worker as w251  # noqa: E402
import run_v25_2_oos_transfer_and_sensor_worker as w252  # noqa: E402
import run_v25_udot_ltm_fixed_audit as udot25  # noqa: E402
import extract_v25_zero_sim_and_readonly_audits as ex25  # noqa: E402

EV25 = ROOT / "artifacts/remote_evidence/v25_closure_20261219"
BIB25 = ROOT / "paper/v25_verified_bibliography.json"


def test_v25_wilcoxon_fixed_small_sample_n2_and_n0() -> None:
    """Closes Astra v24 §16: n_nz=2 same-sign gives exact P=0.5000; n_nz=0 gives None / '—'."""
    r2_same = w251.wilcoxon_fixed(np.array([-10.0, -25.0] + [0.0] * 18))
    assert r2_same["wilcoxon_n_nonzero"] == 2
    assert r2_same["wilcoxon_method"] == "exact_enumeration"
    assert abs(r2_same["wilcoxon_p"] - 0.5) <= 1e-12

    r2_opp = w251.wilcoxon_fixed(np.array([-10.0, +25.0] + [0.0] * 18))
    assert r2_opp["wilcoxon_n_nonzero"] == 2
    assert abs(r2_opp["wilcoxon_p"] - 1.0) <= 1e-12

    r0 = w251.wilcoxon_fixed(np.zeros(20))
    assert r0["wilcoxon_n_nonzero"] == 0
    assert r0["wilcoxon_p"] is None
    assert r0["wilcoxon_p_sci"] == "—"
    assert r0["wilcoxon_method"] == "no_nonzero_diffs"

    # Holm preserves None on n_nz==0 cells while treating them conservatively as 1.0 in rank order
    h = w251.holm_exact([0.01, None, 0.04, 0.20])
    assert abs(h[0] - 0.04) <= 1e-12
    assert h[1] is None
    assert abs(h[2] - 0.12) <= 1e-12
    assert abs(h[3] - 0.40) <= 1e-12


def test_v25_fieller_ratio_ci_exact() -> None:
    """Verify exact Fieller 95% CI on synthetic bounded ratio and denominator-near-zero unbounded case."""
    rng = np.random.default_rng(20261219)
    x = 14.0 + rng.normal(0.0, 2.0, size=20)
    y = 0.78 * x + rng.normal(0.0, 0.5, size=20)
    res = w251.fieller_ratio_ci95(y.tolist(), x.tolist())
    assert res["bounded"] is True
    lo, hi = res["ci95_fieller_pct"]
    assert lo < res["point_pct"] < hi

    # Denominator spanning zero must be reported unbounded (not silently fabricated)
    x_zero = np.array([-5.0, 5.0] * 10)
    y_any = np.array([1.0, 2.0] * 10)
    res_unb = w251.fieller_ratio_ci95(y_any.tolist(), x_zero.tolist())
    assert res_unb["bounded"] is False


def test_v25_armB_causal_decision_and_feedback_weights() -> None:
    """Arm B cancels withholding identically to G while preserving P's exact w=5 / censored feedback."""
    # Drawn pre-70 s {1} hit: BOTH B and G cancel withholding (act=True, probed=False, cancelled=True)
    for arm in ("Cancel_Only_PreAct_IPW20", "Cond_PreAct_Gated_IPW20"):
        act, prb, can = w251._resolve_preact_decision(arm, is_s1=True, pending_probe=True, preact_hit=True)
        assert (act, prb, can) == (True, False, True)
    # Feedback difference between B and G on pre-70 s {1} hits:
    #   Drawn pre-70 s hit: B pushes w=5.0 (same as P!), G pushes w=1.0
    assert w251._fb_weight_for_arm("Cancel_Only_PreAct_IPW20", True, True, False, True, True) == 5.0
    assert w251._fb_weight_for_arm("Cond_PreAct_Gated_IPW20", True, True, False, True, True) == 1.0
    #   Non-drawn pre-70 s hit: B censors (None, same as P!), G pushes w=1.0
    assert w251._fb_weight_for_arm("Cancel_Only_PreAct_IPW20", True, True, False, False, True) is None
    assert w251._fb_weight_for_arm("Cond_PreAct_Gated_IPW20", True, True, False, False, True) == 1.0
    #   Unresolved drawn probe: BOTH B and G probe (act=False, probed=True) and push w=5.0
    assert w251._fb_weight_for_arm("Cancel_Only_PreAct_IPW20", True, False, True, True, False) == 5.0
    assert w251._fb_weight_for_arm("Cond_PreAct_Gated_IPW20", True, False, True, True, False) == 5.0
    #   Non-{1} event: all arms push w=1.0
    assert w251._fb_weight_for_arm("Cancel_Only_PreAct_IPW20", False, False, False, False, False) == 1.0
    assert w251._fb_weight_for_arm("Cond_PreAct_Gated_IPW20", False, False, False, False, False) == 1.0


def test_v25_oos_seed_disjointness_and_sensor_lag_fn_fp() -> None:
    """Verify OOS t21..t40 seeds are 100% disjoint from v12/train/cal and sensor lag/FN/FP matches spec."""
    oos_seeds: set[int] = set()
    for st in ("bcn1875_b0_oos", "bcn1875_b20_oos"):
        for tid in range(21, 41):
            shs = w252.build_oos_traj_shifts(st, tid)
            assert len(shs) == 4
            for sh in shs:
                s = int(sh["seed"])
                assert s > 97000 and s not in oos_seeds
                oos_seeds.add(s)
    assert len(oos_seeds) == 160

    # Sensor 5-s lag, 10% FN on detectable (<= t_0+65), 2% FP on non-detectable
    n_det_fn = sum(1 for k in range(10000) if not w252.eval_noisy_preact_sensor(k, 0, 600, 665)[0])
    n_lag_miss = sum(1 for k in range(10000) if not w252.eval_noisy_preact_sensor(k, 0, 600, 666)[0])
    n_unr_fp = sum(1 for k in range(10000) if w252.eval_noisy_preact_sensor(k, 0, 600, None)[0])
    assert 0.085 <= n_det_fn / 10000.0 <= 0.115
    assert 0.965 <= n_lag_miss / 10000.0 <= 0.995   # 666 > 665 => lagged out except 2% FP
    assert 0.012 <= n_unr_fp / 10000.0 <= 0.028


def test_v25_udot_ltm_analytical_3cases_exact_params() -> None:
    """Closes Astra §§14, 16: Case 1 tau_ff=7 s (0.50 -> 0.00), Case 2 red=5 s (phantom -> 0.00), Case 3."""
    an = udot25.run_analytical_suite()
    c1 = an["case1_free_flow_pulse"]
    assert c1["params"]["tau_ff_s"] == 7
    assert abs(c1["old"]["max_q_stop"] - 0.5) <= 1e-12
    assert abs(c1["fixed"]["max_q_stop"] - 0.0) <= 1e-12

    c2 = an["case2_saturated_discharge"]
    assert c2["params"]["red_duration_s"] == 5
    assert abs(c2["old"]["q_stop"][6] - 0.4) <= 1e-12
    assert abs(c2["fixed"]["q_stop"][6] - 0.0) <= 1e-12

    c3 = an["case3_backward_spillback"]
    assert c3["old"]["fi"][6] == 0.0 and c3["fixed"]["fi"][6] == 1.0


def test_v25_california_joint_same_completion_bound() -> None:
    """Closes Astra §13: exact joint same-completion recall difference (+2.99 to +3.67 pp)."""
    ca = ex25.build_california_29_missing_joint_and_marginal_bounds()
    st = ca["variants"]["static_mondrian"]
    dl = ca["variants"]["delayed_mondrian"]
    assert (st["sharp_lower_recall_pct"], st["sharp_upper_recall_pct"]) == (39.47, 40.46)
    assert (dl["sharp_lower_recall_pct"], dl["sharp_upper_recall_pct"]) == (36.19, 37.09)
    assert ca["marginal_disjoint_gap_pp"] == 2.38
    jc = ca["joint_same_completion_diff_pp"]
    assert jc["min_pp"] == 2.99 and jc["min_fraction"] == "38/1272"
    assert jc["max_pp"] == 3.67 and jc["max_fraction"] == "46/1253"
    assert jc["strictly_positive_for_all_joint_completions"] is True


def test_v25_peachtree_primary_key_lookup() -> None:
    """Closes Astra §§14, 16: exact primary-key lookup without reverse-searching."""
    pt = ex25.build_ngsim_peachtree_primary_key()
    assert pt["moving_lane_frames_total"] == 190
    assert pt["n_all_moving_distinct_vehicles"] == 84
    assert pt["moving_lane_frames_in_green_yellow"] == 90
    assert pt["n_red_crossing_lane_frames"] == 100
    assert pt["n_red_crossing_distinct_vehicles"] == 25
    assert abs(pt["frame_median_dist_to_nearest_phase_boundary_s"] - 8.9) <= 1e-9
    assert pt["frame_iqr_dist_to_nearest_phase_boundary_s"] == [7.1, 11.8]


def test_v25_pre_dispatch_freeze_intact() -> None:
    """Verify cryptographic pre-dispatch freeze manifest matches on-disk protocol and workers."""
    fp = EV25 / "manifests/pre_dispatch_protocol_freeze.json"
    assert fp.exists(), "Pre-dispatch freeze manifest missing!"
    d = json.loads(fp.read_text(encoding="utf-8"))
    assert len(d["files_sha256_lf"]) == 3
    for rel, expected in d["files_sha256_lf"].items():
        actual = hashlib.sha256((ROOT / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        assert actual == expected, f"Frozen file mutated after dispatch freeze: {rel}"


def test_v25_bibliography_50_verified_no_axis_conflict() -> None:
    """Verify 50/50 v25 bibliography with Crossref-verified Cohen 2007 & Qin 2012."""
    bib = json.loads(BIB25.read_text(encoding="utf-8"))
    assert len(bib) == 50
    by_k = {e["key"]: e for e in bib}
    assert "cohen2007_transition" in by_k and by_k["cohen2007_transition"]["doi"] == "10.3141/2035-03"
    assert "19–31" in by_k["cohen2007_transition"]["citation"]
    assert "qin2012_preemption" in by_k and by_k["qin2012_preemption"]["doi"] == "10.1016/j.trc.2012.04.004"
    assert "1–17" in by_k["qin2012_preemption"]["citation"]
    n_doi = sum(1 for e in bib if str(e.get("doi", "")).startswith("10."))
    n_url = sum(1 for e in bib if str(e.get("doi", "")).startswith("http"))
    assert n_doi == 39 and n_url == 11
    for e in bib:
        assert not (
            e.get("claim_support_status") == "carried_forward_not_fulltext_audited"
            and e.get("verification_tier") == "fulltext_relevant_sections"
        )


def test_v25_zero_sim_excl_counts_and_offset_persistence() -> None:
    """Verify mutually exclusive vehicle counts & cycle-by-cycle signal-offset persistence once extracted."""
    zp = EV25 / "v25_zero_sim_and_readonly_audit.json"
    if not zp.exists():
        pytest.skip("v25_zero_sim_and_readonly_audit.json not yet generated")
    z = json.loads(zp.read_text(encoding="utf-8"))
    b = z["bcn_v24_1_persistence_excl_counts_and_v14_recon"]
    sp = b["signal_offset_persistence"]
    assert sp["n_first_cycle_nonzero"] == 43 and sp["n_last_cycle_nonzero"] == 43
    assert sp["n_all_post_cutoff_cycles_nonzero"] == 39
    assert sp["concordance_2x2_first_shift_x_nonzero_delay"] == {"0_0": 1, "0_1": 0, "1_0": 0, "1_1": 43}
    assert sp["nonzero_first_shift_s_median_min_max"][0] == 19.0
    assert sp["nonzero_cross_cycle_median_shift_s_median_min_max"][0] == 10.0
    assert sp["nonzero_last_cycle_shift_s_median_min_max"][0] == 13.0
    assert sp["nonzero_first_rel_offset_shift_s_median_min_max"][0] == 12.0

    # Mutually exclusive vehicle counts: unentered + entered_unfinished == total_non_arrived
    for cohort_k in ("all_cohorts", "post_cutoff_cohort"):
        for c, row in b["mutually_exclusive_vehicle_counts_44probe_sum"][cohort_k].items():
            assert row["unentered"] + row["entered_unfinished"] == row["total_non_arrived"], f"Non-exclusive {cohort_k}/{c}"
    lat_ma = b["mutually_exclusive_vehicle_counts_44probe_sum"]["post_cutoff_cohort"]["main_affected"]
    assert (lat_ma["unentered"], lat_ma["entered_unfinished"], lat_ma["total_non_arrived"]) == (191, 767, 958)


def test_v25_remote_v25_1_and_v25_2_summaries() -> None:
    """Verify merged V25-1 (60/60) & V25-2 (40/40 unseen OOS) invariants once remote merges finish."""
    p1 = EV25 / "v25_1_armB_and_true_cont_summary.json"
    p2 = EV25 / "v25_2_oos_transfer_and_sensor_summary.json"
    if not (p1.exists() and p2.exists()):
        pytest.skip("V25-1 / V25-2 merged summaries not yet pulled")
    d1 = json.loads(p1.read_text(encoding="utf-8"))
    d2 = json.loads(p2.read_text(encoding="utf-8"))

    assert d1["collisions"] == 0 and d1["teleports"] == 0 and d1["safety_violations"] == 0
    assert d1["branch_collisions"] == 0 and d1["branch_teleports"] == 0 and d1["branch_safety_violations"] == 0
    assert d1["parity_checks_count"] >= 60 and d1["parity_checks_max_err_vehh"] <= 1e-4
    assert d1["max_true_online_fork_p_diff"] <= 1e-9

    for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
        ss = d1["strata"][st]
        assert ss["additive_identity_max_err"] <= 1e-9
        # Verify complete 20-history public vector export for all 7 arms
        v20 = ss["per_history_20_vectors"]["total_shift_mean_vehh"]
        assert len(v20) == 7 and all(len(v) == 20 for v in v20.values())
    # Verify SLC 0% & 20% small-sample Wilcoxon fix
    s0_gp = d1["strata"]["slc_b0"]["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    if s0_gp["wilcoxon_n_nonzero"] == 2 and s0_gp["n_neg"] == 2:
        assert abs(s0_gp["wilcoxon_p"] - 0.5) <= 1e-12
    s2_gp = d1["strata"]["slc_b20"]["paired_contrasts_20hist"]["Cond_Gated_minus_Aug_IPW20"]["total"]
    if s2_gp["wilcoxon_n_nonzero"] == 0:
        assert s2_gp["wilcoxon_p"] is None and s2_gp["wilcoxon_p_sci"] == "—"

    # V25-2 OOS verification
    assert d2["collisions"] == 0 and d2["teleports"] == 0 and d2["safety_violations"] == 0
    assert d2["branch_collisions"] == 0 and d2["branch_teleports"] == 0 and d2["branch_safety_violations"] == 0
    assert d2["max_true_online_fork_p_diff"] <= 1e-9
    for st in ("bcn1875_b0_oos", "bcn1875_b20_oos"):
        ss = d2["strata"][st]
        assert ss["traj_ids"] == list(range(21, 41))
        assert len(ss["per_history_20_vectors"]["total_shift_mean_vehh"]["Cond_PreAct_Gated_IPW20"]) == 20
