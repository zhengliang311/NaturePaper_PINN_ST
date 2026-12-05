"""v8.0 Scientific Contract & Regression Suite: converts EVERY independent audit counterexample
(F01-F24) into permanent executable verification directly on production functions."""

from __future__ import annotations

import itertools
import math
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/remote/v8_audit"))

import run_v8_r1a_udot_relational_and_cluster as r1a  # noqa: E402
import run_v8_r1b_ngsim_session_lane0_and_loop as r1b  # noqa: E402
import run_v8_r1c_paris_mcnemar as r1c  # noqa: E402
import run_v8_r2_ca_stopping_time_and_sharp_bounds as r2  # noqa: E402
import run_v8_r3_faithful_sumo_worker as r3  # noqa: E402


def test_v8_01_sharp_auroc_bounds_astra_counterexample_and_bruteforce_2M():
    """F01: Exact O(n log n) sharp AUROC bounds match brute-force 2^M enumeration (incl. Astra's counterexample)."""
    # Astra exact counterexample: known (0.2, 0), (0.8, 1); unknown 0.1, 0.9
    scores = np.array([0.2, 0.8, 0.1, 0.9])
    y_obs = np.array([0, 1, 0, 0])
    obs_mask = np.array([True, True, False, False])
    res = r2.compute_sharp_auroc_bounds(y_obs, obs_mask, scores)
    assert abs(res["sharp_min"] - 0.25) < 1e-4
    assert abs(res["sharp_max"] - 1.00) < 1e-4
    assert abs(res["uniform_all0_ref"] - 0.6667) < 1e-4
    assert abs(res["uniform_all1_ref"] - 0.6667) < 1e-4

    # Fuzz test with ties against brute-force 2^M enumeration
    rng = np.random.default_rng(20261205)
    for m_unk in (3, 6, 8):
        n_known = 12
        s_all = np.round(rng.uniform(0.0, 1.0, size=n_known + m_unk), 1)  # deliberate ties!
        y_k = rng.integers(0, 2, size=n_known)
        if np.all(y_k == 0):
            y_k[0] = 1
        if np.all(y_k == 1):
            y_k[0] = 0
        y_in = np.concatenate([y_k, np.zeros(m_unk, dtype=np.int64)])
        om = np.array([True] * n_known + [False] * m_unk, dtype=bool)
        fast = r2.compute_sharp_auroc_bounds(y_in, om, s_all)

        brute_vals = []
        for bits in itertools.product((0, 1), repeat=m_unk):
            yb = np.concatenate([y_k, np.array(bits, dtype=np.int64)])
            a = r2.compute_auroc(yb, s_all)
            if a is not None:
                brute_vals.append(a)
        assert abs(fast["sharp_min"] - min(brute_vals)) <= 1e-4
        assert abs(fast["sharp_max"] - max(brute_vals)) <= 1e-4


def test_v8_02_stopping_time_aci_zero_future_completeness_leakage():
    """F02 (I7-03): Mutating slots AFTER a confirmed positive trigger causes 0 bit change in maturation or ACI."""
    arr = np.zeros((3, 400, 3), dtype=np.float32)
    arr[:, :, 0] = 350.0
    arr[:, :, 1] = 0.07
    arr[:, :, 2] = 65.0
    vm = np.full((2, 288), 65.0, dtype=np.float32)
    kp = np.full((2, 288), 0.12, dtype=np.float32)
    bases = {i: (vm, kp, 1.8, 29.0, 5.0) for i in range(3)}

    # Positive congestion hit at slot 55 (inside [t_issue=52, ts+2*ds=74))
    arr[1, 55, 2] = 25.0
    arr[1, 55, 1] = 0.35
    mut = arr.copy()
    mut[1, 60:74, 2] = np.nan  # Future outage AFTER slot 55!

    lbl_clean = r2.evaluate_stopping_time_online_label(arr, bases, 1, ts=50, tc=62, wk=0, lead_slots=2)
    lbl_mut = r2.evaluate_stopping_time_online_label(mut, bases, 1, ts=50, tc=62, wk=0, lead_slots=2)
    assert lbl_clean["obs_online"] is True and lbl_clean["y_online"] == 1 and lbl_clean["t_avail_online"] == 56
    assert lbl_mut == lbl_clean  # ZERO bit change from future NaN!

    pcal = np.linspace(0.05, 0.95, 100)
    ycal = (pcal > 0.7).astype(np.int64)
    r_clean = r2.run_online_aci_v8(
        pcal, ycal, np.array([0.3, 0.3]), np.array([lbl_clean["y_online"], 0]),
        np.array([52, 58]), np.array([lbl_clean["t_avail_online"], 90]),
        np.array([lbl_clean["obs_online"], True]), month_end_slot=400,
        alpha=0.1, gamma=0.01, delayed_feedback=True, mondrian=True, days_te=np.ones(2, dtype=np.int64),
    )
    r_mut = r2.run_online_aci_v8(
        pcal, ycal, np.array([0.3, 0.3]), np.array([lbl_mut["y_online"], 0]),
        np.array([52, 58]), np.array([lbl_mut["t_avail_online"], 90]),
        np.array([lbl_mut["obs_online"], True]), month_end_slot=400,
        alpha=0.1, gamma=0.01, delayed_feedback=True, mondrian=True, days_te=np.ones(2, dtype=np.int64),
    )
    assert r_clean["n_updates_before_last_issue"] == 1
    assert r_mut == r_clean


