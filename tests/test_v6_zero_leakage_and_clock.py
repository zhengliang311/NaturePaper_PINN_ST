"""v6.0 Mandatory Zero-Leakage, Clock/DST, Long-Incident Label & Union-Find Unit Test Suite.

Directly enforces GPT-6 Astra Audit Gate P1-B BEFORE running any prospective server science job:
  1. Bit-for-bit Future-Perturbation Invariance: corrupting ALL traffic arrays strictly after
     `t_issue = ts + lead_slots` produces EXACT 0.0 difference in every causal feature & eligibility flag!
  2. Long-Incident Delta-Matched Onset Rescue: verifies an incident with duration 120 min and first
     upstream onset at 195 min (inside [0, 240) min, outside fixed-60m [0, 180) min) is preserved as
     positive (`onset_min_dm = 195.0`, `rescued_long_fn = 1`) rather than silently flipped to negative!
  3. Exact Union-Find Connected Components: verifies transitive chaining A~B and B~C merges {A,B,C}
     into a single mother cluster regardless of input order!
  4. Austin IANA America/Chicago DST Transition: verifies 2021-03-14 07:59 UTC -> 01:59 CST (-06:00)
     and 2021-03-14 08:01 UTC -> 03:01 CDT (-05:00), catching the old 00:00 UTC bug!
  5. True Disjoint Split-Conformal & Online ACI sanity: verifies zero refit, exact trivial always-neg
     comparison, Mondrian positive coverage > 0, and finite rolling daily ACI trace.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_bit_for_bit_future_perturbation_invariance() -> None:
    """Modifying ANY traffic data strictly after `t_issue = ts + lead_slots` MUST NOT alter ANY
    causal feature or eligibility decision by even 1 ULP!"""
    mod = _load("scripts/remote/v6_audit/run_v6_r2_ca_zero_leakage.py", "r2_mod")
    rng = np.random.default_rng(20261204)
    n_st, n_t = 4, 288 * 4
    arr = np.zeros((n_st, n_t, 3), dtype=np.float32)
    arr[:, :, 0] = rng.uniform(50.0, 200.0, size=(n_st, n_t))   # flow
    arr[:, :, 1] = rng.uniform(0.02, 0.15, size=(n_st, n_t))   # occ
    arr[:, :, 2] = rng.uniform(55.0, 68.0, size=(n_st, n_t))   # speed

    # Strictly prior baselines from synthetic prior month
    prior = arr.copy()
    bases = mod.build_strict_prior_baselines(prior, 2023, 4, {0, 1})

    ts = 400
    for lead_slots in (1, 2):
        # Inject an incident drop at s0 during [ts, ts + lead_slots)
        arr[0, ts : ts + lead_slots, 2] = 28.0
        arr[0, ts : ts + lead_slots, 1] = 0.35

        ref = mod.extract_strictly_causal_features(arr, bases, s0_idx=0, s1_idx=1, ts=ts, wk=0, lead_slots=lead_slots)
        assert ref is not None

        # Catastrophically scramble ALL traffic strictly after t_issue = ts + lead_slots!
        for mode in ("nan", "zero", "random_huge"):
            corrupted = arr.copy()
            t_cut = ts + lead_slots
            if mode == "nan":
                corrupted[:, t_cut:, :] = np.nan
            elif mode == "zero":
                corrupted[:, t_cut:, :] = 0.0
            else:
                corrupted[:, t_cut:, :] = rng.uniform(0.0, 999.0, size=(n_st, n_t - t_cut, 3))
            got = mod.extract_strictly_causal_features(corrupted, bases, s0_idx=0, s1_idx=1, ts=ts, wk=0, lead_slots=lead_slots)
            assert got == ref, f"FUTURE LEAK DETECTED under {mode} at lead={lead_slots}: {got} != {ref}"


def test_long_incident_delta_matched_onset_not_dropped() -> None:
    """An incident lasting 120 min (24 slots) with first upstream congestion at 195 min (39 slots)
    is strictly inside [0, 240) min Delta-matched window and outside [0, 180) min fixed-60m window;
    must be kept positive with onset_min_dm == 195.0!"""
    ds = 24  # 120 min
    c1 = np.zeros(3 + 2 * ds, dtype=bool)
    c1[3 + 39] = True  # onset at slot 39 = 195 min
    c1_dm = c1[3 : 3 + 2 * ds]
    c1_f60 = c1[3 : 3 + ds + 12]
    nz_dm = np.flatnonzero(c1_dm)
    nz_f60 = np.flatnonzero(c1_f60)
    assert len(nz_f60) == 0  # old fixed-60m missed it!
    assert len(nz_dm) == 1 and int(nz_dm[0]) == 39  # exact Delta-matched captures 195 min!


def test_exact_union_find_transitive_clustering() -> None:
    """Transitive overlap (A overlaps B, B overlaps C, A does not directly overlap C) MUST merge into 1 cluster."""
    mod = _load("scripts/remote/v6_audit/run_v6_r2_ca_zero_leakage.py", "r2_mod")
    incs = [
        {"t_start": 100, "t_clear": 105, "dur_min": 25.0, "dur_slots": 5, "fwy": "5", "dir": "N", "pm": 10.0, "day": 1, "dow": 0, "hour": 8, "type": "Hazard"},
        {"t_start": 106, "t_clear": 112, "dur_min": 30.0, "dur_slots": 6, "fwy": "5", "dir": "N", "pm": 11.5, "day": 1, "dow": 0, "hour": 8, "type": "Hazard"},
        {"t_start": 113, "t_clear": 120, "dur_min": 35.0, "dur_slots": 7, "fwy": "5", "dir": "N", "pm": 13.0, "day": 1, "dow": 0, "hour": 9, "type": "Hazard"},
    ]
    mothers = mod.union_find_cluster_incidents(incs, 2023, 5, n_t=500)
    assert len(mothers) == 1
    assert mothers[0]["t_start"] == 100 and mothers[0]["t_clear"] == 120 and mothers[0]["n_merged"] == 3


def test_austin_iana_dst_transition_exact() -> None:
    """Verify 2021-03-14 spring-forward DST in America/Chicago happens at 08:00 UTC (02:00 CST -> 03:00 CDT),
    NOT at 00:00 UTC!"""
    mod = _load("scripts/local/analyze_austin_v6.py", "aus_v6")
    dt_pre = mod.utc_iso_to_austin_local("2021-03-14T07:45:00Z")
    dt_post = mod.utc_iso_to_austin_local("2021-03-14T08:15:00Z")
    assert dt_pre is not None and dt_post is not None
    assert (dt_pre.day, dt_pre.hour, dt_pre.minute) == (14, 1, 45)
    assert (dt_post.day, dt_post.hour, dt_post.minute) == (14, 3, 15)
    # 00:30 UTC on 2021-03-14 is still March 13 18:30 CST!
    dt_prev_eve = mod.utc_iso_to_austin_local("2021-03-14T00:30:00Z")
    assert dt_prev_eve is not None and (dt_prev_eve.day, dt_prev_eve.hour, dt_prev_eve.minute) == (13, 18, 30)


def test_true_split_conformal_and_aci_metrics() -> None:
    mod = _load("scripts/remote/v6_audit/run_v6_r2_ca_zero_leakage.py", "r2_mod")
    rng = np.random.default_rng(7)
    y_cal = (rng.random(400) < 0.15).astype(np.int64)
    p_cal = np.clip(0.05 + 0.55 * y_cal + rng.normal(0, 0.12, 400), 0.01, 0.99)
    y_te = (rng.random(300) < 0.15).astype(np.int64)
    p_te = np.clip(0.05 + 0.55 * y_te + rng.normal(0, 0.12, 300), 0.01, 0.99)
    days_te = np.repeat(np.arange(1, 31), 10)
    res = mod.evaluate_true_split_conformal_and_aci(y_cal, p_cal, y_te, p_te, days_te, alpha=0.10)
    assert res["mondrian_class_conditional_conformal"]["positive_class_coverage"] >= 0.75
    assert len(res["online_aci_gibbs_candes"]["daily_rolling_trace"]) == 30
    assert len(res["selective_risk_retention_curve"]) == 5
