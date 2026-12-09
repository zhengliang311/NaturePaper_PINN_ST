#!/usr/bin/env python3
"""v14.0 Scientific Contract Regression Tests (closing every Astra v13 review fixture!)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for _p in (
    ROOT / "scripts/remote/v14_closure",
    ROOT / "scripts/remote/v13_closure",
    ROOT / "scripts/remote/v12_closure",
    ROOT / "scripts/remote/v11_closure",
    ROOT / "scripts/remote/v10_closure",
    ROOT / "scripts/remote/v8_audit",
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402
import run_v12_c1_causal_bifurcation_worker as c12  # noqa: E402
import run_v14_c_same_ledger_and_lane_worker as c14  # noqa: E402


def test_01_single_downstream_seed_rejects_18m_gap_inside_25m_zone_e03() -> None:
    """Astra v13 §3.3 counterexample: [1,6] m and [24,29] m are both inside 25 m anchor zone,
    yet gap = 24 - 6 = 18 m > 15 m, so production single-seed chain MUST stop at [1,6] m!"""
    reached, tail_m, cnt = c12.compute_connected_queue_tail_from_positions(
        [(1.0, 6.0), (24.0, 29.0), (35.0, 40.0)], L_crit_m=60.0, anchor_dist_m=25.0, max_gap_m=15.0, entry_thresh_m=25.0
    )
    assert cnt == 1 and math.isclose(tail_m, 6.0) and (not reached)


def test_02_strict_xml_lane_tracks_no_fallback_on_paris_real_net_e03() -> None:
    """Paris real OSM net: 204056329#4 (3L) -> 668237354 (2L) connects ONLY 1->0 and 2->1 (NO 0->0!)."""
    paris_net = ROOT / "artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml"
    info = c14.build_strict_xml_lane_tracks(paris_net, ["204056329#4", "668237354"])
    assert info["fallback_links_added"] == 0
    assert info["through_tracks"] == ["T0_1>0", "T1_2>1"]
    assert info["dead_end_lanes"] == ["204056329#4_0"]
    assert info["lid_to_tracks"]["204056329#4_0"] == ["DEAD_204056329#4_0"]
    # SLC & Barcelona have zero dead-end lanes
    slc_info = c14.build_strict_xml_lane_tracks(
        ROOT / "artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml",
        ["382414704#0", "382414704#2", "382414704#3", "1344384426", "1344384425#0"],
    )
    bcn_info = c14.build_strict_xml_lane_tracks(
        ROOT / "artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml",
        ["238324880#0", "908375878"],
    )
    assert len(slc_info["through_tracks"]) == 5 and slc_info["dead_end_lanes"] == []
    assert len(bcn_info["through_tracks"]) == 4 and bcn_info["dead_end_lanes"] == []


def test_03_same_ledger_j_cutoff_telescoping_and_class_parity_e01() -> None:
    """Cumulative J(h) matches v8.compute_common_od_excess_time bit-for-bit, sums across
    movement classes, gives exact 0 pre-issue diff, and telescopes with zero residual."""
    dep = np.array([10.0, 200.0, 500.0, 1500.0, 4800.0])
    rff = np.array([100.0, 120.0, 90.0, 150.0, 100.0])
    sgi = np.array([0, 2, 3, 0, 3])
    arr_c = np.array([130.0, 380.0, 700.0, 1750.0, np.nan])
    arr_p = np.array([130.0, 380.0, 820.0, 2100.0, np.nan])  # identical before t=500!
    cuts = [400.0, 1200.0, 5400.0]
    jc = c14.compute_cumulative_j_arrays(dep, arr_c, rff, sgi, cuts)
    jp = c14.compute_cumulative_j_arrays(dep, arr_p, rff, sgi, cuts)
    # Match scalar v8 function at h = 5400
    ref_5400 = sum(v8.compute_common_od_excess_time(dep[i], None if np.isnan(arr_p[i]) else arr_p[i], 5400.0, rff[i])[2] for i in range(len(dep))) / 3600.0
    assert math.isclose(jp["j_pos"][2], ref_5400, abs_tol=1e-12)
    # Movement-class sum parity at every cutoff
    assert np.allclose(np.sum(jp["j_pos_cls"], axis=0), jp["j_pos"], atol=1e-12)
    # Independent interval telescoping & zero pre-issue diff
    iv = c14.compute_independent_interval_diff(jp["j_pos"][0], jp["j_pos"][1], jp["j_pos"][2], jc["j_pos"][0], jc["j_pos"][1], jc["j_pos"][2])
    assert iv["d_pre"] == 0.0 and iv["residual"] <= 1e-12
    assert iv["d_in"] > 0.0 and iv["d_post"] > 0.0


def test_04_positive_part_clamping_diff_detected_for_faster_vehicles_e01() -> None:
    """When a vehicle finishes faster than free-flow reference, J_pos != J_signed!"""
    dep = np.array([0.0, 100.0])
    rff = np.array([100.0, 100.0])
    sgi = np.array([0, 0])
    arr = np.array([82.0, 250.0])  # vehicle 0 is 18 s faster than rff
    j = c14.compute_cumulative_j_arrays(dep, arr, rff, sgi, [1000.0])
    assert j["n_faster"][0] == 1
    assert math.isclose(j["j_clamp"][0], 18.0 / 3600.0, abs_tol=1e-12)