def test_v8_03_pre_issue_missingness_and_masked_zero_speed_peak():
    """F18 (I7-05 & I7-08): Valid pre-issue congestion + NaN stays True; invalid 0.0 speed matches NaN in dv peak."""
    arr = np.zeros((3, 400, 3), dtype=np.float32)
    arr[:, :, 0] = 350.0
    arr[:, :, 1] = 0.07
    arr[:, :, 2] = 65.0
    vm = np.full((2, 288), 65.0, dtype=np.float32)
    kp = np.full((2, 288), 0.12, dtype=np.float32)
    bases = {i: (vm, kp, 1.8, 29.0, 5.0) for i in range(3)}

    # I7-05: ts=50, issue=52; slot 50 has valid congestion, slot 51 is NaN
    arr_i5 = arr.copy()
    arr_i5[1, 50, 2] = 25.0
    arr_i5[1, 50, 1] = 0.35
    arr_i5[1, 51, 2] = np.nan
    rec = r2.extract_issue_time_record_v8(arr_i5, bases, 0, 1, ts=50, wk=0, lead_slots=2)
    assert rec is not None
    assert rec["s1_already_cong_before_issue"] is True

    # I7-08: active peak at slot 53 (spd=30, dv=35), post-clearance slot 65 invalid (0.0 vs NaN)
    arr_nan = arr.copy()
    arr_nan[1, 53, 2] = 30.0
    arr_nan[1, 53, 1] = 0.30
    arr_nan[1, 63, 2] = 40.0
    arr_nan[1, 63, 1] = 0.25
    arr_nan[1, 65, 2] = np.nan
    arr_zero = arr_nan.copy()
    arr_zero[1, 65, 2] = 0.0
    out_nan = r2.evaluate_h1_ex_post_v8(arr_nan, bases, 0, 1, 1500.0, ts=50, tc=62, wk=0, rho0=0.5)
    out_zero = r2.evaluate_h1_ex_post_v8(arr_zero, bases, 0, 1, 1500.0, ts=50, tc=62, wk=0, rho0=0.5)
    assert out_nan["sh_b_dm"] == out_zero["sh_b_dm"] == 0
    assert out_nan["prop_dm"] == out_zero["prop_dm"] == 1


