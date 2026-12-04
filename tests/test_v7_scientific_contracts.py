#!/usr/bin/env python3
"""v7.0 Production-Path Scientific Contract Unit Tests.

Tests the EXACT production functions imported from scripts/remote/v7_audit/* BEFORE
launching remote server jobs or touching genuinely unopened confirmation data (2024-11).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "remote" / "v7_audit"))

import run_v7_r1a_udot_biff8_and_atspm as r1a
import run_v7_r2_ca_issue_time_and_delayed_aci as r2
import run_v7_r3_fair_sumo_worker as r3w
import run_v7_r3_merge_and_verify as r3m


def _make_synthetic_ca_array(n_st: int = 3, n_t: int = 400):
    rng = np.random.default_rng(777)
    arr = np.zeros((n_st, n_t, 3), dtype=np.float32)
    arr[:, :, 0] = 350.0 + rng.normal(0.0, 10.0, size=(n_st, n_t))  # flow
    arr[:, :, 1] = 0.06 + rng.uniform(0.0, 0.02, size=(n_st, n_t))   # occ
    arr[:, :, 2] = 65.0 + rng.normal(0.0, 1.0, size=(n_st, n_t))    # speed mph
    vm = np.full((2, 288), 65.0, dtype=np.float32)
    kp = np.full((2, 288), 0.12, dtype=np.float32)
    bases = {i: (vm, kp, 1.8, 29.0, 5.0) for i in range(n_st)}
    return arr, bases


def test_v7_production_issue_time_cohort_and_feature_invariance():
    """Corrupting ALL slots >= t_issue MUST leave cohort inclusion AND every feature bit-for-bit identical."""
    arr_clean, bases = _make_synthetic_ca_array()
    ts, lead_slots = 50, 2
    t_issue = ts + lead_slots
    # Inject modest incident speed drop at S0 strictly inside [ts, t_issue)
    arr_clean[0, ts:t_issue, 2] = 38.0
    arr_clean[0, ts:t_issue, 1] = 0.28

    rec_clean = r2.extract_issue_time_record(arr_clean, bases, s0_idx=0, s1_idx=1, ts=ts, wk=0, lead_slots=lead_slots)
    assert rec_clean is not None

    for fill_val in (np.nan, -999.0, 0.0, 99999.0):
        arr_mut = arr_clean.copy()
        arr_mut[:, t_issue:, :] = fill_val
        rec_mut = r2.extract_issue_time_record(arr_mut, bases, s0_idx=0, s1_idx=1, ts=ts, wk=0, lead_slots=lead_slots)
        assert rec_mut == rec_clean, f"Future corruption ({fill_val}) altered issue-time record!"


def test_v7_ex_post_outcome_preserves_cohort_and_exact_t_avail():
    """Ex-post evaluator never drops issue-time membership; exact t_avail for pos vs neg vs unobservable."""
    arr, bases = _make_synthetic_ca_array()
    ts, tc = 50, 62  # ds = 12 (60 min)
    # Case 1: Negative -> t_avail = tc + ds = 74
    out_neg = r2.evaluate_ex_post_outcome(arr, bases, 0, 1, 1500.0, ts, tc, 0, rho0=0.5)
    assert out_neg["outcome_observable"] is True
    assert out_neg["prop_dm"] == 0
    assert out_neg["t_avail_slot"] == tc + (tc - ts)

    # Case 2: Positive at slot offset +15 (post-clearance) -> t_avail = ts + 15 + 1 = 66
    arr_pos = arr.copy()
    arr_pos[1, ts + 15, 2] = 25.0
    arr_pos[1, ts + 15, 1] = 0.35
    out_pos = r2.evaluate_ex_post_outcome(arr_pos, bases, 0, 1, 1500.0, ts, tc, 0, rho0=0.5)
    assert out_pos["outcome_observable"] is True
    assert out_pos["prop_dm"] == 1
    assert out_pos["sh_n_dm"] == 1
    assert out_pos["onset_dm_slot"] == 15
    assert out_pos["t_avail_slot"] == ts + 15 + 1

    # Case 3: Future missing (> 50% NaN after t_issue) -> issue-time valid, ex-post unobservable!
    arr_miss = arr.copy()
    arr_miss[1, ts + 2 : tc + 12, 2] = np.nan
    rec_iss = r2.extract_issue_time_record(arr_miss, bases, 0, 1, ts, 0, lead_slots=2)
    assert rec_iss is not None  # Still issued!
    out_miss = r2.evaluate_ex_post_outcome(arr_miss, bases, 0, 1, 1500.0, ts, tc, 0, rho0=0.5)
    assert out_miss["outcome_observable"] is False


def test_v7_delayed_feedback_aci_strict_label_clock():
    """Verify exact heapq delayed-label resolution clock vs immediate oracle and unobservable censoring."""
    p_cal = np.linspace(0.05, 0.95, 100)
    y_cal = (p_cal > 0.70).astype(np.int64)
    # 4 chronological events:
    # idx 0: neg, issued t=10, confirmed late at t=50
    # idx 1: pos, issued t=12, confirmed fast at t=15
    # idx 2: unobservable, issued t=16 (must NOT update ACI!)
    # idx 3: pos, issued t=20 (sees update from idx 1 ONLY, NOT idx 0 which resolves at t=50!)
    p_te = np.array([0.10, 0.90, 0.50, 0.85])
    y_te = np.array([0, 1, 0, 1], dtype=np.int64)
    t_issue = np.array([10, 12, 16, 20], dtype=np.int64)
    t_avail = np.array([50, 15, -1, 25], dtype=np.int64)
    obs = np.array([True, True, False, True], dtype=bool)

    res_del = r2.run_online_aci(p_cal, y_cal, p_te, y_te, t_issue, t_avail, obs, alpha=0.10, gamma=0.01, delayed_feedback=True, mondrian=False)
    res_imm = r2.run_online_aci(p_cal, y_cal, p_te, y_te, t_issue, t_avail, obs, alpha=0.10, gamma=0.01, delayed_feedback=False, mondrian=False)
    # At horizon end (last event t=20), ONLY idx 1 (t_avail=15 <= 20) updated; idx 0 (50) and idx 3 (25) remain pending!
    assert res_del["n_updates_before_horizon_end"] == 1
    assert res_del["n_pending_at_horizon_end"] == 2
    assert res_imm["n_updates_before_horizon_end"] == 3
    assert res_imm["n_pending_at_horizon_end"] == 0
    assert res_del["n_observable"] == 3
    assert "empty_set_rate" in res_del and "singleton_pos_ppv" in res_del


def test_v7_paris_020m_fragment_density_and_gregoire_psi_bounds():
    """Exact Paris 0.20 m fragment `668237354` MUST yield rho in [0, 1] and bounded monotone psi in [0, 1]."""
    edge_len = {"204056329#4": 110.0, "668237354": 0.20}
    edge_lanes = {"204056329#4": 2, "668237354": 2}
    # Extreme case: 5 cars overlapping 0.20 m fragment (would be raw SUMO occ = 120.0!)
    edge_veh = {"204056329#4": 10.0, "668237354": 5.0}
    n_v, cap_v, rho = r3w.compute_physical_block_density(edge_veh, edge_len, edge_lanes, ["204056329#4", "668237354"])
    assert n_v == 15.0
    assert abs(cap_v - (110.20 * 2 / 7.0)) < 1e-6
    assert 0.0 <= rho <= 1.0
    # Extreme overload (100 cars on 110 m block) still strictly clipped to 1.0
    _, _, rho_max = r3w.compute_physical_block_density({"204056329#4": 95.0, "668237354": 5.0}, edge_len, edge_lanes, ["204056329#4", "668237354"])
    assert rho_max == 1.0
    # Normalized Gregoire psi bounds, endpoints, and strict monotonicity
    for beta in (0.0, 0.50, 0.75, 0.90):
        assert r3w.gregoire_normalized_psi(0.0, beta) == 0.0
        assert abs(r3w.gregoire_normalized_psi(1.0, beta) - 1.0) < 1e-12
        vals = [r3w.gregoire_normalized_psi(r, beta) for r in np.linspace(0.0, 1.0, 21)]
        assert all(0.0 <= v <= 1.0 for v in vals)
        assert all(vals[i] < vals[i + 1] for i in range(len(vals) - 1))


def test_v7_faithful_argmax_nema_controller_and_safety():
    """Verify FairNEMAControllerV7 enforces g_min, g_max, yellow, all-red under argmax switching."""
    masks = {
        "n": 4, "offset": 0,
        "MAIN_G": "GGrr", "MAIN_Y": "yyrr",
        "OPP_ONLY_G": "rGrr", "OPP_ONLY_Y": "ryrr",
        "CROSS_G": "rrGG", "CROSS_Y": "rryy",
        "ALL_R": "rrrr", "has_opp": True, "has_cross": True,
    }
    ctrl = r3w.FairNEMAControllerV7("J0", masks, cycle_s=80, g_main=50, g_cross=20, y_s=3, ar_s=2, g_min=12)
    # Demand CROSS_G immediately from t=0: MUST hold MAIN_G for full g_min=12s before switching to MAIN_Y!
    phases = []
    for _ in range(25):
        ctrl.step(desired_phase="CROSS_G")
        phases.append(ctrl.phase)
    assert phases[:12] == ["MAIN_G"] * 12
    assert phases[12:15] == ["MAIN_Y"] * 3
    assert phases[15:17] == ["ALL_R1"] * 2
    assert phases[17] == "CROSS_G"
    assert ctrl.safety_violations == 0
    assert ctrl.exec_main_g_s == 12


def test_v7_decoupled_demand_vs_routing_rng():
    """Changing bypass_frac (0.0 -> 0.2 -> 0.4) MUST NOT alter total vehicle count or ANY departure time!"""
    spec = r3w.REAL_OSM_SPECS["slc_700e_sb_osm"]
    byp = ["1127754132#0", "363676807#0"]
    v0 = r3w.generate_decoupled_demand(spec, byp, {}, seed=501, inc_enabled=True, bypass_frac=0.0)
    v2 = r3w.generate_decoupled_demand(spec, byp, {}, seed=501, inc_enabled=True, bypass_frac=0.20)
    v4 = r3w.generate_decoupled_demand(spec, byp, {}, seed=501, inc_enabled=True, bypass_frac=0.40)
    assert len(v0) == len(v2) == len(v4)
    assert [x[0] for x in v0] == [x[0] for x in v2] == [x[0] for x in v4]
    assert [x[3] for x in v0] == [x[3] for x in v2] == [x[3] for x in v4]  # identical base OD routes!
    n_byp2 = sum(1 for x in v2 if x[2] == "r_bypass_aff")
    n_byp4 = sum(1 for x in v4 if x[2] == "r_bypass_aff")
    assert 0 < n_byp2 < n_byp4


def test_v7_common_od_excess_time_charges_bypass_and_ignores_speed_clamp():
    """Common-OD excess time charges bypass detour time and stays continuous at horizon end."""
    # Base route free-flow = 100 s; bypass takes 135 s free-flow -> +35 s excess charged!
    occ_byp, exc_byp = r3w.compute_common_od_excess_time(depart_s=600.0, arrival_s=735.0, sim_end_s=2700.0, base_od_ff_s=100.0)
    assert abs(occ_byp - 135.0) < 1e-9 and abs(exc_byp - 35.0) < 1e-9
    # Unentered vehicle at t_dep=2500, sim_end=2700 -> occ=200, ref_ff=100 -> excess=100 (continuous with arrival=2700!)
    occ_u, exc_u = r3w.compute_common_od_excess_time(depart_s=2500.0, arrival_s=None, sim_end_s=2700.0, base_od_ff_s=100.0)
    occ_a, exc_a = r3w.compute_common_od_excess_time(depart_s=2500.0, arrival_s=2700.0, sim_end_s=2700.0, base_od_ff_s=100.0)
    assert occ_u == occ_a == 200.0 and exc_u == exc_a == 100.0


def test_v7_strict_manifest_merger_hard_fails_on_missing_duplicate_conflict(tmp_path: Path):
    """Manifest-verified merger MUST pass on exact 1:1 match and HARD-FAIL on missing/duplicate/rho>1."""
    shards = tmp_path / "shards"
    shards.mkdir()
    man = tmp_path / "manifest.jsonl"

    def mk_run(pol: str, seed: int, max_rho: float = 0.85, n_dem: int = 100) -> dict:
        return {
            "suite": "suite_b_real_osm", "scenario": "paris_bsg_osm", "submode": "main",
            "policy": pol, "tau_blind": 30, "bypass_frac": 0.0, "seed": seed,
            "n_demand": n_dem, "n_arrived": n_dem, "n_unfinished": 0, "n_unentered": 0,
            "max_rho_observed": max_rho, "teleports": 0, "safety_violations": 0, "collisions": 0,
        }

    keys = [
        {"suite": "suite_b_real_osm", "scenario": "paris_bsg_osm", "submode": "main", "policy": p, "tau_blind": 30, "bypass_frac": 0.0, "seed": s}
        for p in ("Baseline_Fixed", "SA_WH") for s in (501, 502)
    ]
    man.write_text("\n".join(json.dumps(k) for k in keys), encoding="utf-8")

    # 1. Exact 1:1 match -> PASS
    (shards / "s0.json").write_text(json.dumps({"runs": [mk_run("Baseline_Fixed", 501), mk_run("Baseline_Fixed", 502)]}), encoding="utf-8")
    (shards / "s1.json").write_text(json.dumps({"runs": [mk_run("SA_WH", 501), mk_run("SA_WH", 502)]}), encoding="utf-8")
    runs, audit = r3m.verify_and_load_shards(shards, man)
    assert len(runs) == 4 and audit["n_missing_keys"] == 0 and audit["n_duplicate_keys"] == 0

    # 2. Duplicate key -> HARD FAIL
    (shards / "s2_dup.json").write_text(json.dumps({"runs": [mk_run("SA_WH", 501)]}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Duplicate"):
        r3m.verify_and_load_shards(shards, man)
    (shards / "s2_dup.json").unlink()

    # 3. Missing key -> HARD FAIL
    (shards / "s1.json").write_text(json.dumps({"runs": [mk_run("SA_WH", 501)]}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Manifest mismatch"):
        r3m.verify_and_load_shards(shards, man)

    # 4. Density domain violation (rho > 1.0) -> HARD FAIL
    (shards / "s1.json").write_text(json.dumps({"runs": [mk_run("SA_WH", 501, max_rho=1.15), mk_run("SA_WH", 502)]}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Density domain"):
        r3m.verify_and_load_shards(shards, man)

    # 5. Decoupled demand mismatch -> HARD FAIL
    (shards / "s1.json").write_text(json.dumps({"runs": [mk_run("SA_WH", 501, n_dem=101), mk_run("SA_WH", 502)]}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Decoupled demand"):
        r3m.verify_and_load_shards(shards, man)


def test_v7_udot_biff8_rk_causal_smoothing_and_exact_fisher():
    """Verify RK decoding, strictly causal trailing mean (0 future lookahead), and exact Fisher p-values."""
    # RK integer 42 -> (42 << 2) | 0x02
    assert r1a.decode_rk((42 << 2) | 0x02) == 42
    assert abs(r1a.decode_rk((4200 << 2) | 0x03) - 42.0) < 1e-9
    # Strictly causal trailing mean: corrupting future indices > t cannot affect out[t]
    x = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.1, 0.1, 0.1])
    x_fut = x.copy()
    x_fut[5:] = 999.0
    assert np.allclose(r1a.causal_trailing_mean(x, 5)[:5], r1a.causal_trailing_mean(x_fut, 5)[:5])
    # Exact Fisher benchmark values verified against Astra audit:
    # 83/625 vs 283/3654 -> p = 1.7934e-5; 33/625 vs 133/3654 -> p = 0.0563
    p_gen = r1a.fisher_exact_two_sided(83, 625 - 83, 283, 3654 - 283)
    p_post = r1a.fisher_exact_two_sided(33, 625 - 33, 133, 3654 - 133)
    assert abs(p_gen - 1.7934e-5) < 1e-7
    assert abs(p_post - 0.0563) < 5e-4


def test_v7_lean4_compiles_cleanly_exact_15_theorems():
    """Verify Lean 4 formal proof exits 0 with UTF-8 decoding, 0 sorry, and exact 15 theorems."""
    lean_p = ROOT / "formal_proofs" / "CascadeWaveTheorems.lean"
    txt = lean_p.read_text(encoding="utf-8")
    assert "sorry" not in re.sub(r"/-.*?-/", "", txt, flags=re.S)
    assert "axiom " not in txt
    ths = re.findall(r"^theorem\s+(\w+)", txt, re.M)
    assert len(ths) == 15, f"Expected 15 theorems, got {len(ths)}"
    res = subprocess.run(["lean", str(lean_p)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res.returncode == 0, f"Lean failed (rc={res.returncode}): {res.stdout}\n{res.stderr}"
    assert "error:" not in (res.stdout + res.stderr).lower()