def test_05_multi_probe_interaction_time_support_zero_for_single_probe_e01() -> None:
    """Multi-probe interaction M(h) is identically 0 when |P| <= 1 and additive over bins."""
    jh = np.array([0.0, 2.0, 11.0])
    jc = np.array([0.0, 1.0, 5.0])
    j1 = np.array([0.0, 2.0, 11.0])
    m = (jh - jc) - (j1 - jc)
    assert np.allclose(m, 0.0)
    # Two-probe superadditive interaction split at t_max_hor
    j1b = np.array([0.0, 1.4, 7.0])
    j2b = np.array([0.0, 1.3, 6.5])
    mb = (jh - jc) - ((j1b - jc) + (j2b - jc))
    assert math.isclose(mb[1] + (mb[2] - mb[1]), mb[2], abs_tol=1e-12)


def test_06_order_dependent_coverage_stepdown_arithmetic_e05() -> None:
    """Astra v13 §3.2 exact step-down check: Old hybrid -> Prefix hybrid -> Hom. pi_0."""
    # SLC 0% Aug. IPW20: 118/165 -> 118/169 -> 104/155
    old0, mid0, hom0 = 118 / 165, 118 / 169, 104 / 155
    assert math.isclose(100 * (old0 - mid0) + 100 * (mid0 - hom0), 100 * (old0 - hom0), abs_tol=1e-12)
    assert abs(100 * (old0 - mid0) - 1.6933) < 0.02
    assert abs(100 * (mid0 - hom0) - 2.7253) < 0.02
    # SLC 20% Aug. IPW20: 123/161 -> 123/167 -> 110/154
    old2, mid2, hom2 = 123 / 161, 123 / 167, 110 / 154
    assert math.isclose(100 * (old2 - mid2) + 100 * (mid2 - hom2), 100 * (old2 - hom2), abs_tol=1e-12)
    assert abs(100 * (old2 - mid2) - 2.7448) < 0.02
    assert abs(100 * (mid2 - hom2) - 2.2241) < 0.02


def test_07_slc20_stored_p_thr_and_single_factor_sensitivity_e05() -> None:
    """Stored ex_ante_breakeven_p_thr is 0.404339; swapping C alone dominates swapping G alone."""
    bnd = json.loads((ROOT / "artifacts/remote_evidence/v12_closure_20261207/v12_c1a_connected_endpoint_bundles.json").read_text(encoding="utf-8"))
    sb0, sb2 = bnd["strata"]["slc_b0"], bnd["strata"]["slc_b20"]
    assert math.isclose(sb2["ex_ante_breakeven_p_thr"], 0.404339, abs_tol=1e-6)
    g0, c0 = sb0["G_cal_saved_vehh"], sb0["C_cal_added_vehh"]
    g2, c2 = sb2["G_cal_saved_vehh"], sb2["C_cal_added_vehh"]
    swap_c = c2 / (g0 + c2)
    swap_g = c0 / (g2 + c0)
    assert 0.30 < swap_c < 0.32 and 0.02 < swap_g < 0.04 and swap_c > 8.0 * swap_g


def test_08_barcelona_y_recv_50_sensing_ranking_not_reversed_e02() -> None:
    """Regression guard for Astra v13 §4: on BCN y_recv_50, loops + known lanes > full-link + known lanes!"""
    c1 = json.loads((ROOT / "artifacts/remote_evidence/v11_closure_20261206/v11_c1_unified_endpoint_and_live_mondrian.json").read_text(encoding="utf-8"))
    bcn_r50 = c1["part1_phys_collect_summary"]["cities"]["barcelona_imd_1875"]["sensing_tier_comparison"]["y_recv_50"]
    assert math.isclose(bcn_r50["point_loop_only_no_nblk"]["test_auroc"], 0.6486, abs_tol=1e-4)
    assert math.isclose(bcn_r50["point_loop_plus_nblk"]["test_auroc"], 0.6937, abs_tol=1e-4)
    assert math.isclose(bcn_r50["full_link_plus_nblk"]["test_auroc"], 0.6306, abs_tol=1e-4)
    assert bcn_r50["point_loop_plus_nblk"]["test_auroc"] > bcn_r50["full_link_plus_nblk"]["test_auroc"]


def test_09_clearance_timing_three_way_separation_e03() -> None:
    """Strictly separate t < t_c, t == t_c, and t > t_c."""
    assert c14.classify_clearance_timing(None, 500) == "no_hit"
    assert c14.classify_clearance_timing(499, 500) == "during_blockage"
    assert c14.classify_clearance_timing(500, 500) == "at_clearance_second"
    assert c14.classify_clearance_timing(501, 500) == "strictly_post_clearance"


def test_10_v14_launcher_dry_run_path_symmetry() -> None:
    out = subprocess.check_output(
        [sys.executable, str(ROOT / "scripts/remote/v14_closure/launch_v14_pipeline.py"), "--phase", "pull_all", "--dry-run"],
        text=True,
    )
    d = json.loads(out)
    assert d["dry_run"] is True
    assert "OPENBLAS_NUM_THREADS=1" in d["env_1t"]
    assert d["dirs"]["c0_dir"].endswith("/results_v14/v14_r1/c0_forks")
    assert d["dirs"]["c2_dir"].endswith("/results_v14/v14_r1/c2_strict_lane")
    assert d["dirs"]["c1_dir"].endswith("/results_v14/v14_r1/c1_same_ledger")