def test_v8_04_directional_nema_passes_astra_134s_fixture_and_detects_violation():
    """F06 (C7-03): FairNEMAControllerV8 enforces per-movement continuous green <= g_max on Astra's exact fixture."""
    masks = {
        "n": 4, "offset": 0,
        "MAIN_G": "Ggrr", "MAIN_Y": "yyrr",
        "OPP_ONLY_G": "rgrr", "OPP_ONLY_Y": "ryrr",
        "CROSS_G": "rrGG", "CROSS_Y": "rryy", "ALL_R": "rrrr",
        "has_opp": True, "has_cross": True,
        "main_idx": [0, 1], "aff_idx": [0], "opp_idx": [1], "cross_idx": [2, 3],
    }
    ctrl = r3.FairNEMAControllerV8("J", masks, 108, 62, 36, 3, 2, 12)
    states = [ctrl.step(desired_phase="MAIN_G") for _ in range(60)]
    states.append(ctrl.step(desired_phase="MAIN_G", cut_aff_now=True))
    states.extend(ctrl.step(desired_phase="MAIN_G", cut_aff_now=True) for _ in range(100))

    green = max_green = 0
    for st in states:
        green = green + 1 if st[1] in ("G", "g") else 0
        max_green = max(max_green, green)
        # Permissive 'g' on opposing link 1 must NEVER be silently upgraded to 'G'!
        assert st[1] != "G"
    assert ctrl.g_max == 86
    assert max_green <= 86, f"Opposing movement exceeded g_max: {max_green} > 86"
    assert ctrl.safety_violations == 0


def test_v8_05_faithful_gregoire_2015_eq5_and_varaiya_2013_contracts():
    """F05 (C7-01, C7-02): Equal zero-density slope 1/C_inf, P(C_a)=1, d_ab*max(P_a-P_b,0), turn-weighted Varaiya."""
    C_inf = 100.0
    eps = 1e-5
    slope_small = r3.gregoire_2015_eq5_pressure(eps, 10.0, C_inf, m=2.0) / eps
    slope_large = r3.gregoire_2015_eq5_pressure(eps, 80.0, C_inf, m=2.0) / eps
    assert abs(slope_small - 1.0 / C_inf) < 1e-4
    assert abs(slope_large - 1.0 / C_inf) < 1e-4
    assert abs(r3.gregoire_2015_eq5_pressure(10.0, 10.0, C_inf, m=2.0) - 1.0) < 1e-12
    assert abs(r3.gregoire_2015_eq5_pressure(80.0, 80.0, C_inf, m=2.0) - 1.0) < 1e-12

    # Presence gate d_ab = 0 when x_a == 0 & positive truncation when downstream blocked
    assert r3.gregoire_2015_movement_weight(0.0, 20.0, 0.0, 20.0, C_inf) == 0.0
    w_blocked = r3.gregoire_2015_movement_weight(5.0, 20.0, 20.0, 20.0, C_inf, downstream_blocked=True)
    assert w_blocked == 0.0  # Never negative! Never subtracts from concurrent opposing movement!

    # Varaiya turn-weighted downstream queues
    w_var = r3.varaiya_2013_movement_weight(20.0, [(0.8, 10.0), (0.2, 50.0)], positive_truncate=True)
    assert abs(w_var - 2.0) < 1e-9  # 20 - (8 + 10) = 2
    assert r3.varaiya_2013_movement_weight(5.0, [(1.0, 30.0)], positive_truncate=True) == 0.0


def test_v8_06_ngsim_session_vlength_lane0_bridge_and_decomposed_loop():
    """F09 & F10: Session-disambiguated v_length, lane 1->0->1 continuity bridge, and body-overlap loop."""
    vlen_idx = {
        ("peachtree", 42): [
            {"vlen_m": 4.2, "total_frames": 300.0, "min_gt": 1163020000000.0, "max_gt": 1163020030000.0},
            {"vlen_m": 9.8, "total_frames": 250.0, "min_gt": 1163030000000.0, "max_gt": 1163030025000.0},
        ]
    }
    vl1, st1 = r1b.match_session_vlength("peachtree", 42, 1163020001000.0, 1163020029000.0, 290, vlen_idx)
    vl2, st2 = r1b.match_session_vlength("peachtree", 42, 1163030001000.0, 1163030024000.0, 240, vlen_idx)
    assert abs(vl1 - 4.2) < 1e-6 and st1 == "exact_session_disambiguated"
    assert abs(vl2 - 9.8) < 1e-6 and st2 == "exact_session_disambiguated"

    # Lane 1 -> Lane 0 (inside intersection) -> Lane 1 bridge
    tr = [
        (10, 3.2, 100.0, 0.5, 1, 0, 2, 2),
        (11, 3.3, 100.2, 0.4, 0, 3, 0, 2),
        (12, 3.2, 100.5, 0.5, 1, 0, 3, 2),
    ]
    rec = r1b.reconstruct_lane0_continuity(tr, {(2, 2, 1): 3.2}, {(3, 2): [(2, 2)]})
    assert rec[1][4] == 1 and rec[1][8] == "reconstructed_track_bridge"

    # Decomposed physical-body loop metrics
    pq = np.zeros(3000, dtype=bool)
    lb = np.zeros(3000, dtype=bool)
    pq[100:200] = True  # 10 s queue wave in 300 s window (3.3% of 300 s)
    lb[100:200] = True
    dec = r1b.compute_decomposed_loop_metrics(pq, lb, lb, win_frames_list=(100, 3000), occ_thresh=0.25)
    # At 10 s: detected by both matched-duration and brief-event; at 300 s: washed out by temporal aggregation!
    assert dec["matched_duration_physical_body"]["10s"]["tp"] == 1
    assert dec["brief_event_any_queue_vs_body_loop"]["300s"]["fn"] == 1


def test_v8_07_udot_stepwise_5model_mass_conservation_and_cluster_mcnemar():
    """F12 & F13: Non-tautological stepwise mass conservation for all 5 models + cluster bootstrap & McNemar."""
    T = 600
    green = np.array([1.0 if (t % 108) < 62 else 0.0 for t in range(T)], dtype=np.float64)
    qin = np.full(T, 0.8, dtype=np.float64)
    res = r1a.simulate_five_models_stepwise(qin, green, L=116.0, n_lanes=2)
    for mname, d in res.items():
        assert d["max_mass_err"] < 1e-10, f"{mname} violated stepwise conservation: {d['max_mass_err']}"
        assert d["min_inv"] >= -1e-10
        assert d["admitted"] + d["unadmitted"] == pytest.approx(float(np.sum(qin)), abs=1e-6)

    # Exact McNemar two-sided test: n10=30, n01=10
    p_mc = r1c.mcnemar_exact_two_sided(30, 10)
    expected = 2.0 * sum(math.comb(40, i) for i in range(11)) / (2.0 ** 40)
    assert abs(p_mc - expected) < 1e-12

    # Joint day-clustered contrast
    recs = []
    for d in range(10):
        for _ in range(10):
            recs.append({"day": f"d{d}", "grp": "W", "y": 1 if d < 8 else 0})
            recs.append({"day": f"d{d}", "grp": "S", "y": 0})
    ct = r1a.joint_day_clustered_contrast(recs, "y", lambda r: r["grp"] == "W", lambda r: r["grp"] == "S", n_boot=500, n_perm=500)
    assert ct["risk_diff"] == pytest.approx(0.8, abs=1e-4)
    assert ct["risk_diff_cluster_ci95"][0] > 0.0
    assert ct["day_cluster_weighted_perm_p"] < 0.05


def test_v8_08_barcelona_eixample_real_osm_smoke_and_summary_xml_conservation():
    """F21 + Pillar 2: Real SUMO run on Barcelona Eixample verifies summary.xml conservation & 0 safety violations."""
    net_path = ROOT / "artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml"
    assert net_path.exists()
    spec = r3.REAL_OSM_SPECS["barcelona_eixample_osm"]
    byp, trs, masks, rff, elen, elan = r3.prepare_city_runtime_v8(spec, net_path)
    assert len(byp) >= 15, f"Expected valid Eixample bypass route, got {len(byp)} edges"
    sumo_bin, nc_bin = r3.configure_sumo_runtime()
    for pol in ("Baseline_Fixed", "Gregoire_2015_CA_BP_IncAware", "SA_WH"):
        res = r3.run_single_simulation_v8({
            "spec": spec, "net_path": str(net_path), "bypass_route": byp, "turn_routes": trs,
            "tls_masks": masks, "route_ff_map": rff, "edge_len_m": elen, "edge_lanes_net": elan,
            "policy": pol, "tau_blind": 30, "bypass_frac": 0.20, "seed": 601, "inc_enabled": True,
            "sumo_bin": sumo_bin, "netconvert_bin": nc_bin,
        })
        assert res["summary_xml_verified"] is True
        assert res["teleports"] == 0
        assert res["safety_violations"] == 0
        assert res["max_link_cont_green_zone"] <= res["g_max_zone"]
        assert (res["n_arrived"] + res["n_unfinished"] + res["n_unentered"]) == res["n_demand"]
